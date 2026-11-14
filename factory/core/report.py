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
    """Numbers in prose: integers as they are, others with 4 significant digits (the appendix keeps the full value).
    None is a number the data cannot estimate."""
    if v is None:
        return "not estimable"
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
CHECK_DIGITS = ("Summary", "Question", "Data", "Method", "Results", "Limitations", "Discussion")   # all seven (8.5 U7)
TAG_LABELS = {"mismatch": "differs from the re-derivation", "not re-derived": "not re-derived"}   # D-037 carried tags


def is_count(name, meaning=""):
    """A count (D-037 fix check): a name that starts with n_, ends with _n or _n_units, or a meaning that starts with
    "Number of" or ends with "count". A count is never a primary number and never a confirmed key number."""
    m = str(meaning or "").strip().rstrip(".").strip().lower()
    k = str(name).lower()   # case-insensitive, and a bare n or N too (fix check 2, nit A)
    return (k in ("n", "count", "size", "sample_size") or k.startswith(("n_", "count_")) or k.endswith(("_n", "_n_units", "_count"))
            or m.startswith("number of") or m.endswith("count"))


def not_estimable_claim_problems(cid, refs, unestimable, counts=()):
    """A not estimable number never carries a claim (M5): it is not the first number, and a claim that cites one also
    cites an estimated number that is not a count. refs: run:name or names in order, unestimable: the refs without a value."""
    def count(ref):
        name = str(ref).split(":", 1)[-1]
        return is_count(name) or name in counts
    out = []
    if refs and refs[0] in unestimable:
        out.append(f"claim {cid}: its first number {str(refs[0]).split(':', 1)[-1]} is not estimable: a not estimable number never "
                   "carries a claim (it may be cited after an estimated one)")
    if any(r in unestimable for r in refs) and not any(r not in unestimable and not count(r) for r in refs):
        out.append(f"claim {cid} cites a not estimable number and no estimated number that is not a count")
    return out


def carried_claim_problems(claims, tags, confirmed, primary=None, counts=()):
    """The positive claim rule of the carried gate (D-037 fix check). claims: {id: [run:name, ...]}. primary: run:name of
    the plan's primary number of the main result. counts: names the plan's meanings mark as counts. Only when tags exist:
    a claim fails when it cites the primary number and that number is tagged, when its first ref is a count, or when it
    cites no confirmed key number that is not a count."""
    if not tags:
        return []

    def count(ref):
        name = ref.split(":", 1)[-1]
        return is_count(name) or name in counts
    out = []
    for cid, refs in claims.items():
        if primary and primary in refs and primary in tags:
            out.append(f"claim {cid} cites the primary number {primary.split(':', 1)[-1]}, which is tagged ({TAG_LABELS[tags[primary]]}): "
                       "a carried primary number cannot support a claim")
        if refs and count(refs[0]):
            out.append(f"claim {cid}: its first number {refs[0].split(':', 1)[-1]} is a count: a sample size never carries a claim")
        if not any(r in confirmed and not count(r) for r in refs):
            out.append(f"claim {cid} cites no key number that the blind re-derivation confirmed and that is not a count "
                       f"({', '.join(refs) or 'no numbers'}): under the carried gate every claim needs one")
    return out


def build(draft, numbers, claims, sources, tags=None, confirmed=None, primary=None, counts=()):
    """numbers: {"run:name": value} and {"name": (run, value)} for the newest analysis run. claims: {id: record body}
    of the current claims, with number_refs as run:name. sources: verified sources only. tags: {"run:name": status}
    of the key numbers carried as binding tags (D-037), confirmed: run:name of the confirmed key numbers, primary: run:name
    of the plan's primary number, counts: the plan's count names. Returns (text, used, problems)."""
    tags = tags or {}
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
    for cid, c in claims.items():   # a not estimable number never carries a claim (M5)
        refs = list(c.get("number_refs", []))
        problems += not_estimable_claim_problems(cid, refs, {r for r in refs if r in numbers and numbers[r] is None}, counts)
    for cid in claims:
        if f"{{{{claim:{cid}}}}}" not in secs.get("Results", ""):
            problems.append(f"claim {cid} does not appear in Results")
    problems += carried_claim_problems({cid: list(c.get("number_refs", [])) for cid, c in claims.items()}, tags, confirmed or set(),
                                       primary, counts)   # backstop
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
            return fmt(numbers[key]) + (f" ({TAG_LABELS[tags[key]]})" if key in tags else "")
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


