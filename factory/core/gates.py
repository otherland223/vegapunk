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
    if (p["kind"] or "project") == "lab":
        return {"stage": st, "ok": False, "missing": ["a lab does not advance: its approved cards become projects"]}
    if (p["kind"] or "project") != "project":
        return {"stage": st, "ok": False, "missing": [f"a {p['kind']} project has no stages"]}
    mode = p["mode"]
    for r in con.execute("SELECT body FROM records WHERE project=? AND kind='card' AND writer='runner'", (project_id,)):
        if json.loads(r["body"]).get("mode") == "confirmatory":
            mode = "confirmatory"   # once a card says confirmatory, the project keeps the confirmatory gates
    table = pack.stages(mode) if hasattr(pack, "stages") else pack.STAGES
    gate = table.get(st)
    if not gate:
        return {"stage": st, "ok": False, "missing": [f"no gate defined for {st} in mode {p['mode']}"]}
    missing = []
    kinds = getattr(pack, "INPUT_KINDS_BY_STAGE", {}).get(st, getattr(pack, "INPUT_KINDS", ()))
    last_input = 0.0
    for kind in kinds:
        x = con.execute("SELECT MAX(created) FROM records WHERE project=? AND stage=? AND kind=? AND writer='runner'",
                        (project_id, st, kind)).fetchone()[0]
        if x:
            last_input = max(last_input, x)
    for need in gate["needs"]:
        if need.startswith("pass:"):   # the newest runner record of that kind at this stage must say all_pass
            kind = need.split(":", 1)[1]
            r = con.execute("SELECT body FROM records WHERE project=? AND stage=? AND kind=? AND writer='runner' ORDER BY id DESC LIMIT 1",
                            (project_id, st, kind)).fetchone()
            if not r or not json.loads(r["body"]).get("all_pass"):
                missing.append(f"a passing {kind} (every key number matched)")
            continue
        if need.startswith("verdict:"):
            want = need.split(":", 1)[1]
            if not verdict_ok(con, project_id, st, want, last_input):
                missing.append(f"reviewer verdict {want} (from the run's own result file, at this stage, started after the inputs)")
        else:
            rows = con.execute("SELECT r.created FROM records r JOIN runs u ON u.id=r.run WHERE r.project=? AND r.stage=? "
                               "AND r.kind=? AND r.writer='runner' AND u.outcome='passed'", (project_id, st, need)).fetchall()
            if not rows:
                missing.append(f"record '{need}' from a passed run")
    if hasattr(pack, "gate_checks"):
        missing += pack.gate_checks(con, project_id, st)
    if gate.get("owner"):
        v = con.execute("SELECT * FROM owner_verdicts WHERE project=? AND stage=? ORDER BY id DESC LIMIT 1",
                        (project_id, st)).fetchone()
        if not v or v["verdict"] != "approve" or not v["reviewed"] or v["created"] < last_input:
            missing.append("owner verdict 'approve' (signed with `factory sign`)")
    return {"stage": st, "next": gate["next"], "ok": not missing, "missing": missing}


def verdict_ok(con, project_id, stage, want, last_input):
    """The newest reviewer verdict at this stage counts only if the run's hashed result file,
    its runs column and its record all say the same, the run belongs to this stage, and it
    started after the newest input."""
    from .runner import RUNS_ROOT, sha_file
    row = con.execute(
        "SELECT r.body, u.id AS run, u.structured, u.result_sha, u.started, t.stage AS task_stage FROM records r "
        "JOIN runs u ON u.id=r.run JOIN tasks t ON t.id=u.task WHERE r.project=? AND r.stage=? AND r.kind='verdict' "
        "AND r.writer='runner' AND u.role IN ('critic','adjudicator') AND u.outcome='passed' AND u.merged=1 "
        "ORDER BY r.id DESC LIMIT 1", (project_id, stage)).fetchone()
    if not row or row["task_stage"] != stage or row["started"] < last_input:
        return False
    res = RUNS_ROOT / row["run"] / "result.json"
    if not res.exists() or not row["result_sha"] or sha_file(res) != row["result_sha"]:
        return False
    try:
        from .runner import parse_output
        file_v = ((parse_output(res.read_text())[0] or {}).get("structured_output") or {}).get("verdict")
    except Exception:
        return False
    col_v = (json.loads(row["structured"] or "null") or {}).get("verdict")
    rec_v = json.loads(row["body"]).get("verdict")
    return file_v == col_v == rec_v == want


def from_web():
    """True in a command started by the control plane (D-019): sign is refused there."""
    return os.environ.get("FACTORY_CHANNEL") == "web"


def advance(con, pack, project_id):
    if in_agent():
        raise SystemExit("advance refused: called from inside an agent run")
    con.execute("BEGIN IMMEDIATE")   # same lock as the lifecycle step: no double advance
    try:
        g = gate_status(con, pack, project_id)
        if not g["ok"]:
            con.execute("COMMIT")
            return g
        con.execute("UPDATE projects SET stage=? WHERE id=?", (g["next"], project_id))
        if g["next"] == "reported":
            con.execute("UPDATE projects SET status='reported' WHERE id=?", (project_id,))
            if hasattr(pack, "on_reported"):
                pack.on_reported(con, con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone())
        db.event(con, "advanced", project_id, frm=g["stage"], to=g["next"], by="advance")
        p = con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if g["next"] != "reported" and (p["kind"] or "project") == "project" and hasattr(pack, "stage_plan"):
            from . import lifecycle
            lifecycle.queue_plan(con, pack, project_id, g["next"], p["mode"])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return g


def sign(con, project_id, stage, item, verdict, note=""):
    """Owner checkpoint. Needs an interactive terminal outside any Claude session."""
    if os.environ.get("CLAUDECODE") or in_agent() or from_web():
        raise SystemExit("sign refused: run it yourself in a terminal, not from a Claude session or the control plane")
    try:
        tty = open("/dev/tty", "r+")
    except OSError:
        raise SystemExit("sign refused: no interactive terminal")
    tty.write(f"Owner checkpoint\n  project: {project_id}\n  stage:   {stage}\n  item:    {item}\n  verdict: {verdict}\n"
              f"Did you review it yourself? Type the project id to confirm: ")
    tty.flush()
    if tty.readline().strip() != project_id:
        raise SystemExit("not confirmed")
    if verdict in ("reject", "veto", "correct"):
        from . import meta
        meta.trigger(con, "owner_correction", project_id, stage, None, item=item, verdict=verdict, note=note)
    con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created) VALUES(?,?,?,?,?,?,?)",
                (project_id, stage, item, verdict, 1, note, time.time()))
    db.event(con, "owner_signed", project_id, stage=stage, item=item, verdict=verdict)
    print("signed", file=sys.stderr)
