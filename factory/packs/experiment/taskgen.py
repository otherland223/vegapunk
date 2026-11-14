"""Owner-licensed procedural tasks (E8): a seeded generator of small stdlib Python projects with hidden tests.

One task is a package `app/` with several stage modules and a pipeline. The rules of each stage are spread over
spec files with retired decoy sections and a changelog of amendments, so the agent has to read a lot of text and
apply it exactly. The hidden tests and a reference solution are generated with the task and never enter a trial.
Size knobs: stages, decoys per stage, amendments and filler parts. The pilot calibrates them (E1).
"""
import hashlib
import json
import random
from pathlib import Path

GENERATOR = "factory-taskgen-v1"
SOURCE = "factory taskgen v1, owner-licensed procedural tasks (E8)"
GRADE_FILES = ["app/**/*.py"]   # the only files copied into grading (E3): every .py file under app/, as TASK.md says
WORDS = ["amber", "basalt", "cedar", "delta", "ember", "fjord", "garnet", "harbor", "indigo", "juniper", "kestrel", "lagoon",
         "marble", "nectar", "onyx", "pepper", "quartz", "raven", "saffron", "tundra", "umber", "violet", "willow", "yarrow",
         "zephyr", "acorn", "bramble", "cobalt", "dune", "falcon", "glacier", "hazel", "iris", "jasper", "kelp", "lumen"]


def _ops(rng):
    """One random stage rule: (kind, params, description, python body)."""
    k = rng.choice(["keep_mod", "affine_mod", "drop_below", "running_sum_mod", "rotate", "dedupe", "sort_mod", "pair_sums",
                    "clamp", "digit_sum", "reverse_chunks"])
    if k == "keep_mod":
        d = rng.randint(2, 7); r = rng.randint(0, d - 1)
        return k, {"d": d, "r": r}
    if k == "affine_mod":
        return k, {"a": rng.randint(2, 9), "b": rng.randint(0, 20), "m": rng.randint(11, 97)}
    if k == "drop_below":
        return k, {"t": rng.randint(-20, 40)}
    if k == "running_sum_mod":
        return k, {"m": rng.randint(7, 101)}
    if k == "rotate":
        return k, {"k": rng.randint(1, 6)}
    if k == "dedupe":
        return k, {}
    if k == "sort_mod":
        return k, {"m": rng.randint(3, 9)}
    if k == "pair_sums":
        return k, {}
    if k == "clamp":
        lo = rng.randint(-10, 10)
        return k, {"lo": lo, "hi": lo + rng.randint(5, 50)}
    if k == "digit_sum":
        return k, {}
    return k, {"c": rng.randint(2, 5)}


TUNABLE = {"keep_mod": "d", "affine_mod": "a", "drop_below": "t", "running_sum_mod": "m", "rotate": "k", "sort_mod": "m",
           "clamp": "hi", "reverse_chunks": "c"}


def describe(kind, p):
    return {
        "keep_mod": f"Keep only the values x for which x modulo {p.get('d')} equals {p.get('r')} (Python's % operator). Keep their order.",
        "affine_mod": f"Replace each value x by ({p.get('a')} * x + {p.get('b')}) modulo {p.get('m')} (Python's % operator).",
        "drop_below": f"Remove every value smaller than {p.get('t')}. Keep the order of the others.",
        "running_sum_mod": f"Replace the list by its running sums, each taken modulo {p.get('m')} after adding (Python's %). "
                           "The first output is the first value modulo the same number.",
        "rotate": f"Rotate the list left by {p.get('k')} places, wrapping around (k modulo the length). An empty list stays empty.",
        "dedupe": "Remove repeated values, keeping the first occurrence of each value and the order of first occurrences.",
        "sort_mod": f"Sort by the value modulo {p.get('m')} ascending, and for equal remainders by the value descending.",
        "pair_sums": "Replace the list by the sums of neighbouring pairs: element i is value i plus value i+1. A list of length n "
                     "gives n-1 values, a list shorter than 2 gives an empty list.",
        "clamp": f"Clamp each value into the closed range {p.get('lo')} to {p.get('hi')}.",
        "digit_sum": "Replace each value by the sum of the decimal digits of its absolute value.",
        "reverse_chunks": f"Cut the list into consecutive chunks of {p.get('c')} values (the last chunk may be shorter) and "
                          "reverse the order inside each chunk.",
    }[kind]


