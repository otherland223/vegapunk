"""Saved working versions (baselines) and the end of a hang.

A baseline (B1, B2, ...) is saved when the Build gate has opened: a git tag, a source archive, the start command and a
`baseline` record. It exists only when the suite, the build and the service start passed on one code hash and every
reviewer and the adjudicator worked on exactly that hash.

A project hangs after HANG_CHECKS checks since its last baseline, or at its money limit. No reopen and no owner wish
resets that count. The work stops and only the owner answers one question: set the named requirements aside and finish,
return to the last baseline, one more budget (once), or stop.

What is set aside is bound to the text of the requirement and to the names of the test cases that cited it at that time,
so a rewritten requirement or a renamed test is never excused by an old answer.
"""
import hashlib
import html
import json
import os
import re
import shlex
import time
from pathlib import Path

from ...core import db, hips, interviews
from . import build, expert, pack

HANG_CHECKS = 8
HANG = "hang"            # the action of the owner's question
PARK = "set the named requirements aside and finish"
MORE = "one more budget, once"
STOP = "stop the project"
FULL = ("green_check", "verify_check", "release_check")
KEPT = ("charter", "requirements", "design", "test_suite", "red_check", "implementation", "green_check", "set_aside")   # what a return writes again
PAPERS = ["docs/**", "README.md", "CHANGELOG.md", "deploy/**"]   # written after the build: no part of the product that is compared
MAX_CASES = 400
MOOT = ("round_limit", "stuck", "design_conflict", "incomplete_review", "trace_infra")   # questions the owner's answer to a hang replaces


# ---- requirements set aside ----------------------------------------------------------------------------------------


def fingerprint(r):
    return hashlib.sha256(json.dumps([r.get(k) for k in ("id", "title", "statement", "acceptance", "priority", "verification")]).encode()).hexdigest()[:16]


def set_aside(con, pid):
    """What the owner set aside and still holds: {"reqs": [{req, title, why, ...}], "cases": [test names]}. A requirement whose
    text changed since then is not set aside any more.

    @relation(SF-BLD-014, scope=function)"""
    body = pack.newest(con, pid, "set_aside")[1] or {}
    now = {r["id"]: fingerprint(r) for r in (pack.newest(con, pid, "requirements")[1] or {}).get("requirements", [])} if body.get("reqs") else {}
    return {"reqs": [r for r in body.get("reqs", []) if now.get(r["req"]) == r["fingerprint"]], "cases": body.get("cases", [])}


def aside_ids(con, pid):
    return {r["req"] for r in set_aside(con, pid)["reqs"]}


def excused(case, aside):
    """`case`: a reported case, or a record of an unstable one; with its links where the project has test ids, else its name
    holds them. A failing test counts as excused only when it cites requirements, all of them set aside, no work package (that is a
    contract of the design), and was in the suite under this name when the owner decided.

    @relation(SF-BLD-014, scope=function)"""
    name = case.get("name") or case["case"]
    c = {**case, "name": name}
    ids = set(build.case_reqs(c))
    return bool(ids) and ids <= {r["req"] for r in aside.get("reqs") or []} and not build.case_wps(c) \
        and ("*" in aside.get("cases", ()) or pack.case_name(name) in aside["cases"])   # *: every test, in a project where a test keeps its id


BAD = ("failed", "error", "unstable")


def excuse(m, steps, cases, aside):
    """Mark the excused cases, and each test step that failed only through them: it ended with the plain exit code of failing
    tests, wrote its whole report, and every failing case in it is excused. Returns the excused cases."""
    out = [c for c in cases if c["status"] in BAD and excused(c, aside)]
    for c in out:
        c["excused"] = True
    for s in steps:
        s.update({"excused": True} if only_through(m, s, cases, lambda c: c.get("excused")) else {})
    return out


def only_through(m, s, cases, ok):
    mine = [c for c in cases if c["status"] in BAD and pack.step_of(m, c.get("step")) == s["name"]]
    return s["group"] == "tests" and s["rc"] == 1 and bool(s.get("report_ok")) and bool(mine) and all(ok(c) and not c.get("partial") for c in mine)


