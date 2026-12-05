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
GUARD = HERE / "sandbox" / "worker_guard.py"   # PreToolUse hook of a restricted cell (the main study)
ACCESS = ("docs", "restricted")   # cell key worker_access, default docs
GUARD_CMD = "/usr/bin/python3 -I /opt/factory/worker_guard.py"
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


def access_of(cell):
    """The cell's worker access: "docs" (default: workers read every file of /work) or "restricted" (workers see
    only their handover and the files under app/, enforced by the worker guard hook)."""
    return cell.get("worker_access") or "docs"


def settings_for(cell):
    s = {"permissions": {"defaultMode": "dontAsk", "allow": tools_for(cell)}}
    if access_of(cell) == "restricted":
        s["hooks"] = {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": GUARD_CMD, "timeout": 20}]}]}
    return s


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
           *(["--ro-bind", str(GUARD), "/opt/factory/worker_guard.py"] if access_of(cell) == "restricted" else []),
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


WORKER_PATH_KEYS = ("file_path", "notebook_path", "path")
DOCS_HINT = ("docs/", "/docs", "TASK.md")
DOCS_LINE_MIN = 60   # characters: shorter docs lines are too common to count as seen


def _tool_target(name, inp):
    """The text of a tool call that names what it reads: its path (file tools), path + pattern + glob (search tools)
    or its command (Bash)."""
    if not isinstance(inp, dict):
        return ""
    if name == "Bash":
        return str(inp.get("command") or "")
    if name in ("Grep", "Glob"):
        return " ".join(str(inp.get(k) or "") for k in ("path", "pattern", "glob")) + ("" if inp.get("path") else " /work")
    return " ".join(str(inp.get(k) or "") for k in WORKER_PATH_KEYS)


def docs_lines(files_dir):
    """Distinctive lines of the task's documents (docs/ and TASK.md): at least DOCS_LINE_MIN characters after
    whitespace is squeezed, and not in any file under app/. A worker tool result that holds one has seen docs text."""
    root = Path(files_dir)
    norm = lambda t: " ".join(t.split())   # noqa: E731
    app = set()
    for f in (root / "app").rglob("*") if (root / "app").is_dir() else []:
        if f.is_file():
            app |= {norm(x) for x in f.read_text(errors="replace").splitlines()}
    out = set()
    for f in [*((root / "docs").rglob("*") if (root / "docs").is_dir() else []), root / "TASK.md"]:
        if f.is_file():
            out |= {x for x in (norm(y) for y in f.read_text(errors="replace").splitlines()) if len(x) >= DOCS_LINE_MIN} - app
    return out


REAL_TOOLS = frozenset({"Read", "Write", "Edit", "MultiEdit", "Bash", "Glob", "Grep", "Agent", "Task", "NotebookEdit",
                        "WebFetch", "WebSearch", "TodoWrite"})   # a refused call to one of these is never "unknown"


def worker_activity(path, lines=frozenset()):
    """What the workers (subagents) did with files, from the stream-json trajectory (the main study compliance check).
    Per trial: worker tool calls (and their ids and tools, for the guard match), calls that name docs/ or TASK.md
    (docs_calls, by tool), those that returned without an error (docs_reads, by tool), calls whose result carries the
    guard's deny mark (denied), worker Bash results with a "bwrap:" error (bwrap_errors), and docs_lines_seen: distinct
    docs lines (see docs_lines) in a worker tool result that are in no handover prompt of the trial and in no text a
    worker wrote (Write content, Edit new_string). Never raises."""
    calls, prompts, by_parent, written, results = {}, [], {}, set(), []
    out = {"worker_tool_calls": 0, "docs_calls": 0, "docs_reads": 0, "denied": 0, "docs_calls_by_tool": {},
           "docs_reads_by_tool": {}, "docs_lines_seen": 0, "workers": 0, "bwrap_errors": 0, "calls": {}}
    norm = lambda t: " ".join(t.split())   # noqa: E731
    try:
        for _, o in _objects(path):
            if not isinstance(o, dict):
                continue
            m = o.get("message")
            content = m.get("content") if isinstance(m, dict) else None
            if not isinstance(content, list):
                continue
            par = o.get("parent_tool_use_id")
            if o.get("type") == "assistant":
                for b in content:
                    if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                        continue
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    if not par:
                        if b.get("name") in ("Agent", "Task"):
                            prompts.append(norm(str(inp.get("prompt") or "")))
                        continue
                    tgt = _tool_target(b.get("name"), inp)
                    docs = any(x in tgt for x in DOCS_HINT) or (b.get("name") in ("Grep", "Glob") and tgt.endswith(" /work"))
                    calls[b.get("id")] = {"tool": str(b.get("name")), "docs": docs, "parent": par}
                    by_parent[par] = by_parent.get(par, 0) + 1
                    for txt in [inp.get("content"), inp.get("new_string")] + [e.get("new_string") for e in inp.get("edits") or []
                                                                              if isinstance(e, dict)]:
                        if isinstance(txt, str):
                            written |= {norm(x) for x in txt.splitlines()}
            elif o.get("type") == "user" and par:
                for b in content:
                    if not (isinstance(b, dict) and b.get("type") == "tool_result"):
                        continue
                    c = calls.get(b.get("tool_use_id"))
                    if c is None:
                        continue
                    text = _text_of(b.get("content"))
                    c["error"] = bool(b.get("is_error"))
                    c["denied"] = "factory guard" in text
                    c["bwrap"] = c["tool"] == "Bash" and "bwrap:" in text
                    # Claude Code refuses a call to a tool that does not exist (for example "bash") before any hook
                    # runs, so the guard cannot log it. Such a call never ran.
                    c["unknown_tool"] = (bool(b.get("is_error")) and c["tool"] not in REAL_TOOLS
                                         and text.lstrip().startswith("<tool_use_error>") and "No such tool available" in text)
                    results.append(text)
    except OSError:
        pass
    seen = set()
    if lines:
        hp = " \n ".join(prompts)
        for text in results:
            for ln in text.splitlines():
                n = norm(ln)
                if len(n) < DOCS_LINE_MIN or n in seen:
                    continue
                hit = next((x for x in lines if x in n or n in x), None)
                if hit and hit not in hp and hit not in written and not any(hit in w for w in written if len(w) >= DOCS_LINE_MIN):
                    seen.add(n)
    out["worker_tool_calls"] = len(calls)
    out["workers"] = len(by_parent)
    for i, c in calls.items():
        out["calls"][str(i)] = {"tool": c["tool"], "denied": bool(c.get("denied")), "has_result": "error" in c,
                                "unknown_tool": bool(c.get("unknown_tool"))}
        out["unknown_tool_calls"] = out.get("unknown_tool_calls", 0) + bool(c.get("unknown_tool"))
        out["denied"] += bool(c.get("denied"))
        out["bwrap_errors"] += bool(c.get("bwrap"))
        if c["docs"]:
            out["docs_calls"] += 1
            out["docs_calls_by_tool"][c["tool"]] = out["docs_calls_by_tool"].get(c["tool"], 0) + 1
            ok = "error" in c and not c["error"] and not c.get("denied")
            out["docs_reads"] += ok
            if ok:
                out["docs_reads_by_tool"][c["tool"]] = out["docs_reads_by_tool"].get(c["tool"], 0) + 1
    out["docs_lines_seen"] = len(seen)
    return out


def docs_lines_in_diff(diff, lines):
    """Distinct docs lines (docs_lines) on added lines of the final work diff in files outside docs/ and TASK.md: docs
    text that an agent copied into a work file (a protocol deviation in a restricted cell, reported, not dropped)."""
    norm = lambda t: " ".join(t.split())   # noqa: E731
    found, cur = set(), None
    for ln in diff.splitlines():
        if ln.startswith("+++ "):
            cur = ln[6:] if ln.startswith("+++ b/") else None
            continue
        if cur is None or cur.startswith("docs/") or cur == "TASK.md" or not ln.startswith("+"):
            continue
        n = norm(ln[1:])
        if len(n) >= DOCS_LINE_MIN:
            hit = next((x for x in lines if x in n or n in x), None)
            if hit:
                found.add(hit)
    return len(found)


def guard_entries(path):
    """The worker guard's log lines (sandbox/worker_guard.py), or [] when there is none."""
    return [o for _, o in _objects(path) if isinstance(o, dict)] if Path(path).is_file() else []


def access_problems(cell, activity, guard_log):
    """Infra reasons of a restricted trial (the guard did not do its job):
    - the workers used tools but the guard logged no worker call (the hook did not run);
    - a worker tool call (tool_use id) has no worker entry in the guard log (the hook crashed before it logged, or
      was skipped);
    - a worker Bash call has no `rewrite` decision (it ran outside the nested sandbox);
    - the guard denied a call but the result has no deny mark (the decision did not apply, for example a timeout);
    - a worker Read, Grep or Glob on docs/ or TASK.md returned without an error (the guard let it through);
    - a worker Bash result has a "bwrap:" error (the nested sandbox failed).
    Bash calls that only name docs/ are not counted: the nested sandbox has no docs/, so they read nothing."""
    if access_of(cell) != "restricted":
        return []
    p = []
    if activity["worker_tool_calls"] and not any(e.get("worker") for e in guard_log):
        p.append(f"worker guard logged no worker call, but the workers made {activity['worker_tool_calls']} tool calls")
        return p
    g = {}
    for e in guard_log:
        if e.get("worker") and e.get("tool_use_id"):
            g.setdefault(e["tool_use_id"], []).append(e)
    calls = activity.get("calls") or {}
    missing = sorted(i for i, c in calls.items() if i not in g and not c.get("unknown_tool"))   # a refused unknown tool never ran
    if missing:
        p.append(f"{len(missing)} worker tool calls have no guard log entry (first {missing[0][:40]})")
    no_rw = sorted(i for i, c in calls.items() if c["tool"] == "Bash" and i in g and not any(e.get("decision") == "rewrite" for e in g[i]))
    if no_rw:
        p.append(f"{len(no_rw)} worker Bash calls were not rewritten into the nested sandbox")
    not_applied = sorted(i for i, c in calls.items() if i in g and c["has_result"] and not c["denied"]
                         and any(e.get("decision") == "deny" for e in g[i]))
    if not_applied:
        p.append(f"{len(not_applied)} worker calls the guard denied ran anyway (no deny mark in the result)")
    leaked = sum(n for t, n in activity["docs_reads_by_tool"].items() if t != "Bash")
    if leaked:
        p.append(f"{leaked} worker file or search calls on docs/ or TASK.md returned without an error: the guard let them through")
    if activity.get("bwrap_errors"):
        p.append(f"{activity['bwrap_errors']} worker Bash results have a bwrap error: the nested sandbox failed")
    return p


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
        if (sd / "guard.jsonl").is_file() and not (sd / "guard.jsonl").is_symlink():
            shutil.copyfile(sd / "guard.jsonl", out / "guard.jsonl")
        shutil.rmtree(sd, ignore_errors=True)
    t1 = time.time()
    tr = parse_trajectory(out / "trajectory.jsonl", ctx["window_tokens"])
    guard_log = guard_entries(out / "guard.jsonl")
    dlines = docs_lines(tdir / "files") if cell["subagents"] else set()
    activity = worker_activity(out / "trajectory.jsonl", dlines) if cell["subagents"] else None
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
    infra += access_problems(cell, activity, guard_log) if activity is not None else []
    g = grading.grade(work, tdir / "hidden", out / "grade", ctx.get("grade_files") or [], ) if not infra else None
    diff = work_diff(tdir / "files", work)
    (out / "work.diff").write_text(diff)
    if activity is not None:
        activity["docs_lines_in_work"] = docs_lines_in_diff(diff, dlines)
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
        "handovers": tr["handovers"], "worker_access": access_of(cell), "stratum": task.get("stratum"),
        "worker_activity": activity,
        "guard": {"entries": len(guard_log), "worker_entries": sum(1 for e in guard_log if e.get("worker")),
                  "denied": sum(1 for e in guard_log if e.get("decision") == "deny"),
                  "rewritten": sum(1 for e in guard_log if e.get("decision") == "rewrite")} if access_of(cell) == "restricted" else None,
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
