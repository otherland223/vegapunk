"""The profile of a team: one form for every team, made from the settings that hold its agents and programs.

    factory teams show <team> [--json]   print it
    factory teams docs                   write docs/teams/<team>.md for the teams that have such a page
    factory teams check [folder ...]     also says when the code of a team can do something that team.toml does not name

Where each part comes from:
    rights of agents       TASK_TYPES in pack.py, the same values that runner.py gives to Claude Code and to the guard
    rights of programs     the calls in the code, followed from the function of the program (Trace). They show which sandbox it starts,
                           and whether it can reach the network. What for, only the author can say, in team.toml
    the sandbox            the mounts in the command that starts it
    questions and levels   the places in the code that ask, and the rule in hips.py
    the way                team.toml, which tests/test_teams.py compares with pack.py
The trace follows names and does not run the code, so it finds too much rather than too little. A call that is put together from text
at run time is not seen.
"""
import ast
import importlib
import re
import sys
from pathlib import Path

from . import hips, teams

ROOT = Path(__file__).resolve().parents[1]
WEB, FILES = ("WebSearch", "WebFetch"), ("Read", "Glob", "Grep")
TIME_S, MODEL = 3000, "opus"   # what runner.py takes when a task type names none (tests/test_profile.py compares)
JUDGES = "a panel of AI judges"

TREES = {}   # the files of the core are read for each team, and each function of theirs is followed for many workers


def parsed(path):
    """The syntax tree of a file, kept until the file changes. Nobody changes a tree."""
    key, stat = str(path), path.stat()
    if TREES.get(key, ("",))[0] != (stat.st_mtime_ns, stat.st_size):
        TREES[key] = (stat.st_mtime_ns, stat.st_size), ast.parse(path.read_text())
    return TREES[key][1]


def walk(node):
    """ast.walk, with the list kept at the node."""
    if not hasattr(node, "all_below"):
        node.all_below = list(ast.walk(node))
    return node.all_below


def telling(node):
    """What Trace.reach looks at in a function, each name and each `a.b` once, kept at the node."""
    if not hasattr(node, "telling"):
        seen = {}
        for x in walk(node):
            if isinstance(x, ast.Name):
                seen.setdefault(x.id, x)
            elif isinstance(x, ast.Attribute):
                if isinstance(x.value, ast.Name):
                    seen.setdefault((x.value.id, x.attr), x)
            elif isinstance(x, (ast.List, ast.Call)) or isinstance(x, ast.Constant) and isinstance(x.value, str) and "from factory" in x.value:
                seen[id(x)] = x
        node.telling = list(seen.values())
    return node.telling


# What is true for every team. held: a program holds it. Otherwise it is only an instruction or the word of an author
FRESH = "Each task starts a new agent. It remembers nothing of the tasks before it and knows only the text of its task and the files it may read. No agent goes through all stages."
RULES = [
    (True, "An agent has no shell. The guard checks each tool call against the tools and files of its role, and refuses the rest."),
    (True, "An agent works in its own copy of the project. The change goes in only when every changed file is in its list. Frozen files, Claude settings and git settings are never in it."),
    (True, "A web address of an agent must be public. The guard refuses addresses of this computer and of private networks."),
    (True, "Code that agents wrote runs only in a sandbox, or on a machine that you agreed to rent."),
    (False, "An agent itself is not in a sandbox. It needs the network to reach the AI model, and the guard holds it."),
    (False, "A program is code of the factory and runs with your user rights. Its changes to the project are checked like those of an agent. What it reads is not limited."),
    (False, "Text on a web page can try to give orders. Agents are told that it is data. No program can make sure of it."),
    (False, "The money of a run is a stop only when its lab has a money limit, or with FACTORY_RUN_BUDGETS=on. Without both, it is only a number for estimates. Time and turns always stop a run."),
]
SCALE = {1: "small, cheap to undo", 2: "can be undone", 3: "costly to undo", 4: "cannot be undone"}   # the levels of hips.py in the words of the web page (cp/lib/risk.ts)
RULE = {4: "It can send files of the project out, run code of agents with a way to the network, or spend money besides its own AI model.",
        3: "It reaches the web or another computer.",
        2: "It runs code that agents wrote, in a sandbox without network.",
        1: "None of this. It can only change its own copy of the project."}
