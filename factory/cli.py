"""factory CLI: init, lab, adopt, enqueue, work, status, advance, sign, digest, oversee, resolve, stop, resume, selfcheck.
@relation(SF-CORE-001, scope=file)
"""
import argparse
import importlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from . import __version__
from .core import db, experts, gates, interviews, missions, runner, teams
from .packs.research import pack as research
from .packs.software import pack as software

# One factory state holds one team's labs: FACTORY_PACK picks the team (default research), and every folder below factory/packs with
# a team.toml is one (docs/TEAMS.md). The software factory runs with its own FACTORY_STATE, so the two ledgers never mix.
# `factory teams` reads the folders and needs no team: it must also work while one is broken or has just got another name.
_name = "research" if sys.argv[1:2] == ["teams"] else os.environ.get("FACTORY_PACK", "research")
if _name != missions.NAME and _name not in teams.startable():
    raise SystemExit(f"FACTORY_PACK must be one of {teams.startable()}. `factory teams check` says what is wrong with a team folder")
PACK = missions if _name == missions.NAME else importlib.import_module(f"{__package__}.packs.{_name}.pack")   # `factory-project` has no team: core/missions.py
PACKS = {"research": research, "software": software, PACK.NAME: PACK}


def new_repo(path: Path, files=None, name=None):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    for k, v in [("user.name", os.environ.get("FACTORY_GIT_NAME", "Factory")),
                 ("user.email", os.environ.get("FACTORY_GIT_EMAIL", "factory@localhost"))]:
        subprocess.run(["git", "-C", str(path), "config", k, v], check=True)
    (path / "README.md").write_text(f"Vegapunk project repo: {name or path.name}\n")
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
                (pid, PACK.NAME, lab, title, stage, mode, str(repo), time.time()))
    if charter:
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                    (pid, "charter", stage, json.dumps({"text": charter}), "cli", time.time()))
    db.event(con, "project_created", pid, stage=stage)
    return repo


