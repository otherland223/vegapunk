"""Stage gates: `advance` (runner or owner shell) and `sign` (owner only).

A verdict counts only as a ledger record written by the runner for a passed
critic run. Files in a worktree that say ACCEPT count for nothing.
"""
import json
import os
import sys
import time

from . import db, experts, interviews


def in_agent():
    return bool(os.environ.get("FACTORY_RUN_ID"))


def effective_mode(con, project_id):
    """Confirmatory if the project row or any runner card record of the project says so. Gates, runner, access,
    script runs, reports, lifecycle and stage plans all use this one answer."""
    p = con.execute("SELECT mode, kind FROM projects WHERE id=?", (project_id,)).fetchone()
    if p and p["mode"] == "confirmatory":
        return "confirmatory"
    if not p or (p["kind"] or "project") != "project":
        return p["mode"] if p else "exploratory"   # a lab holds many cards: its own mode counts, not theirs
    for r in con.execute("SELECT body FROM records WHERE project=? AND kind='card' AND writer='runner'", (project_id,)):
        if json.loads(r["body"]).get("mode") == "confirmatory":
            return "confirmatory"   # once a card says confirmatory, the project keeps the confirmatory gates
    return p["mode"] if p else "exploratory"


def last_input(con, pack, project_id, st):
    """Created time of the newest runner record that counts as input at this stage."""
    kinds = getattr(pack, "INPUT_KINDS_BY_STAGE", {}).get(st, getattr(pack, "INPUT_KINDS", ()))
    out = 0.0
    for kind in kinds:
        x = con.execute("SELECT MAX(created) FROM records WHERE project=? AND stage=? AND kind=? AND writer='runner'",
                        (project_id, st, kind)).fetchone()[0]
        if x:
            out = max(out, x)
    return out


def stage_entered(con, project_id, st):
    """Created time of the newest entry into stage st when the project came back to it, else 0. A stage counts as
    re-entered when (a) it has 2 or more entries, (b) its newest entry came from a later stage, or (c) a backward move
    (into st or an earlier stage) came before its newest entry. A re-entered stage counts only records and verdicts made
    after that entry, so the records of an earlier pass never open its gate again. Nothing is deleted: the old records
    stay in the ledger. A `frm` that is not a stage counts as forward."""
    def idx(s):
        head = str(s).split("-")[0]
        return int(head) if head.isdigit() else -1
    rows = [(json.loads(e["body"] or "{}"), e["created"]) for e in
            con.execute("SELECT body, created FROM events WHERE project=? AND kind='advanced' ORDER BY id", (project_id,))]
    entries = [i for i, (b, _) in enumerate(rows) if b.get("to") == st]
    if not entries:
        return 0.0
    last = entries[-1]
    back = lambda b: idx(b.get("frm")) > idx(b.get("to")) and idx(b.get("to")) <= idx(st)
    if len(entries) >= 2 or idx(rows[last][0].get("frm")) > idx(st) or any(back(b) for b, _ in rows[:last]):
        return rows[last][1]
    return 0.0


