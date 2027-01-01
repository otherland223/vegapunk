"""StrictDoc traceability for lab projects.

The requirements are a StrictDoc document (`docs/sdoc/requirements.sdoc`, written by the requirements author). The trace
documents are composed by the runner from the ledger, never by an agent: design elements and work packages to the
requirements they serve (`docs/sdoc/design-trace.sdoc`), test cases with their last JUnit result
(`docs/sdoc/test-trace.sdoc`), and a verification node for every requirement (`docs/sdoc/verification-trace.sdoc`).
Every check exports `docs/sdoc/` with StrictDoc under a runner-owned configuration. A document that does not parse,
a written document missing from the export, a requirements document that differs from the record, a citation of an
unknown requirement id, and a MUST without its design, test or (at release) verification link fail the check.
The HTML export is kept with the run's results (and with the release).

@relation(SF-TRC-001, SF-TRC-002, SF-TRC-003, scope=file)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from ...core.sandbox import real_dir

GRAMMAR_SRC = Path(__file__).resolve().parent / "sdoc" / "grammar.sgra"
GRAMMAR = "docs/sdoc/grammar.sgra"
REQS = "docs/sdoc/requirements.sdoc"
TRACE_DIR = "docs/sdoc"   # StrictDoc imports a grammar only from the folder of the document
FILES = [f"{TRACE_DIR}/*"]   # what runner checks may write for the trace
DOC_UIDS = {"requirements.sdoc": "DOC-REQ", "design-trace.sdoc": "DOC-DESIGN-TRACE", "test-trace.sdoc": "DOC-TEST-TRACE",
            "verification-trace.sdoc": "DOC-VERIFY-TRACE"}
KIND = {"functional": "FUNCTIONAL", "quality": "QUALITY", "constraint": "CONSTRAINT", "interface": "INTERFACE"}
EXPORT_TIMEOUT_S = 900
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def strictdoc_exe():
    """The StrictDoc executable: FACTORY_STRICTDOC, else PATH, else ~/.local/bin (uv tool install)."""
    for c in (os.environ.get("FACTORY_STRICTDOC"), shutil.which("strictdoc"), str(Path.home() / ".local/bin/strictdoc")):
        if c and Path(c).is_file():
            return c
    return None


def esc(text):
    """Agent or ledger text made inert for StrictDoc: no control characters (a NUL makes StrictDoc skip the file as
    binary), no closing markers, no inline LINK/ANCHOR markup, no line that starts like an element tag."""
    t = CONTROL.sub(" ", str(text or ""))
    t = t.replace("<<<", "< < <").replace(">>>", "> > >")
    t = re.sub(r"\[(\s*)(LINK|ANCHOR)(\s*):", r"[\1\2\3 :", t, flags=re.I)
    t = re.sub(r"(?m)^(\s*)\[", r"\1 [", t)
    return t.strip() or "-"


SINGLE = {"UID", "TITLE", "PRIORITY", "KIND", "VERIFICATION", "STATUS", "RESULT", "VERDICT", "VERSION", "SEEN"}


def field(name, value):
    v = esc(value)
    if name in SINGLE:   # StrictDoc: reserved and choice fields are single-line
        return f"{name}: {' '.join(v.split())}"
    return f"{name}: >>>\n{v}\n<<<"


def header(title, uid_, note):
    return (f"[DOCUMENT]\nTITLE: {title}\nUID: {uid_}\nOPTIONS:\n  MARKUP: Text\n\n[GRAMMAR]\nIMPORT_FROM_FILE: grammar.sgra\n\n"
            f"[TEXT]\n{field('STATEMENT', note)}\n\n")


def element(tag, fields, parents=()):
    out = [f"[{tag}]"] + [field(k, v) for k, v in fields if v not in (None, "")]
    if parents:
        out.append("RELATIONS:")
        for p in parents:
            out += ["- TYPE: Parent", f"  VALUE: {p}"]
    return "\n".join(out) + "\n\n"


def uid(x):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(x)).strip("-").upper() or "X"


class Uids:
    """Unique UIDs per kind prefix: two ids that sanitise to the same text get a counter suffix."""

    def __init__(self):
        self.seen = set()

    def __call__(self, prefix, raw):
        base = f"{prefix}-{uid(raw)}"
        u, n = base, 2
        while u in self.seen:
            u, n = f"{base}-{n}", n + 1
        self.seen.add(u)
        return u


def requirements_doc(reqs, status="ACCEPTED"):
    """docs/sdoc/requirements.sdoc composed from the accepted ledger record (projects whose requirements were accepted
    as markdown before StrictDoc became the vehicle)."""
    s = header("Requirements", "DOC-REQ", "Composed by the factory runner from the accepted requirements record. "
               "docs/requirements.md holds the prose of that stage.")
    for r in reqs:
        s += element("REQUIREMENT", [("UID", r["id"]), ("TITLE", r["title"]), ("STATEMENT", r["statement"]), ("PRIORITY", r["priority"]),
                                     ("KIND", KIND.get(r["kind"], "FUNCTIONAL")), ("VERIFICATION", r["verification"].upper()),
                                     ("ACCEPTANCE", "\n".join(f"- {a}" for a in r["acceptance"])), ("SOURCE", r["source"]),
                                     ("STATUS", status)])
    return s


def version(obj):
    """The content hash of a ledger entry (a requirement, a design part)."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


