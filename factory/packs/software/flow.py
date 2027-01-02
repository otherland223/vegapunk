"""How a software project works since December 2026: repairs beside the step (docs/software-lab/repairs.md).

state.py says which work may start. This module starts it, one job at a time, and writes down what came out of it. A job is one try:

    work, author   the maker, then the program's check. Only when both are good its commit comes to main
    check, review  the reviewers (for a package: the program runs its tests)
    whole, verify, release   the program, the reviewers and the adjudicator, for all of the product

The commits of a job stand on their own reference (refs/jobs/<id>), so main never holds work whose check has failed, and the next try
starts from there. Everything that happens becomes a fact (a record of kind `fact`), and nothing else decides what comes next.
"""
import copy
import functools
import hashlib
import json
import re
import time
from pathlib import PurePath

from ...core import db, hips, interviews, points, teams
from ...core.db import seg_match
from . import baseline, build, pack, parts, size, trace
from .state import GONE, KINDS, OPEN, ROUNDS, replay, rounds, task_key

NEW = True                      # projects start this way. The tests of the way before set it to False
STAGE_OF = {"requirement": "0-requirements", "offer": "1-design", "plan": "1-design", "test": "2-tests", "package": "3-build",
            "whole": "3-build", "verify": "4-verify", "release": "5-release"}
AUTHORS = {"requirement": ["requirements", "req_check"], "offer": ["design", "design_check"], "plan": ["design", "design_check"],
           "test": ["tests", "red_check"], "package": ["implement", "package_check"]}
BIG = {"whole": ["green_check"], "verify": ["verify_check", "verify"], "release": ["release", "release_check"]}   # then the reviewers of that stage
ITSELF = "this report"          # where a finding belongs that is about the paper of Verify or Release and about no part
LABELS = {"again": "try again with three new rounds", "aside": "set the requirements aside that need it", "design": "design again as a whole", "stop": "stop the project"}
EFFECTS = {"again": "The same work goes on, with the reasons why it failed.", "aside": "These requirements count as done, and the release names them as not met.",
           "design": "The project goes back to Design. All offers are made again.", "stop": "The project ends here. All records stay."}
LIMIT = {"again": "go on", "stop": "stop the project"}
NO_ERROR, ALLOW, REFUSE = "no error", "yes, this part may change too", "no, the round has failed"
REPORT_LEVEL = 2   # risk level of the decision about a report: a repair can be undone. What the owner asked for is 3 and always the owner's
SMALL = "a small error: a note for later work"
EACH, ALL, OWNER = "each report has its own answer", "an error in each of them", "only the owner can decide this"
RULE = ("This is about requirements. They say what the owner wants, and `owner_said` holds the owner's own words, the oldest first. They always win over an answer of a judge, of an agent and over a requirement, "
        "and the newest of them counts. It is an error when a requirement does not say what the owner said, or when the product would be wrong or could not be built or tested as it stands. "
        "It is `small` when it is true but the next author can decide it: a wording, a missing or old reference, a rare case. A small one is a note and no repair. More detail is no better: requirements say what the user gets, not how. "
        "The owner decides only when the repair would go against these words, would add or remove something that the owner asked for, or when the words leave open what is wanted and the difference matters to the owner. "
        "A detail that the owner did not speak about and that can be changed later is no question for the owner. In `owner_statement` quote the words you rely on exactly, or leave it empty when the owner said nothing about it.")


# ---- records ------------------------------------------------------------------------------------------------------------


def on(con, pid):
    return con.execute("SELECT 1 FROM events WHERE project=? AND kind='parts'", (pid,)).fetchone() is not None


def bodies(con, pid, kind):
    return [dict(json.loads(r["body"]), id=r["id"]) for r in pack.records(con, pid, kind)]


def note(con, pid, *facts):
    stage = con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0]
    for f in facts:
        pack.rec(con, pid, "fact", stage, f, None)


@functools.lru_cache(maxsize=4)
def replayed(rows):
    """One page or one tick asks several times. Nobody changes a state that `now` returned."""
    return replay({}, map(json.loads, rows))


def now(con, pid):
    return replayed(tuple(r["body"] for r in pack.records(con, pid, "fact")))


def project(con, pid):
    return con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()


def job_of(con, task):
    n = json.loads(task["input"] or "{}").get("job")
    return dict(json.loads(con.execute("SELECT body FROM records WHERE id=?", (n,)).fetchone()[0]), id=n) if n else None


def ref(job):
    return f"refs/jobs/{job['id']}"


def git(proj, *args, **k):
    from ...core.runner import git as run
    return run(proj["repo"], *args, **k)


def wishes(con, pid):
    """What was asked for and no accepted paper holds yet: {name: kind}."""
    done = {w for j in bodies(con, pid, "job_end") if j["outcome"] == "passed" for w in j["parts"]}
    return {f"wish {w['id']}": w["kind"] for w in bodies(con, pid, "wish") if f"wish {w['id']}" not in done}


def content(con, proj, made=()):
    now_ = parts.of_main(con, proj, wishes=wishes(con, proj["id"]))
    return {"type": "content", "parts": now_, "made": sorted(set(made) & set(now_))}


def begin(con, pid):
    """The project works this way from now on."""
    db.event(con, "parts", pid)
    note(con, pid, content(con, project(con, pid)))


def switch(con, pid, writer):
    """The owner's command for a project that was started before: only in Requirements and while no task runs. A change that waits in the
    queue becomes a wish, so it is not lost.

    @relation(SF-LAB-010, scope=function)"""
    from ...core.owner_actions import is_owner, owner_writer_refusal
    con.execute("BEGIN IMMEDIATE")
    try:
        proj = project(con, pid)
        why = owner_writer_refusal(writer) or ("" if is_owner(writer) else "only the owner switches a project") or \
            ("no such project" if not proj or pack.is_lab(proj) or proj["pack"] not in (None, pack.NAME) else
             "the project works this way already" if on(con, pid) else
             "its tests have no ids" if not pack.test_ids(con, pid) else
             f"the project is {proj['status']}" if proj["status"] in ("stopped", "dropped", "reported") else
             f"the project is in {proj['stage']}: only a project in Requirements can be switched" if proj["stage"] != pack.FIRST_STAGE else
             "a task of this project is running: wait until it ends" if con.execute("SELECT 1 FROM tasks WHERE project=? AND status='running'", (pid,)).fetchone() else "")
        if why:
            con.execute("ROLLBACK")
            return {"status": "refused", "why": why}
        queued = con.execute("SELECT type, input FROM tasks WHERE project=? AND status IN ('queued','ready','hold','quarantine') AND COALESCE(created_by,'') NOT LIKE 'hip:%'", (pid,)).fetchall()
        asked = [json.loads(t["input"] or "{}") for t in queued if t["type"] == "requirements"]
        con.execute("UPDATE tasks SET status='cancelled', note='the project works with repairs now' WHERE project=? AND status IN ('queued','ready','hold','quarantine') "
                    "AND COALESCE(created_by,'') NOT LIKE 'hip:%'", (pid,))
        for r, b in list(hips.open_points(con, pid)):
            if b.get("action") in (*pack.DECIDES, "round_limit") or str(b.get("action")).startswith("idle:") or b.get("type") == "conflict":
                settle(con, r["id"], b, "settled: the project works with repairs now")
                con.execute("UPDATE tasks SET status='cancelled', note='its question is settled' WHERE created_by=? AND status IN ('queued','ready','hold','quarantine')", (f"hip:{r['id']}",))
                held = b.get("planned") or {}   # a project that hangs keeps there what it wanted to do next
                asked += [b.get("planned_round") or {}, {held.get("why", "fix"): held.get("payload")}]
        for inp in asked:
            if why := {k: inp[k] for k in ("review", "fix", "output_check_failed") if inp.get(k)}:
                pack.rec(con, pid, "wish", pack.FIRST_STAGE, {"kind": "requirement", "evidence": why}, None)
        begin(con, pid)
        keep_findings(con, pid)
        db.event(con, "switched", pid, writer=writer)
        con.execute("COMMIT")
        return {"status": "applied", "project": pid, "state": parts.line(now(con, pid))}
    except Exception:
        con.execute("ROLLBACK")
        raise


def keep_findings(con, pid):
    """The small findings that the last accepted review of the requirements confirmed, before the project worked this way. Factories before
    2026-12-30 did not write them down for the next author. Safe to call again.

    @relation(SF-LAB-010, SF-REV-006, scope=function)"""
    began = con.execute("SELECT MIN(created) FROM events WHERE project=? AND kind='parts'", (pid,)).fetchone()[0]
    old = [json.loads(r["body"]) for r in pack.records(con, pid, "verdict", pack.FIRST_STAGE) if r["created"] <= began]
    small = next((v["upheld"] for v in reversed(old) if v["verdict"] == "ACCEPT"), [])
    if small and all(c["conditions"] != small for c in bodies(con, pid, "carried")):
        pack.carry_small(con, pid, pack.FIRST_STAGE, small, None)


def old_questions(con, proj, s):
    """Questions of a project that went to the owner before the judges could decide them: about errors in requirements.
    They go to the judges now, if the line of the owner allows it.

    @relation(SF-LAB-012, scope=function)"""
    pid = proj["id"]
    if hips.judge_level(con, pid) < REPORT_LEVEL:
        return s
    for r, b in list(hips.open_points(con, pid)):
        if b.get("panel") or b.get("owner_rule") or b.get("because"):
            continue
        if b.get("action") == "report" and b.get("owner_only") and s.reports[b["report"]]["status"] == "owner":
            settle(con, r["id"], b, "settled: the judges decide this now")
            there = [p for p in b["named"][b["options"][0]] if s.version.get(p)]
            note(con, pid, {"type": "report", "id": b["report"], "parts": there, "how": "judged"} if there else {"type": "answer", "question": f"report:{b['report']}", "choice": "none"})
    return now(con, pid)


# ---- what starts next -----------------------------------------------------------------------------------------------------


