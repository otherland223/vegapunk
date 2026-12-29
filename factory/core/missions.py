"""Projects with several teams, one after the other. In code a project is a `mission`, because `project` is the old word for one job of one team.

A mission has a goal, an order of teams and one soft money limit. It lives in a ledger of its own (~/.local/share/factory-projects) with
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

from . import db, hips, package, points, runner, teams
from .package import PackageError

NAME = "mission"
STATE_NAME = "factory-projects"
TASK_TYPES, STAGES = {}, {}
BUILD, CHANGE, STOP, CHECK, RESUME = "build", "change direction", "stop", "check again", "resume"
MAX_CHANGES = 2          # after so many changes of direction in one step the owner can only go on or stop
COMMANDS = {"new", "run", "questions", "status", "answer", "project", "view", "backup", "restore", "stop", "resume"}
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
    team = order(con, mid)["teams"][step - 1]
    rec(con, mid, "mission_step", {"step": step, "round": rnd, "team": team, "lab": f"{mid}s{step}" + (f"r{rnd}" if rnd > 1 else ""), "directions": list(directions), "last": last, **more})
    con.execute("UPDATE projects SET stage=? WHERE id=?", (f"{step}-{team}", mid))


def new(con, mid, title, goal, names, limit, writer):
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
        body = {"title": title, "goal": goal, "teams": list(names), "limit": limit}
        if con.execute("SELECT 1 FROM projects WHERE id=?", (mid,)).fetchone():
            first = {k: v for k, v in bodies(con, mid, "mission")[0].items() if k != "id"}
            return {"status": "already"} if first == body else {"status": "refused", "why": f"the project {mid} exists with another goal, order or limit"}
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


def look(step):
    """The state of a turn: {"state": "missing" | "working" | "ready" | "failed", "why", "study", "spent", "limit", "queued", "jobs"}."""
    with snapshot(step["team"]) as con:
        lab = con and con.execute("SELECT * FROM projects WHERE id=? AND kind='lab'", (step["lab"],)).fetchone()
        if not lab:
            return {"state": "missing", "spent": 0.0, "jobs": []}
        key = lab["lab"]
        jobs = con.execute("SELECT * FROM projects WHERE lab=? AND kind='project' ORDER BY created", (key,)).fetchall()
        count = lambda states: con.execute(f"SELECT COUNT(*) FROM tasks t JOIN projects p ON p.id=t.project WHERE p.lab=? AND t.status IN ({','.join('?' * len(states))})", (key, *states)).fetchone()[0]
        pack = importlib.import_module(f"factory.packs.{step['team']}.pack")
        cards = {f"{key}-{c[0].lower()}" for c in pack.spawn_candidates(con, lab)} - {j["id"] for j in jobs} if lab["status"] == "active" else set()
        asked = [r["id"] for p in (lab, *jobs) if p["status"] not in ENDED for r, b in hips.open_points(con, p["id"]) if b.get("type") != "information"]
        out = {"spent": runner.spent_in_lab(con, key), "limit": (runner.lab_limit(con, key) or (0, {}))[1].get("usd"), "queued": count(("queued", "ready")), "cards": len(cards),
               "asked": asked, "jobs": [{"id": j["id"], "status": j["status"], "stage": j["stage"], "repo": j["repo"]} for j in jobs]}
        done, going = [j for j in jobs if j["status"] == "reported"], [j for j in jobs if j["status"] not in ENDED]
        if going or cards or (lab["status"] not in ENDED and (count(("queued", "ready", "running", "hold", "quarantine")) or asked)):
            return {**out, "state": "working"}
        if len(done) == 1:
            return {**out, "state": "ready", "study": done[0]["id"]}
        why = f"{len(done)} jobs are finished, and the next team can take only one" if done else "no job came to a result: " + (", ".join(f"{j['id']} is {j['status']}" for j in jobs) or "the lab made none")
        return {**out, "state": "failed", "why": f"The {step['team']} team has nothing left to do, but {why}."}


def money(con, mid, step):
    """(USD that the present turn may spend, USD that the other turns have spent)."""
    others = sum(look(s)["spent"] for s in bodies(con, mid, "mission_step") if s["lab"] != step["lab"])
    return order(con, mid)["limit"] - others, others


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
        usd, spent = b.get("ceiling_usd"), sum(look(s)["spent"] for s in bodies(con, mid, "mission_step"))
        if usd is None or usd <= spent:
            raise ValueError(f"resume needs a new limit for the whole project (--ceiling <USD>) above the {spent:.2f} USD that are spent")
        rec(con, mid, "mission", {**{k: v for k, v in order(con, mid).items() if k != "id"}, "limit": usd}, b.get("writer"))
        return f"the project may spend {usd:g} USD in all"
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

def close_questions(con, mid, answer):
    for b in bodies(con, mid, "interaction_point"):
        if b.get("status") != "applied":
            rid = b.pop("id")
            con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps({**b, "status": "applied", "answer": answer, "answered_by": "runner"}), rid))


def end(con, mid, status, **body):
    con.execute("BEGIN IMMEDIATE")
    close_questions(con, mid, f"settled: the project is {status}")
    con.execute("UPDATE projects SET status=?, stage=? WHERE id=?", (status, "done" if status == "reported" else "stopped", mid))
    db.event(con, "mission_ended", mid, status=status, **body)
    con.execute("COMMIT")


def stop_teams(con, mid):
    """Stop the labs and jobs of this project. The stop of a job is refused while a task runs: it is paused first, and the next pass stops it."""
    left = []
    for s in bodies(con, mid, "mission_step"):
        with snapshot(s["team"]) as led:
            rows = led.execute("SELECT id, status FROM projects WHERE lab=? ORDER BY kind", (s["lab"],)).fetchall() if led else []
        for p in rows:
            if p["status"] in ENDED:
                continue
            say = ("--reason", f"the project {mid} was stopped", "--writer", f"project {mid}")
            if package.team_command(s["team"], "project", p["id"], "stop", *say).returncode:
                package.team_command(s["team"], "project", p["id"], "pause", *say)
                left.append(p["id"])
    if left:
        return f"{mid}: waits for the running task of {', '.join(left)}, then stops"
    end(con, mid, "stopped")
    return f"{mid}: stopped"


def start_team(con, mid, step, may):
    """Make the lab of this turn in the team's ledger. The same call again changes nothing."""
    said = order(con, mid)
    parts = [package.quoted(p["folder"], p["sha256"]) for p in (step.get("takes"), step.get("last")) if p]
    text, takes = package.charter(said["goal"], step["directions"], parts), step.get("takes")
    file = db.STATE / "packages" / mid / f"{step['lab']}.charter.md"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    res = package.new_lab(step["team"], step["lab"], said["title"], file, round(may, 4), f"project {mid}", *((takes["folder"], takes["sha256"]) if takes else ()))
    if res["status"] == "refused":
        raise PackageError(res["why"])
    if res["status"] not in ("applied", "already"):   # busy, or the command broke: the next pass tries again
        return f"{mid}: the {step['team']} team could not start yet ({res.get('why', '')[-200:]})"
    db.event(con, "mission_team_started", mid, step=step["step"], round=step["round"], team=step["team"], lab=step["lab"])
    return f"{mid}: step {step['step']}, the {step['team']} team starts in lab {step['lab']}, up to {may:.2f} USD"