WHY_NOT_ONE = ("One number cannot describe a team. It is the level of the most serious single worker, not a measure of how likely harm is, and most "
               "workers are lower. So the facts and the level of each worker come first, and the team gets only the highest of them.")

# The places inside a sandbox that mean the same for every team, and those of the research sandbox (core/analysis.py)
PLACES = {"/usr": "the programs of this computer", "/tmp": "an empty folder that is gone at the end", "/etc": "settings that programs need: names of users, addresses, certificates, fonts",
          "/home": "an empty folder", "/dev/shm": "shared memory for the browser", "/out": "the results of this step",
          "/job": "the script or the instructions of this step", "/factorylib": "helpers of the factory for plots and saved parts", "/data": "the part of the data that this run may see",
          "/ckpt": "saved parts of a long script", "<dst>": "single files that this run needs, such as the program that runs a signed study", "<venv>": "the fixed Python packages", "<python_home>": "Python"}
PLUMBING = ("/proc", "/dev", "/lib", "/lib64", "/bin", "/sbin")


# ---- following the code ---------------------------------------------------------------------------------------------------

class Trace:
    """What a function of a team can reach, by the names in the source."""

    def __init__(self, folder):
        self.folder, self.files = Path(folder).resolve(), {}
        self.home = ("factory", "packs", self.folder.name)

    def _path(self, dotted):
        base = self.folder.joinpath(*dotted[3:]) if dotted[:3] == self.home else ROOT.parent.joinpath(*dotted)
        f = base.with_suffix(".py")
        return f if f.is_file() else None

    def _file(self, path):
        if path not in self.files:
            tree, here = parsed(path), self.home if path.is_relative_to(self.folder) else path.parent.relative_to(ROOT.parent).parts
            names, imports = {}, {}
            for n in tree.body:
                if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                    names[n.name] = n
                elif isinstance(n, (ast.Assign, ast.AnnAssign)):
                    names.update({t.id: n for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)})
            for n in walk(tree):
                if isinstance(n, ast.ImportFrom):
                    base = tuple(here[:len(here) - n.level + 1] if n.level else ()) + tuple((n.module or "").split(".") if n.module else ())
                    for a in n.names if base[:1] == ("factory",) else ():
                        if f := self._path((*base, a.name)):
                            imports[a.asname or a.name] = (f, None)
                        elif f := self._path(base):
                            imports[a.asname or a.name] = (f, a.name)
            self.files[path] = names, imports
        return self.files[path]

    def reach(self, start):
        """{"boxes": {(file, function)}, "box_online": path or None, "online": path or None, "env": bool}. A path is the way there, for a message."""
        out, seen, todo = {"boxes": {}, "box_online": None, "online": None, "env": False}, set(), [(self.folder / "pack.py", start, ())]
        while todo:
            f, name, way = todo.pop()
            names, imports = self._file(f)
            if (f, name) in seen:
                continue
            seen.add((f, name))
            if name not in names:
                if name in imports and imports[name][1]:
                    todo.append((*imports[name], way))
                continue
            node, way = names[name], (*way, f"{f.stem}.{name}")
            if (f.stem, name) == ("sandbox", "git"):   # git on a copy of the project, no code of an agent
                continue
            out["env"] |= (f.stem, name) == ("analysis", "ensure_env")
            for x in telling(node):
                if isinstance(x, ast.List) and len(x.elts) > 3 and getattr(x.elts[0], "value", None) == "bwrap":
                    out["boxes"][(f, name)] = way
                elif isinstance(x, ast.Call) and any(k.arg == "network" and getattr(k.value, "value", None) is True for k in x.keywords):
                    out["box_online"] = out["box_online"] or way
                elif isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name):
                    if (x.value.id, x.attr) in (("http", "client"), ("urllib", "request"), ("socket", "create_connection")):
                        out["online"] = out["online"] or way
                    if x.value.id in imports and imports[x.value.id][1] is None:
                        todo.append((imports[x.value.id][0], x.attr, way))
                elif isinstance(x, ast.Name):
                    if x.id in names and x.id != name:
                        todo.append((f, x.id, way))
                    elif x.id in imports and imports[x.id][1]:
                        todo.append((*imports[x.id], way))
                elif isinstance(x, ast.Constant) and isinstance(x.value, str) and (m := re.search(r"from (factory[\w.]+) import (\w+)", x.value)):
                    if g := self._path(tuple(m[1].split("."))):   # a server that Claude Code starts by this text
                        todo.append((g, m[2], way))
        return out

    def named(self, func, among):
        """Which of these texts stand in a function of pack.py."""
        node = self._file(self.folder / "pack.py")[0].get(func)
        return {x.value for x in walk(node) if isinstance(x, ast.Constant) and x.value in among} if node else set()

    def mounts(self, f, name):
        """The places inside one sandbox: {place: set of "read", "write", "layer", "empty"}, from the command in the source."""
        node, out = self._file(f)[0][name], {}
        loops = {n.target.id: [e.value for e in n.iter.elts] for n in walk(node)
                 if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and isinstance(n.iter, ast.Tuple) and all(isinstance(e, ast.Constant) for e in n.iter.elts)}
        how = {"--ro-bind": ("read", 2), "--ro-bind-try": ("read", 2), "--bind": ("write", 2), "--tmpfs": ("empty", 1), "--overlay": ("layer", 3)}

        def bare(x):   # a key of a table by its name alone
            return str(x.slice.value) if isinstance(x, ast.Subscript) and isinstance(x.slice, ast.Constant) else ast.unparse(x)

        def places(x):
            if isinstance(x, ast.Constant):
                return [str(x.value)]
            if isinstance(x, ast.JoinedStr):
                return ["".join(v.value if isinstance(v, ast.Constant) else f"<{bare(v.value)}>" for v in x.values)]
            return loops.get(getattr(x, "id", None)) or [f"<{bare(x)}>"]
        for row in [n.elts for n in walk(node) if isinstance(n, ast.List)]:
            for i, x in enumerate(row):
                for flag in ([x.body, x.orelse] if isinstance(x, ast.IfExp) else [x]):
                    kind, step = how.get(getattr(flag, "value", None), (None, 0))
                    for p in places(row[i + step]) if kind and i + step < len(row) else ():
                        out.setdefault(p, set()).add(kind)
        return {p: k for p, k in out.items() if p not in PLUMBING}