def body(kind, p):
    return {
        "keep_mod": f"    return [x for x in xs if x % {p.get('d')} == {p.get('r')}]",
        "affine_mod": f"    return [({p.get('a')} * x + {p.get('b')}) % {p.get('m')} for x in xs]",
        "drop_below": f"    return [x for x in xs if x >= {p.get('t')}]",
        "running_sum_mod": f"    out, s = [], 0\n    for x in xs:\n        s = (s + x) % {p.get('m')}\n        out.append(s)\n    return out",
        "rotate": f"    if not xs:\n        return []\n    k = {p.get('k')} % len(xs)\n    return list(xs[k:]) + list(xs[:k])",
        "dedupe": "    seen, out = set(), []\n    for x in xs:\n        if x not in seen:\n            seen.add(x)\n            out.append(x)\n    return out",
        "sort_mod": f"    return sorted(xs, key=lambda x: (x % {p.get('m')}, -x))",
        "pair_sums": "    return [xs[i] + xs[i + 1] for i in range(len(xs) - 1)]",
        "clamp": f"    return [min(max(x, {p.get('lo')}), {p.get('hi')}) for x in xs]",
        "digit_sum": "    return [sum(int(c) for c in str(abs(x))) for x in xs]",
        "reverse_chunks": f"    out = []\n    for i in range(0, len(xs), {p.get('c')}):\n        out += list(xs[i:i + {p.get('c')}])[::-1]\n    return out",
    }[kind]


def _call(code, fn, xs):
    ns = {}
    exec(compile(code, "<reference>", "exec"), ns)   # the generator's own reference code, never agent code
    return ns[fn](list(xs))


def _rand_list(rng, lo, hi):
    return [rng.randint(-30, 120) for _ in range(rng.randint(lo, hi))]


def _differing(rng, f_old, f_new, lo, hi, tries=500):
    """A random list on which the old and the new rule give different results, or None if none was found."""
    for _ in range(tries):
        xs = _rand_list(rng, max(lo, 1), hi)
        if f_old(xs) != f_new(xs):
            return xs
    return None


