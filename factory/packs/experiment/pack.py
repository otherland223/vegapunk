"""Experiment pack: own agent trials that compare settings of Claude Code on generated tasks.

The pack only produces data. One experiment project holds design records. A design is reviewed by the critic,
signed by the owner and frozen before any trial. A trial task runs one `claude -p` subject in a sandbox, metered by
a host proxy, and grades it mechanically. An export task writes the trials as a dataset with a manifest,
which the research pack fetches through host `local` after the owner signed the manifest sha.
Store (never mounted for an agent, in runner.deny_paths): STATE/experiment/<project>/{tasksets,trials,work} and
STATE/experiment/exports/<design id>.
"""
import csv
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import time
from pathlib import Path

from ...core import db, experts, interviews, points
from . import design as D
from . import grading, taskgen

NAME = "experiment"
PROMPTS = Path(__file__).resolve().parent / "prompts"
EXP_ROOT = db.STATE / "experiment"
EXPORTS = EXP_ROOT / "exports"
STAGE = "experiment"
KIND = "experiment"
REVIEW_SCHEMA = {"type": "object", "properties": {
    "handoff": {"type": "string"}, "verdict": {"type": "string", "enum": ["ACCEPT", "REVISE", "REJECT"]},
    "findings": {"type": "array", "items": {"type": "object"}}, "body_md": {"type": "string"}},
    "required": ["handoff", "verdict", "findings"]}
TASK_TYPES = {
    "design_review": {"role": "critic", "tools": ["Read", "Glob", "Grep"], "scope": [], "read_scoped": True,
                      "max_turns": 30, "max_budget_usd": 4, "est_cost_usd": 0.8, "timeout_s": 2400, "model": "opus",
                      "schema": REVIEW_SCHEMA},
    "trial": {"role": "runner", "runner_task": True, "tools": [], "scope": [], "max_turns": 0, "max_budget_usd": 0,
              "est_cost_usd": 3.0, "timeout_s": 3600,
              "schema": {"type": "object", "properties": {"handoff": {"type": "string"}, "trial": {"type": "object"}},
                         "required": ["handoff", "trial"]}},
    "export": {"role": "runner", "runner_task": True, "tools": [], "scope": ["exports/**"], "max_turns": 0, "max_budget_usd": 0,
               "est_cost_usd": 0.0, "timeout_s": 1800,
               "schema": {"type": "object", "properties": {"handoff": {"type": "string"}, "export": {"type": "object"}},
                          "required": ["handoff", "export"]}},
}
# Who asks for an expert (core/experts.py): the critic of the design. The design comes from the owner's file, so no agent writes it, and the critic is the
# last one who looks before it is fixed and money is spent. Nobody else reads the cards: trials and export are programs.
EXPERTS = {"asks": {"design_review": "experiment"}, "reads": []}
EXPERT_NOTE = f"""

## An expert for this design
You cannot change the design, and after its first trial nobody can. Ask only what decides whether it can answer its question. `hold_stage` is always
`{STAGE}`: no design starts before the talk is over. Give your verdict with the assumption and name it in `body_md`. When the talk brings cards, you
review the design again: `where` names the part of the design or your finding. If the design does not fit a `must` card, the verdict is REVISE and the
finding says what the next design needs. A card is advice about design and meaning. It is never evidence, and no result comes from it.
"""
GRADE_TIME_S = 900   # the runner's timeout of a trial task is the design's wall time plus this (grading, proxy, copy)


class ExperimentError(Exception):
    pass


# ---------------- design state ----------------

def design_path(design_id):
    return f"designs/{design_id}/design.json"


def load_design(con, proj, design_id):
    """(design dict, sha, problems) from main of the project repo, checked against the frozen hash and the record."""
    from ...core.runner import git
    rel = design_path(design_id)
    fz = con.execute("SELECT sha256 FROM frozen WHERE project=? AND path=?", (proj["id"], rel)).fetchone()
    if not fz:
        return None, None, [f"no frozen design record {rel}"]
    blob = git(proj["repo"], "show", f"main:{rel}", check=False)
    if blob.returncode != 0:
        return None, None, [f"{rel} is not on main"]
    s = D.sha(blob.stdout)
    if s != fz["sha256"]:
        return None, None, [f"{rel} differs from its frozen hash"]
    rec = con.execute("SELECT body FROM records WHERE project=? AND kind='design' ORDER BY id DESC", (proj["id"],)).fetchall()
    if not any(json.loads(r["body"]).get("id") == design_id and json.loads(r["body"]).get("sha") == s for r in rec):
        return None, None, [f"no design record for {design_id} with sha {s[:12]}"]
    return json.loads(blob.stdout), s, []


def review_record(con, pid, design_id, s):
    for r in con.execute("SELECT r.body, r.created FROM records r JOIN runs u ON u.id=r.run WHERE r.project=? AND r.kind='design_review' "
                         "AND r.writer='runner' AND u.outcome='passed' ORDER BY r.id DESC", (pid,)):
        b = json.loads(r["body"])
        if b.get("design_id") == design_id and b.get("design_sha") == s:
            return b, r["created"]
    return None, None


def signature(con, pid, design_id, s):
    """The owner's newest verdict on this exact design sha (`factory sign <project> design design:<id>:<sha> approve`)."""
    return con.execute("SELECT * FROM owner_verdicts WHERE project=? AND stage='design' AND item=? ORDER BY id DESC LIMIT 1",
                       (pid, D.sign_item(design_id, s))).fetchone()


SMALL_RUN_USD = 20.0        # a pilot design with a spend stop at most this may start without the owner signature
SMALL_RUN_WEEK_USD = 60.0   # sum of the spend stops of unsigned small runs in 7 days, all projects
SMALL_RUN_WINDOW_S = 7 * 86400


def small_run(con, pid, design_id, s):
    """The small_run record for this exact design sha, or None."""
    for r in con.execute("SELECT body FROM records WHERE project=? AND kind='small_run' ORDER BY id DESC", (pid,)):
        b = json.loads(r["body"])
        if b.get("design_id") == design_id and b.get("design_sha") == s:
            return b
    return None


