"""Project lifecycle: approved cards become projects, exploratory projects move through their gates.

`tick` is safe to call from any worker at any time. Each decision and its change happen
under one write lock, so parallel workers never spawn or advance twice. The lab definition
(pack) says which cards are ready to spawn, the default tasks per stage and the active cap.
"""
import contextlib
import hashlib
import json
import shutil
import time
from pathlib import Path

from . import db, experts, gates, interviews, points

UNFINISHED = ("queued", "ready", "running", "hold", "quarantine")


def tick(con, pack):
    """@relation(SF-CORE-002, scope=function)"""
    from .runner import STOP
    if STOP.exists():
        return
    if hasattr(pack, "sweep"):   # pack housekeeping before spawn and advance (software pack: the HIP judge panel)
        try:
            pack.sweep(con)
        except Exception as e:
            if con.in_transaction:
                con.execute("ROLLBACK")
            db.event(con, "tick_error", None, error=f"sweep: {type(e).__name__}: {e}"[:300])
    for lab in con.execute("SELECT * FROM projects WHERE kind='lab' AND status='active'").fetchall():
        try:
            spawn_ready(con, pack, lab)
        except Exception as e:   # one broken lab does not stop the others
            db.event(con, "tick_error", lab["id"], error=f"{type(e).__name__}: {e}"[:300])
    for p in con.execute("SELECT * FROM projects WHERE kind='project' AND status='active' AND mode='exploratory'").fetchall():
        if gates.effective_mode(con, p["id"]) == "confirmatory":
            continue   # a card says confirmatory: the owner advances it (its owner gates need signatures)
        try:
            step(con, pack, p["id"])
        except Exception as e:
            db.event(con, "tick_error", p["id"], error=f"{type(e).__name__}: {e}"[:300])


def spawn_ready(con, pack, lab):
    for card, mode, reason, source in pack.spawn_candidates(con, lab):
        pid = project_id(lab, card)
        con.execute("BEGIN IMMEDIATE")
        there = (db.STATE / "projects" / pid).exists()   # then it is not of this spawn, and stays
        try:
            if con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
                con.execute("COMMIT")
                continue
            # every project that is not finished holds a slot, also paused, waiting and parked ones
            active = con.execute("SELECT COUNT(*) FROM projects WHERE lab=? AND kind='project' AND mode='exploratory' "
                                 "AND status NOT IN ('dropped','stopped','reported')", (lab["lab"],)).fetchone()[0]
            if mode == "exploratory" and active >= getattr(pack, "MAX_ACTIVE_PER_LAB", 1):
                if not con.execute("SELECT 1 FROM events WHERE project=? AND kind='spawn_deferred_cap' AND body LIKE ?",
                                   (lab["id"], f'%"card": "{card}"%')).fetchone():
                    db.event(con, "spawn_deferred_cap", lab["id"], card=card, active=active, shortlist_record=source)
                con.execute("COMMIT")
                continue
            spawn(con, pack, lab, card, mode, reason, source=source)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            if not there:
                shutil.rmtree(db.STATE / "projects" / pid, ignore_errors=True)
            raise


def project_id(lab, card):
    return f"{lab['lab']}-{card.lower()}"


def in_place(part, repo):
    """The last step of a new lab. A command that was killed before it is finished by the next one."""
    if part.exists() and not repo.exists():
        with contextlib.suppress(FileNotFoundError):   # another command did it at the same moment
            part.rename(repo)