def step(con, proj):
    """For lifecycle: ask what has to be asked, then start the next job when none is on its way. Never silent: with nothing to do and nobody
    asked, the program reports its own error.

    @relation(SF-LAB-010, SF-LAB-011, scope=function)"""
    pid = proj["id"]
    if pack.is_lab(proj) or not on(con, pid):
        return False
    s = now(con, pid)
    usd, since = baseline.money_limit(con, pid)
    if usd is not None and not s.halted and baseline.spent(con, pid)[0] >= usd:
        note(con, pid, {"type": "limit"})
        s = now(con, pid)
    keep_findings(con, pid)
    s = old_questions(con, proj, s)
    s = cancelled(con, proj, s)
    s = cut(con, proj, s)
    enter(con, proj, s)
    ask(con, proj, s)
    s = ask_about_requirements(con, proj, s)
    for r in bodies(con, pid, "report"):   # those that waited for this stage
        if not r.get("joins") and undecided(s, r["id"]) and not only_requirements(s, r["parts"]):
            ask_about(con, proj, s, r["id"], [p for p in r["parts"] if p in s.project], r["evidence"], r["by"], None, False)
            s = now(con, pid)
    if any(not str(t).startswith("judge/") for t in s.running):
        return True
    job = choose(con, proj, s)
    if job:
        start(con, proj, s, **job)
    elif not s.running and not list(hips.open_points(con, pid)) and not held_by_interview(con, proj):
        point(con, proj, None, points.memo(
            "The program finds no work that can start, no question and no release. This is an error of the program itself.", "Look again, or stop the project?",
            f"All of project {pid}.", {"look again": "The state is worked out once more.", LABELS["stop"]: EFFECTS["stop"]}, "look again",
            "The cause has to be found in the records.", "The project stands still."), {"action": "silent", "importance": 3, "blocking": True, "short": f"{proj['title'][:50]}: the program does not know how to go on", "owner_only": True})
    return True


def cancelled(con, proj, s):
    """A job of which somebody cancelled a task can never end by itself: what comes after that task waits for it. So the job is over as a
    lost try, and the same work starts again. The third one in a row asks the owner.

    @relation(SF-LAB-010, scope=function)"""
    for n in sorted({int(str(t).split("/")[0]) for t in s.running if not str(t).startswith("judge/")}):
        tasks = con.execute("SELECT type, status FROM tasks WHERE project=? AND created_by=?", (proj["id"], f"job {n}")).fetchall()
        gone = [t["type"] for t in tasks if t["status"] == "cancelled"]
        if gone and not {t["status"] for t in tasks} & {"running", "hold", "quarantine"}:
            end(con, proj, dict(next(j for j in bodies(con, proj["id"], "job") if j["id"] == n), project=proj["id"]), "lost", f"the task {', '.join(gone)} was cancelled")
    return now(con, proj["id"])


def undecided(s, rid):
    """Nobody has been asked about this report yet, and it does not wait for the next stage."""
    r = s.reports[rid]
    return r["status"] == "report" and f"judge/{rid}" not in s.running and not s.held(r)


def cut(con, proj, s):
    """The gate of Requirements has a condition on their size (pack.too_large). When it fails, their author has the duty to cut them: all
    of them need work, and what was reported about them ends in this round.

    @relation(SF-LAB-014, scope=function)"""
    pid = proj["id"]
    reqs = [p for p in s.order if s.project[p]["kind"] == "requirement" and p not in s.aside]
    if s.step or s.ended or s.stopped() or not reqs or not all(s.version[p] for p in reqs) or not pack.too_large(con, pid) or \
            con.execute("SELECT 1 FROM tasks WHERE project=? AND status='running'", (pid,)).fetchone():
        return s
    ours = [r for r in bodies(con, pid, "report") if not r.get("joins") and s.reports[r["id"]]["status"] in ("report", "decided", "asked", "more") and only_requirements(s, r["parts"])]
    if any(r["by"] == "owner" for r in ours):   # first what the owner wants
        return s
    for n in sorted({int(str(t).split("/")[0]) for t in s.running if not str(t).startswith("judge/")}):   # a repair that has not begun
        if con.execute("SELECT 1 FROM tasks WHERE project=? AND created_by=? AND status NOT IN ('queued','ready')", (pid, f"job {n}")).fetchone():
            return s
        end(con, proj, dict(next(j for j in bodies(con, pid, "job") if j["id"] == n), project=pid), "lost", "the requirements are cut first")
    ids = {r["id"] for r in ours}
    settle_questions(con, pid, ids, "settled: the requirements are cut, and their author gets this error")
    for r, b in list(hips.open_points(con, pid)):   # a held judge of such a question is cancelled too
        held = re.fullmatch(r"task_hold:(\d+)", b.get("action") or "")
        if held and con.execute("SELECT 1 FROM tasks WHERE id=? AND status='cancelled'", (int(held[1]),)).fetchone():
            settle(con, r["id"], b, "settled: the task is not needed any more")
    note(con, pid, {"type": "cut", "reports": sorted(ids)})
    db.event(con, "requirements_cut", pid, size=pack.size_now(con, pid), reports=sorted(ids))
    return now(con, pid)


def settle_questions(con, pid, ids, answer):
    """The questions about these reports end, with the judges that wait for them."""
    for r, b in list(hips.open_points(con, pid)):
        if b.get("action") == "report" and not b.get("because") and ids & {b.get("report"), *b.get("reports", [])}:
            settle(con, r["id"], b, answer)
            con.execute("UPDATE tasks SET status='cancelled', note='its question is settled' WHERE created_by=? AND status IN ('queued','ready','hold','quarantine')", (f"hip:{r['id']}",))


def last_cut(con, pid):
    """The newest cut: {"id", "reports", "done": the number of the job that made it, or None}."""
    c = next((f for f in reversed(bodies(con, pid, "fact")) if f["type"] == "cut"), None)
    return c and {**c, "done": next((j["job"] for j in bodies(con, pid, "job_end") if j.get("cut") == c["id"] and j["outcome"] == "passed"), None)}


def before_cut(con, pid, c):
    return [json.loads(r["body"]) for r in pack.records(con, pid, "requirements") if r["id"] < c["id"]][-1]["requirements"]


def enter(con, proj, s):
    stage = pack.STAGE_ORDER[s.step]
    if proj["stage"] != stage and proj["stage"] in pack.STAGE_ORDER:
        con.execute("UPDATE projects SET stage=? WHERE id=?", (stage, proj["id"]))
        db.event(con, "advanced", proj["id"], frm=proj["stage"], to=stage, by="flow")


def held_by_interview(con, proj):
    """The first stage that waits for a talk with an expert or a decision about a card. Nothing of a later stage starts before."""
    return next((st for st in pack.STAGE_ORDER if interviews.gate_reasons(con, proj, st)), None)


def choose(con, proj, s):
    """The next job, or None: repairs first, then the papers in their order, for each its makers before its reviewers. What is ready together
    and has one maker is one job."""
    wall = held_by_interview(con, proj)
    late = lambda kind: wall is not None and pack.stage_index(STAGE_OF[kind]) > pack.stage_index(wall)
    ready = s.ready()
    kind_of = lambda t: s.project[t["part"]]["kind"]
    for t in ready:
        if t["kind"] in ("author", "review") and not late(kind_of(t)):
            return {"kind": t["kind"], "group": kind_of(t), "names": together(s, t), "report": t["target"]}
    # its maker reported an error: first the decision. A paper does not wait for the owner: when he answers, that is a repair
    waiting = {p for r in bodies(con, proj["id"], "report") if r.get("maker") for p in r["maker"]
               if s.reports[r["id"]]["status"] == "report" and not s.held(s.reports[r["id"]]) or s.reports[r["id"]]["status"] == "owner" and s.project.get(p, {}).get("kind") == "package"}
    first_plan = [p for p in s.plans if s.version[p] is None and any(s.parts[q] not in ("finished", "set aside") for q in s.order if s.project[q]["kind"] == "requirement")]
    for group in (("requirement",), ("offer", "plan"), ("test",), ("package",)):
        for kind in ("work", "check"):
            mine = [t["part"] for t in ready if t["kind"] == kind and kind_of(t) in group and not late(kind_of(t))
                    and t["part"] not in waiting and t["part"] not in first_plan]   # the first plan comes with the offers
            if mine:
                return {"kind": kind, "group": group[0], "names": mine[:1] if (kind, group[0]) == ("work", "package") else mine}
    for t in ready:
        if t["kind"] in ("whole", "verify") and not late(t["kind"]):
            return {"kind": t["kind"], "group": t["kind"], "names": []}
    if s.releasable() and wall is None and not blocking(con, proj["id"]):
        return {"kind": "release", "group": "release", "names": []}
    return None


def together(s, t):
    """The parts of a repair that one author or one review takes together: papers of the same kind that are as far as this one."""
    r, kind = s.reports[t["target"]], s.project[t["part"]]["kind"]
    if kind == "package":
        return [t["part"]]
    return [p for p in s.order if p in r["parts"] and s.project[p]["kind"] == kind and p not in r["proved"] and p not in s.aside and s.free(p, s.parts)
            and (p in r["written"]) == (t["kind"] == "review")]


def blocking(con, pid):
    return any(b.get("blocking") or b.get("action") == "hip" for r, b in hips.open_points(con, pid))


def proved_once(con, pid, names):
    done = {p for j in bodies(con, pid, "job_end") if j["outcome"] == "passed" and j["kind"] in ("check", "review") for p in j["parts"]}
    return set(names) <= done


def kinds_of(con, pid, group, names):
    """The kinds of the parts of a job. Offers and the plan are often in one job, whose group is then "offer"."""
    known = now(con, pid).project if names else {}
    return {known[p]["kind"] for p in names if p in known} or ({group} if group in AUTHORS else {"product"})


def plan_of(con, proj, kind, group, names):
    """The tasks of a job: its author and the programs, or the reviewers of all conditions of the gate that are about its parts.

    @relation(SF-LAB-016, scope=function)"""
    if kind in BIG:
        return BIG[kind] + pack.review_tasks(STAGE_OF[kind])
    if kind in ("work", "author"):
        survey = [] if group != "requirement" or pack.newest(con, proj["id"], "survey")[0] else ["survey"]
        return survey + AUTHORS[group]
    if (kind, group) == ("check", "package"):
        return ["package_check"]
    known = now(con, proj["id"]).project
    mine = lambda gate: [p for p in names if p not in known or known[p]["kind"] in gate.get("of", [])]
    return teams.reviewers(pack.reviews_at(STAGE_OF[group], kinds_of(con, proj["id"], group, names)), passed=lambda gate: proved_once(con, proj["id"], mine(gate)))