def small_run_problems(con, proj, d, now=None, week=True):
    """Why this design may not start as an unsigned small run. Empty list: it may."""
    from ...core import gates
    p = []
    if not d.get("pilot"):
        p.append("not a pilot design")
    stop = (d.get("stop") or {}).get("spend_usd")
    if not isinstance(stop, (int, float)) or isinstance(stop, bool) or stop <= 0:
        p.append("no spend stop")
    elif stop > SMALL_RUN_USD:
        p.append(f"spend stop {stop} USD is above {SMALL_RUN_USD} USD")
    if gates.effective_mode(con, proj["id"]) == "confirmatory":
        p.append("the project is confirmatory")
    if not p and week:
        since = (now or time.time()) - SMALL_RUN_WINDOW_S
        week = sum(json.loads(r["body"]).get("stop_usd") or 0
                   for r in con.execute("SELECT body FROM records WHERE kind='small_run' AND created>=?", (since,)))
        if week + stop > SMALL_RUN_WEEK_USD:
            p.append(f"unsigned small runs in 7 days would reach {week + stop:.2f} USD, above {SMALL_RUN_WEEK_USD} USD")
    return p


def signature_ok(con, pid, design_id, s):
    v = signature(con, pid, design_id, s)
    return bool(v and v["verdict"] == "approve" and v["reviewed"])


# ---------------- an expert's advice on a design (only for projects with `interviews_on`) ----------------

def begun(con, pid, s):
    """True when this exact design has a trial, waiting or run: from then on it is fixed, and no advice touches it."""
    return bool(con.execute("SELECT 1 FROM tasks WHERE project=? AND type='trial' AND json_extract(input, '$.design_sha')=?", (pid, s)).fetchone())


def advice_open(con, proj, design_id, s):
    """Why a design that has no trial yet must wait for an expert. This is what a gate does in the other teams.
    @relation(SF-INT-004, scope=function)"""
    if not experts.on(con, _self(), proj) or begun(con, proj["id"], s):
        return []
    _, at = review_record(con, proj["id"], design_id, s)
    late = [c["id"] for c in interviews.cards(con, proj["id"]) if at and c["created"] > at]
    return interviews.gate_reasons(con, proj, STAGE) + ([f"the critic has not reviewed design {design_id} with the expert's cards {', '.join(late)}"] if late else [])


def cards_changed(con, proj):
    """An expert's cards are new: the critic reviews again each accepted design without a trial, and the newest one. The core calls this again after every
    run. A design with a trial stays as it is, and the owner is told when no design is left.
    @relation(SF-INT-019, scope=function)"""
    pid, me = proj["id"], _self()
    if not (todo := interviews.rounds_wanted(con, pid)):
        return ""
    if not (effect := experts.nobody(con, me, con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())):
        if con.execute("SELECT 1 FROM tasks WHERE project=? AND type='design_review' AND status='running'", (pid,)).fetchone():
            return "the cards reach the critic when the running review ends"
        designs = [json.loads(r["body"]) for r in con.execute("SELECT body FROM records WHERE project=? AND kind='design' ORDER BY id", (pid,))]
        again = [d for d in designs if not begun(con, pid, d["sha"]) and (d is designs[-1] or (review_record(con, pid, d["id"], d["sha"])[0] or {}).get("verdict") == "ACCEPT")]
        for d in again:
            con.execute("UPDATE tasks SET status='cancelled', note='an expert''s cards start a new review' WHERE project=? AND type='design_review' AND status IN ('queued','ready') "
                        "AND json_extract(input, '$.design_sha')=?", (pid, d["sha"]))
            con.execute("INSERT INTO tasks(project, type, stage, input, created, created_by) VALUES(?,?,?,?,?,?)", (pid, "design_review", STAGE, json.dumps(
                {"design_id": d["id"], "design_sha": d["sha"], "expert": [w["payload"] for w in todo]}), time.time(), "expert cards"))
        effect = "one more review of " + ", ".join(d["id"] for d in again) if again else experts.tell_owner(
            con, proj, "every design has a trial already, so it is fixed" if designs else "there is no design yet. The critic gets the cards with the next one")
    for w in todo:
        interviews.round_started(con, pid, w["key"], effect)
    return effect


def _self():
    return sys.modules[__name__]


def design_state(con, proj, design_id, allow_small=False):
    """(design, sha, problems): problems is empty only for a reviewed, unchanged design that is signed by the owner
    or has a small_run record for its sha. allow_small: a missing signature is not a problem if the design
    qualifies as a small run now (the schedule call then writes the record)."""
    d, s, p = load_design(con, proj, design_id)
    if p:
        return d, s, p
    rv, rv_at = review_record(con, proj["id"], design_id, s)
    if not rv:
        p.append(f"design {design_id} ({s[:12]}) has no passed critic review")
    elif rv.get("verdict") != "ACCEPT":
        p.append(f"the critic review of design {design_id} says {rv.get('verdict')}, not ACCEPT")
    p += advice_open(con, proj, design_id, s)
    v = signature(con, proj["id"], design_id, s)
    if v and v["verdict"] == "approve" and v["reviewed"]:
        if rv_at and v["created"] < rv_at:
            p.append("the owner signature is older than the critic review: sign again")
        return d, s, p
    if v and v["verdict"] != "approve":   # an owner rejection beats a small run record
        p.append(f"the owner said {v['verdict']} on design {design_id} ({s[:12]})")
        return d, s, p
    sr = small_run(con, proj["id"], design_id, s)
    if sr and sr.get("stop_usd") == (d.get("stop") or {}).get("spend_usd"):
        why = small_run_problems(con, proj, d, week=False)   # pilot, stop and mode are checked again before each trial
        if why:
            p.append(f"design {design_id} ({s[:12]}) is no longer a small run ({'; '.join(why)}): the owner must sign it: "
                     f"factory sign {proj['id']} design {D.sign_item(design_id, s)} approve")
        return d, s, p
    why = small_run_problems(con, proj, d) if allow_small else None
    if why == []:
        return d, s, p
    p.append(f"design {design_id} ({s[:12]}) is not signed by the owner: "
             f"factory sign {proj['id']} design {D.sign_item(design_id, s)} approve"
             + (f" (not a small run: {'; '.join(why)})" if why else ""))
    return d, s, p


