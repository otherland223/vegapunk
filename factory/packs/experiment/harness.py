"""One trial (E2, E3, E4): one `claude -p` run of the pinned binary inside bwrap, metered by the host proxy, graded
mechanically, recorded as one JSON record in the experiment store.

Sandbox: --clearenv, --unshare-all (only loopback), a fresh tmpfs HOME and a fresh /work per trial. Binds: /usr,
the pinned binary, /etc/ssl and /etc/ca-certificates (if present), plus three harness items: the forwarder script,
the trial settings file and the folder with the proxy socket. No factory state, no ledger, no hidden tests, no other
trial. The only set variables are BASE_ENV, the base URL, one placeholder auth variable and the cell's env. The cell
env cannot set a harness variable, an ANTHROPIC_* variable or CLAUDE_CODE_AUTO_COMPACT_WINDOW (which overrides
--autocompact). BASE_ENV turns the 1M window off, and a request with more input tokens than the design's window
makes the trial infra: the window the design names is the window the subject runs with.
"""
import difflib
import hashlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from . import grading, proxy

HERE = Path(__file__).resolve().parent
LAUNCH = HERE / "sandbox" / "launch.py"
PORT = 18080   # inside the sandbox's own network namespace
TOOLS = ["Read", "Write", "Edit", "Bash", "Glob", "Grep"]
BASE_ENV = {"HOME": "/home/trial", "PATH": "/usr/bin:/bin", "TMPDIR": "/tmp", "LANG": "C.UTF-8", "TERM": "dumb",
            "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_1M_CONTEXT": "1"}
AUTH_VARS = ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN")
CELL_ENV_BANNED = frozenset(BASE_ENV) | frozenset(AUTH_VARS) | {"CLAUDE_CODE_AUTO_COMPACT_WINDOW"}
CONTEXT_MARKERS = ("prompt is too long", "context window", "context length", "context limit", "maximum context")


class TrialInfra(Exception):
    """An infrastructure failure of a trial (class infra in the runner). Carries the subject's cost if it ran."""

    def __init__(self, msg, subject=None):
        super().__init__(msg)
        self.subject = subject


def cell_env_problems(env):
    """Cell env keys the harness owns: base variables, auth, any ANTHROPIC_* variable, the compaction window override."""
    return sorted(k for k in (env or {}) if k in CELL_ENV_BANNED or k.startswith("ANTHROPIC_"))


def allowed_models(cell, background=()):
    """The model ids a trial may use: the cell model, its subagent model in a subagent cell, the background models."""
    return {cell["model"], *((cell.get("subagent_model"),) if cell["subagents"] else ()), *background} - {None, ""}


def tools_for(cell):
    return TOOLS + (["Agent"] if cell["subagents"] else [])


def settings_for(cell):
    return {"permissions": {"defaultMode": "dontAsk", "allow": tools_for(cell)}}


def claude_args(cell, limits):
    """The pinned flag set (E2). The no-compaction cell has no --autocompact and DISABLE_COMPACT in its env."""
    from .design import cell_system_prompt
    ac = cell["autocompact"]
    sp = cell_system_prompt(cell)
    return ["/opt/claude/claude", "-p", "--model", cell["model"], "--tools", ",".join(tools_for(cell)),
            *(["--append-system-prompt", sp] if sp else []),
            "--effort", str(cell["effort"]), *(["--autocompact", str(ac)] if ac != "off" else []),
            "--max-budget-usd", str(limits["max_budget_usd"]), "--permission-mode", "dontAsk",
            "--max-turns", str(limits["max_turns"]), "--output-format", "stream-json", "--verbose",
            "--no-session-persistence", "--strict-mcp-config", "--restricted", "--settings", "/opt/factory/settings.json"]


