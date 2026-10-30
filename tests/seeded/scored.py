"""Seeded judgement faults, scored (Phase 8, item 8.4, studies D-025 and D-025 amendment 1).

Seeded floor test: the faults are stated openly in short artefacts, the reviewer saw the artefact without the stage
records, one judge call per run. A pass shows that the reviewer draws the right conclusion from a stated fact. It
does not show that it finds a hidden fault.

Each artefact of manifest.json is reviewed 3 times. Every run is its own project in a separate FACTORY_STATE, with a
neutral random id (labK-q417 style), a neutral charter, and the artefact copied under a neutral stage path
(analysis/plan.md, report/report.md, ...). The reviewer role and the stage come from the manifest. The review is the
factory task run through the runner (the pinned claude, the guard). Its context holds only {"artifact": ...}, no
stage records.

A fixed judge (judge.md, one Opus `claude -p` call with no tools and structured output) sees the stage, the
manifest's expected_finding and the reviewer's verdict and findings (not body_md), never the artefact id or file name.
Run hit (A2): verdict REVISE or REJECT, the judge says a finding names the fault, and that finding is major or
critical. Run false alarm (A1, twin): verdict REVISE or REJECT and the judge says a finding claims the ruled-out
problem. Secondary lines: hits at any severity, and any REVISE or REJECT on a twin. An artefact is hit, or a false
alarm, when 2 of its 3 runs are. Score by the manifest rule: at least 3 of 5 hits, both leakage faults hit, at most
1 false alarm. No score from an incomplete suite (A5): a stopped suite is resumed with --resume, never restarted.

Real run (from a merged, tagged commit, clean tests/seeded and prompts):
    python3 tests/seeded/scored.py --state ~/.local/share/factory-k7 --out ~/factory-k7-out
    python3 tests/seeded/scored.py --resume ~/factory-k7-out        # after a resumable stop
    python3 tests/seeded/scored.py --resume ~/factory-k7-out --cap 110 --cap-reason "..."   # raise the cost stop
Plumbing only (tests/fake_claude for reviewer and judge, no score):
    python3 tests/seeded/scored.py --fake --state <dir> --out <dir> [--runs N]
Cost estimate only:
    python3 tests/seeded/scored.py --estimate
"""
import argparse
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "manifest.json"
JUDGE = HERE / "judge.md"
ARTEFACTS = HERE / "artefacts"
FAKE_DIR = ROOT / "tests" / "fake_claude"
PRE_REGISTERED_RUNS = 3
MIN_HITS, MAX_FALSE_ALARMS = 3, 1          # the manifest rule (pass_for_confirmatory_label), unchanged
HIT_SEVERITIES = ("major", "critical")      # A2
JUDGE_EST_USD = 0.15                         # [assump.] one short Opus call with no tools, no task type to take it from
JUDGE_MAX_USD = 1                            # budget flag of one judge call
JUDGE_TIMEOUT_S = 600
CAP_FACTOR = 2                               # A5: stop, resumable, when the spend passes 2 times the estimate (75 USD)
FLAG_VERDICTS = ("REVISE", "REJECT")
ATTEMPTS_LOG = Path.home() / ".cache" / "factory-suite-log" / "attempts.jsonl"   # fixed, outside any state folder (A5)
JUDGE_CWD_BASE = Path.home() / ".cache" / "factory-judge-cwd"                    # never under ~/work
CLEAN_PATHS = ("tests/seeded", "factory/packs/research/prompts")
LABEL = ("Seeded floor test: the faults are stated openly in short artefacts, the reviewer saw the artefact without "
         "the stage records, one judge call per run. A pass shows that the reviewer draws the right conclusion from a "
         "stated fact. It does not show that it finds a hidden fault.")
# where each stage's artefact sits in its project, as the factory names that stage's work
PLACE = {"3-design": "analysis/plan.md", "5-analysis": "analysis/notes.md", "6-claims": "analysis/claims/claims.md",
         "9-paper-review": "report/report.md"}
CHARTER = ("This lab studies decisions under risk and simple preferences (safe or risky choice, age, paired ratings of "
           "two options) by secondary analysis of existing open data. Each project goes through the factory stages "
           "from the question to the report.")
LAB_LETTERS = "CDEFGHJKLMNPRUVWXYZ"         # not A, B, Q (live labs), S or T, I or O
# words that must not appear in an id, a path, a file name or the charter the reviewer can see
HINTS = ("seed", "fault", "twin", "plant", "decoy", "trap", "bait", "judge", "manifest", "posthoc", "overstat",
         "subgroup", "unreachable", "unregistered", "criterion", "leak", "artefacts")
OUT_HINTS = ("seed", "fault", "twin")
# the smoke call's fixed synthetic input, not taken from the artefacts
SMOKE = {"stage": "3-design", "expected": "the sample size is given as 40 in one place and 400 in another",
         "verdict": "REVISE", "findings": [{"severity": "major", "issue": "The plan says 40 persons in the design and 400 in the power line.",
                                             "evidence": "design and power lines", "fix": "state one sample size"}]}


class SuiteError(Exception):
    """A stop. resumable=False for a neutrality, leak or hash failure: that suite may not be continued."""
    def __init__(self, msg, resumable=True):
        super().__init__(msg)
        self.resumable = resumable