def finish_turn(con, mid, step, seen, spent):
    """The team is done: the project ends, or its package is locked and the owner is asked."""
    said = order(con, mid)
    if step["step"] == len(said["teams"]):
        job = next(j for j in seen["jobs"] if j["id"] == seen["study"])
        end(con, mid, "reported", job=job["id"], folder=job["repo"], spent=round(spent, 4))
        return f"{mid}: finished. {spent:.2f} USD spent. The result: {job['repo']}"
    if any((b["step"], b["round"]) == (step["step"], step["round"]) for b in bodies(con, mid, "package")):
        return ""   # the owner has the question
    with snapshot(step["team"]) as led:
        folder, sha, body = package.build(led, step["team"], seen["study"], db.STATE / "packages" / mid)
    after, advice = said["teams"][step["step"]], str(body["record"].get("recommendation", "")) if isinstance(body["record"], dict) else ""
    options = choices(con, mid, step, {BUILD: f"The {after} team gets this package and starts, with up to {said['limit'] - spent:.2f} USD (a soft limit)."})
    con.execute("BEGIN IMMEDIATE")
    rec(con, mid, "package", {"step": step["step"], "round": step["round"], **package.carried(folder, sha, f"project {mid}")})
    rid = ask(con, mid, step, "handover", f"The {step['team']} team has finished job {seen['study']}. {spent:.2f} of {said['limit']:g} USD are spent. Read its result: {folder / 'files' / body['order'][0]}.",
              "Go on, change direction or stop?", options, advice if advice in options else "",
              f"The {step['team']} team recommends: {advice}. Read its result before you decide." if advice else "The program cannot judge the result: read it.", {"package": {"folder": str(folder), "sha256": sha}})
    con.execute("COMMIT")
    return f"{mid}: the {step['team']} team is done. Question {rid} waits for you"


