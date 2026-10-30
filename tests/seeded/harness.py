"""Seeded judgement faults (Phase 6, 6.6): a test helper, not a CLI.

manifest.json lists five faulty artefacts and one clean twin each, with the stage, the reviewer role and
the expected finding, and the scoring rule written before any real run: a hit names the stage and the
specific fault (fixed rubric), a false alarm is a REVISE on a clean twin, and the confirmatory label needs
at least 3 of 5 hits, both leakage-type faults hit and at most 1 false alarm. run_suite runs the reviewer
task once on each artefact and writes the verdicts and findings to a result file. It reports no score: on
the fake claude it only shows that the harness runs end to end. The scored run with three runs per artefact,
neutral ids and the judge is scored.py (Phase 8, item 8.4). Variants per fault come later (D-025).
"""
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "manifest.json"
ARTEFACT = "review/artefact.md"   # where the artefact sits in its project repo


def run_suite(con, pack, out_path, prefix="seeded"):
    from factory import cli
    from factory.core import runner
    m = json.loads(MANIFEST.read_text())
    results = []
    for a in m["artefacts"]:
        pid = f"{prefix}-{a['id'].replace('_', '-')}"
        if not con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
            cli.cmd_project(con, pid, pid, "labS", a["stage"], "exploratory", "seeded judgement suite",
                            files={ARTEFACT: str(HERE / "artefacts" / a["file"])})
            con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                    (pid, a["role"], a["stage"], json.dumps({"artifact": ARTEFACT}), "seeded suite", time.time()))
        done = runner.work(con, pack, 1, pid)
        run = con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None
        rec = con.execute("SELECT body FROM records WHERE run=? AND kind IN ('verdict','review')", (run["id"],)).fetchone() if run else None
        body = json.loads(rec["body"]) if rec else {}
        results.append({"id": a["id"], "fault": a["fault"], "twin_of": a.get("twin_of"), "stage": a["stage"], "role": a["role"],
                        "expected_finding": a["expected_finding"], "run": run["id"] if run else None,
                        "outcome": run["outcome"] if run else None, "verdict": body.get("verdict"), "findings": body.get("findings", [])})
    Path(out_path).write_text(json.dumps({"scoring": m["scoring"], "scored": False, "results": results}, indent=2))
    return results
