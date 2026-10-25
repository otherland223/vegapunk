"""Stage gates: `advance` (runner or owner shell) and `sign` (owner only).

A verdict counts only as a ledger record written by the runner for a passed
critic run. Files in a worktree that say ACCEPT count for nothing.
"""
import json
import os
import sys
import time

from . import db


def in_agent():
    return bool(os.environ.get("FACTORY_RUN_ID"))


def gate_status(con, pack, project_id):
    p = con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    st = p["stage"]
    gate = pack.STAGES.get(st)
    if not gate:
        return {"stage": st, "ok": False, "missing": [f"no gate defined for {st}"]}
    missing = []
    last_input = 0.0
    for kind in getattr(pack, "INPUT_KINDS", ()):
        x = con.execute("SELECT MAX(created) FROM records WHERE project=? AND stage=? AND kind=? AND writer='runner'",
                        (project_id, st, kind)).fetchone()[0]
        if x:
            last_input = max(last_input, x)
    for need in gate["needs"]:
        if need.startswith("verdict:"):
            want = need.split(":", 1)[1]
            row = con.execute(
                "SELECT r.created, u.id AS run, u.structured, u.result_sha FROM records r JOIN runs u ON u.id=r.run "
                "WHERE r.project=? AND r.stage=? AND r.kind='verdict' AND r.writer='runner' "
                "AND u.role IN ('critic','adjudicator') AND u.outcome='passed' AND u.merged=1 ORDER BY r.id DESC LIMIT 1",
                (project_id, st)).fetchone()
            ok = False
            if row:
                from .runner import RUNS_ROOT, sha_file
                res = RUNS_ROOT / row["run"] / "result.json"
                intact = res.exists() and row["result_sha"] and sha_file(res) == row["result_sha"]
                verdict = (json.loads(row["structured"] or "null") or {}).get("verdict")
                ok = bool(intact) and verdict == want and row["created"] >= last_input
            if not ok:
                missing.append(f"critic verdict {want} (from the run's own output, intact, newer than the inputs)")
        else:
            kind = need
            rows = con.execute("SELECT r.created FROM records r JOIN runs u ON u.id=r.run WHERE r.project=? AND r.stage=? "
                               "AND r.kind=? AND r.writer='runner' AND u.outcome='passed'", (project_id, st, kind)).fetchall()
            if not rows:
                missing.append(f"record '{kind}' from a passed run")
            elif kind in getattr(pack, "INPUT_KINDS", ()):
                last_input = max(x["created"] for x in rows)
    owner = gate.get("owner")
    if owner == "always" or (owner and owner == p["mode"]):
        v = con.execute("SELECT * FROM owner_verdicts WHERE project=? AND stage=? ORDER BY id DESC LIMIT 1",
                        (project_id, st)).fetchone()
        if not v or v["verdict"] != "approve" or not v["reviewed"] or v["created"] < last_input:
            missing.append("owner verdict 'approve' (signed with `factory sign`)")
    return {"stage": st, "next": gate["next"], "ok": not missing, "missing": missing}


def advance(con, pack, project_id):
    if in_agent():
        raise SystemExit("advance refused: called from inside an agent run")
    g = gate_status(con, pack, project_id)
    if not g["ok"]:
        return g
    con.execute("UPDATE projects SET stage=? WHERE id=?", (g["next"], project_id))
    db.event(con, "advanced", project_id, frm=g["stage"], to=g["next"])
    return g


def sign(con, project_id, stage, item, verdict, note=""):
    """Owner checkpoint. Needs an interactive terminal outside any Claude session."""
    if os.environ.get("CLAUDECODE") or in_agent():
        raise SystemExit("sign refused: run it yourself in a terminal, not from a Claude session")
    try:
        tty = open("/dev/tty", "r+")
    except OSError:
        raise SystemExit("sign refused: no interactive terminal")
    tty.write(f"Owner checkpoint\n  project: {project_id}\n  stage:   {stage}\n  item:    {item}\n  verdict: {verdict}\n"
              f"Did you review it yourself? Type the project id to confirm: ")
    tty.flush()
    if tty.readline().strip() != project_id:
        raise SystemExit("not confirmed")
    con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created) VALUES(?,?,?,?,?,?,?)",
                (project_id, stage, item, verdict, 1, note, time.time()))
    db.event(con, "owner_signed", project_id, stage=stage, item=item, verdict=verdict)
    print("signed", file=sys.stderr)
