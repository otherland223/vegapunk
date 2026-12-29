"""Compares a team.toml with the pack.py next to it. Used by test_teams.py."""
import ast
import inspect
from pathlib import Path


def drift(teams, team, pack, plan=None, not_ours=()):
    """Every place where the description and the code say different things. plan(step, mode) replaces pack.stage_plan where the
    code queues a step in parts; not_ours are workers that the core adds to the pack."""
    out = []

    def same(what, described, code):
        if described != code:
            out.append(f"{what}: team.toml says {described!r}, the code says {code!r}")
    same("name", team["name"], pack.NAME)
    gated = "stage" not in team["steps"][0]
    if gated:
        same("modes", set(team["modes"]), set(getattr(pack, "STAGES_BY_MODE", {"exploratory": 0})))
        same("labels", [s["label"] for s in team["steps"]], list(getattr(pack, "STAGE_LABELS", [])))
        same("first step", team["steps"][0]["id"], getattr(pack, "FIRST_STAGE", "0-question"))
        for mode in team["modes"]:
            code = {k: {**v, "needs": list(v["needs"])} for k, v in (pack.stages(mode) if hasattr(pack, "stages") else pack.STAGES).items()}
            same(f"gates in {mode}", teams.gate_table(team, mode), code)
            same(f"order in {mode}", [s["id"] for s in teams.steps_in(team, mode)], list(code))
            for s in teams.steps_in(team, mode):
                at = f"{s['id']} in {mode}"
                same(f"work at {at}", s.get("work", []), list((plan or pack.stage_plan)(s["id"], mode)))
                same(f"judged at {at}", set(s.get("judged", [])), set(getattr(pack, "INPUT_KINDS_BY_STAGE", {}).get(s["id"], ())))
                if hasattr(pack, "allowed_tasks"):
                    same(f"allowed at {at}", set(s.get("work", [])) | set(s.get("may_add", [])), set(pack.allowed_tasks(s["id"], mode)))
    else:
        same("stage tables", hasattr(pack, "STAGES") or hasattr(pack, "stages"), False)
        same("stage", {s["stage"] for s in team["steps"]}, {pack.STAGE})
    same("roles", set(team["roles"]), set(pack.TASK_TYPES) - set(not_ours))
    for n, r in team["roles"].items():
        t = pack.TASK_TYPES.get(n, {})
        same(f"role {n}: as", r["as"], t.get("role"))
        same(f"role {n}: tools", r.get("tools", []), t.get("tools"))
        same(f"role {n}: writes", r.get("writes", []), t.get("scope"))
        same(f"role {n}: read_limited", r.get("read_limited", False), bool(t.get("read_scoped")))
        same(f"role {n}: reviews", r.get("reviews", False), "verdict" in t.get("schema", {}).get("properties", {}))
        same(f"role {n}: is a program", "program" in r, bool(t.get("runner_task")))
        if "program" in r:
            same(f"role {n}: program", r["program"], getattr(pack.RUNNER_TASKS.get(n), "__name__", None))
        else:
            same(f"role {n}: prompt", r["prompt"], f"prompts/{n}.md")   # every pack reads the file with the worker's name
    asks = questions(sorted(Path(inspect.getfile(pack)).parent.glob("*.py")))
    same("questions", {q["id"] for q in team.get("questions", [])}, set(asks))
    for q in team.get("questions", []):
        who, only_owner = asks.get(q["id"], (set(), True))
        same(f"question {q['id']}: judges", q.get("judges", False), hasattr(pack, "sweep") and not only_owner)
        if "code" in q and not who <= {"_point"}:   # experiment asks through a helper of that name
            same(f"question {q['id']}: code", q["code"] in who, True)
    return out


def words(pack, *start):
    """Every text constant in the named functions of pack.py and in all functions of that file they call."""
    funcs = {n.name: n for n in ast.parse(Path(inspect.getfile(pack)).read_text()).body if isinstance(n, ast.FunctionDef)}
    todo, seen, out = list(start), set(), set()
    while todo:
        f = todo.pop()
        if f in seen or f not in funcs:
            continue
        seen.add(f)
        for x in ast.walk(funcs[f]):
            if isinstance(x, ast.Constant) and isinstance(x.value, str):
                out.add(x.value)
            elif isinstance(x, ast.Name):
                todo.append(x.id)
    return out


def written(pack):
    """worker -> the record kinds `ingest` writes for it through its helper rec(kind, body), read from the source."""
    tree = next(n for n in ast.parse(Path(inspect.getfile(pack)).read_text()).body if isinstance(n, ast.FunctionDef) and n.name == "ingest")
    out = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        who = {x.value for x in ast.walk(node.test) if isinstance(x, ast.Constant) and x.value in pack.TASK_TYPES}

        def visit(body, who):
            for st in body:
                if isinstance(st, ast.If):
                    inner = {x.value for x in ast.walk(st.test) if isinstance(x, ast.Constant) and x.value in pack.TASK_TYPES}
                    visit(st.body, inner or who)
                    visit(st.orelse, who - inner)
                    continue
                for x in ast.walk(st):
                    if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "rec":
                        for w in who:
                            out.setdefault(w, set()).add(x.args[0].value if isinstance(x.args[0], ast.Constant) else w)
        if who:
            visit(node.body, who)
    return out


