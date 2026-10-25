"""Research domain pack: stages, task types, prompts, output checks, ingest.

v1 covers stage 0 (question synthesis, the exploratory phase of a lab) and
the adoption of an existing project at stage 3. Later stages are declared
so that `factory advance` knows the gates, but have no task types yet.
"""
import json
import time
from pathlib import Path

PROMPTS = Path(__file__).resolve().parent / "prompts"

# stage -> gate to leave it. owner: owner checkpoint (needs a signed owner verdict).
STAGES = {
    "0-question": {"next": "1-novelty", "needs": ["card", "verdict:ACCEPT", "shortlist"],
                   "owner": "confirmatory"},
    "1-novelty": {"next": "2-data", "needs": ["verdict:ACCEPT"]},
    "2-data": {"next": "3-design", "needs": ["verdict:ACCEPT"]},
    "3-design": {"next": "4-access", "needs": ["verdict:ACCEPT"], "owner": "always"},
    "4-access": {"next": "5-analysis", "needs": []},
    "5-analysis": {"next": "6-claims", "needs": ["verdict:ACCEPT"]},
    "6-claims": {"next": "7-verification", "needs": ["verdict:ACCEPT"]},
    "7-verification": {"next": "8-writing", "needs": ["verdict:ACCEPT"]},
    "8-writing": {"next": "9-paper-review", "needs": ["paper_ready"]},
    "9-paper-review": {"next": "10-release", "needs": ["verdict:ACCEPT"]},
    "10-release": {"next": "11-after", "needs": [], "owner": "always"},
}

NAME = "research"
STAGE_LABELS = ["Question", "Novelty", "Data", "Design", "Access", "Analysis", "Claims", "Verify", "Write", "Review", "Release", "After"]
INPUT_KINDS = ("card", "amendment")
BANNER = "All results exploratory until the red-team criteria pass"

FORECAST = {"type": "object", "properties": {
    "statement": {"type": "string"}, "probability": {"type": "number"},
    "resolution_rule": {"type": "string"}, "resolver": {"type": "string"},
    "deadline": {"type": "string"}},
    "required": ["statement", "probability", "resolution_rule", "resolver", "deadline"]}

CARD = {"type": "object", "properties": {
    "id": {"type": "string"}, "question": {"type": "string"}, "source": {"type": "string"},
    "charter_fit": {"type": "string"}, "novelty": {"type": "string"}, "data": {"type": "string"},
    "power": {"type": "string"}, "cost": {"type": "string"}, "unblocks": {"type": "string"},
    "tier": {"type": "integer"}, "mode": {"type": "string", "enum": ["confirmatory", "exploratory"]},
    "new_human_data": {"type": "boolean"}},
    "required": ["id", "question", "source", "charter_fit", "novelty", "data", "power", "cost", "unblocks", "tier", "mode", "new_human_data"]}

