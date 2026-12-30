"""Driver for tests/test_software_baseline.py: a project that hangs twice, in its own process (own FACTORY_STATE and
FACTORY_PACK, fake claude first on PATH). First no implementation can meet REQ-003: the owner sets it aside and the
project is released. Then the owner amends it and every implementation is wrong: the owner returns to B1.
Usage: python3 tests/sw_hang_driver.py <tmp dir>"""
import json, os, sys
from pathlib import Path

TMP = Path(sys.argv[1])
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, owner_actions, runner  # noqa: E402
from factory.packs.software import baseline, pack  # noqa: E402
from factory import cli  # noqa: E402

pack.flow.NEW = False   # the way before: a project goes from stage to stage
P, OWNER = "labT-s01", "owner, relayed by the test"


def drive(con, limit=300):
    for _ in range(limit):
        if not runner.work(con, pack, max_tasks=1):
            runner.tick(con, pack)
            if not con.execute("SELECT 1 FROM tasks WHERE status='queued'").fetchone():
                return


def answer(con, start):
    r, b = baseline.waiting(con, P)
    choice = next(o for o in b["options"] if o.startswith(start))
    print(json.dumps({"options": b["options"], "answer": owner_actions.answer(con, pack, r["id"], choice, OWNER, "test")}))


(TMP / "charter.md").write_text("# Lab S\nBuild an adder service in TypeScript.\n")
os.environ["FAKE_SW"] = "third"
assert cli.main(["lab", "labT", "--title", "Lab S", "--charter-file", str(TMP / "charter.md"), "--judge-level", "4"]) in (0, None)
con = db.connect()
drive(con)
answer(con, baseline.PARK)
drive(con)
os.environ["FAKE_SW"] = "third,fourth,never"
print(json.dumps(pack.amend(con, P, "It greets its user.", OWNER, "test")))
drive(con)
answer(con, "return to")
drive(con)
print("driver done")