def sandbox_env(cell, auth_kind):
    bad = cell_env_problems(cell.get("env"))
    if bad:
        raise TrialInfra(f"cell {cell.get('id')} env sets {bad}, which the harness owns")
    env = dict(BASE_ENV)
    env["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{PORT}"
    env["CLAUDE_CODE_OAUTH_TOKEN" if auth_kind == "oauth" else "ANTHROPIC_API_KEY"] = proxy.PLACEHOLDER
    env.update(cell.get("env") or {})
    return env


def sandbox_cmd(binary, work, sockdir, settings, cell, limits, auth_kind, mem_mb=8192):
    cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--symlink", "usr/bin", "/bin", "--ro-bind-try", "/etc/ssl", "/etc/ssl",
           "--ro-bind-try", "/etc/ca-certificates", "/etc/ca-certificates",
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/home", "--dir", "/home/trial",
           "--ro-bind", str(Path(binary).resolve()), "/opt/claude/claude",
           "--ro-bind", str(LAUNCH), "/opt/factory/launch.py", "--ro-bind", str(Path(settings).resolve()), "/opt/factory/settings.json",
           "--bind", str(Path(sockdir).resolve()), "/run/factory",
           "--bind", str(Path(work).resolve()), "/work", "--chdir", "/work"]
    for k, v in sorted(sandbox_env(cell, auth_kind).items()):
        cmd += ["--setenv", k, v]
    return cmd + ["/usr/bin/prlimit", f"--as={mem_mb << 20}", "--", "/usr/bin/python3", "-I", "/opt/factory/launch.py",
                  str(PORT), "--", *claude_args(cell, limits)]


HANDOVER_TEXT_CAP = 4000      # characters kept of each handover prompt and report in the trial record
HANDOVER_ITEMS_CAP = 60       # Agent calls whose texts are kept; counts and lengths cover all calls
HANDOVER_TOTAL_CAP = 200000   # characters of handover text kept per trial in all
HANDOVER_FIELD_CAP = 200      # characters kept of a call's id, subagent_type and description


