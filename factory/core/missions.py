"""Projects with several teams, one after the other. In code a project is a `mission`, because `project` is the old word for one job of one team.

A mission has a goal, an order of teams and one money limit. It lives in a ledger of its own (~/.local/share/factory-projects) with
the same tables as every ledger: a row in `projects` with kind 'mission', and records:
    mission        the goal, the teams and the limit. A new limit is a new record
    mission_step   one team's turn: step, round, lab, the package it starts from. The newest one is the present step
    package        the locked result of a turn
    interaction_point   the questions. The owner decides between any two teams
What happens next is never stored. advance() reads the ledgers and does the next missing thing, so a killed pass is simply run again.
The team ledgers are read only. They change through the teams' own commands (package.team_command).

This module also stands where a team's pack.py stands: owner_actions.answer calls refusal and apply_answer.
"""
import contextlib
import fcntl
import importlib
import json
import re
import sqlite3
import time

from . import db, hips, interviews, package, points, runner, teams
from .package import PackageError

NAME = "mission"
STATE_NAME = "factory-projects"
TASK_TYPES, STAGES = {}, {}
BUILD, CHANGE, STOP, CHECK, RESUME = "build", "change direction", "stop", "check again", "resume"
MAX_CHANGES = 2          # after so many changes of direction in one step the owner can only go on or stop
COMMANDS = {"new", "run", "questions", "status", "answer", "project", "view", "backup", "restore", "stop", "resume", "budget"}
MARK = "ledger_of"       # ledger meta: written once when a project ledger is made
ENDED = points.ENDED


def refuse_ledger(state):
    """A project ledger is never the ledger of a team. Asked before the ledger is opened for writing.
    @relation(SF-PRJ-006, scope=function)"""
    s = state.resolve()
    for t in teams.folders():
        if s == package.state_of(t).resolve():
            raise SystemExit(f"{state} is the state folder of the team {t}: a project needs its own (FACTORY_STATE, default ~/.local/share/{STATE_NAME})")
    if (state / "ledger.sqlite").is_file():
        con = db.connect(state / "ledger.sqlite", readonly=True)
        try:
            has = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            marked = "meta" in has and con.execute("SELECT 1 FROM meta WHERE key=? AND value=?", (MARK, NAME)).fetchone()
            if not marked and any(con.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in ("projects", "records", "events") if t in has):
                raise SystemExit(f"{state} holds the ledger of a team, not of projects: nothing was changed")
        finally:
            con.close()


def is_project_ledger(con):
    return con.execute("SELECT 1 FROM meta WHERE key=? AND value=?", (MARK, NAME)).fetchone() is not None


def mark(con):
    con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES(?,?)", (MARK, NAME))


# ---- the ledger of the projects ----

def rec(con, mid, kind, body, writer="runner"):
    return con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)", (mid, kind, None, json.dumps(body), writer, time.time())).lastrowid


def bodies(con, mid, kind):
    return [{"id": r["id"], **json.loads(r["body"])} for r in con.execute("SELECT id, body FROM records WHERE project=? AND kind=? ORDER BY id", (mid, kind))]


def order(con, mid):
    return bodies(con, mid, "mission")[-1]


def add_step(con, mid, step, rnd, directions=(), last=None, **more):
    """The next turn of a team. `last` is the package of the turn before it in the same step, `takes` the one of the step before."""
    names = order(con, mid)["teams"]
    team = names[step - 1]
    ledger = con.execute("SELECT value FROM meta WHERE key='ledger_id'").fetchone()[0]
    rec(con, mid, "mission_step", {"step": step, "round": rnd, "team": team, "lab": f"{mid}s{step}" + (f"r{rnd}" if rnd > 1 else ""), "directions": list(directions), "last": last, "final": step == len(names), "ledger": ledger, **more})
    con.execute("UPDATE projects SET stage=? WHERE id=?", (f"{step}-{team}", mid))


