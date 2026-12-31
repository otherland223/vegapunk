"""The owner's reversible actions, shared by the terminal and the control plane.

A web pick of a confirmatory candidate is the one exception to "confirmatory spawn is terminal-only":
the new project's stage 0 checkpoint is signed in the terminal.

Each action checks its request id first (a second call with the same id changes nothing), then
writes its decision row and its event in one write transaction. Results are dicts with a status:
applied, already, conflict or refused. Terminal-only actions (sign, confirmatory spawn, freeze,
restore, lab, adopt, finish) are not here. The control plane sets FACTORY_CHANNEL=web.
"""
import hashlib
import json
import math
import os
import re
import time

from . import db

APPLIED, ALREADY, CONFLICT, REFUSED = "applied", "already", "conflict", "refused"


def from_web():
    return os.environ.get("FACTORY_CHANNEL") == "web"


def default_writer():
    return "claude-session" if os.environ.get("CLAUDECODE") else "owner:cli"


# Owner minutes: every owner action is counted with its channel, and the minutes the owner states
# with --minutes are kept beside it. Minutes are never derived from timestamps. An action is an owner action only
# when its writer is an owner writer (owner:cli, owner:web, "owner, relayed by claude ..."). The same command with
# any other writer (the builder, an operator, the pilot unit) is an operator action and never counts for the owner.
CHANNELS = ("cli", "control plane", "relay")
MAX_MINUTES = 480


def is_owner(writer):
    """Exactly "owner", or "owner" followed by ":", "," or a space (owner:cli, owner:web, "owner, relayed by claude").
    "ownerless-bot" is no owner writer."""
    return re.match(r"owner(?:$|[:, ])", str(writer or "").lower()) is not None


def owner_writer_refusal(writer):
    """An owner writer is refused inside an agent run, and from a Claude session unless it says it relays."""
    if not is_owner(writer):
        return ""
    if os.environ.get("FACTORY_RUN_ID"):
        return f"writer {writer!r} is an owner writer: not inside an agent run"
    if os.environ.get("CLAUDECODE") and "relay" not in str(writer).lower():
        return f"writer {writer!r} is an owner writer: from a Claude session, write it as a relay (\"owner, relayed by claude ...\")"
    return ""


def channel(writer=""):
    """The channel of an action: the control plane, a relay from a Claude session or the chat, or the CLI."""
    if from_web():
        return "control plane"
    if os.environ.get("CLAUDECODE") or "relay" in str(writer or "").lower():
        return "relay"
    return "cli"


def minutes_refusal(minutes, writer=None):
    if minutes is None:
        return ""
    if not 0 <= minutes <= MAX_MINUTES:
        return f"--minutes must lie between 0 and {MAX_MINUTES}"
    if not is_owner(writer):
        return f"--minutes is for the owner's own actions, not for writer {writer!r}"
    return ""


def count(con, action, writer, minutes=None, project=None, ref=None):
    """One `owner_action` event (owner writer) or `operator_action` event (any other writer): the action, its channel
    and the minutes the owner stated (None when not stated)."""
    db.event(con, "owner_action" if is_owner(writer) else "operator_action", project, action=action, channel=channel(writer),
             minutes=minutes, writer=writer, ref=ref)


def body_sha(body):
    return hashlib.sha256(body.encode()).hexdigest()


def _seen(con, request):
    if not request:
        return None
    r = con.execute("SELECT id FROM decisions WHERE request=?", (request,)).fetchone()
    return r["id"] if r else None


def _decide(con, project, verbatim, scope, affects, writer, source, request, task=None, record=None, run=None):
    cur = con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, task, record, run, source, request, created) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (project, verbatim, scope, affects, writer, task, record, run, source, request, time.time()))
    return cur.lastrowid


def _tx(con, fn):
    con.execute("BEGIN IMMEDIATE")
    try:
        out = fn()
        con.execute("COMMIT")
        return out
    except Exception:
        con.execute("ROLLBACK")
        raise