def appendix(used, claims, sources, registry, deviations, attempts, limitations, data_rows, env, costs=None, decisions=None, denominator=None,
             tags=None, rederivations=()):
    L = ["", "<!-- the runner appends everything below -->", "", "## Appendix: provenance (generated by the runner)", ""]
    tags = tags or {}
    L += ["### Numbers", "", "| Number | Value | Run | Script sha256 | Environment | Inputs sha256 | Tag |", "|---|---|---|---|---|---|---|"]
    for key, val in sorted(used["numbers"].items()):
        run, name = key.split(":", 1)
        r = registry.get(key, {})
        L.append(f"| {name} | {'not estimable' if val is None else repr(val)} | {run} | {str(r.get('script_sha', ''))[:16]} | {r.get('env_sha', '')} | "
                 f"{hashlib.sha256(json.dumps(r.get('inputs'), sort_keys=True).encode()).hexdigest()[:16]} | {TAG_LABELS.get(tags.get(key), 'none')} |")
    if tags or rederivations:   # D-037: every carried tag, cited or not, and every re-derivation attempt
        L += ["", "### Carried tags (D-037: labelled where cited, a tagged primary number supports no claim)", ""]
        L += [f"- {k.split(':', 1)[1]} (run {k.split(':', 1)[0]}): {TAG_LABELS[v]}" for k, v in sorted(tags.items())] or ["- none"]
        L += ["", "Re-derivation attempts:", ""] + [f"- {x}" for x in rederivations]
    L += ["", "### Claims", "", "| Claim | Strength | Rule | Numbers | Not re-derived | Tagged numbers |", "|---|---|---|---|---|---|"]
    for cid in used["claims"]:
        c = claims[cid]
        tagged = [f"{k.split(':', 1)[-1]} ({TAG_LABELS[tags[k]]})" for k in c.get("number_refs", []) if k in tags]
        L.append(f"| {cid} | {c.get('strength')} | {c.get('strength_rule', '')} | {', '.join(c.get('number_refs', []))} | "
                 f"{', '.join(c.get('not_rederived', [])) or 'none'} | {', '.join(tagged) or 'none'} |")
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


def with_summary_line(text, line):
    """The runner's line at the top of the Summary section (D-037 adjudication), so a paraphrase cannot drop the status."""
    return with_section_line(text, "Summary", line)


def with_section_line(text, section, line):
    """The runner's line at the top of one section (Summary for D-037, Summary and Data for D-040)."""
    if not line:
        return text
    out, done = [], False
    for ln in text.splitlines():
        out.append(ln)
        if not done and re.match(rf"^\s*##\s+{re.escape(section)}\s*$", ln):
            out += ["", f"*{line}*"]
            done = True
    if not done:
        raise ReportError(f"the rendered report has no {section} section for the runner's status line")
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


VERIFY_CMD = "ssh-keygen -Y verify -f allowed_signers -I owner -n factory-owner -s {sig} < {stmt}"


def statements_block(statements):
    """Each signed statement as the exact file a third party saves, its signature, and the plain command to verify it."""
    L = []
    for s in statements:
        name = f"statement-{s['id']}.json"
        L += [f"#### Statement {s['id']}: stage {s['stage']}, {s['item']}, {s['verdict']}", "",
              f"Signer {s.get('signer')}, key type {s.get('key_type')}, trust root {s.get('trust_root')}, sha256 {s.get('statement_sha')}.", "",
              f"File `{name}` (one line, ending with a newline):", "", "```json", s["statement"].rstrip("\n"), "```", "",
              f"File `{name}.sig`:", "", "```text", s["signature"].rstrip("\n"), "```", "",
              "Verify: `" + VERIFY_CMD.format(sig=name + ".sig", stmt=name) + "`", ""]
    return L