def start(con, proj, s, kind, group, names, report=None):
    pid, stage = proj["id"], STAGE_OF[group]
    types = plan_of(con, proj, kind, group, names)
    head = git(proj, "rev-parse", "HEAD").stdout.strip()
    earlier = [j for j in bodies(con, pid, "job_end") if j["kind"] == kind and (j["parts"], j["report"]) == (names, report)]
    tries = len(earlier) + 1
    c = last_cut(con, pid) if (kind, group) == ("work", "requirement") else None
    base, on_with = head, None
    if kind in ("work", "author", "release") and earlier and earlier[-1]["outcome"] != "passed":   # the next try goes on from the last one
        if base := joined(proj, f"refs/jobs/{earlier[-1]['job']}"):
            on_with = earlier[-1]["job"]
        base = base or head
    job = {"kind": kind, "group": group, "parts": names, "report": report, "try": tries, "start": head, **({"cut": c["id"]} if c and not c["done"] else {}), **({"goes_on": on_with} if on_with else {})}
    job["id"] = pack.rec(con, pid, "job", stage, job, None)
    git(proj, "update-ref", ref(job), base)
    note(con, pid, *({"type": "start", "task": f"{job['id']}/{p or kind}", "kind": kind, "target": (report if report else p) or kind, "part": p} for p in names or [None]))
    inp = {"job": job["id"], "round": job["id"]}
    if group == "package" and kind != "whole":
        inp["wp_index"] = [w["id"] for w in pack.design_of(con, pid)["work_packages"]].index(names[0])
    before = None
    for i, t in enumerate(types):
        before = con.execute("INSERT INTO tasks(project, type, stage, input, depends_on, created_by, created) VALUES(?,?,?,?,?,?,?)",
                             (pid, t, stage, json.dumps(inp), json.dumps([before]) if before else None, f"job {job['id']}", time.time() + i * 1e-4)).lastrowid


# ---- main --------------------------------------------------------------------------------------------------------------------


def joined(proj, tip):
    """A commit with main and this work, or None when both changed the same lines."""
    head, tip = git(proj, "rev-parse", "HEAD").stdout.strip(), git(proj, "rev-parse", "--verify", "-q", tip, check=False).stdout.strip()
    if not tip or git(proj, "merge-base", "--is-ancestor", tip, head, check=False).returncode == 0:
        return head if tip else None
    if git(proj, "merge-base", "--is-ancestor", head, tip, check=False).returncode == 0:
        return tip
    tree = git(proj, "merge-tree", "--write-tree", head, tip, check=False)
    return git(proj, "commit-tree", tree.stdout.split("\n")[0], "-p", head, "-p", tip, "-m", "main and the work of a job").stdout.strip() if tree.returncode == 0 else None


def land(proj, job):
    """Main takes the work of a job over. Returns why not, or ""."""
    new = joined(proj, ref(job))
    if not new:
        return "main has changed the same lines in the meantime"
    return "" if git(proj, "merge", "--ff-only", "-q", new, check=False).returncode == 0 else "main cannot take the commit over"


# ---- the rules of one run -----------------------------------------------------------------------------------------------------


def makes(job, d, part):
    """True when this job may write the files of this part. A job for a part that does not exist yet may change every part of its kind:
    a new requirement can change an offer. Nobody relies on such a part before it has a new proof."""
    if job["kind"] not in ("work", "author"):
        return False
    group = ("offer", "plan") if job["group"] in ("offer", "plan") else (job["group"],)
    return part in job["parts"] or d["kind"] in group and any(open_part(p) for p in job["parts"])


def open_part(p):
    return p in ("requirements", "offers") or p.startswith(("wish ", "offer for ", "test of "))


def locks(proj, s, job):
    """{file: hash} of every finished paper and test that this job does not make.

    @relation(SF-LAB-011, SF-BLD-004, scope=function)"""
    free = {f for p, d in s.project.items() if makes(job, d, p) for f in d["files"]}
    held = {f for d in s.project.values() if d["kind"] in ("offer", "plan", "test") for f in d["files"]} - free | {"docs/expert/cards.md"}
    files = build.commit_files(proj["repo"], ref(job), [re.sub(r"([*?\[])", r"[\1]", f) for f in held])
    return {f: hashlib.sha256(blob).hexdigest() for f, (mode, blob) in files.items()}


def run_rules(con, proj, task, tt):
    """For the core: where a run starts, where its commit goes, what is locked and what it has to answer."""
    if not on(con, proj["id"]):
        return None
    if task["type"] in hips.TASK_TYPES:
        form, body = tt["schema"], panel_point(con, json.loads(task["input"]))
        return {"base": git(proj, "rev-parse", "HEAD").stdout.strip(), "onto": None, "locks": {}, "schema": panel_form(form, body)} if body else None
    job = job_of(con, task)
    if not job:
        return None
    s = now(con, proj["id"])
    return {"base": git(proj, "rev-parse", ref(job)).stdout.strip(), "onto": ref(job), "locks": locks(proj, s, job), "schema": schema(s, job, task["type"], tt["schema"])}


def other_turns(s, job):
    """The parts of the same repair that still have their own turn: in a repair each part has its own author and review."""
    r = s.reports.get(job.get("report"))
    return [p for p in dict.fromkeys(r["parts"]) if p not in job["parts"] and p not in r["proved"] and p in s.project and p not in s.aside] if r and r["status"] in OPEN else []


def found_before(ends, job):
    """What the reviewers of another part of this repair found in the parts of this job."""
    return [finding(f) for j in ends if j["report"] == job["report"] for f in j.get("left", []) if f["part"] in job["parts"]]


def schema(s, job, tt, old):
    """The result form of an agent with what the new way needs: errors in finished parts, one more part for a repair, and the part of each finding."""
    if pack.TASK_TYPES[tt].get("runner_task"):
        return old
    new = copy.deepcopy(old)
    props = new["properties"]
    ids = {"type": "string", "enum": sorted(s.project)}
    evidence = pack.HIP["properties"]["evidence"]
    props["reports"] = {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": {
        "parts": {"type": "array", "items": ids, "minItems": 1}, "severity": pack.FINDING["properties"]["severity"], "error": pack.S, "evidence": dict(evidence, minItems=1)}, "required": ["parts", "severity", "error", "evidence"]}}
    if "hips" in props:
        props["hips"]["items"]["properties"]["parts"] = {"type": "array", "items": ids}
    if tt == "implement":
        del props["design_conflicts"]
        new["required"] = [x for x in new["required"] if x != "design_conflicts"]
    if job["kind"] == "author" and (free := sorted(set(s.project) - set(job["parts"]) - set(other_turns(s, job)))):
        props["more"] = {"type": "object", "additionalProperties": False, "properties": {"part": {"type": "string", "enum": free}, "why": pack.S}, "required": ["part", "why"]}
    if job.get("cut") and tt == "requirements":
        props.update(size.FORM)
        new["required"] = new["required"] + sorted(size.FORM)
    own = {"type": "string", "enum": sorted(s.project) + ([ITSELF] if job["kind"] in ("verify", "release") else [])}
    for lst in ("findings", "upheld", "residuals"):
        if lst in props:
            item = props[lst]["items"]
            item["properties"]["part"] = own
            item["required"] = item["required"] + ["part"]
    return new


def write_scope(con, proj, task, tt):
    if task["type"] in ("red_check", "package_check") and (job := job_of(con, task)):
        return tt["scope"] + tidy_files(con, proj, task, job, now(con, proj["id"]))
    return tt["scope"] + [f"{parts.OFFERS}/WP-*.md"] if task["type"] == "design" else None


# ---- what a run sees -------------------------------------------------------------------------------------------------------------


def draft(con, job, kind):
    """What the author of this job wrote and nobody has accepted yet, else the accepted paper."""
    mine = [d for d in bodies(con, job["project"], "draft") if d["job"] == job["id"] and d["kind"] == kind]
    return mine[-1]["body"] if mine else pack.newest(con, job["project"], kind)[1]


def difference(proj, s, since, to, names):
    files = sorted({f for p in names if p in s.project for f in s.project[p]["files"]})
    return git(proj, "diff", since, to, "--", *files).stdout[:60000] if files else ""


def before_removal(con, pid, job):
    """The commit from which the last author of this kind of paper started."""
    start = {j["id"]: j["start"] for j in bodies(con, pid, "job")}
    return [start[j["job"]] for j in bodies(con, pid, "job_end") if j["kind"] in ("work", "author") and j["group"] == job["group"] and j["outcome"] == "passed"][-1]


def what_to_review(con, proj, s, job, judged):
    """For each part the difference since its last review: in its own files, and in those it depends on. Without one it is reviewed in full.
    Tries that failed in the check of the program had no review.

    @relation(SF-REV-007, scope=function)"""
    pid, shown = proj["id"], {}
    c = last_cut(con, pid) if job["group"] == "requirement" else None
    if c and c["done"] and not any(j["reviewed"] and j["group"] == "requirement" and j["job"] > c["done"] for j in bodies(con, pid, "job_end")):
        # the first review after it: everything may have moved, and no difference of one part tells it
        there = [p for p in job["parts"] if s.version.get(p) not in (None, GONE)]
        fact = pack.size_now(con, pid)
        over = {"size": fact, "rule": "The requirements are over the limit, and the program does not have them cut again: that happens once for each charter. So you judge it now, once: "
                "is what is left needed? If it can still be merged or is design, that is one major finding, \"too detailed\". If all of it is needed, say so in `handoff`."}
        return {**({"still_too_large": over} if fact["too_large"] else {}), "first_review": {"parts": there, "rule": "Review these in full."}, "the_cut": {"before": before_cut(con, pid, c), "removed": [p for p in job["parts"] if p not in there],
                "rule": "The author has cut the requirements, because they were too large. Compare with `before`. Is something gone that the owner asked for, and nobody named it for the designer? That is a major finding. "
                        "A detail that is design, or two requirements that became one, is no loss. Are they still too detailed? That is one major finding too."}}

    def once(text, p):   # several requirements share one file: its difference stands there once
        first = shown.setdefault(text, p) if text else p
        return text if first == p else f"the same text as at {first}"
    changed, full, gone = [], [], [p for p in job["parts"] if s.version.get(p) == GONE]
    for p in [p for p in job["parts"] if p in s.project]:
        last = [j for j in judged if p in j["parts"] and (p not in gone or j["outcome"] == "passed")][-1:]
        since = last[0]["commit"] if last else before_removal(con, proj["id"], job) if p in gone else None
        own = since and difference(proj, s, since, ref(job), [p])
        below = since and difference(proj, s, since, ref(job), s.project[p]["depends"])
        if own or below:
            changed.append({"part": p, "found_then": last[0].get("upheld") or [] if last else [], "difference": once(own, p), "difference_of_what_it_depends_on": once(below, p)})
        else:   # never reviewed, or what changed is in no file, like the entry of a work package
            full.append(p)
    return {**({"changed_since_the_last_review": {"parts": changed, "rule": "Judge the differences and what follows from them, also for a part that has not changed itself: does it still fit what it "
                                                  "depends on? Say of each earlier finding whether it is repaired."}} if changed else {}),
            **({"first_review": {"parts": full, "rule": "Review these in full."}} if full or not job["parts"] else {}),
            **({"removed": {"parts": gone, "rule": "Their author removed these parts. Is less verified or required than before? If yes, and nobody asked for it, that is a major finding."}} if gone else {})}


