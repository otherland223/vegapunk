"""Fills the ledger of the demo with the invented projects of studies.py.

usage: FACTORY_STATE=<new temporary folder> seed.py create | software | discovery | projects | step
Each team keeps a ledger of its own, so `software` and `discovery` fill two more state folders. `projects` fills the ledger of the projects
that several teams work on (plans.py), with the functions of the factory itself. It reads the other two, so it comes last.
It refuses a state folder without the marker file that demo.ts writes, so it can never touch a real ledger.
"""
import hashlib
import json
import os
import random
import shutil
import sys
import time
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
STATE = Path(os.environ.get("FACTORY_STATE") or "/nonexistent")
if not (STATE / "DEMO").is_file():
    raise SystemExit("seed.py works only on a demo state (no DEMO marker file in FACTORY_STATE)")

from factory.core import db, hips  # noqa: E402
from factory.core import interviews, missions, owner_actions, package, runner  # noqa: E402
from factory.packs.discovery import pack as discovery  # noqa: E402
from factory.packs.research import pack as research  # noqa: E402
from factory.packs.software import pack as software  # noqa: E402
import plans as P  # noqa: E402
import studies as S  # noqa: E402

STAGES = list(research.stages("exploratory"))
WORK = ["synthesize", "novelty", "data_plan", "analysis_plan", "access", "analysis_script", "interpret", "converge", "write_report", "panel_primed"]
DONE_NOTE = ["The question is written down with its measure.", "Nothing published answers this question. The closest work is named.", "The data are chosen and their licence allows this use.",
             "The plan is fixed. Nobody has looked at the result yet.", "The data are loaded and the files are complete.", "The analysis ran from start to end and gave its numbers.",
             "Each claim names the number it rests on.", "", "The report is written, with its limits on the first page.", "The report was read as a whole and accepted."]
FIRST_NOTE, NEXT_NOTE = "A first version is ready for the review.", "The remarks of the last review are worked in."
NOW, HOUR, DAY = time.time(), 3600, 86400
rnd = random.Random(7)   # the same pictures at each start
use = random.Random(11)  # what each run used, apart from the pictures
CHECKERS = ("critic", "reviewer", "adjudicator")


def used(cost, small):
    """Token counts that would fit the cost. The prices are invented, as is everything here."""
    new, again, out = (use.uniform(a, b) for a, b in ((0.25, 0.4), (0.25, 0.4), (0.3, 0.45)))
    scale = cost / (new + again + out) * 1e6 / (1 if small else 3)
    stored, words = scale * new / 1.25, scale * out / 5
    return {"input_tokens": int(stored * 0.04), "cache_creation_input_tokens": int(stored), "cache_read_input_tokens": int(scale * again / 0.1), "output_tokens": int(words),
            "output_tokens_details": {"thinking_tokens": int(words * use.uniform(0.3, 0.6))}}


class Ledger:
    def __init__(self):
        self.c = db.connect()

    def project(self, pid, lab, title, stage, created, status="active", kind=None, pack="research"):
        self.c.execute("INSERT INTO projects(id, pack, lab, title, stage, status, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (pid, pack, lab, title, stage, status, "exploratory", "/nonexistent/demo", created, kind))

    def task(self, pid, typ, stage, t, status="done", given=None):
        return self.c.execute("INSERT INTO tasks(project, type, stage, input, status, created, created_by, lease_deadline) VALUES(?,?,?,?,?,?,?,?)",
                              (pid, typ, stage, json.dumps(given or {}), status, t, "demo", NOW + 3650 * DAY if status == "running" else None)).lastrowid

    def run(self, pid, typ, stage, t, minutes, cost, out=None, given=None, failure="", reason="", role="", task=None):
        """One finished run with its task. minutes=None: it still runs. cost=None: the ledger never learned it. task: one more try of this task."""
        live = minutes is None
        n = task or self.task(pid, typ, stage, t, "running" if live else "failed" if failure else "done", given)
        role = role or research.TASK_TYPES.get(typ, {}).get("role") or ("runner" if typ == "trial" else "critic")
        program, small = typ == "export", typ == "trial" or role.startswith(CHECKERS)
        model, tokens = "" if program or cost is None else "demo-small" if small else "demo-large", {} if live or program or cost is None else used(cost, small)
        files = [] if live or failure or small or program else [f"work/{stage}.md"]
        rid = time.strftime("r%Y%m%d%H%M%S", time.gmtime(t)) + f"-{rnd.randrange(16 ** 6):06x}"
        self.c.execute("INSERT INTO runs(id, task, role, started, ended, outcome, failure_class, model, cost_usd, turns, reason, structured, tokens, files_changed) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (rid, n, role, t, None if live else t + minutes * 60,
                        None if live else "failed" if failure else "passed", failure or None, model, None if live or cost is None else round(cost, 3), None if live else rnd.randrange(6, 40), reason, json.dumps(out or {}), json.dumps(tokens), json.dumps(files)))
        return rid

    def tries(self, pid, typ, stage, t, cost, role="", unknown=False):
        """A failed try before a run that then worked. Returns the task and what is left of the cost."""
        kind, reason, part = use.choice(S.BREAKS) if not unknown else ("infra", "worker gone: the lease expired", 0)
        n, lost = self.task(pid, typ, stage, t), cost * part
        self.run(pid, typ, stage, t - 50 * 60, use.uniform(4, 25), None if unknown else lost, failure=kind, reason=reason, role=role, task=n)
        return n, cost - lost

    def record(self, pid, kind, stage, body, t, run=None):
        return self.c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)", (pid, kind, stage, json.dumps(body), run, "runner", t)).lastrowid

    def event(self, pid, kind, t, **body):
        self.c.execute("INSERT INTO events(project, kind, body, created) VALUES(?,?,?,?)", (pid, kind, json.dumps(body), t))


