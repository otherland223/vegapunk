"""Read-only views for the control plane: `factory view overview|points|project <id> --json`.

The ledger of the projects with several teams (core/missions.py) has no stages and no gates. Each of its projects carries `plan`
instead: the goal, the limit, each turn of a team with its state and its cost, the locked packages, and all open questions.

The control plane reads plain tables itself and takes computed data (gates, states, owner points,
pack sections) from here. CONTRACT changes when a field changes its meaning. Nothing here writes:
the caller passes a read-only connection.
"""
import hashlib
import json
import time

from . import dashboard, db, gates, hips, interviews
from .points import FIELDS
from .runner import spent_today

CONTRACT = 1


def _plan(con, mid, asked):
    """What a project of several teams looks like now. Its jobs are read from the ledgers of their teams."""
    from . import missions as M
    said, steps, turns = M.order(con, mid), M.bodies(con, mid, "mission_step"), []
    for s in steps:
        x = {k: s[k] for k in ("id", "step", "round", "team", "lab")}
        try:   # a team that was removed, or a ledger that cannot be read, hides only its own turn
            seen = M.turn(con, mid, s)
            with M.snapshot(s["team"]) as led:
                blind = led.execute("SELECT COUNT(*) FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project WHERE p.lab=? AND u.cost_usd IS NULL "
                                    "AND COALESCE(u.outcome, '')!='skipped'", (s["lab"],)).fetchone()[0] if led else 0
            x.update(state=seen["state"], why=seen.get("why", ""), spent=round(seen["spent"], 4), estimated=blind, study=seen.get("study"),
                     jobs=[{k: j[k] for k in ("id", "status", "stage")} for j in seen["jobs"]])
        except Exception as e:
            x.update(state="unknown", why=f"The work of this team cannot be read ({type(e).__name__}: {e})"[:300], spent=None, estimated=0, study=None, jobs=[])
        turns.append(x)
    ids = {mid, *(s["lab"] for s in steps), *(j["id"] for t in turns for j in t["jobs"])}
    return {"goal": said["goal"], "teams": said["teams"], "limit": said["limit"], "spent": round(sum(t["spent"] or 0 for t in turns), 4), "steps": turns,
            "packages": M.bodies(con, mid, "package"), "questions": [q for q in asked if q["project"] in ids]}


def _projects_with_plans(con, only=None):
    from . import missions as M
    rows = con.execute("SELECT * FROM projects WHERE kind=? AND (? IS NULL OR id=?) ORDER BY created", (M.NAME, only, only)).fetchall()
    try:
        asked = M.questions(con) if rows else []
    except Exception:   # the questions of one broken ledger must not break the view: the plan still shows its turns
        asked = []
    return [{"id": p["id"], "kind": p["kind"], "lab": None, "title": p["title"], "mode": p["mode"], "stage": p["stage"], "stage_label": p["stage"], "status": p["status"], "card": None,
             "state_class": "ok", "state_text": "", "gate": {"ok": True, "next": None, "missing": []}, "last_verdict": None, "details": [], "plan": _plan(con, p["id"], asked)} for p in rows]


def _project(con, pack, p, tasks):
    cls, text, g, verdict = dashboard.project_state(con, pack, p, tasks)
    try:
        details = [{"summary": s, "html": h} for s, h in (pack.detail_sections(con, p) if hasattr(pack, "detail_sections") else [])]
    except Exception as e:   # a pack hook must never break the view
        details = [{"summary": "detail error", "html": f"{type(e).__name__}"}]
    labels = getattr(pack, "STAGE_LABELS", [])
    head = str(p["stage"]).split("-")[0]
    label = labels[int(head)] if head.isdigit() and int(head) < len(labels) else p["stage"]
    return {"id": p["id"], "kind": p["kind"] or "project", "lab": p["lab"], "title": p["title"], "mode": p["mode"],
            "stage": p["stage"], "stage_label": label, "status": p["status"], "card": p["card"],
            "state_class": cls, "state_text": text, "gate": {"ok": g["ok"], "next": g.get("next"), "missing": g["missing"]},
            "last_verdict": (verdict or {}).get("verdict"), "details": details, "progress": progress(con, pack, p)}


def progress(con, pack, p):
    """What the team says about the parts of this project (its hook `progress`), or None. An error in it never breaks a page."""
    try:
        return pack.progress(con, p) if hasattr(pack, "progress") else None
    except Exception as e:
        return {"line": f"The state of the parts cannot be read ({type(e).__name__}: {e})"[:300]}


def _several(pack):
    return getattr(pack, "NAME", "") == "mission"


