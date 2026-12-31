"""Team folders: one standard form for every lab team (docs/TEAMS.md).

A team is a folder below factory/packs: `README.md` (for people), `team.toml` (steps, workers, limits, questions), `prompts/`
(free text) and `pack.py` (the code). This module finds, reads and checks such folders, and HOOKS is the one place that says
what the core may ask of `pack.py`. The command line finds a new team by its folder. The work itself runs from `pack.py`:
tests/test_teams.py keeps each `team.toml` equal to the code.

    factory teams                      the teams with their steps (--json: everything, for another program)
    factory teams check [folder ...]   what is wrong with a team folder (default: all of them)
    factory teams show <team> [--json] its profile: the way, the people, the rights, the sandbox and the risk (core/profile.py)
    factory teams docs                 write the profiles as pages below docs/teams

A team that works in a project with other teams says in the table `[package]` what it takes from the team before it and what it
gives to the next one (core/package.py makes the package):

    [package]
    takes = ["product_brief"]            the kinds of package it can start from. Without it: only a goal in words
    gives = "product_brief"              the kind of package it makes. Without it: nothing can follow this team
    record = "brief"                     with `gives`: the record whose newest accepted content goes along
    files = ["brief.md", "sources.md"]   with `gives`: the files that go along, from the study's main branch. The first is the main text

A kind is a name that both teams use. The core compares only the name: what a `product_brief` must hold is a matter of the
team that writes it and of its checks.
"""
import ast
import difflib
import json
import re
import tomllib
from fnmatch import fnmatch
from pathlib import Path

PACKS = Path(__file__).resolve().parents[1] / "packs"
NAME = re.compile(r"[a-z][a-z0-9_]{0,30}")   # the core loads a pack only by such a name (runner.pack_for)
README_HEADINGS = ["What it makes", "Its stages", "What makes it special", "When it asks the owner"]
MODES = ("exploratory", "confirmatory")   # the core knows these two (gates.effective_mode)
ENDS = ("reported", "released")           # and these two ends (gates.advance)
JUDGES = ("critic", "adjudicator")        # the core reads a verdict only from these two (gates.verdict_ok)
CORE_QUESTIONS = {   # asked by the core for every team, so no team.toml lists them: the ledger's `action` up to the colon, and when
    "task_hold": "a task failed and is held: run it again, cancel it, or stop the project",
    "idle": "a project has nothing to do and its gate is closed",
    "disk_floor": "the disk is too full to start work",
    "interview": "a team lacks knowledge and asks for a talk with a person: who talks, or go on with the assumption",
    "card_departure": "the work departs from what an expert said as a must: accept that, or follow the card",
    "gpu_rent": "the owner asked for a job on a rented GPU machine: price, time and data need a yes (research team, off by default)",
}
TOOLS = ("Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch")