def write(pid, path, text):
    f = STATE / "projects" / pid / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def report(s):   # the long report is written by hand, the others are put together from what is known about the study
    f = HERE / "reports" / f"{s['id']}.md"
    if f.is_file():
        return f.read_text()
    left = "\n\nThe data were searched as planned, but the question remains open." if s.get("open") else ""
    parts = "".join(f"\n## {h}\n\n{t}\n" for h, t in s["points"])
    return (f"# {s['title']}\n\n*Demo report. The study, the data and every number are invented.*\n\nIn plain words: {s['answer']}\n\n## Question\n\n{s['card']['summary']}\n\n"
            f"## Data\n\n{s['card']['data']}\n\n## Results\n\n{s['why']}{left}\n{parts}")


def second_look(s):   # the note of the check stage says what the ledger says about the second calculation
    _, value, second, n_all, ok = s.get("main") or ("", 0, 0, 0, 0)
    if ok == n_all:
        return "All key numbers were calculated a second time."
    return f"{ok} of {n_all} key numbers matched in a second calculation." + (" The main number was not calculated again." if second is None else " The main number did not match." if second != value else "")


def steps(s):
    """What happened in a study, oldest first: (stage, kind, text). One step is one run."""
    out = []
    for i in range(min(s["stage"], 9) + 1):
        back, here, says = s["back"].get(i, 0), i == s["stage"], S.SAME_PART if s["act"] == "limit" and i == 5 else S.OBJECTIONS.get(i, [""])
        for k in range(back):
            out += [(i, "work", NEXT_NOTE if k else FIRST_NOTE), (i, "back", says[k % len(says)])]
        if here and s["act"] in ("limit", "stop", "run", "queued"):   # its last review is still open, or the work of the stage goes on
            continue
        note = second_look(s) if i == 7 else DONE_NOTE[i]
        out += [(i, "work", note), (i, "ok", "")] if i not in (4, 8) else [(i, "work", note)]
    return out