def parking(m, steps, cases, problems, aside):
    """The requirements that would have to be set aside for this check to pass, or None when that would not be enough (a
    failing build, a failing test that cites no requirement or a work package, too many failures to name them all)."""
    bad = [c for c in cases if c["status"] in BAD and not c.get("excused")]
    if not bad or len(bad) >= build.BROKEN_RUN or any(build.case_wps(c) or not build.case_reqs(c) for c in bad):
        return None
    ids = set().union(*(build.case_reqs(c) for c in bad)) | {r["req"] for r in aside.get("reqs") or []}
    # what follows from the failing cases alone; every other problem stays when they are set aside
    own = tuple(f"{s['name']} exit 1:" for s in steps if only_through(m, s, cases, lambda c: True))
    for p in problems:
        if (own and p.startswith(own)) or re.match(r"\d+ of \d+ test cases fail$|\d+ test cases both passed and failed ", p):
            continue
        if re.match(r"MUST requirements without a passing test: |MUST REQ-\d+ is NOT_VERIFIED ", p) and build.req_ids(p) <= ids:
            continue
        return None
    names = sorted({pack.case_name(c["name"]) for c in cases if build.case_reqs(c) and build.case_reqs(c) <= ids and not build.case_wps(c)})
    return {"reqs": sorted(ids), "cases": names, "failing": sorted({c["name"] for c in bad})} if len(names) <= MAX_CASES else None


def note_for_prompt(con, pid):
    a = set_aside(con, pid)["reqs"]
    return {"requirements": [{k: r[k] for k in ("req", "title", "why")} for r in a],
            "rule": "The owner set these requirements aside. Their failing tests (`excused` in the check) are no finding and no defect to "
                    "fix. Everything else is judged as always: a defect that also touches another requirement stays a finding. Name each of "
                    "them by its id where you list what the product does: verdict `deferred` in the verification matrix (its known failure is "
                    "a `classified` residual), and in the release README.md and `known_limits`, with what does not work."} if a else None


def unnamed(con, pid, text):
    return sorted(aside_ids(con, pid) - build.req_ids(text))


# ---- saved working versions ----------------------------------------------------------------------------------------


def last_baseline(con, pid):
    return pack.newest(con, pid, "baseline")


def _git(proj, *args, **k):
    from ...core.runner import git
    return git(proj["repo"], *args, **k).stdout.strip()


def unfit(con, proj, green, verdict):
    """Why the accepted build is no baseline, or "": suite, build and service start passed on one code hash, and the review
    accepted exactly that hash.

    @relation(SF-BLD-013, scope=function)"""
    pid = proj["id"]
    if not green or not verdict:
        return "no check or no verdict"
    g, v = json.loads(green["body"]), json.loads(verdict["body"])
    if not g.get("all_pass") or not g.get("code"):
        return "the newest full check did not pass, or kept no code hash"
    if v["verdict"] != "ACCEPT" or verdict["id"] < green["id"]:
        return "the review did not accept the newest full check"
    steps = [s for s in g.get("steps") or [] if s.get("group") != "rerun"]
    red = [s["name"] for s in steps if s["rc"] != 0 and not (s.get("group") == "tests" and s.get("excused"))]
    if red or not {"tests", "smoke"} <= {s.get("group") for s in steps}:
        return f"steps not passed: {red}" if red else "the tests or the service start did not run"
    if {r["req"] for r in g.get("set_aside") or []} != aside_ids(con, pid):
        return "the requirements set aside changed after the check"
    run = lambda r, col: (con.execute(f"SELECT {col} FROM runs WHERE id=?", (r["run"],)).fetchone() or [None])[0]
    # the newest review of each reviewer since the check: a round that carries the open findings has no UX review of its own
    reviews = {json.loads(r["body"])["reviewer"]: r for r in pack.records(con, pid, "review", "3-build") if r["id"] > green["id"]}
    seen = {"check": run(green, "commit_sha"), "adjudicator": run(verdict, "base_sha"), "main": _git(proj, "rev-parse", "HEAD"),
            **{who: run(r, "base_sha") for who, r in reviews.items()}}
    if missing := set(pack.review_tasks("3-build")) - set(seen):
        return f"no review since the check by {sorted(missing)}"
    known = {}
    for who, sha in seen.items():
        if sha and sha not in known:
            known[sha] = build.commit_hash(proj["repo"], sha, pack.HASH_SKIP)
        if not sha or known[sha] != g["code"]:
            return f"the code hash of {who} ({known.get(sha)}) is not the checked one ({g['code']})"
    return ""


