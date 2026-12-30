"""Driver for tests/test_software_interview.py: the first two stages of a software project with an interview, in its own process
(own FACTORY_STATE, fake claude first on PATH). It prints what it saw at each halt. Usage: python3 tests/sw_interview_driver.py <tmp dir>"""
import json, os, sys
from pathlib import Path

TMP = Path(sys.argv[1])
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, gates, hips, interviews, owner_actions, runner  # noqa: E402
from factory.packs.software import expert, pack  # noqa: E402
from factory import cli  # noqa: E402

pack.flow.NEW = False   # the way before: a project goes from stage to stage
PID, seen = "labI-s01", {}
stage = lambda: (con.execute("SELECT stage FROM projects WHERE id=?", (PID,)).fetchone() or [None])[0]


def drive(name, mode):
    """Works until nothing is left to do or the design is accepted, then notes the state."""
    os.environ["FAKE_SW"] = mode
    for _ in range(60):
        if stage() == "2-tests":
            break
        if not runner.work(con, pack, max_tasks=1):
            runner.tick(con, pack)
            if not con.execute("SELECT 1 FROM tasks WHERE status='queued'").fetchone():
                break
    f = db.STATE / "projects" / PID / expert.CARDS_FILE
    seen[name] = {"stage": stage(), "missing": gates.gate_status(con, pack, PID)["missing"], "open": [b["action"] for _, b in hips.open_points(con, PID)], "file": f.read_text() if f.exists() else None,
                  "verdicts": con.execute("SELECT COUNT(*) FROM records WHERE project=? AND kind='verdict' AND stage='1-design'", (PID,)).fetchone()[0],
                  "held": con.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('hold','quarantine')").fetchone()[0]}


charter = TMP / "charter.md"
charter.write_text("# Lab I\nBuild an adder service in TypeScript.\n")
assert cli.main(["lab", "labI", "--title", "Lab I", "--charter-file", str(charter), "--judge-level", "4"]) in (0, None)
con = db.connect()
drive("asked", "ask_expert")
rid = interviews.listed(con, PID)[0]["record"]
assert interviews.approve(con, rid, "expert", "TLS engineer", 25, "en", None, "owner:cli", "test")["status"] == "applied"
assert interviews.begin(con, rid)
interviews.book(con, rid, 0.5, 10)
interviews.confirm(con, rid, [{"topic": "T1", "type": "decision", "strength": "must", "statement": "Offer only TLS 1.3.", "quotes": ["only one three"]}], "0" * 64, "TLS engineer")
drive("departed", "depart,forget_card")
point = next(r["id"] for r, b in hips.open_points(con, PID) if b["action"].startswith(interviews.DEPARTURE))
assert owner_actions.answer(con, pack, point, interviews.FOLLOW, "owner:cli", "test")["status"] == "applied"
drive("followed", "")
print(json.dumps(seen))