def questions(files):
    """The questions that these files can ask, from the source: the text before the colon of `action`, or who raised it when it has
    none -> {"code": functions, "owner_only": every place says so, "levels": set, "rated": an agent gives the level, "waits": set of bools}.
    Notes without an answer are left out."""
    out = {}

    def text(x, tree, func):
        """The possible values of an expression: a text, the start of an f-string, a constant, or an argument of the function."""
        if isinstance(x, ast.Constant):
            return [str(x.value)]
        if isinstance(x, ast.JoinedStr):
            return [x.values[0].value]
        if isinstance(x, ast.Call) and isinstance(x.func, ast.Name):
            return [t for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == x.func.id
                    for r in walk(f) if isinstance(r, ast.Return) for t in text(r.value, tree, f)]
        if isinstance(x, ast.Name):
            consts = [n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == x.id for t in n.targets)]
            args = [a.arg for a in func.args.args] if func else []
            if x.id in args:
                consts = [c.args[args.index(x.id)] for c in walk(tree) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == func.name]
            return [t for c in consts for t in text(c, tree, None)]
        return []
    for f in files:
        tree = parsed(Path(f))
        for func in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
            for x in walk(func):
                if isinstance(x, ast.Dict):
                    b, more = {k.value: v for k, v in zip(x.keys, x.values) if isinstance(k, ast.Constant)}, False
                elif isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "dict":
                    b, more = {k.arg: k.value for k in x.keywords}, bool(x.args)   # dict(<the question of an agent>, ...)
                else:
                    continue
                if "raised_by" not in b and not {"action", "short"} <= set(b) or getattr(b.get("type"), "value", "") == "information":
                    continue
                said = {k: b[k].value for k in ("type", "class", "importance", "owner_only", "blocking") if isinstance(b.get(k), ast.Constant)}
                for t in text(b.get("action", b.get("raised_by")), tree, func):
                    q = out.setdefault(t.split(":")[0], {"code": set(), "owner_only": True, "levels": set(), "rated": False, "waits": set()})
                    q["code"].add(func.name)
                    q["owner_only"] &= said.get("owner_only") is True
                    if more and "importance" not in b:
                        q["rated"] = True
                    else:
                        q["levels"].add(hips.importance(said))
                    q["waits"].add(said.get("blocking"))
    return out