def study(db_, s):
    pid, code, over = s["id"], s["id"][0].upper() + s["id"][-2:], s["stage"] == 10
    todo = steps(s)
    ends = NOW - (s["ago"] * DAY + 2 * HOUR if s["id"] not in S.ASKS else S.ASKS[pid][0] * HOUR + 1500)
    if s["act"] == "run":
        ends = NOW - 3 * HOUR
    times = [ends]
    for _ in todo:
        times.insert(0, times[0] - rnd.uniform(3, 19) * HOUR)
    status = "reported" if over else "stopped" if s["act"] == "stop" else "active"
    db_.project(pid, s["lab"], s["title"], "reported" if over else STAGES[s["stage"]], times[0], status)
    db_.record(pid, "card", STAGES[0], {"id": code, "question": s["title"], **s["card"]}, times[0])
    write(pid, "cards/card.md", f"# {s['title']}\n\n" + "\n\n".join(s["card"].values()) + "\n")
    share = [rnd.uniform(0.5, 1.5) * (0.5 if k in ("back", "ok") else 1) for _, k, _ in todo] or [1]
    plan = result = None
    for n, (i, kind, text) in enumerate(todo):
        t, stage, cost = times[n], STAGES[i], s["cost"] * share[n] / sum(share)
        minutes = rnd.uniform(6, 50)
        done, last = t + minutes * 60, n + 1 == len(todo) or todo[n + 1][0] != i
        if kind == "work":
            again = None
            if (pid, n) in S.UNKNOWN or n and use.random() < 0.16:
                again, cost = db_.tries(pid, WORK[i], stage, t, cost, unknown=(pid, n) in S.UNKNOWN)
            run = db_.run(pid, WORK[i], stage, t, minutes, cost, {"handoff": text}, task=again)
            db_.record(pid, "handoff", stage, {"role": research.TASK_TYPES[WORK[i]]["role"], "text": text}, done, run)
            if i == 2 and s.get("dataset"):
                d = s["dataset"]
                db_.record(pid, "dataset", stage, {**{k: d[k] for k in ("key", "id", "version", "licence")}, "files": [{"name": "table.csv", "size": d["mb"] * 1_000_000}]}, done, run)
                db_.record(pid, "split", stage, {"key": d["key"], "id": d["id"], "units": d["units"], "unit_column": d["unit_column"]}, done, run)
            if i == 3 and s.get("main"):
                p = s.get("plan", {})
                plan = db_.record(pid, "plan", stage, {"primary": s["main"][0], "hypotheses": [{"id": a, "text": b} for a, b in p.get("hypotheses", [])], "null_model": p.get("null", ""), "falsification": p.get("refute", "")}, done, run)
                if p:
                    write(pid, "analysis/plan.md", "# Plan\n\n" + "\n\n".join(f"{a}: {b}" for a, b in p["hypotheses"]) + f"\n\nCompared with chance: {p['null']}\n\nWhat would refute it: {p['refute']}\n")
            if i == 5 and s.get("main"):
                name, value, second, n_all, ok = s["main"]
                tried = sum(a == 5 and b == "work" for a, b, _ in todo[:n])   # each round of C01 matched as many numbers as its review says
                ok = S.SAME_OK[tried] if s["act"] == "limit" else ok
                numbers = {name: {"value": value}, **{f"number_{k}": {"value": k} for k in range(2, n_all + 1)}}
                result = db_.record(pid, "result", stage, {"source": "analysis", "numbers": numbers}, done, run) and run
                match = second is not None and value == second
                rest = ok - match
                rows = [{"name": name, "value": value, "derived": second, "match": match}] + [{"name": f"number_{k}", "value": k, "derived": k, "match": k - 2 < rest} for k in range(2, n_all + 1)]
                db_.record(pid, "rederivation", stage, {"result_run": run, "comparison": rows}, done + 60, run)
                pics = HERE / "charts" / pid
                if pics.is_dir():
                    shutil.copytree(pics, STATE / "results" / run / "out" / "figures")
        else:
            out = {"role": "critic", "verdict": "REVISE" if kind == "back" else "ACCEPT", "findings": [] if kind == "ok" else [{"severity": "major", "issue": text, **({"card": "rederivation"} if text in S.SAME_PART else {})}]
                   + ([{"severity": "major", "issue": x} for x in S.MORE_FOUND[S.SAME_PART.index(text):]] if text in S.SAME_PART else [])}
            run = db_.run(pid, WORK[i], stage, t, minutes, cost, {**out, "handoff": text or "Accepted."}, role="critic")
            db_.record(pid, "verdict", stage, out, done, run)
        if last and (over or i < s["stage"]):
            db_.event(pid, "advanced", done + 90, frm=stage, to=(STAGES + ["reported"])[i + 1], by="demo")
    now = STAGES[min(s["stage"], 9)]
    if s["act"] == "run":
        db_.run(pid, WORK[s["stage"]], now, NOW - rnd.uniform(4, 55) * 60, None, 0)
    elif s["act"] == "queued":
        db_.task(pid, WORK[s["stage"]], now, NOW - HOUR, "queued")
    elif s["act"] == "stop":
        db_.event(pid, "project_stopped", ends + HOUR, reason=s["ended"], writer="owner")
    words = {"code": code, "short": s["short"], "about": [{"h": h, "t": t} for h, t in s.get("about", []) + [("The question", s["card"]["summary"]), ("The data", s["card"]["data"])]]}
    if s["stage"] > 2:
        d = s.get("dataset") or {"key": f"{pid}-data", "version": "1", "licence": "CC BY 4.0"}
        db_.c.execute("INSERT INTO datasets(key, version, licence, project, created) VALUES(?,?,?,?,?)", (d["key"], d["version"], d["licence"], pid, times[0]))
    if s.get("replaced"):
        words["replaced"] = s["replaced"]
    if over:
        words.update(answer=s["answer"], why=s["why"], evidence=s.get("evidence"), report=write(pid, "report/report.md", report(s)), points=[{"h": h, "t": t} for h, t in s["points"]])
        words.update({k: s[k] for k in ("caption", "figure") if k in s})
        if "checknote" in s:
            words["check"] = s["checknote"]
        if "charts" in s:
            words["charts"] = s["charts"]
    asks(db_, pid, now, result)
    return words


