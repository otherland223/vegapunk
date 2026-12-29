"""Forecasts that a ledger record answers without judgement.

This is a program, not an agent, and it reads no meaning. A forecast is taken only when its statement and its rule both
match a closed form about one record: the next critic verdict on one card. Whether it is taken never depends on whether
the answer is yes or no, except where the record itself is ambiguous. Everything else stays with the owner (`resolve`).
The writer is WRITER, the source is the record id, and the owner can correct each answer with `resolve --correct`.
"""
import json
import re
import time

from . import db

WRITER = "runner:forecast-rules"
SEVERITIES = {"critical", "major"}
CARD = r"[a-z]\d{2,}"
SEV = r"(?:severity )?(?P<sev>major or critical|critical or major|major)"
ON = rf"(?: (?:on|for|covering) (?:project )?(?P<c1>(?:lab\w+-)?{CARD}|this revision)(?: revision \d+)?)?"
STAGE = r"(?: at stage (?P<s2>\d+)(?:-\w+)?)?"
NEXT = r"(?:the )?(?P<next>next )?(?:stage[ -](?P<s1>\d+) )?critic (?:verdict|run|review)"
# the end of a rule may name the other answer, never another condition
TAIL = r"(?:[;.,]? (?:resolves )?(?:no (?:if (?:it is )?(?P<no>revise(?: or reject)?)|otherwise)|otherwise no))?"
# The rules whose "yes" part agrees with such an end. Any other pair contradicts itself on some verdict and is not read.
TAIL_FITS = {"revise": {"not_revise", "accept", "accept_and_no_serious"}, "revise or reject": {"accept", "accept_and_no_serious"}}
NONE = rf"(?:lists?|has) (?:no|zero|0) findings? of {SEV}|lists (?:no|zero) (?P<sev2>critical or major|major or critical) findings?|lists 0 critical and 0 major findings|has no (?P<sev3>major or critical) finding"
RULES = [   # (name, form of the predicate). The names are stored with the resolution
    ("accept_and_no_serious", rf"is accept and lists no critical or major finding(?: for (?P<c3>{CARD}))?"),
    ("accept_or_minor_only", rf"is accept, or if it lists only minor findings(?: for (?P<c3>{CARD}))?|is accept,? or has no major or critical finding"
                             r"|is accept, or revise with zero findings of severity major or critical"),
    ("not_revise", r"is not revise"),
    ("accept", r"(?:is|gives verdict) accept"),
    ("no_serious", rf"(?:{NONE})(?: for (?P<c3>{CARD}))?"),
]
HEAD = NEXT + r"(?: recorded in the ledger)?" + ON + STAGE + r"(?: in the (?P<next2>next) round)? "
RULES = [(name, re.compile(rf"{HEAD}(?:{form}){TAIL}")) for name, form in RULES]
# The statement must say the same thing in general words. A topic ("on the baseline"), an exception ("other than Gate 1")
# or "new" narrows it, does not match, and leaves the forecast to the owner.
PAREN = r"(?: \((?:no (?:open )?(?:major or critical|critical or major) findings?(?: left)?|accept or minor-only|verdict pass or minor-only|for example accept as exploratory)\))?"
WHO = (rf"(?:the )?(?:next )?(?:stage[ -](?P<s1>\d+) )?(?:critic(?:'s)? )?(?:re-)?(?:critic )?(?:review|run|verdict|round)"
       rf"(?: of (?:revision \d+|the (?:revised )?card|this revision|{CARD}))?(?: (?:on|for) (?:the revised card|this revision|{CARD}))?(?: at stage (?P<s2>\d+))?")
NOFIND = r"(?:no|zero) (?:open |remaining )?(?:major or critical|critical or major|major) findings?(?: left)?"
WHAT = (rf"(?:returns?|gives?) accept(?: (?:for {CARD} )?with no (?:critical or major|major) finding(?: left)?)?|"
        rf"(?:raises|returns|gives|lists|has) {NOFIND}|returns a verdict with {NOFIND}|gives a verdict other than revise")
STATEMENT = re.compile(rf"(?P<card>{CARD}): (?:{WHO} (?:{WHAT})(?: on {CARD})?{PAREN}|the critic accepts {CARD} with no critical or major finding in the next critic round)")


def _norm(text):
    return re.sub(r"\s+", " ", str(text)).strip().rstrip(".").lower()


