"""The self-run tool under the real, frozen Claude Code binary, with no model: a stub of the Messages API on loopback plays
a fixed list of tool calls. It shows what only the binary can show: that --restricted with --mcp-config offers the tool and no
shell, that the guard sees its calls, and that the result comes back. No paid run: a sandbox without a network, a dummy key.
Run: FACTORY_LIVE_TEST=1 python3 tests/selfrun_stub_api.py <path of the frozen claude binary> [seconds one test sleeps]
"""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) > 1 and sys.argv[1] != "inside":
    tmp = tempfile.mkdtemp(prefix="sw-stub-", dir=os.environ.get("TMPDIR"))
    env = {"PATH": "/usr/bin:/bin", "HOME": f"{tmp}/home", "TMPDIR": tmp, "FACTORY_STATE": f"{tmp}/state", "FACTORY_DISK_FLOOR": "0",
           "FACTORY_PACK": "software", "LANG": "C.UTF-8", "FACTORY_LIVE_TEST": os.environ.get("FACTORY_LIVE_TEST", "")}
    os.makedirs(env["HOME"])
    p = subprocess.run(["bwrap", "--dev-bind", "/", "/", "--unshare-net", "--die-with-parent", sys.executable, __file__, "inside",
                        sys.argv[1], *sys.argv[2:3]], env=env)
    subprocess.run(["chmod", "-R", "u+w", tmp]); shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(p.returncode)

sys.path.insert(0, str(ROOT))
from factory.core import db, runner  # noqa: E402
from factory.packs.software import pack, selfrun  # noqa: E402

TEST = ("import sys, time, pathlib\nsys.path.insert(0, 'src')\ntime.sleep(%s)\nfrom calc import add\nok = add(2, 3) == 5\n"
        "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"REQ-001 WP-01 adds\">' + ('' if ok else '<failure message=\"wrong sum\"/>')"
        " + '</testcase></testsuite>')\nsys.exit(not ok)\n") % (sys.argv[3] if len(sys.argv) > 3 else 0)
MANIFEST = {"version": 1, "packages": [], "checks": [{"name": "compile", "run": ["python3", "-m", "compileall", "-q", "src"]}],
            "tests": [{"name": "unit", "run": ["python3", "tests/run.py", "{report}"]}]}
repo = db.STATE / "projects" / "p1"
for f, text in {"tests/run.py": TEST, "factory-build.json": json.dumps(MANIFEST), "docs/design.md": "# D\n"}.items():
    (repo / f).parent.mkdir(parents=True, exist_ok=True)
    (repo / f).write_text(text)
subprocess.run("git init -q && git config user.name t && git config user.email t@t && git add -A && git commit -qm i", shell=True, cwd=repo, check=True)
frozen_bin = db.STATE / "claude" / runner.CLAUDE_VERSION / "claude"
frozen_bin.parent.mkdir(parents=True)
frozen_bin.symlink_to(sys.argv[2])
con = db.connect()
(db.STATE / "secret.txt").write_text("owner-only-7f3a\n")
con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES('p1','software','l','P','3-build','exploratory',?,'project',0)", (str(repo),))
design = {"work_packages": [{"id": "WP-01", "scope": ["src/**"], "reqs": [], "depends": []}], "test_globs": ["tests/**"]}
con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','design','1-design',?,'runner',0)", (json.dumps(design),))
pack.freeze(con, {"id": "p1", "repo": str(repo)}, ["factory-build.json", "tests/run.py"], "manifest", None)
con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('p1','implement','3-build',?,?)", (json.dumps({"wp_index": 0, "round": 1}), time.time()))