def asked(folder):
    """What the core and the command line ask of a team: attributes of a pack, and hasattr/getattr on one."""
    out = set()
    for f in [*sorted((folder / "core").glob("*.py")), folder / "cli.py"]:
        for x in ast.walk(ast.parse(f.read_text())):
            if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id in ("pack", "PACK", "research", "experiment"):
                out.add(x.attr)
            elif isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id in ("hasattr", "getattr") and len(x.args) > 1 \
                    and isinstance(x.args[0], ast.Name) and x.args[0].id in ("pack", "PACK", "default") and isinstance(x.args[1], ast.Constant):
                out.add(x.args[1].value)
    return out


def questions(files):
    """The questions the code of these files can ask, read from the source: the text before the colon of `action`, or who raised it when
    it has none -> (the functions that ask, whether every place says that only the owner answers). Notes without an answer are left out."""
    out = {}

    def text(x, tree, func):
        """The possible values of an expression: a text, the start of an f-string, a constant, or an argument of the function."""
        if isinstance(x, ast.Constant):
            return [str(x.value)]
        if isinstance(x, ast.JoinedStr):
            return [x.values[0].value]
        if isinstance(x, ast.Call) and isinstance(x.func, ast.Name):
            return [t for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == x.func.id
                    for r in ast.walk(f) if isinstance(r, ast.Return) for t in text(r.value, tree, f)]
        if isinstance(x, ast.Name):
            consts = [n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == x.id for t in n.targets)]
            args = [a.arg for a in func.args.args] if func else []
            if x.id in args:
                consts = [c.args[args.index(x.id)] for c in ast.walk(tree) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == func.name]
            return [t for c in consts for t in text(c, tree, None)]
        return []
    for f in files:
        tree = ast.parse(Path(f).read_text())
        for func in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
            for x in ast.walk(func):
                if isinstance(x, ast.Dict):
                    b = {k.value: v for k, v in zip(x.keys, x.values) if isinstance(k, ast.Constant)}
                elif isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "dict":
                    b = {k.arg: k.value for k in x.keywords}
                else:
                    continue
                if "raised_by" not in b and not {"action", "short"} <= set(b) or getattr(b.get("type"), "value", "") == "information":
                    continue
                owner = getattr(b.get("owner_only"), "value", False) is True
                for t in text(b.get("action", b.get("raised_by")), tree, func):
                    who, only = out.get(t.split(":")[0], (set(), True))
                    out[t.split(":")[0]] = (who | {func.name}, only and owner)
    return out


FAKE = '''#!/usr/bin/python3
"""factory-fake-claude: the agents of the example team. It asks the real guard before it writes, like Claude Code."""
import json, os, shlex, subprocess, sys
from pathlib import Path
if "--version" in sys.argv:
    print("VERSION (Claude Code)"); sys.exit(0)
prompt = sys.stdin.read()
ctx = json.loads(prompt[prompt.index("\\n{"):])
task = dict(kv.split("=", 1) for kv in os.environ["OTEL_RESOURCE_ATTRIBUTES"].split(","))["factory.task"]
again = bool(ctx["findings"])


def allowed(tool, **inp):
    hooks = json.loads(Path(sys.argv[sys.argv.index("--settings") + 1]).read_text())["hooks"]["PreToolUse"]
    call = json.dumps({"tool_name": tool, "tool_input": dict(inp, file_path=str(Path.cwd() / "translation.md"))})
    return all(subprocess.run(shlex.split(h["command"]), input=call, text=True).returncode != 2 for m in hooks for h in m["hooks"])


if task == "translate":
    assert ctx["order"] == "Translate into French." and ctx["source"] == "One.\\n\\nTwo.", ctx
    if allowed("Write", content="x"):
        good = "wrong word" in str(ctx["findings"])
        Path("translation.md").write_text("Un.\\n\\nDeux !\\n" if good else "Un.\\n\\nTrois.\\n" if again else "Un.\\n")
    out = {"handoff": "translated"}
else:
    ok = allowed("Read") and "Deux" in Path("translation.md").read_text() and not os.environ.get("FAKE_NEVER")
    out = {"handoff": "read", "verdict": "ACCEPT" if ok else "REVISE", "findings": [] if ok else ["wrong word"]}
usage = {"input_tokens": 1, "output_tokens": 1}
print(json.dumps({"type": "assistant", "message": {"id": "m", "usage": usage}}))
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "total_cost_usd": 0.01, "usage": usage,
                  "modelUsage": {}, "session_id": "fake", "permission_denials": [], "structured_output": out}))
'''