def gate_status(con, pack, project_id):
    """@relation(SF-CORE-005, SF-LAB-002, scope=function)"""
    p = con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    st = p["stage"]
    if (p["kind"] or "project") == "lab":
        return {"stage": st, "ok": False, "missing": ["a lab does not advance: its approved cards become projects"]}
    if (p["kind"] or "project") != "project":
        return {"stage": st, "ok": False, "missing": [f"a {p['kind']} project has no stages"]}
    if hasattr(pack, "gate") and (g := pack.gate(con, p)):   # a team that takes the steps itself says what is open
        return g
    mode = effective_mode(con, project_id)
    table = pack.stages(mode) if hasattr(pack, "stages") else pack.STAGES
    gate = table.get(st)
    if not gate:
        return {"stage": st, "ok": False, "missing": [f"no gate defined for {st} in mode {p['mode']}"]}
    missing = []
    last_input_ = last_input(con, pack, project_id, st)
    # a pack whose finished work stays valid after a way back (software: built work packages) judges by its checks and by last_input
    entered = 0.0 if getattr(pack, "RECORDS_STAY", False) else stage_entered(con, project_id, st)
    extra = {}
    for need in gate["needs"]:
        if need.startswith("pass:"):   # the newest runner record of that kind at this stage must say all_pass
            kind = need.split(":", 1)[1]
            r = con.execute("SELECT body FROM records WHERE project=? AND stage=? AND kind=? AND writer='runner' AND created>=? "
                            "ORDER BY id DESC LIMIT 1", (project_id, st, kind, entered)).fetchone()
            if not r or not json.loads(r["body"]).get("all_pass"):
                missing.append(f"a passing {kind} (every key number matched)")
            continue
        if need.startswith("carried:"):   # exploratory: the pack checks that every non-matching number is carried as a tag
            missing += pack.carried_missing(con, project_id, st, need.split(":", 1)[1]) if hasattr(pack, "carried_missing") \
                else [f"{need}: the pack has no carried rule"]
            continue
        if need.startswith("verdict:"):
            want = need.split(":", 1)[1]
            if not verdict_ok(con, project_id, st, want, max(last_input_, entered)):
                missing.append(f"reviewer verdict {want} (from the run's own result file, at this stage, started after the inputs)")
        else:
            rows = con.execute("SELECT r.created FROM records r JOIN runs u ON u.id=r.run WHERE r.project=? AND r.stage=? "
                               "AND r.kind=? AND r.writer='runner' AND u.outcome='passed' AND r.created>=?",
                               (project_id, st, need, entered)).fetchall()
            if not rows:
                missing.append(f"record '{need}' from a passed run")
    missing += experts.missing(con, pack, p, st)
    if hasattr(pack, "gate_checks"):
        missing += pack.gate_checks(con, project_id, st)
    missing += interviews.gate_reasons(con, p, st)
    if gate.get("owner") and mode == "confirmatory":   # only a verified signed statement counts
        from . import owner
        ok, problems, info = owner.decision(con, pack, project_id, st, last_input_)
        if not ok:
            missing += problems
        if info.get("trust_root"):
            extra["trust_root"] = info["trust_root"] + ("" if info["trust_root"] == "root-owned" else ": holds against agents only")
    elif gate.get("owner"):   # exploratory owner gates keep the old rule
        v = con.execute("SELECT * FROM owner_verdicts WHERE project=? AND stage=? ORDER BY id DESC LIMIT 1",
                        (project_id, st)).fetchone()
        if not v or v["verdict"] != "approve" or not v["reviewed"] or v["created"] < max(last_input_, entered):
            missing.append("owner verdict 'approve' (signed with `factory sign`)")
    return {"stage": st, "next": gate["next"], "ok": not missing, "missing": missing, **extra}


def verdict_ok(con, project_id, stage, want, last_input):
    """The newest reviewer verdict at this stage counts only if the run's hashed result file,
    its runs column and its record all say the same, the run belongs to this stage, and it
    started after the newest input.
    @relation(SF-CORE-005, scope=function)
    """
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
    """True in a command started by the control plane: sign is refused there."""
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
        if g["next"] == "released":   # the end state of a confirmatory project (stage 11)
            con.execute("UPDATE projects SET status='released', retracted=COALESCE(retracted, 0) WHERE id=?", (project_id,))
        db.event(con, "advanced", project_id, frm=g["stage"], to=g["next"], by="advance")
        p = con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if g["next"] not in ("reported", "released") and (p["kind"] or "project") == "project" and hasattr(pack, "stage_plan"):
            from . import lifecycle
            lifecycle.queue_plan(con, pack, project_id, g["next"], effective_mode(con, project_id))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return g


def sign(con, project_id, stage, item, verdict, note="", pack=None):
    """Owner checkpoint. Needs an interactive terminal outside any Claude session. In a confirmatory project it
    signs a statement with the owner key (owner.sign); the refusals here are convenience, the key is the security."""
    if os.environ.get("CLAUDECODE"):
        raise SystemExit("sign refused: run it yourself in a terminal, not from a Claude session")
    if in_agent():
        raise SystemExit("sign refused: called from inside an agent run")
    if from_web():
        raise SystemExit("sign refused: not from the control plane")
    try:
        tty = open_tty()
    except OSError:
        raise SystemExit("sign refused: no interactive terminal")
    if pack is not None and effective_mode(con, project_id) == "confirmatory":
        from . import owner

        def confirm(prompt):
            tty.write(prompt)
            tty.flush()
            return tty.readline()
        return owner.sign(con, pack, project_id, stage, item, verdict, note, owner.configured_key(), confirm,
                          show=lambda t: (tty.write(t + "\n"), tty.flush()))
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


class _Tty:
    """The controlling terminal for owner prompts. Python 3.14 refuses open("/dev/tty", "r+") in text mode
    (a terminal is not seekable), so read and write go through two separate handles."""

    def __init__(self):
        self._r = open("/dev/tty", "r")
        try:
            self._w = open("/dev/tty", "w")
        except OSError:
            self._r.close()
            raise

    def write(self, s):
        return self._w.write(s)

    def flush(self):
        self._w.flush()

    def readline(self):
        return self._r.readline()

    def close(self):
        self._r.close()
        self._w.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def open_tty():
    """Open the controlling terminal, or raise OSError when there is none."""
    return _Tty()