def start_command(proj, sha, archive, tag):
    """One line that unpacks the archive, installs, builds and starts the product as the check did: the service, or the first
    smoke command of a command-line product that must succeed.

    @relation(SF-BLD-013, scope=function)"""
    m = json.loads(_git(proj, "show", f"{sha}:{build.MANIFEST}"))
    files = set(_git(proj, "ls-tree", "-r", "--name-only", sha).split("\n"))

    def at(s, argv, env=None):
        e = [f"{k}={shlex.quote(str(v).replace('{port}', str(build.SMOKE_PORT)))}" for k, v in (env or {}).items()]
        line = " ".join([*(["env", *e] if e else []), shlex.join(build.fill(argv))])
        return line if s.get("dir", ".") in (".", "") else f"(cd {shlex.quote(s['dir'])} && {line})"
    out = [f"mkdir {tag}", f"tar -xzf {shlex.quote(str(archive))} -C {tag}", f"cd {tag}"]
    for p in m.get("packages", []):
        lock = os.path.normpath(f"{p.get('dir', '.')}/package-lock.json") in files
        out.append(at(p, ["npm", "ci" if lock else "install", "--ignore-scripts"] if p["tool"] == "npm" else
                      ["uv", "sync", "--no-build", "--no-install-project", "--frozen"]))
    out += [at(s, s["run"], s.get("env")) for s in m.get("build", [])]
    sm, pk = m["smoke"], build.packaged(m)
    if "commands" not in sm:
        return " && ".join(out + [at(sm["start"], sm["start"]["run"], sm["start"].get("env"))])
    c = next(c for c in sm["commands"] if c.get("exit", 0) == 0)
    run, home = c["run"], sm.get("dir", ".")
    if pk:   # the same fresh environment as in the check, and a folder outside of the source
        env, text = ".venv-installed", _git(proj, "show", f"{sha}:{os.path.normpath(pk.get('dir', '.') + '/pyproject.toml')}")
        readme = build.table(build.tomllib.loads(text), "project").get("readme")
        out += [at(pk, build.wheel_argv(".venv/bin/python", "wheel", readme)), at(pk, build.RUNTIME_SYNC, {"UV_PROJECT_ENVIRONMENT": env}),
                f"uv pip install --no-deps --python {shlex.quote(os.path.normpath(f'{pk.get("dir", ".")}/{env}/bin/python'))} {shlex.quote(os.path.normpath(f'{pk.get("dir", ".")}/wheel'))}/*.whl"]
        run, home = [os.path.normpath(f"../{pk.get('dir', '.')}/{env}/bin/{run[0]}"), *run[1:]], "run"
    if home not in (".", ""):
        out.append(f"mkdir -p {shlex.quote(home)}")
    for f, text in sm.get("files", {}).items():
        f = os.path.normpath(f"{home}/{f}")
        out.append(f"mkdir -p {shlex.quote(os.path.dirname(f) or '.')} && printf %s {shlex.quote(text)} > {shlex.quote(f)}")
    return " && ".join(out + [at({"dir": home}, run, c.get("env"))])


def save(con, pid):
    """After the Build gate: tag, archive, record. What cannot be saved is said once and does not hold the project.

    @relation(SF-BLD-013, scope=function)"""
    proj = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    green, verdict = ((pack.records(con, pid, k, "3-build") or [None])[-1] for k in ("green_check", "verdict"))
    try:
        why = unfit(con, proj, green, verdict)
        if not why:
            return known_as(con, pid, json.loads(green["body"])) or _save(con, proj, green, verdict)
    except (OSError, ValueError, KeyError, build.BuildError, build.subprocess.SubprocessError) as e:
        why = f"{type(e).__name__}: {e}"[:400]
    db.event(con, "baseline_refused", pid, why=why)
    pack.point(con, pid, "4-verify", None, {"type": "information", "class": "information", "action": "baseline_refused", "blocking": False,
                                            "short": f"{proj['title'][:50]}: no working version was saved", "question": f"The build was accepted, but not saved as a baseline: {why}"})
    return None