TASK_TYPES = {
    "scout": {
        "role": "scout", "tools": ["WebSearch", "WebFetch", "Read", "Write", "Glob"],
        "scope": ["notes/scout/*.md"], "max_turns": 45, "max_budget_usd": 8, "est_cost_usd": 3.0,
        "timeout_s": 3000,
        "schema": {"type": "object", "properties": {
            "handoff": {"type": "string"},
            "sources": {"type": "array", "items": {"type": "object", "properties": {
                "title": {"type": "string"}, "url": {"type": "string"},
                "tag": {"type": "string", "enum": ["V", "S", "unverified"]}, "relevance": {"type": "string"}},
                "required": ["title", "url", "tag", "relevance"]}},
            "gaps": {"type": "array", "items": {"type": "string"}},
            "datasets": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "url": {"type": "string"}, "licence": {"type": "string"},
                "commercial_use": {"type": "string"}, "note": {"type": "string"}},
                "required": ["name", "url", "licence", "commercial_use", "note"]}},
            "notes_file": {"type": "string"}},
            "required": ["handoff", "sources", "gaps", "datasets", "notes_file"]}},
    "synthesize": {
        "role": "synthesizer", "tools": ["Read", "Write", "Glob", "Grep"],
        "scope": ["cards/*.md"], "max_turns": 30, "max_budget_usd": 5, "est_cost_usd": 1.5,
        "schema": {"type": "object", "properties": {
            "handoff": {"type": "string"}, "cards": {"type": "array", "items": CARD},
            "forecasts": {"type": "array", "items": FORECAST}},
            "required": ["handoff", "cards", "forecasts"]}},
    "critic": {
        "role": "critic", "tools": ["Read", "Glob", "Grep"], "scope": [],
        "max_turns": 25, "max_budget_usd": 4, "est_cost_usd": 1.0,
        "schema": {"type": "object", "properties": {
            "handoff": {"type": "string"}, "verdict": {"type": "string", "enum": ["ACCEPT", "REVISE"]},
            "findings": {"type": "array", "items": {"type": "object", "properties": {
                "card": {"type": "string"}, "severity": {"type": "string", "enum": ["critical", "major", "minor"]},
                "issue": {"type": "string"}, "fix": {"type": "string"}},
                "required": ["card", "severity", "issue", "fix"]}}},
            "required": ["handoff", "verdict", "findings"]}},
    "lab_head": {
        "role": "lab_head", "tools": ["Read", "Glob", "Grep"], "scope": [],
        "max_turns": 15, "max_budget_usd": 3, "est_cost_usd": 0.8,
        "schema": {"type": "object", "properties": {
            "handoff": {"type": "string"},
            "shortlist": {"type": "array", "items": {"type": "object", "properties": {
                "card": {"type": "string"}, "mode": {"type": "string", "enum": ["confirmatory", "exploratory"]},
                "reason": {"type": "string"}}, "required": ["card", "mode", "reason"]}},
            "exploratory_approved": {"type": "array", "items": {"type": "string"}},
            "next_tasks": {"type": "array", "items": {"type": "object", "properties": {
                "type": {"type": "string", "enum": ["scout", "verify", "novelty", "synthesize", "critic", "lab_head"]},
                "reason": {"type": "string"}}, "required": ["type", "reason"]}},
            "status": {"type": "string", "enum": ["continue", "waiting_for_owner", "done"]}},
            "required": ["handoff", "shortlist", "exploratory_approved", "next_tasks", "status"]}},
    "verify": {
        "role": "verifier", "tools": ["WebSearch", "WebFetch", "Read", "Write", "Glob"],
        "scope": ["notes/verify/*.md"], "max_turns": 45, "max_budget_usd": 8, "est_cost_usd": 0.8, "timeout_s": 3000,
        "schema": {"type": "object", "properties": {
            "handoff": {"type": "string"}, "notes_file": {"type": "string"},
            "checks": {"type": "array", "items": {"type": "object", "properties": {
                "card": {"type": "string"}, "item": {"type": "string"},
                "result": {"type": "string", "enum": ["confirmed", "refuted", "could not verify"]},
                "tag": {"type": "string", "enum": ["V", "S", "unverified"]}, "url": {"type": "string"},
                "quote": {"type": "string"}}, "required": ["card", "item", "result", "tag", "url", "quote"]}}},
            "required": ["handoff", "notes_file", "checks"]}},
    "novelty": {
        "role": "novelty_searcher", "tools": ["WebSearch", "WebFetch", "Read", "Write", "Glob"],
        "scope": ["notes/novelty/*.md"], "max_turns": 60, "max_budget_usd": 10, "est_cost_usd": 1.0, "timeout_s": 3600,
        "schema": {"type": "object", "properties": {
            "handoff": {"type": "string"}, "notes_file": {"type": "string"},
            "results": {"type": "array", "items": {"type": "object", "properties": {
                "card": {"type": "string"},
                "verdict": {"type": "string", "enum": ["novel", "partly novel", "done"]},
                "gap": {"type": "string"},
                "queries": {"type": "array", "items": {"type": "string"}},
                "closest": {"type": "array", "items": {"type": "object", "properties": {
                    "title": {"type": "string"}, "url": {"type": "string"},
                    "tag": {"type": "string", "enum": ["V", "S", "unverified"]},
                    "quote": {"type": "string"}, "how_close": {"type": "string"}},
                    "required": ["title", "url", "tag", "quote", "how_close"]}}},
                "required": ["card", "verdict", "gap", "queries", "closest"]}}},
            "required": ["handoff", "notes_file", "results"]}},
    "amend": {
        "role": "designer", "tools": ["Read", "Write", "Edit", "Glob", "Grep"], "scope": ["docs/*.md"],
        "max_turns": 40, "max_budget_usd": 8, "est_cost_usd": 1.0,
        "schema": {"type": "object", "properties": {
            "handoff": {"type": "string"}, "file": {"type": "string"},
            "changes": {"type": "array", "items": {"type": "object", "properties": {
                "finding": {"type": "string"}, "change": {"type": "string"}, "where": {"type": "string"}},
                "required": ["finding", "change", "where"]}},
            "unresolved": {"type": "array", "items": {"type": "object", "properties": {
                "finding": {"type": "string"}, "why": {"type": "string"}}, "required": ["finding", "why"]}}},
            "required": ["handoff", "file", "changes", "unresolved"]}},
    "panel_primed": {
        "role": "reviewer_primed", "tools": ["Read", "Glob", "Grep"], "scope": [],
        "max_turns": 30, "max_budget_usd": 6, "est_cost_usd": 1.5, "schema": None},
    "panel_unprimed": {
        "role": "reviewer_unprimed", "tools": ["Read"], "scope": [], "read_scoped": True,
        "max_turns": 20, "max_budget_usd": 5, "est_cost_usd": 1.0, "schema": None},
    "adjudicator": {
        "role": "adjudicator", "tools": ["Read"], "scope": [], "read_scoped": True,
        "max_turns": 20, "max_budget_usd": 5, "est_cost_usd": 1.0, "schema": None},
}
REVIEW = {"type": "object", "properties": {
    "handoff": {"type": "string"}, "verdict": {"type": "string", "enum": ["ACCEPT", "REVISE"]},
    "findings": {"type": "array", "items": {"type": "object", "properties": {
        "severity": {"type": "string", "enum": ["critical", "major", "minor"]}, "issue": {"type": "string"},
        "evidence": {"type": "string"}, "fix": {"type": "string"}}, "required": ["severity", "issue", "evidence", "fix"]}}},
    "required": ["handoff", "verdict", "findings"]}