def new(con, mid, title, goal, names, limit, writer, auto_work=False):
    """@relation(SF-PRJ-006, scope=function)"""
    from .owner_actions import _tx
    bad = teams.chain_problems(names)
    if not re.fullmatch(r"[a-z][a-z0-9]{0,19}", mid):
        bad.append("The name of a project has small letters and digits, at most 20.")
    if not goal.strip() or not names:
        bad.append("A project needs a goal and at least one team.")
    if not 0 < limit < float("inf"):
        bad.append("--limit must be an amount in USD above 0.")
    if bad:
        return {"status": "refused", "why": " ".join(bad)}

    def go():
        body = {"title": title, "goal": goal, "teams": list(names), "limit": limit, "auto_work": auto_work}
        if con.execute("SELECT 1 FROM projects WHERE id=?", (mid,)).fetchone():
            first = {k: v for k, v in bodies(con, mid, "mission")[0].items() if k != "id"}
            return {"status": "already"} if first == body else {"status": "refused", "why": f"the project {mid} exists with another goal, order, limit or --auto-work"}
        con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES(?,?,?,?,?,?,?,?,?)",
                    (mid, NAME, None, title, "new", "exploratory", str(db.STATE / "packages" / mid), NAME, time.time()))
        rec(con, mid, "mission", body, writer)
        add_step(con, mid, 1, 1)
        db.event(con, "mission_created", mid, teams=list(names), limit=limit, writer=writer)
        return {"status": "applied", "project": mid, "teams": list(names), "limit": limit}
    return _tx(con, go)


# ---- what the team ledgers say ----

@contextlib.contextmanager
def snapshot(team):
    """The team's ledger as it is at one moment, or None."""
    con = package.reader(team)
    try:
        if con:
            con.execute("BEGIN")
        yield con
    finally:
        if con:
            con.close()


def name_of(step):
    """The name under which this project acts in the ledgers of the teams. The id of its ledger tells two projects of the same name apart."""
    old = "project " + step["lab"][:step["lab"].rindex("s")]   # add_step: <project>s<step>r<round>. Steps from before 2026-12-30 have no `ledger`
    return f"{old} of {step['ledger'][:8]}" if step.get("ledger") else old


def look(step):
    """The state of a turn: {"state": "missing" | "working" | "ready" | "failed", "why", "study", "done", "spent", "limit", "queued", "jobs", ...}."""
    with snapshot(step["team"]) as con:
        lab = con and con.execute("SELECT * FROM projects WHERE id=? AND kind='lab'", (step["lab"],)).fetchone()
        if not lab:
            return {"state": "missing", "spent": 0.0, "jobs": []}
        if not con.execute("SELECT 1 FROM records WHERE project=? AND kind IN ('lab_limit','package') AND json_extract(body,'$.by') IN (?,?)", (lab["id"], name_of(step), name_of(step).split(" of ")[0])).fetchone():
            return {"state": "failed", "foreign": True, "spent": 0.0, "jobs": [], "why": f"The {step['team']} team has a lab {lab['id']} that was not made for this project. It is not touched. 'change direction' takes another name."}
        key = lab["lab"]
        jobs = con.execute("SELECT * FROM projects WHERE lab=? AND kind='project' ORDER BY created", (key,)).fetchall()
        count = lambda states: con.execute(f"SELECT COUNT(*) FROM tasks t JOIN projects p ON p.id=t.project WHERE p.lab=? AND t.status IN ({','.join('?' * len(states))})", (key, *states)).fetchone()[0]
        pack = importlib.import_module(f"factory.packs.{step['team']}.pack")
        cards = {f"{key}-{c[0].lower()}" for c in pack.spawn_candidates(con, lab)} - {j["id"] for j in jobs} if lab["status"] == "active" else set()
        limit, tasks = (runner.lab_limit(con, key) or (0, {}))[1], [x for p in (lab, *jobs) for x in runner.waiting(con, p["id"])]
        asked = rows_of(con, key)
        out = {"spent": runner.spent_in_lab(con, key), "limit": limit.get("usd"), "cap": limit.get("at") if str(limit.get("by")).split(" of ")[0] != name_of(step).split(" of ")[0] else None,
               "running": count(("running",)), "runnable": [t["project"] for t, short in tasks if not short], "short": [short for _, short in tasks if short],
               "held": [p["id"] for p in (lab, *jobs) if p["status"] == "paused" and held_by(con, p["id"]) == name_of(step)], "paused": [p["id"] for p in (lab, *jobs) if p["status"].startswith("paused")],
               "asked": asked, "error": newest_error(con, key), "jobs": [{"id": j["id"], "status": j["status"], "stage": j["stage"], "repo": j["repo"]} for j in jobs]}
        done, going = [j["id"] for j in jobs if j["status"] == "reported"], [j for j in jobs if j["status"] not in ENDED]
        if going or cards or lab["status"] not in (*ENDED, "active") or (lab["status"] == "active" and (count(("queued", "ready", "running", "hold", "quarantine")) or asked)):
            return {**out, "state": "working"}
        if len(done) == 1 or (done and step.get("final")):   # the last team may give several results
            return {**out, "state": "ready", "study": done[0], "done": done}
        why = f"{len(done)} jobs are finished, and the next team can take only one" if done else "no job came to a result: " + (", ".join(f"{j['id']} is {j['status']}" for j in jobs) or "the lab made none")
        return {**out, "state": "failed", "why": f"The {step['team']} team has nothing left to do, but {why}."}