def known_as(con, pid, g):
    """The last baseline's name when this build adds nothing to it: same code, same requirements and design, same set aside.
    It is not saved twice, and its checks go on counting."""
    b = last_baseline(con, pid)[1]
    if not b or b["code"] != g["code"] or {r["req"] for r in b["set_aside"]} != {r["req"] for r in g.get("set_aside") or []}:
        return None
    for kind in ("requirements", "design"):
        old, new = json.loads(con.execute("SELECT body FROM records WHERE id=?", (b["records"][kind],)).fetchone()[0]), pack.newest(con, pid, kind)[1]
        if {k: v for k, v in old.items() if k != "restored"} != {k: v for k, v in new.items() if k != "restored"}:
            return None
    return b["baseline"]


def _save(con, proj, green, verdict):
    pid, g, sha = proj["id"], json.loads(green["body"]), _git(proj, "rev-parse", "HEAD")
    n = len(pack.records(con, pid, "baseline")) + 1
    while (have := _git(proj, "rev-parse", "-q", "--verify", f"refs/tags/B{n}^{{commit}}", check=False)) and have != sha:
        n += 1   # a tag is never moved
    tag = f"B{n}"
    tar = db.STATE / "results" / pid / "baselines" / f"{tag}.tar.gz"
    tar.parent.mkdir(parents=True, exist_ok=True)
    build.write_archive(tar, build.commit_files(proj["repo"], sha), g["code"], pack.HASH_SKIP)
    if not have:
        _git(proj, "tag", tag, sha)
    ids = {k: i for k in KEPT if (i := (con.execute("SELECT MAX(id) FROM records WHERE project=? AND kind=? AND writer='runner'", (pid, k)).fetchone()[0]))}
    body = {"baseline": tag, "commit": sha, "code": g["code"], "check": green["id"], "verdict": verdict["id"],
            "archive": {"path": str(tar), "sha256": hashlib.sha256(tar.read_bytes()).hexdigest(), "left_out": build.NOT_ARCHIVED}, "start": start_command(proj, sha, tar, tag),
            "set_aside": g.get("set_aside") or [], "excused": [f["name"] for f in g.get("excused") or []],
            "open_questions": [r["id"] for r, b in hips.open_points(con, pid)], "records": ids,
            "frozen": [[r["path"], r["sha256"], r["reason"]] for r in con.execute("SELECT path, sha256, reason FROM frozen WHERE project=? ORDER BY path", (pid,))]}
    rid = pack.rec(con, pid, "baseline", "3-build", body, verdict["run"])
    db.event(con, "baseline", pid, record=rid, baseline=tag, commit=sha, code=g["code"])
    return tag


# ---- the counter ---------------------------------------------------------------------------------------------------


def grants(con, pid, since=0.0):
    """The owner's answers to a hang that let the work go on."""
    return [(r["created"], json.loads(r["body"])) for r in con.execute(
        "SELECT created, body FROM events WHERE project=? AND kind='hang_answered' AND created>? ORDER BY id", (pid, since))]


def _created(con, rid):
    return con.execute("SELECT created FROM records WHERE id=?", (rid,)).fetchone()[0] if rid else 0.0


def checks_used(con, pid):
    """The rounds that ended in a check since the last baseline or the owner's last answer to a hang: every full check, and
    every focused one that failed (a clean one only opens the full check). No reopen and no owner wish restarts it. Only checks
    that say what could be set aside (`parking`) count: the older ones of a project from before this rule ran without it.

    @relation(SF-LAB-008, scope=function)"""
    since = max([_created(con, last_baseline(con, pid)[0])] + [t for t, _ in grants(con, pid)])
    return sum(r["kind"] in FULL or not json.loads(r["body"]).get("all_pass") for r in con.execute(
        "SELECT kind, body FROM records WHERE project=? AND writer='runner' AND kind IN ('green_check','focus_check','verify_check','release_check') "
        "AND created>? AND json_type(body,'$.parking') IS NOT NULL AND json_extract(body,'$.restored') IS NULL", (pid, since)))