def seen(parents, vers):
    """A link with the version it saw, per parent: the requirements and design parts of this check (compose)."""
    known = {**vers["requirements"], **{k: v["version"] for k, v in vers.get("design", {}).items()}}
    return {x: known[x] for x in parents if x in known}


def design_doc(design, req_ids, vers=None):
    """Returns (document, unknown requirement ids cited by the design). `vers` (projects with test ids): the versions of the
    requirements; the parts are added with their version and links.

    @relation(SF-TRC-002, scope=function)
    """
    by_el, unknown = {}, set()
    for t in design.get("trace", []):
        if t["req"] not in req_ids:
            unknown.add(t["req"])
        for e in t["elements"]:
            by_el.setdefault(e, []).append(t["req"])
    u = Uids()

    def part(u_, obj, fields, parents=()):
        fields = [("UID", u_), *fields]
        if vers is not None:
            v = vers.setdefault("design", {})[u_] = {"version": version(obj), "links": seen(parents, vers)}
            fields += [("VERSION", v["version"]), ("SEEN", links_text(v["links"]))]
        return element("DESIGN_ELEMENT", fields, parents)
    s = header("Design trace", "DOC-DESIGN-TRACE", "Composed by the factory runner from the accepted design record: each design "
               "element and work package with the requirements it serves. docs/design.md holds the design.")
    for c in design.get("components", []):
        parents = sorted(r for r in set(by_el.get(c["id"], []) + by_el.get(c["name"], [])) if r in req_ids)
        s += part(u("DE-C", c["id"]), c, [("TITLE", c["name"]), ("STATEMENT", c["purpose"] + (
            "\nInterfaces: " + "; ".join(c["interfaces"]) if c["interfaces"] else "")), ("KIND", "COMPONENT")], parents)
    for d in design.get("decisions", []):
        s += part(u("DE-D", d["id"]), d, [("TITLE", d["decision"][:120]), ("STATEMENT", d["why"]), ("KIND", "DECISION")])
    for w in design.get("work_packages", []):
        unknown |= {r for r in w["reqs"] if r not in req_ids}
        s += part(u("DE-WP", w["id"]), w, [("TITLE", w["title"]), ("STATEMENT", "Write scope: " + ", ".join(w["scope"])),
                                           ("KIND", "WORK_PACKAGE")], sorted({r for r in w["reqs"] if r in req_ids}))
    for x in design.get("deferred", []):
        if x["req"] not in req_ids:
            unknown.add(x["req"])
        s += part(u("DE-DEFER", x["req"]), x, [("TITLE", f"Deferred: {x['req']}"), ("STATEMENT", x["why"]), ("KIND", "DEFERRAL")], [x["req"]] if x["req"] in req_ids else [])
    return s, unknown