# ---- the code of a team ----------------------------------------------------------------------------------------------------

def code(folder):
    """The pack.py of a team folder, also of one outside factory/packs. This runs its top level, as the factory does."""
    from factory import packs
    folder = Path(folder).resolve()
    name = f"factory.packs.{folder.name}"
    if folder.parent == teams.PACKS.resolve():
        return importlib.import_module(name + ".pack")
    mine = lambda: [m for m in sys.modules if m == name or m.startswith(name + ".")]
    kept, had = {m: sys.modules.pop(m) for m in mine()}, packs.__dict__.pop(folder.name, None)
    packs.__path__.insert(0, str(folder.parent))
    try:
        importlib.invalidate_caches()
        return importlib.import_module(name + ".pack")
    finally:
        packs.__path__.remove(str(folder.parent))
        for m in mine():
            del sys.modules[m]
        sys.modules.update(kept)
        packs.__dict__.pop(folder.name, None)
        if had:
            setattr(packs, folder.name, had)


class Slot(dict):
    """Stands for the input of a task that does not exist: every field gives its own name."""

    def __missing__(self, k):
        return f"<{k}>"

    def get(self, k, default=None):
        return f"<{k}>"


def read_files(pack, trace, name):
    """What `read_scope` allows this worker, or None when it depends on more than the task."""
    node = trace._file(trace.folder / "pack.py")[0].get("read_scope")
    if node is None or any(isinstance(x, ast.Name) and x.id in ("db", "con") for x in walk(node)):
        return None   # it reads the ledger
    try:
        return ["the text under review" if str(x) == "<artifact>" else str(x) for x in pack.read_scope(Slot(type=name), Slot())]
    except Exception:
        return None