def advance(con, mid):
    """Do the next missing thing of one project. Returns a line for people, or "" when it only waits.
    @relation(SF-PRJ-007, SF-PRJ-008, scope=function)"""
    if con.execute("SELECT status FROM projects WHERE id=?", (mid,)).fetchone()["status"] == "stopping":
        return stop_teams(con, mid)
    step = bodies(con, mid, "mission_step")[-1]
    seen, (may, others) = look(step), money(con, mid, step)
    asks = lambda *a, **k: (con.execute("BEGIN IMMEDIATE"), ask(con, mid, step, *a, **k), con.execute("COMMIT"))[1]
    if (seen["state"] == "missing" and may <= 0) or (seen["state"] == "working" and seen["spent"] >= may and (seen["queued"] or seen["cards"])):
        rid = asks("spend_stop", f"Project {mid} has spent {others + seen['spent']:.2f} USD, and its soft limit is {order(con, mid)['limit']:g} USD. No new task starts.", "Do you allow more, or should it stop?",
                   {RESUME: "The work goes on up to the new limit. Give the new limit for the whole project: --ceiling <USD>.", STOP: "The project ends here. All records and files stay."},
                   "", "Only you decide how much money a project may cost.")
        return f"{mid}: the money limit is reached. Question {rid} waits for you" if rid else ""
    try:
        if seen["state"] == "missing":
            if con.execute("SELECT 1 FROM events WHERE project=? AND kind='mission_team_started' AND json_extract(body,'$.lab')=?", (mid, step["lab"])).fetchone():
                raise PackageError(f"The lab {step['lab']} was made before, but it is not in the ledger {package.state_of(step['team'])}.")
            return start_team(con, mid, step, may)
        if seen["state"] == "ready":
            return finish_turn(con, mid, step, seen, others + seen["spent"])
        if seen["state"] == "failed":
            raise PackageError(seen["why"])
    except PackageError as e:
        if con.in_transaction:
            con.execute("ROLLBACK")
        rid = asks("step_failed", f"Step {step['step']} of project {mid} ({step['team']} team) cannot go on. {e}", "How should it go on?",
                   choices(con, mid, step, {CHECK: "The program looks again. Choose this after you repaired the cause."}), "", "The program does not know the cause well enough to recommend one.")
        return f"{mid}: step {step['step']} cannot go on. Question {rid} waits for you" if rid else ""
    if abs((seen["limit"] or 0) - may) > 0.005:   # the owner gave a new limit
        p = package.team_command(step["team"], "lab-limit", step["lab"], "--usd", round(may, 4), "--by", f"project {mid}", "--writer", f"project {mid}")
        return f"{mid}: the {step['team']} team may now spend up to {may:.2f} USD" if p.returncode == 0 else f"{mid}: the new limit was not taken yet: {(p.stdout + p.stderr).strip()[-200:]}"
    return ""