def built_env(lock):
    """The analysis environment, or one line that says what this machine lacks."""
    from .core import analysis
    try:
        return analysis.ensure_env(lock)
    except analysis.EnvError as e:
        raise SystemExit(str(e))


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
    ap.add_argument("--version", action="version", version=f"Vegapunk {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=WebParser)
    a = sub.add_parser("lab"); a.add_argument("id"); a.add_argument("--title", required=True); a.add_argument("--charter-file", required=True)
    a.add_argument("--judge-level", type=int, default=0, help="HIPs up to this importance (1 to 4) are answered by the model judge panel; 0 = all go to the owner")
    a.add_argument("--limit", type=float, help="a money limit in USD for the lab and all its jobs: a task that may cost more than what is left does not start")
    a.add_argument("--by-hand", action="store_true", help="with --limit: the timers of the team start no task of this lab, only `factory pilot` and `factory-project run --work` do")
    a.add_argument("--package", help="the folder of a package from another team"); a.add_argument("--package-sha", default=""); a.add_argument("--by", default="factory lab"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("lab-limit", help="a new money limit for a lab and all its jobs"); a.add_argument("lab"); a.add_argument("--usd", type=float, required=True); a.add_argument("--by", default="factory lab-limit")
    a.add_argument("--writer", default=""); a.add_argument("--json", action="store_true")
    a = sub.add_parser("handover", help="hand the result of a finished job to another team: a locked package becomes the charter of a new lab"); a.add_argument("study"); a.add_argument("--to", required=True)
    a.add_argument("--limit", type=float, required=True, help="a money limit in USD for the new lab"); a.add_argument("--note", default="", help="your own words for the next team")
    a.add_argument("--lab", default="", help="the name of the new lab"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("switch", help="software: a project in Requirements works with repairs beside the step from now on"); a.add_argument("project"); a.add_argument("--writer", required=True)
    a = sub.add_parser("amend"); a.add_argument("project"); a.add_argument("--text", required=True); a.add_argument("--writer", required=True); a.add_argument("--source", default="factory amend")
    a = sub.add_parser("overrule"); a.add_argument("record", type=int); a.add_argument("choice"); a.add_argument("--writer", required=True); a.add_argument("--source", default="factory overrule"); a.add_argument("--note", default="")
    a = sub.add_parser("hip-policy"); a.add_argument("project"); a.add_argument("--judge-level", type=int, required=True); a.add_argument("--writer", required=True); a.add_argument("--reason", required=True)
    a = sub.add_parser("adopt"); a.add_argument("id"); a.add_argument("--title", required=True); a.add_argument("--stage", required=True); a.add_argument("--file", action="append", default=[], help="rel=path")
    a = sub.add_parser("enqueue"); a.add_argument("project"); a.add_argument("type"); a.add_argument("--input", default="{}"); a.add_argument("--after", default="", help="comma-separated task ids that must be done first")
    a = sub.add_parser("decide"); a.add_argument("--project"); a.add_argument("--text", required=True); a.add_argument("--scope", default=""); a.add_argument("--task", type=int); a.add_argument("--record", type=int); a.add_argument("--run"); a.add_argument("--source", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("answer"); a.add_argument("record", type=int); a.add_argument("choice"); a.add_argument("--note", default=""); a.add_argument("--source", default="factory answer"); a.add_argument("--writer", required=True); a.add_argument("--expect-body-sha"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a.add_argument("--ceiling", type=float, help="the new spending limit in USD, with 'resume' to a question about the spending limit")
    a.add_argument("--minutes", type=float, help="the minutes you spent on this answer (optional, counted in the digest)")
    a = sub.add_parser("task"); a.add_argument("id", type=int); a.add_argument("action", choices=["requeue", "cancel", "finish"]); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True); a.add_argument("--source", default="factory task"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("project"); a.add_argument("id"); a.add_argument("action", choices=["pause", "resume", "stop"]); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True); a.add_argument("--source", default="factory project"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("remark"); a.add_argument("action", choices=["add", "list", "resolve"]); a.add_argument("id", nargs="?", type=int)
    a.add_argument("--page", default=""); a.add_argument("--anchor", default=""); a.add_argument("--quote", default=""); a.add_argument("--body", default=""); a.add_argument("--reply", default="")
    a.add_argument("--writer", default=""); a.add_argument("--source", default="factory remark"); a.add_argument("--open", action="store_true"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("view"); a.add_argument("what", choices=["overview", "points", "project", "teams"]); a.add_argument("id", nargs="?"); a.add_argument("--json", action="store_true")
    sub.add_parser("audit")
    a = sub.add_parser("freeze"); a.add_argument("project"); a.add_argument("path"); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("work"); a.add_argument("--max", type=int, default=1); a.add_argument("--project"); a.add_argument("--wait", action="store_true")
    a = sub.add_parser("work-parallel"); a.add_argument("--max", type=int, default=50)
    a = sub.add_parser("pilot"); a.add_argument("--project", help="run only the tasks of this project"); a.add_argument("--max", type=int, default=50); a.add_argument("--writer", default=""); a.add_argument("--source", default="factory pilot"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("start-design", help="control plane: approve a reviewed exploratory main design and queue its next runs")
    a.add_argument("project"); a.add_argument("design"); a.add_argument("sha"); a.add_argument("--limit", type=int, required=True); a.add_argument("--confirm", required=True)
    a.add_argument("--writer", default=""); a.add_argument("--source", default="factory start-design"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("doc-url", help="add a document URL for a lab (the owner, or relayed on the owner's word; https)"); a.add_argument("lab"); a.add_argument("url"); a.add_argument("--licence", required=True, help="the licence or terms as you saw them"); a.add_argument("--note", default="")
    a.add_argument("--writer", default=""); a.add_argument("--source", default="", help="where the owner asked for it; needed when it is relayed")
    a = sub.add_parser("trace"); a.add_argument("project")
    a = sub.add_parser("status"); a.add_argument("id", nargs="?", help="only this project")
    a = sub.add_parser("new", help="factory-project: a project with one or more teams, in this order"); a.add_argument("id"); a.add_argument("--goal-file", required=True); a.add_argument("--teams", required=True, help="comma-separated, for example discovery,software")
    a.add_argument("--limit", type=float, required=True, help="a money limit in USD for all teams together"); a.add_argument("--title", default=""); a.add_argument("--writer", default="")
    a.add_argument("--auto-work", action="store_true", help="the timer may start the paid work of this project. Without it you are told, and you start it")
    a = sub.add_parser("run", help="factory-project: one step forward for every project"); a.add_argument("--work", action="store_true", help="also let the teams work, until every project waits or is done. This starts agents and costs money")
    a.add_argument("--push", action="store_true", help="tell the owner about new questions")
    a = sub.add_parser("questions", help="factory-project: the open questions of all projects and all teams"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("gate"); a.add_argument("project")
    a = sub.add_parser("advance"); a.add_argument("project")
    a = sub.add_parser("sign"); a.add_argument("project"); a.add_argument("stage"); a.add_argument("item"); a.add_argument("verdict", choices=["approve", "reject", "veto", "correct"]); a.add_argument("--note", default="")
    a.add_argument("--minutes", type=float)
    sub.add_parser("digest")
    sub.add_parser("oversee")
    a = sub.add_parser("plan-primary"); a.add_argument("project"); a.add_argument("number"); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("freeze-claude"); a.add_argument("version"); a.add_argument("--writer", required=True); a.add_argument("--reason", required=True); a.add_argument("--from", dest="source_file", help="the binary to copy, for example the frozen copy of another team")
    a = sub.add_parser("budget"); a.add_argument("project"); a.add_argument("--sandbox-hours", type=float); a.add_argument("--usd", type=float, help="software pack: the money limit of a project, or of each project of a lab"); a.add_argument("--source", required=True); a.add_argument("--writer", default="")
    a.add_argument("--minutes", type=float)
    a = sub.add_parser("analysis-env"); a.add_argument("project"); a.add_argument("name"); a.add_argument("--source", required=True); a.add_argument("--writer", required=True)
    a = sub.add_parser("resolve"); a.add_argument("forecast", type=int); a.add_argument("outcome", choices=["0", "1", "void"]); a.add_argument("--source", required=True); a.add_argument("--correct")
    a.add_argument("--minutes", type=float)
    a = sub.add_parser("forecasts", help="what the ledger answers by itself and what needs you. Reads only, unless --apply"); a.add_argument("--apply", action="store_true"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("dashboard"); a.add_argument("--out", required=True); a.add_argument("--spec", default="./"); a.add_argument("--interactive", action="store_true")
    a = sub.add_parser("points"); a.add_argument("--out", required=True)
    for name in ("stop", "resume"):
        a = sub.add_parser(name); a.add_argument("--reason", default="none given"); a.add_argument("--writer", default=""); a.add_argument("--source", default=f"factory {name}"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    sub.add_parser("reap")
    sub.add_parser("supervise")
    a = sub.add_parser("backup"); a.add_argument("--out", required=True)
    a = sub.add_parser("spawn"); a.add_argument("lab"); a.add_argument("card"); a.add_argument("--mode", default="exploratory", choices=["exploratory", "confirmatory"]); a.add_argument("--writer", required=True); a.add_argument("--reason", required=True)
    sub.add_parser("tick")
    a = sub.add_parser("reproduce"); a.add_argument("project")
    a = sub.add_parser("measurements", help="numbers of an older registry that reproduce reports and does not compare (timings)"); a.add_argument("project"); a.add_argument("names", nargs="+"); a.add_argument("--reason", required=True); a.add_argument("--writer", required=True)
    sub.add_parser("env")
    a = sub.add_parser("restore"); a.add_argument("src"); a.add_argument("--past-confirm-mount", action="store_true")
    sub.add_parser("keysetup")
    a = sub.add_parser("lift-hold", help="lift the confirmatory hold, owner's own shell only"); a.add_argument("--reason", required=True)
    a = sub.add_parser("selfcheck"); a.add_argument("--quick", action="store_true", help="skip the suite and the service lines")
    a = sub.add_parser("teams", help="the teams in factory/packs with their steps. `check` says what is wrong with a team folder, `show <team>` prints its profile, `docs` writes docs/teams"); a.add_argument("action", nargs="?", default="list", choices=["list", "check", "show", "docs"])
    a.add_argument("folder", nargs="*", help="only these team folders"); a.add_argument("--json", action="store_true", help="everything, for another program")
    a = sub.add_parser("gpu", help="one script on a rented GPU machine, after your approval (docs/RENTED-GPU.md)")
    a.add_argument("action", choices=["request", "status", "clean"]); a.add_argument("project", nargs="?"); a.add_argument("script", nargs="?", help="a committed file of the project repo")
    a.add_argument("--data", action="append", default=[], help="a data set the project has access to (its id)"); a.add_argument("--time-limit", type=int, default=60, help="minutes, from the start of the machine to its end"); a.add_argument("--reason", default="")
    a = sub.add_parser("interview", help="a talk between a person who knows the subject and the AI interviewer; the confirmed cards go to the team")
    a.add_argument("action", choices=["list", "show", "new", "approve", "link", "look", "ask", "close", "withdraw", "forget", "on", "experts", "serve"])
    a.add_argument("target", nargs="?", help="a project (list, new, on), the record of an interview (show, approve, link, look, ask, close, and forget, which deletes the private talk and keeps the cards), or a card (withdraw)")
    a.add_argument("--project", help="withdraw: the project of a card like EC-01")
    a.add_argument("--field", default="", help="new: the knowledge that is needed, for example TLS"); a.add_argument("--topic", action="append", default=[], help="new: a question, one to five times")
    a.add_argument("--why", default="", help="new: what the person should know about the reason"); a.add_argument("--purpose", default="decide", choices=["decide", "ideas"])
    a.add_argument("--hold", help="new: the stage whose gate stays closed until the talk is over"); a.add_argument("--point", type=int, help="new: the open question it is about")
    a.add_argument("--who", choices=["owner", "expert"]); a.add_argument("--role", default="", help="approve: how the person is called, for example \"TLS engineer\". No name is needed")
    a.add_argument("--time", type=int, default=25, help="approve: minutes for the talk"); a.add_argument("--language", default="en")
    a.add_argument("--file", action="append", help="approve: a file or folder of the project the person may see. Without it: the files the team named"); a.add_argument("--no-files", action="store_true", help="approve: the person sees no file")
    a.add_argument("--base", default="http://127.0.0.1:7475", help="the address under which the person reaches the page"); a.add_argument("--reason", default="")
    a.add_argument("--text", default="", help="ask: your question. The person sees it as a question from the owner")
    a.add_argument("--host", default="127.0.0.1"); a.add_argument("--port", type=int, default=7475)
    a.add_argument("--writer", default=""); a.add_argument("--source", default="factory interview"); a.add_argument("--request"); a.add_argument("--json", action="store_true")
    a = sub.add_parser("experiment", help="experiment pack (agent trials): init, template, design, schedule, export, status")
    a.add_argument("action", choices=["init", "template", "design", "schedule", "export", "status"])
    a.add_argument("project", nargs="?"); a.add_argument("arg", nargs="?", help="design id, or the spec file for design")
    a.add_argument("--title", default="Agent trials"); a.add_argument("--pilot", action="store_true")
    a.add_argument("--binary", default=""); a.add_argument("--version", default="")
    a.add_argument("--cells", default="", help="comma-separated cell ids (schedule)"); a.add_argument("--limit", type=int)
    a.add_argument("--small", action="store_true", help="schedule an unsigned small pilot run (spend stop at most 20 USD, 60 USD per 7 days)")
    args = ap.parse_args(argv)
    if from_web():
        why = web_refusal(args)
        if why:
            out(args, {"status": "refused", "why": why})
        args.writer, args.source = "owner:web", "control-plane"   # attribution is forced, whatever the arguments say
    if (PACK is missions and args.cmd not in missions.COMMANDS) or (PACK is not missions and args.cmd in ("new", "run", "questions")):
        raise SystemExit(f"`{args.cmd}` is a command of " + ("a team: use `factory` or `factory-sw`" if PACK is missions else "`factory-project`"))
    if PACK is missions:
        missions.refuse_ledger(db.STATE)
        if gates.in_agent():
            raise SystemExit("factory-project refused: not from an agent run")
    if args.cmd == "teams":   # reads files, never the ledger
        return teams.main(args.action, args.folder, args.json)
    if args.cmd == "stop":   # the STOP file first: stopping must work while the ledger is busy
        runner.STOP.write_text("stop\n")
    if args.cmd == "oversee":   # before db.connect: with no ledger at FACTORY_STATE it creates nothing
        from .core import oversight
        return oversight.oversee(PACK)
    if args.cmd == "selfcheck":   # read only: it opens the ledger with mode=ro and never runs db.connect
        from .core import selfcheck
        return selfcheck.main(PACK, quick=args.quick)
    if getattr(args, "minutes", None) is not None:
        from .core import owner_actions
        why = owner_actions.minutes_refusal(args.minutes, action_writer(args))
        if why:
            out(args, {"status": "refused", "why": why})
    if args.cmd == "view" and args.what == "teams":   # from the team folders, not from the ledger
        from .core import team_view
        print(json.dumps(team_view.teams(), indent=None if args.json else 2))
        return
    if args.cmd == "view":
        from .core import views
        con = db.connect(readonly=True)
        print(json.dumps(views.build(con, PACK, args.what, args.id), indent=None if args.json else 2))
        return
    if args.cmd == "forecasts":   # without --apply the ledger is opened with mode=ro
        from .core import forecast_rules
        if args.apply and (gates.in_agent() or os.environ.get("CLAUDECODE")):
            raise SystemExit("forecasts --apply refused: run it yourself in a terminal, not from an agent run or a Claude session")
        con = db.connect(readonly=not args.apply)
        done = forecast_rules.resolve_all(con) if args.apply else None
        answers, rest = forecast_rules.plan(con)
        answers = answers if done is None else done
        print(json.dumps({"applied": args.apply, "answers": answers, "needs_owner": rest}, indent=2) if args.json
              else forecast_rules.report(answers, rest, args.apply))
        return
    con = db.connect()
    if PACK is missions:
        missions.mark(con)
    elif missions.is_project_ledger(con):
        raise SystemExit(f"{db.STATE} is the ledger of the projects, not of a team: use `factory-project`")
    try:
        try:
            rc = dispatch(con, args)
        except SystemExit as e:
            if e.code in (0, None):
                count_owner_action(con, args)
            raise
        count_owner_action(con, args)
        return rc
    except sqlite3.OperationalError as e:
        if "locked" in str(e) or "busy" in str(e):
            out(args, {"status": "busy", "why": str(e)})
        raise


# Actions counted in the digest with their channel: owner actions when the writer is an owner writer, operator
# actions otherwise. `pilot` is counted in its branch, `decide` and `enqueue` are records, not actions.
COUNTED = {"answer", "amend", "switch", "overrule", "sign", "budget", "resolve", "stop", "resume", "task", "project", "remark", "freeze", "spawn", "adopt", "start-design", "interview"}


def count_owner_action(con, args):
    """One owner_action event after a command that applied. A failed count never fails the command."""
    from .core import owner_actions
    if args.cmd not in COUNTED or (args.cmd in ("remark", "interview") and args.action in ("list", "show", "serve", "experts")):
        return
    project, ref = getattr(args, "project", None), None
    if args.cmd == "answer":
        r = con.execute("SELECT project FROM records WHERE id=?", (args.record,)).fetchone()
        project, ref = (r["project"] if r else None), f"record {args.record}"
    elif args.cmd == "sign":
        ref = f"{args.stage} {args.item} {args.verdict}"
    elif args.cmd == "start-design":
        ref = f"design {args.design} {args.sha[:12]}"
    elif args.cmd == "resolve":
        ref = f"forecast {args.forecast}"
    elif args.cmd == "task":
        ref = f"task {args.id}"
    elif args.cmd == "project":
        project = args.id
    elif args.cmd in ("spawn", "adopt"):
        project = getattr(args, "lab", None) or args.id
    elif args.cmd == "remark":
        ref = f"remark {args.action}"
    elif args.cmd == "interview":
        ref = f"interview {args.action} {args.target or ''}".strip()
    safe_count(con, args.cmd, action_writer(args), getattr(args, "minutes", None), project, ref)


def action_writer(args):
    """The writer an action is recorded under: forced on the web, the default writer for the terminal-only commands."""
    from .core import owner_actions
    if from_web():
        return "owner:web"
    return owner_actions.default_writer() if args.cmd in ("sign", "resolve", "adopt") else writer_of(args)


def safe_count(con, action, writer, minutes=None, project=None, ref=None):
    """A count never changes a command's result: any error is a warning."""
    from .core import owner_actions
    try:
        owner_actions.count(con, action, writer, minutes, project, ref)
    except Exception as e:
        print(f"warning: the action was not counted: {e}", file=sys.stderr)


# The only commands the control plane may run. Everything else is refused under FACTORY_CHANNEL=web.
# start-design approves an exploratory main design. Every other signature stays terminal-only.
WEB_ALLOWED = {"answer", "task", "project", "stop", "resume", "pilot", "remark", "view", "start-design", "interview"}
WEB_WRITES = {"answer", "task", "project", "stop", "resume", "pilot", "remark", "start-design", "interview"}


def web_refusal(args):
    if args.cmd not in WEB_ALLOWED:
        return f"`factory {args.cmd}` is not allowed from the control plane"
    if args.cmd == "task" and args.action not in ("requeue", "cancel"):
        return f"`factory task {args.action}` is a terminal-only action"
    if args.cmd == "remark" and args.action == "resolve":
        return "remarks are resolved from the terminal"
    if args.cmd == "interview" and args.action in ("on", "serve", "forget", "experts"):
        return f"`factory interview {args.action}` is a terminal-only action"
    if args.cmd in WEB_WRITES and not (args.cmd in ("remark", "interview") and args.action in ("list", "show")) and not getattr(args, "request", None):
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


def owner_refusal(writer, only_owner=""):
    """Why this writer may not do it, or "". `only_owner` is the sentence for a writer that is not the owner. The page sets its writer itself."""
    from .core import owner_actions
    return "" if from_web() else owner_actions.owner_writer_refusal(writer) or ("" if owner_actions.is_owner(writer) else only_owner)


def writer_of(args):
    from .core import owner_actions
    return getattr(args, "writer", "") or owner_actions.default_writer()


def cmd_gpu(con, args):
    from .core import remote
    if gates.in_agent():
        raise SystemExit("gpu refused: not from an agent run")
    if args.action == "request" and os.environ.get("CLAUDECODE"):
        raise SystemExit("gpu refused: a Claude session cannot ask for a rental, run this in your own terminal")
    try:
        if args.action == "request":
            proj = con.execute("SELECT * FROM projects WHERE id=?", (args.project,)).fetchone()
            if not proj or proj["pack"] != "research" or not args.script or not args.reason.strip():
                raise SystemExit("usage: factory gpu request <research project> <script> --reason \"...\" [--data <id>] [--time-limit minutes]")
            rid = remote.request(con, proj, args.script, research.gpu_grants(con, proj["id"], args.data), args.time_limit, args.reason)
            print(f"question {rid}: nothing is rented yet. Read it with `factory view points`, then\n"
                  f"factory answer {rid} \"{remote.RENT}\" --writer owner:cli")
        elif args.action == "clean":
            print("deleted or settled:", remote.clean(con, sweep=True) or "nothing")
            if left := [st for st in remote.states() if st["state"] != "deleted" and not remote.alive(st)]:
                raise SystemExit("NOT DELETED, delete them at the provider: " + ", ".join(f"{st.get('machine') or st['name']} ({st.get('delete_error')})" for st in left))
        else:
            cfg = remote.config()
            print("settings:", {k: v for k, v in cfg.items()} if cfg else f"off, there is no {remote.config_file()}")
            for st in remote.states():
                print(f"request {st['request']}: {st['state']}, machine {st.get('machine')} at {st['provider']}, {remote.cost(st)} USD{' (upper estimate)' if remote.estimated(st) else ''}"
                      + ("" if st["state"] == "deleted" else ", its job runs" if remote.alive(st) else ", LEFT BEHIND: factory gpu clean"))
    except (remote.RemoteError, ValueError) as e:
        raise SystemExit(f"gpu refused: {e}")


def cmd_interview(con, args):
    """The owner's side of an interview (core/interviews.py). `serve` opens the page for the person."""
    if gates.in_agent():
        raise SystemExit("interview refused: not from an agent run")
    x, writer = args.target or "", writer_of(args)
    if args.action == "serve":
        from .core import interview_web
        return interview_web.main(args.host, args.port)
    if args.action == "experts":
        from .core import invitations
        raise SystemExit(invitations.show(con))
    if args.action == "list":
        rows = interviews.listed(con, x or None)
        print(json.dumps([{k: v for k, v in r.items() if k != "link_sha"} for r in rows]) if args.json else
              "\n".join(f"{r['record']}  {r['project']}  {r['status']}: {r['field']}" + (f" ({r['role']})" if r["role"] else "") + "".join(f"\n    {t['id']} {t['question']}" for t in r["topics"]) for r in rows) or "no interview")
        return
    if args.action == "show":
        iv = interviews.get(con, int(x)) if x.isdigit() else None
        if not iv:
            out(args, {"status": "refused", "why": f"no interview {x}"})
        print(json.dumps({**{k: v for k, v in iv.items() if k != "link_sha"}, "cards_with_use": [c for c in interviews.cards(con, iv["project"], all=True) if c["interview"] == iv["record"]]}, indent=None if args.json else 2))
        return
    if why := owner_refusal(writer, "only the owner does this (--writer)") or ("" if args.action in ("new", "on", "withdraw") or x.isdigit() else "name the record of the interview: `factory interview list`"):
        out(args, {"status": "refused", "why": why})
    if args.action in ("new", "on"):
        proj = con.execute("SELECT * FROM projects WHERE id=?", (x,)).fetchone()
        if not proj or not interviews.takes_part(proj):
            out(args, {"status": "refused", "why": f"no project {x}"})
        reads = bool(experts.of(runner.pack_for(proj, PACK)))
        if args.action == "on":
            out(args, interviews.switch_on(con, x, writer) if reads else {"status": "refused", "why": "the agents of this team cannot ask or read cards yet. `factory interview new` works for every team"})
        out(args, new_interview(con, args, proj, reads, writer))
    if args.action == "approve":
        res = interviews.approve(con, int(x), args.who, args.role, args.time, args.language, [] if args.no_files else args.file, writer, args.source, args.request)
        if res["status"] == "applied":
            res.update(private_link(args, interviews.new_link(con, int(x), writer), interviews.LINK_S))
        out(args, res)
    if args.action == "link":
        try:
            out(args, {"status": "applied", **private_link(args, interviews.new_link(con, int(x), writer), interviews.LINK_S)})
        except ValueError as e:
            out(args, {"status": "refused", "why": str(e)})
    if args.action in ("look", "ask"):
        out(args, beside_the_talk(con, args, int(x)))
    if args.action == "forget":
        from .core import interviewer
        out(args, interviewer.forget(con, int(x), writer, args.source, args.request))
    if args.action == "close":
        out(args, interviews.close(con, int(x), args.reason or interviews.GO_ON, writer, args.source, args.request))
    out(args, interviews.withdraw(con, x, args.reason or "no reason given", writer, args.source, args.project, args.request))


def private_link(args, token, seconds):
    """A link and when it ends. The token stands here and nowhere else: the ledger keeps only its hash."""
    return {"link": f"{args.base.rstrip('/')}/i/#{token}", "until": time.time() + seconds}


def beside_the_talk(con, args, rid):
    """The owner looks on (read only), or puts a question that the interviewer asks next (core/interviewer.py)."""
    from .core import interviewer
    iv = interviews.get(con, rid)
    if not iv or iv["status"] not in ("approved", "running"):
        return {"status": "refused", "why": f"the interview is {iv['status']}" if iv else f"no interview {rid}"}
    if args.action == "look":
        return {"status": "applied", **private_link(args, interviewer.look_link(rid), interviewer.LOOK_DAYS * 86400)}
    try:
        interviewer.owner_question(con, rid, args.text)
    except interviewer.Refused as e:
        return {"status": "refused", "why": {"empty": "the question is empty", "over": "the interview is over", "full": "the interview has no room for more"}.get(e.code, "the question is too long, at most 1000 characters")}
    return {"status": "applied"}


def new_interview(con, args, proj, reads, writer):
    """The owner starts an interview himself, freely or about an open question."""
    why = args.why
    if args.point is not None:
        r = con.execute("SELECT body FROM records WHERE id=? AND project=? AND kind='interaction_point'", (args.point, proj["id"])).fetchone()
        if not r:
            return {"status": "refused", "why": f"{proj['id']} has no question {args.point}"}
        why = why or json.loads(r["body"])["question"][:interviews.TEXT["why"]]
    con.execute("BEGIN IMMEDIATE")
    try:
        if args.request and (e := con.execute("SELECT body FROM events WHERE project=? AND kind='interview_new' AND json_extract(body,'$.request')=?", (proj["id"], args.request)).fetchone()):
            con.execute("COMMIT")
            return {"status": "already", "interview": json.loads(e["body"])["record"]}
        rid = interviews.request(con, proj, None, None, "owner", {"field": args.field, "why": why, "purpose": args.purpose, "hold_stage": args.hold, "topics": [{"question": t} for t in args.topic],
                                                                   "about_point": args.point})
        if reads:
            interviews.switch_on(con, proj["id"], writer)
        db.event(con, "interview_new", proj["id"], record=rid, writer=writer, request=args.request)
        con.execute("COMMIT")
    except ValueError as e:
        con.execute("ROLLBACK")
        return {"status": "refused", "why": str(e)}
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return {"status": "applied", "interview": rid, **({} if reads else {"note": "The agents of this team do not read cards yet: you get them, and you decide what follows."})}


def project_cmd(con, args):
    """The commands of `factory-project` (core/missions.py). None: it is one of the shared ones."""
    if args.cmd == "new":
        if why := owner_refusal(writer_of(args), "only the owner starts a project and sets its money limit (--writer)"):
            out(args, {"status": "refused", "why": why})
        goal = Path(args.goal_file).read_text()
        title = args.title or next((t for ln in goal.splitlines() if re.search(r"\w", t := ln.strip("# \t"))), "")[:80]
        out(args, missions.new(con, args.id, title, goal, [t.strip() for t in args.teams.split(",") if t.strip()], args.limit, writer_of(args), args.auto_work))
    if args.cmd == "project":
        if args.action != "stop":
            out(args, {"status": "refused", "why": "a project of several teams can only be stopped. Pause a job with the command of its team"})
        res = missions.stop(con, args.id, args.reason, writer_of(args))
        if res["status"] == "applied" and not from_web():
            missions.run(con, wait=True)
        out(args, res)
    if args.cmd == "budget":
        if why := owner_refusal(writer_of(args), "only the owner sets a money limit (--writer)") or ("" if args.usd and 0 < args.usd < float("inf") else "--usd must be above 0"):
            out(args, {"status": "refused", "why": why})
        res = missions.budget(con, args.project, args.usd, writer_of(args))
        if res["status"] == "applied" and not from_web():
            missions.run(con, wait=True)   # the lab at work gets the new limit now, not at the next pass
        out(args, res)
    if args.cmd == "run":
        missions.run(con, args.work, args.push, auto=True)
    elif args.cmd == "status":
        missions.status(con, args.id)
    else:
        rows = missions.questions(con)
        print(json.dumps(rows) if args.json else "\n".join(f"{r['project']}: {r['short']}\n" + (f"  choices: {', '.join(r['options']) or 'your own words'}\n" if r["record"] else "") + f"  {r['command']}" for r in rows) or "no open question")


def dispatch(con, args):
    if PACK is missions and args.cmd in ("new", "run", "status", "questions", "project", "budget"):
        return project_cmd(con, args)
    if args.cmd == "interview":
        return cmd_interview(con, args)
    if args.cmd in ("adopt", "env", "reproduce") and not hasattr(PACK, "ANALYSIS_LOCK"):
        raise SystemExit(f"`factory {args.cmd}` is a research-pack command (FACTORY_PACK={PACK.NAME})")
    if args.cmd == "switch":
        if not hasattr(PACK, "switch"):
            raise SystemExit(f"`factory switch` is not offered by the {PACK.NAME} pack")
        out(args, PACK.switch(con, args.project, args.writer))
    if args.cmd == "amend":
        if not hasattr(PACK, "amend"):
            raise SystemExit(f"`factory amend` is not offered by the {PACK.NAME} pack")
        out(args, PACK.amend(con, args.project, args.text, args.writer, args.source))
    if args.cmd == "overrule":
        from .core import hips
        out(args, hips.overrule(con, PACK, args.record, args.choice, args.writer, args.source, args.note))
    if args.cmd == "lab":
        if not 0 <= args.judge_level <= 4:   # before the lab exists: no half-made lab
            raise SystemExit("--judge-level must lie between 0 and 4")
        if gates.in_agent():
            raise SystemExit("a lab is made from the owner's shell, not from an agent run")
        from .core import lifecycle, package
        try:
            if args.limit is not None and not 0 < args.limit < float("inf"):
                raise ValueError("--limit must be an amount in USD above 0")
            carried = package.carried(args.package, args.package_sha, args.by) if args.package else None
            if carried and carried["gives"] not in teams.package_of(PACK.NAME).get("takes", []):
                raise ValueError(f"the team {PACK.NAME} does not take a package '{carried['gives']}'")
            repo, done = lifecycle.make_lab(con, PACK, args.id, args.title, Path(args.charter_file).read_text(), args.judge_level, writer_of(args), carried,
                                            {"usd": args.limit, "by": args.by, **({"by_hand": True} if args.by_hand else {})} if args.limit is not None else None)
        except (ValueError, package.PackageError) as e:
            if args.json:
                out(args, {"status": "refused", "why": str(e)})
            raise SystemExit(str(e))
        if args.json:
            now = runner.lab_limit(con, args.id.split("-")[0])
            out(args, {"status": done, "repo": str(repo), "limit": now[1]["usd"] if now else None})
        if done == "already":
            print(f"{args.id} was made before with the same charter: nothing changed", file=sys.stderr)
        print(repo)
    elif args.cmd == "lab-limit":
        lab = con.execute("SELECT * FROM projects WHERE id=? AND kind='lab'", (args.lab,)).fetchone()
        w = writer_of(args)
        theirs = w.startswith("project ") and con.execute("SELECT 1 FROM records WHERE project=? AND kind IN ('lab_limit','package') AND json_extract(body,'$.by') IN (?,?)", (args.lab, w, w.split(" of ")[0])).fetchone()
        why = "not from an agent run" if gates.in_agent() else "" if theirs and os.environ.get("FACTORY_BY_PROJECT") else owner_refusal(w, "only the owner sets a money limit (--writer), or the project that made the lab")
        if not why and not lab:
            why = f"no lab {args.lab}"
        elif not why and con.execute("SELECT 1 FROM projects WHERE lab=? AND kind='lab' AND id!=?", (lab["lab"], lab["id"])).fetchone():
            why = f"another lab shares the first part of the name, '{lab['lab']}', and a money limit would count both"
        if why or not 0 <= args.usd < float("inf"):
            out(args, {"status": "refused", "why": why or "--usd must be 0 or more"})
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                    (args.lab, "lab_limit", None, json.dumps({"usd": args.usd, "by": args.by, **({"by_hand": True} if runner.by_hand(con, args.lab) else {})}), w, time.time()))
        out(args, {"status": "applied", "lab": args.lab, "usd": args.usd})
    elif args.cmd == "handover":
        from .core import package
        if gates.in_agent():
            raise SystemExit("handover refused: not from an agent run")
        try:
            res = package.handover(con, PACK.NAME, args.study, args.to, args.limit, args.note, args.lab)
        except package.PackageError as e:
            res = {"status": "refused", "why": str(e)}
        if res["status"] in ("applied", "already") and not args.json:
            print(f"{'handed over' if res['status'] == 'applied' else 'handed over before, nothing changed'}: {args.study} -> lab {res['lab']} of the team {args.to}\n"
                  + (f"its limit stays {res['limit']:g} USD. Another one: FACTORY_PACK={args.to} FACTORY_STATE={res['state']} factory lab-limit {res['lab']} --usd <USD>\n" if res["limit"] != args.limit else "")
                  + f"package {res['package']}\nstart it with: FACTORY_PACK={args.to} FACTORY_STATE={res['state']} factory pilot")
            return
        out(args, res)
    elif args.cmd == "hip-policy":
        from .core import hips
        print(json.dumps(hips.set_policy(con, args.project, args.judge_level, args.writer, args.reason)))
    elif args.cmd == "doc-url":   # documents from a list of the owner: no agent names a URL
        from .core import data
        from .core import owner_actions
        writer = writer_of(args)
        if gates.in_agent() or not owner_actions.is_owner(writer) or owner_actions.owner_writer_refusal(writer):
            raise SystemExit("doc-url refused: only the owner adds a document URL. A Claude session may relay it on the owner's word "
                             "(--writer 'owner, relayed by claude from the chat' --source ...), an agent run never")
        if os.environ.get("CLAUDECODE") and not args.source.strip():
            raise SystemExit("doc-url refused: a relayed URL needs --source, where the owner asked for it")
        lab = con.execute("SELECT * FROM projects WHERE id=? AND kind='lab'", (args.lab,)).fetchone()
        if not lab:
            raise SystemExit(f"doc-url refused: {args.lab} is not a lab")
        try:
            host = data.check_doc_url(args.url)
        except data.DataError as e:
            raise SystemExit(f"doc-url refused: {e}")
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                    (args.lab, "doc_url", lab["stage"], json.dumps({"url": args.url, "licence": args.licence, "note": args.note, "source": args.source}),
                     writer, time.time()))
        print(f"added {args.url} for {args.lab}. The next fetch_docs checks that {host} is a global address before the first request.\n"
              f"Reminder: add a row to your data register: URL, sha256 (in data/catalogue after the fetch), "
              f"licence as seen ({args.licence}), use: {data.DOC_URL_USE}.")
    elif args.cmd == "adopt":
        if gates.in_agent() or os.environ.get("CLAUDECODE"):
            raise SystemExit("adopt refused: a confirmatory project is adopted only from the owner's own terminal")
        if PACK.stage_index(args.stage) > PACK.stage_index(PACK.PREREG_STAGE):
            raise SystemExit(f"adopt refused: a confirmatory project is adopted at {PACK.PREREG_STAGE} or earlier, "
                             "so its pre-registration is signed before any access")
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
        from .core import owner_actions
        why = owner_actions.owner_writer_refusal(args.writer)
        if why:
            raise SystemExit(f"decide refused: {why}")
        if args.scope.strip().lower() == owner_actions.HOLD_SCOPE:
            raise SystemExit("decide refused: the confirmatory hold is lifted only with `factory lift-hold`")
        con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, task, record, run, source, created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (args.project, args.text, args.scope, "", args.writer, args.task, args.record, args.run, args.source, time.time()))
        print("decision", con.execute("SELECT last_insert_rowid()").fetchone()[0])
    elif args.cmd == "answer":
        from .core import owner_actions
        if why := owner_refusal(args.writer):
            out(args, {"status": "refused", "why": why})
        pr = con.execute("SELECT p.* FROM records r JOIN projects p ON p.id=r.project WHERE r.id=?", (args.record,)).fetchone()
        try:
            res = owner_actions.answer(con, runner.pack_for(pr, PACK) if pr else PACK, args.record, args.choice,
                                       args.writer, args.source, args.note, args.request, args.expect_body_sha, args.ceiling)
        except ValueError as e:   # a pack says no while it acts, for example a ceiling below the spend: nothing is written, and the owner hears why
            res = {"status": "refused", "why": str(e)}
        if PACK is missions and res["status"] == "applied" and not from_web() and not args.json:
            missions.run(con, wait=True)   # the answer takes effect now. From the page, the timer does it
        out(args, res)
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
        from .core import audit
        print(audit.text(con))
        audit.trigger_meta(con, audit.run(con)[0])
    elif args.cmd == "freeze":
        print("frozen", args.path, "version", freeze(con, args.project, args.path, args.reason, args.writer))
    elif args.cmd == "work":
        for r in runner.work(con, PACK, args.max, args.project, args.wait):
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
        safe_count(con, "pilot", action_writer(args))   # the unit's writer is no owner writer: an operator action
        os.environ.pop("FACTORY_CHANNEL", None)   # the workers are the factory, not the web: they may run `work`
        print(json.dumps(res), flush=True)
        if hasattr(PACK, "ANALYSIS_LOCK"):
            built_env(PACK.ANALYSIS_LOCK)   # the pinned environment exists before the first task is leased
        # keep one worker per project running while any work is queued (the lab head keeps adding rounds)
        while True:   # stop when a round starts no run (all waiting work is blocked or held)
            if not runner.work_parallel(PACK, args.max, args.project, timer=args.writer.endswith(".service")):
                break
        for x in sorted({runner.limit_line(*short) for _, short in runner.waiting(con, args.project) if short}):
            print(x)
    elif args.cmd == "start-design":
        from .packs.experiment import pack as experiment
        out(args, experiment.start_design(con, args.project, args.design, args.sha, args.limit, args.confirm, writer_of(args), args.source, args.request))
    elif args.cmd == "work-parallel":
        print(runner.work_parallel(PACK, args.max), "runs started")
    elif args.cmd == "trace":
        from .core import trace
        print(trace.text(con, args.project))
    elif args.cmd == "status":
        from .core import views
        for p in con.execute("SELECT * FROM projects WHERE ? IS NULL OR id=?", (args.id, args.id)):
            print(dict(p))
            if seen := views.progress(con, runner.pack_for(p, PACK), p):
                print(" ", seen["line"])
        for t in con.execute("SELECT id, project, type, stage, status, check_retries, budget_retries, note FROM tasks WHERE ? IS NULL OR project=? ORDER BY id", (args.id, args.id)):
            print(" ", dict(t))
    elif args.cmd == "gate":
        print(json.dumps(gates.gate_status(con, PACK, args.project), indent=2))
    elif args.cmd == "advance":
        print(json.dumps(gates.advance(con, PACK, args.project), indent=2))
    elif args.cmd == "sign":
        gates.sign(con, args.project, args.stage, args.item, args.verdict, args.note, pack=PACK)
    elif args.cmd == "keysetup":
        from .core import owner
        print(owner.keysetup_text())
    elif args.cmd == "digest":
        from .core import digest
        print(digest.write(con, PACK))
    elif args.cmd == "plan-primary":   # the primary of an exploratory plan stored without one
        from .core import owner_actions
        why = owner_actions.owner_writer_refusal(args.writer)
        if why:
            raise SystemExit(f"plan-primary refused: {why}")
        if not con.execute("SELECT 1 FROM projects WHERE id=?", (args.project,)).fetchone():
            raise SystemExit(f"no project {args.project}")
        try:
            rid = research.set_plan_primary(con, args.project, args.number, args.reason, args.writer)
        except ValueError as e:
            raise SystemExit(f"plan-primary refused: {e}")
        print("plan_primary", rid, args.project, args.number)
    elif args.cmd == "measurements":   # an older registry without the helper's measurement flag (timings)
        from .core import owner_actions
        why = owner_actions.owner_writer_refusal(args.writer)
        if why:
            raise SystemExit(f"measurements refused: {why}")
        if not con.execute("SELECT 1 FROM projects WHERE id=?", (args.project,)).fetchone():
            raise SystemExit(f"no project {args.project}")
        try:
            rid = research.set_measurements(con, args.project, args.names, args.reason, args.writer)
        except ValueError as e:
            raise SystemExit(f"measurements refused: {e}")
        print("reproduce_measurements", rid, args.project, " ".join(sorted(set(args.names))))
    elif args.cmd == "freeze-claude":   # agent runs use this copy, so an update of the owner's Claude Code never stops them
        if gates.in_agent():
            raise SystemExit("freeze-claude refused: not for an agent run")
        try:
            path, sha = runner.freeze_claude(args.version, args.source_file)
        except ValueError as e:
            raise SystemExit(str(e))
        con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, source, created) VALUES(?,?,?,?,?,?,?)",
                    (None, f"Claude Code {args.version} frozen for agent runs at {path}, sha256 {sha} ({args.reason})", "claude binary",
                     args.version, args.writer, "factory freeze-claude", time.time()))
        db.event(con, "claude_frozen", None, version=args.version, sha256=sha, writer=args.writer)
        print("frozen", args.version, sha[:16], path)
    elif args.cmd == "budget":   # the owner's compute budget for one project's sandbox runs (local CPU time, no tokens)
        if gates.in_agent():
            raise SystemExit("budget refused: an owner setting, not for an agent")
        if (args.usd is None) == (args.sandbox_hours is None):
            raise SystemExit("budget refused: give either --sandbox-hours or --usd")
        if args.usd is not None:
            from .core import owner_actions
            w, kind = writer_of(args), getattr(PACK, "MONEY_LIMIT_KIND", None)
            why = owner_actions.owner_writer_refusal(w) or ("" if owner_actions.is_owner(w) else "only the owner sets a money limit") or (
                "" if kind else "this factory has no money limit per project") or ("" if args.usd > 0 else "--usd must be above 0")
            if why or not con.execute("SELECT 1 FROM projects WHERE id=?", (args.project,)).fetchone():
                raise SystemExit(f"budget refused: {why or 'no project ' + args.project}")
            cur = con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,NULL,?,?,?)",
                              (args.project, kind, json.dumps({"usd": args.usd, "source": args.source}), w, time.time()))
            owner_actions._decide(con, args.project, f"money limit: {args.usd:g} USD", "compute", "", w, args.source, None, record=cur.lastrowid)
            print("budget", args.project, f"{args.usd:g}", "USD")
            return
        if not 0.1 <= args.sandbox_hours <= 48:
            raise SystemExit("budget refused: sandbox hours must lie between 0.1 and 48")
        if not con.execute("SELECT 1 FROM projects WHERE id=?", (args.project,)).fetchone():
            raise SystemExit(f"no project {args.project}")
        p_ = con.execute("SELECT stage FROM projects WHERE id=?", (args.project,)).fetchone()
        if gates.effective_mode(con, args.project) == "confirmatory" and (int(p_["stage"].split("-")[0]) > 3 if p_["stage"][0].isdigit() else True):
            raise SystemExit("budget refused: the budget of a confirmatory project is signed at stage 3 and cannot change later")
        w = writer_of(args)   # like answers: the owner in a terminal, or relayed from the chat with --writer
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?, 'compute_budget', "
                    "(SELECT stage FROM projects WHERE id=?), ?, ?, ?)",
                    (args.project, args.project, json.dumps({"sandbox_seconds": int(args.sandbox_hours * 3600), "source": args.source}), w, time.time()))
        con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, source, created) VALUES(?,?,?,?,?,?,?)",
                    (args.project, f"compute budget: one sandbox run may take {args.sandbox_hours:g} h", "compute", "", w, args.source, time.time()))
        print("budget", args.project, int(args.sandbox_hours * 3600), "s")
    elif args.cmd == "analysis-env":   # the owner's package environment for one exploratory project ("default" goes back)
        from .core import analysis, owner_actions
        if gates.in_agent() or not owner_actions.is_owner(args.writer):
            raise SystemExit("analysis-env refused: an owner setting, not for an agent")
        if not con.execute("SELECT 1 FROM projects WHERE id=?", (args.project,)).fetchone() or research.mode_of(con, args.project) != "exploratory":
            raise SystemExit("analysis-env refused: only for an exploratory project")
        name = "" if args.name == "default" else args.name
        try:
            info = analysis.ensure_env(research.env_lock(name))   # built before the project may use it
        except ValueError as e:
            raise SystemExit(str(e))
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?, 'analysis_env', (SELECT stage FROM projects WHERE id=?), ?, ?, ?)",
                    (args.project, args.project, json.dumps({"name": name, "lock_sha": info["lock_sha"], "source": args.source}), args.writer, time.time()))
        print("analysis environment", args.project, args.name, info["python"], info["lock_sha"])
    elif args.cmd == "resolve":
        from .core import forecasts
        out(args, forecasts.resolve(con, args.forecast, args.outcome, args.source, args.correct))
    elif args.cmd == "dashboard":
        from .core import dashboard
        Path(args.out).write_text(dashboard.build(con, PACK, args.spec, args.interactive))
        print(args.out)
    elif args.cmd == "points":
        from .core import dashboard
        Path(args.out).write_text(json.dumps(dashboard.owner_points(con, PACK), indent=2))
        print(args.out)
    elif args.cmd == "stop":
        from .core import owner_actions
        res = owner_actions.stop(con, runner.STOP, args.reason, writer_of(args), args.source, args.request)
        if PACK is missions:
            held = missions.hold_all(con)   # the present teams start no new task either
            if held and not args.json:
                print("\n".join(held))
        out(args, res)
    elif args.cmd == "resume":
        from .core import owner_actions
        if why := owner_refusal(writer_of(args), "only the owner lets stopped projects go on (--writer)" if PACK is missions else ""):
            out(args, {"status": "refused", "why": why})
        res = owner_actions.resume(con, runner.STOP, args.reason, writer_of(args), args.source, args.request)
        if PACK is missions and not from_web() and not args.json:
            missions.run(con, wait=True)   # the teams go on. From the page, the timer does it
        out(args, res)
    elif args.cmd == "reap":
        runner.reap(con); print("reaped")
    elif args.cmd == "gpu":
        return cmd_gpu(con, args)
    elif args.cmd == "supervise":
        from .core import supervisor
        print(json.dumps(supervisor.supervise(con, PACK)))
    elif args.cmd == "lift-hold":
        from .core import owner_actions
        out(args, owner_actions.lift_hold(con, args.reason))
    elif args.cmd == "spawn":
        from .core import lifecycle
        lab = con.execute("SELECT * FROM projects WHERE id=? AND kind='lab'", (args.lab,)).fetchone()
        if not lab:
            raise SystemExit("no such lab")
        if args.mode == "confirmatory" and (gates.in_agent() or os.environ.get("CLAUDECODE")):
            raise SystemExit("a confirmatory project starts only from the owner's pick or the owner's own shell")
        con.execute("BEGIN IMMEDIATE")
        try:
            pid = lifecycle.spawn(con, PACK, lab, args.card, args.mode, args.reason, args.writer)
        except ValueError as e:
            con.execute("ROLLBACK")
            raise SystemExit(str(e))
        con.execute("COMMIT")
        print("spawned", pid)
    elif args.cmd == "env":
        from .core import analysis
        print(json.dumps(built_env(PACK.ANALYSIS_LOCK)))
        gone = analysis.prune_envs(PACK.ANALYSIS_LOCK)
        if gone:
            print("removed old environments:", " ".join(gone))
    elif args.cmd == "reproduce":
        from .core import analysis
        # each result's timeout from its runs. Every number at 1e-9, no plan tolerance
        ok, rows = analysis.reproduce(con, args.project, PACK.env_lock(PACK.env_name(con, args.project)))
        for r in rows:
            if r.get("note"):
                print(f"note {r['run']} {r['name']}: {r['why']}")
                continue
            tag = "ok  " if r["match"] else "DIFF"
            print(f"{tag} {r['run']} {r['name']}: registered {r.get('claimed')} again {r.get('derived')} {r.get('why', '')}"
                  + (" (measurement, not compared)" if r.get("rule", "").startswith("measurement") else ""))
        print("all numbers reproduced" if ok else "NOT reproduced")
        raise SystemExit(0 if ok else 1)
    elif args.cmd == "tick":
        runner.tick(con, PACK); print("ticked")
    elif args.cmd == "experiment":
        experiment_cmd(con, args)
    elif args.cmd == "backup":
        from .core import backup
        print(backup.backup(con, args.out))
    elif args.cmd == "restore":
        from .core import backup
        con.close()
        if args.past_confirm_mount and (gates.in_agent() or os.environ.get("CLAUDECODE")):
            raise SystemExit("--past-confirm-mount is for the owner's own terminal")
        print("restored into", backup.restore(args.src, past_confirm_mount=args.past_confirm_mount))