# ---- the contract: what the core may ask of a team's pack.py ----------------------------------------------------------
# name: (when a team needs it, meaning). "when" is one of
#   always     every team
#   program    a worker is a program (`program = ...` in team.toml)
#   steps      the steps are stages with gates (no `stage` in the steps)
#   lab        the team has a lab that hands out cards ([lab])
#   signed     the owner signs in the confirmatory mode
#   read_limited, write_limited   a worker has that field
#   questions  the team asks questions of its own ([[questions]])
#   optional   the core works without it
#   command    no hook: factory/cli.py calls it by the team's name, so a new team does not need it
HOOKS = {
    "NAME": ("always", "the team's name, the same as its folder"),
    "TASK_TYPES": ("always", "every worker: ledger role, tools, write scope, turn, cost and time limits, result schema"),
    "build_prompt": ("always", "the text one run gets, and the ids of the ledger records in it (a program gets JSON)"),
    "check_output": ("always", "what is wrong with a finished run's result; an empty list passes"),
    "ingest": ("always", "write the records of a passed run and queue what follows"),
    "RUNNER_TASKS": ("program", "worker name to the function that does the work, for workers that are programs"),
    "STAGES": ("steps", "the gate table of the team's strictest mode: step to next step and needs"),
    "stage_plan": ("steps", "the workers to queue when a project enters a step"),
    "stages": ("optional", "the gate table of one mode, for teams with more than one"),
    "stage_input": ("optional", "the input of a worker that is queued on entry into a step"),
    "stage_plan_for": ("optional", "like stage_plan, but reads the ledger and may queue the work itself"),
    "INPUT_KINDS_BY_STAGE": ("optional", "per step, the records a verdict must be newer than"),
    "INPUT_KINDS": ("optional", "the same for steps that INPUT_KINDS_BY_STAGE does not name"),
    "gate_checks": ("optional", "what else keeps a gate closed, as texts"),
    "carried_missing": ("optional", "for a carried check: which misses are not recorded as open marks yet"),
    "STAGE_LABELS": ("optional", "short names of the steps, in order, for the pages"),
    "BANNER": ("optional", "one line above the pages: how to read this team's results"),
    "FIRST_STAGE": ("optional", "the first step of a new project (default 0-question)"),
    "LAB_STAGE": ("optional", "the stage name of the lab itself (default 0-question)"),
    "MAX_ACTIVE_PER_LAB": ("optional", "how many exploratory projects of one lab may be open at once (default 1)"),
    "on_lab_created": ("optional", "queue the first work of a new lab. It runs inside the transaction that makes the lab, so it opens none"),
    "spawn_candidates": ("lab", "the lab's cards that should become projects now"),
    "card_record": ("lab", "the newest record of one card"),
    "carried_conditions": ("optional", "open conditions of a card that go into the new project's charter"),
    "on_spawn": ("optional", "set up a project that was just made from a card"),
    "on_reported": ("optional", "what happens when a project is reported"),
    "sweep": ("optional", "housekeeping at every tick, before projects start or move"),
    "task_refusal": ("optional", "why a task may not run now; empty means it may"),
    "HEAVY_TASKS": ("optional", "the workers that write large files: none starts while the disk is nearly full (default: the research team's)"),
    "task_timeout": ("optional", "the time limit of one run in seconds"),
    "read_scope": ("read_limited", "the only files a worker with limited reading may open"),
    "write_scope": ("write_limited", "the files this run may write, when they are known only at run time"),
    "EXPERTS": ("optional", "who may ask for an interview with an expert, and who reads the cards. The core does the rest (core/experts.py)"),
    "cards_changed": ("optional", "with EXPERTS: an expert's cards are new or withdrawn, and the team itself starts the round they need. Default: the step that asked works once more"),
    "BLOCKED_URLS": ("optional", "web addresses no agent of the team may open"),
    "DECIDES": ("optional", "the `action` of the team's own questions that hold a project until they are answered"),
    "RECORDS_STAY": ("optional", "true: after a way back the records of the earlier pass still count at the gate"),
    "MONEY_LIMIT_KIND": ("optional", "the record kind of a money limit, for `factory budget --usd`"),
    "pinned_claude": ("optional", "another Claude Code program for this task than the factory's own"),
    "agent_mcp": ("optional", "extra tools for one agent run"),
    "prepare_worktree": ("optional", "put read-only files into the run's working copy"),
    "after_run": ("optional", "look at every ended run, passed or not (stop rules)"),
    "on_check_failure": ("optional", "a run failed its check: send it back to its author, hold it, or leave it to the core"),
    "run_rules": ("optional", "for one run: the commit it starts from, the reference its commit goes to, the locked files and the form of the result"),
    "on_failure": ("optional", "what a failed run or a dead worker means: true when the team has settled it"),
    "step": ("optional", "start the next work of a project: true when the team takes the steps itself"),
    "gate": ("optional", "what is still open in a project whose steps the team takes itself"),
    "apply_answer": ("questions", "act on the answer to a question of this team"),
    "refusal": ("optional", "why an answer cannot be applied, before it is written"),
    "refuse_answer": ("optional", "the same, and it also gets the note and the writer of the answer"),
    "overtaken": ("optional", "true when newer work has settled an open question"),
    "waiting": ("optional", "true when all work of a project waits for one answer, so the AI judges do not start"),
    "can_ask_lab_head": ("optional", "whether a held task can go to the lab head instead"),
    "ask_lab_head": ("optional", "do that, and say what changed (needed with can_ask_lab_head)"),
    "CHECKED_FIELDS": ("signed", "per step, the fields of a signed statement that must still be true"),
    "signed_bound": ("signed", "the facts a signature is bound to"),
    "lock_sha": ("signed", "the hash of the package list the signed work runs with"),
    "signable": ("signed", "why the owner cannot sign now"),
    "holdout_keys": ("signed", "the data that a signature locks"),
    "sign_display": ("signed", "the text the owner sees before signing"),
    "statement_problems": ("optional", "further reasons why a signed statement no longer holds"),
    "AMENDMENT_STAGES": ("optional", "steps at which a signed plan may be changed by a new signature"),
    "PREREG_STAGE": ("optional", "the step whose signature opens the held-back data (default 3-design)"),
    "reverify_sweep": ("optional", "daily: queue checks of old results"),
    "reverify_lines": ("optional", "the digest's lines about these checks"),
    "owner_items": ("optional", "further things that wait for the owner, for the pages and the digest"),
    "state_line": ("optional", "one line on where a project stands, when the core's own does not fit"),
    "progress": ("optional", "the parts of a project with their states and one sentence (`line`), as data for the page and `factory status`"),
    "detail_sections": ("optional", "the team's own sections on a project's page"),
    "ANALYSIS_LOCK": ("optional", "the package list of the analysis sandbox; the self check asks for it"),
    "PROMPTS": ("optional", "the prompts folder; the self check reads the experiment team's"),
    "amend": ("optional", "add an owner wish to a running project (`factory amend`)"),
    "switch": ("optional", "software: a project from before works with repairs beside the step from now on (`factory switch`)"),
    "env_lock": ("command", "research: the package list of a named environment"),
    "env_name": ("command", "research: the environment of a project"),
    "mode_of": ("command", "research: the mode of a project"),
    "stage_index": ("command", "research: the number of a step"),
    "set_plan_primary": ("command", "research: name the plan's main number"),
    "set_measurements": ("command", "research: name the numbers of a reproduction"),
    "gpu_grants": ("command", "research: the data a project may send to a rented GPU machine"),
    "init_project": ("command", "experiment: make an experiment"),
    "add_design": ("command", "experiment: add a design and queue its review"),
    "schedule": ("command", "experiment: queue the trials of an approved design"),
    "start_design": ("command", "experiment: approve a design and start it from the control plane"),
    "enqueue_export": ("command", "experiment: queue the export"),
    "status": ("command", "experiment: runs and spend of a design"),
}

# ---- the format: field -> (type, required) ------------------------------------------------------------------------------
TEAM = {"name": (str, True), "purpose": (str, True), "modes": (list, True), "ends": (dict, False), "starts_with": (list, True),
        "shared_prompt": (str, False), "limits": (dict, False), "roles": (dict, True), "lab": (dict, False), "steps": (list, True),
        "back": (list, False), "questions": (list, False), "package": (dict, False), "sandbox": (dict, False)}
PACKAGE = {"takes": (list, False), "gives": (str, False), "record": (str, False), "files": (list, False)}
LIMIT = {"meaning": (str, True), "value": (int, False), **{m: (int, False) for m in MODES}}
ROLE = {"as": (str, True), "prompt": (str, False), "program": (str, False), "tools": (list, False), "writes": (list, False),
        "records": (list, True), "read_limited": (bool, False), "write_limited": (bool, False), "once_per": (str, False),
        "outside": (str, False), "reviews": (bool, False), "expert": (str, False),
        "sees": (list, False), "turns": (int, False), "minutes": (int, False), "usd": (float, False), "usd_usual": (float, False), "beyond_reading": (str, False),   # of an agent that reviews at a gate
        "sandbox": (str, False), "agent_code": (str, False), "online": (str, False), "offline": (str, False), "after_yes": (str, False)}   # core/profile.py
WORK = {"work": (list, False), "may_add": (list, False), "takes": (list, False), "makes": (list, False), "files": (list, False),
        "checks": (list, False), "carried_checks": (list, False), "judged": (list, False), "verdict": (str, False), "owner": (str, False),
        "hands_over": (list, False), "limits": (dict, False), "code": (list, False)}