def spent(con, pid):
    """(USD of all runs of the project, runs without a cost, their part of the sum). A run that started and has no cost (it was
    killed, or still runs) counts with its budget, else its estimate, as in the daily cap. A run that never started costs nothing."""
    known, missing, guess = 0.0, 0, 0.0
    for r in con.execute("SELECT u.cost_usd, u.est_cost_usd, u.tooling, u.outcome FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=?", (pid,)):
        if r["cost_usd"] is not None:
            known += r["cost_usd"]
        elif r["tooling"] and r["outcome"] != "skipped":
            usd = json.loads(r["tooling"]).get("max_budget_usd") or r["est_cost_usd"] or 0
            missing, guess = missing + bool(usd), guess + usd
    return known + guess, missing, guess


def money_limit(con, pid):
    """(USD, set at) of the project, else of its lab; (None, 0) when the owner set none."""
    r = con.execute("SELECT r.body, r.created FROM records r WHERE r.kind=? AND (r.project=? OR r.project IN (SELECT l.id FROM projects l JOIN projects p "
                    "ON p.lab=l.lab WHERE l.kind='lab' AND p.id=?)) ORDER BY r.project=? DESC, r.id DESC LIMIT 1", (pack.MONEY_LIMIT_KIND, pid, pid, pid)).fetchone()
    return (json.loads(r["body"])["usd"], r["created"]) if r else (None, 0.0)


def waiting(con, pid):
    """The open question about a hang: (record, body), or None."""
    return next(((r, b) for r, b in hips.open_points(con, pid) if b.get("action") == HANG), None)


def hang(con, pid, run_id, planned):
    """Called where the work would go on (`planned` says how). Past a limit: stop everything and ask the owner once.

    @relation(SF-LAB-008, scope=function)"""
    if waiting(con, pid):
        return "hang"
    proj = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if pack.is_lab(proj):
        return None
    stage, n, (usd, missing, guess), (limit, set_at) = proj["stage"], checks_used(con, pid), spent(con, pid), money_limit(con, pid)
    given = grants(con, pid, set_at)
    money = limit is not None and usd - (given[-1][1]["spent"] if given else 0) >= limit
    if not money and (n < HANG_CHECKS or pack.stage_index(stage) < 3 or planned["kind"] == "plan"):
        return None
    base_id, base = last_baseline(con, pid)
    park = parkable(con, pid)
    more = not any(b["choice"] == MORE for _, b in (given if money else grants(con, pid, _created(con, base_id))))
    back = f"return to the last baseline ({base['baseline']})" if base and moved(con, proj, base) else None
    options = ([PARK] if park else []) + ([back] if back else []) + ([MORE] if more else []) + [STOP]
    fails = [f for f in (pack.newest_product_check(con, pid)[1] or {}).get("failures") or []]
    asks = [f"To set aside: {', '.join(f'{r} ({t})' for r, t in park['titles'].items())}. The work then goes on to the release, which names them." if park else
            "Nothing can be set aside: the last check does not fail through tests of single requirements alone." if fails else "",
            f"{base['baseline']} is the last working version; going back drops everything after it." if back else
            f"The last working version is {base['baseline']}." if base else "There is no working version yet to return to.",
            f"One more budget is {HANG_CHECKS} checks" + (f" and {limit:g} USD" if limit is not None else "") + ", once." if more else "The further budget was used."]
    older = con.execute("SELECT COUNT(*) FROM records WHERE project=? AND kind IN ('green_check','focus_check') AND json_type(body,'$.parking') IS NULL", (pid,)).fetchone()[0]
    since = "your last answer" if grants(con, pid, _created(con, base_id)) else base["baseline"] if base else \
        f"this limit exists ({older} older ones are not counted)" if older else "the start"
    rid = pack.point(con, pid, stage, run_id, {
        "stops_work": True, "owner_only": True, "class": "plan", "importance": 4, "action": HANG, "stage": stage,
        "short": f"{proj['title'][:50]}: hangs after " + (f"{usd:.0f} USD" if money else f"{n} checks without a working version"),
        "question": f"{n} checks since {since}, {usd:.2f} USD spent in all" + (f" (limit {limit:g})" if limit is not None else "")
                    + (f", {guess:.2f} of it estimated for {missing} runs without a recorded cost" if missing else "") + ". All work has stopped. "
                    + " ".join(a for a in asks if a) + " How should it end? Without an answer it waits and costs nothing.",
        "evidence": [{"locator": f"ledger record {pack.newest_product_check(con, pid)[0]} (the newest check)", "note": "\n".join(f"{f['name']}: {f.get('message', '')[:400]}" for f in fails[:12]) or "no failing test"}]
                    + ([{"locator": f"ledger record {base_id}", "note": f"{base['baseline']}: {base['start']}"}] if base else []),
        "options": options, "do_nothing_option": "", "recommendation": options[0], "default": STOP, "blocking": True, "blocks": [stage],
        "park": park, "baseline": base_id if back else None, "planned": planned})
    for r, b in list(hips.open_points(con, pid)):
        if (b.get("action") or "").startswith("idle:") or b.get("action") in MOOT:
            b.update({"status": "applied", "answer": "superseded: the project hangs", "answered_by": "runner", "superseded_by": rid})
            con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), r["id"]))
            con.execute("UPDATE tasks SET status='cancelled', note='the project hangs' WHERE created_by=? AND status IN ('queued','ready')", (f"hip:{r['id']}",))
    con.execute("UPDATE tasks SET status='cancelled', note='the project hangs' WHERE project=? AND status IN ('queued','ready') "
                "AND COALESCE(created_by,'') NOT LIKE 'hip:%'", (pid,))
    db.event(con, "hang", pid, record=rid, checks=n, spent=round(usd, 2), estimated=round(guess, 2), limit=limit)
    return "hang"