def answer(con, pack, record, choice, writer, source, note="", request=None, expect_body_sha=None, ceiling=None):
    """ceiling: the new spending limit in USD, only for the question that asks for one. It never comes from the free note."""
    def go():
        if (d := _seen(con, request)):
            return {"status": ALREADY, "decision": d}
        r = con.execute("SELECT * FROM records WHERE id=? AND kind='interaction_point'", (record,)).fetchone()
        if not r:
            return {"status": REFUSED, "why": "no such interaction point"}
        if expect_body_sha and body_sha(r["body"]) != expect_body_sha:
            return {"status": CONFLICT, "why": "the point changed since you read it", "body": r["body"]}
        b = json.loads(r["body"])
        if b.get("status") == "applied":
            return {"status": ALREADY, "decision": b.get("decision"), "why": "this point is already answered"}
        opts = b.get("options") or []
        if opts and choice not in opts and not choice.lower().startswith("other"):
            return {"status": REFUSED, "why": f"choice must be one of {opts}"}
        from . import points
        why = points.ended_refusal(con, pack, r, b, choice)
        if not why and ceiling is not None:
            if not (str(b.get("action") or "").startswith("spend_stop:") and choice == "resume"):
                why = "a ceiling goes only with 'resume' to a question about the spending limit"
            elif not (math.isfinite(ceiling) and ceiling > 0):
                why = "the ceiling must be an amount in USD above 0"
        if why:
            return {"status": REFUSED, "why": why}
        why = points.refusal(con, r, b, choice) or (pack.refusal(con, r, b, choice) if hasattr(pack, "refusal") else "")
        if why:
            return {"status": REFUSED, "why": why}
        if hasattr(pack, "refuse_answer") and (why := pack.refuse_answer(con, r, b, choice, note, writer)):
            return {"status": REFUSED, "why": why}   # refused before anything is written: the question stays open
        did = _decide(con, r["project"], f"{b.get('short') or b['question'][:120]}: {choice}" + (f", ceiling {ceiling:g} USD" if ceiling is not None else "") + (f" ({note})" if note else ""),
                      "interaction point", f"record {r['id']}", writer, source, request, record=r["id"], run=r["run"])
        b.update({"status": "applied", "answer": choice, "note": note, "decision": did, "writer": writer, **({"ceiling_usd": ceiling} if ceiling is not None else {})})
        con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), r["id"]))
        # the lab definition decides what an answer does: a free "other ..." note has no effect unless it clearly allows or stops
        effect = points.apply(con, pack, r, b, choice)   # a held task, a low disk: the same for every pack
        if effect is None:
            effect = pack.apply_answer(con, r, b, choice) if hasattr(pack, "apply_answer") else ""
        db.event(con, "answer_applied", r["project"], record=r["id"], decision=did, effect=effect or "none", request=request)
        return {"status": APPLIED, "decision": did, "effect": effect}
    return _tx(con, go)


def task(con, task_id, action, reason, writer, source, request=None):
    if action == "finish" and from_web():
        return {"status": REFUSED, "why": "finish is a terminal-only action"}

    def go():
        if (d := _seen(con, request)):
            return {"status": ALREADY, "decision": d}
        t = con.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not t:
            return {"status": REFUSED, "why": "no such task"}
        if t["status"] == "running":
            return {"status": REFUSED, "why": "task is running: stop its worker first"}
        if from_web():   # a held task may have a commit on main: only the terminal requeues it
            ok = {"requeue": ("failed", "quarantine"), "cancel": ("queued", "ready", "hold")}[action]
            if t["status"] not in ok:
                return {"status": REFUSED, "why": f"from the web, {action} works only on tasks that are {' or '.join(ok)}"}
        ended = con.execute("SELECT status FROM projects WHERE id=? AND status IN ('stopped','dropped','reported')", (t["project"],)).fetchone()
        if action == "requeue" and ended:
            return {"status": REFUSED, "why": f"the project is {ended['status']}: the task would never start"}
        job = json.loads(t["input"] or "{}").get("job")   # a team that works in jobs: what a closed job still waits for is nothing
        if action == "requeue" and job and any(json.loads(r["body"]).get("job") == job for r in
                                               con.execute("SELECT body FROM records WHERE project=? AND kind='job_end'", (t["project"],))):
            return {"status": REFUSED, "why": f"its job {job} is over: the same work starts again in a new job, or a question about it waits for you"}
        new = {"requeue": "queued", "cancel": "cancelled", "finish": "done"}[action]
        panel = (t["created_by"] or "").startswith("hip:") and action == "requeue"
        if panel:   # a judge panel that failed (an infra or policy cause): the whole panel again, the point back to the judges
            rid = int(t["created_by"].split(":", 1)[1])
            r = con.execute("SELECT body FROM records WHERE id=? AND kind='interaction_point'", (rid,)).fetchone()
            b = json.loads(r["body"]) if r else {}
            if b.get("panel") != "failed" or b.get("status") in ("applied", "answered"):
                return {"status": REFUSED, "why": "only a failed panel of an unanswered point can be requeued"}
            b.update({"panel": "queued", "owner_only": False})
            con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), rid))
            con.execute("UPDATE tasks SET status='queued', note=?, check_retries=0, budget_retries=0, infra_retries=0 "
                        "WHERE created_by=? AND status IN ('cancelled','failed','quarantine','hold')", (f"requeue panel: {reason}", t["created_by"]))
        con.execute("UPDATE tasks SET status=?, note=? WHERE id=?", (new, f"{action}: {reason}", task_id))
        if action == "requeue":   # a requeue by the owner starts the retry counters again
            con.execute("UPDATE tasks SET check_retries=0, budget_retries=0, infra_retries=0 WHERE id=?", (task_id,))
        did = _decide(con, t["project"], f"task {task_id} {t['status']} -> {new}: {reason}", "task status", f"task {task_id}",
                      writer, source, request, task=task_id)
        db.event(con, f"task_{action}", t["project"], task=task_id, frm=t["status"], to=new, writer=writer, reason=reason, request=request)
        return {"status": APPLIED, "decision": did, "from": t["status"], "to": new}
    return _tx(con, go)