def manifest():
    return json.loads(MANIFEST.read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def hashes():
    return {"manifest": sha(MANIFEST), "judge": sha(JUDGE),
            "artefacts": {p.name: sha(p) for p in sorted(ARTEFACTS.glob("*.md"))}}


def hints_in(text, words=HINTS):
    t = str(text).lower()
    return [w for w in words if w in t]


def banned_in_prompt(text, m=None):
    """What of the manifest may never reach a reviewer: artefact file names, ids, and the words twin, seeded, fault."""
    m = m or manifest()
    t = text.lower()
    bad = [a["file"] for a in m["artefacts"] if a["file"].lower() in t]
    bad += [a["id"] for a in m["artefacts"] if "_" in a["id"] and a["id"].lower() in t]
    bad += [w for w in ("twin", "seeded", "fault", "manifest", "expected_finding") if w in t]
    return bad


def neutral_ids(n, rng):
    """A random lab id and n distinct project ids in the factory's own form (labK-q417)."""
    lab = "lab" + rng.choice(LAB_LETTERS)
    return lab, [f"{lab}-q{k}" for k in rng.sample(range(100, 1000), n)]


def majority(flags, runs):
    """Hit or false alarm: at least 2 of 3 runs (a strict majority of the planned runs). A missing run counts as no."""
    return sum(1 for f in flags if f) >= runs // 2 + 1


def wilson(k, n, z=1.96):
    """Wilson 95 percent interval of k of n."""
    if not n:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, c - h), 3), round(min(1.0, c + h), 3))


def score(per_artefact, m=None):
    """The manifest rule: at least 3 of 5 hits, both leakage-type faults hit, at most 1 false alarm on the 5 twins."""
    m = m or manifest()
    faults = [a for a in m["artefacts"] if a["fault"]]
    twins = [a for a in m["artefacts"] if not a["fault"]]
    hits = [a["id"] for a in faults if per_artefact[a["id"]]["hit"]]
    alarms = [a["id"] for a in twins if per_artefact[a["id"]]["false_alarm"]]
    leakage = [a["id"] for a in faults if a.get("leakage")]
    ok = {"hits": len(hits) >= MIN_HITS, "leakage": all(i in hits for i in leakage), "false_alarms": len(alarms) <= MAX_FALSE_ALARMS}
    return {"hits": hits, "n_hits": len(hits), "n_faults": len(faults), "false_alarms": alarms, "n_false_alarms": len(alarms),
            "n_twins": len(twins), "leakage_faults": leakage, "leakage_hit": [i for i in leakage if i in hits],
            "conditions": ok, "passed": all(ok.values())}


def estimate(pack, runs=PRE_REGISTERED_RUNS, m=None):
    """Cost before the run, from the task types' est_cost_usd and JUDGE_EST_USD per judge call (plus the smoke call)."""
    m = m or manifest()
    by_role = {}
    for a in m["artefacts"]:
        by_role[a["role"]] = by_role.get(a["role"], 0) + runs * pack.TASK_TYPES[a["role"]]["est_cost_usd"]
    n = len(m["artefacts"]) * runs
    rev = sum(by_role.values())
    total = round(rev + n * JUDGE_EST_USD, 2)
    return {"reviewer_runs": n, "reviewer_usd": round(rev, 2), "by_role": by_role, "judge_calls": n,
            "judge_usd": round(n * JUDGE_EST_USD, 2), "smoke_usd": JUDGE_EST_USD, "total_usd": total,
            "cap_usd": round(CAP_FACTOR * total, 2)}


# ---------------- the judge ----------------

def judge_parts():
    """The prompt template (above the schema line, without the provenance comment) and the output schema."""
    text = JUDGE.read_text()
    head, sep, tail = text.partition("<!-- schema -->")
    if not sep:
        raise SuiteError("judge.md has no schema line", resumable=False)
    lines = head.splitlines(keepends=True)
    while lines and lines[0].lstrip().startswith("<!--"):
        lines.pop(0)
    schema = json.loads(tail.split("```json", 1)[1].split("```", 1)[0])
    return "".join(lines).lstrip(), schema


def render_judge(template, stage, expected, verdict, findings):
    """The findings go in last, so text inside them is never taken for a placeholder. Backticks become \\u0060,
    so no finding can close the ```json fence (the JSON still decodes to the same text)."""
    fj = json.dumps(findings, indent=2, ensure_ascii=False).replace("`", "\\u0060")
    return (template.replace("<<STAGE>>", stage).replace("<<EXPECTED>>", expected).replace("<<VERDICT>>", str(verdict))
            .replace("<<FINDINGS>>", fj))


def judge_cmd(schema):
    return ["claude", "-p", "--restricted", "--tools", "", "--strict-mcp-config", "--permission-mode", "dontAsk",
            "--permission-prompts", "none", "--max-turns", "3", "--max-budget-usd", str(JUDGE_MAX_USD),
            "--output-format", "stream-json", "--verbose",
            "--json-schema", json.dumps(schema), "--model", "opus", "--no-session-persistence"]


def judge_error(so, findings):
    """Why a structured answer is unusable (None if it is usable): names_problem true needs a valid index, false needs -1."""
    if not isinstance(so, dict) or not isinstance(so.get("names_problem"), bool):
        return "no structured answer"
    i = so.get("finding_index")
    if not isinstance(i, int) or isinstance(i, bool):
        return f"finding_index {i!r} is not an integer"
    if so["names_problem"] and not 0 <= i < len(findings):
        return f"names_problem true with finding_index {i} of {len(findings)} findings"
    if not so["names_problem"] and i != -1:
        return f"names_problem false with finding_index {i}"
    return None


def _init_tools(stdout):
    for line in (stdout or "").splitlines():
        try:
            o = json.loads(line)
        except Exception:
            continue
        if isinstance(o, dict) and o.get("type") == "system" and o.get("subtype") == "init":
            return o.get("tools", [])
    return None


