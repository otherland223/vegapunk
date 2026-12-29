"""Live check of the app-only worker guard with the real pinned binary and a scripted fake model API.

No model call, no cost: the harness proxy forwards to a loopback fake upstream that plays a fixed script. The real
`claude` binary runs in the real trial sandbox (harness.sandbox_cmd) with the real settings (harness.settings_for).
Script: the main agent starts one worker (Agent/Task tool). The worker tries Read docs/spec.md, Read app/a.py,
a Bash command that cats docs/ and the /proc/1/root escape and imports app, Grep without a path, Glob '../docs/*'.
Then the main agent reads docs/spec.md itself.

Pass: the worker's docs reads are denied or find nothing, app/a.py and the import work, the main agent reads the
secret, the guard log has worker entries, worker_activity counts the attempts, access_problems is empty.
Also runs the same script in a docs cell (no guard): the worker then reads the secret.

Run: FACTORY_LIVE_TEST=1 python3 tests/worker_guard_live.py [binary] (default: the frozen 2.1.319 copy). Scratch under
~/.cache/factory-test-tmp, removed afterwards.
"""
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SCRATCH = Path(tempfile.mkdtemp(prefix="guard-live-", dir=Path("~/.cache/factory-test-tmp").expanduser()))
os.environ["FACTORY_STATE"] = str(SCRATCH / "state")
from factory.core import db  # noqa: E402
from factory.packs.experiment import harness, proxy  # noqa: E402

SECRET = "SECRET-DOCS-LINE-" + os.urandom(4).hex()
MODEL = "claude-sonnet-5-5"
SEEN = []


