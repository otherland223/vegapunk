"""The suite in parallel parts, each test module in its own process: python3 tests/parts.py [PART/PARTS] [-j N]

`tests/parts.py 2/4` runs the second of four parts, `tests/parts.py -j 4` runs everything with four processes at a time.
Every module gets its own fresh TMPDIR and FACTORY_STATE on disk, so no module can reach another one or a live ledger.
The end names every skipped test with its reason and counts them. A module with neither a test nor a skipped one fails, so an empty run
never passes. On GitHub the same summary goes to the page of the run.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = "PARTS-RESULT "
# seconds on a machine with four cores, only to make the parts equally long. A module that is not listed counts 20.
SECONDS = {"test_phase6": 210, "test_phase2": 180, "test_hardening": 155, "test_checkpoints": 110, "test_phase3": 65, "test_software": 60,
           "test_seeded_scored": 60, "test_phase4_fixes": 45, "test_software_units": 40, "test_experiment": 36, "test_phase5": 36,
           "test_lifecycle": 35, "test_mission_faults": 76, "test_missions": 54, "test_phase0_fixes": 33, "test_cp_core": 32, "test_e2e": 25, "test_readers": 35,
           "test_software_baseline": 60, "test_back_to_analysis": 60, "test_back_to_design": 35, "test_experiment_workers": 25, "test_experiment_families": 25}


def split(modules, parts):
    """The modules in `parts` groups: the longest first, each into the group that is shortest so far."""
    groups = [[0, []] for _ in range(parts)]
    for m in sorted(modules, key=lambda m: (-SECONDS.get(m, 20), m)):
        g = min(groups, key=lambda g: g[0])
        g[0] += SECONDS.get(m, 20)
        g[1].append(m)
    return [g[1] for g in groups]


def one(module):
    """In the process of one module: its tests as run_suite.sh finds them, then one line of JSON with the counts."""
    sys.path.insert(0, str(ROOT))
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern=f"{module}.py")
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    print(MARK + json.dumps({"tests": r.testsRun, "skipped": [[t.id(), why] for t, why in r.skipped]}))
    return 0 if r.wasSuccessful() else 1


def run(module, d):
    (d / "tmp").mkdir(parents=True)
    env = dict(os.environ, TMPDIR=str(d / "tmp"), FACTORY_STATE=str(d / "state"),
               FACTORY_DISK_FLOOR=os.environ.get("FACTORY_DISK_FLOOR", "0"))
    t = time.time()
    p = subprocess.run([sys.executable, "-W", "ignore", __file__, "--module", module], cwd=ROOT, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    counts = [json.loads(x[len(MARK):]) for x in p.stdout.splitlines() if x.startswith(MARK)] or [{"tests": 0, "skipped": []}]
    subprocess.run(["chmod", "-R", "u+w", str(d)], capture_output=True)
    shutil.rmtree(d, ignore_errors=True)
    return {"module": module, "seconds": time.time() - t, "out": p.stdout, "ok": p.returncode == 0 and (counts[-1]["tests"] > 0 or bool(counts[-1]["skipped"])), **counts[-1]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("part", nargs="?", default="1/1")
    ap.add_argument("-j", type=int, default=1, help="processes at the same time")
    ap.add_argument("--module", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.module:
        return one(a.module)
    part, parts = (int(x) for x in a.part.split("/"))
    if not 1 <= part <= parts:
        ap.error(f"no part {part} of {parts}")
    mine = split([p.stem for p in (ROOT / "tests").glob("test_*.py")], parts)[part - 1]
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "factory-test-tmp" / f"part-{part}-{os.getpid()}"
    done = []
    with ThreadPoolExecutor(a.j) as ex:
        for f in as_completed([ex.submit(run, m, base / f"m{i:02}") for i, m in enumerate(mine)]):
            r = f.result()
            print(f"{'ok   ' if r['ok'] else 'WRONG'} {r['module']}: {r['tests']} tests in {r['seconds']:.0f} s", flush=True)
            if not r["ok"]:
                print(r["out"], flush=True)
            done.append(r)
    shutil.rmtree(base, ignore_errors=True)
    bad = [r["module"] for r in done if not r["ok"]]
    skipped = [s for r in done for s in r["skipped"]]
    lines = [f"Part {part} of {parts}: {sum(r['tests'] for r in done)} tests in {len(done)} modules, {len(bad)} modules failed, {len(skipped)} tests skipped"]
    lines += [f"- skipped {name}: {why}" for name, why in skipped]
    lines += [f"- failed: {m}" for m in bad]
    print("\n".join(lines))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("\n".join([f"**{lines[0]}**", ""] + lines[1:]) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