def trial_runs(con, pid, design_id, cell=None):
    q = ("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.type='trial' "
         "AND json_extract(t.input, '$.design_id')=?" + (" AND json_extract(t.input, '$.cell_id')=?" if cell else ""))
    return con.execute(q, (pid, design_id) + ((cell,) if cell else ())).fetchall()


def spent(con, pid, design_id):
    """Measured subject cost of every trial run of the design, any outcome."""
    return sum(r["cost_usd"] or 0 for r in trial_runs(con, pid, design_id))


def ceiling(con, pid, design):
    """The design's spend stop, or the newest ceiling the owner set when answering a spend point."""
    c = (design.get("stop") or {}).get("spend_usd") or 0
    for r in con.execute("SELECT body FROM records WHERE project=? AND kind='spend_ceiling' ORDER BY id", (pid,)):
        b = json.loads(r["body"])
        if b.get("design_id") == design["id"]:
            c = b["usd"]
    return float(c)


# ---------------- pack hooks ----------------

def task_refusal(con, proj, task):
    """No trial for an unsigned, unreviewed or changed design, or with model ids other than the design's."""
    inp = json.loads(task["input"] or "{}")
    if task["type"] == "design_review":
        return ""
    d, s, p = design_state(con, proj, inp.get("design_id", ""))
    if p:
        return "; ".join(p)
    if task["type"] == "export":
        return "a pilot design is not exported" if d.get("pilot") else ""
    if task["type"] == "trial" and D.harness_sha() != d.get("harness_sha"):
        return (f"the harness code changed since the design was built ({D.harness_sha()[:12]}, design "
                f"{str(d.get('harness_sha'))[:12]}): a new design record, review and signature are needed")
    if inp.get("design_sha") != s:
        return f"the design record changed since this trial was queued ({str(inp.get('design_sha'))[:12]} -> {s[:12]})"
    cell = next((c for c in d["cells"] if c["id"] == inp.get("cell_id")), None)
    if not cell:
        return f"cell {inp.get('cell_id')!r} is not in design {d['id']}"
    if inp.get("model") != cell["model"] or inp.get("subagent_model") != cell.get("subagent_model"):
        return f"model ids {inp.get('model')}/{inp.get('subagent_model')} differ from the design's {cell['model']}/{cell.get('subagent_model')}"
    if not any(t["id"] == inp.get("task_id") for t in d["tasks"]):
        return f"task {inp.get('task_id')!r} is not in design {d['id']}"
    rep = inp.get("replicate", 1)
    if isinstance(rep, bool) or not isinstance(rep, int) or not 1 <= rep <= D.replicates_of(d):
        return f"replicate {rep!r} is not in design {d['id']} (replicates {D.replicates_of(d)})"
    if spent(con, proj["id"], d["id"]) >= ceiling(con, proj["id"], d):
        return f"spend stop: {spent(con, proj['id'], d['id']):.2f} USD spent, ceiling {ceiling(con, proj['id'], d):.2f} USD"
    return ""


def pinned_claude(con, proj, task):
    """(binary, version) of the design for a trial: the runner checks `<binary> --version` before the trial."""
    if task["type"] != "trial":
        return None
    d, _, p = load_design(con, proj, json.loads(task["input"] or "{}").get("design_id", ""))
    return None if p else (d["claude"]["binary"], d["claude"]["version"])


def task_timeout(con, proj, task, tt):
    if task["type"] == "trial":
        d, _, p = load_design(con, proj, json.loads(task["input"] or "{}").get("design_id", ""))
        if not p:
            return int(d["limits"]["wall_s"]) + GRADE_TIME_S
    return tt.get("timeout_s", 3000)


def read_scope(task, inp):
    return [f"designs/{inp.get('design_id', 'none')}/**"]


def export_view(rec):
    """A trial record as the export context gets it: without the handover prompt and report texts. The texts
    stay in the store record. Counts, lengths and flags stay."""
    h = rec.get("handovers") if isinstance(rec, dict) else None
    if not isinstance(h, dict) or not isinstance(h.get("calls"), list):
        return rec
    calls = [{k: v for k, v in c.items() if k not in ("prompt", "report")} if isinstance(c, dict) else c for c in h["calls"]]
    return dict(rec, handovers=dict(h, calls=calls))


def build_prompt(con, proj, task, inp):
    if task["type"] == "design_review":
        text = (PROMPTS / "design_review.md").read_text()
        text += f"\n\nDesign to review: `designs/{inp['design_id']}/design.md` and `design.json`, sha256 {inp['design_sha']}.\n"
        if experts.on(con, _self(), proj):
            text += EXPERT_NOTE + (f"\nWhat is new since the last review (data): {json.dumps(inp['expert'])}\n" if inp.get("expert") else "")
        return text, []
    d, s, p = load_design(con, proj, inp.get("design_id", ""))
    if p:
        return json.dumps({"error": p}), []
    if task["type"] == "trial":
        cell = next(c for c in d["cells"] if c["id"] == inp["cell_id"])
        t = next(x for x in d["tasks"] if x["id"] == inp["task_id"])
        return json.dumps({"project": proj["id"], "design_id": d["id"], "design_sha": s, "pilot": bool(d.get("pilot")),
                           "cell": cell, "task": t, "limits": d["limits"], "prices": d["prices"], "window_tokens": d["window_tokens"],
                           "claude": d["claude"], "background_models": d.get("background_models") or [],
                           "order_index": inp["order_index"], "replicate": inp.get("replicate", 1), "harness_sha": d["harness_sha"], "grade_files": taskgen.GRADE_FILES,
                           "prompt_lengths_set": "prompt_lengths" in d,
                           "prompt_length": (d.get("prompt_lengths") or {}).get(cell["id"])}), []
    if task["type"] == "export":
        recs = {}
        ids = []
        for r in con.execute("SELECT r.id, r.body FROM records r JOIN runs u ON u.id=r.run WHERE r.project=? AND r.kind='trial' "
                             "AND r.writer='runner' AND u.outcome='passed' ORDER BY r.id", (proj["id"],)):
            b = json.loads(r["body"])
            if b.get("design_id") == d["id"] and b.get("design_sha") == s:
                recs[(b["task_id"], b["cell_id"], b.get("replicate", 1))] = export_view(b)   # newest passed trial per task, cell, replicate
                ids.append(r["id"])
        return json.dumps({"project": proj["id"], "design": {k: d[k] for k in ("id", "licence", "register_row", "question",
                           "primary_contrast", "window_tokens", "claude", "harness_sha")}, "design_sha": s,
                           "n_planned": len(d["order"]), "trials": list(recs.values())}), ids
    raise ExperimentError(f"no prompt for task type {task['type']}")