def experiment_cmd(con, args):
    """The experiment pack's operations. The design is signed with `factory sign`, not here."""
    from .packs.experiment import pack as experiment, design as xd
    if os.environ.get("CLAUDECODE") and args.action in ("schedule", "export") and not (args.action == "schedule" and args.small):
        raise SystemExit(f"experiment {args.action} refused: queue trials yourself in a terminal, not from a Claude session")
    if args.action == "template":
        print(xd.dumps(xd.example_template(args.arg or ("example-pilot" if args.pilot else "example-v1"), args.pilot, args.binary, args.version)), end="")
    elif args.action == "init":
        print("experiment project", args.project, "at", experiment.init_project(con, args.project, args.title))
    elif args.action == "design":
        did, sha = experiment.add_design(con, args.project, json.loads(Path(args.arg).read_text()))
        print(f"design {did} frozen, sha256 {sha}; critic review queued. After it: "
              f"factory sign {args.project} design {xd.sign_item(did, sha)} approve")
    elif args.action == "schedule":
        ids = experiment.schedule(con, args.project, args.arg, [c for c in args.cells.split(",") if c] or None, args.limit,
                                  small=args.small, writer="builder" if os.environ.get("CLAUDECODE") else "operator:cli-small")
        print(f"{len(ids)} trials queued")
    elif args.action == "export":
        print("export task", experiment.enqueue_export(con, args.project, args.arg))
    elif args.action == "status":
        print(json.dumps(experiment.status(con, args.project, args.arg), indent=2))


