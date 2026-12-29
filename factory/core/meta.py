"""Learning loop, proposals only: events queue a meta-audit task in the factory's meta project.

The meta auditor reads the event's scope (built by the runner) and writes a proposal file.
Nothing it writes changes an agent definition, a gate or a threshold: the owner decides.
"""
import json
import time

from . import db

META = "meta"
TRIGGERS = ("revise_loop", "task_hold", "owner_correction", "audit_finding", "reversal")


def ensure_project(con):
    if con.execute("SELECT 1 FROM projects WHERE id=?", (META,)).fetchone():
        return
    from ..cli import new_repo
    repo = db.STATE / "projects" / META
    if not (repo / ".git").exists():   # a repo left by a rolled-back write is reused
        new_repo(repo)
    con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES(?,?,?,?,?,?,?,?,?)",
                (META, "research", None, "Vegapunk meta-audits (proposals only)", "audit", "exploratory", str(repo), "meta", time.time()))
    db.event(con, "project_created", META, stage="audit")


def trigger(con, kind, project, stage, run=None, **scope):
    """Queue one meta-audit for an event, unless one for the same event and scope is still waiting."""
    assert kind in TRIGGERS, kind
    from .. import cli
    if "meta_audit" not in cli.PACK.TASK_TYPES:   # a pack without an auditor role (software pack, iteration 1)
        return None
    ensure_project(con)
    inp = {"event": kind, "project": project, "stage": stage, "run": run, **scope}
    key = json.dumps([kind, project, stage], sort_keys=True)
    for t in con.execute("SELECT input FROM tasks WHERE project=? AND type='meta_audit' AND status IN ('queued','ready','running','hold','quarantine')", (META,)):
        i = json.loads(t["input"])
        if json.dumps([i.get("event"), i.get("project"), i.get("stage")], sort_keys=True) == key:
            return None
    cur = con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                      (META, "meta_audit", "audit", json.dumps(inp), f"trigger {kind}", time.time()))
    db.event(con, "meta_trigger", project, trigger=kind, stage=stage, task=cur.lastrowid)
    return cur.lastrowid