def lacks(folder):
    """What the profile of a team still needs, as sentences: a right in team.toml that the code does not have, or something that the
    code can do and team.toml does not name. Only for a folder without other problems.
    @relation(SF-TEAM-002, scope=function)"""
    team, trace = teams.load(folder), Trace(folder)
    try:
        pack = code(folder)
        types = dict(pack.TASK_TYPES)
    except Exception as e:
        return [f"pack.py does not start: {type(e).__name__}: {e}."]
    out, tooled = [], trace.named("agent_mcp", types)
    for n, r in team["roles"].items():
        t = types.get(n)
        if t is None:
            out.append(f"Role '{n}' is not in TASK_TYPES in pack.py.")
            continue
        for field, said, real in (("as", r["as"], t.get("role")), ("tools", r.get("tools", []), t.get("tools", [])), ("writes", r.get("writes", []), t.get("scope", [])),
                                  ("read_limited", r.get("read_limited", False), bool(t.get("read_scoped"))), ("program", "program" in r, bool(t.get("runner_task")))):
            if said != real:
                out.append(f"Role '{n}': '{field}' in team.toml is {said!r}, but pack.py gives {real!r}. The factory runs with pack.py.")
        got = trace.reach(r["program"] if "program" in r else "agent_mcp") if "program" in r or n in tooled else {"boxes": {}, "box_online": None, "online": None}
        way = got["online"] or got["box_online"]
        if way and "online" not in r and "offline" not in r:
            out.append(f"Role '{n}' can reach the network ({' > '.join(way[-3:])}). Say in 'online' what for and what goes out, or in 'offline' why it does not.")
        if not way and ("offline" in r or ("online" in r and r.get("agent_code") != "online")):
            out.append(f"Role '{n}' has 'online' or 'offline', but nothing in its code reaches the network.")
        if got["boxes"] and "sandbox" not in r:
            out.append(f"Role '{n}' starts a sandbox ({' > '.join(next(iter(got['boxes'].values()))[-3:])}). Say in 'sandbox' what runs there, and in 'agent_code' whether agents wrote it.")
        if not got["boxes"] and "sandbox" in r:
            out.append(f"Role '{n}' has 'sandbox', but its code starts none.")
    for n in sorted(set(types) - set(team["roles"]) - set(hips.TASK_TYPES)):
        out.append(f"TASK_TYPES in pack.py has the worker '{n}', but team.toml has no role with that name.")
    for p in sorted({p for b in boxes(team, trace) for p in b["places"] if not b["places"][p]["what"]}):
        out.append(f"The table [sandbox] does not say what '{p}' is. A sandbox of this team shows that place.")
    return out


# ---- the parts of the profile ----------------------------------------------------------------------------------------------

def place(p, own):
    """What a place inside a sandbox is: the team's own words first, then those of the core. A folder counts for all in it."""
    for words in (own, PLACES):
        for k in sorted(words, key=len, reverse=True):
            if p == k or p.startswith(k + "/"):
                return words[k]
    return ""


def boxes(team, trace):
    """The sandboxes of a team, each with who starts it and its places."""
    out = {}
    tooled = trace.named("agent_mcp", team["roles"])
    for n, r in team["roles"].items():
        if "program" not in r and n not in tooled:
            continue
        got = trace.reach(r.get("program", "agent_mcp"))
        for (f, name) in got["boxes"]:
            b = out.setdefault((f, name), {"name": f"{f.stem}.{name}", "file": f"factory/{f.relative_to(ROOT)}" if f.is_relative_to(ROOT) else f.name, "used_by": [], "online_for": [], "installs": False, "places": {
                p: {"how": sorted(k), "what": place(p, team.get("sandbox", {}))} for p, k in trace.mounts(f, name).items()}})
            b["used_by"].append(n)
            b["installs"] |= got["env"] and (f.stem, name) == ("analysis", "run")
            if "--share-net" in {getattr(x, "value", None) for x in walk(trace._file(f)[0][name])} and got["box_online"]:
                b["online_for"].append(n)
    return [out[k] for k in sorted(out, key=lambda k: (str(k[0]), k[1]))]


def rate(w):
    """(level, why, what holds it) of one worker, from its rights. `online` in team.toml begins with what for, then comes what holds it.
    @relation(SF-TEAM-003, scope=function)"""
    web, files = [t for t in w["tools"] if t in WEB], [t for t in w["tools"] if t in FILES]
    goal, _, holds = w["online"].partition(". ")
    if web and files:
        return 4, "It reads the files of the project and also uses the web. What it has read can go out in an address or in search words.", "Only its instructions. The guard sees the address, but does not look for words of the project in it."
    if w["agent_code"] == "online":
        return 4, f"Code that an agent wrote runs with a way out of this computer, {goal}.", holds or "Nothing is named."
    if w["pays"]:
        return 4, "It spends money besides its own AI model.", holds or "Nothing is named."
    if web:
        return 3, "It uses the web. Words of its task can go out, and text from strangers comes in.", "It has no tool for files, so only the text of its task can go out."
    if w["online"]:
        return 3, f"It reaches the network {goal}.", holds or "Nothing is named."
    if w["agent_code"]:
        return 2, "It runs code that agents wrote.", "The sandbox: no network, no home folder, and only the places named below."
    return 1, "It has no web and starts no code of agents." if w["kind"] == "agent" else "It starts no code of agents and has no network.", "The check of its changes before they go in."