def check_output(con, proj, task, out, wt):
    if out is None:
        return []
    inp = json.loads(task["input"] or "{}")
    if task["type"] == "trial":
        t = out.get("trial") or {}
        if (t.get("design_sha"), t.get("task_id"), t.get("cell_id"), t.get("replicate", 1)) != \
                (inp.get("design_sha"), inp.get("task_id"), inp.get("cell_id"), inp.get("replicate", 1)):
            return ["the trial record does not name this task's design, task, cell and replicate"]
    if task["type"] == "design_review" and (out.get("interview_request") or {}).get("hold_stage", STAGE) != STAGE and experts.on(con, _self(), proj):
        return [f"`hold_stage` must be {STAGE}: after the first trial the advice comes too late"]
    return []


def ingest(con, proj, task, run_id, out):
    inp = json.loads(task["input"] or "{}")
    now = time.time()
    if task["type"] == "design_review":
        kind, body = "design_review", {"design_id": inp["design_id"], "design_sha": inp["design_sha"], "verdict": out.get("verdict"),
                                       "findings": out.get("findings"), "body_md": (out.get("body_md") or "")[:20000]}
    elif task["type"] == "trial":
        kind, body = "trial", out["trial"]
    else:
        kind, body = "export", out["export"]
    con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                (proj["id"], kind, STAGE, json.dumps(body), run_id, "runner", now))


def _open_point(con, pid, action):
    for r in con.execute("SELECT body FROM records WHERE project=? AND kind='interaction_point' AND writer='runner'", (pid,)):
        b = json.loads(r["body"])
        if b.get("action") == action and b.get("status") != "applied":
            return True
    return False


def _point(con, pid, action, short, memo, extra=None):
    points.add(con, pid, STAGE, {"type": "conflict", "blocking": True, "raised_by": "runner", "action": action, "short": short, **memo, **(extra or {})})


STOPPED = "The waiting trials of this design are cancelled. The finished ones stay and can be exported."


def after_run(con, proj, task, run_id):
    """After every trial, inside the runner's write lock: the spend stop and the infrastructure stop."""
    if task["type"] != "trial":
        return
    inp = json.loads(task["input"] or "{}")
    d, _, p = load_design(con, proj, inp.get("design_id", ""))
    if p:
        return
    pid = proj["id"]
    s, c = spent(con, pid, d["id"]), ceiling(con, pid, d)
    if s >= c and not _open_point(con, pid, f"spend_stop:{d['id']}"):
        con.execute("UPDATE projects SET status='paused_spend' WHERE id=?", (pid,))
        _point(con, pid, f"spend_stop:{d['id']}", f"Spend stop of design {d['id']}: {s:.2f} of {c:.2f} USD",
               points.memo(f"Design {d['id']} has spent {s:.2f} USD, at or over its ceiling of {c:.2f} USD. No new trial is leased.",
                           "Answer 'resume' with --ceiling <USD> (a new ceiling above the spend), or 'stop' (cancel the design's "
                           "waiting trials).", f"All trials of project {pid}.",
                           {"resume": "The trials go on up to the new ceiling. You set it in its own field.", "stop": STOPPED},
                           "", "Only you set how much money an experiment may cost.", "No trial starts and no money is spent."), {"design_id": d["id"], "spent": round(s, 4)})
        db.event(con, "spend_stop", pid, design=d["id"], spent=s, ceiling=c)
    runs = trial_runs(con, pid, d["id"], inp["cell_id"])
    bad = sum(1 for r in runs if r["failure_class"] == "infra")
    rate = bad / len(runs) if runs else 0.0
    acked = 0
    for r in con.execute("SELECT body FROM records WHERE project=? AND kind='interaction_point' AND writer='runner'", (pid,)):
        b = json.loads(r["body"])
        if b.get("action") == f"infra_stop:{d['id']}:{inp['cell_id']}":
            acked = max(acked, b.get("infra_failures", 0))
    if rate > d["stop"]["infra_rate"] and bad > acked and not _open_point(con, pid, f"infra_stop:{d['id']}:{inp['cell_id']}"):
        con.execute("UPDATE projects SET status='paused_infra' WHERE id=?", (pid,))
        _point(con, pid, f"infra_stop:{d['id']}:{inp['cell_id']}", f"Infrastructure stop in cell {inp['cell_id']}",
               points.memo(f"Cell {inp['cell_id']} of design {d['id']} has {bad} infrastructure failures in {len(runs)} trial runs "
                           f"({rate:.0%}, stop above {d['stop']['infra_rate']:.0%}).", "Answer 'resume' after the cause is fixed, or 'stop'.",
                           f"All trials of project {pid}.",
                           {"resume": "The trials go on. You are asked again when one more trial in this cell fails for a technical reason.", "stop": STOPPED},
                           "", "The program counts the failures but does not know their cause. Resume makes sense only once that is repaired.",
                           "No trial starts and no money is spent."),
               {"design_id": d["id"], "cell": inp["cell_id"], "infra_failures": bad})
        db.event(con, "infra_stop", pid, design=d["id"], cell=inp["cell_id"], failures=bad, runs=len(runs))