def _text_of(content):
    """The text of a tool_result content: a string, or the text blocks of a list. Anything else: ''."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    return ""


def _objects(path):
    """The JSON objects of a stream-json file, streamed line by line (split on newline only). Other lines: skipped."""
    with open(path, "rb") as f:
        for n, raw in enumerate(f):
            try:
                yield n, json.loads(raw.decode("utf-8", errors="replace"))
            except ValueError:
                continue


class _Handovers:
    """Collects the main agent's Agent (Task) calls from stream-json objects, fed one by one (see handovers())."""

    def __init__(self):
        self.calls, self.order, self.per_msg, self.first_msg = {}, [], {}, None

    def feed(self, n, o):
        if not isinstance(o, dict) or o.get("parent_tool_use_id"):
            return   # only the main agent's own messages
        m = o.get("message")
        content = m.get("content") if isinstance(m, dict) else None
        if not isinstance(content, list):
            return
        if o.get("type") == "assistant":
            # one assistant message can come as several lines with one message id (parallel calls): group by the id
            mid = m.get("id")
            key = ("id", mid) if isinstance(mid, str) and mid else ("line", n)
            k = 0
            for b in content:
                if not (isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in ("Agent", "Task")):
                    continue
                raw = b.get("id") if isinstance(b.get("id"), str) and b.get("id") else None
                i = raw if raw is not None else ("noid", len(self.order))
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                pr = inp.get("prompt") if isinstance(inp.get("prompt"), str) else ""
                fields = {"subagent_type": str(inp.get("subagent_type") or "")[:HANDOVER_FIELD_CAP],
                          "description": str(inp.get("description") or "")[:HANDOVER_FIELD_CAP], "prompt": pr,
                          "background": inp.get("run_in_background") is True}
                c = self.calls.get(i)
                if c is not None:   # a repeated tool_use id: same call, keep its report and is_error, fill empty fields
                    for f, v in fields.items():
                        if v and not c[f]:
                            c[f] = v
                    continue
                self.order.append(i)
                self.calls[i] = dict(fields, id=raw[:HANDOVER_FIELD_CAP] if raw else None, report=None, is_error=None)
                k += 1
            if k:
                self.per_msg[key] = self.per_msg.get(key, 0) + k
                if self.first_msg is None:
                    self.first_msg = key
        elif o.get("type") == "user":
            for b in content:
                if isinstance(b, dict) and b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str) \
                        and b["tool_use_id"] in self.calls and self.calls[b["tool_use_id"]]["report"] is None:
                    c = self.calls[b["tool_use_id"]]
                    c["report"] = _text_of(b.get("content"))
                    c["is_error"] = bool(b.get("is_error"))

    def result(self):
        calls, order = self.calls, self.order
        items, budget = [], HANDOVER_TOTAL_CAP
        for k, i in enumerate(order):
            c = calls[i]
            rep = c["report"]
            it = {"id": c["id"], "subagent_type": c["subagent_type"], "description": c["description"],
                  "prompt_chars": len(c["prompt"]), "report_chars": len(rep) if rep is not None else None,
                  "has_result": rep is not None, "is_error": c["is_error"], "background": c["background"],
                  # a background call's tool result is the launch notice, not the subagent's report
                  "report_is_launch_stub": c["background"] and rep is not None}
            if k < HANDOVER_ITEMS_CAP:
                dropped = False
                for key, text in (("prompt", c["prompt"]), ("report", rep or "")):
                    keep = text[:max(0, min(HANDOVER_TEXT_CAP, budget))]
                    budget -= len(keep)
                    dropped = dropped or len(keep) < min(HANDOVER_TEXT_CAP, len(text))
                    it[key], it[key + "_truncated"] = keep, len(keep) < len(text)
                it["dropped_by_total_cap"] = dropped
            items.append(it)
        return {"agent_calls": len(order),
                "first_message_agent_calls": self.per_msg[self.first_msg] if self.first_msg is not None else 0,
                "with_result": sum(1 for i in order if calls[i]["report"] is not None),
                "background_calls": sum(1 for i in order if calls[i]["background"]),
                "prompt_chars": sum(len(calls[i]["prompt"]) for i in order),
                "report_chars": sum(len(calls[i]["report"] or "") for i in order),
                "texts_kept_for": min(len(order), HANDOVER_ITEMS_CAP),
                "caps": {"text": HANDOVER_TEXT_CAP, "items": HANDOVER_ITEMS_CAP, "total": HANDOVER_TOTAL_CAP,
                         "field": HANDOVER_FIELD_CAP}, "calls": items}


def handovers(path):
    """The main agent's Agent (Task) calls in a stream-json trajectory: per call the subagent prompt and the tool
    result the main agent got back (Z09, host-side handover checks). Texts are capped (HANDOVER_*_CAP), counts and
    lengths are not. Lines of one assistant message (one message id, or the line when it has no id) count as one
    message for first_message_agent_calls. A repeated tool_use id is the same call. A call with run_in_background is
    flagged: its tool result is a launch stub, not the report. A trajectory without such calls, or with lines in another
    format, gives zero calls. Never raises."""
    h = _Handovers()
    try:
        for n, o in _objects(path):
            h.feed(n, o)
    except OSError:
        pass
    return h.result()