def short(globs):
    """File patterns for a reader: `package.json` and `*/package.json` are one."""
    out = {}
    for g in globs:
        k = re.sub(r"^(\*/)+", "", g)
        out[k] = out.get(k, False) or k != g
    return [k + (" (also in folders)" if deep else "") for k, deep in out.items()]


def span(s):
    return f"{s // 60} minutes" if s < 7200 else f"{s / 3600:g} hours"


def say(w):
    """The rights of one worker as short texts, the same on every page."""
    some = "only " + ", ".join(w["read_files"]) if w["read_files"] else "only the files that the code of the team names for the stage"
    return {"reads": {"none": "no file, only the text of its task", "some": some, "project": "all files of the project", "program": "not limited: it is code of the factory"}[w["reads"]],
            "writes": "only the files that the code of the team names for the run" if w["writes_set_by_code"] else ", ".join(short(w["writes"])) or "nothing",
            "web": {(): "no", WEB: "searches and opens pages", ("WebFetch",): "opens pages, no search"}.get(tuple(w["web"]), ", ".join(w["web"])),
            "runs": (w["sandbox"] or ("code of agents" if w["agent_code"] else "nothing")),
            "time": ("set by the code for each run" if w["seconds_set_by_code"] else span(w["seconds"])) + (f", {w['turns']} turns" if w["turns"] else ""),
            "money": f"{w['usd']:g} USD" if w["usd"] else "besides its own model, see below" if w["pays"] else "none"}


def workers(team, pack, trace):
    tooled, late = trace.named("agent_mcp", team["roles"]), trace.named("task_timeout", team["roles"])
    out = []
    for n, r in {**team["roles"], **{n: {"as": t["role"], "records": [], "core": True} for n, t in hips.TASK_TYPES.items() if n in pack.TASK_TYPES}}.items():
        t = pack.TASK_TYPES[n]
        agent, tools, limited = not t.get("runner_task"), list(t.get("tools", [])), bool(t.get("read_scoped"))
        off = [x for x in tools if limited and x in ("Glob", "Grep")]   # the guard refuses them for these roles
        w = {"name": n, "as": r["as"], "kind": "agent" if agent else "program", "core": bool(r.get("core")), "reviews": bool(r.get("reviews")),
             "steps": [s["id"] for s in [{"id": "lab", **team.get("lab", {})}, *team["steps"]] if any(n in [*x.get("work", []), *x.get("may_add", [])] for x in [s, *s.get("mode", {}).values()])],
             "tools": [x for x in tools if x not in off], "tools_off": off, "own_tool": n in tooled, "web": [x for x in tools if x in WEB],
             "reads": "program" if not agent else "none" if not set(tools) & set(FILES) else "some" if limited else "project",
             "read_files": read_files(pack, trace, n) if limited and n in team["roles"] else None,
             "writes": list(t.get("scope", [])), "writes_set_by_code": bool(r.get("write_limited")),
             "sandbox": r.get("sandbox", ""), "agent_code": r.get("agent_code", ""), "online": r.get("online", ""), "offline": r.get("offline", ""),
             "pays": not agent and bool(t.get("est_cost_usd")), "usd": t.get("max_budget_usd") or 0, "seconds": t.get("timeout_s", TIME_S), "seconds_set_by_code": n in late,
             "turns": t.get("max_turns", 0), "model": t.get("model", MODEL) if agent else "", "after_yes": r.get("after_yes", ""), "once_per": r.get("once_per", ""), "outside": r.get("outside", ""),
             "expert": r.get("expert", ""), "beyond_reading": r.get("beyond_reading", "")}
        w["level"], w["why"], w["held_by"] = rate(w)
        w["say"] = say(w)
        out.append(w)
    order = ["lab", *[s["id"] for s in team["steps"]]]
    crew = {i: [n for x in [s, *s.get("mode", {}).values()] for n in [*x.get("work", []), *x.get("may_add", [])]] for i, s in [("lab", team.get("lab", {})), *[(s["id"], s) for s in team["steps"]]]}
    return sorted(out, key=lambda w: (order.index(w["steps"][0]), crew[w["steps"][0]].index(w["name"])) if w["steps"] else (len(order), w["core"]))   # in the order of the work