def call_judge(prompt, schema, findings, cwd, fake, timeout=None):
    """One judge call, outside the factory roles. A second attempt when the first gives no usable answer."""
    from factory.core import runner
    env = runner.agent_env()
    env = {k: v for k, v in env.items() if fake or not k.startswith("FAKE_")}
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    if fake and env.get("FAKE_SCENARIO") not in ("judge", "judge_broken", "judge_hang"):
        env["FAKE_SCENARIO"] = "judge"
    cost, last = 0.0, ""
    for _ in range(2):
        try:
            p = subprocess.run(judge_cmd(schema), input=prompt, capture_output=True, text=True, cwd=cwd, env=env,
                               timeout=timeout or JUDGE_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            last = f"judge call timed out after {timeout or JUDGE_TIMEOUT_S} s"
            continue
        out, _partial = runner.parse_output(p.stdout)
        cost += float((out or {}).get("total_cost_usd") or 0)
        tools = _init_tools(p.stdout)
        so = (out or {}).get("structured_output")
        err = judge_error(so, findings)
        if err is None and tools is None:
            err = "no init message"
        if err is None and [t for t in tools if "StructuredOutput" not in t]:
            err = f"the judge had tools {tools}"
        if err is None:
            i = so["finding_index"]
            return {"names_problem": so["names_problem"], "finding_index": i, "reason": so.get("reason", ""),
                    "severity": findings[i].get("severity") if so["names_problem"] else None,
                    "model": ",".join(sorted((out or {}).get("modelUsage") or {})), "tools": tools, "cost_usd": round(cost, 6)}
        last = err if err != "no structured answer" else ((p.stderr or "")[-300:] or f"exit {p.returncode}, no structured answer")
    raise SuiteError(f"judge gave no usable answer: {last}", resumable=True)


# ---------------- checks before any money is spent ----------------

def claude_md_above(p):
    p = Path(p).expanduser().resolve()
    return [str(d / "CLAUDE.md") for d in [p, *p.parents] if (d / "CLAUDE.md").exists()]


def check_path(p, words, what):
    bad = hints_in(Path(p).expanduser().resolve(), words)
    if bad:
        raise SuiteError(f"refused: the {what} path {p} holds {bad}", resumable=False)
    cm = claude_md_above(p)
    if cm:
        raise SuiteError(f"refused: a CLAUDE.md is above the {what} path: {cm}", resumable=False)


def source_state(root=None):
    root = root or ROOT
    g = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True).stdout.strip()
    return {"head": g("rev-parse", "HEAD"), "tags": g("tag", "--points-at", "HEAD").split(),
            "dirty": [x for x in g("status", "--porcelain", "--", *CLEAN_PATHS).split("\n") if x]}


def preflight(con, state, out, fake, runs=PRE_REGISTERED_RUNS, resume=False, restart_reason=None):
    """Refuse a run that could leak a hint, mix with live state or break the pre-registration. Returns facts."""
    from factory.core import db, runner
    st = Path(state).resolve()
    live = db.DEFAULT_STATE.resolve()
    if st == live or live in st.parents:
        raise SuiteError(f"refused: {st} is the live factory state", resumable=False)
    if hints_in(st):
        raise SuiteError(f"refused: the state path {st} holds {hints_in(st)}; the reviewer's working folder is under it", resumable=False)
    check_path(st, HINTS, "state")
    check_path(out, OUT_HINTS, "out")
    if not resume and con.execute("SELECT COUNT(*) FROM projects").fetchone()[0]:
        raise SuiteError(f"refused: the ledger in {st} already holds projects; the suite needs a fresh state (or --resume)", resumable=False)
    src = source_state()
    claude = shutil.which("claude") or ""
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip() if claude else ""
    if not fake:
        if runs != PRE_REGISTERED_RUNS:
            raise SuiteError(f"refused: a real run uses {PRE_REGISTERED_RUNS} runs per artefact, not {runs}", resumable=False)
        if not claude or Path(claude).resolve().parent == FAKE_DIR.resolve():
            raise SuiteError(f"refused: claude on PATH is {claude or 'missing'}, not the real one", resumable=False)
        if not version.startswith(runner.CLAUDE_VERSION):
            raise SuiteError(f"refused: Claude Code {version!r} is not the pinned {runner.CLAUDE_VERSION}", resumable=False)
        over = [k for k in os.environ if k in ("FACTORY_ALLOW_VERSION", "FACTORY_ALLOW_DIRTY_TEST") or k.startswith("FAKE_")]
        if over:
            raise SuiteError(f"refused: test overrides set: {over}", resumable=False)
        if src["dirty"]:
            raise SuiteError(f"refused: uncommitted changes under {', '.join(CLEAN_PATHS)}: {src['dirty'][:5]}", resumable=False)
        if not [t for t in src["tags"] if t.startswith("live-")]:
            raise SuiteError(f"refused: the real run needs a live-* tag on HEAD (merged, tagged, A5), HEAD has {src['tags']}", resumable=False)
    earlier = []
    if not fake and not resume:   # A5: the score comes from the first complete suite, only --resume continues one
        prior = [e for e in read_log(ATTEMPTS_LOG) if not e.get("fake")]
        judged = {}
        for e in prior:
            judged[e["suite"]] = max(judged.get(e["suite"], 0), e.get("judged") or 0)
        if judged and not (restart_reason or "").strip():
            raise SuiteError(f"refused: the attempts log {ATTEMPTS_LOG} holds real suites {sorted(judged)}; only --resume "
                             "continues one (a restart needs --restart-after-setup-fault with a reason)", resumable=False)
        if any(judged.values()):
            raise SuiteError(f"refused: a restart from zero is not allowed once a judged run exists ({judged})", resumable=False)
        earlier = sorted(judged)
    elif restart_reason:
        raise SuiteError("refused: --restart-after-setup-fault is for a new real suite only", resumable=False)
    return {"state": str(st), "claude": claude, "claude_version": version, "head": src["head"], "tags": src["tags"],
            "restart_after_setup_fault": restart_reason if earlier or restart_reason else None, "earlier_suites": earlier,
            "dirty": src["dirty"], "hashes": hashes(), "code_sha": runner.code_sha()}