def asks(db_, pid, stage, run=None):
    if pid in S.ASKS:
        hours, q = S.ASKS[pid]
        db_.record(pid, "interaction_point", stage, hips.rate({"type": "conflict" if q["action"].startswith("infra_stop") else "decision", "blocking": True, "raised_by": "runner", **q, "action": q["action"].replace("{run}", run or "")}), NOW - hours * HOUR, run)


def test(db_, s):
    """A project that runs its own tests: a small one first, then the main study, which the owner signs."""
    pid, lab, end = s["id"], S.TRIALS[0], NOW - s["ago"] * DAY - 2 * HOUR
    runs = sum(sum(n for _, n in d[3].values()) for d in s["designs"])
    t = end - runs * 900 - len(s["designs"]) * 30 * HOUR
    db_.project(pid, lab, s["title"], "experiment", t, s["status"], "experiment", "experiment")
    for name, pilot, trials, cells in s["designs"]:
        sha = hashlib.sha256(f"{pid}{name}".encode()).hexdigest()
        db_.record(pid, "design", "experiment", {"id": name, "sha": sha, "pilot": pilot, "trials": trials}, t)
        write(pid, f"designs/{name}/design.json", json.dumps({"id": name, "trials": trials, "cells": [{"id": c} for c in (s["designs"][0][3])], "primary_contrast": s["compare"], "stop": {"spend_usd": 60}}, indent=1))
        for k in range((s["back"] if pilot or len(s["designs"]) == 1 else 0) + 1):
            t += 4 * HOUR
            ok = k == (s["back"] if pilot or len(s["designs"]) == 1 else 0)
            out = {"design_id": name, "design_sha": sha, "verdict": "ACCEPT" if ok else "REVISE", "findings": [] if ok else [{"severity": "major", "issue": "The two settings also differ in the time that the agent gets. Time alone could give the result."}]}
            run = db_.run(pid, "design_review", "experiment", t, 12, 0.9, out, {"design_id": name}, role="critic")
            db_.record(pid, "design_review", "experiment", out, t + 720, run)
        if not pilot and cells:
            t += 6 * HOUR
            db_.c.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, created) VALUES(?,?,?,?,?,?)", (pid, "design", f"design:{name}:{sha}", "approve", 1, t))
        did = 0
        for cell, (good, n) in cells.items():
            for k in range(n):
                t, did = t + 800, did + 1
                run = db_.run(pid, "trial", "experiment", t, rnd.uniform(2, 9), rnd.uniform(0.06, 0.24), given={"design_id": name, "cell_id": cell})
                db_.record(pid, "trial", "experiment", {"design_id": name, "cell_id": cell, "all_pass": int(k < good)}, t + 500, run)
        bad = S.ASKS[pid][1]["infra_failures"] if pid in S.ASKS else 0
        if bad:
            t = max(t, NOW - S.ASKS[pid][0] * HOUR - 600)   # the failures come just before the question about them
        for k in range(bad):
            db_.run(pid, "trial", "experiment", t + 60 * k, 1, 0.02, given={"design_id": name, "cell_id": S.ASKS[pid][1]["cell"]}, failure="infra", reason="URLError: the connection was closed")
        live = 2 if s.get("act") == "run" else 0
        for k in range(live):
            db_.run(pid, "trial", "experiment", NOW - 200 - 70 * k, None, 0, given={"design_id": name, "cell_id": "twice"})
        for k in range(trials - did - bad - live if cells else 0):
            db_.task(pid, "trial", "experiment", t, "queued", {"design_id": name, "cell_id": list(cells)[-1]})
        t += 5 * HOUR
    if s["answer"]:   # the last step of the team: the results as a data set
        run = db_.run(pid, "export", "experiment", t - 4 * HOUR, 1, 0, given={"design_id": s["designs"][-1][0]}, role="runner")
        db_.record(pid, "export", "experiment", {"design_id": s["designs"][-1][0], "n_trials": s["designs"][-1][2]}, t - 4 * HOUR + 60, run)
    asks(db_, pid, "experiment")
    out = {"code": pid[0].upper() + pid[-2:], "short": s["short"], "caption": "Each square is one test run, a filled one was solved.", "about": [{"h": "What is compared", "t": s["compare"]}]}
    if s["answer"]:
        out.update(answer=s["answer"], why=s["why"])
    if s["labels"]:
        out["groups"] = [{"label": s["labels"][c], "design": s["designs"][-1][0], "cells": [c]} for c in s["designs"][-1][3]]
    return out


def failed(db_, pid, stage, kind, body, t, run):   # a check that failed, and the return to the author that follows
    fails = [{"name": n, "message": m} for n, m in S.FAILURES]
    db_.record(pid, kind, stage, {**body, "failures": fails}, t, run)
    db_.record(pid, "check_return", stage, {"check": kind, "problems": [f"{len(fails)} of {body['cases']} test cases fail"], "failures": fails}, t + 1, run)


