"""factory CLI: init, lab, adopt, enqueue, work, status, advance, sign, digest, stop, resume."""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from .core import db, gates, runner
from .packs.research import pack as research

PACKS = {"research": research}


def new_repo(path: Path, files=None):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    for k, v in [("user.name", "Owner"), ("user.email", "owner@example.org")]:
        subprocess.run(["git", "-C", str(path), "config", k, v], check=True)
    (path / "README.md").write_text(f"Factory project repo: {path.name}\n")
    for rel, src in (files or {}).items():
        dst = path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "-q", "-m", "init"], check=True)


def cmd_project(con, pid, title, lab, stage, mode, charter=None, files=None):
    repo = db.STATE / "projects" / pid
    if con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
        raise SystemExit(f"project {pid} exists")
    new_repo(repo, files)
    con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, created) VALUES(?,?,?,?,?,?,?,?)",
                (pid, "research", lab, title, stage, mode, str(repo), time.time()))
    if charter:
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                    (pid, "charter", stage, json.dumps({"text": charter}), "cli", time.time()))
    db.event(con, "project_created", pid, stage=stage)
    return repo


def main(argv=None):
    """Command line entry. Called with an argv (tests, scripts) it returns the exit code instead of exiting."""
    if argv is None:
        return _main(None)
    try:
        return _main(argv) or 0
    except SystemExit as e:
        if isinstance(e.code, int):
            return e.code
        raise


