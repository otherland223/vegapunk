"""The parts of a software project, read from its accepted papers and the files on main, and its state in words (state.py works it out).

Requirement: its entry. Offer: the work package's entry in the design and its page docs/offers/WP-nn.md. Check plan: the manifests and the
verification plan. Test: one file with its helpers. Package: the files of its scope. What is missing has a part without a version, so it
is work to be done and never a gap that nobody sees.
"""
import hashlib
import json
import re
from pathlib import PurePath

from ...core.db import seg_match
from . import baseline, build, flow, pack, trace
from .state import KINDS, STEPS, State, replay, rounds

PLAN = "check plan"
OFFERS = "docs/offers"
UNITS = {"Requirements": ("requirement", "requirements"), "Design": ("offer", "offers"), "Tests": ("test", "tests")}   # else the packages
MAKERS = {"requirement": "the requirements author", "offer": "the designer", "plan": "the designer", "test": "the tests author", "package": "the programmer"}


def offer_file(wp):
    return f"{OFFERS}/{wp}.md"


def files_hash(files, names):
    return hashlib.sha256(b"".join(f.encode() + b"\0" + hashlib.sha256(files[f][1]).digest() for f in sorted(names))).hexdigest()[:12]


def test_files(files, globs):
    """{test file: (its helpers, requirement ids, work package ids)}. A helper is a file under the test globs that declares no test. It belongs
    to the tests that name it, directly or through another helper. One that nobody names belongs to all tests."""
    mine = {f: blob.decode(errors="replace") for f, (mode, blob) in files.items() if mode != "120000" and any(seg_match(f, g) for g in globs)}
    links = {f: [m.group(2) for m in map(build.MARK_RX.match, text.splitlines()) if m] for f, text in mine.items()}
    tests, helpers = [f for f in mine if links[f]], [f for f in mine if not links[f]]
    names = {f: [h for h in helpers if h != f and re.search(rf"\b{re.escape(PurePath(h).stem)}\b", mine[f])] for f in mine}

    def reach(f):
        seen, todo = set(), [f]
        while todo:
            new = [h for h in names[todo.pop()] if h not in seen]
            seen |= set(new)
            todo += new
        return seen

    used = {t: reach(t) for t in tests}
    loose = set(helpers) - set().union(*used.values())
    return {t: (used[t] | loose, build.req_ids(" ".join(links[t])), build.wp_ids(" ".join(links[t]))) for t in tests}


def parts(reqs, design, files, wishes=()):
    """The parts with their versions. `files`: path -> (git mode, content) of main or of a worktree. `wishes`: what the owner asked for and
    no requirement holds yet. Each part names in `files` what its maker writes.

    @relation(SF-LAB-009, scope=function)"""
    out = {}

    def add(part, kind, depends, version=None, file=None, own=(), **more):
        out[part] = {"kind": kind, "depends": sorted(set(depends)), "version": version, "file": file or part, "files": sorted(own), **more}

    # one author at a time writes each kind of paper, programmers work side by side
    for r in reqs:
        add(r["id"], "requirement", [], baseline.fingerprint(r), "requirements", [trace.REQS])
    for w, kind in dict(wishes).items():
        if kind == "requirement":
            add(w, "requirement", [], None, "requirements", [trace.REQS])
    if not out:
        add("requirements", "requirement", [], None, "requirements", [trace.REQS])
    known = list(out)
    for w, kind in dict(wishes).items():
        if kind in ("offer", "test"):
            add(w, kind, [], None, {"offer": "design", "test": "tests"}[kind])
    if not design:
        add("offers", "offer", known, None, "design")
        add(PLAN, "plan", [], None, "design")
        return out
    wps = design["work_packages"]
    offer = {w["id"]: f"offer:{w['id']}" for w in wps}
    for w in wps:
        page = [f for f in (offer_file(w["id"]),) if f in files]
        add(offer[w["id"]], "offer", [r for r in w["reqs"] if r in out], trace.version([w, files_hash(files, page)]), "design", [offer_file(w["id"])])
    left = {d["req"] for d in design.get("deferred", [])} | {r for w in wps for r in w["reqs"]}
    for r in reqs:
        if r["priority"] == "MUST" and r["id"] not in left:
            add(f"offer for {r['id']}", "offer", [r["id"]], None, "design")
    manifests = [f for f in files if any(seg_match(f, g) for g in pack.MANIFEST_GLOBS)]
    unplanned = design.get("verification_plan") and pack.unplanned(reqs, design["verification_plan"])   # a requirement is new or is verified in another way: the plan is work again
    add(PLAN, "plan", [], None if unplanned else trace.version([design.get("verification_plan"), design["test_globs"], files_hash(files, manifests)]), "design", manifests)

    uses = {w["id"]: [offer[x] for x in (w["id"], *w["depends"]) if x in offer] for w in wps}
    suite, tested, cited = test_files(files, design["test_globs"]), {w: [] for w in offer}, set()
    for t, (helpers, rs, ws) in suite.items():
        ws = [w for w in ws if w in offer]
        for w in ws:
            tested[w].append(f"test:{t}")
        cited |= rs
        seen = [o for w in ws for o in uses[w]] or [offer[w["id"]] for w in wps if rs & set(w["reqs"])]
        add(f"test:{t}", "test", [r for r in rs if r in out] + seen, files_hash(files, {t} | helpers), "tests", {t} | helpers,
            ids=sorted(f"TST-{m.group(1)}" for m in map(build.MARK_RX.match, files[t][1].decode(errors="replace").splitlines()) if m))
    for r in reqs:
        if r["priority"] == "MUST" and r["verification"] == "test" and r["id"] not in cited:
            add(f"test of {r['id']}", "test", [r["id"]] + [offer[w["id"]] for w in wps if r["id"] in w["reqs"]], None, "tests")
    for w in wps:
        if not tested[w["id"]]:
            tested[w["id"]].append(f"test of {w['id']}")
            add(f"test of {w['id']}", "test", [r for r in w["reqs"] if r in out] + uses[w["id"]], None, "tests")
        code = [f for f in files if any(seg_match(f, g) for g in w["scope"])]
        add(w["id"], "package", uses[w["id"]] + tested[w["id"]], files_hash(files, code) if code else None, w["id"], code, offer=offer[w["id"]],
            after=[x for x in w["depends"] if x in offer])   # its tests run with the real code of these, so they are built first
    return out