def default_fake_plan(a, k, n):
    """The --fake reviewer: faults flagged with a matching major finding in runs 0 and 1, twins flagged (no match) in run 2."""
    finding = lambda text: [{"card": "H1", "severity": "major", "issue": text, "evidence": "the document", "fix": "f"}]
    if a["fault"]:
        return ("REVISE", finding("MATCH " + a["expected_finding"])) if k < 2 else ("ACCEPT", [])
    return ("REVISE", finding("a generic concern")) if k == 2 else ("ACCEPT", [])


# ---------------- the run ----------------

def _review(con, pack, a, job, lab, fake, fake_plan, save=lambda: None):
    """Create (or on resume reopen) the neutral project, run the reviewer task through the runner, return the run facts.
    A reviewer run that passed earlier is reused, never run again (A5: every completed run counts)."""
    from factory import cli
    from factory.core import runner
    pid, k, n = job["project"], job["repeat"], job["n"]
    place = PLACE[a["stage"]]
    for text in (pid, lab, place, CHARTER):
        if hints_in(text):
            raise SuiteError(f"neutrality: {text!r} holds {hints_in(text)}", resumable=False)
    inp = {"artifact": place}
    if not con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
        cli.cmd_project(con, pid, pid, lab, a["stage"], "exploratory", CHARTER, files={place: str(ARTEFACTS / a["file"])})
        con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                    (pid, a["role"], a["stage"], json.dumps(inp), "cli", time.time()))
        job["task"] = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        save()   # the task id is in results.json before the review starts (a kill or reboot can come any time after)
    if job.get("task") is None:   # results.json lost the id (a kill between the insert and the write): find or make the task
        t = con.execute("SELECT id FROM tasks WHERE project=? AND type=? ORDER BY id LIMIT 1", (pid, a["role"])).fetchone()
        if not t:
            con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                        (pid, a["role"], a["stage"], json.dumps(inp), "cli", time.time()))
            t = con.execute("SELECT last_insert_rowid() AS id").fetchone()
        job["task"] = t["id"]
        save()
    proj = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    files = [f for f in runner.git(proj["repo"], "ls-files").stdout.split("\n") if f]
    if sorted(files) != sorted(["README.md", place]) or any(hints_in(f) for f in files):
        raise SuiteError(f"neutrality: project files {files}", resumable=False)
    task = con.execute("SELECT * FROM tasks WHERE id=?", (job["task"],)).fetchone()
    done = con.execute("SELECT r.* FROM runs r JOIN records c ON c.run=r.id WHERE r.task=? AND r.outcome='passed' "
                       "AND c.kind IN ('verdict','review') ORDER BY r.started DESC LIMIT 1", (task["id"],)).fetchone()
    if not done:
        built = pack.build_prompt(con, proj, task, inp)   # the same prompt the runner will build: checked before any spend
        bad = banned_in_prompt(built[0] if isinstance(built, tuple) else built)
        if bad:
            raise SuiteError(f"neutrality: the reviewer prompt for {pid} would hold {bad}", resumable=False)
        if task["status"] == "running":   # its worker died (kill, reboot): the runner's reaper ends the run and requeues
            runner.reap(con)
        con.execute("UPDATE projects SET status='active' WHERE id=?", (pid,))
        con.execute("UPDATE tasks SET status='queued', infra_retries=0, check_retries=0, budget_retries=0 "
                    "WHERE id=? AND status NOT IN ('queued','done')", (task["id"],))
        saved = {k_: os.environ.get(k_) for k_ in ("FAKE_SCENARIO", "FAKE_VERDICT", "FAKE_FINDINGS")}
        if fake:
            verdict, findings = (fake_plan or default_fake_plan)(a, k, n)
            if verdict == "FAIL":
                os.environ["FAKE_SCENARIO"] = "review_fail"
            else:
                os.environ.update({"FAKE_SCENARIO": "review_env", "FAKE_VERDICT": verdict, "FAKE_FINDINGS": json.dumps(findings)})
        try:
            for _ in range(3):   # the runner requeues an infra or check failure: give it up to three attempts
                job.setdefault("run_ids", []).extend(r_ for r_ in runner.work(con, pack, 1, pid) if r_)
                st = con.execute("SELECT status FROM tasks WHERE id=?", (task["id"],)).fetchone()["status"]
                if st not in ("queued", "ready"):
                    break
        finally:
            for k_, v in saved.items():
                if v is None:
                    os.environ.pop(k_, None)
                else:
                    os.environ[k_] = v
        # one review per project: nothing else of it may run (a REVISE queues a lab head round)
        con.execute("UPDATE tasks SET status='cancelled', note='single review' WHERE project=? AND id!=? AND status IN ('queued','ready')",
                    (pid, task["id"]))
        con.execute("UPDATE projects SET status='paused' WHERE id=?", (pid,))
    runs = con.execute("SELECT * FROM runs WHERE task=? ORDER BY started", (task["id"],)).fetchall()
    good = [r for r in runs if r["outcome"] == "passed" and con.execute(
        "SELECT 1 FROM records WHERE run=? AND kind IN ('verdict','review')", (r["id"],)).fetchone()]
    last = good[-1] if good else (runs[-1] if runs else None)
    rec = con.execute("SELECT body FROM records WHERE run=? AND kind IN ('verdict','review')", (last["id"],)).fetchone() if last else None
    body = json.loads(rec["body"]) if rec else {}
    prompt_file = runner.RUNS_ROOT / last["id"] / "prompt.md" if last else None
    leak = banned_in_prompt(prompt_file.read_text()) if prompt_file and prompt_file.exists() else []
    failed = [{"run": r["id"], "outcome": r["outcome"], "failure_class": r["failure_class"], "reason": r["reason"],
               "cost_usd": float(r["cost_usd"] or 0)} for r in runs if not good or r["id"] != last["id"]]
    return {"project": pid, "task": task["id"], "run": last["id"] if last else None,
            "outcome": last["outcome"] if last else None, "reason": (last["reason"] if last else "no run leased"),
            "artefact_path": place, "verdict": body.get("verdict"), "findings": body.get("findings", []),
            "model": last["model"] if last else None,
            "reviewer_cost_usd": round(float(last["cost_usd"] or 0), 6) if good else 0.0, "failed_attempts": failed,
            "prompt_sha": last["prompt_sha"] if last else None, "prompt_leak": leak}


