"""Trace one project: step -> run -> tooling -> cost -> artifacts -> decisions."""
import json


def text(con, project):
    L = [f"# Trace: {project}"]
    tot = 0.0
    for t in con.execute("SELECT * FROM tasks WHERE project=? ORDER BY id", (project,)).fetchall():
        L.append(f"\ntask {t['id']} {t['type']} [{t['status']}] stage {t['stage']}")
        for r in con.execute("SELECT * FROM runs WHERE task=? ORDER BY started", (t["id"],)).fetchall():
            tot += r["cost_usd"] or 0
            cost = "unknown" if r["cost_usd"] is None else f"{r['cost_usd']:.3f}"
            tool = json.loads(r["tooling"]) if r["tooling"] else {}
            L.append(f"  run {r['id']} {r['role']}: {r['outcome']} {r['failure_class'] or ''} cost {cost} USD, "
                     f"turns {r['turns']}, model {r['model']}")
            L.append(f"    tooling: claude {tool.get('claude_version', '?')}, tools {tool.get('tools_allowed')}, settings {tool.get('settings_sha')}, "
                     f"guard {tool.get('guard_sha')}, code {r['code_sha']}, prompt {r['prompt_sha']}")
            L.append(f"    tool calls: {r['tool_calls']}  context records: {r['context_records']}")
            L.append(f"    files: {r['files_changed']}  commit: {r['commit_sha']}  base: {r['base_sha']}")
            for rec in con.execute("SELECT id, kind FROM records WHERE run=?", (r["id"],)).fetchall():
                L.append(f"    -> record {rec['id']} {rec['kind']}")
            if r["reason"]:
                L.append(f"    reason: {r['reason']}")
    for d in con.execute("SELECT * FROM decisions WHERE project=? OR project IS NULL ORDER BY id", (project,)).fetchall():
        L.append(f"\ndecision {d['id']}: {d['verbatim']} (scope {d['scope']}, writer {d['writer']}, source {d['source']}, task {d['task']}, record {d['record']}, run {d['run']})")
    for v in con.execute("SELECT * FROM owner_verdicts WHERE project=? ORDER BY id", (project,)).fetchall():
        L.append(f"owner verdict {v['id']}: {v['stage']} {v['item']} {v['verdict']} reviewed={v['reviewed']}")
    L.append(f"\ntotal cost {tot:.2f} USD at list price")
    return "\n".join(L)