def one_pass(con):
    """advance() for every open project. One pass at a time: a second one leaves at once with None."""
    with open(db.STATE / "project.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return None
        out = []
        for m in con.execute("SELECT id FROM projects WHERE kind=? AND status IN ('active','stopping') ORDER BY created", (NAME,)).fetchall():
            try:
                out.append(advance(con, m["id"]))
            except (OSError, sqlite3.Error, ValueError) as e:   # one broken project does not stop the others
                if con.in_transaction:
                    con.execute("ROLLBACK")
                db.event(con, "mission_error", m["id"], error=f"{type(e).__name__}: {e}"[:300])
                out.append(f"{m['id']}: this pass failed, the next one tries again ({type(e).__name__}: {e})")
        return [x for x in out if x]


def work(con):
    """Let the present teams work: their pilot, only for the lab and the jobs of the project. Returns the number of new runs."""
    n = 0
    for m in con.execute("SELECT id FROM projects WHERE kind=? AND status='active' ORDER BY created", (NAME,)).fetchall():
        step = bodies(con, m["id"], "mission_step")[-1]
        count = lambda: sum(r[0] for r in led.execute("SELECT COUNT(*) FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project WHERE p.lab=?", (step["lab"],)))
        while not runner.STOP.exists() and con.execute("SELECT status FROM projects WHERE id=?", (m["id"],)).fetchone()["status"] == "active":
            if look(step)["cards"]:
                package.team_command(step["team"], "tick")
            with snapshot(step["team"]) as led:
                before = count() if led else 0
                ready = [p["id"] for p in led.execute("SELECT id FROM projects WHERE lab=?", (step["lab"],)) if runner.runnable(led, p["id"])] if led else []
            for p in ready:
                package.team_command(step["team"], "pilot", "--project", p, "--writer", f"project {m['id']}", "--source", "factory-project run")
            with snapshot(step["team"]) as led:
                new_runs = (count() if led else 0) - before
            if new_runs <= 0:
                break
            n += new_runs
            print(f"{m['id']}: the {step['team']} team did {new_runs} runs", flush=True)
    return n


def run(con, working=False, push=False):
    """@relation(SF-PRJ-007, scope=function)"""
    seen = None
    while True:
        lines = one_pass(con)
        for x in lines or []:
            print(x, flush=True)
        if lines is None:
            print("another pass is running")
        if not working or runner.STOP.exists() or not (work(con) or lines) or lines == seen:   # the same lines again: nothing moves, the timer comes again
            break
        seen = lines or None
    if push:
        from . import supervisor
        supervisor.point_pushes(con, time.time(), command="factory-project")


# ---- for people ----

def status(con, only=None):
    for m in con.execute("SELECT * FROM projects WHERE kind=? AND (? IS NULL OR id=?) ORDER BY created", (NAME, only, only)).fetchall():
        said, steps = order(con, m["id"]), bodies(con, m["id"], "mission_step")
        seen = [look(s) for s in steps]
        print(f"{m['id']}: {m['title']}\n  {'finished' if m['status'] == 'reported' else m['status']}, {sum(x['spent'] for x in seen):.2f} of {said['limit']:g} USD spent (soft limit)")
        for s, x in zip(steps, seen):
            print(f"  {s['step']} {s['team']}" + (f", round {s['round']}" if s["round"] > 1 else "") + f": { {'ready': 'done', 'missing': 'starts next'}.get(x['state'], x['state']) }, {x['spent']:.2f} USD. " + (", ".join(f"{j['id']} {j['status']} at {j['stage']}" for j in x["jobs"]) or "no job yet"))
        for n, t in enumerate(said["teams"][steps[-1]["step"]:], steps[-1]["step"] + 1):
            print(f"  {n} {t}: later")
        for b in bodies(con, m["id"], "interaction_point"):
            if b.get("status") != "applied":
                print(f"  question {b['id']}: {b['question']} {b['options']}")


def questions(con):
    """The open questions of the projects and of all teams on this machine, each with its command.
    @relation(SF-PRJ-009, scope=function)"""
    from .supervisor import needs_owner
    ledgers = {db.STATE: ("factory-project", con)}
    for t in teams.startable():
        s = package.state_of(t)
        if s not in ledgers and (s / "ledger.sqlite").is_file():
            ledgers[s] = ({"research": "factory", "software": "factory-sw"}.get(t, f"FACTORY_PACK={t} FACTORY_STATE={s} factory"), package.reader(t))
    out = []
    for cmd, led in ledgers.values():
        for p in led.execute("SELECT id, status, stage FROM projects ORDER BY created").fetchall():
            for r, b in hips.open_points(led, p["id"]) if p["status"] not in ENDED else ():
                held = points._held(led, b)
                if needs_owner(led, r, b) and not (held and held["status"] not in ("hold", "quarantine")) and not (str(b.get("action") or "").startswith(points.STAGE_BOUND) and r["stage"] != p["stage"]):
                    out.append({"project": p["id"], "record": r["id"], "short": b.get("short") or b.get("question", ""), "options": b.get("options") or [], "command": f"{cmd} answer {r['id']} \"...\" --writer owner:cli"})
        if led is not con:
            led.close()
    return out