LAB = {**WORK, "gate": (list, False)}
GATE = {"kind": (str, True), "of": (list, False), "run": (str, False), "agents": (list, False), "decides": (str, False), "later": (list, False), "brief": (str, False), "who": (str, False),
        "passes": (str, True), "fails": (str, False)}
WHOLE = ("sees", "turns", "minutes", "usd", "usd_usual")   # a role with these fields stands completely in team.toml
GATE_KINDS = {"program": "run", "review": "agents", "person": "who"}   # and the field that each needs
STEP = {"id": (str, True), "label": (str, True), "stage": (str, False), "modes": (list, False), "mode": (dict, False), "gate": (list, False), **WORK}
BACK = {"from": (list, True), "to": (str, False), "by": (list, True), "when": (str, True), "work": (list, False), "limit": (str, False),
        "modes": (list, False), "code": (str, False)}
QUESTION = {"id": (str, True), "when": (str, True), "from": (list, False), "judges": (bool, False), "modes": (list, False), "code": (str, False)}
WORDS = {str: "a text", list: "a list of texts", dict: "a table", int: "a whole number", float: "a number", bool: "true or false"}


class TeamError(Exception):
    """A team folder that cannot be used. `problems` is the list of reasons."""

    def __init__(self, folder, problems):
        self.problems = problems
        super().__init__(f"team {Path(folder).name}: {len(problems)} problem(s)\n- " + "\n- ".join(problems))


def _guess(name, known):
    near = difflib.get_close_matches(str(name), [str(k) for k in known], 1)
    return f" Did you mean '{near[0]}'?" if near else ""


def _fields(where, table, spec):
    if not isinstance(table, dict):
        return [f"{where} must be a table."]
    out = [f"{where}: unknown field '{k}'.{_guess(k, spec)}" for k in table if k not in spec]
    for k, (kind, need) in spec.items():
        if k not in table:
            if need:
                out.append(f"{where}: the field '{k}' is missing.")
            continue
        v = table[k]
        ok = isinstance(v, (int, float) if kind is float else kind) and not (kind in (int, float) and isinstance(v, bool))
        if ok and kind is list and k not in ("steps", "back", "questions", "gate"):
            ok = all(isinstance(x, str) for x in v)
        if not ok:
            out.append(f"{where}: '{k}' must be {WORDS[kind]}.")
        elif need and v in ("", [], {}) and k != "records":
            out.append(f"{where}: '{k}' is empty.")
    return out


def _names(path):
    """The names defined at the top level of a Python file, without running it. Functions map to True."""
    out = {}
    for n in ast.parse(path.read_text()).body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[n.name] = True
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                for x in ast.walk(t):
                    if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                        out[x.id] = False
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            out.update({(a.asname or a.name).split(".")[0]: False for a in n.names})
    return out


# ---- finding ------------------------------------------------------------------------------------------------------------

def folders(root=None):
    """Every team folder, by name: a folder below factory/packs with a team.toml."""
    return {p.parent.name: p.parent for p in sorted((root or PACKS).glob("*/team.toml")) if NAME.fullmatch(p.parent.name)}


def startable(root=None):
    """The names FACTORY_PACK may have: teams whose steps have gates. A team whose steps share one `stage` (experiment) works
    inside the state folder of another team. A folder that cannot be read is left out, so it never stops the other teams."""
    out = []
    for n, f in folders(root).items():
        try:
            if not any("stage" in s for s in tomllib.loads((f / "team.toml").read_text())["steps"]):
                out.append(n)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


# ---- reading ------------------------------------------------------------------------------------------------------------

def steps_in(team, mode):
    """The steps of one mode in order, with what `[steps.mode.<mode>]` changes already put in."""
    return [{**{k: v for k, v in s.items() if k != "mode"}, **s.get("mode", {}).get(mode, {})}
            for s in team["steps"] if mode in s.get("modes", team["modes"])]


def gate_table(team, mode):
    """The gates of one mode in the form gates.py reads: step -> {next, needs, owner}. Empty for steps without gates."""
    steps = [s for s in steps_in(team, mode) if "stage" not in s]
    out = {}
    for s, after in zip(steps, [x["id"] for x in steps[1:]] + [team.get("ends", {}).get(mode)]):
        needs = list(s.get("makes", [])) + [f"pass:{k}" for k in s.get("checks", [])] + [f"carried:{k}" for k in s.get("carried_checks", [])]
        out[s["id"]] = {"next": after, "needs": needs + ([f"verdict:{s['verdict']}"] if s.get("verdict") else []),
                        **({"owner": True} if s.get("owner") else {})}
    return out


def conditions(team, step):
    """The gate of a step as conditions of kind program, review or person: those it names, else those that follow from its other fields.

    @relation(SF-LAB-015, scope=function)"""
    if "gate" in step or "stage" in step:
        return step.get("gate", [])
    judges = [w for w in step.get("work", []) if team["roles"][w].get("reviews") or team["roles"][w]["as"] in JUDGES]
    last = [w for w in judges if team["roles"][w]["as"] in JUDGES][-1:]
    return [*[{"kind": "program", "run": k, "passes": "it says yes"} for k in step.get("checks", [])],
            *[{"kind": "program", "run": k, "passes": "it has run. A miss goes on with a mark"} for k in step.get("carried_checks", [])],
            *([{"kind": "review", "agents": [w for w in judges if w not in last] or last, **({"decides": last[0]} if last and judges != last else {}), "passes": f"the verdict is {step['verdict']}"}] if step.get("verdict") else []),
            *([{"kind": "person", "who": "owner", "passes": step["owner"]}] if step.get("owner") else [])]


def reviews_of(step, kinds=()):
    """All review conditions of a gate that are about one of these kinds of parts. Without kinds: what the stage made as a whole, so the
    conditions about the product, and in a stage without one all of them. Never none where the gate has a review.

    @relation(SF-LAB-016, scope=function)"""
    every = [g for g in step.get("gate", []) if g["kind"] == "review"]
    return [g for g in every if set(kinds or ["product"]) & set(g.get("of", []))] or every


