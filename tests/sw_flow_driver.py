"""Driver for tests/test_software_flow.py: one project with repairs beside the step, in its own process (own FACTORY_STATE and
FACTORY_PACK, tests/fake_claude_parts first on PATH). Usage: python3 tests/sw_flow_driver.py <tmp dir> <what the fake does, comma separated>
What the owner does comes from FLOW_OWNER, a list of [when, what]: `when` is a text in the state line or in an open question, `what` an
answer to that question, `amend: text`, `cancel: type of a task` or `stop`."""
import json, os, sys
from pathlib import Path

TMP, MODE = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, hips, interviews, owner_actions, runner  # noqa: E402
from factory.packs.software import flow, pack, parts  # noqa: E402
from factory import cli  # noqa: E402

P, OWNER = "labP-s01", "owner, relayed by the test"
os.environ["FAKE_PARTS"] = MODE
con = db.connect()
if not con.execute("SELECT 1 FROM projects WHERE id=?", (P,)).fetchone():
    (TMP / "charter.md").write_text("# Lab P\nBuild a server that doubles numbers, in TypeScript.\n")
    assert cli.main(["lab", "labP", "--title", "Lab P", "--charter-file", str(TMP / "charter.md"), "--judge-level", "2" if MODE == "rules" else "4"]) in (0, None)
if MODE == "old":   # started before, then switched by the owner
    flow.NEW, said = False, lambda r: print(f"switch: {r['status']}: {r.get('why', '')}", file=sys.stderr)
    while (con.execute("SELECT stage FROM projects WHERE id=?", (P,)).fetchone() or [""])[0] != "1-design":
        runner.work(con, pack, max_tasks=1)
        runner.tick(con, pack)
    said(flow.switch(con, P, OWNER))
    assert pack.amend(con, P, "REQ-002 must hold MARKDOUBLE.", OWNER, "test")["status"] == "applied"
    ask = {"class": "plan", "importance": 3, "stage": "0-requirements", "evidence": [], "do_nothing_option": "stop the project", "default": "stop the project", "blocking": True}
    for action, option, more in (("trace_infra", "rerun the check", {}), ("incomplete_review", "run the review once more", {"reviewer": "review_primed", "round": 1}),
                                 ("round_limit", "allow two more rounds", {"planned_round": {"round": 9, "review": [{"issue": "REQ-001 must hold MARKONE"}]}})):
        pack.point(con, P, "0-requirements", None, {**ask, **more, "action": action, "short": action, "question": action, "options": [option, "stop the project"], "recommendation": option})
    small = [{"id": "U-F1", "severity": "minor", "false_green": False, "where": "REQ-001", "issue": "OLDSMALL", "evidence": "line 1", "fix": "say it"}]   # confirmed by a factory that did not write it down
    pack.rec(con, P, "verdict", "0-requirements", {"role": "adjudicator", "verdict": "ACCEPT", "upheld": small, "round": 1}, None)
    for who in ("claude", OWNER, OWNER):
        said(flow.switch(con, P, who))
    wrong = {"error": "REQ-003 must hold MARKOLD", "evidence": [{"locator": "docs/sdoc/requirements.sdoc REQ-003", "note": "no MARKOLD"}]}   # as the first day of this way asked the owner
    rid = pack.rec(con, P, "report", None, {"parts": ["REQ-003"], "evidence": wrong, "by": "req_author", "maker": None}, None)
    flow.note(con, P, {"type": "report", "id": rid, "parts": ["REQ-003"], "how": "owner"})
    pack.point(con, P, "0-requirements", None, {**ask, "action": "report", "short": "error in REQ-003?", "question": "Is it one?", "report": rid, "owner_only": True, "options": ["an error in REQ-003", "no error"],
                                                "named": {"an error in REQ-003": ["REQ-003"]}, "recommendation": "an error in REQ-003"})
todo, seen, idle = json.loads(os.environ.get("FLOW_OWNER", "[]")), [], 0
for _ in range(int(os.environ.get("FLOW_LIMIT", "400"))):
    did = runner.work(con, pack, max_tasks=1)
    runner.tick(con, pack)
    proj = con.execute("SELECT * FROM projects WHERE id=?", (P,)).fetchone()
    line = parts.line(flow.now(con, P)) if proj and flow.on(con, P) else ""
    if line and (not seen or seen[-1] != line):
        seen.append(line)
    asked = [(r, b) for r, b in hips.open_points(con, P) if b.get("owner_only") or hips.importance(b) > hips.judge_level(con, P)] if proj else []
    if MODE == "money" and proj and not con.execute("SELECT 1 FROM records WHERE kind=?", (pack.MONEY_LIMIT_KIND,)).fetchone():
        pack.rec(con, P, pack.MONEY_LIMIT_KIND, None, {"usd": 0.15, "why": "test"}, None)
    if todo and todo[0][1].startswith("cancel: "):   # as soon as it waits
        if con.execute("UPDATE tasks SET status='cancelled' WHERE id=(SELECT id FROM tasks WHERE type=? AND stage=? AND status='queued')", (todo[0][1][8:], todo[0][0])).rowcount:
            todo.pop(0)
    elif todo and line and (todo[0][0] in line or any(todo[0][0] in b["short"] for _, b in asked)):
        when = todo[0][0]
        what = todo.pop(0)[1]
        if what.startswith("amend: "):
            print("owner:", pack.amend(con, P, what[7:], OWNER, "test"), file=sys.stderr)
        elif what == "stop":   # the whole factory ends in the middle
            break
        else:
            r, b = next(((r, b) for r, b in asked if when in b["short"]), asked[0])
            choice = next(o for o in b["options"] if o.startswith(what))
            for other in b["options"] if b.get("owner_only") else []:   # nobody else answers what is the owner's
                no = owner_actions.answer(con, pack, r["id"], other, "claude", "test")
                assert no["status"] == "refused" and "only the owner" in no["why"], no
            print("owner:", b["short"], "->", owner_actions.answer(con, pack, r["id"], choice, OWNER, "test"), file=sys.stderr)
        continue
    if MODE == "expert" and not did and proj and (iv := interviews.listed(con, P)) and iv[0]["status"] == "requested":   # the talk
        print("talk:", proj["stage"], pack.state_line(con, proj, None, None), file=sys.stderr)
        rid = iv[0]["record"]
        assert interviews.approve(con, rid, "expert", "mathematician", 25, "en", None, OWNER, "test")["status"] == "applied"
        assert interviews.begin(con, rid)
        interviews.book(con, rid, 0.5, 10)
        interviews.confirm(con, rid, [{"topic": "T1", "type": "decision", "strength": "must", "statement": "REQ-001 holds for whole numbers.", "quotes": ["whole"]}], "0" * 64, "mathematician")
        continue
    idle = 0 if did else idle + 1
    if idle > 2 and not con.execute("SELECT 1 FROM tasks WHERE status IN ('queued','ready','running')").fetchone():
        break
print(json.dumps(seen))
