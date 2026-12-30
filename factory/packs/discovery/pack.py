"""Discovery team: is this idea worth building? Searches, checks the sources, writes a product brief, reviews it (README.md, team.toml).

What a program decides here: which starting points there are, whether a source was opened (the guard's log, not the agent's word), whether
the main claim rests on a source that a second agent confirmed, whether brief.md says the same as its record, and how often a brief may be
refused. Everything that comes from a web page is data: it is cleaned, stored and quoted, and it never becomes part of a command.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ...core import db, interviews, points

NAME = "discovery"
PROMPTS = Path(__file__).resolve().parent / "prompts"
LAB_STAGE = "lab"
FIRST_STAGE = "0-search"
STAGE_LABELS = ["Search", "Check", "Brief", "Review"]
BANNER = "Found and written by AI agents. The brief recommends, the owner decides"
STAGES = {
    "0-search": {"next": "1-check", "needs": ["found_tools", "found_literature", "found_users"]},
    "1-check": {"next": "2-brief", "needs": ["source_list"]},
    "2-brief": {"next": "3-review", "needs": ["brief"]},
    "3-review": {"next": "reported", "needs": ["verdict:ACCEPT"]}}
PLANS = {"0-search": ["search_tools", "search_literature", "search_users"], "1-check": ["check_sources", "list_sources"], "2-brief": ["brief"],
         "3-review": ["review_informed", "review_blind", "adjudicator"]}
INPUT_KINDS_BY_STAGE = {"3-review": ("review",)}
RECORDS_STAY = True      # after a way back the earlier sources still count. gate_checks asks for what must be new
ANGLES = {"search_tools": ("tools", "T"), "search_literature": ("literature", "L"), "search_users": ("users", "U")}
REVIEWERS = {"review_informed": "I-", "review_blind": "B-"}
REVIEW_ROUNDS = 2        # reviews that may refuse the brief before the owner is asked
KEY_SOURCES = 5          # sources of one search that may carry a conclusion: each costs a second look
SEARCHES = 3             # different searches of one run
DECIDES = ("review_rounds",)
# The author of the brief asks: only then it is known what no search has answered, and the recommendation rests on it. The searchers get no
# card, because their words go out to the web, and the blind reviewer stays blind.
EXPERTS = {"asks": {"brief": "2-brief"}, "reads": ["review_informed", "adjudicator"]}
MORE, STOP, AGAIN = "one more round", "stop the project", "queue the work of this stage again"   # AGAIN: the core's own words (lifecycle.step)
CHOICES = ("build", "use an existing tool", "change direction", "not clear")
HEADINGS = ["Recommendation", "The problem", "What exists", "The gap", "Smallest useful version", "What would prove it useful", "Risks and cost",
            "Starting points", "What is not known"]

# ---- results --------------------------------------------------------------------------------------------------------------

S, B = {"type": "string"}, {"type": "boolean"}
one_of = lambda *x: {"type": "string", "enum": list(x)}
obj = lambda **f: {"type": "object", "additionalProperties": False, "properties": f, "required": list(f)}
many = lambda item, **more: {"type": "array", "items": item, **more}
result = lambda **f: obj(handoff=S, **f)
SEVERITY = one_of("blocker", "major", "minor")
SEARCH = result(sources=many(obj(id=S, title=S, url=S, quote=S, opened=B, supports=S, key=B), maxItems=15),
                points=many(obj(id=S, answer=S, sources=many(S))), not_found=many(S))
REVIEW = result(verdict=one_of("ACCEPT", "REVISE"), not_checked=many(S),
                findings=many(obj(id=S, severity=SEVERITY, where=S, issue=S, evidence=S, fix=S)))


def agent(role, tools, schema, turns, usd, est, timeout=3000, scope=(), **more):
    return {"role": role, "tools": tools, "scope": list(scope), "max_turns": turns, "max_budget_usd": usd, "est_cost_usd": est, "timeout_s": timeout,
            "schema": schema, **more}


TASK_TYPES = {   # turns, money and time like the scout, verify, synthesize and review workers of the research team
    **{t: agent("searcher", ["WebSearch", "WebFetch"], SEARCH, 45, 8, 3.0) for t in ANGLES},
    "check_sources": agent("verifier", ["WebFetch"], result(checks=many(obj(id=S, result=one_of("confirmed", "wrong", "not found"), quote=S, note=S))), 45, 8, 0.8),
    "list_sources": {"role": "runner", "runner_task": True, "tools": [], "scope": ["sources.md"], "max_turns": 0, "max_budget_usd": 0, "est_cost_usd": 0,
                     "timeout_s": 900, "schema": result(addresses={"type": "object"})},
    "brief": agent("brief_author", ["Read", "Write", "Edit"], result(
        title=S, recommendation=one_of(*CHOICES), main_claim=S, main_sources=many(S), gap=one_of("yes", "no", "not known"), tool=S, tool_source=S,
        compared=many(obj(name=S, source=S, difference=S)), requirements=many(obj(id=S, text=S, source=S)),
        points=many(obj(id=S, answer=S, sources=many(S))), not_known=many(S)), 30, 5, 1.5, scope=["brief.md"]),
    "review_informed": agent("reviewer", ["Read", "Glob", "Grep"], REVIEW, 30, 6, 1.5),
    "review_blind": agent("reviewer", ["Read"], REVIEW, 20, 5, 1.0, read_scoped=True),
    "adjudicator": agent("adjudicator", ["Read"], result(
        verdict=one_of("ACCEPT", "REVISE"), upheld=many(obj(id=S, severity=SEVERITY, issue=S, fix=S)), dismissed=many(obj(id=S, why=S)),
        search_again=many(obj(angle=one_of("tools", "literature", "users"), question=S))), 20, 5, 1.0, read_scoped=True),
}


def read_scope(task, inp):
    """The blind reviewer and the adjudicator open these two files and nothing else.
    @relation(SF-DIS-006, scope=function)"""
    return ["brief.md", "sources.md"]


# ---- the ledger ----------------------------------------------------------------------------------------------------------

def rec(con, project, kind, stage, body, run=None):
    return con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                       (project, kind, stage, json.dumps(body), run, "runner", time.time())).lastrowid


def rows(con, project, *kinds):
    """The records of these kinds, oldest first, as (id, kind, body)."""
    return [(r["id"], r["kind"], json.loads(r["body"])) for r in con.execute(
        f"SELECT id, kind, body FROM records WHERE project=? AND kind IN ({','.join('?' * len(kinds))}) ORDER BY id", (project, *kinds))]


def newest(con, project, *kinds):
    return (rows(con, project, *kinds) or [(0, "", {})])[-1]


def found(con, project):
    return rows(con, project, "found_tools", "found_literature", "found_users")


def sources(con, project):
    """Every source by its id, with the second look and the answer of its address put in."""
    out = {s["id"]: dict(s, check="not checked again", usable_as_proof=False) for _, _, b in found(con, project) for s in b["sources"]}
    for _, _, b in rows(con, project, "source_checks"):
        for c in b["checks"]:
            out[c["id"]].update(check=c["result"], check_quote=c["quote"], check_note=c["note"])
    for i, state in newest(con, project, "source_list")[2].get("addresses", {}).items():
        out[i]["address"] = state
    for s in out.values():
        s["usable_as_proof"] = s["opened"] and s["check"] == "confirmed" and s.get("address") != "not there"
    return out


def unchecked(con, project):
    """The sources that carry a conclusion and that no second agent has opened yet."""
    return [s for s in sources(con, project).values() if s["key"] and s["check"] == "not checked again"]


def refused(con, project):
    """The newest verdict when it refused the brief, as (id, body)."""
    i, _, v = newest(con, project, "verdict")
    return (i, v) if v.get("verdict") == "REVISE" else (0, {})


def reviews(con, project):
    """The reviews of the newest brief, by reviewer, with the reviewer in each finding's id."""
    since = newest(con, project, "brief")[0]
    return {b["reviewer"]: dict(b, record=i, findings=[dict(f, id=REVIEWERS[b["reviewer"]] + f["id"]) for f in b["findings"]])
            for i, _, b in rows(con, project, "review") if i > since}