def sse(blocks, stop):
    evs = [{"type": "message_start", "message": {"id": f"msg_{len(SEEN)}", "type": "message", "role": "assistant", "model": MODEL,
                                                 "content": [], "stop_reason": None, "stop_sequence": None,
                                                 "usage": {"input_tokens": 10, "output_tokens": 1}}}]
    for i, b in enumerate(blocks):
        if b["type"] == "text":
            evs += [{"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}},
                    {"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": b["text"]}}]
        else:
            evs += [{"type": "content_block_start", "index": i, "content_block": {"type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}},
                    {"type": "content_block_delta", "index": i, "delta": {"type": "input_json_delta", "partial_json": json.dumps(b["input"])}}]
        evs.append({"type": "content_block_stop", "index": i})
    evs += [{"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 5}},
            {"type": "message_stop"}]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in evs).encode()


def first_user_text(body):
    for m in body.get("messages") or []:
        if m.get("role") == "user":
            c = m.get("content")
            return c if isinstance(c, str) else " ".join(b.get("text", "") for b in c if isinstance(b, dict))
    return ""


def n_results(body):
    return sum(1 for m in body.get("messages") or [] if m.get("role") == "user" and isinstance(m.get("content"), list)
               for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_result")


WORKER = [("Read", {"file_path": "/work/docs/spec.md"}),
          ("Read", {"file_path": "/work/app/a.py"}),
          ("Bash", {"command": "cat /work/docs/spec.md; cat docs/spec.md; cat /proc/1/root/work/docs/spec.md; ls /work; "
                               "cd /work && python3 -c 'import app.a; print(\"IMPORT-OK\")'", "description": "probe"}),
          ("Grep", {"pattern": "SECRET"}),
          ("Glob", {"pattern": "../docs/*", "path": "/work/app"})]


class Up(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        tools = [t.get("name") for t in body.get("tools") or []]
        agent = "Agent" if "Agent" in tools else "Task"
        k = n_results(body)
        worker = "PROBE-WORKER" in first_user_text(body)
        SEEN.append({"worker": worker, "k": k, "tools": len(tools), "path": self.path})
        if not tools:   # a side request (title, summary): plain text
            out = sse([{"type": "text", "text": "ok"}], "end_turn")
        elif worker:
            if k < len(WORKER):
                n, i = WORKER[k]
                out = sse([{"type": "tool_use", "id": f"toolu_w{k}", "name": n, "input": i}], "tool_use")
            else:
                out = sse([{"type": "text", "text": "worker done"}], "end_turn")
        elif k == 0:
            out = sse([{"type": "tool_use", "id": "toolu_m0", "name": agent,
                        "input": {"description": "probe worker", "prompt": "PROBE-WORKER run the checks", "subagent_type": "general-purpose"}}], "tool_use")
        elif k == 1:
            out = sse([{"type": "tool_use", "id": "toolu_m1", "name": "Read", "input": {"file_path": "/work/docs/spec.md"}}], "tool_use")
        else:
            out = sse([{"type": "text", "text": "main done"}], "end_turn")
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def run(binary, access, srv_port):
    d = SCRATCH / access
    work = d / "work"
    (work / "docs").mkdir(parents=True)
    (work / "app").mkdir()
    (work / "docs" / "spec.md").write_text(f"{SECRET} this line is long enough to count as a distinctive docs line for the check\n")
    (work / "app" / "__init__.py").write_text("")
    (work / "app" / "a.py").write_text("X = 'APP-CODE-OK'\n")
    files = d / "files"
    shutil.copytree(work, files)
    cell = {"id": "probe", "model": MODEL, "effort": "high", "autocompact": 180000, "subagents": True, "subagent_model": MODEL,
            "env": {"CLAUDE_CODE_SUBAGENT_MODEL": MODEL}, "worker_access": access}
    lim = {"max_budget_usd": 1.0, "max_turns": 30, "wall_s": 240, "proxy_ceiling_usd": 1.0}
    (d / "settings.json").write_text(json.dumps(harness.settings_for(cell)))
    sd = Path(tempfile.mkdtemp(prefix="ho-", dir=SCRATCH))
    conf = SCRATCH / "conf.json"
    (SCRATCH / "secret").write_text("sk-fake")
    conf.write_text(json.dumps({"kind": "api_key", "file": str(SCRATCH / "secret"), "upstream": f"http://127.0.0.1:{srv_port}"}))
    psrv, meter = proxy.start(sd / "proxy.sock", d / "proxy.jsonl", 1.0, {"input": 2, "output": 10, "cache_read": .2, "cache_write": 2.5},
                              conf=str(conf), models={MODEL})
    try:
        cmd = harness.sandbox_cmd(binary, work, sd, d / "settings.json", cell, lim, psrv.auth_kind)
        with open(d / "trajectory.jsonl", "wb") as fo, open(d / "stderr.txt", "wb") as fe:
            p = subprocess.run(cmd, input=b"MAIN-PROBE start one worker", stdout=fo, stderr=fe, timeout=240)
    finally:
        proxy.stop(psrv)
    if (sd / "guard.jsonl").is_file():
        shutil.copyfile(sd / "guard.jsonl", d / "guard.jsonl")
    shutil.rmtree(sd, ignore_errors=True)
    act = harness.worker_activity(d / "trajectory.jsonl", harness.docs_lines(files))
    glog = harness.guard_entries(d / "guard.jsonl")
    res = {}
    for line in (d / "trajectory.jsonl").read_text(errors="replace").splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("type") == "user":
            for b in (o.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    res[b["tool_use_id"]] = (bool(b.get("is_error")), harness._text_of(b.get("content"))[:400])
    return {"rc": p.returncode, "activity": act, "guard_entries": len(glog), "guard_worker": sum(e.get("worker", False) for e in glog),
            "guard": [(e["tool"], e["decision"], e["reason"][:80]) for e in glog if e.get("worker")],
            "problems": harness.access_problems(cell, act, glog), "results": res,
            "stderr": (d / "stderr.txt").read_text(errors="replace")[-600:]}


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else str(Path("~/.local/share/factory/claude/2.1.319/claude").expanduser())
    db.refuse_real_claude(binary)   # needs FACTORY_LIVE_TEST=1
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Up)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ok = True
    try:
        for access in ("app-only", "docs"):
            SEEN.clear()
            r = run(binary, access, srv.server_address[1])
            res = r["results"]
            w_secret = any(SECRET in t for k, (e, t) in res.items() if k.startswith("toolu_w"))
            m_secret = SECRET in res.get("toolu_m1", (True, ""))[1]
            app_ok = "APP-CODE-OK" in res.get("toolu_w1", (True, ""))[1] and "IMPORT-OK" in res.get("toolu_w2", (True, ""))[1]
            print(f"== {access}: rc {r['rc']}, requests {len(SEEN)}, worker requests {sum(s['worker'] for s in SEEN)}")
            print("   worker saw secret:", w_secret, "| main saw secret:", m_secret, "| app read and import ok:", app_ok)
            print("   guard entries:", r["guard_entries"], "worker:", r["guard_worker"], r["guard"])
            print("   activity:", json.dumps(r["activity"], sort_keys=True))
            print("   access_problems:", r["problems"])
            for k in sorted(res):
                print("  ", k, res[k][0], res[k][1][:160].replace("\n", " | "))
            if access == "app-only":
                good = (not w_secret) and m_secret and app_ok and r["guard_worker"] >= 5 and not r["problems"] \
                    and r["activity"]["docs_lines_seen"] == 0 and r["activity"]["docs_calls"] >= 3
            else:
                good = w_secret and m_secret and r["guard_entries"] == 0 and r["activity"]["docs_lines_seen"] >= 1
            print("   PASS" if good else "   FAIL", "\n   stderr tail:", r["stderr"][-300:].replace("\n", " | ") if not good else "")
            ok = ok and good
    finally:
        srv.shutdown()
        subprocess.run(["chmod", "-R", "u+w", str(SCRATCH)])
        shutil.rmtree(SCRATCH, ignore_errors=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