def reviewers(gates, passed=lambda gate: False):
    """Who works for these conditions together: each reviewer once, then the one who decides. `passed`: the parts of this condition have
    passed it before, so those in `later` are enough for it.

    @relation(SF-LAB-016, scope=function)"""
    again = [("later" in g and passed(g)) for g in gates]
    return list(dict.fromkeys([*[w for g, a in zip(gates, again) for w in g["later" if a else "agents"]], *[g["decides"] for g, a in zip(gates, again) if "decides" in g and not a]]))


def briefing(gates):
    """What a reviewer reads between its own prompt and its context: the briefs of all conditions that it works for.

    @relation(SF-LAB-016, scope=function)"""
    about = lambda g: f"For each {' and '.join(g['of'])}:\n" if len(gates) > 1 and g.get("of") else ""
    return "## What this gate asks\nThis text is for all who review here. Your part of it follows from your role.\n\n" + "\n\n".join(about(g) + g["brief"].strip() for g in gates)


def reviewing_agents(team, review, decision):
    """The entries for TASK_TYPES of the agents that team.toml describes completely. `review`, `decision`: the result forms.

    @relation(SF-LAB-016, scope=function)"""
    deciders = {g["decides"] for s in [team.get("lab", {}), *team["steps"]] for g in s.get("gate", []) if "decides" in g}
    return {n: {"role": r["as"], "tools": r.get("tools", []), "scope": [], **({"read_scoped": True} if r.get("read_limited") else {}), "max_turns": r["turns"], "timeout_s": r["minutes"] * 60,
                "max_budget_usd": r["usd"], "est_cost_usd": r["usd_usual"], "schema": decision if n in deciders else review} for n, r in team["roles"].items() if "sees" in r}


def _with_reviewers(team):
    """A stage whose gate names reviewers gets them into `work`, and so does each way back that gives work in it."""
    steps = {s["id"]: s for s in team["steps"]} | ({"lab": team["lab"]} if "lab" in team else {})
    for s in steps.values():
        gates = [g for g in s.get("gate", []) if g["kind"] == "review"]
        for w in [*[w for g in gates for w in [*g.get("agents", []), *g.get("later", [])]], *[g["decides"] for g in gates if "decides" in g]]:
            if w in team["roles"] and w not in s.get("work", []):
                s["work"] = [*s.get("work", []), w]
    for b in team.get("back", []):
        s = steps.get(b.get("to", b["from"][0]), {})
        if "work" in b and any(g["kind"] == "review" and g.get("agents") for g in s.get("gate", [])):
            b["work"] = [*b["work"], *[w for w in reviewers(reviews_of(s)) if w in team["roles"] and w not in b["work"]]]
    return team


def limit(team, name, mode, step=None):
    """The number of a limit in one mode, with a step's own number first."""
    x = team["limits"][name]
    own = next((s.get("limits", {}).get(name) for s in steps_in(team, mode) if s["id"] == step), None)
    return own if own is not None else x.get(mode, x.get("value"))


# ---- checking -----------------------------------------------------------------------------------------------------------

def problems(folder):
    """Everything that is wrong with a team folder, as sentences. An empty list means the team can be used."""
    folder = Path(folder)
    missing = [f for f in ("README.md", "team.toml", "pack.py") if not (folder / f).is_file()]
    if missing:
        return [f"The file {f} is missing in {folder}." for f in missing]
    try:
        team = tomllib.loads((folder / "team.toml").read_text())
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        return [f"team.toml cannot be read: {e}."]
    try:
        names = _names(folder / "pack.py")
    except SyntaxError as e:
        return [f"pack.py cannot be read: {e.msg} in line {e.lineno}."]
    bad = _shape(team)   # the later checks may rely on the types
    if bad:
        return bad
    _with_reviewers(team)
    return _readme(folder) + _team(team, folder) + _roles(team, folder, names) + _steps(team, names) + _back(team, names) + _questions(team, names) + _package(team) + _experts(team, folder) + _hooks(team, names)


def load(folder):
    """The team as a dict, with the reviewers of each gate in `work`, or TeamError with every problem."""
    bad = problems(folder)
    if bad:
        raise TeamError(folder, bad)
    return _with_reviewers(tomllib.loads((Path(folder) / "team.toml").read_text()))


def _shape(team):
    out = _fields("team.toml", team, TEAM)
    if out:
        return out
    for n, x in team.get("limits", {}).items():
        out += _fields(f"limit '{n}'", x, LIMIT)
    for n, x in team["roles"].items():
        out += _fields(f"role '{n}'", x, ROLE)
    if "lab" in team:
        out += _fields("[lab]", team["lab"], LAB)
        for g in team["lab"].get("gate") or [] if isinstance(team["lab"], dict) and isinstance(team["lab"].get("gate"), list) else ():
            out += _fields("the gate of [lab]", g, GATE)
    if "package" in team:
        out += _fields("[package]", team["package"], PACKAGE)
    out += [f"[sandbox]: '{k}' must be a text." for k, x in team.get("sandbox", {}).items() if not isinstance(x, str) or not x]
    for i, x in enumerate(team["steps"], 1):
        name = f"step '{x['id']}'" if isinstance(x, dict) and "id" in x else f"step number {i}"
        out += _fields(name, x, STEP)
        for m, y in (x.get("mode") or {}).items() if isinstance(x, dict) and isinstance(x.get("mode"), dict) else ():
            out += _fields(f"{name} in mode '{m}'", y, WORK)
        for g in x.get("gate") or [] if isinstance(x, dict) and isinstance(x.get("gate"), list) else ():
            out += _fields(f"the gate of {name}", g, GATE)
    for i, x in enumerate(team.get("back", []), 1):
        out += _fields(f"way back number {i}", x, BACK)
    for i, x in enumerate(team.get("questions", []), 1):
        out += _fields(f"question '{x['id']}'" if isinstance(x, dict) and "id" in x else f"question number {i}", x, QUESTION)
    return out


def _readme(folder):
    have = [ln[3:].strip() for ln in (folder / "README.md").read_text().splitlines() if ln.startswith("## ")]
    return [] if have == README_HEADINGS else [
        "README.md must have exactly these headings of level 2, in this order: " + ", ".join(README_HEADINGS) + f". It has: {', '.join(have) or 'none'}."]