for _k in ("panel_primed", "panel_unprimed", "adjudicator"):
    TASK_TYPES[_k]["schema"] = REVIEW


def inp_artifact(task):
    return json.loads(task["input"]).get("artifact", "")


def read_scope(task, inp):
    """Files a read-scoped role may open: the artefact under review only."""
    return [inp["artifact"]]


MAX_ROUNDS = 5   # lab head rounds per lab before the loop stops and asks the owner


def plan_next(con, proj, task, run_id, out):
    """The lab head plans the lab's next round. The runner queues it, traced to this run.
    The loop ends when the lab head says so, or after MAX_ROUNDS lab head rounds."""
    # count only rounds the loop itself planned (tasks created by a lab head run)
    rounds = con.execute("SELECT COUNT(*) FROM tasks WHERE project=? AND type='lab_head' AND created_by LIKE 'lab_head run %'",
                         (proj["id"],)).fetchone()[0]
    status = out.get("status", "")
    steps = [x["type"] for x in out.get("next_tasks", [])][:6]
    if status != "continue" or not steps:
        return
    if rounds >= MAX_ROUNDS:
        con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                    (proj["id"], "interaction_point", task["stage"], json.dumps({"type": "decision", "blocking": False, "raised_by": "runner",
                     "short": f"{proj['title']}: round limit reached ({rounds} lab head rounds)",
                     "question": f"The lab head wants to continue with {steps}. Allow more rounds?",
                     "options": ["allow 5 more rounds", "stop here"], "default": "stop here"}), run_id, "runner", time.time()))
        return
    if steps[-1] != "lab_head":
        steps.append("lab_head")   # every round ends with the lab head
    if "synthesize" in steps and "critic" not in steps[steps.index("synthesize"):]:
        steps.insert(steps.index("synthesize") + 1, "critic")   # new cards always get a critic
    for t in steps:
        con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                    (proj["id"], t, task["stage"], "{}", f"lab_head run {run_id}", time.time()))