def links_text(links):
    return ", ".join(f"{k}@{v}" for k, v in sorted(links.items()))


WORST = ("error", "failed", "unstable", "skipped", "passed")


def test_versions(marks, cases, vers):
    """Adds every declared test to `vers`: file, version, links with the versions they saw, and its results, parameter ->
    status (the worst one when two steps run the same test).

    @relation(SF-TRC-005, scope=function)
    """
    tests = vers["tests"] = {t: {"file": m["file"], "version": m["version"], "results": {},
                                 "links": seen(sorted(m["reqs"]) + [f"DE-WP-{uid(w)}" for w in sorted(m["wps"])], vers)} for t, m in sorted(marks.items())}
    for c in cases or []:
        if c.get("id"):
            res = tests[c["id"]]["results"]
            res[c["param"]] = min(c["status"], res.get(c["param"], "passed"), key=WORST.index)


def base_versions(wt, reqs):
    """The requirements, and the design document as a whole: its prose says more than the design record's parts."""
    from .build import tree_hash
    return {"requirements": {r["id"]: version(r) for r in reqs}, "design_document": tree_hash(wt, ["docs/design.md"])[:12]}


def all_versions(wt, ctx, marks, cases, vers):
    """`vers` as compose fills it, for a check that writes no trace (the focused one)."""
    vers.update(base_versions(wt, (ctx.get("requirements") or {}).get("requirements", [])))
    if ctx.get("design"):
        design_doc(ctx["design"], set(vers["requirements"]), vers)
    test_versions(marks, cases, vers)


def case_uid(tid, param):
    """The StrictDoc UID of a test case: its id and parameter. A parameter that is no plain word also gets its hash, so two
    cases never share a UID and no UID depends on the order."""
    plain = re.sub(r"[^A-Za-z0-9]+", "-", param).strip("-")
    return tid + (f"-{plain}" if plain else "") + (f"-{hashlib.sha256(param.encode()).hexdigest()[:6]}" if plain != param else "")


def marked_tests_doc(marks, cases, req_ids, vers, wp_known=None):
    """The test trace of a project with test ids: one node per declared test and parameter. Returns what tests_doc returns.

    @relation(SF-TRC-005, scope=function)
    """
    test_versions(marks, cases, vers)
    title = {(c["id"], c["param"]): c["name"] for c in cases or [] if c.get("id")}
    s = header("Test trace", "DOC-TEST-TRACE", "Composed by the factory runner: every test the test files declare (@test lines), with its links, "
               "its version, the versions its links saw and its result in the newest runner check (NOT_RUN before the first).")
    for t, v in vers["tests"].items():
        des = sorted(f"DE-WP-{uid(w)}" for w in marks[t]["wps"] if w in (wp_known or set()))
        reqs = sorted(marks[t]["reqs"] & req_ids)
        level = "component" if des and not reqs else "system" if reqs and not des else "system and component"
        for param, status in sorted(v["results"].items()) or [("", "not_run")]:
            name = title.get((t, param), t)
            s += element("TEST", [("UID", case_uid(t, param)), ("TITLE", name[:160]), ("STATEMENT", f"{name}\nFile: {v['file']}\nLevel: {level}"),
                                  ("RESULT", {"unstable": "FAILED"}.get(status, status.upper())), ("VERSION", v["version"]),
                                  ("SEEN", links_text(v["links"]))], reqs + des)
    u = Uids()
    for c in cases or []:   # a file that did not load, a broken report: no test, but a result nobody may miss
        if not c.get("id"):
            s += element("TEST", [("UID", u("NOID", c["name"][:80])), ("TITLE", c["name"][:160]), ("STATEMENT", f"{c['name']}\nNo declared test id."),
                                  ("RESULT", {"unstable": "FAILED"}.get(c["status"], c["status"].upper()))])
    return s, ({r for m in marks.values() for r in m["reqs"]} - req_ids) | ({w for m in marks.values() for w in m["wps"]} - (wp_known or set()))