def _says(st):
    """(rule name, severities) of what a matched statement itself claims, to compare with its resolution rule."""
    text = st.string
    if "other than revise" in text:
        name = "not_revise"
    elif re.search(r"(?:returns?|gives?) accept\b|the critic accepts", text):
        name = "accept_or_minor_only" if "minor-only" in text else "accept_and_no_serious" if re.search(r"\bno (?:open )?(?:critical|major)", text) else "accept"
    else:
        name = "no_serious"
    return name, sorted(SEVERITIES if "critical" in text or "major" not in text else {"major"})


def parse(statement, rule):
    """The closed form of a forecast, else None: 'rule' with its 'card', 'stage' and 'severities', what the statement itself
    'says' (a rule name and severities), and 'no' (the verdicts that the end of the rule calls a no)."""
    st = STATEMENT.fullmatch(_norm(statement))
    text = re.sub(r"^(?:resolve[sd]? )?yes if ", "", _norm(rule))
    hit = next(((n, m) for n, rx in RULES if (m := rx.fullmatch(text))), None)
    if not st or not hit:
        return None
    name, m = hit
    g, s = m.groupdict(), st.groupdict()
    if not (g["next"] or g["next2"] or "next " in _norm(statement)):
        return None
    card = s["card"]
    named = {x.split("-")[-1] for x in (g["c1"], g.get("c3")) if x and x != "this revision"} | set(re.findall(rf"\b{CARD}\b", _norm(statement)))
    stages = {int(x) for x in (g["s1"], g["s2"], s["s1"], s["s2"]) if x}
    if named - {card} or len(stages) > 1 or (g["no"] and name not in TAIL_FITS[g["no"]]):
        return None
    sev = {"major"} if g.get("sev") == "major" else SEVERITIES
    return {"rule": name, "card": card.upper(), "stage": stages.pop() if stages else None, "severities": sorted(sev),
            "says": _says(st), "no": g["no"] or ""}


def _on_card(finding, card, lab):
    """True, False or None (cannot tell) for: is this finding about the card?"""
    where = str(finding.get("card") or "")
    names = re.findall(r"\b[A-Z]\d{2,}\b", where)
    if card in names:
        return True
    if re.search(r"[A-Z]\d{2,}\s*(?:-|to)\s*[A-Z]?\d{2,}", where) or not names:
        return None
    return False if lab else None


def _verdicts(con):
    """Every critic verdict of the runner with the start of its run, oldest first."""
    return con.execute("SELECT r.id, r.project, r.stage, r.body, r.created, u.started, p.lab, p.card, p.kind FROM records r "
                       "LEFT JOIN runs u ON u.id=r.run JOIN projects p ON p.id=r.project "
                       "WHERE r.kind='verdict' AND r.writer='runner' ORDER BY r.created, r.id").fetchall()


def judge(f, form, verdicts, end):
    """(outcome 0 or 1 or None, verdict row or None, why) for one parsed forecast. f has project, lab, kind, created."""
    card = form["card"]
    for v in verdicts:
        b = json.loads(v["body"])
        if v["created"] < f["created"] or v["lab"] != f["lab"] or b.get("role") != "critic":
            continue
        lab = v["kind"] == "lab"
        if not lab and v["card"] != card:
            continue
        if form["stage"] is not None and str(v["stage"]).split("-")[0] != str(form["stage"]):
            continue
        fs = b.get("findings") or []
        if lab:
            names = re.search(rf"\b{card}\b", (b.get("body_md") or "") + " " + " ".join(str(x.get("card") or "") for x in fs))
            if not names and f["kind"] != "lab":
                continue   # a review of other cards in the lab says nothing about this project
            if not names:
                return None, v, f"the next lab verdict (record {v['id']}) does not name {card}"
            if f["kind"] != "lab":
                return None, v, f"the lab reviewed {card} (record {v['id']}) before its own project did"
        if v["started"] is None or v["started"] < f["created"]:
            return None, v, f"the run behind record {v['id']} started before the forecast was made"
        if v["created"] > end:
            return None, v, f"the next verdict (record {v['id']}) came after the deadline"
        if b.get("amendment") or b.get("verdict") not in ("ACCEPT", "REVISE", "REJECT"):
            return None, v, f"record {v['id']} is not an ordinary verdict"
        return _finish(form, b["verdict"], fs, card, lab, v)
    return None, None, "no such verdict yet"