def make_lab(con, pack, lab_id, title, charter, level, writer, package=None, limit=None):
    """A lab with its charter, judge level and first tasks, and with the package and the money limit of a handover: all of it in one
    transaction, or nothing. Returns (folder, "applied" or "already"). The same call again changes nothing, so a caller that was
    killed simply calls again. A lab of this name with another title, charter or package is refused with a ValueError.
    The folder is made under a name that only this function uses and gets its own name last, so no other folder is ever removed.
    @relation(SF-PRJ-002, scope=function)"""
    from . import hips, runner
    from ..cli import new_repo
    repo, stage = db.STATE / "projects" / lab_id, getattr(pack, "LAB_STAGE", "0-question")
    part, key = repo.with_name(f".{lab_id}.partial"), lab_id.split("-")[0]
    order = hashlib.sha256(json.dumps([title, charter, package], sort_keys=True).encode()).hexdigest()
    con.execute("BEGIN IMMEDIATE")
    try:
        if con.execute("SELECT 1 FROM projects WHERE id=?", (lab_id,)).fetchone():
            made = con.execute("SELECT body FROM events WHERE project=? AND kind='project_created' ORDER BY id LIMIT 1", (lab_id,)).fetchone()
            first = json.loads(made["body"]).get("order") if made else None
            if first != order:
                raise ValueError(f"project {lab_id} exists, and it was not made with this title, charter and package" if first else
                                 f"project {lab_id} exists. An older version made it, so its charter cannot be compared. Nothing was changed")
            con.execute("COMMIT")
            in_place(part, repo)
            return repo, "already"
        if repo.exists():
            raise ValueError(f"the folder {repo} exists, but the ledger does not know it. Look at it and move it away")
        if (limit or runner.lab_limit(con, key)) and con.execute("SELECT 1 FROM projects WHERE lab=?", (key,)).fetchone():
            raise ValueError(f"the name {lab_id} shares its first part, '{key}', with other work, and a money limit counts all of it. Choose another name")
        if part.exists():
            shutil.rmtree(part)
        new_repo(part, name=lab_id)
        now = time.time()
        con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES(?,?,?,?,?,?,?,?,?)",
                    (lab_id, pack.NAME, key, title, stage, "exploratory", str(repo), "lab", now))
        for kind, body in [("charter", {"text": charter}), *([("package", package)] if package else []), *([("lab_limit", limit)] if limit else [])]:
            con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                        (lab_id, kind, stage, json.dumps(body), "cli", now))
        db.event(con, "project_created", lab_id, stage=stage, order=order)
        hips.set_policy(con, lab_id, level, writer, "factory lab")
        if hasattr(pack, "on_lab_created"):
            pack.on_lab_created(con, lab_id)
        con.execute("COMMIT")
    except BaseException:   # also a SystemExit of set_policy
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    in_place(part, repo)
    return repo, "applied"


def spawn(con, pack, lab, card, mode, reason, writer="runner", source=None):
    """Make a project from a lab card: own repo with the card file, charter from the lab plus the card,
    the card record linked to its source, the first stage plan queued. Caller holds the write lock."""
    from ..cli import new_repo
    src = pack.card_record(con, lab["id"], card)
    if not src:
        raise ValueError(f"no runner card record {card} in {lab['id']}")
    pid = project_id(lab, card)
    repo = db.STATE / "projects" / pid
    if con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone() or repo.exists():
        raise ValueError(f"project {pid} or its repo already exists")
    card_file = Path(lab["repo"]) / "cards" / f"{card}.md"
    new_repo(repo, {f"cards/{card}.md": str(card_file)} if card_file.exists() else None)
    now = time.time()
    body = json.loads(src["body"])
    first = getattr(pack, "FIRST_STAGE", "0-question")
    con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, card, created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (pid, lab["pack"], lab["lab"], f"{card}: {body.get('question') or body.get('title', '')}"[:90], first, mode, str(repo),
                 "project", card, now))
    lab_charter = con.execute("SELECT body FROM records WHERE project=? AND kind='charter' ORDER BY id DESC LIMIT 1", (lab["id"],)).fetchone()
    charter = (json.loads(lab_charter["body"])["text"] if lab_charter else "") + f"\n\n## Project card {card}\n" + json.dumps(body, indent=2)
    conds = pack.carried_conditions(con, lab, card) if hasattr(pack, "carried_conditions") else []
    if conds:   # design questions the stage 0 review left for later: the stage 3 critic must see them closed
        charter += "\n\n## Conditions carried from the lab (the analysis plan must close each)\n" + "\n".join(f"- {c}" for c in conds)
    con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                (pid, "charter", first, json.dumps({"text": charter, "from_lab": lab["id"], "card": card}), "runner", now))
    cur = con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                      (pid, "card", first, src["body"], src["run"], "runner", now))
    con.execute("INSERT INTO edges(src, dst, kind) VALUES(?,?,?)", (src["id"], cur.lastrowid, "spawned_from"))
    db.event(con, "spawned", pid, lab=lab["id"], card=card, mode=mode, reason=reason, source_record=src["id"], writer=writer,
             shortlist_record=source, card_file_missing=not card_file.exists())
    if experts.of(pack) and mode != "confirmatory":   # a signed study takes no advice while it runs
        interviews.switch_on(con, pid, "runner")
    if hasattr(pack, "on_spawn"):   # a confirmatory project lists the lab's reads on its data (stage 0 checkpoint)
        pack.on_spawn(con, lab, pid, card, mode)
    queue_plan(con, pack, pid, first, mode, now + 0.001)
    return pid