def stop(con, stop_file, reason, writer, source, request=None):
    """@relation(SF-CORE-007, scope=function)"""
    def go():
        if (d := _seen(con, request)):
            return {"status": ALREADY, "decision": d}
        stop_file.write_text("stop\n")   # also written by the CLI before it opens the ledger
        did = _decide(con, None, f"factory stopped: {reason}", "factory", "STOP file", writer, source, request)
        db.event(con, "stopped", None, reason=reason, writer=writer, request=request)
        return {"status": APPLIED, "decision": did}
    return _tx(con, go)


def resume(con, stop_file, reason, writer, source, request=None):
    def go():
        if (d := _seen(con, request)):
            return {"status": ALREADY, "decision": d}
        # only projects the factory paused for a usage limit: a project the owner paused stays paused
        n = con.execute("UPDATE projects SET status='active' WHERE status='paused_limit'").rowcount
        did = _decide(con, None, f"factory resumed ({n} limit-paused projects active again): {reason}", "factory", "STOP file", writer, source, request)
        db.event(con, "resumed", None, reason=reason, writer=writer, projects=n, request=request)
        return {"status": APPLIED, "decision": did, "projects": n}
    res = _tx(con, go)
    if res["status"] in (APPLIED, ALREADY):
        stop_file.unlink(missing_ok=True)   # after the commit, so a failed record leaves the factory stopped
    return res


def project_status(con, project, action, reason, writer, source, request=None):
    def go():
        if (d := _seen(con, request)):
            return {"status": ALREADY, "decision": d}
        p = con.execute("SELECT * FROM projects WHERE id=?", (project,)).fetchone()
        if not p:
            return {"status": REFUSED, "why": "no such project"}
        if action == "stop":   # the owner stops one project, its records stay, it frees its lab slot
            frm, to = p["status"], "stopped"
            if frm in ("stopped", "dropped", "reported"):
                return {"status": REFUSED, "why": f"project is {frm}, it holds no slot"}
            busy = con.execute("SELECT id FROM tasks WHERE project=? AND status='running'", (project,)).fetchall()
            if busy:
                return {"status": REFUSED, "why": "a task of the project is running, stop the workers first"}
            con.execute("UPDATE tasks SET status='cancelled', note='project stopped by the owner' WHERE project=? AND status IN ('queued','hold','quarantine')", (project,))
        else:
            frm, to = ("active", "paused") if action == "pause" else ("paused", "active")
        if action == "pause" and p["status"] == "paused_limit":   # else the end of the usage limit would start it again
            frm = "paused_limit"
        if p["status"] != frm:
            return {"status": REFUSED, "why": f"project is {p['status']}, not {frm}"}
        con.execute("UPDATE projects SET status=? WHERE id=?", (to, project))
        did = _decide(con, project, f"project {project} {frm} -> {to}: {reason}", "project status", f"project {project}", writer, source, request)
        db.event(con, f"project_{ {'pause': 'paused', 'resume': 'resumed', 'stop': 'stopped'}[action] }", project, reason=reason, writer=writer, request=request)
        return {"status": APPLIED, "decision": did}
    return _tx(con, go)


