"""Send one summary trace per run to Langfuse (OTLP http/json).

The ledger stays the source of truth. This makes Langfuse's own cost,
session and trace views work: session = project, one trace per run, with
tokens and cost in the fields Langfuse reads, and the run's tooling,
artifacts and decisions as metadata.
"""
import hashlib
import json
import urllib.request

from .runner import otel_env


def _attr(k, v):
    if isinstance(v, bool):
        return {"key": k, "value": {"boolValue": v}}
    if isinstance(v, (int, float)):
        return {"key": k, "value": {"doubleValue": float(v)}}
    return {"key": k, "value": {"stringValue": v if isinstance(v, str) else json.dumps(v)}}


def span_for(con, run_id):
    r = con.execute("SELECT u.*, t.project, t.type, t.stage FROM runs u JOIN tasks t ON t.id=u.task WHERE u.id=?", (run_id,)).fetchone()
    p = con.execute("SELECT * FROM projects WHERE id=?", (r["project"],)).fetchone()
    usage = json.loads(r["tokens"] or "{}")
    recs = [{"id": x["id"], "kind": x["kind"]} for x in con.execute("SELECT id, kind FROM records WHERE run=?", (run_id,))]
    decs = [x["id"] for x in con.execute("SELECT id FROM decisions WHERE project=? OR project IS NULL", (r["project"],))]
    trace_id = hashlib.sha256(run_id.encode()).hexdigest()[:32]
    span_id = hashlib.sha256((run_id + "/s").encode()).hexdigest()[:16]
    name = f"{r['project']}/{r['type']}"
    meta = {"project": r["project"], "lab": p["lab"] or "", "stage": r["stage"], "task": r["task"], "task_type": r["type"],
            "role": r["role"], "run": run_id, "outcome": r["outcome"] or "running", "failure_class": r["failure_class"] or "",
            "reason": r["reason"] or "", "turns": r["turns"] or 0, "commit": r["commit_sha"] or "", "base": r["base_sha"] or "",
            "files": json.loads(r["files_changed"] or "[]"), "records": recs, "context_records": json.loads(r["context_records"] or "[]"),
            "decisions": decs, "code_sha": r["code_sha"] or "", "prompt_sha": r["prompt_sha"] or "",
            "tooling": json.loads(r["tooling"] or "{}"), "tool_calls": json.loads(r["tool_calls"] or "{}"),
            "est_cost_usd": r["est_cost_usd"] or 0}
    attrs = [_attr("langfuse.session.id", r["project"]), _attr("langfuse.trace.name", name),
             _attr("langfuse.observation.type", "generation"),
             _attr("langfuse.observation.model.name", (r["model"] or "").split(",")[0]),
             _attr("langfuse.observation.usage_details", {
                 "input": usage.get("input_tokens", 0), "output": usage.get("output_tokens", 0),
                 "cache_read_input_tokens": usage.get("cache_read_input_tokens", 0),
                 "cache_creation_input_tokens": usage.get("cache_creation_input_tokens", 0)}),
             *([_attr("langfuse.observation.cost_details", {"total": r["cost_usd"]})] if r["cost_usd"] is not None else
               [_attr("langfuse.observation.metadata.cost", "unknown")]),
             _attr("langfuse.observation.level", "ERROR" if r["outcome"] == "failed" else "DEFAULT")]
    if r["reason"]:
        attrs.append(_attr("langfuse.observation.status_message", r["reason"]))
    for k, v in meta.items():
        attrs.append(_attr(f"langfuse.trace.metadata.{k}", v))
        attrs.append(_attr(f"factory.{k}", v))
    start = int((r["started"] or 0) * 1e9)
    end = int((r["ended"] or r["started"] or 0) * 1e9)
    return {"resourceSpans": [{"resource": {"attributes": [_attr("service.name", "factory-runner")]},
            "scopeSpans": [{"scope": {"name": "factory.runner"}, "spans": [{
                "traceId": trace_id, "spanId": span_id, "name": name, "kind": 1,
                "startTimeUnixNano": str(start), "endTimeUnixNano": str(end), "attributes": attrs,
                "status": {"code": 2 if r["outcome"] == "failed" else 0 if r["outcome"] == "paused" else 1}}]}]}]}


def push(con, run_id):
    env = otel_env()
    url = env.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    if not url:
        return "no endpoint"
    headers = {"Content-Type": "application/json"}
    for part in env.get("OTEL_EXPORTER_OTLP_TRACES_HEADERS", "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            headers[k.strip()] = v.strip()
    req = urllib.request.Request(url, data=json.dumps(span_for(con, run_id)).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except Exception as e:
        return f"error {e}"