def queue_plan(con, pack, pid, stage, mode, created=None):
    if hasattr(pack, "stage_plan_for"):   # a pack may plan from the ledger (and queue the tasks itself: None)
        plan = pack.stage_plan_for(con, pid, stage, mode)
        if plan is None:
            return []
    else:
        plan = pack.stage_plan(stage, mode)
    for i, t in enumerate(plan):
        inp = pack.stage_input(stage, t) if hasattr(pack, "stage_input") else {}
        con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                    (pid, t, stage, json.dumps(inp), f"stage plan {stage}", (created or time.time()) + i * 0.0001))
    if not plan:
        db.event(con, "stage_without_plan", pid, stage=stage)
    return plan


def signature_asked(con, pid, gate):
    """The gate waits for the owner's signature and the page asks for it (dashboard.owner_points shows it while no other point is open)."""
    return any("owner verdict" in m for m in gate["missing"]) and not con.execute(
        "SELECT 1 FROM records WHERE project=? AND kind='interaction_point' AND COALESCE(json_extract(body, '$.status'), '')!='applied' "
        "AND COALESCE(json_extract(body, '$.action'), '') NOT LIKE 'interview:%'", (pid,)).fetchone()   # an interview waits beside it


def step(con, pack, pid):
    """Advance an exploratory project whose stage work is finished and whose gate is open."""
    con.execute("BEGIN IMMEDIATE")
    try:
        p = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        busy = con.execute(f"SELECT 1 FROM tasks WHERE project=? AND status IN ({','.join('?' * len(UNFINISHED))})",
                           (pid, *UNFINISHED)).fetchone()
        if p["status"] != "active" or (hasattr(pack, "step") and pack.step(con, p)) or busy:   # a team may take the steps itself
            con.execute("COMMIT")
            return
        if experts.waiting(con, pack, p):   # an expert's cards started a round, or they wait for an answer of the owner
            con.execute("COMMIT")
            return
        g = gates.gate_status(con, pack, pid)
        if g["ok"]:
            con.execute("UPDATE projects SET stage=? WHERE id=?", (g["next"], pid))
            if g["next"] == "reported":
                con.execute("UPDATE projects SET status='reported' WHERE id=?", (pid,))
                if hasattr(pack, "on_reported"):
                    pack.on_reported(con, p)
            db.event(con, "advanced", pid, frm=g["stage"], to=g["next"], by="lifecycle")
            if g["next"] != "reported":
                queue_plan(con, pack, pid, g["next"], gates.effective_mode(con, pid))
        elif not points.deciding(con, pack, pid) and not signature_asked(con, pid, g):
            # Nothing queued, the gate is closed and no open question decides how it goes on: ask, whatever was asked before. A study
            # never stands still in silence, and it never has a second question that would buy the same round again.
            # Asked again at the same stage: the first answer did not open the gate, so now only the owner decides, never the judge panel.
            again = con.execute("SELECT 1 FROM events WHERE project=? AND kind='idle' AND body LIKE ? AND created>=?",
                                (pid, f'%"stage": "{p["stage"]}"%', gates.stage_entered(con, pid, p["stage"]))).fetchone()
            db.event(con, "idle", pid, stage=p["stage"], missing=g["missing"])
            if pack.stage_plan(p["stage"], p["mode"]):
                more, does, why = (("queue a lab head round", "The lab head looks at what the gate still needs and plans the next tasks.",
                                    "one planning round is the cheapest way to find out whether it can be reached.") if "lab_head" in pack.TASK_TYPES else
                                   ("queue the work of this stage again", "The workers of this stage work once more.", "one more round may reach it."))
                points.add(con, pid, p["stage"], {
                    "type": "decision", "blocking": False, "raised_by": "runner", "action": f"idle:{p['stage']}", **({"owner_only": True} if again else {}),
                    "short": f"{p['title']}: no work planned at {p['stage']}", "default": more,
                    **points.memo(f"The gate is closed ({'; '.join(g['missing'])}) and no task is queued.",
                                  f"{more.capitalize()}, or stop the project?", f"All of project {pid}: it has no work left to do.",
                                  {more: does,
                                   "stop the project": "The project ends here. All records stay and its place in the lab is free."},
                                  more, f"What the gate still needs is known (see above), and {why}", "The project stands still. This question stays open.")})
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