def records(con, project, kind):
    return con.execute("SELECT * FROM records WHERE project=? AND kind=? ORDER BY id", (project, kind)).fetchall()


def build_prompt(con, proj, task, inp):
    """Prompt for one run, plus the exact ids of the ledger records it contains."""
    tt = task["type"]
    ids = []
    charter = records(con, proj["id"], "charter")
    charter_text = "(no charter)"
    if charter and tt != "panel_unprimed":
        charter_text = json.loads(charter[-1]["body"])["text"]
        ids.append(charter[-1]["id"])
    elif tt == "panel_unprimed":
        charter_text = "(withheld: unprimed review)"
    handoffs = []
    if tt == "adjudicator":
        rows = [r for r in records(con, proj["id"], "review") if r["stage"] == task["stage"]][-2:]
        handoffs = [json.loads(r["body"]) for r in rows]
        ids += [r["id"] for r in rows]
    elif tt != "panel_unprimed":
        rows = records(con, proj["id"], "handoff")[-6:]
        handoffs = [json.loads(r["body"]) for r in rows]
        ids += [r["id"] for r in rows]
        sl = con.execute("SELECT id, body FROM records WHERE project=? AND kind='shortlist' ORDER BY id DESC LIMIT 1", (proj["id"],)).fetchone()
        if sl and tt in ("novelty", "critic", "lab_head"):
            handoffs = handoffs + [{"role": "lab_head shortlist", "shortlist": json.loads(sl["body"])["shortlist"]}]
            ids.append(sl["id"])
    base = (PROMPTS / "common.md").read_text() + "\n\n" + (PROMPTS / f"{tt}.md").read_text()
    prefix = (proj["lab"] or "X")[-1].upper()
    ctx = {"charter": charter_text, "lab": proj["lab"], "project": proj["id"], "stage": task["stage"],
           "card_id_prefix": prefix, "input": inp, "previous_handoffs": handoffs}
    if tt in ("synthesize", "lab_head", "verify", "novelty", "amend"):
        lv = con.execute("SELECT id, body FROM records WHERE project=? AND kind='verdict' AND stage=? ORDER BY id DESC LIMIT 1",
                         (proj["id"], task["stage"])).fetchone()
        if lv:
            ctx["last_critic_verdict"] = json.loads(lv["body"])
            ids.append(lv["id"])
    return base + "\n\n## Context (from the ledger)\n```json\n" + json.dumps(ctx, indent=2) + "\n```\n", ids


