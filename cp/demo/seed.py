"""Demo ledger for the control plane: every lab, project, run and number here is invented.

usage: FACTORY_STATE=<new temporary folder> seed.py create | step
It refuses a state folder without the marker file that demo.ts writes, so it can never touch a real ledger.
"""
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
STATE = Path(os.environ.get("FACTORY_STATE") or "/nonexistent")
if not (STATE / "DEMO").is_file():
    raise SystemExit("seed.py works only on a demo state (no DEMO marker file in FACTORY_STATE)")

from factory.core import db  # noqa: E402
from factory.packs.research import pack as research  # noqa: E402

STAGES = list(research.stages("exploratory"))
WORK = {"0-question": "synthesize", "1-novelty": "novelty", "2-data": "data_plan", "3-design": "analysis_plan", "4-access": "access",
        "5-analysis": "analysis_script", "6-claims": "interpret", "7-verification": "converge", "8-writing": "write_report", "9-paper-review": "panel_primed"}
NOW = time.time()
FAR = NOW + 10 * 365 * 86400
LABS = [("moss", "Moss Lab: clocks in plants"), ("echo", "Echo Lab: sound in empty rooms"), ("kite", "Kite Lab: wind near the ground")]
P = [   # id, lab, title, stage, status, what happens now
    ("moss-01", "moss", "Does moss keep time in the dark?", "5-analysis", "active", "run"),
    ("moss-02", "moss", "Shade maps from phone photos", "2-data", "active", "queued"),
    ("moss-03", "moss", "Watering by drum rhythm", "7-verification", "active", "owner"),
    ("moss-04", "moss", "Fern growth on north walls", "reported", "reported", ""),
    ("moss-05", "moss", "Leaf angles at noon", "reported", "reported", ""),
    ("moss-06", "moss", "Lichen as a slow barometer", "0-question", "paused", ""),
    ("echo-01", "echo", "Which stairwell sings the longest?", "5-analysis", "active", "back"),
    ("echo-02", "echo", "Carpet and the lost consonants", "8-writing", "active", "run"),
    ("echo-03", "echo", "Clap tests in glass houses", "1-novelty", "active", "run"),
    ("echo-04", "echo", "Bells under snow", "reported", "reported", ""),
    ("echo-05", "echo", "Humming bridges in autumn", "3-design", "stopped", ""),
    ("kite-01", "kite", "Gusts between two hedges", "4-access", "active", "ready"),
    ("kite-02", "kite", "Paper wings at walking speed", "6-claims", "active", "fault"),
    ("kite-03", "kite", "Why do tails calm a kite?", "2-data", "active", "run"),
    ("kite-04", "kite", "Sand ripples as wind diaries", "reported", "reported", ""),
    ("kite-05", "kite", "Dandelion range on a calm day", "reported", "reported", ""),
    ("kite-06", "kite", "Umbrella failure angles", "reported", "reported", ""),
]
rnd = random.Random(7)


def rid(t):
    return time.strftime("r%Y%m%d%H%M%S", time.gmtime(t)) + f"-{rnd.randrange(16 ** 6):06x}"


def task(c, pid, typ, stage, status, ago=0.0, live=False):
    t = NOW - ago
    n = c.execute("INSERT INTO tasks(project, type, stage, status, created, created_by, lease_deadline) VALUES(?,?,?,?,?,?,?)",
                  (pid, typ, stage, status, t, "demo", FAR if live else None)).lastrowid
    run = None
    if status in ("done", "failed", "running"):
        run = rid(t)
        end = None if live else t + rnd.uniform(60, 900)
        c.execute("INSERT INTO runs(id, task, role, started, ended, outcome, failure_class, model, cost_usd, turns, reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (run, n, research.TASK_TYPES.get(typ, {}).get("role", "runner" if typ == "trial" else "critic"), t, end, None if live else "passed" if status == "done" else "failed",
                   "check" if status == "failed" else None, "demo", None if live else round(rnd.uniform(0.05, 1.6), 3), None if live else rnd.randrange(4, 40),
                   "demo: two numbers in the claims do not match the result file" if status == "failed" else ""))
    return n, run


def record(c, pid, kind, stage, body, run=None):
    c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
              (pid, kind, stage, json.dumps(body), run, "runner", time.time()))


def project(c, pid, lab, title, stage, status="active", kind=None, pack="research"):
    c.execute("INSERT INTO projects(id, pack, lab, title, stage, status, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?,?,?)",
              (pid, pack, lab, title, stage, status, "exploratory", "/nonexistent/demo", NOW - 9e5 + c.total_changes, kind))