def _team(team, folder):
    out = []
    if team["name"] != folder.resolve().name:
        out.append(f"The team is called '{team['name']}', but its folder is called '{folder.resolve().name}'. They must be the same.")
    out += [f"Unknown mode '{m}'. The core knows {' and '.join(MODES)}." for m in team["modes"] if m not in MODES]
    gated = [s for s in team["steps"] if "stage" not in s]
    if gated and len(gated) != len(team["steps"]):
        out.append("Some steps have a 'stage' and some do not. Either every step has a gate, or the team's code moves all of them.")
    if gated and "lab" not in team:
        out.append("The steps have gates, but there is no [lab]. A project starts only from a card of a lab.")
    for m in team["modes"] if gated else ():
        if m not in team.get("ends", {}):
            out.append(f"'ends' does not say how a project in mode '{m}' ends.")
    for m, e in team.get("ends", {}).items():
        if m not in team["modes"]:
            out.append(f"'ends' names the mode '{m}', which the team does not have.")
        if e not in ENDS:
            out.append(f"A project cannot end as '{e}'. The core knows {' and '.join(ENDS)}.")
    for n, x in team.get("limits", {}).items():
        if ("value" in x) == any(m in x for m in MODES) or ("value" not in x and any(m not in x for m in team["modes"])):
            out.append(f"Limit '{n}' needs either one 'value' or one number for each mode ({', '.join(team['modes'])}).")
    return out


def _roles(team, folder, names):
    out, used = [], set()
    at_gates = {w for s in [team.get("lab", {}), *team["steps"]] for g in s.get("gate", []) for w in [*g.get("agents", []), *g.get("later", []), *([g["decides"]] if "decides" in g else [])]}
    out += [f"Role '{n}' reviews at a gate, so it needs 'sees': what it gets to read. Without it the agent never starts." for n, r in team["roles"].items() if n in at_gates and "sees" not in r]
    for s in [team.get("lab", {})] + [x for m in team["modes"] for x in steps_in(team, m)]:
        used |= set(s.get("work", [])) | set(s.get("may_add", []))
    prompts = {r["prompt"] for r in team["roles"].values() if "prompt" in r} | ({team["shared_prompt"]} if "shared_prompt" in team else set())
    if "shared_prompt" in team and not (folder / team["shared_prompt"]).is_file():
        out.append(f"The shared prompt {team['shared_prompt']} does not exist.")
    for n, r in team["roles"].items():
        if ("prompt" in r) == ("program" in r):
            out.append(f"Role '{n}' must have either a 'prompt' (an agent) or a 'program' (a function in pack.py).")
        if "prompt" in r and not (folder / r["prompt"]).is_file():
            out.append(f"Role '{n}' points to the prompt {r['prompt']}, which does not exist.")
        if "prompt" in r and (".." in Path(r["prompt"]).parts or not r["prompt"].startswith("prompts/")):
            out.append(f"Role '{n}': the prompt {r['prompt']} must be a file in the team's prompts folder.")
        if "program" in r and not names.get(r["program"]):
            out.append(f"Role '{n}' names the program '{r['program']}', but pack.py has no such function.{_guess(r['program'], names)}")
        out += [f"Role '{n}' has the unknown tool '{t}'. The factory allows {', '.join(TOOLS)}." for t in r.get("tools", []) if t not in TOOLS]
        if "program" in r and r.get("reviews"):
            out.append(f"Role '{n}' is a program. Only an agent gives a verdict, so 'reviews' is wrong. A program is named under 'checks'.")
        if "program" in r and r.get("tools"):
            out.append(f"Role '{n}' is a program, so it cannot have agent tools.")
        if "prompt" in r and (r.get("writes") or r.get("write_limited")) and not {"Write", "Edit"} & set(r.get("tools", [])):
            out.append(f"Role '{n}' has files to write but no tool to write them.")
        if have := [k for k in WHOLE if k in r]:
            if "prompt" not in r or not r.get("reviews"):
                out.append(f"Role '{n}' has '{have[0]}', which only an agent with 'reviews' can have. For the others it stands in pack.py.")
            out += [f"Role '{n}' has '{have[0]}', so it also needs '{k}'." for k in WHOLE if k not in r]
            out += [f"Role '{n}' sees '{x}', but pack.py has no function see_{x}.{_guess('see_' + x, names)}" for x in r.get("sees", []) if not names.get(f"see_{x}")]
            more = [t for t in r.get("tools", []) if t not in ("Read", "Glob", "Grep")]
            if more and "beyond_reading" not in r:
                out.append(f"Role '{n}' reviews and may use {', '.join(more)}. A reviewer only reads. If it needs more, say why in 'beyond_reading'.")
            if "beyond_reading" in r and not more:
                out.append(f"Role '{n}' has 'beyond_reading', but it only reads.")
        if r.get("agent_code", "closed") not in ("closed", "online"):
            out.append(f"Role '{n}': 'agent_code' is 'closed' (a sandbox without network) or 'online', not '{r['agent_code']}'.")
        if r.get("agent_code") == "online" and "online" not in r:
            out.append(f"Role '{n}' runs code of agents online, so it needs 'online': what for, and what holds it.")
        if "online" in r and "offline" in r:
            out.append(f"Role '{n}' has both 'online' and 'offline'.")
        asks = [*CORE_QUESTIONS, *[q["id"] for q in team.get("questions", []) if isinstance(q, dict) and "id" in q]]
        if "after_yes" in r and r["after_yes"] not in asks:
            out.append(f"Role '{n}' waits for a yes to '{r['after_yes']}', but there is no such question.{_guess(r['after_yes'], asks)}")
        if n in used and "outside" in r:
            out.append(f"Role '{n}' works in a step, so 'outside' is wrong.")
        if n not in used and "outside" not in r:
            out.append(f"Role '{n}' works in no step. Put it into a step, or say with 'outside' who calls it.")
    for f in sorted((folder / "prompts").glob("*.md")) if (folder / "prompts").is_dir() else ():
        if f"prompts/{f.name}" not in prompts:
            out.append(f"No role uses the prompt prompts/{f.name}.")
    return out