def parkable(con, pid):
    """What the newest check would need set aside, if it judged the present state and a requirement to verify is left."""
    rid, chk = pack.newest_product_check(con, pid)
    p = (chk or {}).get("parking")
    newer = con.execute("SELECT 1 FROM records WHERE project=? AND writer='runner' AND id>? AND kind IN ('requirements','design','test_suite','implementation','set_aside')",
                        (pid, rid or 0)).fetchone()
    reqs = {r["id"]: r for r in (pack.newest(con, pid, "requirements")[1] or {}).get("requirements", [])}
    stage = con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0]
    if pack.stage_index(stage) < 3 or not p or newer or not set(p["reqs"]) <= set(reqs) or not set(pack.must_ids(con, pid, test_only=True)) - set(p["reqs"]):
        return None
    return dict(p, check=rid, titles={r: reqs[r]["title"] for r in p["reqs"]})


def moved(con, proj, base):
    """True when there is something to return from: another product, or an earlier stage reopened, since the baseline."""
    return pack.stage_index(proj["stage"]) < 4 or not same_product(proj, "HEAD", base["commit"])


def same_product(proj, a, b):
    return build.commit_hash(proj["repo"], a, PAPERS) == build.commit_hash(proj["repo"], b, PAPERS)


# ---- the owner's answer --------------------------------------------------------------------------------------------


def refuse(con, proj, row, body, choice, writer, direction):
    """Why this answer cannot be taken now, or "". Asked before anything is written.

    @relation(SF-LAB-008, scope=function)"""
    from ...core.owner_actions import is_owner, owner_writer_refusal
    if body.get("action") != HANG:
        w = waiting(con, row["project"])
        return f"the project hangs and waits for the answer to record {w[0]['id']} first" if w and choice != STOP else ""
    if why := owner_writer_refusal(writer) or ("" if is_owner(writer) else "only the owner answers this question"):
        return why
    if proj["status"] != "active":
        return f"the project is {proj['status']}: nothing goes on there"
    if choice not in body["options"] and not direction:
        return f"choice must be one of {body['options']}"
    if con.execute("SELECT 1 FROM tasks WHERE project=? AND status='running'", (proj["id"],)).fetchone():
        return "a task of this project is running: wait until it ends"
    if choice == PARK and (parkable(con, proj["id"]) or {}).get("check") != body["park"]["check"]:
        return "the state of the project changed since the question"
    if choice.startswith("return to"):
        base = json.loads(con.execute("SELECT body FROM records WHERE id=?", (body["baseline"],)).fetchone()[0])
        try:
            if build.commit_hash(proj["repo"], base["commit"], pack.HASH_SKIP) != base["code"]:
                return f"the files of {base['baseline']} do not have the hash that was accepted"
        except build.subprocess.SubprocessError:
            return f"the commit of {base['baseline']} is not in the repository"
    return ""