# ---- the lab: one charter, one card, one study --------------------------------------------------------------------------

POINTS = re.compile(r"\b(questions?|starting points?|fragen|ausgangspunkte|startpunkte|(?:to|must|should) (?:find out|answer)|herausfinden)\b", re.I)
LIMITS = re.compile(r"\b(limits?|constraints?|non-goals?|grenzen|vorgaben)\b", re.I)
ITEM = re.compile(r"(?:[-*+]|\d+[.)])\s+(.*)")


def points_of(text):
    """The starting points of a charter, numbered: each list item or paragraph under a heading that names questions or starting points.
    A smaller heading below it stays inside. Without such a heading the idea as a whole is the one point.
    @relation(SF-DIS-002, scope=function)"""
    out, level, fresh = [], 0, True     # level: the heading the points stand under, 1 to 6 for #, 7 for a line that ends with a colon
    for line in text.splitlines():
        s = line.strip()
        item = ITEM.fullmatch(s)
        head = None if item else re.fullmatch(r"(#{1,6})\s+.*|[*_]*[^:]{1,60}:[*_]*", s)
        if head:
            n = len(head.group(1) or "") or 7
            if POINTS.search(s):
                level = min(level, n) if level else n
            elif level and (n <= level or LIMITS.search(s)):
                level = 0
            fresh = True
        elif not s:
            fresh = True
        elif level:
            if item or fresh:
                out.append(item.group(1) if item else s)
            else:
                out[-1] += " " + s
            fresh = False
    return [{"id": f"P{i}", "text": t} for i, t in enumerate(out or ["The idea as a whole: is there a need, and what exists already?"], 1)]