# The confirmatory hold: outside test mode every task of a confirmatory project is refused, and the
# confirmation part is never released, until the owner lifts the hold. The lift is one decision with scope HOLD_SCOPE,
# written only by `factory lift-hold` from the owner's own terminal (`factory decide` refuses that scope).
HOLD_SCOPE = "confirmatory hold"
HOLD_REASON = ("confirmatory hold: known gaps in the protection of the confirmation part are open. docs/CONFIRMATORY.md lists them. "
               "Only the owner lifts the hold, with `factory lift-hold`")
HOLD_WRITER = "owner:cli"
HOLD_PHRASE = "lift confirmatory hold"   # typed at the terminal to confirm the lift


def confirmatory_hold(con):
    """The hold reason, or "" in test mode or after the owner's lift."""
    from . import owner
    if owner.test_mode(con):
        return ""
    lifted = con.execute("SELECT 1 FROM decisions WHERE scope=? AND writer=? AND source='factory lift-hold' AND still_holds=1",
                         (HOLD_SCOPE, HOLD_WRITER)).fetchone()
    return "" if lifted else HOLD_REASON


def lift_hold(con, reason):
    """The owner lifts the confirmatory hold. Terminal only: not from the web, an agent run or a Claude session, and
    only with an interactive terminal and the typed phrase (the barrier of gates.sign). The env checks alone are
    defeated by `env -u CLAUDECODE`."""
    if from_web() or os.environ.get("FACTORY_RUN_ID") or os.environ.get("CLAUDECODE"):
        return {"status": REFUSED, "why": "the confirmatory hold is lifted only from the owner's own shell"}
    try:
        from .gates import open_tty
        tty = open_tty()
    except OSError:
        return {"status": REFUSED, "why": "no interactive terminal"}
    with tty:
        tty.write(f"Lift the confirmatory hold\n  reason: {reason}\nType '{HOLD_PHRASE}' to confirm: ")
        tty.flush()
        if tty.readline().strip() != HOLD_PHRASE:
            return {"status": REFUSED, "why": "not confirmed"}
    return _lift_hold_unchecked(con, reason)


def _lift_hold_unchecked(con, reason):
    """The write of the lift without the terminal barrier (tests/hold_testkit.py). The decision names the factory
    code it was lifted on."""
    from .runner import code_sha
    code = code_sha()

    def go():
        if not confirmatory_hold(con):
            return {"status": ALREADY}
        did = _decide(con, None, f"confirmatory hold lifted on code {code}: {reason}", HOLD_SCOPE, "confirmatory projects",
                      HOLD_WRITER, "factory lift-hold", None)
        db.event(con, "hold_lifted", None, reason=reason, writer=HOLD_WRITER, code=code)
        return {"status": APPLIED, "decision": did, "code": code}
    return _tx(con, go)


def pilot_started(con, writer, source, request=None, pid=None):
    def go():
        if (d := _seen(con, request)):
            return {"status": ALREADY, "decision": d}
        did = _decide(con, None, "pilot started", "factory", "workers", writer, source, request)
        db.event(con, "pilot_started", None, writer=writer, pid=pid, request=request)
        return {"status": APPLIED, "decision": did}
    return _tx(con, go)


def remark_add(con, page, anchor, quote, body, writer, request=None):
    def go():
        if request:
            r = con.execute("SELECT id FROM remarks WHERE request=?", (request,)).fetchone()
            if r:
                return {"status": ALREADY, "remark": r["id"]}
        cur = con.execute("INSERT INTO remarks(page, anchor, quote, body, writer, request, created) VALUES(?,?,?,?,?,?,?)",
                          (page, anchor, quote, body, writer, request, time.time()))
        db.event(con, "remark_added", None, remark=cur.lastrowid, page=page, writer=writer, request=request)
        return {"status": APPLIED, "remark": cur.lastrowid}
    return _tx(con, go)


def remark_resolve(con, remark, reply, writer, request=None):
    def go():
        r = con.execute("SELECT * FROM remarks WHERE id=?", (remark,)).fetchone()
        if not r:
            return {"status": REFUSED, "why": "no such remark"}
        if r["status"] == "resolved":
            return {"status": ALREADY, "remark": remark}
        con.execute("UPDATE remarks SET status='resolved', reply=?, resolved=? WHERE id=?", (reply, time.time(), remark))
        db.event(con, "remark_resolved", None, remark=remark, writer=writer, request=request)
        return {"status": APPLIED, "remark": remark}
    return _tx(con, go)