def newest_error(con, key):
    r = con.execute("SELECT json_extract(e.body,'$.error') FROM events e JOIN projects p ON p.id=e.project WHERE p.lab=? AND e.kind='tick_error' ORDER BY e.id DESC LIMIT 1", (key,)).fetchone()
    return f" The newest error in its ledger: {r[0]}." if r else ""


def held_by(con, pid):
    """Who paused this lab or job last."""
    r = con.execute("SELECT json_extract(body,'$.writer') FROM events WHERE project=? AND kind='project_paused' ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
    return r and r[0]


def turn(con, mid, step):
    """look(), and a lab that was started before and is gone now is an error, not a team that has spent nothing."""
    seen = look(step)
    if seen["state"] == "missing" and con.execute("SELECT 1 FROM events WHERE project=? AND kind='mission_team_started' AND json_extract(body,'$.lab')=?", (mid, step["lab"])).fetchone():
        return {**seen, "state": "failed", "lost": True, "why": f"The lab {step['lab']} was made before, but it is not in the ledger {package.state_of(step['team'])}. So nobody knows what it has spent."}
    return seen


def money(con, mid, step=None):
    """USD that the turns of a project have spent, without the turn `step`."""
    seen = [turn(con, mid, s) for s in bodies(con, mid, "mission_step") if not step or s["lab"] != step["lab"]]
    for x in seen:
        if x.get("lost"):
            raise PackageError(x["why"])
    return sum(x["spent"] for x in seen)


def set_limit(con, mid, usd, writer):
    rec(con, mid, "mission", {**{k: v for k, v in order(con, mid).items() if k != "id"}, "limit": usd}, writer)
    return f"the project may spend {usd:g} USD in all"


def budget(con, mid, usd, writer):
    """A new limit for the whole project at any time, also a lower one."""
    from .owner_actions import _decide, _tx

    def go():
        if mid not in active(con, "active"):
            return {"status": "refused", "why": f"no open project {mid}"}
        return {"status": "applied", "effect": set_limit(con, mid, usd, writer), "decision": _decide(con, mid, f"money limit: {usd:g} USD", "compute", f"project {mid}", writer, "factory-project", None)}
    return _tx(con, go)


# ---- the questions ----

def ask(con, mid, step, kind, happened, question, options, recommend="", reason="", extra=None):
    """One open question for each turn and kind. The caller holds the write lock or runs alone in one transaction."""
    action = f"{kind}:{step['step']}:{step['round']}"
    if any(b.get("action") == action and b.get("status") != "applied" for b in bodies(con, mid, "interaction_point")):
        return None
    return points.add(con, mid, None, {"type": "decision", "blocking": True, "owner_only": True, "raised_by": "runner", "action": action, "step": step["step"], "round": step["round"],
                                       "short": f"{mid}, step {step['step']} ({step['team']} team): {question}", **points.memo(happened, question, f"All of project {mid}.", options, recommend, reason, "The project waits. Nothing is lost and no money is spent."), **(extra or {})})


def choices(con, mid, step, first):
    """The choices of a turn: the first one, a change of direction while one is left, and the end."""
    out = dict(first)
    if step["round"] <= MAX_CHANGES:
        out[CHANGE] = f"The {step['team']} team works again in a new lab. Your note tells it the new direction, so a note is needed. This can be chosen {MAX_CHANGES} times in a step."
    return {**out, STOP: "The project ends here. All records and files stay."}


def refusal(con, r, b, choice):
    """Why an answer cannot be applied. Asked before anything is written."""
    mid, step = r["project"], bodies(con, r["project"], "mission_step")[-1]
    status = con.execute("SELECT status FROM projects WHERE id=?", (mid,)).fetchone()["status"]
    if status != "active":
        return f"the project is {status}: this question is settled"
    if (b["step"], b["round"]) != (step["step"], step["round"]):
        return "the project has gone on since this question"
    return "" if choice in b["options"] else f"choose one of {b['options']}. Your own words go into the note"


def refuse_answer(con, r, b, choice, note, writer):
    from .owner_actions import is_owner
    if not is_owner(writer):
        return "only the owner decides here"
    if choice == CHANGE and not note.strip():
        return f"'{CHANGE}' needs a note that says the new direction (--note \"...\")"
    return ""


def apply_answer(con, r, b, choice):
    """Writes what the answer means into the project's ledger, in the transaction of the answer. The next pass acts on it.
    @relation(SF-PRJ-007, scope=function)"""
    mid, step = r["project"], bodies(con, r["project"], "mission_step")[-1]
    if choice == STOP:
        con.execute("UPDATE projects SET status='stopping' WHERE id=?", (mid,))
        return "the project stops"
    if choice == BUILD:
        said = b["package"]
        add_step(con, mid, step["step"] + 1, 1, [f"After the {step['team']} team: go on. {b.get('note', '')}".strip()], takes={"folder": said["folder"], "sha256": said["sha256"]})
        return f"the {order(con, mid)['teams'][step['step']]} team is next"
    if choice == CHANGE:
        add_step(con, mid, step["step"], step["round"] + 1, [*step["directions"], f"Change of direction: {b['note'].strip()}"], last=b.get("package"), takes=step.get("takes"))
        return f"the {step['team']} team works again, round {step['round'] + 1}"
    if choice == RESUME:
        usd, spent = b.get("ceiling_usd"), money(con, mid)
        if usd is None or usd <= spent:
            raise ValueError(f"resume needs a new limit for the whole project (--ceiling <USD>) above the {spent:.2f} USD that are spent")
        return set_limit(con, mid, usd, b.get("writer"))
    return "the program looks again at the next pass"


def stop(con, mid, reason, writer):
    from .owner_actions import _decide, _tx

    def go():
        p = con.execute("SELECT status FROM projects WHERE id=? AND kind=?", (mid, NAME)).fetchone()
        if not p or p["status"] != "active":
            return {"status": "refused", "why": f"the project is {p['status']}" if p else "no such project"}
        con.execute("UPDATE projects SET status='stopping' WHERE id=?", (mid,))
        return {"status": "applied", "decision": _decide(con, mid, f"project {mid} stops: {reason}", "project status", f"project {mid}", writer, "factory-project", None)}
    return _tx(con, go)


# ---- one step forward ----

def close_questions(con, mid, answer, keep=()):
    """Close the open questions whose cause is gone. The caller holds the write lock."""
    for b in bodies(con, mid, "interaction_point"):
        if b.get("status") != "applied" and b.get("action") not in keep:
            rid = b.pop("id")
            con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps({**b, "status": "applied", "answer": answer, "answered_by": "runner"}), rid))


