"""Audit the ledger for rows that no run output supports, and for main and ledger out of step.

The runner and the operator (a human or a Claude session with a shell) can both
write the ledger. This finds what the operator wrote, and anything the runner
claims that its stored run output does not back.
"""
import json

from .runner import RUNS_ROOT, git, parse_output, sha_file


def run(con):
    out = []
    for r in con.execute("SELECT r.id, r.project, r.kind, r.body, r.run FROM records r WHERE r.writer='runner' AND r.kind='verdict'"):
        if not r["run"]:
            out.append(("forged?", f"verdict record {r['id']} ({r['project']}) has writer runner but no run"))
            continue
        u = con.execute("SELECT * FROM runs WHERE id=?", (r["run"],)).fetchone()
        res = RUNS_ROOT / r["run"] / "result.json"
        if not u or not res.exists():
            out.append(("forged?", f"verdict record {r['id']}: run {r['run']} or its result file is missing"))
            continue
        if u["result_sha"] and sha_file(res) != u["result_sha"]:
            out.append(("tampered", f"run {u['id']}: result.json does not match its stored hash"))
        try:
            file_v = ((parse_output(res.read_text())[0] or {}).get("structured_output") or {}).get("verdict")
        except Exception:
            file_v = None
        col_v = (json.loads(u["structured"] or "null") or {}).get("verdict")
        rec_v = json.loads(r["body"]).get("verdict")
        if not (file_v == col_v == rec_v):
            out.append(("mismatch", f"verdict record {r['id']}: file {file_v}, runs column {col_v}, record {rec_v}"))
    n = {}
    for r in con.execute("SELECT run, COUNT(*) c FROM records WHERE kind='verdict' AND run IS NOT NULL GROUP BY run HAVING c>1"):
        out.append(("duplicate", f"run {r['run']} has {r['c']} verdict records"))
    for u in con.execute("SELECT u.*, p.repo FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project WHERE u.merged=1 AND u.commit_sha IS NOT NULL"):
        if git(u["repo"], "merge-base", "--is-ancestor", u["commit_sha"], "HEAD", check=False).returncode != 0:
            out.append(("main", f"run {u['id']}: recorded commit {u['commit_sha'][:10]} is not on main"))
    for p in con.execute("SELECT * FROM projects").fetchall():
        created = con.execute("SELECT body FROM events WHERE project=? AND kind='project_created' ORDER BY id LIMIT 1", (p["id"],)).fetchone()
        stage = json.loads(created["body"]).get("stage") if created else None
        for e in con.execute("SELECT body FROM events WHERE project=? AND kind='advanced' ORDER BY id", (p["id"],)):
            stage = json.loads(e["body"]).get("to")
        if stage and stage != p["stage"]:
            out.append(("stage", f"project {p['id']} is at {p['stage']} but its events say {stage}: stage changed by hand"))
        known = {r[0] for r in con.execute("SELECT u.commit_sha FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND u.commit_sha IS NOT NULL", (p["id"],))}
        commits = git(p["repo"], "rev-list", "--first-parent", "HEAD", check=False).stdout.split()
        for c in commits[:-1]:   # the last one is the project's init commit
            if c not in known:
                msg = git(p["repo"], "log", "-1", "--format=%s", c, check=False).stdout.strip()
                rid = msg[4:] if msg.startswith("run ") else None
                u = con.execute("SELECT merged, commit_sha FROM runs WHERE id=?", (rid,)).fetchone() if rid else None
                if u and u["merged"] and not u["commit_sha"]:
                    out.append(("legacy-link", f"project {p['id']}: commit {c[:10]} belongs to merged run {rid}, which has no commit hash recorded"))
                else:
                    out.append(("commit", f"project {p['id']}: commit {c[:10]} ({msg[:60]}) on main is explained by no merged run"))
    for u in con.execute("SELECT id FROM runs WHERE ended IS NOT NULL AND result_sha IS NULL"):
        n["legacy runs without result hash"] = n.get("legacy runs without result hash", 0) + 1
    for w in ("operator:claude", "cli"):
        k = con.execute("SELECT COUNT(*) FROM records WHERE writer=?", (w,)).fetchone()[0]
        if k:
            n[f"records written by {w}"] = k
    for w, k in con.execute("SELECT writer, COUNT(*) FROM decisions GROUP BY writer"):
        n[f"decisions written by {w}"] = k
    k = con.execute("SELECT COUNT(*) FROM records WHERE writer IS NULL").fetchone()[0]
    if k:
        out.append(("unattributed", f"{k} records have no writer"))
    return out, n


def text(con):
    findings, counts = run(con)
    L = ["# Ledger audit", ""]
    L += [f"- {kind}: {msg}" for kind, msg in findings] or ["- no findings"]
    L += ["", "## Counts"] + [f"- {k}: {v}" for k, v in counts.items()]
    return "\n".join(L)
