"""Report building (Phase 5): the writer drafts with markers, the runner fills them in from the ledger and checks.

Markers: {{num:NAME}} or {{num:RUN:NAME}} a registered number, {{claim:ID}} a claim record, {{cite:ID}} a
verified source. Checked sections may hold no typed digit outside markers, and every sentence of a section
that states results needs a claim marker. The runner appends the provenance: numbers with their run, script,
environment and inputs, claims with their strength, deviations, attempt counts and limitations.
"""
import hashlib
import json
import re
import unicodedata

MARK = re.compile(r"\{\{(num|claim|cite):([A-Za-z0-9_.:\-]+)\}\}")
REQUIRED = ("Summary", "Question", "Data", "Method", "Results", "Limitations", "Discussion")
NO_TYPED_NUMBERS = ("Summary", "Results", "Discussion")
CLAIM_SENTENCES = ("Summary", "Results")


class ReportError(Exception):
    """The draft fails a report rule. The task fails with class 'check'."""


def sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^\s*##\s+(.+?)\s*$", line)   # the same heading reading as structure_problems
        if m:
            cur = m.group(1).strip()
            out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def structure_problems(text):
    """One '# Title' as the first non-empty line, then the seven '##' sections, exact, once each, in order.
    No other heading, no setext rule lines, no text between the title and Summary."""
    problems, seen, title_seen = [], [], False
    lines = text.splitlines()
    first = next((i for i, l in enumerate(lines) if l.strip()), None)
    for i, line in enumerate(lines):
        st = line.strip()
        if re.fullmatch(r"(-{3,}|={3,}|\*{3,}|_{3,})", st):
            problems.append(f"line {i + 1}: rule lines and setext headings are not allowed")
        if st.startswith("#") and line[:1].isspace():
            problems.append(f"line {i + 1}: indented headings are not allowed")
        if st.startswith("#"):
            m1 = re.fullmatch(r"#\s+(.+)", st)
            m2 = re.fullmatch(r"##\s+(.+)", st)
            if i == first and m1 and not st.startswith("##"):
                title_seen = True
            elif m2 and m2.group(1).strip() in REQUIRED:
                seen.append(m2.group(1).strip())
            else:
                problems.append(f"line {i + 1}: heading {st[:60]!r} is not allowed (only one title and the seven sections)")
        elif st and not seen and i != first:
            problems.append(f"line {i + 1}: text before '## Summary' is not allowed")
    if not title_seen:
        problems.append("the draft must start with one '# Title' line")
    if seen != list(REQUIRED):
        problems.append(f"sections must be exactly {list(REQUIRED)} in this order, found {seen}")
    return problems


def fmt(v):
    """Numbers in prose: integers as they are, others with 4 significant digits (the appendix keeps the full value)."""
    if float(v).is_integer() and abs(v) < 1e12:
        return str(int(v))
    return f"{v:.4g}"


def has_digit(text):
    return any(unicodedata.numeric(ch, None) is not None for ch in text)


def fragments(text):
    """Sentences and clauses: split at sentence ends and semicolons whatever follows, and at blank lines."""
    out = []
    for para in re.split(r"\n\s*\n", text):
        flat = re.sub(r"\s+", " ", para).strip()
        out += [f.strip() for f in re.split(r"(?<=[.!?;])\s+", flat) if f.strip()]
    return out


STRENGTH_WORDS = re.compile(r"\b(proves?|proven|proof|demonstrates?|confirms?|confirmed|establish(es|ed)?)\b|\bshows that\b", re.I)
CHECK_DIGITS = ("Summary", "Method", "Results", "Limitations", "Discussion")