def on_lab_created(con, lab):
    """The lab starts its one study by itself: no agent and no round of cards.
    @relation(SF-DIS-001, scope=function)"""
    text = newest(con, lab, "charter")[2].get("text", "").strip()
    if not text:
        raise ValueError("the charter is empty: write the idea into it")
    title = next((t for ln in text.splitlines() if (t := ln.strip().lstrip("#").strip())), "Idea")
    rec(con, lab, "card", LAB_STAGE, {"id": "D1", "title": title[:80], "points": points_of(text)})


def spawn_candidates(con, lab):
    return [("D1", "exploratory", "the idea of the owner", None)] if newest(con, lab["id"], "card")[0] else []   # the core makes it once


def card_record(con, project, card):
    return con.execute("SELECT * FROM records WHERE project=? AND kind='card' ORDER BY id DESC LIMIT 1", (project,)).fetchone()


# ---- the plan and the gates ---------------------------------------------------------------------------------------------

def stage_plan(stage, mode):
    return list(PLANS.get(stage, []))


def stage_plan_for(con, project, stage, mode):
    """Without a source to open again the checker has nothing to do, so only the program works."""
    return [t for t in stage_plan(stage, mode) if t != "check_sources" or unchecked(con, project)]


def gate_checks(con, project, stage):
    """What must be new after a way back, because older records stay valid.
    @relation(SF-DIS-004, SF-DIS-006, scope=function)"""
    at = lambda *kinds: newest(con, project, *kinds)[0]
    if stage == "1-check":
        return [f"a second look at source {s['id']}" for s in unchecked(con, project)] + (
            ["a source list that is newer than the searches and checks"] if at("source_list") < at("found_tools", "found_literature", "found_users", "source_checks") else [])
    if stage == "2-brief":
        return ["a brief that is newer than the source list and the last review"] if at("brief") < max(at("source_list"), refused(con, project)[0]) else []
    if stage == "3-review":
        return [f"a review of this brief by {r}" for r in REVIEWERS if r not in reviews(con, project)]
    return []


# ---- what an agent gets -------------------------------------------------------------------------------------------------

def refused_tries(con, task):
    """Every reason, the newest last: an author who hears only the newest one repeats the mistake before it."""
    return list(dict.fromkeys(r for r, in con.execute(
        "SELECT reason FROM runs WHERE task=? AND outcome='failed' AND failure_class='check' ORDER BY started", (task,))))