def tests_doc(cases, req_ids, files_refs=None, wp_known=None):
    """Returns (document, unknown requirement ids cited by test names or files).

    @relation(SF-TRC-002, scope=function)
    """
    from .build import req_ids as cited, wp_ids as wp_cited
    unknown = set()
    s = header("Test trace", "DOC-TEST-TRACE", "Composed by the factory runner: every test case with the requirements its name "
               "cites and its result in the newest runner check (or, before the first run, every test file).")
    if cases:
        for i, c in enumerate(cases, 1):
            ids = cited(c["name"])
            unknown |= ids - req_ids
            des = sorted(f"DE-WP-{uid(w)}" for w in wp_cited(c["name"]) if w in (wp_known or set()))
            level = "component" if des and not (ids & req_ids) else "system" if (ids & req_ids) and not des else "system and component"
            s += element("TEST", [("UID", f"TC-{i:04d}"), ("TITLE", c["name"][:160]), ("STATEMENT", f"{c['name']}\nLevel: {level}"),
                                  ("RESULT", {"unstable": "FAILED"}.get(c["status"], c["status"].upper()))], sorted(ids & req_ids) + des)
    else:
        refs = files_refs or {}
        unknown |= set(refs) - req_ids
        files = sorted({f for fs in refs.values() for f in fs})
        for i, f in enumerate(files, 1):
            s += element("TEST", [("UID", f"TF-{i:04d}"), ("TITLE", f), ("STATEMENT", f"Test file {f}"), ("RESULT", "NOT_RUN")],
                         sorted(r for r, fs in refs.items() if f in fs and r in req_ids))
    return s, unknown


def verification_doc(reqs, matrix, verifier=None, plan=None):
    """One verification node per requirement: the runner's matrix for test-verified requirements, the verifier's
    verdict for the others (and alongside); NOT_VERIFIED where there is no evidence."""
    vmap = {x["req"]: x for x in (verifier or {}).get("matrix", [])}
    s = header("Verification trace", "DOC-VERIFY-TRACE", "Composed by the factory runner from the runner's requirement matrix "
               "(JUnit) and the verifier's report.")
    for r in reqs:
        rid, m, v = r["id"], (matrix or {}).get(r["id"]), vmap.get(r["id"])
        parts = [f"plan: {e['instrument']}: {e['how']}" for e in (plan or {}).get(rid, [])]
        if m is not None:
            parts.append(f"runner: {m.get('passed', 0)} of {m.get('tests', 0)} cited tests passed"
                         + (f"; failing: {', '.join(m['failed'])}" if m.get("failed") else ""))
        if v is not None:
            parts.append(f"verifier: {v['verdict']} by {v['method']}; evidence: {'; '.join(v['evidence'])[:1500]}")
        s += element("VERIFICATION", [("UID", f"VR-{rid}"), ("TITLE", f"Verification of {rid}"),
                                      ("STATEMENT", "\n".join(parts) or "no evidence recorded"),
                                      ("VERDICT", "VERIFIED" if is_verified(r, matrix, vmap) else "NOT_VERIFIED")], [rid])
    return s


def is_verified(r, matrix, vmap):
    if r["verification"] == "test":
        return bool((matrix or {}).get(r["id"], {}).get("ok"))
    v = vmap.get(r["id"])
    return bool(v and v["verdict"] == "verified")