def _main(argv=None):
    ap = WebParser(prog="factory")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=WebParser)
    a = sub.add_parser("lab"); a.add_argument("id"); a.add_argument("--title", required=True); a.add_argument("--charter-file", required=True)
    a = sub.add_parser("adopt"); a.add_argument("id"); a.add_argument("--title", required=True); a.add_argument("--stage", required=True); a.add_argument("--file", action="append", default=[], help="rel=path")
    a = sub.add_parser("enqueue"); a.add_argument("project"); a.add_argument("type"); a.add_argument("--input", default="{}"); a.add_argument("--after", default="", help="comma-separated task ids that must be done first")
    a = sub.add_parser("decide"); a.add_argument("--project"); a.add_argument("--text", required=True); a.add_argument("--scope", default=""); a.add_argument("--task", type=int); a.add_argument("--record", type=int); a.add_argument("--run"); a.add_argument("--source", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("answer"); a.add_argument("record", type=int); a.add_argument("choice"); a.add_argument("--note", default=""); a.add_argument("--source", default="factory answer"); a.add_argument("--writer", required=True); a.add_argument("--expect-body-sha"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("task"); a.add_argument("id", type=int); a.add_argument("action", choices=["requeue", "cancel", "finish"]); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True); a.add_argument("--source", default="factory task"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("project"); a.add_argument("id"); a.add_argument("action", choices=["pause", "resume"]); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True); a.add_argument("--source", default="factory project"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("remark"); a.add_argument("action", choices=["add", "list", "resolve"]); a.add_argument("id", nargs="?", type=int)
    a.add_argument("--page", default=""); a.add_argument("--anchor", default=""); a.add_argument("--quote", default=""); a.add_argument("--body", default=""); a.add_argument("--reply", default="")
    a.add_argument("--writer", default=""); a.add_argument("--source", default="factory remark"); a.add_argument("--open", action="store_true"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("view"); a.add_argument("what", choices=["overview", "points", "project"]); a.add_argument("id", nargs="?"); a.add_argument("--json", action="store_true")
    sub.add_parser("audit")
    a = sub.add_parser("freeze"); a.add_argument("project"); a.add_argument("path"); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("work"); a.add_argument("--max", type=int, default=1); a.add_argument("--project"); a.add_argument("--wait", action="store_true")
    a = sub.add_parser("work-parallel"); a.add_argument("--max", type=int, default=50)
    a = sub.add_parser("pilot"); a.add_argument("--max", type=int, default=50); a.add_argument("--writer", default=""); a.add_argument("--source", default="factory pilot"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("trace"); a.add_argument("project")
    sub.add_parser("status")
    a = sub.add_parser("gate"); a.add_argument("project")
    a = sub.add_parser("advance"); a.add_argument("project")
    a = sub.add_parser("sign"); a.add_argument("project"); a.add_argument("stage"); a.add_argument("item"); a.add_argument("verdict", choices=["approve", "reject", "veto", "correct"]); a.add_argument("--note", default="")
    sub.add_parser("digest")
    a = sub.add_parser("dashboard"); a.add_argument("--out", required=True); a.add_argument("--spec", default="./"); a.add_argument("--interactive", action="store_true")
    a = sub.add_parser("points"); a.add_argument("--out", required=True)
    for name in ("stop", "resume"):
        a = sub.add_parser(name); a.add_argument("--reason", default="none given"); a.add_argument("--writer", default=""); a.add_argument("--source", default=f"factory {name}"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    sub.add_parser("reap")
    a = sub.add_parser("backup"); a.add_argument("--out", required=True)
    a = sub.add_parser("spawn"); a.add_argument("lab"); a.add_argument("card"); a.add_argument("--mode", default="exploratory", choices=["exploratory", "confirmatory"]); a.add_argument("--writer", required=True); a.add_argument("--reason", required=True)
    sub.add_parser("tick")
    a = sub.add_parser("reproduce"); a.add_argument("project")
    sub.add_parser("env")
    a = sub.add_parser("restore"); a.add_argument("src")
    args = ap.parse_args(argv)
    if from_web():
        why = web_refusal(args)
        if why:
            out(args, {"status": "refused", "why": why})
        args.writer, args.source = "owner:web", "control-plane"   # attribution is forced, whatever the arguments say
    if args.cmd == "stop":   # the STOP file first: stopping must work while the ledger is busy
        runner.STOP.write_text("stop\n")
    if args.cmd == "view":
        from .core import views
        con = db.connect(readonly=True)
        print(json.dumps(views.build(con, research, args.what, args.id), indent=None if args.json else 2))
        return
    con = db.connect()
    try:
        return dispatch(con, args)
    except sqlite3.OperationalError as e:
        if "locked" in str(e) or "busy" in str(e):
            out(args, {"status": "busy", "why": str(e)})
        raise


# The only commands the control plane may run (D-019). Everything else is refused under FACTORY_CHANNEL=web.
WEB_ALLOWED = {"answer", "task", "project", "stop", "resume", "pilot", "remark", "view"}
WEB_WRITES = {"answer", "task", "project", "stop", "resume", "pilot", "remark"}


def web_refusal(args):
    if args.cmd not in WEB_ALLOWED:
        return f"`factory {args.cmd}` is not allowed from the control plane"
    if args.cmd == "task" and args.action not in ("requeue", "cancel"):
        return f"`factory task {args.action}` is a terminal-only action"
    if args.cmd == "remark" and args.action == "resolve":
        return "remarks are resolved from the terminal"
    if args.cmd in WEB_WRITES and not (args.cmd == "remark" and args.action == "list") and not getattr(args, "request", None):
        return "a write from the control plane needs --request"
    return ""


class WebParser(argparse.ArgumentParser):
    """Under the web channel a usage error is a JSON refusal with exit 4, so it never looks like 'already' (2)."""

    def error(self, message):
        if from_web():
            print(json.dumps({"status": "refused", "why": f"usage: {message}"}))
            raise SystemExit(4)
        super().error(message)
EXIT = {"applied": 0, "already": 2, "conflict": 3, "refused": 4, "busy": 75}


def from_web():
    return os.environ.get("FACTORY_CHANNEL") == "web"


def out(args, res):
    """Print one result and exit with its code (applied 0, already 2, conflict 3, refused 4, busy 75)."""
    if getattr(args, "json", False):
        print(json.dumps(res))
    else:
        print(res.get("status"), {k: v for k, v in res.items() if k != "status"})
    raise SystemExit(EXIT.get(res.get("status"), 1))


def writer_of(args):
    from .core import owner_actions
    return getattr(args, "writer", "") or owner_actions.default_writer()


def dispatch(con, args):
    if args.cmd == "lab":
        repo = cmd_project(con, args.id, args.title, args.id.split("-")[0], "0-question", "exploratory",
                           Path(args.charter_file).read_text())
        con.execute("UPDATE projects SET kind='lab' WHERE id=?", (args.id,))
        print(repo)
    elif args.cmd == "adopt":
        files = dict(f.split("=", 1) for f in args.file)
        print(cmd_project(con, args.id, args.title, None, args.stage, "confirmatory", None, files))
        db.event(con, "adopted", args.id, stage=args.stage, files=list(files))
    elif args.cmd == "enqueue":
        p = con.execute("SELECT stage FROM projects WHERE id=?", (args.project,)).fetchone()
        deps = [int(x) for x in args.after.split(",") if x.strip()]
        con.execute("INSERT INTO tasks(project, type, stage, input, depends_on, created_by, created) VALUES(?,?,?,?,?,?,?)",
                    (args.project, args.type, p["stage"], args.input, json.dumps(deps) if deps else None, "cli", time.time()))
        print("queued", con.execute("SELECT last_insert_rowid()").fetchone()[0])
    elif args.cmd == "decide":
        con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, task, record, run, source, created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (args.project, args.text, args.scope, "", args.writer, args.task, args.record, args.run, args.source, time.time()))
        print("decision", con.execute("SELECT last_insert_rowid()").fetchone()[0])
    elif args.cmd == "answer":
        from .core import owner_actions
        out(args, owner_actions.answer(con, research, args.record, args.choice, args.writer, args.source, args.note,
                                       args.request, args.expect_body_sha))
    elif args.cmd == "task":
        from .core import owner_actions
        out(args, owner_actions.task(con, args.id, args.action, args.reason, args.writer, args.source, args.request))
    elif args.cmd == "project":
        from .core import owner_actions
        out(args, owner_actions.project_status(con, args.id, args.action, args.reason, args.writer, args.source, args.request))
    elif args.cmd == "remark":
        from .core import owner_actions
        if args.action == "add":
            if not (args.page and args.body):
                out(args, {"status": "refused", "why": "a remark needs --page and --body"})
            out(args, owner_actions.remark_add(con, args.page, args.anchor, args.quote, args.body, writer_of(args), args.request))
        elif args.action == "resolve":
            out(args, owner_actions.remark_resolve(con, args.id, args.reply, writer_of(args), args.request))
        rows = [dict(r) for r in con.execute("SELECT * FROM remarks WHERE (? = 0 OR status='open') AND (? = '' OR page=?) ORDER BY id",
                                             (int(args.open), args.page, args.page))]
        print(json.dumps(rows) if args.json else "\n".join(f"{r['id']} [{r['status']}] {r['page']} {r['anchor']}: {r['body'][:100]}" for r in rows))
    elif args.cmd == "audit":
        from .core import audit, meta
        print(audit.text(con))
        by_kind = {}
        for kind, msg in audit.run(con)[0]:
            by_kind.setdefault(kind, []).append(msg)
        import hashlib
        for kind, msgs in by_kind.items():   # one meta-audit per finding kind, only when its findings changed
            h = hashlib.sha256(json.dumps(sorted(msgs)).encode()).hexdigest()[:16]
            seen = con.execute("SELECT 1 FROM tasks WHERE project='meta' AND type='meta_audit' AND input LIKE ? AND input LIKE ?",
                               (f'%"stage": "{kind}"%', f'%"findings_sha": "{h}"%')).fetchone()
            if not seen:
                meta.trigger(con, "audit_finding", None, kind, findings=msgs[:20], findings_sha=h)
    elif args.cmd == "freeze":
        from .core.runner import sha_file
        repo = Path(con.execute("SELECT repo FROM projects WHERE id=?", (args.project,)).fetchone()["repo"])
        con.execute("INSERT OR REPLACE INTO frozen(project, path, sha256, reason, writer, created) VALUES(?,?,?,?,?,?)",
                    (args.project, args.path, sha_file(repo / args.path), args.reason, args.writer, time.time()))
        print("frozen", args.path)
    elif args.cmd == "work":
        for r in runner.work(con, research, args.max, args.project, args.wait):
            row = con.execute("SELECT outcome, failure_class, reason, cost_usd, turns FROM runs WHERE id=?", (r,)).fetchone()
            print(r, dict(row) if row else None)
    elif args.cmd == "pilot":
        import fcntl
        from .core import owner_actions
        lock = open(db.STATE / "pilot.lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            out(args, {"status": "refused", "why": "a pilot is already running"})
        res = owner_actions.pilot_started(con, writer_of(args), args.source, args.request, os.getpid())
        if res["status"] == "already":
            out(args, res)
        os.environ.pop("FACTORY_CHANNEL", None)   # the workers are the factory, not the web: they may run `work`
        print(json.dumps(res), flush=True)
        from .core import analysis
        analysis.ensure_env(research.ANALYSIS_LOCK)   # the pinned environment exists before the first task is leased
        # keep one worker per project running while any work is queued (the lab head keeps adding rounds)
        while True:   # stop when a round starts no run (all waiting work is blocked or held)
            if not runner.work_parallel(research, args.max):
                break
    elif args.cmd == "work-parallel":
        print(runner.work_parallel(research, args.max), "runs started")
    elif args.cmd == "trace":
        from .core import trace
        print(trace.text(con, args.project))
    elif args.cmd == "status":
        for p in con.execute("SELECT * FROM projects"):
            print(dict(p))
        for t in con.execute("SELECT id, project, type, stage, status, check_retries, budget_retries, note FROM tasks ORDER BY id"):
            print(" ", dict(t))
    elif args.cmd == "gate":
        print(json.dumps(gates.gate_status(con, research, args.project), indent=2))
    elif args.cmd == "advance":
        print(json.dumps(gates.advance(con, research, args.project), indent=2))
    elif args.cmd == "sign":
        gates.sign(con, args.project, args.stage, args.item, args.verdict, args.note)
    elif args.cmd == "digest":
        from .core import digest
        print(digest.write(con, research))
    elif args.cmd == "dashboard":
        from .core import dashboard
        Path(args.out).write_text(dashboard.build(con, research, args.spec, args.interactive))
        print(args.out)
    elif args.cmd == "points":
        from .core import dashboard
        Path(args.out).write_text(json.dumps(dashboard.owner_points(con, research), indent=2))
        print(args.out)
    elif args.cmd == "stop":
        from .core import owner_actions
        out(args, owner_actions.stop(con, runner.STOP, args.reason, writer_of(args), args.source, args.request))
    elif args.cmd == "resume":
        from .core import owner_actions
        out(args, owner_actions.resume(con, runner.STOP, args.reason, writer_of(args), args.source, args.request))
    elif args.cmd == "reap":
        runner.reap(con); print("reaped")
    elif args.cmd == "spawn":
        from .core import lifecycle
        lab = con.execute("SELECT * FROM projects WHERE id=? AND kind='lab'", (args.lab,)).fetchone()
        if not lab:
            raise SystemExit("no such lab")
        if args.mode == "confirmatory" and (gates.in_agent() or os.environ.get("CLAUDECODE")):
            raise SystemExit("a confirmatory project starts only from the owner's pick or the owner's own shell")
        con.execute("BEGIN IMMEDIATE")
        try:
            pid = lifecycle.spawn(con, research, lab, args.card, args.mode, args.reason, args.writer)
        except ValueError as e:
            con.execute("ROLLBACK")
            raise SystemExit(str(e))
        con.execute("COMMIT")
        print("spawned", pid)
    elif args.cmd == "env":
        from .core import analysis
        print(json.dumps(analysis.ensure_env(research.ANALYSIS_LOCK)))
    elif args.cmd == "reproduce":
        from .core import analysis
        plan = con.execute("SELECT body FROM records WHERE project=? AND kind='plan' AND writer='runner' ORDER BY id DESC LIMIT 1",
                           (args.project,)).fetchone()
        ok, rows = analysis.reproduce(con, args.project, research.ANALYSIS_LOCK, research.plan_tolerances(plan))
        for r in rows:
            print(f"{'ok  ' if r['match'] else 'DIFF'} {r['run']} {r['name']}: registered {r.get('claimed')} again {r.get('derived')} {r.get('why', '')}")
        print("all numbers reproduced" if ok else "NOT reproduced")
        raise SystemExit(0 if ok else 1)
    elif args.cmd == "tick":
        runner.tick(con, research); print("ticked")
    elif args.cmd == "backup":
        from .core import backup
        print(backup.backup(con, args.out))
    elif args.cmd == "restore":
        from .core import backup
        con.close()
        print("restored into", backup.restore(args.src))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
