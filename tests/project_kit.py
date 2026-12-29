"""Two small teams for the tests of handovers and projects: `scout` writes a brief, `maker` takes it and writes a product.

Home() is a temporary HOME with its own copy of the factory, both teams in factory/packs, and a fake `claude`. Each team has one step
with a writer and a critic. The fake writes what it was ordered into its file, so a test can see what reached the agent.
FAKE_USD is the cost of one run, FAKE_BUDGET the most it may cost, FAKE_SLEEP its seconds, FAKE_LONG makes the list of sources long. FAKE_BAD=<team> makes that team's critic refuse, and then the job stops.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TOML = '''name = "{name}"
purpose = "Test team."
modes = ["exploratory"]
ends = {{ exploratory = "reported" }}
starts_with = ["charter", "card"]

[package]
{package}

[lab]
takes = ["charter"]
code = ["on_lab_created", "spawn_candidates"]

[[steps]]
id = "0-write"
label = "Write"
work = ["write", "review"]
takes = ["card"]
makes = ["{record}"]
files = ["{file}"{more}]
verdict = "ACCEPT"

[roles.write]
as = "writer"
prompt = "prompts/write.md"
tools = ["Write"]
writes = ["{file}"{more}]
records = ["{record}"]

[roles.review]
as = "critic"
reviews = true
prompt = "prompts/review.md"
tools = ["Read"]
records = ["verdict"]
'''
PACK = '''"""Test team (tests/project_kit.py)."""
import json
import os
import time
from pathlib import Path

NAME, FILE, RECORD = "{name}", "{file}", "{record}"
FIRST_STAGE = "0-write"
STAGE_LABELS = ["Write"]
STAGES = {{"0-write": {{"next": "reported", "needs": [RECORD, "verdict:ACCEPT"]}}}}
OUT = {{"type": "object", "properties": {{"handoff": {{"type": "string"}}}}, "required": ["handoff"]}}
TASK_TYPES = {{"write": {{"role": "writer", "tools": ["Write"], "scope": [FILE{more}], "max_turns": 9, "max_budget_usd": float(os.environ.get("FAKE_BUDGET", "0.5")), "schema": OUT}},
              "review": {{"role": "critic", "tools": ["Read"], "scope": [], "max_turns": 9, "max_budget_usd": float(os.environ.get("FAKE_BUDGET", "0.5")),
                         "schema": {{"type": "object", "properties": {{"handoff": {{"type": "string"}}, "verdict": {{"type": "string"}}}}, "required": ["handoff", "verdict"]}}}}}}


def write(con, project, kind, stage, body, run=None):
    con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)", (project, kind, stage, json.dumps(body), run, "runner", time.time()))


def newest(con, project, kind):
    return con.execute("SELECT * FROM records WHERE project=? AND kind=? ORDER BY id DESC LIMIT 1", (project, kind)).fetchone()


def on_lab_created(con, lab):
    write(con, lab, "card", "0-question", {{"id": "T1", "title": "the job", "order": json.loads(newest(con, lab, "charter")["body"])["text"]}})


def spawn_candidates(con, lab):
    return [("T1", "exploratory", "the order of the owner", None)]


def card_record(con, project, card):
    return newest(con, project, "card")


def stage_plan(stage, mode):
    return ["write", "review"]


def build_prompt(con, proj, task, inp):
    row = newest(con, proj["id"], "card")
    return "CTX" + json.dumps({{"team": NAME, "file": FILE, "order": json.loads(row["body"])["order"]}}), [row["id"]]


def check_output(con, proj, task, out, folder):
    return []


def ingest(con, proj, task, run_id, out):
    write(con, proj["id"], RECORD if task["type"] == "write" else "verdict", task["stage"], out, run_id)
    if out.get("verdict") == "REVISE":
        con.execute("UPDATE projects SET status='stopped' WHERE id=?", (proj["id"],))
'''
FAKE = '''#!/usr/bin/python3
"""factory-fake-claude: the agents of the test teams. It asks the real guard before it writes, like Claude Code."""
import json, os, shlex, subprocess, sys, time
from pathlib import Path
if "--version" in sys.argv:
    print("VERSION (Claude Code)"); sys.exit(0)
text = sys.stdin.read()
ctx = json.JSONDecoder().raw_decode(text[text.index("CTX") + 3:])[0]
task = dict(kv.split("=", 1) for kv in os.environ["OTEL_RESOURCE_ATTRIBUTES"].split(","))["factory.task"]
hooks = json.loads(Path(sys.argv[sys.argv.index("--settings") + 1]).read_text())["hooks"]["PreToolUse"]
call = json.dumps({"tool_name": "Write" if task == "write" else "Read", "tool_input": {"file_path": str(Path.cwd() / ctx["file"]), "content": "x"}})
assert all(subprocess.run(shlex.split(h["command"]), input=call, text=True).returncode != 2 for m in hooks for h in m["hooks"])
time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
if task == "write":
    if ctx["team"] == "scout":
        Path("sources.md").write_text("[T1] https://example.org/wc\\n" + "x" * int(os.environ.get("FAKE_LONG", "0")))
    Path(ctx["file"]).write_text(f"# {ctx['team']} made this\\n\\nOrdered:\\n{ctx['order']}\\n")
    out = {"handoff": "written", "recommendation": "build"}
else:
    out = {"handoff": "read", "verdict": "REVISE" if os.environ.get("FAKE_BAD") == ctx["team"] else "ACCEPT"}
usage = {"input_tokens": 1, "output_tokens": 1}
print(json.dumps({"type": "assistant", "message": {"id": "m", "usage": usage}}))
usd, most = float(os.environ.get("FAKE_USD", "0.5")), float(sys.argv[sys.argv.index("--max-budget-usd") + 1]) if "--max-budget-usd" in sys.argv else 1e9
print(json.dumps({"type": "result", "subtype": "error_max_budget_usd" if usd > most else "success", "is_error": usd > most, "num_turns": 1, "total_cost_usd": min(usd, most), "usage": usage,
                  "modelUsage": {}, "session_id": "fake", "permission_denials": [], "structured_output": out}))
'''
TEAMS = {"scout": dict(package='gives = "product_brief"\nrecord = "brief"\nfiles = ["brief.md", "sources.md"]', record="brief", file="brief.md", more=', "sources.md"'),
         "maker": dict(package='takes = ["product_brief"]', record="product", file="product.md", more="")}


class Home:
    """A temporary HOME. Nothing in it can reach the real one: every path of the factory comes from HOME."""

    def __init__(self, base=None):
        self.path = Path(tempfile.mkdtemp(dir=base))
        skip = shutil.ignore_patterns("__pycache__")
        for d in ("factory", "bin"):
            shutil.copytree(ROOT / d, self.path / d, ignore=skip)
        (self.path / "tests").mkdir()
        shutil.copy2(ROOT / "tests" / "kill_at.py", self.path / "tests")
        for n, t in TEAMS.items():
            f = self.path / "factory" / "packs" / n
            (f / "prompts").mkdir(parents=True)
            (f / "team.toml").write_text(TOML.format(name=n, **t))
            (f / "pack.py").write_text(PACK.format(name=n, **t))
            (f / "README.md").write_text("# Test\n\n## What it makes\n\n## Its stages\n\n## What makes it special\n\n## When it asks the owner\n")
            for p in ("write", "review"):
                (f / "prompts" / f"{p}.md").write_text("Test.\n")
        version = next(x for x in (ROOT / "factory/core/runner.py").read_text().splitlines() if x.startswith("CLAUDE_VERSION")).split('"')[1]
        (self.path / "fake").mkdir()
        (self.path / "fake" / "claude").write_text(FAKE.replace("VERSION", version))
        (self.path / "fake" / "claude").chmod(0o755)
        self.projects = self.state("projects")

    def copy(self, name):
        """The same moment again, for one more try. Folders in the ledgers stay those of the first home, so no old job may work on in a copy."""
        h = Home.__new__(Home)
        h.path = Path(f"{self.path}-{name}")
        shutil.copytree(self.path, h.path, symlinks=True)
        h.projects = h.state("projects")
        return h

    def state(self, team):
        return self.path / ".local/share" / f"factory-{team}"

    def env(self, team=None, **more):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_", "CLAUDE"))}
        env.update(HOME=str(self.path), PATH=f"{self.path / 'fake'}:{self.path / 'bin'}:{env['PATH']}", FACTORY_DISK_FLOOR="0", FACTORY_TEST_PROCESS="1", FACTORY_PUSH_CMD="true")
        env.update({"FACTORY_PACK": team, "FACTORY_STATE": str(self.state(team))} if team else {}, **more)
        return env

    def run(self, *args, team=None, kill=None, code=0, **more):
        """`factory` of a team, or `factory-project`. kill=N: end it with SIGKILL before its Nth effect. code=None: any exit is fine."""
        if kill is not None:
            env = self.env(team or "mission", **more)
            env.setdefault("FACTORY_STATE", str(self.projects))
            env["FACTORY_STATE"] = str(self.state(team) if team else self.projects)
            cmd = [sys.executable, "-W", "ignore", str(self.path / "tests" / "kill_at.py"), str(kill)]
        else:
            env, cmd = self.env(team, **more), ["factory" if team else "factory-project"]
        p = subprocess.run([*cmd, *map(str, args)], env=env, cwd=self.path, capture_output=True, text=True, timeout=250)
        assert code is None or p.returncode == code, f"{args}: exit {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-3000:]}"
        return p

    def rows(self, team, sql, *a):
        f = self.state(team) / "ledger.sqlite"
        if not f.exists():
            return []
        con = sqlite3.connect(f)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, a)]
        finally:
            con.close()

    def questions(self, team, open_only=True):
        rows = [{"id": r["id"], **json.loads(r["body"])} for r in self.rows(team, "SELECT id, body FROM records WHERE kind='interaction_point' ORDER BY id")]
        return [r for r in rows if not open_only or r.get("status") != "applied"]


NEW = ("new", "p07", "--goal-file", "goal.md", "--teams", "scout,maker", "--title", "Word counter")
OWNER = ("--writer", "owner:cli")


def home(limit=80, work=True, teams="scout,maker", **more):
    h = Home()
    (h.path / "goal.md").write_text("Build a word counter.\n")
    h.run(*[teams if x == "scout,maker" else x for x in NEW], "--limit", limit, **more)
    if work:
        h.run("run", "--work", **more)
    return h


def answer(h, choice, *more, code=0, **env):
    return h.run("answer", h.questions("projects")[0]["id"], choice, *OWNER, *more, code=code, **env)