def freeze(con, project, path, reason, writer):
    """Freeze one file of an exploratory or adopted project at its version on main: a new version row in
    `freezes` (append-only), a decision and an event; `frozen` keeps the newest version for the guard. No unfreeze.
    In a confirmatory project the signed statement is the freeze, so this command refuses there."""
    import hashlib
    if gates.in_agent() or os.environ.get("CLAUDECODE"):
        raise SystemExit("freeze refused: run it yourself in a terminal, not from an agent or a Claude session")
    if gates.effective_mode(con, project) == "confirmatory":
        raise SystemExit("freeze refused: in a confirmatory project the signed stage 3 statement is the freeze (`factory sign`)")
    repo = Path(con.execute("SELECT repo FROM projects WHERE id=?", (project,)).fetchone()["repo"])
    ls = runner.git(repo, "ls-tree", "main", "--", path, check=False).stdout.split()
    if len(ls) < 3 or ls[0] != "100644" or ls[1] != "blob":
        raise SystemExit(f"freeze refused: {path} is not a regular file at main (a link, a folder or missing)")
    blob = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", ls[2]], capture_output=True, check=True).stdout
    wc = repo / path
    if wc.is_symlink() or not wc.is_file() or wc.read_bytes() != blob:
        raise SystemExit(f"freeze refused: {path} in the working copy differs from main")
    h = hashlib.sha256(blob).hexdigest()
    head = runner.git(repo, "rev-parse", "main").stdout.strip()
    con.execute("BEGIN IMMEDIATE")
    try:
        ver = con.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM freezes WHERE project=? AND path=?", (project, path)).fetchone()[0]
        cur = con.execute("INSERT INTO decisions(project, verbatim, scope, affects, writer, source, created) VALUES(?,?,?,?,?,?,?)",
                          (project, f"freeze {path} version {ver} at {head[:12]}: {reason}", "freeze", path, writer, "factory freeze", time.time()))
        con.execute('INSERT INTO freezes(project, path, sha256, "commit", version, reason, writer, decision, created) VALUES(?,?,?,?,?,?,?,?,?)',
                    (project, path, h, head, ver, reason, writer, cur.lastrowid, time.time()))
        con.execute("INSERT OR REPLACE INTO frozen(project, path, sha256, reason, writer, created) VALUES(?,?,?,?,?,?)",
                    (project, path, h, reason, writer, time.time()))
        db.event(con, "frozen", project, path=path, version=ver, sha256=h, commit=head, writer=writer)
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return ver


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