def program(db_, s):
    """A project of a software lab: requirements, design, tests, work packages, a check of all tests, a release."""
    pid, over, roles = s["id"], s["stage"] == 6, {t: v["role"] for t, v in software.TASK_TYPES.items()}
    stages, authors = list(software.stages("exploratory")), ["requirements", "design", "tests", "implement", "verify", "release"]
    built_only = sum(tests is not None and ok is None for _, tests, ok in s.get("packs", []))   # packages that are built before the check of all tests
    todo = [(i, kind) for i in range(min(s["stage"], 5) + 1) for kind in ["work", "back"] * s["back"].get(i, 0) + (["work", "ok"] if i < s["stage"] else ["work", "fix", "fix"] if s["act"] == "ask" else ["part"] * built_only if i == 3 else [])]
    end = NOW - s["ago"] * DAY - (S.SOFT_ASK[1] + 1 if s["act"] == "ask" else 4) * HOUR
    times = [end - k * 7 * HOUR for k in range(len(todo))][::-1]
    start = (times or [end])[0]
    db_.project(pid, s["lab"], s["title"], "reported" if over else stages[s["stage"]], start, "reported" if over else "stopped" if s["act"] == "stop" else "active", kind=s.get("kind"), pack="software")
    db_.record(pid, "card", stages[0], {"question": s["title"], **s["card"]}, start)
    write(pid, "cards/card.md", f"# {s['title']}\n\n" + "\n\n".join(s["card"].values()) + "\n")
    packs, nth = s.get("packs", []), {}
    share = [use.uniform(0.6, 1.4) * ({"back": 0.4, "ok": 0.4}.get(kind, 1) + (i == 3) * 0.5) for i, kind in todo]   # building costs most, a review least
    for n, ((i, kind), t) in enumerate(zip(todo, times)):
        stage, cost, done = stages[i], s["cost"] * share[n] / sum(share), t + 40 * 60
        if kind == "part":
            nth["part"] = nth.get("part", 0) + 1
            wp = f"WP-0{nth['part']}"
            run = db_.run(pid, "implement", stage, t, 40, cost, {"handoff": f"{packs[nth['part'] - 1][0]}: built."}, role=roles["implement"])
            db_.record(pid, "implementation", stage, {"wp": wp, "done": True}, done, run)
        elif kind == "fix":   # a repair, and a check of the tests that failed: the same ones fail again
            run = db_.run(pid, "implement", stage, t, 40, cost, {"handoff": "The two failing tests were looked at and the booking step was changed."}, role=roles["implement"])
            failed(db_, pid, stage, "focus_check", {"all_pass": False, "cases": packs[1][1], "failed": len(S.FAILURES)}, done + 60, run)
        elif kind == "work":
            again = None
            if (pid, n) in S.UNKNOWN or n and use.random() < 0.16:
                again, cost = db_.tries(pid, authors[i], stage, t, cost, roles[authors[i]], (pid, n) in S.UNKNOWN)
            run = db_.run(pid, authors[i], stage, t, 40, cost, {"handoff": "Done as asked."}, role=roles[authors[i]], task=again)
            if i == 1:
                db_.record(pid, "design", stage, {"work_packages": [{"id": f"WP-0{k}", "title": what, "depends": [f"WP-0{k - 1}"] if k > 1 else []} for k, (what, *_) in enumerate(packs, 1)]}, done, run)
            elif i in (0, 2):
                db_.record(pid, "requirements" if i == 0 else "test_suite", stage, {}, done, run)
            elif i == 3:
                built = [(f"WP-0{k}", tests, ok) for k, (_, tests, ok) in enumerate(packs, 1) if tests]
                for wp, *_ in built:
                    db_.record(pid, "implementation", stage, {"wp": wp, "done": True}, done, run)
                cases, passed = sum(b[1] for b in built), sum(b[2] for b in built)
                body = {"all_pass": cases == passed, "cases": cases, "failed": cases - passed, "wp_matrix": {wp: {"tests": a, "passed": b, "ok": a == b} for wp, a, b in built}}
                if cases == passed:
                    db_.record(pid, "green_check", stage, body, done + 60, run)
                else:
                    failed(db_, pid, stage, "green_check", body, done + 60, run)
        else:
            says = S.SOFT_OBJECTIONS[i]
            nth[i] = nth.get(i, -1) + 1
            out = {"role": "reviewer", "verdict": "REVISE" if kind == "back" else "ACCEPT", "findings": [{"severity": "major", "issue": says[nth[i] % len(says)]}] if kind == "back" else []}
            run = db_.run(pid, "review_primed", stage, t, 12, cost, {**out, "handoff": out["findings"][0]["issue"] if out["findings"] else "Accepted."}, role=roles["review_primed"])
            db_.record(pid, "verdict", stage, out, done, run)
            if kind == "ok":
                db_.event(pid, "advanced", done + 90, frm=stage, to=(stages + ["reported"])[i + 1], by="demo")
    if s["act"] == "run":
        db_.run(pid, authors[s["stage"]], stages[s["stage"]], NOW - (700 if s["stage"] == 3 else 1300), None, 0, role=roles[authors[s["stage"]]])
    elif s["act"] == "queued":
        db_.task(pid, authors[s["stage"]], stages[s["stage"]], NOW - HOUR, "queued")
    elif s["act"] == "stop":   # as the owner stops a project, with the reason they gave (factory/core/owner_actions.py)
        db_.event(pid, "project_stopped", end + 3 * HOUR, reason=s["ended"], writer="owner")
    elif s["act"] == "ask":
        _, hours, q = S.SOFT_ASK
        db_.record(pid, "interaction_point", stages[1], hips.rate(dict(S.SOFT_LOW)), NOW - (hours + 20) * HOUR)
        db_.record(pid, "interaction_point", stages[s["stage"]], hips.rate({"type": "decision", "blocking": True, "raised_by": "runner", **q}), NOW - hours * HOUR)
    words = {"code": s.get("code") or pid[0].upper() + pid[-2:], "short": s["short"], "about": [{"h": "What it is", "t": s["card"]["summary"]}, {"h": "Who uses it", "t": s["card"]["users"]}, {"h": "When it is done", "t": s["card"]["done_when"]}]}
    if over:
        text = f"# {s['title']}\n\n*Demo report. The program and every number are invented.*\n\n{s['answer']} {s['why']}\n" + "".join(f"\n## {h}\n\n{t}\n" for h, t in s["points"])
        words.update(answer=s["answer"], why=s["why"], points=[{"h": h, "t": t} for h, t in s["points"]], report=write(pid, "report/report.md", text))
    return words