def check_of(con, pid, job):
    """The newest check of the packages of a job. The checks of the other parts name no parts."""
    found = [c for c in bodies(con, pid, "package_check") if set(c["packages"]) & set(job["parts"])]
    return dict(found[-1], about="only the packages that it names: the program checks the whole product again when all its parts are finished") if found else None


def context(con, proj, task, ctx):
    """Changes the context of a run (pack.build_prompt) to what its job is about.

    @relation(SF-LAB-011, SF-REV-007, scope=function)"""
    pid, tt = proj["id"], task["type"]
    job = dict(job_of(con, task), project=pid)
    s, ends = now(con, pid), bodies(con, pid, "job_end")
    ctx["input"] = {"job": job["id"]}
    ctx["your_job"] = {"parts": job["parts"] or "the whole product", "try": job["try"], "in_a_repair": bool(job["report"])}
    if others := other_turns(s, job):
        ctx["your_job"]["other_parts_of_this_repair"] = {"parts": others, "rule": "Each of these parts has its own turn with its own author and review. Work on your own parts only and judge them only. What is still wrong in the others is known and is no error of yours. Do not report it again."}
    mine = [j for j in ends if (set(j["parts"]) & set(job["parts"]) if job["parts"] else j["kind"] == job["kind"])]
    for old in ("revision_round", "open_design_conflicts", "open_design_conflicts_rule", "last_check", "check_evidence"):
        ctx.pop(old, None)
    if tt in pack.AUTHOR.values():
        since = max([j["id"] for j in mine if j["outcome"] == "passed" and j["kind"] not in ("work", "author")], default=0)
        if why := [{"try": j["try"], "why": j["why"]} for j in mine if j["id"] > since and j["outcome"] in ("failed", "lost")][-3:]:
            ctx["why_it_failed"] = why
        asked = [w["evidence"] for w in bodies(con, pid, "wish") if f"wish {w['id']}" in job["parts"]]
        if job["report"]:
            asked += [r["evidence"] for r in bodies(con, pid, "report") if job["report"] in (r["id"], r.get("joins"))] + found_before(ends, job)
        if job.get("cut"):
            c = last_cut(con, pid)
            asked += [r["evidence"] for r in bodies(con, pid, "report") if {r["id"], r.get("joins")} & set(c["reports"])]
            charter = pack.charter_text(con, pid)
            ctx["the_cut"] = {"rule": size.RULE, "size": pack.size_now(con, pid), "charter_points": size.points(charter)}
        if asked:
            ctx["what_to_repair"] = asked
        if tt == "requirements":
            ctx["size"] = pack.size_now(con, pid)
        if tt == "design" and (was := pack.design_of(con, pid)):
            was = design_so_far(con, proj, s, job)
            may = [p for p, d in s.project.items() if d["kind"] in ("offer", "plan") and (s.version[p] or p == parts.PLAN) and makes(job, d, p)]
            ctx["you_may_change"] = {"parts": may, "files": sorted({"docs/design.md"} | {f for p in may for f in s.project[p]["files"]}), "rule": "These files exist and are open for you, and a new package gets a new page. All others are locked."}
            ctx["accepted_entries"] = {"work_packages": [w for w in was["work_packages"] if f"offer:{w['id']}" in may or f"offer:{w['id']}" not in s.project], "test_globs": was["test_globs"], "toolchain": was.get("toolchain"),
                                       **({"verification_plan": was.get("verification_plan", [])} if parts.PLAN in may else {}),
                                       "rule": "Return only the entries that you change or add. The program keeps all others as they are. What you return for a requirement in `trace`, `deferred` or "
                                               "`verification_plan` takes the place of all its entries there, so return all checks of a requirement together. `work_packages` holds at least one entry, also when it stays the same."}
        if tt == "implement" and (last := [c for c in bodies(con, pid, "package_check") if job["parts"][0] in c["packages"]]) and not last[-1]["all_pass"]:
            ctx["last_check"] = last[-1]
        if tt == "implement":
            ctx["frozen_files"] = sorted(locks(proj, s, job))
    if tt in pack.REVIEWING:
        if job["group"] == "package" and "check" in pack.sees(tt):   # the last check of the whole product was before this change
            ctx["check"] = check_of(con, pid, job) or {"note": "These packages have no check yet. The program checks the whole product when all its parts are finished."}
        ctx.update(what_to_review(con, proj, s, job, [j for j in mine if j["reviewed"]]))
        if job["report"]:
            ctx["the_error"] = [r["evidence"] for r in bodies(con, pid, "report") if job["report"] in (r["id"], r.get("joins"))] + found_before(ends, job)
    return ctx


def runner_context(con, proj, task, ctx):
    """The same for the program's own checks."""
    pid = proj["id"]
    job = dict(job_of(con, task), project=pid)
    s = now(con, pid)
    ctx["requirements"], ctx["design"] = draft(con, job, "requirements"), draft(con, job, "design") or {}
    reqs = (ctx["requirements"] or {}).get("requirements", [])
    if task["type"] == "req_check":
        ctx["charter"] = pack.charter_text(con, pid)
        if job.get("cut"):
            ctx["before_the_cut"] = before_cut(con, pid, last_cut(con, pid))
    ctx["must_all"] = [r["id"] for r in reqs if r["priority"] == "MUST"]
    ctx["must"] = [r for r in ctx["must_all"] if r not in ctx["deferred_ok"] and next(x for x in reqs if x["id"] == r)["verification"] == "test"]
    if task["type"] == "red_check":
        ctx["reopened"] = any(s.version[p] for p in s.order if s.project[p]["kind"] == "package")   # code exists: a repaired test may pass at once
        if job.get("start") and any(s.version[p] for p in s.order if p.startswith("test:") and p not in job["parts"]):   # other parts have their tests: their errors are not of this job
            ctx["job_start"], ctx["own_tests"] = {"repo": proj["repo"], "commit": job["start"]}, sorted({f for p in job["parts"] if p in s.project for f in s.project[p]["files"]})
        ctx["design"] = dict(ctx["design"], work_packages=[w for w in ctx["design"]["work_packages"] if w["id"] not in s.aside])
    ctx["offers"] = True   # each package has a page for what it offers
    if task["type"] == "design_check" and not any(open_part(p) for p in job["parts"]):
        # a repair, or the plan alone: what was missing before and is another part's work does not fail it
        ctx["design_before"], ctx["asked_for"] = pack.design_of(con, pid), ["plan"] if parts.PLAN in job["parts"] else []
    if files := tidy_files(con, proj, task, job, s):
        ctx["tidy"] = files
    if s.aside:
        ctx["parts_aside"] = {"tests": sorted(p[5:] for p in s.aside if p.startswith("test:")), "packages": sorted(p for p in s.aside if s.project[p]["kind"] == "package")}
        ctx["red"] = None   # the number of tests has changed
    if task["type"] == "package_check":
        ctx["check_packages"] = {p: tests_for(s, p, new=job["kind"] != "check") for p in job["parts"]}
    return ctx


def tidy_files(con, proj, task, job, s):
    """The files that the formatter may change before this check: those of the maker's job, never one that is locked for it.

    @relation(SF-BLD-020, scope=function)"""
    if task["type"] not in ("red_check", "package_check") or job["kind"] not in ("work", "author"):
        return []
    own = {f for p in job["parts"] if p in s.project for f in s.project[p]["files"]}
    if job.get("start"):
        own |= set(build.git_z(proj["repo"], "diff", "--name-only", "--no-renames", job["start"], ref(job))) - {""}
    return sorted(own - set(locks(proj, s, job)))


def tests_for(s, package, new):
    """The test files that have to pass with this package: its own, and for new code those of the finished packages that use its offer."""
    users = [q for q in s.order if s.project[q]["kind"] == "package" and s.parts[q] == "finished" and s.project[package]["offer"] in s.project[q]["depends"]] if new else []
    return sorted({t[5:] for q in [package, *users] for t in s.project[q]["depends"] if t.startswith("test:") and t not in s.aside})


# ---- what came out of a run -------------------------------------------------------------------------------------------------------


def ingest(con, proj, task, run_id, out):
    """@relation(SF-LAB-011, SF-REV-003, scope=function)"""
    pid, tt, stage = proj["id"], task["type"], task["stage"]
    job = dict(job_of(con, task), project=pid)
    s = now(con, pid)
    if not any(str(t).startswith(f"{job['id']}/") for t in s.running):   # its job is over: a result now would have no place in the state, and no replay would work again
        return db.event(con, "late_result", pid, task=task["id"], job=job["id"], run=run_id)
    for rid, h in pack.take_hips(con, proj, task, run_id, out):   # work goes on with the assumption. It is written down, and another answer later is a repair
        named = [p for p in h.get("parts") or job["parts"] if p in s.project]
        body = json.loads(con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()[0])
        con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(dict(body, parts=named, kind=job["group"])), rid))
        note(con, pid, {"type": "assume", "id": rid, "part": named[0] if named else (s.order or ["-"])[0]})
    for r in out.get("reports") or []:
        if r["severity"] in ("minor", "info"):   # a note, and never a repair
            pack.carry_small(con, pid, stage, [{"id": "REPORT", "part": ", ".join(r["parts"]), "issue": r["error"], "evidence": r["evidence"]}], run_id)
            continue
        report(con, proj, s, r["parts"], {"error": r["error"], "evidence": r["evidence"]}, run_id, maker=job if tt in pack.AUTHOR.values() else None, by=pack.TASK_TYPES[tt]["role"])
    if tt == "survey":
        pack.rec(con, pid, "survey", stage, out, run_id)
    elif tt in ("requirements", "design", "tests", "implement"):
        if out.get("more"):
            return end(con, proj, job, "more", out["more"]["why"], more=out["more"]["part"], run_id=run_id)
        if tt == "requirements":
            out = pack.merged_requirements(con, proj, ref(job), out)
        returned = {"returned": out} if tt == "design" else {}   # for the next try, when this one is refused
        if tt == "design":
            out = whole_design(con, proj, s, job, out, run_id)
        pack.rec(con, pid, "draft", stage, {"job": job["id"], "kind": pack.ARTEFACT_KIND[tt], "body": out, **returned}, run_id)
    elif tt in ("req_check", "design_check", "red_check", "package_check"):
        checked(con, proj, job, task, run_id, out, s)
    elif tt in ("green_check", "verify_check", "release_check"):
        vers = out.pop("versions", None)   # a record of its own: a check's record goes into prompts
        check = pack.rec(con, pid, tt, stage, out, run_id)
        pack.keep_versions(con, pid, stage, check, tt, out, vers, run_id)
        if out.get("unstable"):   # its author has to name the cause (pack.check_output)
            pack.rec(con, pid, "unstable", stage, {"check": check, "kind": tt, "code": out.get("code"), "cases": out["unstable"]}, run_id)
        if not out["all_pass"]:
            if out["product_failed"] or tt != "release_check":   # else the release papers are wrong, and their author gets the reasons
                suspects(con, proj, s, out, run_id)
            end(con, proj, job, "failed", "; ".join(out["problems"])[:6000], run_id=run_id)
    elif tt in ("verify", "release"):
        pack.rec(con, pid, pack.ARTEFACT_KIND[tt], stage, out, run_id)
        ours = [x for x in out.get("residuals", []) if x["bucket"] == "unfixed_ours"]
        for x in ours:
            if x.get("part") in s.project:
                report(con, proj, s, [x["part"]], {"error": x["item"], "evidence": [{"locator": "docs/verification.md", "note": x["note"]}]}, run_id, by="verifier")
        if ours:
            end(con, proj, job, "failed", "; ".join(x["item"] for x in ours)[:6000], run_id=run_id)
    elif tt in pack.REVIEWING and tt not in pack.JUDGES:
        pack.rec(con, pid, "review", stage, {"reviewer": tt, "round": job["id"], **out}, run_id)
        if out["verdict"] == "INCOMPLETE":
            end(con, proj, job, "lost", "a reviewer could not finish: " + "; ".join(out["not_verified"])[:1000], run_id=run_id)
        elif plan_of_job(con, job)[-1] == tt:   # nobody decides over them: all must accept
            reviews = pack.review_inputs(con, pid, stage, job["id"])[1]
            if late := pack.not_reviewed(con, dict(task, project=pid), job["id"]):
                return end(con, proj, job, "lost", f"no complete review by {', '.join(late)}", run_id=run_id)
            decided(con, proj, job, s, "ACCEPT" if all(r["verdict"] == "ACCEPT" for r in reviews) else "REVISE", [f for r in reviews for f in r["findings"]], run_id)
    elif tt in pack.JUDGES:
        pack.rec(con, pid, "verdict", stage, {"role": pack.TASK_TYPES[tt]["role"], "verdict": out["verdict"], "upheld": out["upheld"], "round": job["id"]}, run_id)
        decided(con, proj, job, s, out["verdict"], out["upheld"], run_id)