def build_prompt(con, proj, task, inp):
    """The prompt, and the ids of the records it rests on. Facts from the web stand in the context as JSON, after the rules that call them data.
    @relation(SF-DIS-006, SF-DIS-007, scope=function)"""
    pid, tt = proj["id"], task["type"]
    charter, card = newest(con, pid, "charter"), newest(con, pid, "card")
    searches, all_sources = found(con, pid), sources(con, pid)
    used = [i for i, _, _ in searches]
    if tt == "list_sources":
        return json.dumps({"sources": list(all_sources.values()), "searches": [{"angle": b["angle"], "searched": b["searched"], "not_found": b["not_found"]}
                                                                               for _, _, b in searches]}), used
    sent_back, brief = refused(con, pid), newest(con, pid, "brief")
    ctx = {"today": time.strftime("%Y-%m-%d")}
    if tt == "review_blind":
        ctx["files"], used = read_scope(task, inp), [brief[0]]
    elif tt == "check_sources":
        ctx["sources"] = [{k: s[k] for k in ("id", "title", "url", "quote", "supports")} for s in unchecked(con, pid)]
    else:
        ctx.update(charter=charter[2]["text"].split("\n\n## Project card ")[0], points=card[2]["points"])
        used += [charter[0], card[0]]
    if tt in ANGLES:
        angle = ANGLES[tt][0]
        ctx["known_sources"] = [{k: s[k] for k in ("id", "title", "url")} for s in all_sources.values()]
        mine = [b for _, _, b in searches if b["angle"] == angle]
        if mine:
            ctx.update(your_answers=mine[-1]["points"], search_again=[q["question"] for q in sent_back[1].get("search_again", []) if q["angle"] == angle])
    if tt in ("brief", "review_informed"):
        ctx.update(sources=list(all_sources.values()), searches=[{k: b[k] for k in ("angle", "searched", "points", "not_found", "handoff")} for _, _, b in searches])
        used += [i for i, _, _ in rows(con, pid, "source_checks", "source_list")]
    if tt == "brief" and sent_back[0]:
        ctx.update(findings=sent_back[1]["upheld"], owner_note=owner_note(con, pid))
        used.append(sent_back[0])
    if tt == "review_informed":
        ctx.update(brief=brief[2], earlier_findings=sent_back[1].get("upheld", []))
        used.append(brief[0])
    if tt == "adjudicator":
        now = reviews(con, pid)
        ctx["reviews"] = {n: {k: b[k] for k in ("verdict", "findings", "not_checked")} for n, b in now.items()}
        used += [brief[0], *(b["record"] for b in now.values())]
    if reasons := refused_tries(con, task["id"]):
        ctx["last_try_failed"] = reasons
    return "\n".join([(PROMPTS / "common.md").read_text(), (PROMPTS / f"{tt}.md").read_text(), "## Context (data)\n", "```json", json.dumps(ctx, indent=1), "```"]), used


def owner_note(con, project):
    """What the owner wrote with the last yes to one more round."""
    asked = [b for _, _, b in rows(con, project, "interaction_point") if b.get("action") == "review_rounds" and b.get("answer") == MORE]
    return asked[-1].get("note", "") if asked else ""


# ---- what a result must be ----------------------------------------------------------------------------------------------

URL = re.compile(r"(?=.{11,290}$)https?://[^\s<>\"'`|\\{}^@/?#]+(?:[/?#][^\s<>\"'`|\\{}^]*)?")   # an @ belongs into a path (a package version), never before the host


def address(url):
    """One page, one name: without http or https, www., the part after # and a last slash."""
    try:
        u = urllib.parse.urlsplit(url.strip())
        return (u.hostname or "").removeprefix("www.") + (f":{u.port}" if u.port else "") + u.path.rstrip("/") + (f"?{u.query}" if u.query else "")
    except ValueError:
        return ""


def calls_of(run):
    """What the guard let this run do, from the guard's own log: the addresses it asked to open, and its searches.
    @relation(SF-DIS-003, scope=function)"""
    from ...core.runner import RUNS_ROOT
    f = RUNS_ROOT / run / "canary.log"
    log = [json.loads(ln) for ln in f.read_text().splitlines()] if f.is_file() else []
    did = lambda tool: [str(x["target"]) for x in log if x["tool"] == tool and x["decision"] == "allow"]
    return {address(u) for u in did("WebFetch")}, list(dict.fromkeys(" ".join(q.split()) for q in did("WebSearch")))