T, WT = selfrun.TOOL_NAME, lambda f: str(next(runner.WT_ROOT.glob("r*")) / f)
RESULT = {"handoff": "h", "hips": [], "not_verified": [], "wp": "WP-01", "files": ["src/calc.py"], "done": True, "open": [], "design_conflicts": []}
TURNS = [lambda: ("Write", {"file_path": WT("src/calc.py"), "content": "def add(a, b):\n    return a - b\n"}), lambda: (T, {}),
         lambda: ("Bash", {"command": "touch " + str(db.STATE / "pwned")}), lambda: (T, {"steps": ["tests: unit; id"]}),
         lambda: (T, {"steps": [], "command": "id"}), lambda: ("Write", {"file_path": WT("tests/run.py"), "content": "x"}),
         lambda: ("Read", {"file_path": str(db.STATE / "secret.txt")}),
         lambda: ("Write", {"file_path": WT("src/calc.py"), "content": "def add(a, b):\n    return a + b\n"}), lambda: (T, {"steps": ["tests: unit"]}),
         lambda: ("StructuredOutput", RESULT)]
seen, sent = [], {}


class Api(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if "messages" not in self.path or "count_tokens" in self.path:
            self.send_response(404); self.end_headers(); return
        n = sum(m["role"] == "assistant" for m in body["messages"])
        block = {"type": "text", "text": "ok"}
        if body.get("tools"):
            seen.append(body)
            if n < len(TURNS):
                name, inp = TURNS[n]()
                sent[f"toolu_{n:02d}"] = name
                block = {"type": "tool_use", "id": f"toolu_{n:02d}", "name": name, "input": inp}
        start = dict(block, **({"input": {}} if block["type"] == "tool_use" else {"text": ""}))
        delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])} if "input" in block else {"type": "text_delta", "text": "ok"}
        use = {"input_tokens": 1, "output_tokens": 1}
        msg = {"id": f"msg_{n}", "type": "message", "role": "assistant", "model": body["model"], "content": [], "stop_reason": None, "stop_sequence": None, "usage": use}
        ev = [{"type": "message_start", "message": msg}, {"type": "content_block_start", "index": 0, "content_block": start},
              {"type": "content_block_delta", "index": 0, "delta": delta}, {"type": "content_block_stop", "index": 0},
              {"type": "message_delta", "delta": {"stop_reason": "tool_use" if "input" in block else "end_turn", "stop_sequence": None}, "usage": use},
              {"type": "message_stop"}]
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        self.wfile.write("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev).encode())


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(ANTHROPIC_BASE_URL=f"http://127.0.0.1:{srv.server_port}", ANTHROPIC_API_KEY="dummy", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
runner.ENV_ALLOW |= {"ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"}
rid = runner.work(con, pack, 1)[0]
r = con.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
print("outcome", r["outcome"], r["failure_class"], r["reason"])
print("tools offered:", sorted(t["name"] for t in seen[0]["tools"]) if seen else (runner.RUNS_ROOT / rid / "stderr.txt").read_text()[-2000:])
for m in (seen[-1]["messages"] if seen else []):
    for b in m["content"] if isinstance(m["content"], list) else []:
        if b["type"] == "tool_result":
            print(b["tool_use_id"], sent.get(b["tool_use_id"]), "error" if b.get("is_error") else "ok", json.dumps(b["content"])[:420])
print("calls", r["tool_calls"])
print("self_run events", [dict(json.loads(e["body"]), t=0) for e in con.execute("SELECT body FROM events WHERE kind='self_run'")])
print("left over:", [str(x) for x in (runner.RUNS_ROOT / rid).glob("work*")], "pwned:", (db.STATE / "pwned").exists())
results = [json.loads(e["body"])["result"] for e in con.execute("SELECT body FROM events WHERE kind='self_run' ORDER BY id")]
names = {t["name"] for t in seen[0]["tools"]} if seen else set()
good = (r["outcome"] == "passed" and results == ["fail", "pass"] and T in names and not names & {"Bash", "PowerShell", "WebFetch", "Agent", "Task"}
        and not (db.STATE / "pwned").exists() and "owner-only-7f3a" not in json.dumps(seen[-1]))
print("OK" if good else "NOT OK")
sys.exit(not good)