def confirm_appendix(c):
    """The confirmatory part of the appendix (Phase 6, 6.5): primary and secondary runs, what held, the signed statements."""
    p = c.get("primary") or {}
    L = ["", "## Appendix: confirmatory record (generated by the runner)", "", "### Primary and secondary runs", ""]
    if p.get("passed"):
        L.append(f"- Primary run: {p['run']} (the first run of the stage 3 signed script on the confirmation part). The main numbers come from it.")
    else:
        L.append(f"- primary run failed: {p.get('error_class') or 'unknown error'} (run {p.get('run')}). Every number is in the secondary table.")
    L += ["", "| Run | Role | Script sha256 | Amendment | Change class | Numbers |", "|---|---|---|---|---|---|"]
    for x in c.get("secondaries", []):
        nums = ", ".join(f"{k} {'not estimable' if v is None else repr(v)}" for k, v in sorted(x["numbers"].items()))
        L.append(f"| {x['run']} | {x.get('role')} | {str(x.get('script_sha'))[:16]} | {x.get('amendment') or 'none'} | "
                 f"{x.get('change_class') or 'none'}{' (exploratory deviation)' if x.get('exploratory_deviation') else ''} | {nums} |")
    if not c.get("secondaries"):
        L.append("| none | | | | | |")
    L += ["", "### What held for this project", "",
          f"- Trust root: {c.get('trust_root')}" + ("" if c.get("trust_root") == "root-owned" else " (holds against agents only)"),
          f"- Key type: {c.get('key_type')}. Signer fingerprint: {c.get('signer')}, {c.get('fingerprint')}",
          f"- External timestamp: {c.get('timestamp')}",
          f"- Confirmation store isolation: {c.get('store_isolation')}",
          f"- Runs on the confirmation part (confirm mounts): {c.get('mounts')}",
          f"- Reproductions of signed scripts (not new looks): {c.get('reproductions', 0)}",
          f"- Holdout residual: {c.get('residual')}",
          "- Lab reads on this data before the project: " + ("none" if not c.get("lab_reads") else
                                                              "; ".join(f"{r['dataset']}: {r['path']}" for r in c["lab_reads"])),
          "", "### Signed statements", "",
          "Save each file exactly as shown, put the owner's published key in `allowed_signers` as "
          "`owner namespaces=\"factory-owner\" <public key>`, and run the command under it.", ""]
    L += statements_block(c.get("statements", []))
    return "\n".join(L)


def release_text(r):
    """report/release.md: written after the stage 10 signature. The split seed and the confirmation hashes let a third
    party rebuild the split from the public deposit and re-run the signed script."""
    L = ["# Release record (generated by the runner after the stage 10 signature)", "",
         f"External timestamp reference (from the stage 10 note): {r.get('timestamp') or 'none given'}", "",
         "## How to check this release", "",
         "1. Verify each signature below and in the report appendix with `ssh-keygen -Y verify` against the owner's published key.",
         "2. Compare the stage 3 statement's `files` hashes with the sha256 of the published analysis/plan.md, main.py, simulate.py "
         "and vocabulary.csv.",
         "3. Download the deposit, rebuild the split from the seed, the ratio and the unit column below, and compare the table hashes.",
         "4. Compare the external timestamp of the stage 3 statement hash with the time of the primary run.", "",
         "## Split seeds and table hashes", ""]
    for d in r["datasets"]:
        L += [f"- {d['store_key']} (seed key {d['seed_key']}): seed `{d['seed']}`, ratio {d.get('ratio')}, unit column "
              f"`{d.get('unit_column')}`, rule: {d.get('rule') or 'exploration if sha256(seed:unit) / 2^256 < ratio'}"]
        L += ["  - exact test: a unit is in the exploration part if `int(hashlib.sha256(f\"{seed}:{unit}\".encode(\"utf-8\")).hexdigest(), 16) / 2**256 < ratio`, "
              "where unit is the unit id as written, with integer-valued decimals such as 7.0 written as 7 (factory data.norm_unit)"]
        L += [f"  - confirmation {name}: sha256 {h}" for name, h in sorted(d["confirm"].items())]
        L += [f"  - exploration {name}: sha256 {h}" for name, h in sorted(d["explore"].items())]
    L += ["", "## Stage 10 statement", ""]
    L += statements_block([{"id": r["row"], "stage": "10-release", "item": r.get("item", ""), "verdict": "approve", "statement": r["statement"],
                            "signature": r["signature"], "signer": r["signer"], "key_type": "", "trust_root": r.get("trust_root"),
                            "statement_sha": hashlib.sha256(r["statement"].encode()).hexdigest()}])
    return "\n".join(L) + "\n"