def talks(d, pid):
    """The interviews of a project, made with the functions of the factory. Only the clock is another one, and there is no git and no next round of work."""
    con, git = d.c, mock.Mock(stdout="demo\n")

    def at(hours, do):
        with mock.patch.object(time, "time", return_value=NOW - hours * HOUR):
            return do()
    con.commit()
    now = con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0]
    with mock.patch.object(runner, "git", return_value=git), mock.patch.object(interviews, "released", return_value={}), mock.patch.object(interviews, "_told", return_value=""), \
            mock.patch.object(interviews, "_owner", return_value=""):   # the owner here is invented, and this file writes only to a demo state
        for t in S.TALKS:
            con.execute("UPDATE projects SET stage=? WHERE id=?", (t["hold_stage"], pid))   # where it stood at that time
            con.commit()
            rid = at(t["hours"][0], lambda: interviews.request(con, con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone(), None, None, "requirements_author" if t["hold_stage"] == S._REQ else "designer", t))
            if len(t["hours"]) > 1:
                _, approved, begun, over = t["hours"]
                assert at(approved, lambda: interviews.approve(con, rid, "expert", t["role"], t["minutes"], "en", [], "owner:web", "demo"))["status"] == "applied"
                assert at(begun, lambda: interviews.begin(con, rid))
                at(over + 0.1, lambda: interviews.book(con, rid, t["cost"], {"tokens_in": 90000, "tokens_out": 14000}))
                ids = at(over, lambda: interviews.confirm(con, rid, [c for c, _ in t["cards"]], "demo", t["role"]))
                for stage, hours in ((S._REQ, 16), (S._DES, 10)):
                    items = [{"card": i, "status": u[1], "where": u[2], "why": u[3]} for i, (_, us) in zip(ids, t["cards"]) for u in us if u[0] == stage]
                    at(hours, lambda: interviews.use(con, con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone(), stage, None, items))
        con.execute("UPDATE projects SET stage=? WHERE id=?", (now, pid))
        con.commit()


def finish(d, labs, projects, cards=None):
    for pid, w in projects.items():   # the stamp of lib/model.ts: the words hold for this state of the study only
        p = d.c.execute("SELECT status, stage, (SELECT COALESCE(MAX(id), 0) FROM records WHERE project=p.id) FROM projects p WHERE id=?", (pid,)).fetchone()
        w["stamp"] = "|".join(map(str, tuple(p)))
    d.c.commit()
    (STATE / "control" / "words.json").write_text(json.dumps({"labs": labs, "projects": projects, "cards": cards or {}}))