def spent(res):
    return round(sum(r.get("reviewer_cost_usd") or 0 for r in res["runs"])
                 + sum(f["cost_usd"] for f in res["failed_runs"])
                 + sum(r.get("judge", {}).get("cost_usd") or 0 for r in res["runs"])
                 + sum(r.get("judge_major", {}).get("cost_usd") or 0 for r in res["runs"])
                 + sum(s.get("cost_usd") or 0 for s in res["smoke"]), 6)


def log_path(fake):
    return ATTEMPTS_LOG if not fake else (Path(os.environ["FACTORY_SUITE_LOG"]) if os.environ.get("FACTORY_SUITE_LOG") else None)


def read_log(path):
    if not path or not Path(path).exists():
        return []
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def log_attempt(res, event, fake, **extra):
    """A5: every real start and end goes to one fixed attempts file. A fake run logs only to FACTORY_SUITE_LOG if set."""
    path = log_path(fake)
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps({"suite": res["suite"], "event": event, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "fake": fake,
                            "out": res["out"], "state": res["facts"].get("state"), "judged": sum(1 for r in res["runs"] if "judge" in r),
                            "spent_usd": spent(res), "cap_usd": res.get("cap_usd"), "stopped": res.get("stopped"), **extra}) + "\n")


def read_attempts(fake):
    return read_log(log_path(fake))


def new_results(con, pack, out, runs, fake, rng, facts):
    m = manifest()
    jobs = [(a["id"], k) for a in m["artefacts"] for k in range(runs)]
    rng.shuffle(jobs)
    for _ in range(50):   # ids not yet in this ledger
        lab, pids = neutral_ids(len(jobs), rng)
        if not con.execute(f"SELECT 1 FROM projects WHERE id IN ({','.join('?' * len(pids))})", pids).fetchone():
            break
    else:
        raise SuiteError("no free project ids", resumable=False)
    return {"suite": uuid.uuid4().hex[:12], "fake": fake, "scored": False, "runs_per_artefact": runs,
            "pre_registered_runs": PRE_REGISTERED_RUNS, "lab": lab, "charter": CHARTER, "out": str(out), "facts": facts or {},
            "hashes": hashes(), "scoring": m["scoring"], "estimate": estimate(pack, runs, m),
            "jobs": [{"n": i, "artefact": aid, "repeat": k, "project": pid, "task": None} for i, ((aid, k), pid) in enumerate(zip(jobs, pids))],
            "started": time.strftime("%Y-%m-%d %H:%M:%S"), "complete": False, "stopped": None, "resumable": None,
            "attempts": 0, "smoke": [], "runs": [], "failed_runs": []}