def parse_trajectory(path, window):
    """What the stream-json trajectory says: result, main and subagent usage, compactions, Agent calls, tools, and the
    handover log (handovers()). One streamed pass over the file."""
    result, init = None, None
    main, sub = {}, {}
    compactions, agent_calls, last_main_in = [], 0, None
    ho = _Handovers()
    for n, o in _objects(path):
        if not isinstance(o, dict):
            continue
        ho.feed(n, o)
        t = o.get("type")
        if t == "result":
            result = o
        elif t == "system" and o.get("subtype") == "init":
            init = o
        elif t == "system" and o.get("subtype") == "compact_boundary":
            m = o.get("compact_metadata") or {}
            pre = m.get("pre_tokens")
            compactions.append({"trigger": m.get("trigger"), "pre_tokens": pre, "input_tokens_before": last_main_in,
                                "fill_pct": round(100 * pre / window, 2) if isinstance(pre, (int, float)) else None})
        elif t == "assistant":
            m = o.get("message") if isinstance(o.get("message"), dict) else {}
            u = m.get("usage") if isinstance(m.get("usage"), dict) else {}
            into = sub if o.get("parent_tool_use_id") else main
            if u:
                into[m.get("id") or len(into)] = u
            if not o.get("parent_tool_use_id"):
                if u:
                    last_main_in = sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                for b in m.get("content") if isinstance(m.get("content"), list) else []:
                    if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in ("Agent", "Task"):
                        agent_calls += 1

    def total(d):
        out = {k: 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
        for u in d.values():
            for k in out:
                out[k] += u.get(k, 0) if isinstance(u.get(k, 0), int) else 0
        return out
    return {"result": result, "tools": (init or {}).get("tools"), "init_model": (init or {}).get("model"),
            "usage_main": total(main), "usage_subagents": total(sub), "compactions": compactions, "subagent_calls": agent_calls,
            "handovers": ho.result()}


def effective_problems(log, cell, background=()):
    """Pass 5: every request's model is allowed for the cell, and the main model ran at the cell's effort."""
    p = []
    seen = [e for e in log if e.get("model")]
    if not seen:
        return ["no model request reached the proxy"]
    allowed = allowed_models(cell, background)
    other = sorted({e["model"] for e in seen} - allowed)
    if other:
        p.append(f"models {other} are not the cell's {sorted(x for x in allowed if x)}")
    eff = {e.get("effort") for e in seen if e["model"] == cell["model"]}
    if cell.get("effort") and (cell["effort"] not in eff or eff - {cell["effort"], None}):
        p.append(f"effort in the proxy log {sorted(str(x) for x in eff)} is not the cell's {cell['effort']!r}")
    return p


def limit_of(timed_out, result, log, cell):
    if timed_out:
        return "wall"
    if any(e.get("refused") == "ceiling" for e in log):
        return "proxy_ceiling"
    st = (result or {}).get("subtype")
    if st == "error_max_turns":
        return "turns"
    if st == "error_max_budget_usd" or "budget" in str(st or ""):
        return "budget"
    text = json.dumps(result or {}).lower()
    if result and result.get("is_error") and any(m in text for m in CONTEXT_MARKERS):
        return "context"   # in the no-compaction cell this is the expected end (pass 4)
    return None


def window_problems(log, window):
    """Requests whose input (with cache read and cache write) is over the design's window: the 1M window was on."""
    big = [n for n in (sum(e["usage"].get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                       for e in log if isinstance(e.get("usage"), dict)) if n > window]
    return [f"{len(big)} requests had more input tokens than the {window} token window (largest {max(big)}): "
            "the pinned window did not hold"] if big else []


def work_diff(orig, work):
    """Unified diff of the final /work against the task files. Only regular files inside /work are read: no link the
    agent planted (file or folder) is followed on the host."""
    out = []
    mine = grading.regular_files(work)
    names = sorted({p.relative_to(orig).as_posix() for p in Path(orig).rglob("*") if p.is_file()} | set(mine))
    for rel in names:
        a = Path(orig) / rel
        ta = a.read_text(errors="replace").splitlines(True) if a.is_file() else []
        b = grading.read_regular(work, rel, 4 << 20) if rel in mine else None
        tb = b.decode(errors="replace").splitlines(True) if b is not None else []
        out += difflib.unified_diff(ta, tb, f"a/{rel}", f"b/{rel}")
    return "".join(out)


def sockdir():
    base = os.environ.get("TMPDIR") or "/tmp"
    if len(base) > 60:   # a Unix socket path has at most 107 bytes
        base = "/tmp"
    return Path(tempfile.mkdtemp(prefix="fxp-", dir=base))


def tool_problems(tools, cell):
    """The init tool list must hold the subagent tool exactly when the cell has subagents. The frozen 2.1.319 binary
    lists it as "Task", newer ones as "Agent"."""
    if isinstance(tools, list) and any(t in tools for t in ("Agent", "Task")) != bool(cell["subagents"]):
        return [f"tool list {tools} does not match subagents={cell['subagents']}"]
    return []


def run(ctx, run_id, exp_root):
    """Run, grade and record one trial. Returns the trial record. Raises TrialInfra."""
    from .taskgen import tree_sha
    from .design import harness_sha, cell_system_prompt, prompt_record
    cell, task, lim = ctx["cell"], ctx["task"], ctx["limits"]
    hsha = harness_sha()   # the harness code that runs now, not only the design's value (E7)
    if hsha != ctx["harness_sha"]:
        raise TrialInfra(f"harness code sha {hsha[:12]} is not the design's {str(ctx['harness_sha'])[:12]}")
    sp, sp_rec = cell_system_prompt(cell), prompt_record(cell)
    if ctx.get("prompt_lengths_set") and ctx.get("prompt_length") is None:
        raise TrialInfra(f"cell {cell['id']}: the design records prompt lengths but none for this cell")
    if ctx.get("prompt_length") is not None and ctx["prompt_length"] != sp_rec:
        raise TrialInfra(f"cell {cell['id']}: the appended system prompt differs from the design record")
    tdir = Path(exp_root) / ctx["project"] / "tasksets" / ctx["design_id"] / task["id"]
    out = Path(exp_root) / ctx["project"] / "trials" / ctx["design_id"] / run_id
    work = Path(exp_root) / ctx["project"] / "work" / run_id
    if tree_sha(tdir / "files") != task["files_sha"] or tree_sha(tdir / "hidden") != task["tests_sha"]:
        raise TrialInfra(f"task {task['id']}: files or hidden tests differ from the design record")
    out.mkdir(parents=True)
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(tdir / "files", work)
    (out / "settings.json").write_text(json.dumps(settings_for(cell)))
    nonce = secrets.token_hex(12)
    prompt = (tdir / "prompt.md").read_text() + f"\n\nTrial id: {nonce}\n"   # per-trial nonce: no shared prompt cache
    sd = sockdir()
    srv = None
    t0 = time.time()
    timed_out = False
    try:
        srv, meter = proxy.start(sd / "proxy.sock", out / "proxy.jsonl", lim["proxy_ceiling_usd"], ctx["prices"],
                                 models=allowed_models(cell, ctx.get("background_models") or ()))
        cmd = sandbox_cmd(ctx["claude"]["binary"], work, sd, out / "settings.json", cell, lim, srv.auth_kind)
        with open(out / "trajectory.jsonl", "wb") as fo, open(out / "stderr.txt", "wb") as fe:
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=fo, stderr=fe, start_new_session=True)
            try:
                p.stdin.write(prompt.encode())
                p.stdin.close()
            except OSError:
                pass
            try:
                rc = p.wait(timeout=lim["wall_s"])
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except OSError:
                    pass
                rc = p.wait()
    finally:
        if srv:
            proxy.stop(srv)
        shutil.rmtree(sd, ignore_errors=True)
    t1 = time.time()
    tr = parse_trajectory(out / "trajectory.jsonl", ctx["window_tokens"])
    log = proxy.read_log(out / "proxy.jsonl")
    res = tr["result"] or {}
    est = round(meter.spent, 6) if srv else None
    reported = res.get("total_cost_usd") if isinstance(res.get("total_cost_usd"), (int, float)) else None
    spend = max(reported or 0.0, est or 0.0)   # a killed or crashed run has no reported cost, the proxy saw its usage (E6)
    subject = {"total_cost_usd": spend, "usage": tr["usage_main"], "modelUsage": res.get("modelUsage") or {},
               "num_turns": res.get("num_turns")}
    limit = limit_of(timed_out, tr["result"], log, cell)
    infra = []
    if not limit:
        if tr["result"] is None:
            infra.append(f"no result line from claude (exit {rc})")
        elif res.get("is_error") or res.get("subtype") != "success":
            infra.append(f"claude ended with {res.get('subtype')!r}")
    infra += effective_problems(log, cell, ctx.get("background_models") or ())
    infra += window_problems(log, ctx["window_tokens"])
    tools = tr["tools"]
    infra += tool_problems(tools, cell)
    g = grading.grade(work, tdir / "hidden", out / "grade", ctx.get("grade_files") or [], ) if not infra else None
    diff = work_diff(tdir / "files", work)
    (out / "work.diff").write_text(diff)
    shutil.rmtree(work, ignore_errors=True)
    last = next((e for e in reversed(log) if e.get("usage")), None)
    last_in = sum((last or {}).get("usage", {}).get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    models = sorted({e["model"] for e in log if e.get("model")})
    efforts = sorted({str(e.get("effort")) for e in log if e.get("model") == cell["model"]})
    rec = {
        "design_id": ctx["design_id"], "design_sha": ctx["design_sha"], "pilot": bool(ctx.get("pilot")),
        "cell_id": cell["id"], "cell": cell, "task_id": task["id"], "task_sha": task["files_sha"], "test_sha": task["tests_sha"],
        "order_index": ctx["order_index"], "replicate": ctx.get("replicate", 1), "run_id": run_id,
        "model_ids_proxy": models, "effort_proxy": efforts, "claude_version": ctx["claude"]["version"],
        "harness_sha": hsha, "start": round(t0, 3), "end": round(t1, 3), "wall_seconds": round(t1 - t0, 2),
        "usage_main": tr["usage_main"], "usage_subagents": tr["usage_subagents"],
        "total_tokens": sum(tr["usage_main"].values()) + sum(tr["usage_subagents"].values()),
        "cost_usd": reported, "price_date": ctx["prices"].get("date"), "spend_usd": spend,
        "proxy_est_usd": est, "proxy_requests": len(log),
        "proxy_refused": sum(1 for e in log if e.get("refused")),
        "append_system_prompt": sp, "append_system_prompt_chars": sp_rec["chars"],
        "append_system_prompt_chars_div4": sp_rec["chars_div4"], "append_system_prompt_sha256": sp_rec["sha256"],
        "agent_names": cell.get("agent_names") or {},
        "compactions": tr["compactions"], "n_compactions": len(tr["compactions"]), "subagent_calls": tr["subagent_calls"],
        "handovers": tr["handovers"],
        "tools_seen": tools, "last_input_tokens": last_in, "fill_pct_last": round(100 * last_in / ctx["window_tokens"], 2),
        "limit": limit, "turns": res.get("num_turns"), "result_subtype": res.get("subtype"),
        "tests": g["tests"] if g else [], "tests_passed": g["passed"] if g else None, "tests_total": g["total"] if g else None,
        "share_passed": g["share"] if g else None, "all_pass": g["all_pass"] if g else None, "files_graded": g["copied"] if g else [],
        "outcome": "infra" if infra else ("limit" if limit else "completed"), "infra": infra,
        "trajectory_sha": hashlib.sha256((out / "trajectory.jsonl").read_bytes()).hexdigest(),
        "proxy_log_sha": hashlib.sha256((out / "proxy.jsonl").read_bytes()).hexdigest() if (out / "proxy.jsonl").exists() else None,
        "work_diff_sha": hashlib.sha256(diff.encode()).hexdigest(),
    }
    (out / "record.json").write_text(json.dumps(rec, indent=2, sort_keys=True))
    if infra:
        raise TrialInfra("; ".join(infra), subject)
    rec["_subject"] = subject
    return rec
