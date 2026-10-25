"""factory CLI: init, lab, adopt, enqueue, work, status, advance, sign, digest, stop, resume."""
import argparse
import json
import os
import shutil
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
    ap = argparse.ArgumentParser(prog="factory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("lab"); a.add_argument("id"); a.add_argument("--title", required=True); a.add_argument("--charter-file", required=True)
    a = sub.add_parser("adopt"); a.add_argument("id"); a.add_argument("--title", required=True); a.add_argument("--stage", required=True); a.add_argument("--file", action="append", default=[], help="rel=path")
    a = sub.add_parser("enqueue"); a.add_argument("project"); a.add_argument("type"); a.add_argument("--input", default="{}"); a.add_argument("--after", default="", help="comma-separated task ids that must be done first")
    a = sub.add_parser("decide"); a.add_argument("--project"); a.add_argument("--text", required=True); a.add_argument("--scope", default=""); a.add_argument("--task", type=int); a.add_argument("--record", type=int); a.add_argument("--run"); a.add_argument("--source", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("answer"); a.add_argument("record", type=int); a.add_argument("choice"); a.add_argument("--note", default=""); a.add_argument("--source", default="dashboard"); a.add_argument("--writer", default="owner-via-dashboard, relayed by claude")
    a = sub.add_parser("task"); a.add_argument("id", type=int); a.add_argument("action", choices=["requeue", "cancel", "finish"]); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True)
    sub.add_parser("audit")
    a = sub.add_parser("freeze"); a.add_argument("project"); a.add_argument("path"); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("work"); a.add_argument("--max", type=int, default=1); a.add_argument("--project"); a.add_argument("--wait", action="store_true")
    a = sub.add_parser("work-parallel"); a.add_argument("--max", type=int, default=50)
    a = sub.add_parser("pilot"); a.add_argument("--max", type=int, default=50)
    a = sub.add_parser("trace"); a.add_argument("project")
    sub.add_parser("status")
    a = sub.add_parser("gate"); a.add_argument("project")
    a = sub.add_parser("advance"); a.add_argument("project")
    a = sub.add_parser("sign"); a.add_argument("project"); a.add_argument("stage"); a.add_argument("item"); a.add_argument("verdict", choices=["approve", "reject", "veto", "correct"]); a.add_argument("--note", default="")
    sub.add_parser("digest")
    a = sub.add_parser("dashboard"); a.add_argument("--out", required=True); a.add_argument("--spec", default="./"); a.add_argument("--interactive", action="store_true")
    a = sub.add_parser("points"); a.add_argument("--out", required=True)
    sub.add_parser("stop"); sub.add_parser("resume"); sub.add_parser("reap")
    a = sub.add_parser("backup"); a.add_argument("--out", required=True)
    a = sub.add_parser("spawn"); a.add_argument("lab"); a.add_argument("card"); a.add_argument("--mode", default="exploratory", choices=["exploratory", "confirmatory"]); a.add_argument("--writer", required=True); a.add_argument("--reason", required=True)
    sub.add_parser("tick")
    a = sub.add_parser("restore"); a.add_argument("src")
    args = ap.parse_args(argv)
    con = db.connect()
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
        r = con.execute("SELECT * FROM records WHERE id=? AND kind='interaction_point'", (args.record,)).fetchone()
        if not r:
            raise SystemExit("no such interaction point")
        b = json.loads(r["body"])
        con.execute("BEGIN IMMEDIATE")
        con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, record, run, source, created) VALUES(?,?,?,?,?,?,?,?,?)",
                    (r["project"], f"{b.get('short') or b['question'][:120]}: {args.choice}" + (f" ({args.note})" if args.note else ""),
                     "interaction point", f"record {r['id']}", args.writer, r["id"], r["run"], args.source, time.time()))
        did = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        b.update({"status": "applied", "answer": args.choice, "note": args.note, "decision": did})
        con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), r["id"]))
        effect = research.apply_answer(con, r, b, args.choice) if hasattr(research, "apply_answer") else ""
        if effect:
            db.event(con, "answer_applied", r["project"], record=r["id"], decision=did, effect=effect)
        con.execute("COMMIT")
        print("decision", did, effect)
    elif args.cmd == "task":
        t = con.execute("SELECT * FROM tasks WHERE id=?", (args.id,)).fetchone()
        if not t:
            raise SystemExit("no such task")
        if t["status"] == "running":
            raise SystemExit("task is running: stop its worker first")
        new = {"requeue": "queued", "cancel": "cancelled", "finish": "done"}[args.action]
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE tasks SET status=?, note=? WHERE id=?", (new, f"{args.action}: {args.reason}", args.id))
        if args.action == "requeue":   # a requeue by the operator starts the retry counters again
            con.execute("UPDATE tasks SET check_retries=0, budget_retries=0, infra_retries=0 WHERE id=?", (args.id,))
        con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, task, source, created) VALUES(?,?,?,?,?,?,?,?)",
                    (t["project"], f"task {args.id} {t['status']} -> {new}: {args.reason}", "task status", f"task {args.id}",
                     args.writer, args.id, "factory task", time.time()))
        db.event(con, f"task_{args.action}", t["project"], task=args.id, frm=t["status"], to=new, writer=args.writer, reason=args.reason)
        con.execute("COMMIT")
        print(f"task {args.id}: {t['status']} -> {new}")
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
        runner.STOP.write_text("stop\n"); print("STOP set")
    elif args.cmd == "resume":
        runner.STOP.unlink(missing_ok=True); con.execute("UPDATE projects SET status='active' WHERE status='paused'"); print("resumed")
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
    main()