def end(con, mid, status, **body):
    con.execute("BEGIN IMMEDIATE")
    close_questions(con, mid, f"settled: the project is {status}")
    con.execute("UPDATE projects SET status=?, stage=? WHERE id=?", (status, "done" if status == "reported" else "stopped", mid))
    db.event(con, "mission_ended", mid, status=status, **body)
    con.execute("COMMIT")


def tell_team(step, pid, action, why):
    return package.team_command(step["team"], "project", pid, action, "--reason", why, "--writer", name_of(step)).returncode == 0


def stop_labs(steps, why):
    """Stop the labs and jobs of these turns. The stop of a job is refused while a task runs: it is paused first, and the next pass stops
    it. Returns those that still run. A lab that is not of this project is not touched."""
    left = []
    for s in steps:
        if (seen := look(s))["state"] == "missing" or seen.get("foreign"):
            continue
        if seen["running"]:   # a task whose worker died must not hold the stop
            package.team_command(s["team"], "reap")
        with snapshot(s["team"]) as led:
            rows = led.execute("SELECT id, status FROM projects WHERE lab=? ORDER BY kind", (s["lab"],)).fetchall()
        for p in rows:
            if p["status"] not in ENDED and not tell_team(s, p["id"], "stop", why):
                tell_team(s, p["id"], "pause", why)
                left.append(p["id"])
    return left


def stop_teams(con, mid):
    if left := stop_labs(bodies(con, mid, "mission_step"), f"the project {mid} was stopped"):
        return f"{mid}: waits for the running task of {', '.join(left)}, then stops"
    end(con, mid, "stopped")
    return f"{mid}: stopped"


def hold(con, mid):
    """While STOP exists: the present team finishes its running task and starts no other. advance() lets it go on after the resume."""
    step = bodies(con, mid, "mission_step")[-1]
    with snapshot(step["team"]) as led:
        rows = led.execute("SELECT id FROM projects WHERE lab=? AND status IN ('active','paused_limit')", (step["lab"],)).fetchall() if led and not look(step).get("foreign") else []
    held = [p["id"] for p in rows if tell_team(step, p["id"], "pause", "factory-project stop")]
    return f"{mid}: {', '.join(held)} paused, a running task finishes" if held else ""