def _steps(team, names):
    out, roles = [], team["roles"]
    ids = [s["id"] for s in team["steps"]]
    out += [f"Two steps are called '{i}'." for i in sorted({i for i in ids if ids.count(i) > 1})]
    if "lab" in ids:
        out.append("No step can be called 'lab': ways back use that word for the lab.")
    known = {k for r in roles.values() for k in r["records"]} | set(team["starts_with"])
    deciders = {g["decides"] for s in [team.get("lab", {}), *team["steps"]] for g in s.get("gate", []) if "decides" in g}
    for n, s in enumerate(team["steps"]):
        if "stage" not in s and not (s["id"].startswith(f"{n}-") and len(s["id"]) > len(f"{n}-")):
            out.append(f"Step '{s['id']}' is number {n}, so its id must start with '{n}-'. The core reads the order from it.")
        out += [f"Step '{s['id']}' names the mode '{m}', which the team does not have." for m in [*s.get("modes", []), *s.get("mode", {})] if m not in team["modes"]]
    for mode in team["modes"]:
        here = set(team["starts_with"])
        for s in ([{"id": "lab", **team["lab"]}] if "lab" in team else []) + steps_in(team, mode):
            at = "The lab" if s["id"] == "lab" and "lab" in team else f"Step '{s['id']}'"
            crew = s.get("work", []) + s.get("may_add", [])
            unknown = [w for w in crew if w not in roles]
            out += [f"{at} names the worker '{w}', but there is no role with that name.{_guess(w, roles)}" for w in unknown]
            if not crew and not s.get("owner") and not (at == "The lab" and s.get("code")):   # a lab may be code alone
                out.append(f"{at} has nobody who works and no owner who decides.")
            crew = [w for w in crew if w in roles]
            made = {k for w in crew for k in roles[w]["records"]}
            takes = s.get("takes", [])
            for k in takes:
                if k not in here:
                    out.append(f"{at} takes '{k}', but nothing before it hands that over.{_guess(k, here)}")
            for field, verb in (("makes", "must make"), ("checks", "needs the check"), ("carried_checks", "needs the check"), ("hands_over", "hands over")):
                out += [f"{at} {verb} '{k}', but nobody in this step makes it.{_guess(k, made)}" for k in s.get(field, []) if k not in made | set(takes)]
            out += [f"{at} judges '{k}', but no role makes such a record.{_guess(k, known)}" for k in s.get("judged", []) if k not in known]
            if s.get("verdict") and not any(roles[w]["as"] in JUDGES for w in crew):
                out.append(f"{at} needs the verdict {s['verdict']}, but no {' or '.join(JUDGES)} works in it.")
            if not any(roles[w].get("write_limited") for w in crew):
                globs = [g for w in crew for g in roles[w].get("writes", [])]
                out += [f"{at} must leave the file {f}, but nobody in it may write there." for f in s.get("files", []) if not any(fnmatch(f, g) for g in globs)]
            out += [f"{at} sets the limit '{k}', which is not under [limits].{_guess(k, team.get('limits', {}))}" for k in s.get("limits", {}) if k not in team.get("limits", {})]
            out += [f"{at} sets the limit '{k}' to something that is not a whole number." for k, v in s.get("limits", {}).items() if type(v) is not int]
            out += [f"{at} names the code '{f}', but pack.py has no such function.{_guess(f, names)}" for f in s.get("code", []) if not names.get(f)]
            for g in s.get("gate", []):
                out += _condition(at, g, crew, made, roles, names, deciders)
            if len(judges := {g["decides"] for g in s.get("gate", []) if "decides" in g}) > 1:
                out.append(f"{at}: {' and '.join(sorted(judges))} decide at the same gate. One review can be about several parts, so one alone decides.")
            if "gate" in s:
                kinds = [g["kind"] for g in s["gate"]]
                out += [f"{at} needs the check '{k}', but its gate has no such condition." for k in s.get("checks", []) if k not in [g.get("run") for g in s["gate"]]]
                out += [f"{at}: its gate and the field '{field}' do not say the same about a condition of kind {kind}." for field, kind in (("verdict", "review"), ("owner", "person")) if bool(s.get(field)) != (kind in kinds)]
            here |= set(s.get("hands_over", []))
    return list(dict.fromkeys(out))   # a step that is the same in both modes says it once


def _condition(at, g, crew, made, roles, names, deciders=()):
    """@relation(SF-LAB-015, scope=function)"""
    need = GATE_KINDS.get(g["kind"])
    if not need:
        return [f"{at} has a condition of kind '{g['kind']}'. A gate knows {', '.join(GATE_KINDS)}."]
    if need not in g:
        return [f"{at} has a condition of kind {g['kind']} without '{need}'."]
    out = [f"{at}: a condition of kind {g['kind']} has no '{f}'." for f in ("run", "agents", "decides", "later", "brief", "who") if f in g and f != need and not (g["kind"] == "review" and f in ("decides", "later", "brief"))]
    if g["kind"] == "review" and not g.get("brief", "").strip():
        out.append(f"{at} has a review without a 'brief': one text that tells all its reviewers what to look for here.")
    out += [f"{at} has a review with nobody in '{f}'." for f in ("agents", "later") if g["kind"] == "review" and g.get(f, [""]) == []]
    named = [*g.get("agents", []), *g.get("later", []), *([g["decides"]] if "decides" in g else [])]
    if lost := [w for w in named if w not in roles]:
        return out + [f"{at}: its gate names the agent '{w}', but there is no role with that name.{_guess(w, roles)}" for w in lost]
    if "decides" in g and roles[g["decides"]]["as"] not in JUDGES:
        out.append(f"{at}: '{g['decides']}' decides, so it must work as {' or '.join(JUDGES)}.")
    out += [f"{at}: '{w}' decides over reviews, so it cannot stand in 'agents' or 'later'. Else a gate could pass without a review." for w in [*g.get("agents", []), *g.get("later", [])]
            if w in deciders or roles[w]["as"] == "adjudicator"]
    if g["kind"] == "program" and g["run"] not in made | set(crew) and not names.get(g["run"]):
        out.append(f"{at}: its gate runs '{g['run']}', but that is no worker of this step and no function in pack.py.{_guess(g['run'], made | set(names))}")
    out += [f"{at}: its gate names the reviewer '{w}', who does not work in this step or does not review.{_guess(w, crew)}" for w in named
            if w not in crew or not (roles[w].get("reviews") or roles[w]["as"] in JUDGES)]
    return out + ([f"{at}: a condition waits for '{g['who']}'. It can be owner or expert."] if g.get("who", "owner") not in ("owner", "expert") else [])