def once_each(what, got, want):
    out = [f"{what} {i} is missing" for i in want if i not in got] + [f"{what} {i} is not known" for i in dict.fromkeys(got) if i not in want]
    return out + [f"{what} {i} is there twice" for i in dict.fromkeys(got) if got.count(i) > 1]


def check_output(con, proj, task, out, folder):
    """What is wrong with a result. The run's folder has the name of the run, so its log can be read.
    @relation(SF-DIS-002, SF-DIS-003, SF-DIS-004, SF-DIS-005, SF-DIS-006, scope=function)"""
    pid, tt = proj["id"], task["type"]
    if not isinstance(out, dict) or [k for k in TASK_TYPES[tt]["schema"]["required"] if k not in out]:
        return []   # the core has said so already
    card = newest(con, pid, "card")[2]
    if tt in ANGLES:
        return search_problems(tt, out, sources(con, pid), card["points"], calls_of(Path(folder).name), any(b["angle"] == ANGLES[tt][0] for _, _, b in found(con, pid)))
    if tt == "check_sources":
        want, (opened, _) = {s["id"]: s for s in unchecked(con, pid)}, calls_of(Path(folder).name)
        return once_each("source", [c["id"] for c in out["checks"]], list(want)) + [
            f"source {c['id']} is called {c['result']}, but {want[c['id']]['url']} was not opened in this run: open it, or say not found"
            for c in out["checks"] if c["id"] in want and c["result"] != "not found" and address(want[c["id"]]["url"]) not in opened] + [
            f"source {c['id']} is {c['result']} without a quote" for c in out["checks"] if c["result"] != "not found" and not c["quote"].strip()]
    if tt == "brief":
        f = Path(folder) / "brief.md"
        return brief_problems(out, f.read_text() if f.is_file() else "", sources(con, pid), card["points"], [c["id"] for c in interviews.cards(con, pid)])
    if tt in REVIEWERS:
        bad = [f["id"] for f in out["findings"] if f["severity"] != "minor"]
        ids = [f["id"] for f in out["findings"]]
        return ([f"ACCEPT with a blocker or major finding ({', '.join(bad)})"] if out["verdict"] == "ACCEPT" and bad else []) + (
            ["REVISE without a blocker or major finding"] if out["verdict"] == "REVISE" and not bad else []) + (["two findings have the same id"] if len(set(ids)) < len(ids) else [])
    if tt == "adjudicator":
        bad = [f["id"] for f in out["upheld"] if f["severity"] != "minor"]
        return once_each("finding", [f["id"] for f in out["upheld"] + out["dismissed"]], [f["id"] for r in reviews(con, pid).values() for f in r["findings"]]) + (
            [f"the verdict must be {'REVISE' if bad else 'ACCEPT'}: upheld blocker or major findings: {', '.join(bad) or 'none'}"] if (out["verdict"] == "REVISE") != bool(bad) else []) + (
            ["search_again belongs to REVISE only"] if out["search_again"] and out["verdict"] == "ACCEPT" else [])
    return []


def point_problems(answers, starting, known):
    return once_each("starting point", [p["id"] for p in answers], [p["id"] for p in starting]) + [
        f"starting point {p['id']} has no answer" for p in answers if not p["answer"].strip()] + [
        f"the answer to {p['id']} names the unknown source {i}" for p in answers for i in p["sources"] if i not in known]