def active(con, *states):
    return [r["id"] for r in con.execute(f"SELECT id FROM projects WHERE kind=? AND status IN ({','.join('?' * len(states))}) ORDER BY created", (NAME, *states))]


@contextlib.contextmanager
def pass_lock(wait):
    """One pass at a time. A timer that meets another pass leaves (False). A command of the owner waits for it, so nothing happens after it."""
    with open(db.STATE / "project.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except OSError:
            yield False
        else:
            yield True


def hold_all(con):
    with pass_lock(True):
        return [x for m in active(con, "active") if (x := hold(con, m))]


def start_team(con, mid, step, may):
    """Make the lab of this turn in the team's ledger. The same call again changes nothing."""
    said = order(con, mid)
    parts = [package.quoted(p["folder"], p["sha256"]) for p in (step.get("takes"), step.get("last")) if p]
    text, takes = package.charter(said["goal"], step["directions"], parts), step.get("takes")
    file = db.STATE / "packages" / mid / f"{step['lab']}.charter.md"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    res = package.new_lab(step["team"], step["lab"], said["title"], file, round(may, 4), name_of(step), *((takes["folder"], takes["sha256"]) if takes else (None, None)), by_hand=not said.get("auto_work"))
    if res["status"] == "busy":   # the next pass tries again
        return f"{mid}: the {step['team']} team could not start yet, its ledger is busy"
    if res["status"] not in ("applied", "already"):
        raise PackageError(f"The lab {step['lab']} could not be made: {res['why']}")
    db.event(con, "mission_team_started", mid, step=step["step"], round=step["round"], team=step["team"], lab=step["lab"])
    if runner.STOP.exists() or mid not in active(con, "active"):   # stopped while the lab was made
        return hold(con, mid)
    return f"{mid}: step {step['step']}, the {step['team']} team starts in lab {step['lab']}, up to {may:.2f} USD"


def finish_turn(con, mid, step, seen, spent):
    """The team is done: the project ends, or its package is locked and the owner is asked."""
    said = order(con, mid)
    if step["step"] == len(said["teams"]):
        made = [{"job": j["id"], "folder": j["repo"]} for j in seen["jobs"] if j["id"] in seen["done"]]
        end(con, mid, "reported", **made[0], results=made, spent=round(spent, 4))
        return f"{mid}: finished. {spent:.2f} USD spent. The result: {', '.join(x['folder'] for x in made)}"
    if any((b["step"], b["round"]) == (step["step"], step["round"]) for b in bodies(con, mid, "package")):
        return ""   # the owner has the question
    with snapshot(step["team"]) as led:
        folder, sha, body = package.build(led, step["team"], seen["study"], db.STATE / "packages" / mid)
    after, advice = said["teams"][step["step"]], str(body["record"].get("recommendation", "")) if isinstance(body["record"], dict) else ""
    left = said["limit"] - spent
    options = choices(con, mid, step, {BUILD: f"The {after} team gets this package" + (f" and starts, with up to {left:.2f} USD." if left > 0 else ". The limit is used up, so it starts only after you allow more.")})
    con.execute("BEGIN IMMEDIATE")
    rec(con, mid, "package", {"step": step["step"], "round": step["round"], **package.carried(folder, sha, name_of(step))})
    rid = ask(con, mid, step, "handover", f"The {step['team']} team has finished job {seen['study']}. {spent:.2f} USD are spent, the limit is {said['limit']:g} USD. Read its result: {folder / 'files' / body['order'][0]}.",
              "Go on, change direction or stop?", options, STOP if advice == "use an existing tool" else advice if advice in options else "",
              f"The {step['team']} team recommends: {advice}. Read its result before you decide." if advice else "The program cannot judge the result: read it.", {"package": {"folder": str(folder), "sha256": sha}})
    con.execute("COMMIT")
    return f"{mid}: the {step['team']} team is done. Question {rid} waits for you"


def advance(con, mid):
    """Do the next missing thing of one project. Returns a line for people, or "" when it only waits.
    @relation(SF-PRJ-007, SF-PRJ-008, scope=function)"""
    if con.execute("SELECT status FROM projects WHERE id=?", (mid,)).fetchone()["status"] == "stopping":
        return stop_teams(con, mid)
    if runner.STOP.exists():
        return hold(con, mid)
    steps = bodies(con, mid, "mission_step")
    step, lines, now = steps[-1], [], None   # now: the kind of question that has a cause at this moment

    def asks(kind, *a):
        con.execute("BEGIN IMMEDIATE")
        rid = ask(con, mid, step, kind, *a)
        con.execute("COMMIT")
        return rid
    try:
        seen = turn(con, mid, step)
        if seen["state"] == "working":
            if back := [p for p in seen["held"] if tell_team(step, p, "resume", "factory-project resume")]:
                lines.append(f"{mid}: {', '.join(back)} goes on")
            for c in ("reap", "tick"):   # both are free: a task whose worker died waits again, and a job whose tasks are done goes on
                package.team_command(step["team"], c)
            seen = turn(con, mid, step)
        others = money(con, mid, step)
        total = order(con, mid)["limit"]
        may = max(total - others, 0)   # 0: nothing new starts
        if seen["state"] == "missing":
            if left := stop_labs([s for s in steps[:-1] if s["step"] == step["step"]], f"{mid} goes on in the lab {step['lab']}"):   # one round at a time
                return f"{mid}: waits for the running task of {', '.join(left)}, then round {step['round']} starts"
            if may > 0:
                lines.append(start_team(con, mid, step, may))
        elif seen["state"] == "working":
            since = con.execute("SELECT MAX(created) FROM records WHERE project=? AND kind='mission'", (mid,)).fetchone()[0]
            lower = seen["cap"] and seen["cap"] > since and seen["limit"] < may   # the owner gave this lab less, after the newest limit of the project: that stays
            if not lower and abs((seen["limit"] or 0) - may) > 0.0001:   # before any question: a lab never works with more than the project has left
                p = package.team_command(step["team"], "lab-limit", step["lab"], "--usd", round(may, 4), "--by", name_of(step), "--writer", name_of(step))
                lines.append(f"{mid}: the {step['team']} team may now spend up to {may:.2f} USD" if p.returncode == 0 else f"{mid}: the new limit was not taken yet: {(p.stdout + p.stderr).strip()[-200:]}")
                seen = turn(con, mid, step)
        elif seen["state"] == "ready":
            lines.append(finish_turn(con, mid, step, seen, others + seen["spent"]))
        else:
            raise PackageError(seen["why"])
        idle = seen["state"] == "working" and not seen["running"]
        off = (package.state_of(step["team"]) / "STOP").exists()
        if (seen["state"] == "missing" and may <= 0) or (idle and seen["short"] and not seen["runnable"]):
            now, spent = "spend_stop", others + seen["spent"]
            _, lim, _, need = seen["short"][0] if idle else (0, {}, 0, 0)
            rid = asks(now, f"Project {mid} has spent {spent:.2f} USD, and its limit is {total:g} USD." + (f" You gave the lab {step['lab']} a limit of {lim['usd']:g} USD." if idle and lower else "") + (
                           f" The next task may cost up to {need:.2f} USD, so it does not start. For it the project needs a limit of at least {spent + need:.2f} USD." if idle else " Nothing is left for the next team."), "Do you allow more, or should it stop?",
                       {RESUME: "The work goes on up to the new limit. Give the new limit for the whole project: --ceiling <USD>.", STOP: "The project ends here. All records and files stay."},
                       "", "Only you decide how much money a project may cost.")
            lines.append(f"{mid}: the money limit is reached. Question {rid} waits for you" if rid else "")
        elif idle and not (seen["asked"] or seen["paused"] or (seen["runnable"] and not off)):   # the last guard: a project is never silent
            raise PackageError(f"The {step['team']} team is stopped. Let it go on with its command `resume`." if off else f"The {step['team']} team is not done, but nothing runs, nothing can start and nobody was asked: "
                               + (", ".join(f"{j['id']} is {j['status']} at {j['stage']}" for j in seen["jobs"]) or "the lab has made no job") + "." + seen["error"])
    except Exception as e:   # also a full disk or a broken file: a pass that fails is a question, not a line that nobody reads
        if con.in_transaction:
            con.execute("ROLLBACK")
        now = "step_failed"
        rid = asks(now, f"Step {step['step']} of project {mid} ({step['team']} team) cannot go on. {e if isinstance(e, PackageError) else f'{type(e).__name__}: {e}'}", "How should it go on?",
                   choices(con, mid, step, {CHECK: "The program looks again. Choose this after you repaired the cause."}), "", "The program does not know the cause well enough to recommend one.")
        lines.append(f"{mid}: step {step['step']} cannot go on. Question {rid} waits for you" if rid else "")
    keep = {f"{k}:{step['step']}:{step['round']}" for k in ("handover", now)}
    if any(b.get("status") != "applied" and b.get("action") not in keep for b in bodies(con, mid, "interaction_point")):
        con.execute("BEGIN IMMEDIATE")
        close_questions(con, mid, "settled: the cause is gone", keep)
        con.execute("COMMIT")
    return "\n".join(x for x in lines if x)


def one_pass(con, wait=False, push=False):
    """advance() for every open project. Returns the lines for people, or None when another pass is running."""
    with pass_lock(wait) as mine:
        if not mine:
            return None
        out = []
        for mid in active(con, "active", "stopping"):
            try:
                out.append(advance(con, mid))
            except Exception as e:   # one broken project does not stop the others
                out.append(broken(con, mid, e, push))
        return [x for x in out if x]


def broken(con, mid, e, push):
    """A project that cannot even ask: a line, and one message for each kind of error. Also this may fail, for example on a full disk."""
    from .supervisor import tell
    with contextlib.suppress(sqlite3.Error):
        if con.in_transaction:
            con.execute("ROLLBACK")
        if push:
            tell(con, time.time(), mid, f"error:{mid}:{type(e).__name__}", time.time(), f"factory: {mid} cannot go on", f"{type(e).__name__}: {e}"[:300])
        db.event(con, "mission_error", mid, error=f"{type(e).__name__}: {e}"[:300])
    return f"{mid}: this pass failed, the next one tries again ({type(e).__name__}: {e})"


def work(con, mid):
    """Let the present team of one project work: its pilot, only for the lab and the jobs of the project, and never while the owner has a question about it. Returns the number of new runs."""
    n, step = 0, bodies(con, mid, "mission_step")[-1]

    def runs():
        with snapshot(step["team"]) as led:
            return led.execute("SELECT COUNT(*) FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project WHERE p.lab=?", (step["lab"],)).fetchone()[0] if led else 0
    while not runner.STOP.exists() and mid in active(con, "active") and not any(b.get("status") != "applied" for b in bodies(con, mid, "interaction_point")) and (ready := look(step).get("runnable")):
        before = runs()
        for p in dict.fromkeys(ready):
            said = package.team_command(step["team"], "pilot", "--project", p, "--writer", name_of(step), "--source", "factory-project run").stdout.strip()
        if (new_runs := runs() - before) <= 0:
            print(f"{mid}: the {step['team']} team started no run. Its pilot says: {(said.splitlines() or ['nothing'])[-1]}", flush=True)
            break
        n += new_runs
        if asked := look(step).get("asked"):
            print(f"{mid}: the {step['team']} team asks you something: factory-project questions", flush=True)
        print(f"{mid}: the {step['team']} team did {new_runs} runs", flush=True)
    return n


def run(con, working=False, push=False, auto=False, wait=False):
    """A pass, and with `working` the teams work and the next pass follows, until nothing moves. `auto` lets those projects work that were made with --auto-work.
    @relation(SF-PRJ-007, scope=function)"""
    def one():
        lines = one_pass(con, wait, push)
        for x in lines if lines is not None else ["another pass is running"]:
            print(x, flush=True)
        if push:   # after each pass: a question does not wait for the work of the other projects
            pushes(con, ready=not working)
        return lines
    if runner.STOP.exists():
        print('stopped: nothing starts. To go on: factory-project resume --reason "..."')
    lines, seen = one(), None
    while workers := [m for m in active(con, "active") if not runner.STOP.exists() and (working or (auto and order(con, m).get("auto_work")))]:
        moved = False
        for m in workers:
            if work(con, m):
                moved, lines = True, one()
        if not moved:
            if not lines or lines == seen:   # the same lines again: nothing moves, the timer comes again
                break
            seen, lines = lines, one()


def pushes(con, ready=True):
    """Tell the owner once about each new question, about a team that is ready to start, and about one that waits for the usage limit."""
    from . import supervisor
    now = time.time()
    supervisor.point_pushes(con, now, command="factory-project")
    for mid in active(con, "active"):
        try:
            step = bodies(con, mid, "mission_step")[-1]
            seen = look(step)
            for q in seen.get("asked", ()):
                if not q["told"]:   # its own supervisor may have told it
                    supervisor.tell(con, now, mid, f"{step['team']}:{q['key']}", q["created"], f"factory: {q['project']} waits for you", f"{q['short'][:160]}. {command(step['team'])} {q['command']}")
            if ready and seen.get("runnable") and not (seen["running"] or runner.STOP.exists() or order(con, mid).get("auto_work")):
                supervisor.tell(con, now, mid, f"ready:{step['lab']}", now, f"factory: {mid} is ready", f"The {step['team']} team is ready, start with: factory-project run --work. This costs money, up to {seen['limit'] or 0:.2f} USD")
        except Exception as e:
            broken(con, mid, e, True)


# ---- for people ----

def status(con, only=None):
    if runner.STOP.exists():
        print('stopped: nothing starts. To go on: factory-project resume --reason "..."')
    for m in con.execute("SELECT * FROM projects WHERE kind=? AND (? IS NULL OR id=?) ORDER BY created", (NAME, only, only)).fetchall():
        said, steps = order(con, m["id"]), bodies(con, m["id"], "mission_step")
        seen = [turn(con, m["id"], s) for s in steps]
        print(f"{m['id']}: {m['title']}\n  {'finished' if m['status'] == 'reported' else m['status']}, {sum(x['spent'] for x in seen):.2f} of {said['limit']:g} USD spent")
        for s, x in zip(steps, seen):
            print(f"  {s['step']} {s['team']}" + (f", round {s['round']}" if s["round"] > 1 else "") + f": { {'ready': 'done', 'missing': 'starts next'}.get(x['state'], x['state']) }, {x['spent']:.2f} USD. " + (", ".join(f"{j['id']} {j['status']} at {j['stage']}" for j in x["jobs"]) or "no job yet"))
        for n, t in enumerate(said["teams"][steps[-1]["step"]:], steps[-1]["step"] + 1):
            print(f"  {n} {t}: later")
        for b in bodies(con, m["id"], "interaction_point"):
            if b.get("status") != "applied":
                print(f"  question {b['id']}: {b['question']} {b['options']}")
        for q in seen[-1].get("asked", ()) if m["status"] == "active" else ():
            print(f"  {q['project']} waits for you: {q['short']}\n    {command(steps[-1]['team'])} {q['command']}")


def how(con, r, b):
    """The rest of the command that settles this question. An interview that nobody approved yet needs more than a choice."""
    iv = interviews.get(con, b.get("interview")) if interviews.is_point(b) else None
    return f'interview approve {iv["record"]} --who expert --role "..." --writer owner:cli' if iv and iv["status"] == "requested" else f"answer {r['id']} \"...\" --writer owner:cli"


def rows_of(con, lab=None):
    """What waits for the owner in one ledger, or in one lab of it: open questions, and work that stands still until a command. Each has the rest of the command, after the name of the program."""
    from .supervisor import _pushed, needs_owner
    out, row = [], lambda p, key, created, short, command, **more: out.append({"project": p["id"], "record": None, "short": short, "options": [], "command": command, "key": key, "created": created, "told": False, **more})
    for p in con.execute("SELECT * FROM projects WHERE ? IS NULL OR lab=? ORDER BY created", (lab, lab)).fetchall():
        for r, b in hips.open_points(con, p["id"]) if p["status"] not in ENDED else ():
            held = points._held(con, b)
            if needs_owner(con, r, b) and not (held and held["status"] not in ("hold", "quarantine")) and not (str(b.get("action") or "").startswith(points.STAGE_BOUND) and r["stage"] != p["stage"]):
                row(p, f"point:{r['id']}", r["created"], b.get("short") or b.get("question", ""), how(con, r, b), record=r["id"], options=b.get("options") or [], told=bool(_pushed(con, f"point:{r['id']}")))
        if p["status"] == "paused_limit":
            e = con.execute("SELECT id, created FROM events WHERE project=? AND kind='paused_usage_limit' ORDER BY id DESC LIMIT 1", (p["id"],)).fetchone()
            row(p, f"paused:{p['id']}:{e and e['id']}", e["created"] if e else p["created"], "paused, the usage limit of the agents was reached. When it is over, let it go on", f'resume --reason "the usage limit is over"')
    short = {s[0]: s for t, s in runner.waiting(con) if s and not str(s[1].get("by", "")).startswith("project ")}   # there the project asks
    for p in con.execute("SELECT * FROM projects WHERE ? IS NULL OR lab=?", (lab, lab)).fetchall():
        if s := short.get(p["id"]):
            row(p, f"limit:{p['id']}", p["created"], *runner.limit_line(*s).split(" To go on: factory "))
    return out


def command(team):
    return {"research": "factory", "software": "factory-sw"}.get(team, f"FACTORY_PACK={team} FACTORY_STATE={package.state_of(team)} factory")


def questions(con):
    """The open questions of the projects and of all teams on this machine, each with its command.
    @relation(SF-PRJ-009, scope=function)"""
    rows, seen = [("factory-project", r) for r in rows_of(con)], {db.STATE}
    for t in teams.startable():
        if (s := package.state_of(t)) not in seen:
            seen.add(s)
            with snapshot(t) as led:
                rows += [(command(t), r) for r in rows_of(led)] if led else []
    return [{**{k: r[k] for k in ("project", "record", "short", "options")}, "command": f"{cmd} {r['command']}"} for cmd, r in rows]