def of_main(con, proj, commit="HEAD", wishes=()):
    """The parts as main has them."""
    reqs = (pack.newest(con, proj["id"], "requirements")[1] or {}).get("requirements", [])
    return parts(reqs, pack.design_of(con, proj["id"]), build.commit_files(proj["repo"], commit), wishes)


def facts_of_stages(con, proj):
    """A project from before the repairs: its stages, checks and finished packages as facts. What a stage left behind is finished.

    @relation(SF-LAB-009, scope=function)"""
    pid = proj["id"]
    at = 6 if proj["stage"] == "reported" else pack.stage_index(proj["stage"])
    now = of_main(con, proj)
    facts, n = [{"type": "content", "parts": now}], 0

    def task(kind, target, part, outcome=None):
        nonlocal n
        n += 1
        facts.append({"type": "start", "task": n, "kind": kind, "target": target, "part": part})
        if outcome:
            facts.append({"type": "result", "task": n, "outcome": outcome})

    wps = [w["id"] for w in pack.design_of(con, pid).get("work_packages", [])]
    built = {wps[i] for i in pack.built(con, pid) if i < len(wps)}
    for p in sorted(now, key=lambda p: KINDS.index(now[p]["kind"])):
        kind = now[p]["kind"]
        if at > {"requirement": 0, "offer": 1, "plan": 1, "test": 2, "package": 3}[kind] or p in built:
            task("check", p, p, "passed")
    for kind, stage in (("whole", 3), ("verify", 4)):
        if at > stage:
            task(kind, kind, None, "passed")
    for t in con.execute("SELECT type, input FROM tasks WHERE project=? AND stage=? AND status='running'", (pid, proj["stage"])):
        kinds = {"requirements": ("requirement",), "design": ("offer", "plan"), "tests": ("test",), "implement": ("package",)}.get(t["type"], ())
        i = json.loads(t["input"] or "{}").get("wp_index", "all")
        for p in now:
            if now[p]["kind"] in kinds and (t["type"] != "implement" or i == "all" or p == wps[int(i)]):
                task("work", p, p)
    if at == 6:
        facts.append({"type": "release"})
    return facts


def look(con, proj):
    """The state of a project now, or None for a lab and for a project whose tests have no ids: they name no part."""
    if flow.on(con, proj["id"]):
        return flow.now(con, proj["id"])
    if pack.is_lab(proj) or not pack.test_ids(con, proj["id"]):
        return None
    return replay({}, facts_of_stages(con, proj))


# ---- in words ---------------------------------------------------------------------------------------------------------


def name(part):
    return f"what {part[6:]} offers" if part.startswith("offer:") else f"the test {part[5:]}" if part.startswith("test:") else \
        f"the {part}" if part == PLAN else "a wish" if part.startswith("wish ") else part


def count(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def holder(s, r):
    if r["status"] == "asked":
        return "waits for your answer"
    if r["status"] == "more":
        return "with the judges"
    part = s.next_part(r)
    return "with the reviewers" if part in r["written"] else f"with {MAKERS[s.project[part]['kind']]}"


def line(s: State):
    """One sentence for the pages and the command line: "Build: 5 of 12 packages finished, 3 wait. 1 repair: what WP-01 offers, with the designer."

    @relation(SF-LAB-009, scope=function)"""
    step = STEPS[s.step]
    kind, units = UNITS.get(step, ("package", "packages"))
    mine = [s.parts[p] for p in s.order if s.project[p]["kind"] == kind]
    text = f"{step}: {mine.count('finished')} of {len(mine)} {units} finished"
    for state, one, many in (("in work", "is in work", "are in work"), ("waits", "waits", "wait"), ("needs work", "needs work", "need work"),
                             ("in doubt", "is in doubt", "are in doubt"), ("set aside", "is set aside", "are set aside")):
        if n := mine.count(state):
            text += f", {count(n, one, many)}"
    text += "."
    if late := [p for p in s.order if s.project[p]["kind"] in KINDS[:KINDS.index(kind)] and s.parts[p] in ("in work", "needs work", "in doubt")]:
        text += f" {count(len(late), 'earlier part is', 'earlier parts are')} open: {', '.join(name(p) for p in late[:3])}{' and more' if late[3:] else ''}."
    if repairs := s.open_repairs():
        text += f" {count(len(repairs), 'repair')}: " + "; ".join(
            f"{' and '.join(name(p) for p in r['parts'])}, {holder(s, r)}" for r in repairs) + "."
    if n := sum(r["status"] in ("report", "owner") for r in s.reports.values()):
        text += f" {count(n, 'report')} not decided yet."
    return text


def as_json(s: State):
    """For the web page: every part with its state and what it depends on, the repairs, and the sentence."""
    return {"line": line(s), "step": STEPS[s.step],
            "parts": [{"id": p, "kind": s.project[p]["kind"], "state": s.parts[p], "depends": s.project[p]["depends"]} for p in s.order],
            "repairs": [{"id": r["id"], "parts": r["parts"], "failed_rounds": rounds(r), "holder": holder(s, r)} for r in s.open_repairs()]}