def software_labs():
    d = Ledger()
    for k, (lab, name, sub) in enumerate(S.SOFT):
        d.project(f"{lab}-lab", lab, f"{name}: {sub}", list(software.stages("exploratory"))[0], NOW - 40 * DAY + k, kind="lab", pack="software")
        d.record(f"{lab}-lab", "hip_policy", None, {"judge_level": 2}, NOW - 40 * DAY + k)   # AI judges answer up to level 2
    first, job = P.PROJECTS[0], P.PROGRAM   # the lab that the project made for its second team
    d.project(job["lab"], job["lab"], first["title"], list(software.stages("exploratory"))[0], NOW - first["answer"][2] * HOUR, kind="lab", pack="software")
    d.record(job["lab"], "charter", None, {"text": first["goal"]}, NOW - first["answer"][2] * HOUR)
    d.record(job["lab"], "lab_limit", None, {"usd": round(first["limit"] - first["cost"], 2), "by": f"project {first['id']}"}, NOW - first["answer"][2] * HOUR)
    words = {s["id"]: program(d, s) for s in [*S.PROGRAMS, job]}
    talks(d, next(s["id"] for s in S.PROGRAMS if s["act"] == "talk"))
    finish(d, {lab: {"name": name, "sub": sub} for lab, name, sub in S.SOFT}, words)


def sources_text(p):   # as list_sources of the discovery team writes it
    return "# Sources\n\nWritten by a program from the records of the searches. In this demo the pages are invented.\n" + "".join(
        f"\n## {i} {title}\n\n- Address: <https://{url}>\n- Opened: {'yes' if seen else 'no, only a search summary was seen'}\n- Says: \"{quote}\"\n- Second look: {'confirmed' if seen else 'not checked again'}\n" for i, title, url, quote, seen in p["sources"])


def discovery_labs():
    """One lab and one finished job for each project: three searches, a second look at the sources, the brief, and two reviews with a last word."""
    d, words, stages = Ledger(), {}, list(discovery.STAGES)
    for p in P.PROJECTS:
        lab, pid, end, start = f"{p['id']}s1", f"{p['id']}s1-d1", NOW - p["hours"] * HOUR, NOW - p["days"] * DAY
        d.project(lab, lab, p["title"], discovery.LAB_STAGE, start, kind="lab", pack="discovery")
        d.record(lab, "charter", discovery.LAB_STAGE, {"text": p["goal"]}, start)
        d.record(lab, "lab_limit", discovery.LAB_STAGE, {"usd": p["limit"], "by": f"project {p['id']}"}, start)
        d.project(pid, lab, p["title"], "reported", start, "reported", kind="project", pack="discovery")
        d.record(pid, "charter", stages[0], {"text": p["goal"]}, start)
        todo = [(0, t) for t, _, _ in P.SEARCHES] + [(1, "check_sources"), (2, "brief"), (3, "review_informed"), (3, "review_blind"), (3, "adjudicator")]
        for k, (i, typ) in enumerate(todo):
            t = start + (end - start) * (k + 0.5) / len(todo)
            out = {"handoff": {0: "The searches are done, each source has its address and a quote.", 1: "Each source that carries the recommendation was opened again.", 2: "The brief is written and names its sources.", 3: "The brief says what its sources say."}[i]}
            if typ == "adjudicator":
                out.update(verdict="ACCEPT", role="adjudicator", findings=[])
            run = d.run(pid, typ, stages[i], t, 14, p["cost"] / len(todo), out, role=discovery.TASK_TYPES[typ]["role"])
            done = t + 15 * 60
            for name, kind, letter in P.SEARCHES:
                if typ == name:
                    d.record(pid, kind, stages[0], {"sources": [{"id": x[0], "title": x[1], "url": f"https://{x[2]}", "quote": x[3], "opened": x[4]} for x in p["sources"] if x[0][0] == letter]}, done, run)
            if typ == "brief":
                d.record(pid, "brief", stages[2], {"title": p["title"], "recommendation": p["recommends"], "main_claim": p["claim"]}, done, run)
            if typ == "adjudicator":
                d.record(pid, "verdict", stages[3], out, done, run)
            if k + 1 == len(todo) or todo[k + 1][0] != i:
                d.event(pid, "advanced", done + 60, frm=stages[i], to=(stages + ["reported"])[i + 1], by="demo")
        write(pid, "brief.md", p["brief"])
        write(pid, "sources.md", sources_text(p))
        words[pid] = {"short": p["short"], "about": [{"h": "What it is", "t": "Finds out whether this should be built, before anybody builds it."}]}
    finish(d, {}, words)