def _back(team, names):
    out = []
    for i, b in enumerate(team.get("back", []), 1):
        at = f"Way back number {i} ({b['when']})"
        out += [f"{at} names the mode '{m}', which the team does not have." for m in b.get("modes", []) if m not in team["modes"]]
        if b.get("limit") and b["limit"] not in team.get("limits", {}):
            out.append(f"{at} counts against the limit '{b['limit']}', which is not under [limits].{_guess(b['limit'], team.get('limits', {}))}")
        if "code" in b and not names.get(b["code"]):
            out.append(f"{at} names the code '{b['code']}', but pack.py has no such function.{_guess(b['code'], names)}")
        for mode in b.get("modes", team["modes"]):
            if mode not in team["modes"]:
                continue
            steps = steps_in(team, mode)
            order = {s["id"]: n for n, s in enumerate(steps)}
            table = {s["id"]: s for s in steps}
            if "lab" in team:
                order["lab"], table["lab"] = -1, team["lab"]
            crew = lambda i: set(table[i].get("work", [])) | set(table[i].get("may_add", []))
            lost = [x for x in [*b["from"], *([b["to"]] if "to" in b else [])] if x not in order]
            if lost:
                out += [f"{at} leads {'to' if x == b.get('to') else 'from'} '{x}', but there is no such step in mode '{mode}'.{_guess(x, order)}" for x in lost]
                continue
            late = [x for x in b["from"] if "to" in b and order[x] < order[b["to"]]]
            out += [f"{at} leads from '{x}' forward to '{b['to']}'. A way back goes to an earlier step or stays in the same one." for x in late]
            who = set().union(*(crew(x) for x in b["from"]))
            out += [f"{at} is started by '{w}', who does not work in {', '.join(b['from'])}.{_guess(w, who)}" for w in b["by"] if w != "owner" and w not in who]
            for t in [b["to"]] if "to" in b else b["from"]:
                out += [f"{at} gives work to '{w}', who does not work in step '{t}'.{_guess(w, crew(t))}" for w in b.get("work", []) if w not in crew(t)]
    return list(dict.fromkeys(out))


def _questions(team, names):
    out, ids = [], [q["id"] for q in team.get("questions", [])]
    out += [f"Two questions are called '{i}'." for i in sorted({i for i in ids if ids.count(i) > 1})]
    known = {s["id"] for s in team["steps"]} | ({"lab"} if "lab" in team else set())
    for q in team.get("questions", []):
        at = f"Question '{q['id']}'"
        out += [f"{at} is asked in '{x}', but there is no such step.{_guess(x, known)}" for x in q.get("from", []) if x not in known]
        out += [f"{at} names the mode '{m}', which the team does not have." for m in q.get("modes", []) if m not in team["modes"]]
        if q["id"] in CORE_QUESTIONS:
            out.append(f"{at}: the core asks this for every team. Give the team's own question another id.")
        if "code" in q and not names.get(q["code"]):
            out.append(f"{at} names the code '{q['code']}', but pack.py has no such function.{_guess(q['code'], names)}")
    if any(q.get("judges") for q in team.get("questions", [])) and "sweep" not in names:
        out.append("A question goes to the AI judges, but pack.py does not define sweep, which starts them (hips.sweep).")
    return out


def _experts(team, folder):
    """EXPERTS in pack.py, read without running it: known workers and steps, and the same as `expert` of the roles."""
    text = (folder / "pack.py").read_text()
    node = next((n.value for n in ast.parse(text).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "EXPERTS" for t in n.targets)), None)
    said = {n: r["expert"] for n, r in team["roles"].items() if "expert" in r}
    if node is None:
        return [f"Role '{n}' has 'expert', but pack.py does not define EXPERTS." for n in said]
    try:
        x = ast.literal_eval(node)
        asks, reads = x["asks"], x.get("reads", [])
        if not asks or not all(isinstance(v, str) for v in [*asks, *asks.values(), *reads]) or isinstance(reads, str):
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError):
        return ['EXPERTS in pack.py must be written out, in the form {"asks": {"<worker>": "<step>"}, "reads": ["<worker>"]}, with at least one worker that asks.']
    out, roles = [f"EXPERTS has the unknown key '{k}'.{_guess(k, ('asks', 'reads', 'own_prompt'))}" for k in x if k not in ("asks", "reads", "own_prompt")], team["roles"]
    for w in [*asks, *reads]:
        if w not in roles:
            out.append(f"EXPERTS names the worker '{w}', but there is no role with that name.{_guess(w, roles)}")
        elif "program" in roles[w]:
            out.append(f"EXPERTS names '{w}', which is a program. Only an agent asks an expert or reads the cards.")
    for w, step in asks.items():
        if any(s.get("stage") == step and w in s.get("work", []) for s in team["steps"]):   # no gate there: the team holds the work and starts the round itself
            if "def cards_changed(" not in text:
                out.append(f"EXPERTS: '{w}' asks in '{step}', a stage without a gate. For that pack.py must define cards_changed.")
            continue
        for mode in team["modes"]:
            table = {s["id"]: s for s in steps_in(team, mode) if "stage" not in s}
            if step not in table:
                out.append(f"EXPERTS: '{w}' asks in '{step}', but there is no such step with a gate in mode '{mode}'.{_guess(step, table)}")
            elif w in roles and w not in table[step].get("work", []):
                out.append(f"EXPERTS: '{w}' asks in '{step}', but does not work there.{_guess(w, table[step].get('work', []))}")
    want = {**{w: "reads" for w in reads}, **{w: "asks" for w in asks}}
    out += [f"Role '{w}' must have expert = \"{want[w]}\", because EXPERTS in pack.py says so." if w in want else f"Role '{w}' has 'expert', but EXPERTS in pack.py does not name it."
            for w in roles if said.get(w) != want.get(w)]
    if x.get("own_prompt") and "experts.prompt(" not in text:
        out.append("EXPERTS says own_prompt, but build_prompt never calls experts.prompt, so nobody would see the cards.")
    return list(dict.fromkeys(out))