def new_ceiling(body):
    """The ceiling the owner set, in USD, or None: from its own field, or from a note that is exactly the old form "ceiling 45".
    Any other note that names a ceiling or an amount is refused: a free text never steers an amount."""
    note, field = str(body.get("note") or "").strip(), body.get("ceiling_usd")
    old = re.fullmatch(r"ceiling\s+([0-9]+(?:\.[0-9]+)?)", note, re.I)
    if old and field is None:
        return float(old.group(1))
    if re.search(r"ceiling|limit|usd|dollar|euro|[$€]|(?<![a-z0-9])[0-9]", note, re.I):
        raise ValueError("the note names a ceiling or a number. Write the amount in the field for the new ceiling (--ceiling <USD> in the "
                         "terminal) and leave it out of the note")
    return field


def apply_answer(con, rec, body, choice):
    """Resume needs an owner answer: a spend point resumes only with a new ceiling above the spend."""
    action = body.get("action", "")
    pid = rec["project"]
    c = choice.lower().removeprefix("other:").strip()
    if action.startswith(("spend_stop:", "infra_stop:")):
        design_id = body["design_id"]
        if choice.lower().strip() == "stop":   # never from a free note
            n = con.execute("UPDATE tasks SET status='cancelled', note='design stopped by the owner' WHERE project=? AND type='trial' "
                            "AND status IN ('queued','ready','hold','quarantine') AND json_extract(input, '$.design_id')=?",
                            (pid, design_id)).rowcount
            con.execute("UPDATE projects SET status='active' WHERE id=?", (pid,))
            return f"design {design_id} stopped: {n} waiting trials cancelled"
        if c != "resume":
            raise ValueError("answer 'resume' or 'stop'")
        if action.startswith("spend_stop:"):
            from ...core import owner_actions
            import os
            if os.environ.get("CLAUDECODE") or os.environ.get("FACTORY_RUN_ID") or not owner_actions.is_owner(body.get("writer")):
                raise ValueError("a new spend ceiling is set only by the owner, in the owner's own terminal or the web view")
            usd = new_ceiling(body)
            if usd is None or not usd > spent(con, pid, design_id):
                raise ValueError(f"resume needs a new ceiling (--ceiling <USD>) above the spend of {spent(con, pid, design_id):.2f} USD")
            con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "spend_ceiling", STAGE, json.dumps({"design_id": design_id, "usd": usd, "point": rec["id"]}),
                         None, "owner-answer", time.time()))
        con.execute("UPDATE projects SET status='active' WHERE id=?", (pid,))
        return f"design {design_id} resumed"
    return ""


# ---------------- runner tasks ----------------

def trial_task(ctx, wt):
    import os
    from . import harness
    if ctx.get("error"):
        raise harness.TrialInfra("; ".join(ctx["error"]))
    db.refuse_real_claude(ctx["claude"]["binary"])   # the sandbox starts it, out of sight of the core
    rec = harness.run(ctx, os.environ.get("FACTORY_RUN_ID") or f"local-{int(time.time())}", EXP_ROOT)
    subject = rec.pop("_subject")
    return {"handoff": f"trial {rec['task_id']} x {rec['cell_id']}: {rec['outcome']}"
                       + (f" ({rec['limit']})" if rec["limit"] else "") + f", all_pass {rec['all_pass']}",
            "trial": rec, "_subject": subject}


CSV_COLUMNS = ["design_id", "design_sha", "cell_id", "model", "effort", "autocompact", "subagents", "subagent_model", "task_id",
               "task_sha", "test_sha", "order_index", "run_id", "model_ids_proxy", "effort_proxy", "claude_version", "harness_sha",
               "start", "end", "wall_seconds", "input_tokens_main", "output_tokens_main", "cache_read_tokens_main",
               "cache_write_tokens_main", "input_tokens_sub", "output_tokens_sub", "cache_read_tokens_sub", "cache_write_tokens_sub",
               "total_tokens", "cost_usd", "spend_usd", "proxy_est_usd", "price_date", "n_compactions", "compaction_pre_tokens", "compaction_fill_pct",
               "subagent_calls", "limit", "outcome", "tests_passed", "tests_total", "share_passed", "all_pass",
               "last_input_tokens", "fill_pct_last", "trajectory_sha", "work_diff_sha",
               "append_system_prompt_chars", "append_system_prompt_chars_div4", "append_system_prompt_sha256", "agent_names",
               "replicate",   # the columns before it keep their positions of the version without replicates
               "worker_access", "stratum", "worker_docs_reads", "worker_docs_lines_seen", "guard_denied",
               "worker_docs_lines_in_work"]   # the newest column, at the end
USAGE_KEYS = (("input_tokens", "input_tokens"), ("output_tokens", "output_tokens"), ("cache_read_tokens", "cache_read_input_tokens"),
              ("cache_write_tokens", "cache_creation_input_tokens"))


def csv_row(t):
    c = t["cell"]
    row = {k: t.get(k) for k in CSV_COLUMNS}
    row.update(model=c["model"], effort=c["effort"], autocompact=c["autocompact"], subagents=int(bool(c["subagents"])),
               subagent_model=c.get("subagent_model") or "", model_ids_proxy=";".join(t["model_ids_proxy"]),
               effort_proxy=";".join(t["effort_proxy"]), limit=t.get("limit") or "", replicate=t.get("replicate", 1),
               agent_names=json.dumps(t.get("agent_names") or {}, sort_keys=True),
               compaction_pre_tokens=";".join(str(x.get("pre_tokens")) for x in t["compactions"]),
               compaction_fill_pct=";".join(str(x.get("fill_pct")) for x in t["compactions"]),
               worker_access=t.get("worker_access") or "", stratum=t.get("stratum") or "",
               worker_docs_reads=(t.get("worker_activity") or {}).get("docs_reads", ""),
               worker_docs_lines_seen=(t.get("worker_activity") or {}).get("docs_lines_seen", ""),
               guard_denied=(t.get("guard") or {}).get("denied", ""),
               worker_docs_lines_in_work=(t.get("worker_activity") or {}).get("docs_lines_in_work", ""))
    for name, key in USAGE_KEYS:
        row[f"{name}_main"] = t["usage_main"].get(key, 0)
        row[f"{name}_sub"] = t["usage_subagents"].get(key, 0)
    return row