def merge(con, proj, s, job, was, out):
    reqs = {r["id"] for r in (pack.newest(con, proj["id"], "requirements")[1] or {}).get("requirements", [])}
    pages = {PurePath(f).stem for f in build.commit_files(proj["repo"], ref(job), [f"{parts.OFFERS}/*.md"])}
    return pack.merged_design(was, out, reqs, lambda p: p not in s.project or makes(job, s.project[p], p), pages)   # a package that main does not know is this job's own


def design_so_far(con, proj, s, job):
    """The accepted design as it is now, and on it, in their order, what the earlier tries returned whose files this try goes on with."""
    pid, was = proj["id"], pack.design_of(con, proj["id"])
    if not was:   # the first design is returned whole, each time
        return was
    jobs, drafts, tries = {j["id"]: j for j in bodies(con, pid, "job")}, {d["job"]: d for d in bodies(con, pid, "draft") if d["kind"] == "design"}, []
    before = jobs[job["id"]].get("goes_on")
    while before:
        tries.insert(0, drafts.get(before, {}).get("returned"))
        before = jobs[before].get("goes_on")
    for out in [x for x in tries if x]:
        was = merge(con, proj, s, job, was, out)[0]
    return was


def whole_design(con, proj, s, job, out, run_id):
    """What the designer returned, with the accepted entries of all other parts. An entry of a part outside of its job is not taken: it becomes a note."""
    new, left = merge(con, proj, s, job, design_so_far(con, proj, s, job), out)
    if left:
        given = {w["id"]: w for w in out["work_packages"]}
        pack.carry_small(con, proj["id"], "1-design", [{"id": "NOT-TAKEN", "part": p, "issue": f"The author of {', '.join(job['parts'])} also changed {parts.name(p)}, which is not its job. Its change was not taken. Is it needed?",
                                                        "evidence": json.dumps(given.get(p[6:]) or "its entries in the structured result")[:1500]} for p in left], run_id)
    return new


def plan_of_job(con, job):
    return [r[0] for r in con.execute("SELECT type FROM tasks WHERE project=? AND created_by=? ORDER BY id", (job["project"], f"job {job['id']}"))]


def checked(con, proj, job, task, run_id, out, s):
    """The program has checked the work of a maker, or the tests of packages in doubt."""
    pid, tt = proj["id"], task["type"]
    vers = out.pop("versions", None)
    check = pack.rec(con, pid, tt, task["stage"], out, run_id)
    pack.keep_versions(con, pid, task["stage"], check, tt, out, vers, run_id)
    if job["kind"] == "check":   # each package has its own result
        bad = {p: why for p, why in out["packages"].items() if why}
        return end(con, proj, job, "passed" if not bad else "failed", "; ".join(f"{p}: {w}" for p, w in bad.items())[:6000], bad=set(bad), run_id=run_id)
    if not out["all_pass"]:
        return end(con, proj, job, "failed", "; ".join(out["problems"])[:12000], run_id=run_id)
    # only the named parts may have changed
    files = build.commit_files(proj["repo"], ref(job))
    new = parts.parts((draft(con, job, "requirements") or {}).get("requirements", []), draft(con, job, "design") or {}, files)
    old = parts.of_main(con, proj, job["start"])
    allowed = {f for p in job["parts"] if p in old for f in old[p]["files"]}
    strange = sorted(p for p in set(new) | set(old) if p in old and new.get(p, {}).get("version") != old[p]["version"]
                     and not makes(job, old[p], p) and not (job["group"] == "test" and old[p]["kind"] == "test" and set(old[p]["files"]) & allowed)
                     and old[p]["version"] is not None
                     and not (p == parts.PLAN and job["group"] == "requirement" and new.get(p, {}).get("version") is None)   # a new requirement needs a check: the next work of the designer
                     and not (old[p]["kind"] == "package" and job["group"] in ("offer", "plan") and any(open_part(q) for q in job["parts"]))   # a new design moves files between packages
                     ) if job["group"] != "package" else []
    if strange:
        return end(con, proj, job, "failed", f"the work changes {strange[:8]}, which it does not name. Leave them as they are, or ask for one more part in `more`", run_id=run_id)
    if why := land(proj, job):
        return end(con, proj, job, "failed", why, run_id=run_id)
    for kind in ("requirements", "design", "tests", "implement"):
        k = pack.ARTEFACT_KIND[kind]
        for d in [d for d in bodies(con, pid, "draft") if d["job"] == job["id"] and d["kind"] == k][-1:]:
            pack.rec(con, pid, k, task["stage"], d["body"] if kind != "implement" else dict(d["body"], wp_index=json.loads(task["input"])["wp_index"]), run_id)
    if job.get("cut") and (moved := draft(con, job, "requirements")["for_design"]):
        pack.carry_small(con, pid, task["stage"], [{"id": "FOR-DESIGN", "part": n["requirement"], "issue": n["text"]} for n in moved], run_id)
    end(con, proj, job, "written", "", run_id=run_id)


def end(con, proj, job, outcome, why, bad=(), more=None, run_id=None, upheld=None, left=()):
    """A job is over: its tasks that wait are cancelled, and each of its parts gets its fact. `outcome`: written, passed, failed, more or lost.
    `bad`: the parts that failed, when others have passed. `left`: findings about parts of the same repair whose turn is still to come."""
    pid = proj["id"]
    con.execute("UPDATE tasks SET status='cancelled', note='its job is over' WHERE project=? AND created_by=? AND status IN ('queued','ready')", (pid, f"job {job['id']}"))
    pack.rec(con, pid, "job_end", STAGE_OF[job["group"]], {"job": job["id"], **{k: job[k] for k in ("kind", "group", "parts", "report", "try")},
             "outcome": "passed" if outcome == "written" else outcome, "why": why, "commit": git(proj, "rev-parse", ref(job)).stdout.strip(),
             "reviewed": upheld is not None, "upheld": upheld, **({"cut": job["cut"]} if job.get("cut") else {}), **({"left": left} if left else {})}, run_id)
    before, gone, out = now(con, pid), [], []
    after = content(con, proj) if outcome == "written" else None
    for p in job["parts"] or [None]:
        fact = {"type": "result", "task": f"{job['id']}/{p or job['kind']}", "outcome": "failed" if p in bad else "passed" if bad and job["kind"] in ("check", "review") else outcome}
        if outcome == "lost":
            fact = {"type": "lost", "task": fact["task"]}
        elif outcome == "more":
            fact["part"] = more
        elif outcome == "written":
            if p not in after["parts"]:   # the parts it stood for take its place, or its author removed it: a review follows
                gone.append(dict(fact, version=GONE))
                continue
            fact["version"] = after["parts"][p]["version"]
            if fact["version"] is None:
                fact["outcome"] = "failed"
        out.append(fact)
    note(con, pid, *out)
    if after:
        kinds = {before.project[p]["kind"] for p in job["parts"] if p in before.project}
        after["made"] = sorted(p for p, d in after["parts"].items() if d["kind"] in kinds and d["version"] != (before.version.get(p)))
        note(con, pid, after, *gone)
    if outcome == "more":
        ask_more(con, proj, now(con, pid), job, more, why, run_id)


def decided(con, proj, job, s, verdict, findings, run_id):
    """The verdict of the reviewers. A confirmed error in the check of the whole, in Verify or in the release becomes a repair at once: the
    one who confirmed it is neither its finder nor its maker. Small findings go on to the next author and the next reviewers.

    @relation(SF-LAB-011, SF-REV-006, scope=function)"""
    pid = proj["id"]
    serious = [f for f in findings if f["severity"] in ("blocker", "major") or f.get("false_green")]
    pack.carry_small(con, pid, STAGE_OF[job["group"]], [f for f in findings if f not in serious], run_id)
    if job["kind"] in ("check", "review"):
        known = [f for f in serious if f.get("part") in other_turns(s, job)]   # that part is repaired in its own turn
        serious = [f for f in serious if f not in known]
        named = {f["part"] for f in serious if f.get("part") in job["parts"]}
        bad = named if verdict == "ACCEPT" or known and not serious else named or set(job["parts"])   # only something blocking fails a review
        for f in serious:   # an error in another part than the one under review
            if f.get("part") in s.project and f["part"] not in job["parts"]:
                report(con, proj, s, [f["part"]], finding(f), run_id, by="reviewer")
        why = json.dumps(serious)[:12000] if bad else ""
        return end(con, proj, job, "passed" if not bad else "failed", why, bad=bad, run_id=run_id, upheld=serious, left=known)
    if verdict != "ACCEPT":
        judged = bool(pack.JUDGES & set(plan_of_job(con, job)))   # else nobody has confirmed it but its finder
        for f in serious:
            if f.get("part") in s.project:
                report(con, proj, s, [f["part"]], finding(f), run_id, by="adjudicator" if judged else "reviewer", shown=judged)
        return end(con, proj, job, "failed", json.dumps(serious)[:12000], run_id=run_id, upheld=serious)
    if why := land(proj, job):
        return end(con, proj, job, "failed", why, run_id=run_id)
    end(con, proj, job, "passed", "", run_id=run_id, upheld=[])
    if job["kind"] == "whole":
        baseline.save(con, pid)
    if job["kind"] == "release" and now(con, pid).releasable():   # not when a wish or a report came in the meantime
        note(con, pid, {"type": "release"})
        con.execute("UPDATE projects SET stage='reported', status='reported' WHERE id=?", (pid,))
        db.event(con, "advanced", pid, frm="5-release", to="reported", by="flow")