def apply(con, proj, row, body, choice):
    """@relation(SF-LAB-008, scope=function)"""
    pid = proj["id"]
    if body.get("answered_by") in (hips.JUDGE_WRITER, hips.POLICY_WRITER):
        return "REFUSED: only the owner answers this question"
    db.event(con, "hang_answered", pid, record=row["id"], choice=choice, spent=spent(con, pid)[0])
    if choice == PARK:
        return _park(con, proj, row, body)
    if choice == MORE:
        return _go_on(con, proj, row, body["planned"])
    return _return(con, proj, row, body["baseline"])


def _go_on(con, proj, row, p):
    from ...core import gates, lifecycle
    if p["kind"] == "plan":
        lifecycle.queue_plan(con, pack, proj["id"], p["stage"], gates.effective_mode(con, proj["id"]))
        return "one more budget"
    did = pack.reopen(con, proj, p["stage"], row["run"], p["payload"]) if p["kind"] == "reopen" else \
        pack.new_round(con, proj, p["stage"], row["run"], p["why"], p["payload"])
    return f"one more budget ({did})"


def _park(con, proj, row, body):
    """The new list, then the full check again: only that check, its review and the Build gate make it a baseline.

    @relation(SF-BLD-014, scope=function)"""
    pid, old, new = proj["id"], set_aside(con, proj["id"]), body["park"]
    reqs = {r["id"]: r for r in pack.newest(con, pid, "requirements")[1]["requirements"]}
    have = {r["req"] for r in old["reqs"]}
    why = f"Set aside by the owner on {time.strftime('%Y-%m-%d')} (record {row['id']}): not met, its tests fail"
    pack.rec(con, pid, "set_aside", "3-build", {
        "reqs": old["reqs"] + [{"req": i, "title": reqs[i]["title"], "why": why, "fingerprint": fingerprint(reqs[i]), "point": row["id"], "decision": body.get("decision")}
                               for i in new["reqs"] if i not in have],
        "cases": sorted(set(old["cases"]) | set(new["cases"])), "failing": new["failing"]}, None)
    if proj["stage"] != "3-build":
        con.execute("UPDATE projects SET stage='3-build' WHERE id=?", (pid,))
        db.event(con, "reopened", pid, to="3-build", frm=proj["stage"], record=row["id"], owner=True)
    pack.queue(con, pid, "3-build", ["green_check"] + pack.review_tasks("3-build"), {"round": pack.next_round(con, pid, "3-build")})
    return f"set aside: {', '.join(new['reqs'])}; the full check runs again"