def people(team, pack, trace):
    """Each point where a person can be asked: when, how important, who may answer, and what an answer that does not come means."""
    out, judged = [], hasattr(pack, "sweep")
    for s in [{"id": "lab", **team["lab"]}] if "lab" in team else []:
        if s.get("owner"):
            out.append({"id": "signature", "at": ["lab"], "when": f"You decide: {s['owner']}", "levels": [], "rated": False, "who": "owner", "waits": True, "from": "team"})
    for s in team["steps"]:
        for m, x in [(None, s), *s.get("mode", {}).items()]:
            if x.get("owner"):
                only = m or (s["modes"][0] if len(s.get("modes", [])) == 1 and len(team["modes"]) > 1 else "")
                out.append({"id": "signature", "at": [s["id"]], "when": f"You decide{f' in a {only} project' if only else ''}: {x['owner']}", "levels": [], "rated": False, "who": "owner", "waits": True, "from": "team"})
    asks, core = questions(sorted(trace.folder.glob("*.py"))), questions(sorted(p for p in (ROOT / "core").glob("*.py") if p.name != "missions.py"))

    def row(i, when, at, q, may, whose):
        waits = {True: True, False: False}.get(next(iter(q["waits"])) if len(q["waits"]) == 1 else None)
        return {"id": i, "at": at, "when": when, "levels": sorted(q["levels"]), "rated": q["rated"], "who": "judges" if may else "owner", "waits": waits, "from": whose}
    for q in team.get("questions", []):
        out.append(row(q["id"], q["when"], q.get("from", []), asks[q["id"]], bool(q.get("judges")), "team"))
    experts = getattr(pack, "EXPERTS", None)
    for w, at in (experts or {}).get("asks", {}).items():
        here = [s["id"] for s in team["steps"] if at in (s["id"], s.get("stage")) and w in s.get("work", [])]
        out.append({"id": "expert", "at": here or [at], "when": f"the agent {w.replace('_', ' ')} lacks knowledge about the subject that no file answers", "levels": [], "rated": False, "who": "expert", "waits": None, "from": "team"})
    yes = {r.get("after_yes") for r in team["roles"].values()}
    for i, when in teams.CORE_QUESTIONS.items():
        if (i in ("interview", "card_departure") and not experts) or (i == "gpu_rent" and i not in yes) or (i == "idle" and "stage" in team["steps"][0]) or i not in core:
            continue
        out.append(row(i, when, [], core[i], judged and not core[i]["owner_only"] and i not in hips.OWNER_ONLY_ACTIONS, "core"))
    return out


def spoken(q):
    """Level, answer and silence of one question as short texts."""
    lv = " or ".join(str(n) for n in q["levels"])
    return {**q, "say": {"level": "always yours" if q["id"] == "signature" else "no level" if q["who"] == "expert" else f"{lv}, or as the agent rates it" if q["rated"] and lv else "as the agent rates it" if q["rated"] else lv,
                         "who": {"judges": "AI judges up to your line, you above it", "owner": "only you", "expert": "a person from your list. Nobody fits: you"}[q["who"]],
                         "silent": "It goes on with its assumption, or its stage waits when it asked for that" if q["who"] == "expert" else
                         {True: "What it holds stands still", False: "Other work goes on", None: "Stands still or goes on, as the question says"}[q["waits"]]}}