def build(draft, numbers, claims, sources):
    """numbers: {"run:name": value} and {"name": (run, value)} for the newest analysis run. claims: {id: record body}
    of the current claims, with number_refs as run:name. sources: verified sources only. Returns (text, used, problems)."""
    problems = structure_problems(draft)
    secs = sections(draft)
    title = next((l.strip()[1:].strip() for l in draft.splitlines() if l.strip()), "")
    if "](" in draft or re.search(r"https?:|www\.", draft, re.I):
        problems.append("links and URLs are not allowed: cite verified sources with {{cite:...}}")
    if re.search(r"[{}]", MARK.sub("", draft)):
        problems.append("a brace is left after the markers (an unclosed or unknown marker)")
    if re.search(r"&#?\w+;", draft):
        problems.append("HTML entities are not allowed: write the character or the word")
    if re.search(r"\[[A-Za-z0-9_.:\-]+\]", MARK.sub("", draft)):
        problems.append("a typed [id] is not allowed: the runner writes [ID] from the markers")
    for i, line in enumerate(draft.splitlines()):
        if line.strip().startswith("|") or line.count("|") >= 2:
            problems.append(f"line {i + 1}: tables are not allowed in the draft (the runner adds the tables)")
    for name, body in [("title", title)] + [(s, secs.get(s, "")) for s in CHECK_DIGITS]:
        if any(unicodedata.category(ch).startswith("L") and ord(ch) > 0xFF for ch in MARK.sub("", body)):
            problems.append(f"'{name}' has letters outside Latin-1 (they can hide digits): write plain Latin letters")
        if has_digit(MARK.sub("", body)):
            problems.append(f"'{name}' has a typed number (write constants in words, data numbers as {{{{num:...}}}})")
    for s in ("Summary", "Results"):
        for line in secs.get(s, "").splitlines():
            if re.match(r"^\s*([-*+]|\(?[a-z0-9]+[.)])\s", line, re.I):
                problems.append(f"'{s}' has a list line: write sentences with claim markers")
    for s in ("Summary", "Results", "Discussion"):
        hit = STRENGTH_WORDS.search(MARK.sub("", secs.get(s, "")))
        if hit:
            problems.append(f"'{s}' uses the strength word {hit.group(0)!r}: exploratory claims are weak or moderate")

    def resolve(ref):
        if ref.count(":") == 1:
            return ref if ref in numbers else None
        v = numbers.get(ref)
        return f"{v[0]}:{ref}" if isinstance(v, (tuple, list)) else None

    refs_of = {cid: set(c.get("number_refs", [])) for cid, c in claims.items()}
    all_refs = set().union(*refs_of.values()) if refs_of else set()
    for s in ("Summary", "Results"):
        for frag in fragments(secs.get(s, "")):
            marked = re.findall(r"\{\{claim:([A-Za-z0-9_.\-]+)\}\}", frag)
            if len(MARK.sub("", frag).strip()) > 8 and not marked:
                problems.append(f"a sentence in '{s}' has no claim marker: {frag[:120]}")
            tied = set().union(*(refs_of.get(c, set()) for c in marked)) if marked else set()
            for m in re.finditer(r"\{\{num:([A-Za-z0-9_.:\-]+)\}\}", frag):
                key = resolve(m.group(1))
                if key and key not in tied:
                    problems.append(f"number {m.group(1)} in '{s}' is not cited by a claim marked in the same sentence")
    for cid in claims:
        if f"{{{{claim:{cid}}}}}" not in secs.get("Results", ""):
            problems.append(f"claim {cid} does not appear in Results")
    used = {"numbers": {}, "claims": [], "sources": []}

    def repl(m):
        kind, ref = m.group(1), m.group(2)
        if kind == "num":
            key = resolve(ref)
            if not key:
                problems.append(f"number {ref} is not registered")
                return m.group(0)
            if key not in all_refs:
                problems.append(f"number {ref} is cited by no current claim")
            used["numbers"][key] = numbers[key]
            return fmt(numbers[key])
        if kind == "claim":
            if ref not in claims:
                problems.append(f"claim {ref} does not exist or is no longer current")
                return m.group(0)
            if ref not in used["claims"]:
                used["claims"].append(ref)
            return f"[{ref}]"
        if ref not in sources:
            problems.append(f"source {ref} is not a verified source")
            return m.group(0)
        if ref not in used["sources"]:
            used["sources"].append(ref)
        return f"[{ref}]"

    rendered = MARK.sub(repl, draft)
    return rendered, used, problems


def appendix(used, claims, sources, registry, deviations, attempts, limitations, data_rows, env, costs=None, decisions=None, denominator=None):
    L = ["", "<!-- the runner appends everything below -->", "", "## Appendix: provenance (generated by the runner)", ""]
    L += ["### Numbers", "", "| Number | Value | Run | Script sha256 | Environment | Inputs sha256 |", "|---|---|---|---|---|---|"]
    for key, val in sorted(used["numbers"].items()):
        run, name = key.split(":", 1)
        r = registry.get(key, {})
        L.append(f"| {name} | {val!r} | {run} | {str(r.get('script_sha', ''))[:16]} | {r.get('env_sha', '')} | "
                 f"{hashlib.sha256(json.dumps(r.get('inputs'), sort_keys=True).encode()).hexdigest()[:16]} |")
    L += ["", "### Claims", "", "| Claim | Strength | Rule | Numbers | Not re-derived |", "|---|---|---|---|---|"]
    for cid in used["claims"]:
        c = claims[cid]
        L.append(f"| {cid} | {c.get('strength')} | {c.get('strength_rule', '')} | {', '.join(c.get('number_refs', []))} | "
                 f"{', '.join(c.get('not_rederived', [])) or 'none'} |")
    if used["sources"]:
        L += ["", "### Sources (verified: fetched, with a quote)", ""]
        for sid in used["sources"]:
            s = sources[sid]
            L.append(f"- [{sid}] {s.get('title') or s.get('item', '')}. {s.get('url', '')}. Quote: \"{s.get('quote', '')[:300]}\"")
    L += ["", "### Deviations from the plan", ""]
    L += [f"- {d.get('from_plan')}: {d.get('reason')}" for d in deviations] or ["- none reported"]
    L += ["", "### Attempts", ""] + [f"- {k}: {v}" for k, v in attempts.items()]
    L += ["", "### Limitations found by the factory", ""] + [f"- {x}" for x in limitations]
    L += ["", "### Data", ""] + [f"- {x}" for x in data_rows]
    L += ["", "### Environment", "", f"- {env}", ""]
    if denominator:
        L += ["### Denominator", ""] + [f"- {k}: {v}" for k, v in denominator.items()] + [""]
    if costs:
        L += ["### Cost (USD at list price)", ""] + [f"- {k}: {v}" for k, v in costs.items()] + [""]
    if decisions:
        L += ["### Owner and builder decisions on this project", ""] + [f"- decision {d['id']}: {d['text']}" for d in decisions] + [""]
    return "\n".join(L)