def _return(con, proj, row, base_id):
    """The baseline's files as a new commit and its records written again; nothing is removed or rewritten. An unstable test seen
    on dropped code goes with that code, as do the conditions carried since the baseline; one seen on the baseline's own product, and
    a product defect nobody worked with, stay.

    @relation(SF-BLD-015, scope=function)"""
    base = json.loads(con.execute("SELECT body FROM records WHERE id=?", (base_id,)).fetchone()[0])
    pid, tag, head = proj["id"], base["baseline"], _git(proj, "rev-parse", "HEAD")
    gone = []
    for r in pack.records(con, pid, "unstable"):
        sha = (con.execute("SELECT commit_sha FROM runs WHERE id=?", (r["run"],)).fetchone() or [None])[0]
        if r["id"] > base["check"] and sha and not same_product(proj, sha, base["commit"]):
            gone.append(r["id"])
    late = [r["id"] for r in pack.records(con, pid, "carried") if r["id"] > base_id]
    again = {}
    for kind, rid in base["records"].items():
        r = con.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
        b = dict(json.loads(r["body"]), restored={"baseline": tag, "record": rid})
        if kind == "charter":
            b = _charter(con, pid, b, tag)
        if kind == "test_suite":
            b.pop("unstable", None)   # an old answer must not explain a later sighting
        if kind == "implementation":
            b.update(wp_index="all", done=True, design_conflicts=[])
        again[kind] = pack.rec(con, pid, kind, r["stage"], b, None)
    if "set_aside" not in again and pack.newest(con, pid, "set_aside")[0]:
        again["set_aside"] = pack.rec(con, pid, "set_aside", "3-build", {"reqs": [], "cases": [], "restored": {"baseline": tag, "record": None}}, None)
    pack.unfreeze(con, proj, lambda reason: True, f"return to {tag}")
    for path, sha, reason in base["frozen"]:
        con.execute("INSERT INTO frozen(project, path, sha256, reason, writer, created) VALUES(?,?,?,?,?,?)", (pid, path, sha, reason, "runner", time.time()))
    new = head
    if _git(proj, "rev-parse", f"{head}^{{tree}}") != _git(proj, "rev-parse", f"{base['commit']}^{{tree}}"):
        new = _git(proj, "commit-tree", f"{base['commit']}^{{tree}}", "-p", head, "-m", f"return to {tag} (owner, record {row['id']})")
    pack.rec(con, pid, "returned", "4-verify", {"baseline": tag, "from_commit": head, "commit": new, "point": row["id"], "records": again, "dropped_unstable": gone, "dropped_carried": late}, None)
    db.event(con, "frozen", pid, files=[f[0] for f in base["frozen"]][:200], reason=f"return to {tag}")
    con.execute("UPDATE projects SET stage='4-verify' WHERE id=?", (pid,))
    db.event(con, "returned", pid, baseline=tag, frm=proj["stage"], to="4-verify", commit=new, record=row["id"])
    proj = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if ours := pack.product_defects(con, pid):
        pack.reopen(con, proj, "3-build", None, {"unstable_product_defects": ours}, owner=True)
    elif loose := pack.open_unstable(con, pid):
        pack.reopen(con, proj, "2-tests", None, {"unstable_tests": loose, "rule": f"Seen on the product of {tag}: find the cause of each and answer it in `unstable`."}, owner=True)
    else:
        pack.queue(con, pid, "4-verify", pack.round_plan("4-verify"), {"round": pack.next_round(con, pid, "4-verify")})
    if new != head:   # last: until here a failure leaves the files as they were. The owner's answer is one transaction around it
        _git(proj, "merge", "--ff-only", "-q", new)
    if interviews.is_on(con, pid):   # the cards are newer than the baseline: their file is written and locked again from the ledger
        expert.write_file(con, proj)
    return f"back to {tag} as commit {new[:12]}"


def _charter(con, pid, old, tag):
    """The charter of the baseline, plus which later amendments no longer apply."""
    now = json.loads(con.execute("SELECT body FROM records WHERE project=? AND kind='charter' ORDER BY id DESC LIMIT 1", (pid,)).fetchone()[0])
    late = now.get("dropped_amendments", []) + now.get("amendments", [])[len(old.get("amendments", [])):]
    if late:
        old["text"] += f"\n\n## Owner decision ({time.strftime('%Y-%m-%d')}): return to {tag}\nThese later amendments no longer apply:\n" \
                       + "\n".join(f"- {a['text']}" for a in late) + "\n"
        old["dropped_amendments"] = late
    return old


def sections(con, pid):
    """What the owner sees on the project page: each saved version with its start command, and what is set aside."""
    E, out = html.escape, []
    if rows := pack.records(con, pid, "baseline"):
        out.append((f"Working versions ({len(rows)})", "<ul>" + "".join(
            f"<li><b>{E(b['baseline'])}</b> {E(b['commit'][:12])}: <code>{E(b['start'])}</code>"
            + (f"<br>set aside: {E(', '.join(x['req'] for x in b['set_aside']))}" if b["set_aside"] else "") + "</li>" for b in (json.loads(r["body"]) for r in rows)) + "</ul>"))
    if a := set_aside(con, pid)["reqs"]:
        out.append((f"Requirements set aside ({len(a)})", "<ul>" + "".join(f"<li><b>{E(r['req'])}</b> {E(r['title'])}: {E(r['why'])}</li>" for r in a) + "</ul>"))
    return out