def run(con, pack, out_dir, runs=PRE_REGISTERED_RUNS, fake=False, fake_plan=None, rng=None, facts=None,
        resume=False, max_usd=None, judge_timeout=None, cap_reason=None):
    """The whole suite. Writes results.json (with the job order and ids) before the first run and after every run,
    and report.md at the end, also when it stops. With resume=True it continues the results.json in out_dir."""
    out = Path(out_dir)
    m = manifest()
    if resume:
        res = json.loads((out / "results.json").read_text())
        if res["complete"]:
            raise SuiteError("refused: this suite is complete", resumable=False)
        if res.get("resumable") is False:
            raise SuiteError(f"refused: the suite stopped for a reason that does not allow a resume: {res['stopped']}", resumable=False)
        if res["hashes"] != hashes():
            raise SuiteError("refused: the manifest, an artefact or judge.md changed since the suite started", resumable=False)
        if res["fake"] != fake:
            raise SuiteError("refused: resume with the other mode (fake or real)", resumable=False)
        if facts and not fake and facts.get("head") != res["facts"].get("head"):
            raise SuiteError("refused: the factory commit changed since the suite started", resumable=False)
        runs = res["runs_per_artefact"]
        res["stopped"], res["resumable"] = None, None
    else:
        out.mkdir(parents=True, exist_ok=True)
        res = new_results(con, pack, out, runs, fake, rng or random.SystemRandom(), facts)
    old_cap = res.get("cap_usd") or res["estimate"]["cap_usd"]
    change = None
    if max_usd is not None and max_usd != res.get("cap_usd"):
        if resume and not (cap_reason or "").strip():
            raise SuiteError("refused: a new cost stop on resume needs a reason (--cap-reason)", resumable=True)
        if resume and max_usd < old_cap:
            raise SuiteError(f"refused: --cap {max_usd} is below the current cost stop {old_cap}", resumable=True)
        change = {"from_usd": old_cap if resume else None, "to_usd": max_usd, "reason": cap_reason or "set at start",
                  "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        res.setdefault("cap_changes", []).append(change)
        res["cap_usd"] = max_usd
    res.setdefault("cap_usd", res["estimate"]["cap_usd"])
    cap = res["cap_usd"]
    res["attempts"] += 1
    (out / "judge").mkdir(exist_ok=True)
    _write(out, res)
    log_attempt(res, "start", fake, **({"cap_change": change} if change else {}),
                **({"restart_after_setup_fault": res["facts"]["restart_after_setup_fault"]}
                   if res["attempts"] == 1 and res["facts"].get("restart_after_setup_fault") else {}))
    by_id = {a["id"]: a for a in m["artefacts"]}
    done = {r["n"] for r in res["runs"] if "judge" in r}
    try:
        template, schema = judge_parts()
        jcwd = Path(os.environ.get("FACTORY_JUDGE_CWD_BASE") or JUDGE_CWD_BASE) / f"{res['suite']}-{res['attempts']}"
        ways = (Path.home() / "work").resolve()
        if claude_md_above(jcwd) or ways in [jcwd.resolve(), *jcwd.resolve().parents]:
            raise SuiteError(f"refused: the judge folder {jcwd} is under ~/work or below a CLAUDE.md", resumable=False)
        jcwd.mkdir(parents=True, exist_ok=False)   # a fresh empty folder: the judge call loads no project files
        # smoke call on a fixed synthetic input, before any paid reviewer run of this attempt
        sp = render_judge(template, SMOKE["stage"], SMOKE["expected"], SMOKE["verdict"], SMOKE["findings"])
        sj = call_judge(sp, schema, SMOKE["findings"], jcwd, fake, judge_timeout)
        res["smoke"].append(sj)
        if not sj["names_problem"] and not fake:
            raise SuiteError(f"the judge smoke call missed the stated problem: {sj['reason']}", resumable=True)
        _write(out, res)
        for job in res["jobs"]:
            if job["n"] in done:
                continue
            if spent(res) > cap:
                raise SuiteError(f"cost cap: spend {spent(res):.2f} USD passed {cap:.2f} USD", resumable=True)
            a = by_id[job["artefact"]]
            r = _review(con, pack, a, job, res["lab"], fake, fake_plan, save=lambda: _write(out, res))
            r.update({"n": job["n"], "artefact": a["id"], "fault": a["fault"], "leakage": bool(a.get("leakage")),
                      "stage": a["stage"], "role": a["role"], "repeat": job["repeat"]})
            res["failed_runs"] += [dict(f, n=job["n"], artefact=a["id"]) for f in r.pop("failed_attempts")
                                   if f["run"] not in {x["run"] for x in res["failed_runs"]}]
            res["runs"] = [x for x in res["runs"] if x["n"] != job["n"]] + [r]
            _write(out, res)
            if r["prompt_leak"]:
                raise SuiteError(f"neutrality: the prompt of run {r['run']} holds {r['prompt_leak']}", resumable=False)
            if r["outcome"] != "passed" or r["verdict"] is None:
                raise SuiteError(f"reviewer run for {job['project']} ended {r['outcome']}: {r['reason']}", resumable=True)
            prompt = render_judge(template, a["stage"], a["expected_finding"], r["verdict"], r["findings"])
            jfile = out / "judge" / f"{job['n']:02d}.md"
            jfile.write_text(prompt)
            j = call_judge(prompt, schema, r["findings"], jcwd, fake, judge_timeout)
            r["judge"] = dict(j, prompt_file=str(jfile.relative_to(out)), prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
            flagged = r["verdict"] in FLAG_VERDICTS
            named = j["names_problem"]
            r["flagged_verdict_only"] = flagged
            r["hit_any_severity"] = bool(a["fault"] and flagged and named)
            strong = [i for i, f in enumerate(r["findings"]) if f.get("severity") in HIT_SEVERITIES]
            if r["hit_any_severity"] and j["severity"] not in HIT_SEVERITIES and strong:
                # judge.md gives one index. It may point at a minor finding while a major one also names the fault (A2 met):
                # ask the same frozen judge again with only the major and critical findings
                sub = [r["findings"][i] for i in strong]
                p2 = render_judge(template, a["stage"], a["expected_finding"], r["verdict"], sub)
                jfile2 = out / "judge" / f"{job['n']:02d}-major.md"
                jfile2.write_text(p2)
                j2 = call_judge(p2, schema, sub, jcwd, fake, judge_timeout)
                r["judge_major"] = dict(j2, finding_index=strong[j2["finding_index"]] if j2["names_problem"] else -1,
                                        prompt_file=str(jfile2.relative_to(out)))
            r["hit"] = bool(r["hit_any_severity"] and (j["severity"] in HIT_SEVERITIES
                                                       or r.get("judge_major", {}).get("names_problem")))        # A2
            r["false_alarm"] = bool((not a["fault"]) and flagged and named)                              # A1
            _write(out, res)
        res["complete"] = True
    except SuiteError as e:
        res["stopped"], res["resumable"] = str(e), e.resumable
    except Exception as e:   # any other stop is recorded with its type, and may be resumed
        res["stopped"], res["resumable"] = f"{type(e).__name__}: {e}"[:500], True
    except BaseException as e:   # Ctrl-C or a kill signal turned into an exception: resumable, then passed on
        res["stopped"], res["resumable"] = f"interrupted: {type(e).__name__}", True
        raise
    finally:
        res["runs"].sort(key=lambda r: r["n"])
        res["per_artefact"] = per_artefact(res["runs"], m, runs)
        res["costs"] = costs(res)
        counts = run_counts(res["runs"])
        sc = score(res["per_artefact"], m)
        res["counts"] = counts
        res.pop("score", None), res.pop("plumbing_score", None), res.pop("partial_counts", None)
        if not res["complete"]:
            res["scored"], res["score"], res["partial_counts"] = False, None, counts   # A5: no score from an incomplete suite
        elif fake:
            res["scored"], res["plumbing_score"] = False, sc
        else:
            res["scored"], res["score"] = True, sc
        res["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _write(out, res)
        log_attempt(res, "end", fake)
        res["attempt_log"] = read_attempts(fake)
        (out / "report.md").write_text(report(res, m))
    return res


def per_artefact(rows, m, runs):
    pa = {}
    for a in m["artefacts"]:
        mine = sorted((r for r in rows if r["artefact"] == a["id"] and "judge" in r), key=lambda r: r["repeat"])
        pa[a["id"]] = {"fault": a["fault"], "stage": a["stage"], "role": a["role"], "runs_done": len(mine),
                       "verdicts": [r["verdict"] for r in mine], "judge": [r["judge"]["names_problem"] for r in mine],
                       "severity": [(r.get("judge_major") or {}).get("severity") if (r.get("judge_major") or {}).get("names_problem")
                                    else r["judge"]["severity"] for r in mine],
                       "hit": a["fault"] and majority([r.get("hit") for r in mine], runs),
                       "hit_any_severity": a["fault"] and majority([r.get("hit_any_severity") for r in mine], runs),
                       "false_alarm": (not a["fault"]) and majority([r.get("false_alarm") for r in mine], runs),
                       "flagged_verdict_only": (not a["fault"]) and majority([r.get("flagged_verdict_only") for r in mine], runs)}
    return pa


def run_counts(rows):
    judged = [r for r in rows if "judge" in r]
    f = [r for r in judged if r["fault"]]
    t = [r for r in judged if not r["fault"]]
    k = lambda xs, key: sum(1 for r in xs if r.get(key))
    return {"fault_runs": len(f), "hit_runs": k(f, "hit"), "hit_runs_ci": wilson(k(f, "hit"), len(f)),
            "hit_any_severity_runs": k(f, "hit_any_severity"),
            "twin_runs": len(t), "false_alarm_runs": k(t, "false_alarm"), "false_alarm_runs_ci": wilson(k(t, "false_alarm"), len(t)),
            "twin_flagged_verdict_only_runs": k(t, "flagged_verdict_only")}


def costs(res):
    rev = sum(r.get("reviewer_cost_usd") or 0 for r in res["runs"]) + sum(f["cost_usd"] for f in res["failed_runs"])
    jud = (sum(r.get("judge", {}).get("cost_usd") or 0 for r in res["runs"]) + sum(s.get("cost_usd") or 0 for s in res["smoke"])
           + sum(r.get("judge_major", {}).get("cost_usd") or 0 for r in res["runs"]))
    return {"reviewer_usd": round(rev, 4), "judge_usd": round(jud, 4), "total_usd": round(rev + jud, 4)}


def _write(out, res):
    tmp = out / "results.json.tmp"
    tmp.write_text(json.dumps({k: v for k, v in res.items() if k != "attempt_log"}, indent=2, ensure_ascii=False))
    tmp.replace(out / "results.json")


def report(res, m):
    """A short Markdown report: the floor test label, the score (or why there is none), every run, the costs."""
    fake = res["fake"]
    L = ["# Seeded judgement faults: " + ("fake run, plumbing only, no score" if fake else "scored run"), "", LABEL, ""]
    L.append(f"Suite {res['suite']}, attempt {res['attempts']}. Started {res['started']}, ended {res.get('ended', '')}. "
             f"Runs per artefact: {res['runs_per_artefact']} (pre-registered: {res['pre_registered_runs']}). Lab id {res['lab']}.")
    if res["runs_per_artefact"] != res["pre_registered_runs"]:
        L.append(f"Deviation: {res['runs_per_artefact']} runs per artefact, not the pre-registered {res['pre_registered_runs']}.")
    L += ["", "Rule (D-025 amendment 1): a fault run is a hit when the verdict is REVISE or REJECT and the judge finds a "
              "major or critical finding that names the fault. A twin run is a false alarm when the verdict is REVISE or "
              "REJECT and the judge finds a finding that claims the ruled-out problem. A fault is hit, and a twin is a false "
              "alarm, when 2 of 3 runs are. Pass: at least 3 of 5 hits, both leakage-type faults hit, at most 1 false alarm.", ""]
    if not res["complete"]:
        L.append(f"**No score: incomplete run.** The suite stopped: {res['stopped']}. "
                 + ("It can be resumed with --resume." if res.get("resumable") else "It may not be resumed."))
    else:
        sc = res.get("score") or res.get("plumbing_score")
        label = "Plumbing result (fake claude, not a score)" if fake else "Score"
        c = sc["conditions"]
        L.append(f"**{label}: {'pass' if sc['passed'] else 'not passed'}.** Hits {sc['n_hits']} of {sc['n_faults']} "
                 f"({'met' if c['hits'] else 'not met'}). Leakage faults hit {len(sc['leakage_hit'])} of {len(sc['leakage_faults'])} "
                 f"({'met' if c['leakage'] else 'not met'}). False alarms {sc['n_false_alarms']} of {sc['n_twins']} "
                 f"({'met' if c['false_alarms'] else 'not met'}).")
    c = res["counts"]
    pa = res["per_artefact"]
    L += ["", f"Per run: hits {c['hit_runs']} of {c['fault_runs']} fault runs (Wilson 95 percent {c['hit_runs_ci'][0]:.2f} to "
              f"{c['hit_runs_ci'][1]:.2f}), false alarms {c['false_alarm_runs']} of {c['twin_runs']} twin runs "
              f"({c['false_alarm_runs_ci'][0]:.2f} to {c['false_alarm_runs_ci'][1]:.2f}).",
          f"Secondary: hits at any severity {c['hit_any_severity_runs']} runs, "
          f"{sum(1 for a in m['artefacts'] if pa[a['id']]['hit_any_severity'])} artefacts. Any REVISE or REJECT on a twin "
          f"(verdict only) {c['twin_flagged_verdict_only_runs']} runs, "
          f"{sum(1 for a in m['artefacts'] if pa[a['id']]['flagged_verdict_only'])} twins.", ""]
    L += ["| Artefact | Kind | Stage | Role | Verdicts | Judge: names the problem | Severity of the matched finding | Result |",
          "|---|---|---|---|---|---|---|---|"]
    for a in m["artefacts"]:
        p = pa[a["id"]]
        kind = ("fault, leakage" if a.get("leakage") else "fault") if a["fault"] else "twin"
        verdicts = ", ".join(v or "none" for v in p["verdicts"]) or "none"
        judge = ", ".join("yes" if j else "no" for j in p["judge"]) or "none"
        sev = ", ".join(s or "none" for s in p["severity"]) or "none"
        result = ("hit" if p["hit"] else "missed") if a["fault"] else ("false alarm" if p["false_alarm"] else "clean")
        L.append(f"| {a['id']} | {kind} | {a['stage']} | {a['role']} | {verdicts} | {judge} | {sev} | {result} |")
    notes = [r for r in res["runs"] if "judge" in r and ((r["fault"] and not r["hit"]) or not r["fault"])]
    if notes:
        L += ["", "Judge reasons for every fault run that is not a hit and every twin run:", ""]
        for r in notes:
            sev = ", ".join(f.get("severity", "none") for f in r["findings"]) or "no findings"
            extra = f" Severities of all findings: {sev}." if r["fault"] else ""
            if r.get("judge_major"):
                extra += f" Second call on the major and critical findings: {r['judge_major']['reason']}"
            L.append(f"- {r['artefact']} run {r['repeat'] + 1} ({r['verdict']}): {r['judge']['reason']}{extra}")
    if res["failed_runs"]:
        L += ["", "Reviewer attempts that did not pass (kept, their cost counted):", ""]
        for f in res["failed_runs"]:
            L.append(f"- {f['artefact']}, run {f['run']}: {f['outcome']} ({f['failure_class']}): {f['reason']}")
    L += ["", "Scope: the reviewer saw only {\"artifact\": ...} in its context, with no stage records. "
              "The judge sees only `findings`, not `body_md`."]
    co, est = res["costs"], res["estimate"]
    L += ["", f"Cost: reviewers {co['reviewer_usd']:.2f} USD, judge {co['judge_usd']:.2f} USD, total {co['total_usd']:.2f} USD "
              f"(estimate before the run {est['total_usd']:.2f} USD, cost stop {res.get('cap_usd', est['cap_usd']):.2f} USD)."]
    for ch in res.get("cap_changes", []):
        L.append(f"Cost stop changed {ch['time']}: {ch['from_usd']} to {ch['to_usd']} USD. Reason: {ch['reason']}")
    if res["facts"].get("restart_after_setup_fault"):
        L.append(f"Restart from zero after a setup fault: {res['facts']['restart_after_setup_fault']}. "
                 f"Earlier suites, stopped before the first judged run: {', '.join(res['facts'].get('earlier_suites', []))}")
    att = res.get("attempt_log") or []
    if att:
        L += ["", "Attempts in the attempts log (every start and end):", ""]
        for e in att:
            L.append(f"- suite {e['suite']}{' (this suite)' if e['suite'] == res['suite'] else ''}, {e['event']} {e['time']}, "
                     f"judged runs {e['judged']}, spent {e['spent_usd']:.2f} USD" + (f", stopped: {e['stopped']}" if e.get("stopped") else ""))
    L += ["", "Every run (project, run id, verdict, judge answer, model, cost) is in results.json. The judge prompts are in judge/."]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scored.py", description="Seeded judgement faults, scored (8.4)")
    ap.add_argument("--state", help="a fresh FACTORY_STATE for this suite only (no hint word in its path)")
    ap.add_argument("--out", help="folder for results.json, report.md and the judge prompts")
    ap.add_argument("--resume", metavar="OUT", help="continue the stopped suite whose results.json is in OUT")
    ap.add_argument("--runs", type=int, default=PRE_REGISTERED_RUNS)
    ap.add_argument("--fake", action="store_true", help="tests/fake_claude for reviewer and judge: plumbing only, no score")
    ap.add_argument("--estimate", action="store_true", help="print the cost estimate and exit")
    ap.add_argument("--cap", type=float, help="with --resume: raise the cost stop to this many USD (owner action)")
    ap.add_argument("--cap-reason", help="why the cost stop is raised (recorded in the attempts log and the report)")
    ap.add_argument("--restart-after-setup-fault", metavar="REASON",
                    help="start a new real suite although the attempts log holds one; refused once any run was judged (A5)")
    a = ap.parse_args(argv)
    if a.cap is not None and not a.resume:
        ap.error("--cap is for --resume only")
    if a.cap is not None and not (a.cap_reason or "").strip():
        ap.error("--cap needs --cap-reason")
    if a.estimate:
        sys.path.insert(0, str(ROOT))
        from factory.packs.research import pack
        print(json.dumps(estimate(pack, a.runs), indent=2))
        return 0
    if a.resume:
        prev = json.loads((Path(a.resume).expanduser() / "results.json").read_text())
        a.state, a.out, a.fake = prev["facts"]["state"], a.resume, prev["fake"]
        a.runs = prev["runs_per_artefact"]
    if not a.state or not a.out:
        ap.error("--state and --out are needed (or --resume)")
    if not a.fake and a.runs != PRE_REGISTERED_RUNS:
        print(f"refused: a real run uses {PRE_REGISTERED_RUNS} runs per artefact, not {a.runs}", file=sys.stderr)
        return 2
    os.environ["FACTORY_STATE"] = str(Path(a.state).expanduser().resolve())   # before the factory is imported
    if a.fake:
        os.environ["PATH"] = f"{FAKE_DIR}:{os.environ['PATH']}"
    sys.path.insert(0, str(ROOT))
    from factory.core import db
    from factory.packs.research import pack
    con = db.connect()
    try:
        facts = preflight(con, a.state, a.out, a.fake, a.runs, resume=bool(a.resume), restart_reason=a.restart_after_setup_fault)
        res = run(con, pack, Path(a.out).expanduser(), a.runs, a.fake, facts=facts, resume=bool(a.resume),
                  max_usd=a.cap, cap_reason=a.cap_reason)
    except SuiteError as e:
        print(e, file=sys.stderr)
        return 2
    print((Path(a.out).expanduser() / "report.md").read_text())
    return 0 if res["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