def boxed(exe, argv, out_dir):
    """The command for StrictDoc in a sandbox without a network: an agent wrote the text, and a directive such as `include`
    reads a file by its path. It sees /usr, its own program and the folder of this check, and nothing else.

    @relation(SF-BLD-001, scope=function)
    """
    real = Path(exe).resolve()
    see = {str(real)}
    venv = real.parent.parent
    if (venv / "pyvenv.cfg").is_file():   # uv and pip put it into an environment of its own, whose Python may lie elsewhere
        see, link = {str(venv)}, venv / "bin" / "python"
        for _ in range(9):   # every step of the way to this Python, because the system follows it by name
            see |= {str(d) for d in (link.parent.parent, link.resolve().parent.parent) if not Path.home().is_relative_to(d)}   # never the home folder itself
            if not link.is_symlink():
                break
            link = link.parent / os.readlink(link)
    out = str(Path(out_dir).resolve())
    return ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--unshare-all", "--die-with-parent", "--new-session",
            *(x for d in sorted(see) if not d.startswith("/usr/") and d != "/usr" for x in ("--ro-bind", d, d)), "--bind", out, out, "--chdir", out,
            "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin", "--setenv", "LANG", "C.UTF-8", "--", str(real), *argv]


def export(wt, out_dir):
    """StrictDoc export of docs/sdoc/ only (JSON and HTML), from a copy, with a runner-owned configuration.
    Returns (problems, json index or None).

    @relation(SF-TRC-003, scope=function)
    """
    exe = strictdoc_exe()
    if not exe:
        return ["StrictDoc is not installed on the runner machine (install: uv tool install strictdoc): the trace gate cannot run"], None
    out = Path(out_dir) / "strictdoc"
    src = Path(out_dir) / "sdoc-src"
    shutil.rmtree(out, ignore_errors=True)
    shutil.rmtree(src, ignore_errors=True)
    (src / "sdoc").mkdir(parents=True)
    sd = Path(wt) / TRACE_DIR
    for f in (sorted(sd.glob("*.sdoc")) if sd.is_dir() else []):
        if f.is_file() and not f.is_symlink():   # no links: nothing outside the worktree is read
            shutil.copyfile(f, src / "sdoc" / f.name)
    shutil.copyfile(GRAMMAR_SRC, src / "sdoc" / "grammar.sgra")   # always the pack's grammar
    cfg = Path(out_dir) / "strictdoc-config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "strictdoc.toml").write_text('[project]\ntitle = "Lab project trace"\n')
    try:
        p = subprocess.run(boxed(exe, ["export", "--formats", "json,html", "--no-parallelization", "--config", str(cfg.resolve() / "strictdoc.toml"),
                                       str(src.resolve()), "--output-dir", str(out.resolve())], out_dir), capture_output=True, text=True, timeout=EXPORT_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return [f"StrictDoc export did not finish within {EXPORT_TIMEOUT_S} s"], None
    except OSError as e:
        return [f"StrictDoc could not start: {e}"], None
    if p.returncode != 0:
        text = re.sub(r"\x1b\[[0-9;]*m", "", p.stdout + p.stderr)
        errs = [l.replace(str(src / "sdoc") + "/", "docs/sdoc/") for l in text.splitlines() if re.search(r"\berror\b", l, re.I)]
        return [f"StrictDoc export failed: {' | '.join(errs)[-2000:] or text[-1500:]}"], None
    try:
        index = json.loads((out / "json" / "index.json").read_text())
    except (OSError, ValueError) as e:
        return [f"StrictDoc wrote no readable JSON index: {e}"], None
    have = {d.get("UID") for d in index.get("DOCUMENTS", [])}
    lost = [f"{n} ({u})" for n, u in DOC_UIDS.items() if (src / "sdoc" / n).is_file() and u not in have]
    if lost:   # StrictDoc skips a file it takes for binary and still exits 0
        return [f"StrictDoc exported without these documents: {lost}"], index
    return [], index


def tidy(text, uid_):
    """The form of a document that an agent wrote: its UID, and the fields of each element in the order of the grammar. StrictDoc refuses a file with another order, and the
    content is the same, so no agent has to write it again. A field that the grammar does not know stays where it is wrong,
    and StrictDoc reports it.

    @relation(SF-TRC-001, scope=function)
    """
    text = re.sub(r"\A(\[DOCUMENT\]\nTITLE: .*\n)(?!UID:)", rf"\1UID: {uid_}\n", text)
    known = {}
    for part in re.split(r"^- TAG: ", GRAMMAR_SRC.read_text(), flags=re.M)[1:]:
        known[part.split("\n", 1)[0].strip()] = re.findall(r"^  - TITLE: (\w+)", part, re.M)
    out = []
    for el in re.split(r"(?m)^(?=\[)", _shield(text)):
        tag = re.match(r"\[\[?(\w+)\]\]?[ ]*\n", el)
        order = known.get(tag[1]) if tag else None
        body = el[tag.end():] if order else ""
        parts = re.split(r"(?m)^(?=[A-Z_]+:)", body)
        names = [x.split(":", 1)[0] for x in parts[1:]]
        fields = {n: x for n, x in zip(names, parts[1:])}
        if order and not parts[0].strip() and len(fields) == len(names) and set(names) - {"RELATIONS"} <= set(order):
            tail = re.search(r"\n*\Z", el)[0]
            new = [fields[n].rstrip("\n") for n in [*order, "RELATIONS"] if n in fields]
            el = el[:tag.end()] + "\n".join(new) + tail
        out.append(el)
    return "".join(out).replace(SHIELD, "")


SHIELD = "\x00"


def _shield(text):
    """Lines inside a >>> ... <<< block begin with a mark, so that no text of a requirement is taken for a field or an element."""
    return re.sub(r">>>\n(.*?)^<<<", lambda m: ">>>\n" + re.sub(r"(?m)^(?=.)", SHIELD, m[1]) + "<<<", text, flags=re.S | re.M)


def nodes(index, tag):
    out = []

    def walk(n):
        if isinstance(n, dict):
            if n.get("_NODE_TYPE") == tag:
                out.append(n)
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)
    walk(index)
    return out