def export_task(ctx, wt):
    """Write exports/<design>/ in the store: trials.csv, README.md, manifest.json; copies and the hand-off in the repo."""
    d, s = ctx["design"], ctx["design_sha"]
    trials = sorted(ctx["trials"], key=lambda t: t["order_index"])
    if not trials:
        raise ExperimentError(f"design {d['id']} has no passed trials to export")
    for t in trials:   # the store file of each trial must be the record the ledger holds
        f = EXP_ROOT / ctx["project"] / "trials" / d["id"] / t["run_id"] / "record.json"
        if not f.exists() or export_view(json.loads(f.read_text())) != t:
            raise ExperimentError(f"trial record of run {t['run_id']} in the store differs from the ledger")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for t in trials:
        w.writerow(csv_row(t))
    nrep = max(t.get("replicate", 1) for t in trials)
    by_cell = {}
    for t in trials:
        by_cell.setdefault(t["cell_id"], []).append(t)
    readme = "\n".join([
        f"# Vegapunk experiment export: design {d['id']}", "",
        f"Question {d['question']}. Design sha256 {s}. Claude Code {d['claude']['version']}. Window {d['window_tokens']} tokens.",
        f"{len(trials)} trials of {ctx['n_planned']} planned, "
        + (f"up to {nrep} replicates per task and cell (column replicate). " if nrep > 1 else "one replicate per task and cell. ")
        + "Unit column: task_id "
        "(split by task, so all cells of one task are in one part).", "",
        "Primary contrast: " + "; ".join(f"{k}: {v}" for k, v in d["primary_contrast"].items()), "",
        "Columns: see trials.csv header. Usage `_main` is the main agent, `_sub` the subagents (from the trajectory). "
        "cost_usd is the cost Claude Code reported, with price_date, proxy_est_usd the proxy's estimate at the design's "
        "prices, and spend_usd the larger of the two (what the spend stop counts). Fill is last request input tokens including cache over "
        "the window. Trajectories stay in the experiment store, they are not exported in version 1.", "",
        "Trials per cell: " + ", ".join(f"{c} {len(v)}" for c, v in sorted(by_cell.items())), "",
        f"Licence: {d['licence']}, declared by the owner. Task source: owner-licensed procedural tasks, "
        f"register row {d['register_row']}.", "",
        "Conflict of interest: the subjects and the factory's agents are Claude. Design, tasks and grading were fixed "
        "and signed before any trial, grading is mechanical, no cross-vendor claim.", ""])
    files = {"trials.csv": buf.getvalue(), "README.md": readme}
    manifest = {"format": "factory-experiment-export-v1", "design_id": d["id"], "design_sha": s, "licence": d["licence"],
                "date": time.strftime("%Y-%m-%d", time.gmtime()), "unit_column": "task_id", "n_trials": len(trials),
                "files": [{"name": n, "sha256": hashlib.sha256(t.encode()).hexdigest(), "bytes": len(t.encode())}
                          for n, t in sorted(files.items())]}
    mtext = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    msha = hashlib.sha256(mtext.encode()).hexdigest()
    dest = EXPORTS / d["id"]
    if dest.exists():
        old = (dest / "manifest.json").read_text() if (dest / "manifest.json").exists() else ""
        if hashlib.sha256(old.encode()).hexdigest() != msha:
            raise ExperimentError(f"export {d['id']} exists with another manifest: an export is never overwritten")
    else:
        tmp = dest.with_name(dest.name + ".writing")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        for n, t in files.items():
            (tmp / n).write_text(t)
        (tmp / "manifest.json").write_text(mtext)
        tmp.rename(dest)
        for f in dest.iterdir():
            f.chmod(stat.S_IRUSR | stat.S_IRGRP)
        dest.chmod(stat.S_IRUSR | stat.S_IXUSR)
    rd = Path(wt) / "exports" / d["id"]
    rd.mkdir(parents=True, exist_ok=True)
    (rd / "manifest.json").write_text(mtext)
    (rd / "README.md").write_text(readme)
    handoff = "\n".join([
        f"# Hand-off of export {d['id']}", "", f"Manifest sha256: `{msha}`", "",
        "1. Owner: check the export, then sign the manifest in your own terminal:", "",
        f"   factory sign {ctx['project']} export manifest:{msha} approve", "",
        "2. DATA-REGISTER row (docs/DATA-REGISTER.md in your planning repo), draft:", "",
        f"| Vegapunk experiment export {d['id']} (local:{msha}) | {len(trials)} trials | Claude Code trials, {d['question']} | n/a | "
        f"{d['licence']} (owner) | yes | none (own trials) | exported {manifest['date']}, manifest sha256 {msha} |", "",
        "3. Data line for a research card:", "", f"   Data: local:{msha} (factory experiment export {d['id']}, unit task_id)", ""])
    (rd / "HANDOFF.md").write_text(handoff)
    return {"handoff": f"exported {len(trials)} trials of design {d['id']}, manifest {msha[:12]}: sign it (exports/{d['id']}/HANDOFF.md)",
            "export": {"design_id": d["id"], "design_sha": s, "manifest_sha": msha, "n_trials": len(trials), "path": str(dest)}}


RUNNER_TASKS = {"trial": trial_task, "export": export_task}
HEAVY_TASKS = ("trial",)   # an agent installs and builds in a folder of its own