def create():
    c = db.connect()
    for lab, title in LABS:
        project(c, f"{lab}-lab", lab, title, "0-question", kind="lab")
        for i in range(3):
            task(c, f"{lab}-lab", "synthesize", "0-question", "done", 8e5 - i * 3e4)
    for pid, lab, title, stage, status, act in P:
        project(c, pid, lab, title, stage, status)
        at = STAGES.index(stage) if stage in STAGES else len(STAGES)
        for i in range(at):
            _, run = task(c, pid, WORK[STAGES[i]], STAGES[i], "done", 6e5 - i * 4e4 - rnd.uniform(0, 9e3))
            db.event(c, "advanced", pid, frm=STAGES[i], to=(STAGES + ["reported"])[i + 1], by="demo")
        if act == "run":
            task(c, pid, WORK[stage], stage, "running", rnd.uniform(60, 1500), live=True)
        elif act == "queued":
            task(c, pid, WORK[stage], stage, "queued")
        elif act == "ready":
            _, run = task(c, pid, "access", stage, "done", 4000)
            record(c, pid, "access", stage, {"note": "demo"}, run)
        elif act == "fault":
            task(c, pid, WORK[stage], stage, "failed", 900)
        elif act == "owner":
            record(c, pid, "interaction_point", stage, {"type": "decision", "class": "interpretation", "importance": 3, "short": "Count the rainy days, or leave them out?",
                   "question": "Four of the thirty days had rain. The result is smaller with them. Which version goes into the report?",
                   "options": ["count them", "leave them out", "report both"], "default": "report both"})
        elif act == "back":
            db.event(c, "advanced", pid, frm="5-analysis", to="6-claims", by="demo")
            db.event(c, "advanced", pid, frm="6-claims", to="7-verification", by="demo")
            db.event(c, "advanced", pid, frm="7-verification", to="5-analysis", by="demo")
            task(c, pid, "analysis_script", stage, "running", 420, live=True)
    # an experiment lab: hundreds of trials, shown only as counts
    for pid, title, done, open_, status in (("maze-01", "Left turns or right turns first?", 268, 0, "active"), ("maze-02", "Smaller mazes, same lesson", 61, 42, "active"),
                                            ("maze-03", "Mazes with one moving wall", 18, 6, "paused_spend")):
        project(c, pid, "Maze Lab", title, "experiment", status, "experiment", "experiment")
        for i in range(3):
            task(c, pid, "design_review", "experiment", "done", 5e5 - i * 1e4)
        for i in range(done):
            task(c, pid, "trial", "experiment", "failed" if pid == "maze-01" and i in (40, 41, 97) else "done", 4e5 - i * 300)
        if pid == "maze-02":
            for i in range(2):
                task(c, pid, "trial", "experiment", "running", 200 + 90 * i, live=True)
        for i in range(open_):
            task(c, pid, "trial", "experiment", "queued")


def step():
    """One small change of the demo story: a run ends, its project moves on, the next run starts."""
    c = db.connect()
    rows = c.execute("SELECT t.id, t.project, p.stage FROM tasks t JOIN projects p ON p.id=t.project WHERE t.status='running' AND p.kind IS NULL "
                     "ORDER BY t.id LIMIT 1").fetchall()
    if not rows:
        return
    tid, pid, stage = rows[0]
    c.execute("BEGIN IMMEDIATE")
    c.execute("UPDATE runs SET ended=?, outcome='passed', cost_usd=0.4, turns=12 WHERE task=? AND ended IS NULL", (time.time(), tid))
    c.execute("UPDATE tasks SET status='done', lease_deadline=NULL WHERE id=?", (tid,))
    i = STAGES.index(stage)
    if stage == "9-paper-review" and random.random() < 0.5:
        new = "5-analysis"
    else:
        new = (STAGES + ["reported"])[i + 1]
    c.execute("UPDATE projects SET stage=?, status=? WHERE id=?", (new, "reported" if new == "reported" else "active", pid))
    db.event(c, "advanced", pid, frm=stage, to=new, by="demo")
    if new != "reported":
        global NOW
        NOW = time.time()
        rnd.seed(NOW)
        task(c, pid, WORK[new], new, "running", live=True)
    c.execute("COMMIT")


if __name__ == "__main__":
    {"create": create, "step": step}[sys.argv[1]]()