def norm(t):
    return " ".join(esc(t).split()).lower()


def acceptance_items(t):
    return [norm(re.sub(r"^\s*[-*]\s*", "", x)) for x in str(t or "").splitlines() if x.strip()]


def check_requirements(index, reqs):
    """The StrictDoc requirements and the structured record must say the same: every field, after whitespace.

    @relation(SF-TRC-001, scope=function)
    """
    p = []
    sd = {n.get("UID"): n for n in nodes(index, "REQUIREMENT")}
    for r in reqs:
        n = sd.get(r["id"])
        if not n:
            p.append(f"{r['id']} is in the structured record but not in {REQS}")
            continue
        want = {"TITLE": norm(r["title"]), "STATEMENT": norm(r["statement"]), "PRIORITY": r["priority"],
                "KIND": KIND.get(r["kind"], "FUNCTIONAL"), "VERIFICATION": r["verification"].upper()}
        got = {"TITLE": norm(n.get("TITLE")), "STATEMENT": norm(n.get("STATEMENT")), "PRIORITY": n.get("PRIORITY"),
               "KIND": n.get("KIND"), "VERIFICATION": n.get("VERIFICATION")}
        diff = [k for k in want if want[k] != got[k]]
        if acceptance_items(n.get("ACCEPTANCE")) != [norm(a) for a in r["acceptance"]]:
            diff.append("ACCEPTANCE")
        if diff:
            p.append(f"{r['id']}: {', '.join(diff)} in {REQS} differ from the structured record")
    extra = sorted(set(sd) - {r["id"] for r in reqs})
    if extra:
        p.append(f"{REQS} has requirements that are not in the structured record: {extra[:10]}")
    return p


def links_of(design):
    return ({t["req"] for t in design.get("trace", []) if t["elements"]} | {r for w in design.get("work_packages", []) for r in w["reqs"]}
            | {x["req"] for x in design.get("deferred", [])})


