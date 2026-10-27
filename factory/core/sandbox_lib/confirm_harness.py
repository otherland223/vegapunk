"""Factory harness for confirmatory scripts. It runs inside the sandbox as /job/script.py (Phase 6, 6.3).

The analyst's analysis/main.py has `analyse(data_dir) -> dict` with every key number and a boolean
`decision`. analysis/simulate.py has `generate(out_dir, seed, scenario)` for the scenarios "planned" and
"null". The two never run in the same sandbox.

Mode "real": analyse('/data') once, the numbers and the decision to /out/results.json. The real run on the
confirmation part and every simulated dataset use this same mode in the same sandbox layout: the tables
at /data/<dataset id>, the same /job files, the same config. Nothing the script can read says which one it is.
Mode "generate" (simulate.py only, no main.py): one dataset per item of the config, written to /out/<item id>.
The runner, outside the sandbox, sends each dataset to its own "real" sandbox run and counts the decisions
itself from the results, so code in main.py can neither see the scenario nor touch the count.
"""
import importlib.util
import json
import os

CFG = json.load(open("/job/harness.json"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def real():
    import factoryplot
    r = load("main", "/job/main.py").analyse("/data")
    if not isinstance(r, dict):
        raise TypeError(f"analyse must return a dict, it returned {type(r).__name__}")
    if not isinstance(r.get("decision"), bool):
        raise TypeError("analyse must return a boolean 'decision'")
    nums = {k: v for k, v in r.items() if k != "decision"}
    nums["decision"] = 1.0 if r["decision"] else 0.0
    factoryplot.results(nums)


def generate():
    sim = load("simulate", "/job/simulate.py")
    for item in CFG["items"]:
        d = os.path.join("/out", item["id"])
        os.makedirs(d)
        sim.generate(d, item["seed"], item["scenario"])


if CFG["mode"] == "generate":
    generate()
else:
    real()