def finding(f):
    return {"error": f["issue"], "evidence": [{"locator": f["where"], "note": f["evidence"]}], "proposal": f["fix"]}


def suspects(con, proj, s, out, run_id):
    """A failed check of the product, as reports. A failing test of one package shows the error in that package, an unstable test one in
    that test. Where only a requirement is named, or a step fails, the judges say which part it is."""
    ids = {i: p for p, d in s.project.items() for i in d.get("ids", ())}
    test_of = lambda name: next((ids[t] for m in build.TID_RX.finditer(name) if (t := f"TST-{m.group(1)}") in ids), None)
    found, rest = {}, []
    for c in out.get("unstable") or []:
        if t := test_of(c["case"]):
            found.setdefault(t, []).append({"locator": c["case"], "note": f"passed and failed on the same code: {c['message']}. Find the cause and answer it in `unstable`"[:1500]})
    loose = {c["case"] for c in out.get("unstable") or []}
    for f in out.get("failures") or []:
        if f["name"] in loose:
            continue
        users = [p for p in s.order if s.project[p]["kind"] == "package" and test_of(f["name"]) in s.project[p]["depends"]]
        (found.setdefault(users[0], []) if len(users) == 1 else rest).append({"locator": f["name"], "note": f["message"][:1500]})
    for p, evidence in found.items():
        report(con, proj, s, [p], {"error": "the check of the product fails", "evidence": evidence[:20]}, run_id, by="program", shown=True)
    left = by_file(con, proj, s, out, run_id)
    if rest or left and not found:
        guess = [p for p in s.order if s.project[p]["kind"] == "package" and p not in s.aside][-1:] or [parts.PLAN]
        report(con, proj, s, guess, {"error": "the check of the product fails, and no program can say in which part", "evidence": (rest or [{"locator": "check", "note": x[:1500]} for x in left])[:20]},
               run_id, by="program", anywhere=True)


def by_file(con, proj, s, out, run_id):
    """A failed formatter or linter names the files that are wrong, so the program knows the parts: one report for the tests, one for each package. Returns the
    problems of the check that this does not explain.

    @relation(SF-BLD-020, scope=function)"""
    here = [p for p in s.order if s.version[p] and p not in s.aside]
    tests, packages = ([p for p in here if s.project[p]["kind"] == k] for k in ("test", "package"))

    def owner(f):   # a helper belongs to many tests: one of them is enough, because one author repairs them together
        return f"test:{f}" if f"test:{f}" in tests else next((p for p in tests + packages if f in s.project[p]["files"]), None)
    left, found = list(out["problems"]), {}
    for step, files in (out.get("check_errors") or {}).items():
        if not all(owner(f) for f in files):
            continue
        left = [x for x in left if not x.startswith(f"{step} exit ")]
        for f, lines in files.items():
            found.setdefault(owner(f), []).append({"locator": f, "note": f"{step}: {'; '.join(lines)}"[:1500]})
    for named in [[p for p in tests if p in found], *([p] for p in packages if p in found)]:
        if named:
            report(con, proj, s, named, {"error": "the formatter or the linter finds errors in these files", "evidence": [e for p in named for e in found[p]][:120]}, run_id, by="program", shown=True)
    return left


# ---- reports and their decision ---------------------------------------------------------------------------------------------------


def report(con, proj, s, named, evidence, run_id, by, shown=False, maker=None, anywhere=False):
    """Somebody reports an error in these parts. The same parts again join the first report.

    @relation(SF-LAB-011, scope=function)"""
    pid = proj["id"]
    named = sorted({p for p in named if p in s.project and p not in s.aside})
    there = [p for p in named if s.version[p]]
    if named and not there:   # work that nobody has accepted yet: its next author reads it
        pack.carry_small(con, pid, STAGE_OF[s.project[named[0]]["kind"]], [{"id": "REPORT", "part": named[0], "issue": evidence["error"], "evidence": evidence["evidence"]}], run_id)
    named = there
    if not named:
        return
    fresh = now(con, pid)
    for r in bodies(con, pid, "report"):
        if not r.get("joins") and r["parts"] == named and fresh.reports[r["id"]]["status"] in ("report", "owner", "decided", "asked", "more"):
            pack.rec(con, pid, "report", None, {"joins": r["id"], "parts": named, "evidence": evidence, "by": by}, run_id)
            return
    rid = pack.rec(con, pid, "report", None, {"parts": named, "evidence": evidence, "by": by, "maker": maker["parts"] if maker else None}, run_id)
    task = f"{maker['id']}/{maker['parts'][0]}" if maker and len(maker["parts"]) == 1 else None   # when he is right, this round of his does not count
    note(con, pid, {"type": "report", "id": rid, "parts": named, "how": "shown" if shown else "judged", "task": task})
    if not shown and not only_requirements(s, named) and undecided(now(con, pid), rid):   # those are asked together (ask_about_requirements)
        ask_about(con, proj, s, rid, named, evidence, by, run_id, anywhere)


def only_requirements(s, named):
    return all(s.project[p]["kind"] == "requirement" for p in named if p in s.project)


def ask_about(con, proj, s, rid, named, evidence, by, run_id, anywhere):
    near = set(named)
    if anywhere:
        near |= {p for p in s.order if s.project[p]["kind"] in ("plan", "test", "package")}
    else:   # the error can also lie in what these parts rest on
        near |= {q for p in named for q in s.project[p]["depends"]}
    near = [p for p in s.order if p in near and p not in s.aside and s.version[p]][:40]
    yes = [error_in(named)] + [error_in([p]) for p in near if [p] != named]
    options = {o: "A repair of exactly this starts. All else goes on." for o in yes}
    for r in s.open_repairs():
        options[f"the same as report {r['id']}: {error_in(r['parts'])}"] = "The evidence goes to that repair."
    options[SMALL] = "It goes to the authors and reviewers of later work. Nothing is repaired now."
    options[NO_ERROR] = "The report ends, and nothing changes."
    rule = any(s.project[p]["kind"] == "requirement" for p in near)
    if rule:
        options[OWNER] = "The question goes to the owner."
    note(con, proj["id"], {"type": "start", "task": f"judge/{rid}", "kind": "judge", "target": rid, "part": None})
    point(con, proj, run_id, points.memo(f"The {by} reports an error: {evidence['error'][:600]}.", "Is it one, and in which part?", "Nothing stops before the decision.",
          options, "", "The evidence decides.", "The report stays open, and the product is not checked as a whole."),
          {"action": "report", "importance": REPORT_LEVEL, "blocking": True, "short": f"{proj['title'][:40]}: error in {', '.join(parts.name(p) for p in named)[:60]}?", "evidence": evidence["evidence"], "report": rid,
           "named": {o: ps for o, ps in [(yes[0], named)] + [(error_in([p]), [p]) for p in near]}, "owner_rule": rule})


def error_in(named):
    return "an error in " + " and ".join(parts.name(p) for p in named)[:100]


def ask_about_requirements(con, proj, s):
    """Reports that name only requirements. All that wait are decided together by one panel, each with its own answer.

    @relation(SF-LAB-012, scope=function)"""
    pid = proj["id"]
    ours = [r for r in bodies(con, pid, "report") if not r.get("joins") and undecided(s, r["id"]) and only_requirements(s, r["parts"])]
    if not ours:
        return s
    note(con, pid, *({"type": "start", "task": f"judge/{r['id']}", "kind": "judge", "target": r["id"], "part": None} for r in ours))
    if hips.judge_level(con, pid) < REPORT_LEVEL:
        for r in ours:
            note(con, pid, {"type": "result", "task": f"judge/{r['id']}", "outcome": "owner"})
            ask_owner(con, proj, r, "By your line you decide this yourself.", "")
        return now(con, pid)
    what = [f"{' and '.join(r['parts'])}: {r['evidence']['error'][:400]}" for r in ours]
    point(con, proj, None, points.memo(f"{len(ours)} error{'s' * (len(ours) > 1)} in requirements {'are' if len(ours) > 1 else 'is'} reported. " + " | ".join(what), "Which of them are errors?",
          "Nothing stops before the decision.", {EACH: "The judges answer each report. What only the owner can decide goes to the owner.", ALL: "One repair of all these requirements starts.", NO_ERROR: "The reports end, and nothing changes."},
          "", "The words of the owner decide, then the evidence.", "The reports stay open, and the product is not checked as a whole."),
          {"action": "report", "importance": REPORT_LEVEL, "blocking": True, "short": f"{proj['title'][:40]}: errors in {', '.join(sorted({p for r in ours for p in r['parts']}))[:70]}?", "reports": [r["id"] for r in ours],
           "evidence": [e for r in ours for e in r["evidence"]["evidence"]][:60], "owner_rule": True})
    return now(con, pid)


def decide_requirements(con, proj, s, body, choice):
    """The answers of a panel or of the owner. What is an error becomes one repair of all these requirements.

    @relation(SF-LAB-012, scope=function)"""
    pid, errors = proj["id"], []
    if choice not in (EACH, ALL, NO_ERROR):
        return "REFUSED: name one of the offered choices"
    answers = {a["report"]: a for a in body.get("answers") or []} if choice == EACH else {}
    reports = {r["id"]: r for r in bodies(con, pid, "report")}
    for rid in body["reports"]:
        a = answers.get(rid) or {"answer": "error" if choice == ALL else "no error"}
        if a["answer"] == "owner" and s.reports[rid]["status"] == "report":
            note(con, pid, {"type": "result", "task": f"judge/{rid}", "outcome": "owner"})
            ask_owner(con, proj, reports[rid], f"The judges leave it to you: {a['why'][:600]}", a["owner_statement"])
        elif a["answer"] == "error":
            errors.append(rid)
        else:
            if a["answer"] == "small":
                small(con, pid, proj["stage"], reports[rid])
            settle_report(con, pid, s, rid, None)
    for rid in errors[1:]:
        join(con, pid, rid, errors[0])
        settle_report(con, pid, s, rid, None)
    if errors:
        settle_report(con, pid, s, errors[0], sorted({p for rid in errors for p in reports[rid]["parts"]}))
    return f"{len(errors)} of {len(body['reports'])} reports are repaired"


