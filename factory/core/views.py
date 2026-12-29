"""Read-only views for the control plane: `factory view overview|points|project <id> --json`.

The control plane reads plain tables itself and takes computed data (gates, states, owner points,
pack sections) from here. CONTRACT changes when a field changes its meaning. Nothing here writes:
the caller passes a read-only connection.
"""
import hashlib
import json

from . import dashboard, db, gates, hips
from .points import FIELDS
from .runner import spent_today

CONTRACT = 1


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
            "last_verdict": (verdict or {}).get("verdict"), "details": details}


def overview(con, pack):
    tasks = [dict(t) for t in con.execute("SELECT id, project, type, stage, status FROM tasks")]
    projects = [_project(con, pack, p, tasks) for p in con.execute("SELECT * FROM projects ORDER BY created")]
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
                    "sign_command": x.get("command") if x["kind"] == "checkpoint" else None})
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
    return {"contract": CONTRACT, "project": _project(con, pack, p, tasks), "gate": gates.gate_status(con, pack, pid),
            "tasks": tasks, "runs": runs, "records": recs}


def build(con, pack, what, pid=None):
    if what == "overview":
        return overview(con, pack)
    if what == "points":
        return points(con, pack)
    return project(con, pack, pid)
