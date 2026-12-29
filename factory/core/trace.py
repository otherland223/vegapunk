"""Trace one project: task -> run -> tooling -> cost -> tool calls -> files and commit
-> records and forecasts -> decisions and events."""
import json


def cost_summary(rows):
    """Total cost, with runs of unknown cost counted and bounded by their budgets."""
    known = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    unknown = [r for r in rows if r["cost_usd"] is None and r["ended"] is not None]
    budgets = [json.loads(r["tooling"] or "{}").get("max_budget_usd") for r in unknown]
    txt = f"{sum(known):.2f} USD at list price"
    if unknown:
        if all(b is not None for b in budgets):
            txt += f", plus {len(unknown)} runs with unknown cost (at most {sum(budgets):.2f} USD by their budgets)"
        else:
            txt += f", plus {len(unknown)} runs with unknown cost (no budget set, no upper bound)"
    return txt


def text(con, project):
    from .runner import RUNS_ROOT
    L = [f"# Trace: {project}"]
    allruns = []
    for t in con.execute("SELECT * FROM tasks WHERE project=? ORDER BY id", (project,)).fetchall():
        L.append(f"\ntask {t['id']} {t['type']} [{t['status']}] stage {t['stage']} created_by {t['created_by']} depends_on {t['depends_on']}")
        for r in con.execute("SELECT * FROM runs WHERE task=? ORDER BY started", (t["id"],)).fetchall():
            allruns.append(r)
            tool = json.loads(r["tooling"]) if r["tooling"] else {}
            cost = "unknown" if r["cost_usd"] is None else f"{r['cost_usd']:.3f}"
            legacy = " LEGACY (no result hash)" if not r["result_sha"] and r["ended"] else ""
            L.append(f"  run {r['id']} {r['role']}: {r['outcome']} {r['failure_class'] or ''} cost {cost} USD, "
                     f"turns {r['turns']}, model {r['model']}{legacy}")
            L.append(f"    tooling: claude {tool.get('claude_version', '?')} override={tool.get('version_override')}, "
                     f"tools {tool.get('tools_allowed')}, settings {tool.get('settings_sha')}, guard {tool.get('guard_sha')}, "
                     f"frozen {tool.get('frozen')}")
            L.append(f"    code {r['code_sha']}  prompt {r['prompt_sha']}  result {r['result_sha']}")
            L.append(f"    context records: {r['context_records']}")
            L.append(f"    tool calls: {r['tool_calls']}")
            can = RUNS_ROOT / r["id"] / "canary.log"
            if can.exists():
                for line in can.read_text().splitlines()[:60]:
                    try:
                        c = json.loads(line)
                    except Exception:
                        continue
                    L.append(f"      - {c.get('tool')}: {c.get('target', '')}")
            L.append(f"    files: {r['files_changed']}  base {r['base_sha']}  commit {r['commit_sha']}  merged {r['merged']}")
            for rec in con.execute("SELECT id, kind, writer FROM records WHERE run=?", (r["id"],)).fetchall():
                L.append(f"    -> record {rec['id']} {rec['kind']} (writer {rec['writer']})")
            for f in con.execute("SELECT id, statement, probability, resolver, deadline FROM forecasts WHERE run=?", (r["id"],)).fetchall():
                L.append(f"    -> forecast {f['id']} p={f['probability']}: {f['statement'][:100]} (resolver {f['resolver']}, by {f['deadline']})")
            for d in con.execute("SELECT * FROM decisions WHERE run=? OR task=?", (r["id"], t["id"])).fetchall():
                L.append(f"    -> decision {d['id']}: {d['verbatim'][:120]} (writer {d['writer']}, source {d['source']})")
            if r["reason"]:
                L.append(f"    reason: {r['reason']}")
    L.append("\n## Decisions for the project")
    for d in con.execute("SELECT * FROM decisions WHERE project=? OR project IS NULL ORDER BY id", (project,)).fetchall():
        L.append(f"decision {d['id']}: {d['verbatim'][:160]} (writer {d['writer']}, source {d['source']}, "
                 f"task {d['task']}, record {d['record']}, run {d['run']})")
    for v in con.execute("SELECT * FROM owner_verdicts WHERE project=? ORDER BY id", (project,)).fetchall():
        L.append(f"owner verdict {v['id']}: {v['stage']} {v['item']} {v['verdict']} reviewed={v['reviewed']}")
    L.append("\n## Events")
    for e in con.execute("SELECT * FROM events WHERE project=? ORDER BY id", (project,)).fetchall():
        L.append(f"event {e['id']} {e['kind']} {(e['body'] or '')[:160]}")
    L.append(f"\ntotal cost: {cost_summary(allruns)}")
    return "\n".join(L)