def coverage(reqs, musts, design_links=None, test_links=None, verified=None):
    """Every MUST needs a design element, from tests on a test that cites it (when verified by test), and at release a
    VERIFIED node: the trace is a gate, not only a picture."""
    p = []
    for r in reqs:
        if r["id"] not in musts:
            continue
        if design_links is not None and r["id"] not in design_links:
            p.append(f"MUST {r['id']} has no design element in the trace")
        if test_links is not None and r["verification"] == "test" and r["id"] not in test_links:
            p.append(f"MUST {r['id']} has no test in the trace")
        if verified is not None and r["id"] not in verified:
            p.append(f"MUST {r['id']} is NOT_VERIFIED in the verification trace")
    return p


def compose(wt, ctx, cases=None, matrix=None, files_refs=None, verifier=None, verify=False, marks=None, vers=None):
    """Write the grammar and the trace documents, then export and check. Returns problems. `vers`: an empty dict in projects
    with test ids; it gets the version of every requirement, design part and test, and what each link and result saw.

    @relation(SF-TRC-002, scope=function)
    """
    wt = Path(wt)
    reqs = (ctx.get("requirements") or {}).get("requirements", [])
    ids = {r["id"] for r in reqs}
    musts = {r["id"] for r in reqs if r["priority"] == "MUST"} - set(ctx.get("deferred_ok") or [])
    for f in {GRAMMAR, REQS, f"{TRACE_DIR}/x"}:
        real_dir(wt, Path(f).parent)
    for f in (wt / GRAMMAR, wt / REQS, *(wt / TRACE_DIR / n for n in ("design-trace.sdoc", "test-trace.sdoc", "verification-trace.sdoc"))):
        if f.is_symlink():
            raise OSError(f"{f} is a link: the runner does not write through it")
    shutil.copyfile(GRAMMAR_SRC, wt / GRAMMAR)
    if not (wt / REQS).is_file() and reqs:
        (wt / REQS).write_text(requirements_doc(reqs))
    td = wt / TRACE_DIR
    probs, design_links, test_links, verified = [], None, None, None
    if vers is not None:
        vers.update(base_versions(wt, reqs))
    if ctx.get("design"):
        doc, unknown = design_doc(ctx["design"], ids, vers)
        (td / "design-trace.sdoc").write_text(doc)
        probs += [f"the design cites the unknown requirement id {i}" for i in sorted(unknown)[:10]]
        design_links = links_of(ctx["design"])
    if cases is not None or files_refs is not None:
        from .build import case_reqs as cited
        wps = {w["id"] for w in (ctx.get("design") or {}).get("work_packages", [])}
        doc, unknown = tests_doc(cases, ids, files_refs, wps) if marks is None else marked_tests_doc(marks, cases, ids, vers, wps)
        (td / "test-trace.sdoc").write_text(doc)
        probs += [f"tests cite unknown {'requirement' if marks is None else 'requirement or work package'} ids {sorted(unknown)[:10]}"] if unknown else []
        test_links = {r for c in cases for r in cited(c)} if cases else set(files_refs or {})
    vt = td / "verification-trace.sdoc"
    if verify:
        plan = {}
        for e in (ctx.get("design") or {}).get("verification_plan", []):
            plan.setdefault(e["req"], []).append(e)
        vt.write_text(verification_doc(reqs, matrix, verifier, plan))
        if verifier is not None:   # at release, with the verifier's report: every MUST must be verified
            vmap = {x["req"]: x for x in verifier.get("matrix", [])}
            verified = {r["id"] for r in reqs if is_verified(r, matrix, vmap)}
    elif vt.exists():
        vt.unlink()   # a verification trace from before a reopen is stale
    p2, index = export(wt, ctx["out"])
    probs += p2
    if index is not None:
        probs += check_requirements(index, reqs)
    probs += coverage(reqs, musts, design_links, test_links, verified)
    return probs