# ---------------- owner and builder operations (factory experiment ...) ----------------

def _refuse_in_agent():
    from ...core import gates
    if gates.in_agent():
        raise SystemExit("refused inside an agent run")


def init_project(con, pid, title):
    _refuse_in_agent()
    from ... import cli
    if con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
        raise SystemExit(f"project {pid} exists")
    repo = db.STATE / "projects" / pid
    cli.new_repo(repo)
    con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?,?)",
                (pid, NAME, "C", title, STAGE, "exploratory", str(repo), time.time(), KIND))
    db.event(con, "project_created", pid, stage=STAGE, pack=NAME)
    interviews.switch_on(con, pid, "runner")
    return repo


def add_design(con, pid, spec, writer="cli"):
    """Generate the task set, write and freeze the design record, queue the critic review. Returns (id, sha)."""
    _refuse_in_agent()
    from ...core.runner import git
    proj = con.execute("SELECT * FROM projects WHERE id=? AND pack=?", (pid, NAME)).fetchone()
    if not proj:
        raise SystemExit(f"no experiment project {pid}")
    bad = D.problems(spec)
    if bad:
        raise SystemExit("design refused:\n- " + "\n- ".join(bad))
    for w in D.design_warnings(spec):   # not a refusal: also written into design.md
        print(f"warning: {w}", file=sys.stderr)
    did = spec["id"]
    if con.execute("SELECT 1 FROM frozen WHERE project=? AND path=?", (pid, design_path(did))).fetchone():
        raise SystemExit(f"design {did} exists and is frozen: give a new id")
    ts = EXP_ROOT / pid / "tasksets" / did
    if ts.exists():
        raise SystemExit(f"task set folder {ts} exists: give a new id")
    tg = spec["taskgen"]
    try:
        tasks = D.write_taskset(tg, ts, spec["licence"], spec["register_row"])
    except ValueError as e:
        shutil.rmtree(ts, ignore_errors=True)
        raise SystemExit(f"design refused:\n- {e}")
    hidden = {x["name"] for t in tasks for x in grading.load_cases(ts / t["id"] / "hidden")}
    leak = D.leak_problems(spec["cells"], hidden)
    if leak:   # the prompt names a hidden test of this task set: no design, no task set left behind
        shutil.rmtree(ts, ignore_errors=True)
        raise SystemExit("design refused:\n- " + "\n- ".join(leak))
    d = D.build(spec, tasks)
    text = D.dumps(d)
    s = D.sha(text)
    repo = Path(proj["repo"])
    (repo / "designs" / did).mkdir(parents=True, exist_ok=True)
    (repo / design_path(did)).write_text(text)
    md = D.render_md(d, s)
    (repo / "designs" / did / "design.md").write_text(md)
    git(repo, "add", "designs")
    git(repo, "commit", "-q", "-m", f"design {did} {s[:12]}")
    now = time.time()
    con.execute("BEGIN IMMEDIATE")
    try:
        for rel, h in ((design_path(did), s), (f"designs/{did}/design.md", D.sha(md))):
            con.execute("INSERT INTO frozen(project, path, sha256, reason, writer, created) VALUES(?,?,?,?,?,?)",
                        (pid, rel, h, f"design record {did}", writer, now))
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                    (pid, "design", STAGE, json.dumps({"id": did, "sha": s, "path": design_path(did), "pilot": bool(d.get("pilot")),
                                                       "trials": len(d["order"])}), writer, now))
        con.execute("INSERT INTO tasks(project, type, stage, input, created, created_by) VALUES(?,?,?,?,?,?)",
                    (pid, "design_review", STAGE, json.dumps({"design_id": did, "design_sha": s}), now, "experiment"))
        db.event(con, "design_frozen", pid, design=did, sha=s)
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return did, s


def schedule(con, pid, design_id, cells=None, limit=None, small=False, writer="operator:cli"):
    """Queue the design's trials in its seeded order, only for a signed design, or with small=True for an
    unsigned small run. Returns the new task ids."""
    _refuse_in_agent()
    proj = con.execute("SELECT * FROM projects WHERE id=? AND pack=?", (pid, NAME)).fetchone()
    d, s, p = design_state(con, proj, design_id, allow_small=small)
    if p:
        raise SystemExit("schedule refused: " + "; ".join(p))
    if small:   # --small never queues a design that is not a small run, signed or not
        why = small_run_problems(con, proj, d, week=False)
        if why:
            raise SystemExit("schedule --small refused: not a small run: " + "; ".join(why))
    con.execute("BEGIN IMMEDIATE")
    try:
        if small and not signature_ok(con, pid, design_id, s) and not small_run(con, pid, design_id, s):
            why = small_run_problems(con, proj, d)   # the weekly cap, read again inside the write lock
            if why:
                raise SystemExit("schedule --small refused: " + "; ".join(why))
            stop = d["stop"]["spend_usd"]
            con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                        (pid, "small_run", STAGE, json.dumps({"design_id": design_id, "design_sha": s, "stop_usd": stop,
                                                              "trials": len(d["order"]), "rule": "small run"}), writer, time.time()))
            db.event(con, "small_run_scheduled", pid, design=design_id, sha=s, stop_usd=stop)
        new = _queue_trials(con, pid, d, s, cells, limit)
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return new