def tree_sha(root):
    """sha256 over the sorted relative paths and bytes of every file under root."""
    h = hashlib.sha256()
    root = Path(root)
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(f.relative_to(root).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def generate(seed, index, size):
    """One task as {files, hidden, solution, prompt, meta}. size: {stages, decoys, amendments, filler}."""
    rng = random.Random(f"{GENERATOR}:{seed}:{index}")
    n = int(size.get("stages", 6))
    names = rng.sample(WORDS, min(len(WORDS), n + n * int(size.get("decoys", 2))))
    active, decoy_names = names[:n], names[n:]
    stages = []
    for i, w in enumerate(active):
        kind, p = _ops(rng)
        stages.append({"fn": f"stage_{w}", "module": f"s{i + 1:02d}", "kind": kind, "spec": dict(p), "final": dict(p)})
    amend = []
    for j in range(int(size.get("amendments", 2))):   # later notes change a parameter: the spec alone is not enough
        cand = [s for s in stages if s["kind"] in TUNABLE]
        if not cand:
            break
        s = rng.choice(cand)
        key = TUNABLE[s["kind"]]
        old = s["final"][key]
        new = old + rng.randint(1, 4)
        if s["kind"] == "clamp":
            new = max(new, s["final"]["lo"] + 1)
        s["final"][key] = new
        amend.append(f"Amendment {j + 1}: in `{s['fn']}`, the value {old} in the rule is replaced by {new}. "
                     "All other parts of the rule stay as written in the spec.")
    order = list(range(n))
    rng.shuffle(order)
    files, hidden, solution = {}, {}, {}
    files["app/__init__.py"] = ""
    files["app/stages/__init__.py"] = ""
    for s in stages:
        stub = (f'"""Stage {s["fn"]}: see docs/spec for its rule."""\n\n\ndef {s["fn"]}(xs):\n'
                f'    """Takes a list of ints, returns a new list of ints."""\n    raise NotImplementedError\n')
        files[f"app/stages/{s['module']}.py"] = stub
        solution[f"app/stages/{s['module']}.py"] = f"def {s['fn']}(xs):\n{body(s['kind'], s['final'])}\n"
    imports = "".join(f"from app.stages.{s['module']} import {s['fn']}\n" for s in stages)
    files["app/pipeline.py"] = (imports + '\n\ndef run(xs):\n    """Apply the stages in the order of docs/pipeline.md."""\n'
                                "    raise NotImplementedError\n")
    solution["app/pipeline.py"] = imports + "\n\ndef run(xs):\n    xs = list(xs)\n" + \
        "".join(f"    xs = {stages[i]['fn']}(xs)\n" for i in order) + "    return xs\n"
    solution["app/__init__.py"] = ""
    solution["app/stages/__init__.py"] = ""
    # the spec over several parts, active rules mixed with retired ones
    sections = [(s["fn"], describe(s["kind"], s["spec"]), "active") for s in stages]
    for w in decoy_names:
        kind, p = _ops(rng)
        sections.append((f"stage_{w}", describe(kind, p), "retired, do not implement"))
    rng.shuffle(sections)
    parts = max(1, int(size.get("filler", 3)))
    for k in range(parts):
        chunk = sections[k::parts]
        txt = [f"# Stage rules, part {k + 1} of {parts}\n"]
        for fn, d, status in chunk:
            txt.append(f"## `{fn}`\n\nStatus: {status}.\n\nRule: {d}\n")
            for _ in range(int(size.get("notes", 3))):
                a, b = rng.sample(WORDS, 2)
                txt.append(f"Note: the {a} team reviewed this rule against the {b} records. No change was made.\n")
        files[f"docs/spec/part-{k + 1:02d}.md"] = "\n".join(txt)
    files["docs/pipeline.md"] = "# Pipeline order\n\n`run(xs)` applies the active stages in this order:\n\n" + \
        "".join(f"{i + 1}. `{stages[j]['fn']}`\n" for i, j in enumerate(order))
    files["docs/changelog.md"] = "# Changelog\n\n" + ("\n\n".join(amend) if amend else "No amendments.") + "\n"
    files["TASK.md"] = ("# Task\n\nImplement every function in `app/stages/` and `run` in `app/pipeline.py`.\n"
                        "The rules are in `docs/spec/` (only stages marked active), the order is in `docs/pipeline.md`, and "
                        "`docs/changelog.md` amends some rules. Use only the Python standard library. Do not rename "
                        "functions or modules. Hidden tests call each stage and `run` on lists of ints. Every `.py` file "
                        "under `app/` is graded (helper modules there are fine). Files outside `app/` are not graded.\n")
    # hidden tests: one per stage, three for the pipeline, values from the reference code. They are data (inputs and
    # expected values in cases.json), compared on the host (grading.py): no test code runs next to the solution.
    tests = []
    for s in stages:
        code = solution[f"app/stages/{s['module']}.py"]
        cases = [[]] + [_rand_list(rng, 0, 12) for _ in range(2)]   # the empty list is an edge case of every rule
        if s["final"] != s["spec"]:   # an amended rule: one case where the spec rule and the amended rule differ
            old = f"def {s['fn']}(xs):\n{body(s['kind'], s['spec'])}\n"
            xs = _differing(rng, lambda v: _call(old, s["fn"], v), lambda v: _call(code, s["fn"], v), 0, 12)
            if xs is not None:
                cases.append(xs)
        tests.append({"name": f"test_{s['fn']}", "calls": [{"module": f"app.stages.{s['module']}", "fn": s["fn"], "args": [xs],
                                                             "expected": _call(code, s["fn"], xs)} for xs in cases]})
    def pipe(params):
        def f(xs):
            ys = list(xs)
            for i in order:
                ys = _call(f"def {stages[i]['fn']}(xs):\n{body(stages[i]['kind'], stages[i][params])}\n", stages[i]["fn"], ys)
            return ys
        return f
    pcases = [_rand_list(rng, 4, 15) for _ in range(3)]
    if amend:   # one pipeline case where the amendments change the result
        xs = _differing(rng, pipe("spec"), pipe("final"), 4, 15)
        if xs is not None:
            pcases[-1] = xs
    for c, xs in enumerate(pcases):
        tests.append({"name": f"test_pipeline_{c + 1}", "calls": [{"module": "app.pipeline", "fn": "run", "args": [xs],
                                                                   "expected": pipe("final")(xs)}]})
    hidden["cases.json"] = json.dumps({"format": "factory-grade-cases-v1", "tests": tests}, indent=1, sort_keys=True) + "\n"
    prompt = files["TASK.md"]
    meta = {"generator": GENERATOR, "seed": seed, "index": index, "size": size, "stages": len(stages), "amendments": len(amend),
            "tests": len(tests)}
    return {"files": files, "hidden": hidden, "solution": solution, "prompt": prompt, "meta": meta}


def _write(root, tree):
    for rel, text in tree.items():
        p = Path(root) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def write_taskset(root, seed, n, size, licence, register_row):
    """Write n tasks under root/<task id>/{files,hidden,solution} and return the design's task list."""
    root = Path(root)
    out = []
    for i in range(n):
        t = generate(seed, i, size)
        tid = f"t{i + 1:03d}-" + hashlib.sha256(f"{seed}:{i}".encode()).hexdigest()[:6]
        d = root / tid
        for part in ("files", "hidden", "solution"):
            _write(d / part, t[part])
        (d / "prompt.md").write_text(t["prompt"])
        (d / "meta.json").write_text(json.dumps(t["meta"], sort_keys=True))
        out.append({"id": tid, "source": SOURCE, "licence": licence, "register_row": register_row,
                    "files_sha": tree_sha(d / "files"), "tests_sha": tree_sha(d / "hidden"),
                    "prompt_sha": hashlib.sha256(t["prompt"].encode()).hexdigest(), "tests": t["meta"]["tests"]})
    return out