def check_output(con, proj, task, out, wt):
    """Pack checks after a run. Return a list of problems (empty = pass)."""
    if out is None:
        return []
    p = []
    tt = task["type"]
    if tt == "scout":
        nf = out.get("notes_file", "")
        if not (Path(wt) / nf).is_file():
            p.append(f"notes file {nf} does not exist in the worktree")
        if len(out.get("sources", [])) < 5:
            p.append("fewer than 5 sources")
    if tt == "verify":
        if not (Path(wt) / out.get("notes_file", "")).is_file():
            p.append("verify notes file missing")
        for c in out.get("checks", []):
            if c["tag"] == "V" and len(c["quote"]) < 10:
                p.append(f"check {c['item']} tagged V without a quote")
    if tt == "novelty":
        if not (Path(wt) / out.get("notes_file", "")).is_file():
            p.append("novelty notes file missing")
        sl = con.execute("SELECT body FROM records WHERE project=? AND kind='shortlist' ORDER BY id DESC LIMIT 1", (proj["id"],)).fetchone()
        want = {x["card"] for x in json.loads(sl["body"])["shortlist"]} if sl else set()
        got = {r["card"] for r in out.get("results", [])}
        if want - got:
            p.append(f"novelty results missing for {sorted(want - got)}")
        for r in out.get("results", []):
            if len(r["queries"]) < 4:
                p.append(f"{r['card']}: fewer than 4 logged queries")
            for c in r["closest"]:
                if c["tag"] == "V" and len(c["quote"]) < 10:
                    p.append(f"{r['card']}: closest work tagged V without a quote")
    if tt == "amend":
        f = out.get("file", "")
        if f == inp_artifact(task):
            p.append("POLICY the frozen artefact must not be changed; write a new file")
        if not (Path(wt) / f).is_file():
            p.append(f"amended file {f} missing")
    if tt == "verify":
        for c in out.get("checks", []):
            if c["tag"] == "V" and c["result"] == "could not verify":
                p.append(f"check {c['item']}: 'could not verify' cannot carry the tag V")
    if tt == "synthesize":
        cards = out.get("cards", [])
        if not cards:
            p.append("no question cards")
        ids = {c["id"] for c in cards}
        fc_text = " ".join(f["statement"] for f in out.get("forecasts", []))
        for c in cards:
            if c.get("new_human_data"):
                p.append(f"card {c['id']} needs new data from human participants: out of scope until the first paper (D-018)")
        for cid in ids:
            if cid not in fc_text:
                p.append(f"card {cid} has no forecast that names it")
            if not (Path(wt) / "cards" / f"{cid}.md").is_file():
                p.append(f"card file cards/{cid}.md missing")
        for f in out.get("forecasts", []):
            if not 0 <= f["probability"] <= 1:
                p.append("forecast probability out of range")
    if tt == "lab_head":
        cards = {json.loads(r["body"])["id"] for r in records(con, proj["id"], "card")}
        for s in out.get("shortlist", []):
            if s["card"] not in cards:
                p.append(f"shortlist names unknown card {s['card']}")
        for c in out.get("exploratory_approved", []):
            mode = {s["card"]: s["mode"] for s in out.get("shortlist", [])}.get(c)
            if mode == "confirmatory":
                p.append(f"POLICY lab head approved confirmatory card {c}: only the owner can")
    return p


def ingest(con, proj, task, run_id, out):
    now = time.time()
    pid, st = proj["id"], task["stage"]

    ctx_ids = json.loads(con.execute("SELECT context_records FROM runs WHERE id=?", (run_id,)).fetchone()[0] or "[]")

    def rec(kind, body):
        cur = con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                          (pid, kind, st, json.dumps(body), run_id, "runner", now))
        for src in ctx_ids:
            con.execute("INSERT INTO edges(src, dst, kind) VALUES(?,?,?)", (src, cur.lastrowid, "context_of"))
    rec("handoff", {"role": task["type"], "run": run_id, "text": out.get("handoff", "")})
    if task["type"] == "scout":
        rec("scout", {k: out[k] for k in ("sources", "gaps", "datasets", "notes_file")})
    if task["type"] == "synthesize":
        for c in out["cards"]:
            rec("card", c)
    if task["type"] == "novelty":
        rec("novelty", {"results": out["results"], "notes_file": out["notes_file"]})
    if task["type"] == "amend":
        rec("amendment", {"file": out["file"], "changes": out["changes"], "unresolved": out["unresolved"]})
    if task["type"] == "verify":
        rec("verify", {"checks": out["checks"], "notes_file": out["notes_file"]})
    if task["type"] == "critic":
        rec("verdict", {"role": "critic", "verdict": out["verdict"], "findings": out["findings"]})
    if task["type"] in ("panel_primed", "panel_unprimed"):
        rec("review", {"role": task["type"], "verdict": out["verdict"], "findings": out["findings"]})
    if task["type"] == "adjudicator":
        rec("verdict", {"role": "adjudicator", "verdict": out["verdict"], "findings": out["findings"]})
    if task["type"] == "lab_head":
        rec("shortlist", {"shortlist": out["shortlist"], "exploratory_approved": out["exploratory_approved"],
                          "next_tasks": out.get("next_tasks", []), "status": out.get("status", "")})
        plan_next(con, proj, task, run_id, out)
    for f in out.get("forecasts", []):
        con.execute("INSERT INTO forecasts(project, run, statement, probability, resolution_rule, resolver, deadline, created) "
                    "VALUES(?,?,?,?,?,?,?,?)", (pid, run_id, f["statement"], f["probability"],
                                                f["resolution_rule"], f["resolver"], f["deadline"], now))