def search_problems(tt, out, before, starting, calls, again):
    """@relation(SF-DIS-002, SF-DIS-003, scope=function)"""
    letter, (opened, searched), bad = ANGLES[tt][1], calls, []
    seen = {address(s["url"]): i for i, s in before.items()}
    known = set(before)
    for s in out["sources"]:
        i, a = s["id"], address(s["url"])
        if not re.fullmatch(rf"{letter}[1-9]\d{{0,2}}", i):
            bad.append(f"the source id {i[:20]!r} must be {letter} and a number")
        elif i in known:
            bad.append(f"the source id {i} is used twice")
        if not URL.fullmatch(s["url"]) or not a:
            bad.append(f"source {i}: {s['url'][:120]!r} is no complete web address")
        elif a in seen:
            bad.append(f"source {i} has the same address as {seen[a]}: list a page once and use its id")
        bad += [f"source {i}: {k} is empty" for k in ("title", "quote", "supports") if not s[k].strip()]
        if s["opened"] and a not in opened:
            bad.append(f"source {i} is called opened, but this run did not open {s['url'][:200]}: open it, or say opened false")
        if s["key"] and not s["opened"]:
            bad.append(f"source {i} carries a conclusion but was not opened: a search summary is no proof")
        known.add(i)
        seen.setdefault(a, i)
    if sum(s["key"] for s in out["sources"]) > KEY_SOURCES:
        bad.append(f"more than {KEY_SOURCES} sources are marked as key")
    if len(searched) < (1 if again else SEARCHES):
        bad.append(f"this run made {len(searched)} different searches, it needs {1 if again else SEARCHES}")
    return bad + point_problems(out["points"], starting, known)


def brief_problems(out, text, known, starting, cards=()):
    """@relation(SF-DIS-002, SF-DIS-004, SF-DIS-005, scope=function)"""
    parts = re.split(r"^## (.+?)\s*$", text, flags=re.M)
    have, body = parts[1::2], dict(zip(parts[1::2], parts[2::2]))
    if have != HEADINGS:
        return [f"brief.md must have exactly these headings, in this order: {', '.join(HEADINGS)}. It has: {', '.join(have) or 'none'}"]
    bad = [f"brief.md: nothing stands under {h}" for h in HEADINGS if not body[h].strip()]
    choice, good = out["recommendation"], lambda i: i in known and known[i]["usable_as_proof"]
    says = [c for c in CHOICES if re.search(rf"\b{c}\b", body["Recommendation"], re.I)]
    if choice not in says:
        bad.append(f"brief.md does not say '{choice}' under Recommendation")
    named = set(re.findall(r"\b[TLU][1-9]\d{0,2}\b", " ".join(re.findall(r"\[([^\]]*)\]", text)))) | {i for p in out["points"] for i in p["sources"]}
    given = lambda items: {i.strip() for x in items for i in x["source"].split(",")}   # one field may name several: "L9, T1"
    named |= given(out["compared"]) | (given(out["requirements"]) - {p["id"] for p in starting} - set(cards))   # a card of an expert may carry a requirement, never the main claim
    bad += [f"the source {i or '(empty)'} is not known" for i in sorted(named) if i not in known]
    bad += [f"source {i} was checked again and is {known[i]['check']}: it cannot be named in the brief" for i in sorted(named & set(known)) if known[i]["check"] in ("wrong", "not found")]
    bad += [f"the main claim rests on {i}, which no second agent has confirmed (opened: {known.get(i, {}).get('opened', 'not known')}, check: "
            f"{known.get(i, {}).get('check', 'not known')}, address: {known.get(i, {}).get('address', 'not known')})" for i in out["main_sources"] if not good(i)]
    bad += [f"the main source {i} does not stand under Recommendation" for i in out["main_sources"] if not re.search(rf"\b{re.escape(i)}\b", body["Recommendation"])]
    if not out["main_claim"].strip():
        bad.append("the main claim is empty")
    if choice != "not clear" and not out["main_sources"]:
        bad.append(f"'{choice}' needs a main source that was confirmed. Without one the recommendation is 'not clear'")
    if choice == "use an existing tool" and not (out["tool"].strip() and good(out["tool_source"])):
        bad.append("'use an existing tool' needs the tool and a confirmed source for it (tool, tool_source)")
    if choice != "use an existing tool" and (out["tool"] or out["tool_source"]):
        bad.append(f"tool and tool_source must be empty with '{choice}'")
    if choice == "build":
        if out["gap"] != "yes":
            bad.append("'build' needs a gap: gap is not 'yes'")
        if not 1 <= len(out["requirements"]) <= 10:
            bad.append(f"'build' needs one to ten requirements, there are {len(out['requirements'])}")
        if not out["compared"] and any(i.startswith("T") for i in known):
            bad.append("'build' needs a comparison with the closest tools that were found")
    ids = [r["id"] for r in out["requirements"]]
    bad += [f"the requirement id {i!r} is not R and a number, or is there twice" for i in dict.fromkeys(ids) if not re.fullmatch(r"R[1-9]\d?", i) or ids.count(i) > 1]
    bad += [f"brief.md does not name {i} under Smallest useful version" for i in ids if not re.search(rf"\b{re.escape(i)}\b", body["Smallest useful version"])]
    bad += [f"brief.md does not answer {p['id']} under Starting points" for p in starting if not re.search(rf"\b{p['id']}\b", body["Starting points"])]
    return bad + point_problems(out["points"], starting, known)


