"""How large the requirements are against the charter, and what a cut of them has to answer. Pure functions on the papers.

@relation(SF-LAB-014, scope=file)
"""
import re

PERCENT = 150      # words of all requirements for each 100 words of the charter. A healthy first draft had 130, two that never ended 330 and 2090
SMALLEST = 600     # a charter of a few lines still gets this many words
EMPTY = {"type": "string"}
FORM = {   # what the author returns with a cut
    "covers": {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": {
        "point": EMPTY, "requirements": {"type": "array", "items": EMPTY}, "why_none": EMPTY}, "required": ["point", "requirements", "why_none"]}},
    "gone": {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": {
        "requirement": EMPTY, "into": {"type": "array", "items": EMPTY}, "why": EMPTY}, "required": ["requirement", "into", "why"]}},
    "for_design": {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": {
        "requirement": EMPTY, "text": EMPTY}, "required": ["requirement", "text"]}}}
RULE = ("The requirements are larger than the charter needs, so each change breaks a reference somewhere. Cut them now, all together. A requirement says what the product does for its user and how one sees it. "
        "Merge requirements that are one thing for the user. Take out how it is built, full tables of cases, lists of codes and references that nobody needs. Do not add anything new. Stay under `words_allowed` in `size`. "
        "Nothing may get lost: put each detail that the designer needs into `for_design`, with the requirement it comes from. Name in `gone` each requirement that is no longer there, and the ones that hold it now. "
        "Name in `covers` for each point of `charter_points` the requirements that cover it. A point that asks for nothing gets `why_none`. Where `what_to_repair` names errors, the new text must not have them.")


def words(text):
    return len(text.split())


def of(reqs, charter):
    """The facts for the author and the reviewers."""
    texts = [" ".join([r["statement"], *r["acceptance"]]) for r in reqs]
    refs = [len(set(re.findall(r"\bREQ-\d+\b", t)) - {r["id"]}) for r, t in zip(reqs, texts)]
    out = {"requirements": len(reqs), "criteria": sum(len(r["acceptance"]) for r in reqs), "most_criteria_of_one": max([len(r["acceptance"]) for r in reqs] or [0]),
           "references": sum(refs), "words": sum(map(words, texts)), "words_of_the_charter": words(charter), "words_allowed": max(SMALLEST, words(charter) * PERCENT // 100)}
    return {**out, "too_large": out["words"] > out["words_allowed"]}


def points(charter):
    """The numbered and marked lines of the charter with the lines that belong to them. Without any: its paragraphs."""
    found = [" ".join(t.split()) for t in re.findall(r"(?m)^[ \t]*(?:\d+\.|[-*])[ \t]+(.+(?:\n(?![ \t]*(?:\d+\.|[-*])[ \t]|\s*$|#).+)*)", charter)]
    return {f"C{n}": t for n, t in enumerate(found or [p.strip() for p in charter.split("\n\n") if p.strip() and not p.startswith("#")], 1)}


def problems(before, after, answer, charter):
    """What is missing in a cut. Whether an answer is true, the reviewers judge."""
    ids, was = {r["id"] for r in after}, {r["id"] for r in before}
    covers, gone = {c["point"]: c for c in answer.get("covers", [])}, {g["requirement"]: g for g in answer.get("gone", [])}
    noted = {n["requirement"] for n in answer.get("for_design", []) if n["text"].strip()}
    out = [f"the cut: no requirement in `covers` for the point {p} of the charter: {t[:120]}" for p, t in points(charter).items()
           if p not in covers or not (set(covers[p]["requirements"]) or covers[p]["why_none"].strip())]
    out += [f"the cut: `covers` names {sorted(set(c['requirements']) - ids)[:5]} for {p}, which are not in the list" for p, c in covers.items() if set(c["requirements"]) - ids]
    out += [f"the cut: {r} is gone, and `gone` does not say which requirement holds it now, or that its text went to `for_design`" for r in sorted(was - ids)
            if r not in gone or not (set(gone[r]["into"]) & ids or r in noted)]
    a, b = of(before, charter)["words"], of(after, charter)["words"]
    return out + ([f"the cut: the requirements have {b} words, before it was {a}. They have to get smaller"] if b >= a else [])