def small(con, pid, stage, r):
    """The judges say that a reported error is true and small: a note for later work.

    @relation(SF-LAB-013, scope=function)"""
    pack.carry_small(con, pid, stage, [{"id": f"REPORT-{r['id']}", "part": ", ".join(r["parts"]), "issue": r["evidence"]["error"], "evidence": r["evidence"]["evidence"]}], None)


def ask_owner(con, proj, r, why, quote):
    said = f" You said: \"{quote}\"." if quote else ""
    point(con, proj, None, points.memo(f"An error in {' and '.join(r['parts'])} is reported: {r['evidence']['error'][:600]}. {why}{said}", "Is it an error?",
          "The check of the whole product. All else goes on.", {error_in(r["parts"]): "A repair of exactly this starts.", NO_ERROR: "The report ends, and nothing changes."}, "", "It is about what you want.", "It stays open, and the product is not checked as a whole."),
          {"action": "report", "importance": 3, "blocking": True, "short": f"{proj['title'][:40]}: error in {', '.join(r['parts'])[:60]}?", "report": r["id"], "evidence": r["evidence"]["evidence"],
           "named": {error_in(r["parts"]): r["parts"]}, "owner_only": True, "because": why})


def join(con, pid, rid, into):
    """The evidence of a report, and of all that joined it, goes to another one."""
    for r in [r for r in bodies(con, pid, "report") if rid in (r["id"], r.get("joins"))]:
        pack.rec(con, pid, "report", None, {"joins": into, **{k: r[k] for k in ("parts", "evidence", "by")}}, None)


def waiting_repair(s, rid, named):
    return next((r["id"] for r in s.open_repairs() if r["id"] != rid and r["status"] == "decided" and set(named) <= set(r["parts"]) and not r["begun"]), None)


def settle_report(con, pid, s, rid, named):
    """`named`: the parts with the error, or None. A repair that is about these parts and has not begun takes the evidence: one repair, not two."""
    if named and not s.reports[rid]["task"] and (into := waiting_repair(s, rid, named)):
        join(con, pid, rid, into)
        named = None
    if f"judge/{rid}" in s.running:
        note(con, pid, {"type": "result", "task": f"judge/{rid}", "outcome": "error" if named else "none", "parts": named})
    else:   # the owner's own decision, also when he overrules the judges
        note(con, pid, {"type": "answer", "question": f"report:{rid}", "choice": "error" if named else "none", "parts": named})


# ---- the judges of a question about requirements -----------------------------------------------------------------------------------


def panel_point(con, inp):
    """The question of a judge when it is about requirements, else None."""
    b = json.loads(con.execute("SELECT body FROM records WHERE id=?", (inp["record"],)).fetchone()[0])
    return b if b.get("owner_rule") else None


def panel_form(old, body):
    new = copy.deepcopy(old)
    if not body.get("reports"):
        new["properties"]["owner_statement"] = pack.S
        new["required"] = new["required"] + ["owner_statement"]
        return new
    new["properties"]["answers"] = {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": {
        "report": {"type": "integer", "enum": body["reports"]}, "answer": {"type": "string", "enum": ["error", "small", "no error", "owner"]}, "owner_statement": pack.S, "why": pack.S},
        "required": ["report", "answer", "owner_statement", "why"]}}
    new["properties"]["choice"] = {"type": "string", "enum": [EACH]}
    new["required"] = new["required"] + ["answers"]
    return new


def owner_said(con, pid):
    from ...core.owner_actions import is_owner
    charter = [r for r in pack.records(con, pid, "charter")][-1:]
    return [{"where": f"charter, record {r['id']}, with all amendments", "text": json.loads(r["body"])["text"]} for r in charter] + \
        [{"where": f"decision {d['id']}", "text": d["verbatim"]} for d in con.execute("SELECT id, verbatim, writer FROM decisions WHERE project=? AND scope='interaction point' ORDER BY id", (pid,)) if is_owner(d["writer"])]


def panel_context(con, proj, inp):
    """@relation(SF-LAB-012, scope=function)"""
    pid, body = proj["id"], panel_point(con, inp)
    if not body:
        return None
    rs = [r for r in bodies(con, pid, "report") if r["id"] in body.get("reports", []) or r.get("joins") in body.get("reports", [])]
    about = {p for r in rs for p in r["parts"]} | set(body.get("parts") or []) | {p for ps in body.get("named", {}).values() for p in ps}
    return {"rule": RULE + (f" Choose '{EACH}' and give each report its answer in `answers`: error, small, no error or owner." if rs else f" Choose '{OWNER}' in these cases only."), "owner_said": owner_said(con, pid),
            "requirements": [r for r in (pack.newest(con, pid, "requirements")[1] or {}).get("requirements", []) if r["id"] in about],
            **({"reports": [{"report": r.get("joins") or r["id"], "parts": r["parts"], **r["evidence"], "by": r["by"]} for r in rs]} if rs else {})}


# What stands between two pieces of a quote: words left out, or the end of one quote and the start of the next ("a" / "b", "a" and "b").
BETWEEN_QUOTES = r"""\.\.\.|…|\s[|/]\s|["”“]\s*(?:(?:[/,;.+&|–—-]|and\b|und\b)\s*)*["“„]"""
# Where a quote comes from, named beside it: "a" (decision 9), "b" [charter, section Limits], "a", decision 9; Decision 9: "a".
NAMED = r"(?:(?:in|from|see)\s+)?(?:the\s+)?(?:owner(?:['’]s)?\s+)?(?:decision|record|charter|amendment)"
SOURCE = rf"""(?<=["”“])\s*[(\[]({NAMED}[^()\[\]"“”„]{{0,80}})[)\]]|(?<=["”“])\s*[,–—-]\s*({NAMED}[^()\[\]"“”„;.]{{0,80}})(?=$|[;.])|\b({NAMED}[^\[\]"“”„:]{{0,80}}):\s*(?=["“„])"""
SOURCE_WORDS = r"\b(?:in|from|see|of|the|owner(?:['’ ]s)?|decisions?|records?|charter|amendments?|sections?|requirements?|items?|points?|rules?|with|all|and)\b"


def without_sources(text, said, plain):
    """A judge may name the source of a quote: a number that `owner_said` has, a heading or a numbered point of the charter. Anything else that stands there stays, and is checked as a quote."""
    lists = [line for x in said for line in re.findall(r"^#+ .+$|^[ \t]*\d+[.)]", x["text"], re.M)]
    known = {n for line in [x["where"] for x in said] + lists for n in re.findall(r"\d+", line)}
    name = lambda text: plain(re.sub(r"\d+", " ", re.sub(SOURCE_WORDS, " ", text.lower())))
    heads = {plain(h) for x in said for h in re.findall(r"^#+ (.+)$", x["text"], re.M)} | {""}
    real = lambda named: set(re.findall(r"\d+", named)) <= known and any(not name(f" {plain(named)} ".replace(f" {h} ", " ", 1)) for h in heads)   # a whole heading: "open" of "Open points" would be a claim
    return re.sub(SOURCE, lambda m: " " if real(m[1] or m[2] or m[3]) else m[0], text, flags=re.I)


def panel_problems(con, proj, task, out):
    """A judge has to answer every report, and what it quotes has to be the owner's own words."""
    body = panel_point(con, json.loads(task["input"]))
    if not body or out is None:
        return []
    plain = lambda text: " ".join(re.findall(r"\w+", text.lower()))
    words = owner_said(con, proj["id"])
    said = plain(" ".join(x["text"] for x in words))
    exact = lambda q: all(plain(piece) in said for piece in re.split(BETWEEN_QUOTES, q))
    answers = out.get("answers", [])
    found = [f"owner_statement {q[:200]!r} is not in owner_said: quote the exact words, or leave it empty" for q in [a["owner_statement"] for a in answers] or [out.get("owner_statement", "")]
             if not exact(q) and not exact(without_sources(q, words, plain))]
    if body.get("reports") and (out["choice"] != EACH or sorted(a["report"] for a in answers) != sorted(body["reports"])):
        found.append(f"choose {EACH!r} and answer each of the reports {body['reports']} once")
    return found


def keep_answers(con, task, out):
    """The answers of the adjudicator, for `decide_requirements`. Where the judges differ and the adjudicator is not sure, the owner decides."""
    inp = json.loads(task["input"])
    body = panel_point(con, inp)
    if task["type"] != "hip_adjudicator" or not body or body.get("status") == "applied" or not body.get("reports"):
        return
    seen = {}
    for j in hips.judgements(con, task["project"], inp["record"]):
        for a in json.loads(j["body"]).get("answers", []):
            seen.setdefault(a["report"], set()).add(a["answer"])
    answers = [dict(a, answer="owner", why=f"The judges do not agree. {a['why']}") if out["confidence"] == "low" and len(seen.get(a["report"], ())) > 1 else a for a in out["answers"]]
    con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(dict(body, answers=answers)), inp["record"]))


def ask_more(con, proj, s, job, part, why, run_id):
    if s.reports[job["report"]]["status"] != "more":
        return
    note(con, proj["id"], {"type": "start", "task": f"judge/{job['report']}", "kind": "judge", "target": job["report"], "part": None})
    rule = only_requirements(s, [part])
    point(con, proj, run_id, points.memo(f"A repair of {', '.join(job['parts'])} needs a change of {parts.name(part)} too: {why[:600]}.", "May this part change?", "Only this repair.",
          {ALLOW: "The repair also covers this part.", REFUSE: "The author has to find another way.", **({OWNER: "The question goes to the owner."} if rule else {})}, "", "The evidence decides.", "The repair waits."),
          {"action": "report", "importance": REPORT_LEVEL, "blocking": True, "short": f"{proj['title'][:40]}: may the repair change {parts.name(part)}?", "report": job["report"], "owner_rule": rule,
           "evidence": [{"locator": f, "note": "a file of the part"} for f in s.project[part]["files"][:5]]})


def point(con, proj, run_id, memo, body):
    last = [o for o in memo["options"] if o != OWNER][-1]
    return pack.point(con, proj["id"], proj["stage"], run_id, {"class": "design", "evidence": [], **memo, "do_nothing_option": last, "default": last, **body})


def settle(con, rid, body, answer):
    con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(dict(body, status="applied", answer=answer, answered_by="runner")), rid))


# ---- questions of the limits and their answers -------------------------------------------------------------------------------------