def lock(p, led):
    """The package of a finished job in the form of core/package.py. That one reads a git repository, and the demo works without git."""
    study = f"{p['id']}s1-d1"
    r = led.execute("SELECT id, run, body FROM records WHERE project=? AND kind='brief'", (study,)).fetchone()
    files = {"brief.md": p["brief"].encode(), "sources.md": sources_text(p).encode()}
    body = {"format": 1, "gives": "product_brief", "order": list(files), "from": {"team": "discovery", "study": study, "title": p["title"], "ledger": None, "record": r["id"], "run": r["run"], "commit": "demo"},
            "record": json.loads(r["body"]), "files": {f: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for f, b in files.items()}}
    raw = (json.dumps(body, indent=1, sort_keys=True) + "\n").encode()
    sha = hashlib.sha256(raw).hexdigest()
    folder = STATE / "packages" / p["id"] / f"{study}-{sha[:12]}"
    (folder / "files").mkdir(parents=True)
    (folder / "package.json").write_bytes(raw)
    for f, b in files.items():
        (folder / "files" / f).write_bytes(b)
    return folder, sha, body


def projects():
    """Both projects as the factory itself makes them: the order, the locked package, the question, the answer. Only the clock is another one."""
    con = Ledger().c
    missions.mark(con)

    def at(t, do):   # what `do` writes gets the time t
        with mock.patch.object(time, "time", return_value=t):
            return do()
    for p in P.PROJECTS:
        start, end = NOW - p["days"] * DAY - HOUR, NOW - p["hours"] * HOUR
        assert at(start, lambda: missions.new(con, p["id"], p["title"], p["goal"], ["discovery", "software"], p["limit"], "owner:cli"))["status"] == "applied"
        step = missions.bodies(con, p["id"], "mission_step")[-1]
        seen = missions.look(step)
        assert seen["state"] == "ready", seen
        package.build = lambda led, *_: lock(p, led)
        at(end, lambda: missions.finish_turn(con, p["id"], step, seen, seen["spent"]))
        if p["answer"]:
            choice, note, hours = p["answer"]
            rid = con.execute("SELECT id FROM records WHERE project=? AND kind='interaction_point'", (p["id"],)).fetchone()[0]
            assert at(NOW - hours * HOUR, lambda: owner_actions.answer(con, missions, rid, choice, "owner:web", "demo", note))["status"] == "applied"
    con.commit()


def create():
    d = Ledger()
    projects = {}
    for k, (lab, name, sub) in enumerate(S.LABS):
        d.project(f"{lab}-lab", lab, f"{name}: {sub}", STAGES[0], NOW - 60 * DAY + k, kind="lab")
        for i in range(3):
            d.run(f"{lab}-lab", "synthesize", STAGES[0], NOW - (59 - i) * DAY, 20, 0.8)
    for s in S.STUDIES:
        projects[s["id"]] = study(d, s)
    for s in S.TESTS:
        projects[s["id"]] = test(d, s)
    labs = {lab: {"name": name, "sub": sub} for lab, name, sub in S.LABS}
    labs[S.TRIALS[0]] = {"name": S.TRIALS[0], "sub": S.TRIALS[1], "tests": S.TRIALS[1]}
    sha = hashlib.sha256(f"{S.START[0]}{S.START[1]}".encode()).hexdigest()
    finish(d, labs, projects, {f"design:{S.START[1]}:{sha}": S.START[2]})


def step():
    """One small change of the demo story: a run ends, its study moves on, the next run starts."""
    d, c, t = Ledger(), None, time.time()
    c = d.c
    row = c.execute("SELECT t.id, t.project, p.stage FROM tasks t JOIN projects p ON p.id=t.project WHERE t.status='running' AND p.kind IS NULL ORDER BY t.id LIMIT 1").fetchone()
    if not row:
        return
    tid, pid, stage = row
    c.execute("BEGIN IMMEDIATE")
    c.execute("UPDATE runs SET ended=?, outcome='passed', cost_usd=0.4, turns=12 WHERE task=? AND ended IS NULL", (t, tid))
    c.execute("UPDATE tasks SET status='done', lease_deadline=NULL WHERE id=?", (tid,))
    i = STAGES.index(stage)
    new = STAGES[5] if i == 9 and random.random() < 0.5 else (STAGES + ["reported"])[i + 1]
    c.execute("UPDATE projects SET stage=?, status=? WHERE id=?", (new, "reported" if new == "reported" else "active", pid))
    d.event(pid, "advanced", t, frm=stage, to=new, by="demo")
    if new != "reported":
        rnd.seed(t)
        d.run(pid, WORK[STAGES.index(new)], new, t, None, 0)
    c.execute("COMMIT")


if __name__ == "__main__":
    {"create": create, "software": software_labs, "discovery": discovery_labs, "projects": projects, "step": step}[sys.argv[1]]()