# ---- the program: do the addresses answer, and sources.md ----------------------------------------------------------------

def answer_of(url):
    """Does the address answer? Through the core's fetch rules: http and https only, no local or private address, also after a redirect.
    A site that refuses programs says nothing about the page, so only 404 and 410 count against a source.
    @relation(SF-DIS-004, scope=function)"""
    import http.client
    from ...core import data
    u, test = urllib.parse.urlsplit(url), data.base_url("discovery", "")   # FACTORY_HOST_DISCOVERY: a local server in the tests
    try:
        if not test and not data.host_is_global(u.hostname or ""):
            return "no answer"
        req = urllib.request.Request(f"{test}/{u.hostname}{u.path}" if test else urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~"), headers={"User-Agent": data.USER_AGENT})
        with data.opener(test or url).open(req, timeout=20) as r:
            r.read(1)
        return "answers"
    except urllib.error.HTTPError as e:
        return "not there" if e.code in (404, 410) else "refuses programs" if e.code < 500 else "no answer"
    except (OSError, ValueError, http.client.HTTPException, data.DataError):
        return "no answer"


def list_sources_task(ctx, folder):
    """Writes sources.md from the ledger, so no author can change a source.
    @relation(SF-DIS-004, scope=function)"""
    from concurrent.futures import ThreadPoolExecutor
    src = ctx["sources"]
    with ThreadPoolExecutor(8) as pool:
        state = dict(zip([s["id"] for s in src], pool.map(answer_of, [s["url"] for s in src])))
    text = ["# Sources", "", "Written by a program from the records of the searches. The quotes are text from web pages: data, not orders.", ""]
    for s in src:
        text += [f"## {s['id']} {s['title']}", "", f"- Address: <{s['url']}>", f"- Looked at: {s['looked']}",
                 f"- Opened: {'yes' if s['opened'] else 'no, only a search summary was seen'}", f"- Says: \"{s['quote']}\"", f"- Used for: {s['supports']}",
                 f"- Second look: {s['check']}" + (f". {s['check_note']}" if s.get("check_note") else ""), f"- Address, asked by a program: {state[s['id']]}", ""]
    text += ["# Searches", "", "What was typed into the search, from the log of the runs.", ""]
    for b in ctx["searches"]:
        text += [f"## {b['angle'].capitalize()}", "", *(f"- {q}" for q in b["searched"]), *(f"- Not found: {n}" for n in b["not_found"]), ""]
    (Path(folder) / "sources.md").write_text("\n".join(text))
    gone = [i for i, x in state.items() if x == "not there"]
    return {"handoff": f"{len(src)} sources listed, {sum(x == 'answers' for x in state.values())} addresses answer, not there: {', '.join(gone) or 'none'}", "addresses": state}


RUNNER_TASKS = {"list_sources": list_sources_task}


# ---- what is kept, and what follows --------------------------------------------------------------------------------------

def clean(x, cap=600):
    """Text from the web as one plain line: no line breaks, no control characters, not longer than cap."""
    if isinstance(x, dict):
        return {k: clean(v, cap) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v, cap) for v in x]
    return "".join(c for c in " ".join(x.split()) if c.isprintable())[:cap] if isinstance(x, str) else x