def ask(con, proj, s):
    """A question to the owner for every limit that was reached. What failed together is one question. One whose cause is gone is settled.

    @relation(SF-LAB-011, scope=function)"""
    pid, want = proj["id"], {q: c for q, c in s.questions().items() if not q.startswith(("assumption:", "report:"))}
    asked = set()
    for r, b in list(hips.open_points(con, pid)):
        if b.get("action") == "limit":
            left = [q for q in b["questions"] if q in want]
            asked |= set(left)
            if not left:
                settle(con, r["id"], b, "settled: its cause is gone")
    new = {q: c for q, c in want.items() if q not in asked}
    groups = {}
    for q, choices in new.items():
        groups.setdefault((s.project[q[5:]]["kind"] if q.startswith("part:") else q, tuple(choices)), []).append(q)
    ends = bodies(con, pid, "job_end")
    for (about, choices), qs in groups.items():
        label = LIMIT if about == "limit" else LABELS
        named = [p for q in qs for p in (s.reports[int(q[7:])]["parts"] if q.startswith("repair:") else [q[5:]] if q.startswith("part:") else [])]
        failed = [j for j in ends if j["outcome"] != "passed" and (not named or set(j["parts"]) & set(named))][-3:]
        usd = baseline.money_limit(con, pid)[0]
        money = about == "limit" and s.halted
        what = (f"The project has reached its money limit of {usd:g} USD" if money and usd is not None else "The work was stopped" if money else
                "8 checks of the product failed one after the other" if about == "limit" else
                (f"{'A repair of ' if about.startswith('repair:') else ''}{', '.join(parts.name(p) for p in named) or 'The ' + about} " +
                 ("is due for the third time or more" if about.startswith("repair:") and rounds(s.reports[int(about[7:])]) < ROUNDS else "did not succeed in three rounds")))
        effects = {**EFFECTS, **({"again": f"The limit rises by the same amount, to {2 * usd:g} USD." if money and usd else "Eight more checks."} if about == "limit" else {})}
        needs = sorted({r for p in named for r in s.need.get(p, ())})
        if "aside" in choices:
            effects["aside"] += f" They are: {', '.join(needs)}."
        point(con, proj, None, points.memo(what + ".", "How does it go on?", "The whole project." if about == "limit" else "These parts and what depends on them. All else goes on.",
              {label[c]: effects[c] for c in choices}, label["again"], "What failed is in the evidence. Each try gets these reasons.", "It waits, and you are reminded each day."),
              {"action": "limit", "importance": 3, "blocking": True, "short": f"{proj['title'][:40]}: {what[:80]}", "questions": qs, "owner_only": True, "stops_work": about == "limit",
               "evidence": [{"locator": f"record {j['id']} (job {j['job']})", "note": j["why"][:1500]} for j in failed]})


def apply_answer(con, proj, row, body, choice):
    """@relation(SF-LAB-011, SF-HIP-006, SF-HIP-011, scope=function)"""
    pid, action, s = proj["id"], body.get("action"), now(con, proj["id"])
    if choice == LABELS["stop"]:
        con.execute("UPDATE projects SET status='stopped' WHERE id=?", (pid,))
        db.event(con, "stopped_by_answer", pid, record=row["id"])
        return "project stopped"
    if action == "limit":
        word = next((k for k, v in (*LABELS.items(), *LIMIT.items()) if v == choice), None)
        if not word:
            return "recorded: no offered choice, so the question is asked again"
        for q in [q for q in body["questions"] if q in s.questions()]:
            if word == "aside":
                set_aside(con, proj, s, q)
            if q == "limit" and s.halted and (usd := baseline.money_limit(con, pid)[0]):
                pack.rec(con, pid, pack.MONEY_LIMIT_KIND, None, {"usd": 2 * usd, "why": f"answer to record {row['id']}"}, None)
            # a new design as a whole: what was reported about the old one and is still open goes to the designer
            ours = [r for r in bodies(con, pid, "report") if word == "design" and s.reports[r.get("joins") or r["id"]]["status"] in ("report", "decided", "asked", "more")
                    and all(s.project[p]["kind"] in ("offer", "plan") for p in r["parts"] if p in s.project)]
            open_ones = sorted({r["id"] for r in ours if not r.get("joins") and s.reports[r["id"]]["status"] == "report"})
            note(con, pid, {"type": "answer", "question": q, "choice": word, **({"reports": open_ones} if open_ones else {})})
            if word == "design":   # the designer may change every offer, the check plan and the packages
                settle_questions(con, pid, set(open_ones), "settled: the design is made again, and the designer gets this error")
                change(con, proj, [], "offer", {"error": "the owner wants a new design as a whole", "evidence": [{"locator": f"record {row['id']}", "note": body["happened"]}] +
                                                [{"locator": f"report {r['id']} about {', '.join(r['parts'])}", "note": r["evidence"]["error"][:1500]} for r in ours]})
                break
        return choice
    if choice == OWNER:   # hips.ingest opens the question again, for the owner alone
        body["options"], body["owner_rule"] = [o for o in body["options"] if o != OWNER], False
        return "REFUSED: the judges leave this to the owner"
    if action == "report" and body.get("reports"):
        return decide_requirements(con, proj, s, body, choice)
    if action == "report":
        return decide_report(con, proj, s, body, choice)
    if action == "hip":
        known = row["id"] in s.assumed
        named = [p for p in body.get("parts") or [] if p in s.project]
        kind = body.get("kind") or {v: k for k, v in STAGE_OF.items() if k in KINDS and k != "plan"}.get(row["stage"], "requirement")
        same = choice == body.get("assumed")
        if known:
            note(con, pid, {"type": "answer", "question": f"assumption:{row['id']}", "choice": "same" if same else "differs"})
        evidence = {"error": f"the question '{body.get('short')}' was answered: {choice}", "evidence": [{"locator": f"record {row['id']}", "note": f"{body.get('question')} {body.get('note') or ''}"[:3000]}],
                    "conditions": body.get("panel_conditions") or []}
        if same:   # a condition of the judges is a note for later work
            pack.carry_small(con, pid, row["stage"], [{"id": f"HIP-{row['id']}", "issue": c} for c in evidence["conditions"]], None)
            return "recorded"
        change(con, proj, named, kind, evidence)
        return f"work for {', '.join(named) or kind}"
    return None


def decide_report(con, proj, s, body, choice):
    pid, rid = proj["id"], body["report"]
    judged = f"judge/{rid}" in s.running
    if m := re.match(r"the same as report (\d+)", choice):
        join(con, pid, rid, int(m.group(1)))
        choice = NO_ERROR
    if choice in (ALLOW, REFUSE):
        if judged:
            note(con, pid, {"type": "result", "task": f"judge/{rid}", "outcome": "error" if choice == ALLOW else "none"})
        return choice
    if choice == SMALL:
        small(con, pid, proj["stage"], next(r for r in bodies(con, pid, "report") if r["id"] == rid))
        choice = NO_ERROR
    if choice != NO_ERROR and choice not in body["named"]:
        return "REFUSED: name one of the offered parts"
    named = body["named"].get(choice)
    settle_report(con, pid, s, rid, named)
    return "a repair starts" if named else "the report ends"


def change(con, proj, named, kind, evidence):
    """What the owner wants, or what follows from an answer: a repair of the parts it names, else work for the author of that kind of paper."""
    pid = proj["id"]
    s = now(con, pid)
    named = [p for p in named if p in s.project and s.version[p] and p not in s.aside]
    if s.ended:
        note(con, pid, {"type": "reopen"})
        con.execute("UPDATE projects SET status='active', stage='5-release' WHERE id=?", (pid,))
    if named:
        rid = pack.rec(con, pid, "report", None, {"parts": named, "evidence": evidence, "by": "owner"}, None)
        note(con, pid, {"type": "report", "id": rid, "parts": named, "how": "wish"})
    elif kind == "package":   # an answer for a programmer: he reads it with the decisions
        return
    else:
        pack.rec(con, pid, "wish", None, {"kind": kind, "evidence": evidence}, None)
        note(con, pid, content(con, project(con, pid)))


def amend(con, proj, text):
    """A wish of the owner: a repair of the requirements that it names, or work for the requirements author, who sees what has to change."""
    named = sorted(build.req_ids(text))
    change(con, proj, named, "requirement", {"error": "the owner wants a change", "evidence": [{"locator": "charter, owner amendment", "note": text.strip()}]})
    return parts.line(now(con, proj["id"]))


def set_aside(con, proj, s, question):
    """The record that the checks read (baseline.excused): failing tests that cite only these requirements are excused."""
    pid, was = proj["id"], baseline.set_aside(con, proj["id"])["reqs"]
    named = s.reports[int(question[7:])]["parts"] if question.startswith("repair:") else [question[5:]]
    ids = {r for p in named for r in s.need.get(p, ())} - {r["req"] for r in was}
    reqs = {r["id"]: r for r in pack.newest(con, pid, "requirements")[1]["requirements"]}
    pack.rec(con, pid, "set_aside", None, {"cases": ["*"], "reqs": was + [
        {"req": i, "title": reqs[i]["title"], "why": f"set aside by the owner: {', '.join(named)} did not succeed", "fingerprint": baseline.fingerprint(reqs[i])} for i in sorted(ids & set(reqs))]}, None)


# ---- failures ------------------------------------------------------------------------------------------------------------------------


def on_failure(con, task, fclass, reason):
    """A run that failed: a maker's fault is a failed round with its reason, a dead worker or a reviewer that cannot finish is a lost one. An
    overload of the service is nobody's fault: the core tries again.

    @relation(SF-LAB-011, SF-CORE-002, scope=function)"""
    job = job_of(con, task) if on(con, task["project"]) else None
    if not job:
        return False
    if fclass == "infra" and (task["infra_retries"] or 0) < 5 or "usage limit" in reason or "STOP file" in reason:
        return False
    maker = task["type"] in ("requirements", "design", "tests", "implement", "release", "verify")
    if fclass == "check" and not maker and task["check_retries"] < 2:
        return False
    proj = project(con, task["project"])
    if any(str(t).startswith(f"{job['id']}/") for t in now(con, proj["id"]).running):
        end(con, proj, dict(job, project=proj["id"]), "failed" if maker and fclass in ("check", "policy") else "lost", f"{task['type']}: {reason}"[:6000])
    return True


def sentence(con, proj):
    """Where the project stands, and what of an expert it waits for."""
    held = held_by_interview(con, proj)
    return parts.line(now(con, proj["id"])) + (f" It waits: {interviews.gate_reasons(con, proj, held)[0]}." if held else "")


def gate(con, proj):
    if pack.is_lab(proj) or not on(con, proj["id"]):
        return None
    return {"stage": proj["stage"], "ok": False, "next": None, "missing": [sentence(con, proj)] if proj["stage"] != "reported" else []}