def _queue_trials(con, pid, d, s, cells=None, limit=None):
    """The next trials of the design in its order, without the ones it already has. Inside the caller's transaction."""
    have = set()
    for t in con.execute("SELECT input FROM tasks WHERE project=? AND type='trial' AND status!='cancelled'", (pid,)):
        i = json.loads(t["input"])
        if i.get("design_sha") == s:
            have.add((i["task_id"], i["cell_id"], i.get("replicate", 1)))
    cellmap = {c["id"]: c for c in d["cells"]}
    if cells and set(cells) - set(cellmap):
        raise SystemExit(f"unknown cells {sorted(set(cells) - set(cellmap))}")
    new = []
    for o in d["order"]:
        if (cells and o["cell"] not in cells) or (o["task"], o["cell"], o.get("replicate", 1)) in have:
            continue
        if limit is not None and len(new) >= limit:
            break
        c = cellmap[o["cell"]]
        inp = {"design_id": d["id"], "design_sha": s, "task_id": o["task"], "cell_id": o["cell"], "order_index": o["index"],
               "model": c["model"], "subagent_model": c.get("subagent_model")}
        if "replicate" in o:
            inp["replicate"] = o["replicate"]
        cur = con.execute("INSERT INTO tasks(project, type, stage, input, created, created_by) VALUES(?,?,?,?,?,?)",
                          (pid, "trial", STAGE, json.dumps(inp), time.time(), "experiment"))
        new.append(cur.lastrowid)
    db.event(con, "trials_scheduled", pid, design=d["id"], n=len(new))
    return new


START_BATCH = 50   # the most trials one start from the control plane may queue


def start_design(con, pid, design_id, sha, limit, confirm, writer, source, request=None):
    """The owner starts a reviewed main design from the control plane: one approval of this exact design sha (when it has
    none yet) and its next trials, together or not at all. Only exploratory projects: a confirmatory signature needs the
    owner key in a terminal. The owner types the project id, as `factory sign` asks. An earlier rejection stands."""
    from ...core import gates, owner_actions as oa
    refuse = lambda why, status=oa.REFUSED: {"status": status, "why": why}
    if gates.in_agent() or os.environ.get("CLAUDECODE"):
        return refuse("only the owner starts a main study, not an agent or a Claude session")
    if not oa.is_owner(writer):
        return refuse(f"writer {writer!r} is no owner writer")

    def go():
        if (seen := oa._seen(con, request)):
            return {"status": oa.ALREADY, "decision": seen}
        proj = con.execute("SELECT * FROM projects WHERE id=? AND pack=?", (pid, NAME)).fetchone()
        if not proj or proj["status"] != "active":
            return refuse("no active experiment with this id")
        if str(confirm).strip().lower() != pid.lower():
            return refuse(f"not confirmed: type {pid}")
        if gates.effective_mode(con, pid) == "confirmatory":
            return refuse("a confirmatory study is signed with your key in your own terminal")
        if not 1 <= limit <= START_BATCH:
            return refuse(f"one start queues 1 to {START_BATCH} runs")
        d, s, p = load_design(con, proj, design_id)
        if p:
            return refuse("; ".join(p))
        if s != sha:
            return refuse("the plan changed since you read it", oa.CONFLICT)
        if d.get("pilot"):
            return refuse("this is a small test, not a main study")
        rv, rv_at = review_record(con, pid, design_id, s)
        if not rv or rv.get("verdict") != "ACCEPT":
            return refuse("the AI reviewer has not accepted this plan")
        if left := advice_open(con, proj, design_id, s):   # before the trials are queued: with a trial the design counts as fixed
            return refuse("; ".join(left))
        if con.execute("SELECT 1 FROM tasks WHERE project=? AND type='trial' AND status NOT IN ('done','failed','cancelled')", (pid,)).fetchone():
            return refuse("runs of this study are still waiting or running", oa.CONFLICT)
        v = signature(con, pid, design_id, s)
        if v and v["verdict"] != "approve":
            return refuse(f"you said {v['verdict']} to this plan: change that in your own terminal")
        new = _queue_trials(con, pid, d, s, None, limit)
        if not new:
            return refuse("every run of this plan is already queued or done")
        did = oa._decide(con, pid, f"start {design_id}: {len(new)} runs", "design", D.sign_item(design_id, s), writer, source, request)
        if not (v and v["reviewed"] and v["created"] >= (rv_at or 0)):
            con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "design", D.sign_item(design_id, s), "approve", 1, f"approved in the control plane, decision {did}", time.time()))
            db.event(con, "owner_signed", pid, stage="design", item=D.sign_item(design_id, s), verdict="approve", decision=did, request=request)
        _, _, left = design_state(con, proj, design_id)
        if left:   # the same check that every trial makes before it runs
            raise SystemExit("; ".join(left))
        return {"status": oa.APPLIED, "decision": did, "queued": len(new)}
    try:
        return oa._tx(con, go)
    except SystemExit as e:
        con.execute("ROLLBACK")   # _tx rolls back on Exception only
        return refuse(str(e))


def enqueue_export(con, pid, design_id):
    _refuse_in_agent()
    proj = con.execute("SELECT * FROM projects WHERE id=? AND pack=?", (pid, NAME)).fetchone()
    d, s, p = design_state(con, proj, design_id)
    if p:
        raise SystemExit("export refused: " + "; ".join(p))
    if d.get("pilot"):
        raise SystemExit("export refused: pilot trials are not exported")
    cur = con.execute("INSERT INTO tasks(project, type, stage, input, created, created_by) VALUES(?,?,?,?,?,?)",
                      (pid, "export", STAGE, json.dumps({"design_id": design_id, "design_sha": s}), time.time(), "experiment"))
    return cur.lastrowid


def status(con, pid, design_id):
    """Spend, ceiling, trials and mean cost per cell (the pilot's repricing)."""
    proj = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    d, s, p = design_state(con, proj, design_id)
    out = {"design": design_id, "sha": s, "ready": not p, "problems": p}
    if d:
        cells = {}
        for c in d["cells"]:
            runs = trial_runs(con, pid, design_id, c["id"])
            costs = [r["cost_usd"] for r in runs if r["cost_usd"] is not None]
            cells[c["id"]] = {"runs": len(runs), "passed": sum(r["outcome"] == "passed" for r in runs),
                              "infra": sum(r["failure_class"] == "infra" for r in runs),
                              "mean_cost_usd": round(sum(costs) / len(costs), 4) if costs else None}
        out.update(spent_usd=round(spent(con, pid, design_id), 4), ceiling_usd=ceiling(con, pid, d), cells=cells,
                   planned=len(d["order"]))
    return out