def _holds(rule, verdict, clean, lab):
    """1, 0, or None (in doubt) for one rule on one verdict. clean: no counted finding on the card."""
    ok = verdict == "ACCEPT"
    if verdict == "REJECT" and rule != "accept" and (clean or rule == "not_revise"):
        return 0 if rule == "accept_and_no_serious" and not lab else None   # no rule says what a REJECT without a serious finding means
    if rule == "no_serious":
        return int(clean)
    if ok != clean and (lab or ok):   # a lab verdict covers several cards, and an ACCEPT with a serious finding contradicts itself
        return None
    return {"accept": int(ok), "not_revise": int(verdict != "REVISE"), "accept_or_minor_only": int(ok or clean),
            "accept_and_no_serious": int(ok and clean)}[rule]


def _finish(form, verdict, findings, card, lab, v):
    serious = [x for x in findings if x.get("severity") in SEVERITIES]
    about = [_on_card(x, card, lab) for x in serious]
    seen = {x["severity"] for x, a in zip(serious, about) if a}
    if None in about and not seen & set(form["severities"]):
        return None, v, f"record {v['id']} has a serious finding that names no card"
    if seen and not seen & set(form["severities"]):
        return None, v, f"record {v['id']} has a critical finding, and the rule speaks only of major ones"
    if verdict == "REJECT" and form["no"] == "revise":
        return None, v, f"record {v['id']} says REJECT, and the rule names only REVISE as a no"
    says, sev = form["says"]
    got, said = _holds(form["rule"], verdict, not seen, lab), _holds(says, verdict, not seen & set(sev), lab)
    if got is None:
        return None, v, f"record {v['id']} says {verdict}, and with its findings on {card} the rule gives no clear answer"
    if got != said:
        return None, v, f"on record {v['id']} ({verdict}) the statement and its rule do not give the same answer"
    return got, v, ""


def plan(con, now=None):
    """(answers, rest). answers: what the program would resolve. rest: every other question without a resolution, with the
    reason in `why` and `due` when its deadline has passed. Reads only."""
    from .forecasts import questions
    now = now or time.time()
    kinds = {p["id"]: p["kind"] for p in con.execute("SELECT id, kind FROM projects")}
    verdicts, answers, rest = _verdicts(con), [], []
    for (project, statement), q in questions(con).items():
        if q["resolution"] is not None:   # also the owner's own answer: never touched
            continue
        f = q["rows"][-1]
        item = {"forecast": f["id"], "project": project, "statement": statement, "deadline": q["deadline"] or f["deadline"],
                "due": bool(q["end"] and q["end"] <= now), "why": "needs judgement"}
        form = parse(statement, f["resolution_rule"])
        if form and len(q["rows"]) == 1 and q["end"]:   # the same question twice has two different "next" verdicts
            out, v, why = judge({"project": project, "lab": f["lab"], "kind": kinds.get(project), "created": f["created"]}, form, verdicts, q["end"])
            if out is not None:
                answers.append({**item, "outcome": out, "record": v["id"], "rule": form["rule"], "card": form["card"], "stage": form["stage"]})
                continue
            item["why"] = why
        rest.append(item)
    return answers, rest


def resolve_all(con, now=None):
    """Write what plan() answers. Returns the answers."""
    con.execute("BEGIN IMMEDIATE")
    try:
        answers, _ = plan(con, now)
        for a in answers:
            con.execute("INSERT INTO forecast_resolutions(forecast, outcome, resolver, note, created) VALUES(?,?,?,?,?)",
                        (a["forecast"], a["outcome"], WRITER, json.dumps({"source": f"record {a['record']}", "rule": a["rule"], "correct": ""}), time.time()))
            db.event(con, "forecast_resolved", a["project"], forecast=a["forecast"], outcome=str(a["outcome"]), writer=WRITER, record=a["record"], rule=a["rule"])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return answers


def report(answers, rest, applied=False):
    """The dry run or the result as text: the answers, then the owner's list (due questions, oldest deadline first)."""
    L = [f"{'Resolved' if applied else 'Would resolve'} {len(answers)} forecasts from the ledger:"]
    L += [f"- forecast {a['forecast']} ({a['project']}): {a['outcome']}, from record {a['record']}, rule {a['rule']}. {a['statement'][:140]}" for a in answers] or ["- none"]
    due = sorted((r for r in rest if r["due"]), key=lambda r: (r["deadline"], r["forecast"]))
    L += ["", f"Needs you, deadline passed ({len(due)}). Answer with: factory resolve <id> 0|1|void --source \"<where>\""]
    L += [f"- {r['forecast']} ({r['project']}, {r['deadline']}) {r['statement'][:140]}" + ("" if r["why"] == "needs judgement" else f" [{r['why']}]") for r in due] or ["- none"]
    L += ["", f"Not due yet: {len(rest) - len(due)}."]
    return "\n".join(L)