def overview(con, pack):
    tasks = [dict(t) for t in con.execute("SELECT id, project, type, stage, status FROM tasks")]
    projects = _projects_with_plans(con) if _several(pack) else [_project(con, pack, p, tasks) for p in con.execute("SELECT * FROM projects ORDER BY created")]
    running = [dict(r) for r in con.execute(
        "SELECT t.id AS task, t.project, t.type, u.id AS run, u.role, u.started FROM tasks t JOIN runs u ON u.task=t.id "
        "WHERE t.status='running' AND u.ended IS NULL")]
    stages = {m: list(pack.stages(m)) for m in ("exploratory", "confirmatory")} if hasattr(pack, "stages") else {}
    return {"contract": CONTRACT, "pack": getattr(pack, "NAME", ""), "terms": {"stage_labels": getattr(pack, "STAGE_LABELS", []),
            "banner": getattr(pack, "BANNER", "")}, "stages": stages, "projects": projects, "running": running,
            "spend_today_usd": round(spent_today(con), 4)}


def _level(con, pack, project, body):
    """The level of a question and who may answer it. judge_level: None for a team without AI judges.
    @relation(SF-HIP-010, scope=function)
    """
    b = json.loads(body) if body else None
    if not b:   # a signature: it has no level and is always the owner's
        return {}
    return {"importance": hips.importance(b), "owner_only": hips.owner_only(b), "class_floor": hips.CLASS_FLOOR.get(b.get("class") or b.get("type") or "", 1),
            "judge_level": hips.judge_level(con, project) if hasattr(pack, "sweep") else None}


def _shown(iv):
    """An interview for the page: everything but the hash of its link."""
    return {**{k: v for k, v in iv.items() if k != "link_sha"}, "has_link": bool(iv["link_sha"] and iv["link_until"] > time.time())}   # `end_note` is for the owner, and this view is his


def _talk(con, body):
    b = json.loads(body) if body else {}
    iv = interviews.get(con, b.get("interview")) if interviews.is_point(b) else None
    return {"interview": _shown(iv)} if iv else {}


def points(con, pack):
    out = []
    for x in dashboard.owner_points(con, pack):
        body = None
        if x.get("record"):
            r = con.execute("SELECT body FROM records WHERE id=?", (x["record"],)).fetchone()
            body = r["body"] if r else None
        out.append({"id": x["id"], "record": x.get("record"), "project": x["project"], "title": x["title"], "kind": x["kind"],
                    "short": x["short"], "question": x["full"], "options": x.get("options") or [], "default": x.get("default", ""),
                    **_level(con, pack, x["project"], body),
                    **{k: x[k] for k in FIELDS if k in x},   # since 2026-12-28, missing on older points
                    "body_sha": hashlib.sha256(body.encode()).hexdigest() if body else None,
                    "sign_command": x.get("command") if x["kind"] == "checkpoint" else None,
                    **_talk(con, body)})   # since 2026-12-30, only on the question of an interview
    return {"contract": CONTRACT, "points": out}


def project(con, pack, pid):
    p = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        return {"contract": CONTRACT, "error": f"no project {pid}"}
    tasks = [dict(t) for t in con.execute("SELECT id, project, type, stage, status, created_by, depends_on, note FROM tasks WHERE project=? ORDER BY id", (pid,))]
    runs = [dict(r) for r in con.execute(
        f"SELECT u.id, u.task, u.role, u.started, u.ended, {db.outcome_sql()} AS outcome, u.failure_class, u.reason, u.cost_usd, u.turns, u.model, u.merged "
        "FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started", (pid,))]
    recs = [{"id": r["id"], "kind": r["kind"], "stage": r["stage"], "run": r["run"], "writer": r["writer"], "created": r["created"]}
            for r in con.execute("SELECT id, kind, stage, run, writer, created FROM records WHERE project=? ORDER BY id", (pid,))]
    mine = _projects_with_plans(con, pid)[0] if _several(pack) else _project(con, pack, p, tasks)
    return {"contract": CONTRACT, "project": mine, "gate": {"stage": p["stage"], **mine["gate"]} if _several(pack) else gates.gate_status(con, pack, pid),
            "tasks": tasks, "runs": runs, "records": recs,
            "interviews": [_shown(iv) for iv in interviews.listed(con, pid)], "cards": interviews.cards(con, pid, all=True), "interviews_on": interviews.is_on(con, pid)}


def build(con, pack, what, pid=None):
    if what == "overview":
        return overview(con, pack)
    if what == "points":
        return points(con, pack)
    return project(con, pack, pid)
