"""Supervisor: `factory supervise`, started every 5 minutes by a user timer.

One pass: reap dead leases, tick, start the pilot unit when a task can run and no pilot holds its lock, and push the
owner about points only the owner can settle and about active projects with nothing to run. Each push is an
`owner_push` event; a point is pushed when first seen and again at each age alarm. Nothing here answers a point.

@relation(SF-OPS-001, scope=file)
"""
import fcntl
import json
import os
import shlex
import subprocess
import time

from . import db, hips, interviews, invitations, runner

ALARMS_H = (0, 24, 72, 168)   # push a waiting point when first seen and again at these ages (hours)
IDLE_PUSH_H = 24              # an active project with nothing to run: at most one push per this many hours
PILOT_UNIT = os.environ.get("FACTORY_PILOT_UNIT", "factory-sw-pilot.service")
PROJECTS = "COALESCE(kind, 'project') NOT IN ('lab', 'meta')"   # `factory project` leaves kind NULL


def pilot_running():
    """True while a pilot holds its lock (the lock file is the pilot's own, see `factory pilot`)."""
    path = db.STATE / "pilot.lock"
    if not path.exists():
        return False
    with open(path, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def push(title, body):
    """The owner channel: FACTORY_PUSH_CMD (split like a shell line, title and body appended), else notify-send."""
    cmd = shlex.split(os.environ.get("FACTORY_PUSH_CMD", "notify-send --app-name=factory"))
    try:
        r = subprocess.run(cmd + [title, body], capture_output=True, text=True, timeout=30)
        return r.returncode == 0, (r.stderr or r.stdout).strip()[:200]
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"{type(e).__name__}: {e}"[:200]


def needs_owner(con, r, b):
    """A point the HIP sweep leaves to the owner: owner-only (flag, action or marker), its panel failed, or its importance
    is above the project's judge level. Information points are acknowledged by the sweep and never pushed."""
    if b.get("status") == "applied" or b.get("type") == "information":
        return False
    return bool(hips.owner_only(b) or b.get("panel") == "failed" or hips.importance(b) > hips.judge_level(con, r["project"]))


RETRY_S = 3600   # a failed push is tried again after this long; it does not use up the alarm


def _pushed(con, key, now=None):
    """Pushes that reached the channel for this key. With `now`, also True when a failed try is younger than RETRY_S."""
    rows = [json.loads(e["body"]) | {"_at": e["created"]} for e in con.execute(
        "SELECT body, created FROM events WHERE kind='owner_push' AND body LIKE ?", (f'%"key": "{key}"%',))]
    rows = [x for x in rows if x.get("key") == key]
    ok = [x for x in rows if x.get("ok")]
    if now is None:
        return ok
    return ok, any(not x.get("ok") and now - x.get("at", x["_at"]) < RETRY_S for x in rows)


def tell(con, now, project, key, created, title, text, send=push, **more):
    """One message to the owner, again at each age in ALARMS_H. Returns [key], or [] when this one was told before."""
    age_h = max(0.0, (now - created) / 3600)   # a clock step back never crashes the pass
    level = max(i for i, h in enumerate(ALARMS_H) if age_h >= h)
    ok, retry_wait = _pushed(con, key, now)
    if retry_wait or any(x.get("level", -1) >= level for x in ok):
        return []
    ok, why = send(title + (f" ({int(age_h)} h)" if age_h >= 1 else ""), text)
    db.event(con, "owner_push", project, key=key, **more, level=level, age_h=round(age_h, 1), at=now, ok=ok, why=why)
    return [key]


def point_pushes(con, now, send=push, command="factory"):
    out = []
    for p in con.execute(f"SELECT id FROM projects WHERE status='active' AND {PROJECTS}"):
        for r, b in hips.open_points(con, p["id"]):
            if not needs_owner(con, r, b) or interviews.with_the_expert(con, b, now):
                continue
            text = f"HIP {r['id']}: {(b.get('short') or b.get('question') or '')[:160]}. Answer: {command} answer {r['id']} \"<option>\""
            out += tell(con, now, p["id"], f"point:{r['id']}", r["created"], f"factory: {p['id']} waits for you", text, send, record=r["id"])
    return out


def idle_pushes(con, now, send=push):
    """Active projects where nothing is waiting or running: the work stopped (held tasks, an unanswered point, a bug)."""
    out = []
    for p in con.execute(f"SELECT * FROM projects WHERE status='active' AND {PROJECTS} AND COALESCE(kind, '')!='mission' AND stage NOT IN ('reported')"):
        over = next((short for _, short in runner.waiting(con, p["id"]) if short), None)
        if over and str(over[1].get("by", "")).startswith("project "):   # there the project asks (missions.py)
            continue
        busy = {t["status"] for t in con.execute("SELECT DISTINCT status FROM tasks WHERE project=?", (p["id"],))}
        if "running" in busy or (busy & {"queued", "ready"} and not over):
            continue
        if interviews.waits(con, p["id"], p["stage"], now):   # it stands still for a person, and nothing is broken
            continue
        key = f"idle:{p['id']}"
        ok, retry_wait = _pushed(con, key, now)
        if retry_wait or now - max([x.get("at", 0) for x in ok] or [0]) < IDLE_PUSH_H * 3600:
            continue
        held = [dict(t) for t in con.execute("SELECT id, type, status FROM tasks WHERE project=? AND status IN ('hold','quarantine')", (p["id"],))]
        waiting = [r["id"] for r, b in hips.open_points(con, p["id"])]
        text = (f"{p['id']} at {p['stage']}: nothing queued or running. Held tasks: {[t['id'] for t in held][:8]}; "
                f"open points: {waiting[:8]}") if not over else runner.limit_line(*over)
        ok, why = send(f"factory: {p['id']} is idle", text)
        db.event(con, "owner_push", p["id"], key=key, at=now, ok=ok, why=why, held=held[:8], points=waiting[:8])
        out.append(key)
    return out


def start_pilot():
    r = subprocess.run(["systemctl", "--user", "start", "--no-block", PILOT_UNIT], capture_output=True, text=True, timeout=60)
    return r.returncode == 0, (r.stderr or "").strip()[:200]


def supervise(con, pack, now=None, send=push, start=start_pilot):
    """One supervisor pass. Returns a summary dict (also written as a `supervised` event)."""
    now = now or time.time()
    runner.reap(con)
    try:
        runner.tick(con, pack)
    except Exception as e:   # a failing tick must not stop the reaping and the pushes
        if con.in_transaction:
            con.execute("ROLLBACK")
        db.event(con, "supervise_error", None, step="tick", error=f"{type(e).__name__}: {e}"[:300])
    res = {"runnable": len(runner.runnable(con, timer=True)), "pilot": pilot_running(), "started": False}
    if res["runnable"] and not res["pilot"] and not runner.STOP.exists():
        ok, why = start()
        res.update(started=ok, start_error=None if ok else why)
        if not ok:   # no unit installed or systemd refused: the owner hears it once a day
            key = "pilot:start"
            ok_, retry_wait = _pushed(con, key, now)
            if not retry_wait and now - max([x.get("at", 0) for x in ok_] or [0]) > 86400:
                pok, pwhy = send("factory: the pilot does not start", f"systemctl --user start {PILOT_UNIT}: {why}")
                db.event(con, "owner_push", None, key=key, at=now, ok=pok, why=pwhy)
    try:   # before the questions: an invited expert is none for the owner
        res["invited"] = invitations.sweep(con, now, lambda *a: tell(con, now, *a, send))
    except Exception as e:
        if con.in_transaction:
            con.execute("ROLLBACK")
        db.event(con, "supervise_error", None, step="invitations", error=f"{type(e).__name__}: {e}"[:300])
    res["pushed"] = point_pushes(con, now, send) + idle_pushes(con, now, send)
    db.event(con, "supervised", None, **res)
    return res