def _package(team):
    """@relation(SF-PRJ-001, scope=function)"""
    p = team.get("package")
    if p is None:
        return []
    out = [] if p.get("takes") or p.get("gives") else ["[package] names neither what the team takes nor what it gives. Leave the table out."]
    out += [f"[package]: '{k}' is no name of a package. Use small letters, digits and _." for k in [*p.get("takes", []), *([p["gives"]] if "gives" in p else [])] if not NAME.fullmatch(k)]
    if "gives" not in p:
        return out + [f"[package] has '{k}', but no 'gives'." for k in ("record", "files") if k in p]
    out += [f"[package] gives '{p['gives']}', so it needs '{k}'." for k in ("record", "files") if not p.get(k)]
    steps = [s for m in team["modes"] for s in steps_in(team, m)]
    made = {k for s in steps for w in s.get("work", []) + s.get("may_add", []) if w in team["roles"] for k in team["roles"][w]["records"]}
    if p.get("record") and p["record"] not in made:
        out.append(f"[package] sends the record '{p['record']}', but nobody in a step makes it.{_guess(p['record'], made)}")
    left = {f for s in steps for f in s.get("files", [])}
    for f in p.get("files", []):
        if any(c in f for c in "*?[") or f.startswith("/") or ".." in Path(f).parts:
            out.append(f"[package]: '{f}' must be the path of one file inside the project.")
        elif not any(fnmatch(f, g) for g in left):
            out.append(f"[package] sends the file {f}, but no step must leave it under 'files'.{_guess(f, left)}")
    return out


def package_of(name, root=None):
    """What a team takes and gives: {"takes": [...], "gives": ..., "record": ..., "files": [...]}. Empty when it says nothing."""
    f = folders(root).get(name)
    if not f:
        raise ValueError(f"there is no team '{name}'.{_guess(name, folders(root))}")
    return load(f).get("package", {})


def chain_problems(names, root=None):
    """Why these teams cannot work one after the other, as sentences. An empty list means they can.
    @relation(SF-PRJ-001, scope=function)"""
    out, before = [], None
    for n in names:
        try:
            p = package_of(n, root)
        except (ValueError, TeamError) as e:
            out.append(str(e))
            before = None
            continue
        if n not in startable(root):
            out.append(f"The team '{n}' has no lab that starts from a charter, so it cannot be a step of a project.")
        if before and not before[1]:
            out.append(f"The team '{before[0]}' gives no package, so no team can follow it.")
        elif before and before[1] not in p.get("takes", []):
            out.append(f"The team '{n}' does not take '{before[1]}', which the team '{before[0]}' gives. It takes {', '.join(p.get('takes', [])) or 'no package'}.")
        before = (n, p.get("gives"))
    return out


def _hooks(team, names):
    r = team["roles"].values()
    when = {"always": True, "program": any("program" in x for x in r), "steps": any("stage" not in s for s in team["steps"]), "lab": "lab" in team, "questions": bool(team.get("questions")),
            "signed": "confirmatory" in team["modes"] and any(s.get("owner") for s in steps_in(team, "confirmatory")),
            "read_limited": any(x.get("read_limited") for x in r), "write_limited": any(x.get("write_limited") for x in r)}
    out = [f"pack.py does not define {n}: {text}." for n, (need, text) in HOOKS.items() if when.get(need) and n not in names]
    if when["steps"] and team["steps"][0]["id"] != "0-question" and "FIRST_STAGE" not in names:
        out.append(f"pack.py does not define FIRST_STAGE. Without it a new project starts at '0-question', not at '{team['steps'][0]['id']}'.")
    return out


def described():
    """Every team for another program: its folder, its problems, team.toml as it stands, and the gate table of each mode."""
    out = []
    for n, f in folders().items():
        bad = problems(f)
        t = None if bad else load(f)
        out.append({"name": n, "folder": f"factory/packs/{n}", "problems": bad, "startable": n in startable(), "team": t,
                    "gates": {m: gate_table(t, m) for m in t["modes"]} if t else {}})
    return {"teams": out, "core_questions": CORE_QUESTIONS}


def find(name):
    """The folder of a team by its name, or a path to a team folder."""
    if f := folders().get(str(name)):
        return f
    if (Path(name) / "team.toml").is_file():
        return Path(name)
    raise SystemExit(f"there is no team '{name}'.{_guess(name, folders())}")


def main(action="list", paths=(), as_json=False):
    if action in ("show", "docs"):
        from . import profile, profile_text
        if action == "docs":
            print("\n".join(profile_text.write()))
            return 0
        if len(paths) != 1:
            raise SystemExit("factory teams show <team>")
        try:
            p = profile.profile(find(paths[0]))
        except TeamError as e:
            print(e)
            return 1
        print(json.dumps(p, indent=2) if as_json else profile_text.page(p))
        return 0
    if as_json:
        print(json.dumps(described(), indent=2))
        return 0
    rc = 0
    for f in [Path(p) for p in paths] or folders().values():
        try:
            t = load(f)
            if action == "check":
                from . import profile
                if bad := profile.lacks(f):
                    raise TeamError(f, bad)
        except TeamError as e:
            print(e)
            rc = 1
            continue
        if action == "check":
            print(f"{t['name']}: ok, {len(t['steps'])} steps, {len(t['roles'])} workers")
            continue
        agents = sum("prompt" in r for r in t["roles"].values())
        print(f"{t['name']}: {t['purpose']}\n  steps:   {', '.join(s['label'] for s in t['steps'])}\n"
              f"  workers: {agents} agent{'s' * (agents != 1)}, {len(t['roles']) - agents} program{'s' * (len(t['roles']) - agents != 1)}\n  start:   "
              + (f"FACTORY_PACK={t['name']}" if "stage" not in t["steps"][0] else "inside the factory of another team") + "\n")
    return rc