# ---- dashboard hooks (the core dashboard calls these; it knows no research terms) ----
import html as _html
_E = _html.escape


def owner_items(con, proj):
    """Items only the owner can decide, as (short, full)."""
    out = []
    sl = con.execute("SELECT body FROM records WHERE project=? AND kind='shortlist' ORDER BY id DESC LIMIT 1", (proj["id"],)).fetchone()
    if sl:
        for s in json.loads(sl["body"])["shortlist"]:
            if s["mode"] == "confirmatory":
                out.append((f"Pick or reject confirmatory candidate {s['card']}", s["reason"] + " Default: no action, it stays exploratory."))
    return out


def state_line(con, proj, gate, verdict):
    """Optional override of the one-line state, as (class, text), or None."""
    if proj["lab"] and proj["stage"] == "0-question" and gate["ok"]:
        return "ok", "Exploration done: the critic accepted, the shortlist is ready. Next: you pick the confirmatory candidate; approved exploratory questions can start as projects."
    return None


def detail_sections(con, proj):
    """Extra detail blocks for one project, as (summary, inner html)."""
    secs = []
    sl = con.execute("SELECT body FROM records WHERE project=? AND kind='shortlist' ORDER BY id DESC LIMIT 1", (proj["id"],)).fetchone()
    cards = {json.loads(r["body"])["id"]: json.loads(r["body"]) for r in con.execute("SELECT body FROM records WHERE project=? AND kind='card'", (proj["id"],))}
    nov = con.execute("SELECT body FROM records WHERE project=? AND kind='novelty' ORDER BY id DESC LIMIT 1", (proj["id"],)).fetchone()
    nov = {r["card"]: r for r in json.loads(nov["body"])["results"]} if nov else {}
    if sl:
        b = json.loads(sl["body"])
        inner = []
        for s in b["shortlist"]:
            c = cards.get(s["card"], {})
            tag = "confirmatory candidate, you decide" if s["mode"] == "confirmatory" else ("exploratory, approved" if s["card"] in b["exploratory_approved"] else "exploratory")
            n = nov.get(s["card"])
            ntxt = f"<p><b>Novelty search.</b> {_E(n['verdict'])}: {_E(n['gap'])}</p>" if n else f"<p><b>Novelty.</b> {_E(c.get('novelty', ''))}</p>"
            inner.append(f"<details class='sub'><summary>{_E(s['card'])}: {_E(tag)}</summary><p><b>Question.</b> {_E(c.get('question', ''))}</p>"
                         f"<p><b>Data.</b> {_E(c.get('data', ''))}</p>{ntxt}<p><b>Lab head.</b> {_E(s['reason'])}</p></details>")
        secs.append((f"Shortlist of the lab head ({len(b['shortlist'])} questions)", "".join(inner)))
    return secs