def risk(ws):
    """The highest level that a team reaches without the owner, who reaches it, and what is possible only after a yes."""
    free = [w for w in ws if not w["after_yes"] and not w["core"]]
    top = max((w["level"] for w in free), default=1)
    return {"level": top, "workers": [w["name"] for w in free if w["level"] == top], "why": list(dict.fromkeys(w["why"] for w in free if w["level"] == top)),
            "held_by": list(dict.fromkeys(w["held_by"] for w in free if w["level"] == top)), "count": {str(n): sum(w["level"] == n for w in free) for n in (1, 2, 3, 4)},
            "after_yes": [{"name": w["name"], "level": w["level"], "why": w["why"], "question": w["after_yes"]} for w in ws if w["after_yes"]],
            "facts": {k: [w["name"] for w in free if t(w)] for k, t in FACTS.items()}}


FACTS = {"web": lambda w: bool(w["web"]), "files_and_web": lambda w: bool(w["web"]) and w["reads"] in ("project", "some"), "agent_code": lambda w: bool(w["agent_code"]),
         "agent_code_online": lambda w: w["agent_code"] == "online", "online": lambda w: bool(w["online"]), "pays": lambda w: w["pays"]}


def gates_of(team, step):
    """The conditions of the gate, each once. One that holds in one mode only says so."""
    if step["id"] == "lab" or len(team["modes"]) < 2:
        return teams.conditions(team, step)
    mine = [m for m in team["modes"] if m in step.get("modes", team["modes"])]
    by = {m: teams.conditions(team, next(s for s in teams.steps_in(team, m) if s["id"] == step["id"])) for m in mine}
    return [{**g, **({"mode": m} if len(mine) > 1 and any(g not in by[x] for x in mine) else {})} for i, m in enumerate(mine) for g in by[m] if all(g not in by[x] for x in mine[:i])]


def profile(folder):
    """The whole profile as data. TeamError when the folder has a problem.
    @relation(SF-TEAM-001, scope=function)"""
    team, trace = teams.load(folder), Trace(folder)
    if bad := lacks(folder):
        raise teams.TeamError(folder, bad)
    pack = code(folder)
    ws = workers(team, pack, trace)
    ends = [[x["files"] for s in teams.steps_in(team, m) if (x := {**s, **s.get("mode", {}).get(m, {})}).get("files")] for m in team["modes"]]
    last = list(dict.fromkeys(f for e in ends if e for f in e[-1]))   # what the last stage with files makes, in each mode
    steps = [{"id": s["id"], "label": s.get("label", "The lab"), "modes": s.get("modes", []) if len(team["modes"]) > 1 else [], "command": "stage" in s,
              **{k: s.get(k, []) for k in ("work", "may_add", "takes", "makes", "files", "checks", "carried_checks", "verdict", "owner")},
              "other": {m: x for m, x in s.get("mode", {}).items()}, "gate": [g for g in gates_of(team, s)],
              "back": [{"to": b.get("to", ""), "by": b["by"], "when": b["when"], "limit": b.get("limit", ""), "modes": b.get("modes", [])} for b in team.get("back", []) if s["id"] in b["from"]],
              "level": max((w["level"] for w in ws if s["id"] in w["steps"] and not w["after_yes"]), default=1)}
             for s in ([{"id": "lab", **team["lab"]}] if "lab" in team else []) + team["steps"]]
    pk = team.get("package", {})
    return {"name": team["name"], "purpose": team["purpose"], "modes": team["modes"], "ends": team.get("ends", {}), "fresh": FRESH,
            "in": {"starts_with": team["starts_with"], "packages": pk.get("takes", [])}, "out": {"files": pk.get("files") or last, "package": pk.get("gives", "")},
            "steps": steps, "limits": {n: {"meaning": x["meaning"], "numbers": {k: v for k, v in x.items() if k != "meaning"}} for n, x in team.get("limits", {}).items()},
            "people": [spoken(q) for q in people(team, pack, trace)], "judges": hasattr(pack, "sweep"), "workers": ws, "boxes": boxes(team, trace), "blocked_addresses": len(getattr(pack, "BLOCKED_URLS", [])),
            "risk": risk(ws), "rules": [{"held": h, "text": t} for h, t in RULES], "scale": {str(k): v for k, v in SCALE.items()}, "rule": {str(k): v for k, v in RULE.items()}}