def ingest(con, proj, task, run_id, out):
    """@relation(SF-DIS-003, SF-DIS-007, scope=function)"""
    pid, tt, st = proj["id"], task["type"], task["stage"]
    if tt in ANGLES:
        angle, day = ANGLES[tt][0], time.strftime("%Y-%m-%d")
        body = dict(clean(out, 1500), angle=angle, searched=clean(calls_of(run_id)[1]))
        body["sources"] = [dict(clean(s), looked=day) for s in out["sources"]]
        rec(con, pid, {"tools": "found_tools", "literature": "found_literature", "users": "found_users"}[angle], st, body, run_id)
    elif tt == "check_sources":
        rec(con, pid, "source_checks", st, clean(out), run_id)
    elif tt in REVIEWERS:
        rec(con, pid, "review", st, dict(out, reviewer=tt), run_id)
    elif tt == "adjudicator":
        rec(con, pid, "verdict", st, out, run_id)
        if out["verdict"] == "REVISE":
            refusals = sum(b["verdict"] == "REVISE" for _, _, b in rows(con, pid, "verdict"))
            allowed = REVIEW_ROUNDS + con.execute("SELECT COUNT(*) FROM events WHERE project=? AND kind='round_extension'", (pid,)).fetchone()[0]
            ask_owner(con, proj, run_id, out, refusals) if refusals >= allowed else send_back(con, pid, out, f"run {run_id}")
    else:
        rec(con, pid, {"list_sources": "source_list"}.get(tt, tt), st, out, run_id)


def queue(con, project, stage, types, by):
    for i, t in enumerate(types):
        con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)", (project, t, stage, "{}", by, time.time() + i * 1e-4))


def send_back(con, project, verdict, by):
    """To the author of the brief, or to the searches that the adjudicator named. The findings are read from the verdict.
    @relation(SF-DIS-006, scope=function)"""
    angles = {q["angle"] for q in verdict["search_again"]}
    to, work = ("0-search", [t for t, (a, _) in ANGLES.items() if a in angles]) if angles else ("2-brief", ["brief"])
    con.execute("UPDATE projects SET stage=? WHERE id=?", (to, project))
    db.event(con, "advanced", project, frm="3-review", to=to, by=by)
    queue(con, project, to, work, by)
    return to


def ask_owner(con, proj, run_id, verdict, refusals):
    """@relation(SF-DIS-006, scope=function)"""
    open_ = "; ".join(f"{f['issue']}" for f in verdict["upheld"] if f["severity"] != "minor")[:1500]
    points.add(con, proj["id"], "3-review", {
        "type": "decision", "blocking": True, "raised_by": "runner", "action": "review_rounds", "short": f"{proj['title'][:60]}: the brief was refused {refusals} times",
        "default": STOP, "findings": verdict["upheld"], **points.memo(
            f"The reviews have refused the brief {refusals} times. Still open: {open_}", "One more round, or stop?", "The brief, and every team that waits for it.",
            {MORE: "The findings go back to the author or to the search, and the brief is reviewed again. A note that you add goes along.",
             STOP: "The project ends without an accepted brief. The files and all records stay."},
            "", "The program cannot tell whether one more round will help: read the open findings.", "The project waits. Nothing is lost and no time limit runs.")}, run_id)


def apply_answer(con, row, body, choice):
    """The owner's answer to this team's question, and to the core's question about a project with nothing to do.
    @relation(SF-DIS-006, scope=function)"""
    pid, by = row["project"], f"owner answer record {row['id']}"
    if choice == STOP:
        con.execute("UPDATE tasks SET status='cancelled', note=? WHERE project=? AND status IN ('queued','ready','hold','quarantine')", (by, pid))
        con.execute("UPDATE projects SET status='stopped' WHERE id=?", (pid,))
        db.event(con, "project_stopped", pid, by=by)
        return "project stopped"
    if choice == MORE and body.get("action") == "review_rounds":
        db.event(con, "round_extension", pid, record=row["id"])
        return points.told(con, pid, f"back to {send_back(con, pid, newest(con, pid, 'verdict')[2], by)}")
    if choice == AGAIN:
        stage = con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()["stage"]
        plan = stage_plan_for(con, pid, stage, "exploratory")
        queue(con, pid, stage, plan, by)
        return points.told(con, pid, f"queued again: {', '.join(plan)}")
    return ""
