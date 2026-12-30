#!/usr/bin/env python3
"""PreToolUse guard for agent runs. Exit 2 blocks the tool call. Any error blocks too.

Writes one canary line per call, with the tool and its target (the runner
fails a run with no canary). Blocks everything after a STOP file appears.
Confines reads and writes to the run's worktree, writes to the write scope,
never to .claude, .git, .mcp, CLAUDE.md or a frozen file. Read-scoped roles
may read only the listed files.
"""
import json
import os
import re
import sys
import time
from pathlib import Path


def seg_match(rel, pat):
    """Glob match by path segment: '*' and '?' never cross '/', '**' does."""
    rx, i = "", 0
    while i < len(pat):
        if pat.startswith("**", i):
            rx += ".*"
            i += 2
        elif pat[i] == "*":
            rx += "[^/]*"
            i += 1
        elif pat[i] == "?":
            rx += "[^/]"
            i += 1
        else:
            rx += re.escape(pat[i])
            i += 1
    return re.fullmatch(rx, rel) is not None


def protected(rel):
    parts = rel.split("/")
    if any(p in (".claude", ".git") or p.startswith(".mcp") for p in parts):
        return True
    name = parts[-1].lower()
    return bool(re.fullmatch(r"claude.*\.md", name)) or name == "agents.md"


LOG = {}


def log(decision, why=""):
    if LOG.get("path"):
        with open(LOG["path"], "a") as f:
            f.write(json.dumps({"t": time.time(), "tool": LOG.get("tool"), "target": LOG.get("target"),
                                "decision": decision, "why": why[:200]}) + "\n")


def block(msg):
    log("block", msg)
    print(msg, file=sys.stderr)
    sys.exit(2)


def normal_url(url):
    """Decode, collapse slashes, drop the fragment and trailing slash, lowercase: the form the block list sees."""
    from urllib.parse import unquote
    u = url
    for _ in range(3):
        u = unquote(u)
    u = u.split("#", 1)[0].strip().lower()
    scheme, sep, rest = u.partition("://")
    rest = re.sub(r"/{2,}", "/", rest)
    host, slash, path = rest.partition("/")
    if slash:
        import posixpath
        q = ""
        if "?" in path:
            path, q = path.split("?", 1)
            q = "?" + q
        path = posixpath.normpath("/" + path).lstrip("/") + q   # resolve . and .. before matching
    return (scheme + sep + host + ("/" + path if slash else "")).rstrip("/")


def check_webfetch(url):
    from urllib.parse import urlsplit
    import ipaddress
    import socket
    try:
        host = (urlsplit(url).hostname or "").strip("[]").lower()
    except ValueError:
        block(f"WebFetch URL cannot be parsed: {url[:200]}")
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        block(f"WebFetch to a local host is not allowed: {url[:200]}")
    try:
        addrs = [ipaddress.ip_address(host)]
    except ValueError:
        # getaddrinfo has no time limit of its own. A hook that runs out of time does not block the call, so the guard must be faster.
        import threading
        found = []

        def look():
            try:
                found.extend(socket.getaddrinfo(host, None))
            except (OSError, UnicodeError):
                pass
        t = threading.Thread(target=look, daemon=True)
        t.start()
        t.join(3)
        addrs = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in list(found)]
        if not addrs:
            block(f"WebFetch host does not resolve within 3 seconds, so it cannot be checked: {host}")
    if not addrs or not all(a.is_global for a in addrs):
        block(f"WebFetch to a loopback or private address is not allowed: {url[:200]}")
    n = normal_url(url)
    for pat in json.loads(os.environ.get("FACTORY_BLOCKED_URLS", "[]")):
        if re.search(pat, n, re.I):
            block(f"WebFetch of a data file or download path is not allowed: {url[:200]}")


def rel_in(wt, raw):
    """Path relative to the worktree, or None if it leaves the worktree."""
    if "\x00" in raw:
        return None
    target = (wt / raw).resolve() if not os.path.isabs(raw) else Path(raw).resolve()
    try:
        return target.relative_to(wt).as_posix()
    except ValueError:
        return None


def main():
    """@relation(SF-CORE-004, SF-BLD-004, SF-REV-001, scope=function)"""
    data = json.load(sys.stdin)
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    detail = (inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or inp.get("url")
              or inp.get("query") or inp.get("pattern") or "")
    LOG.update(path=os.environ["FACTORY_CANARY"], tool=tool, target=str(detail)[:300])
    wt = Path(os.environ["FACTORY_WORKTREE"]).resolve()
    if isinstance(detail, str) and os.path.isabs(detail):
        rel = rel_in(wt, detail)
        if rel is not None:
            LOG["target"] = rel[:300]   # inside the worktree: log it relative
    if Path(os.environ["FACTORY_STOP"]).exists():
        block("factory STOP file present: all tool calls are blocked")
    allowed = json.loads(os.environ["FACTORY_TOOLS"]) + ["StructuredOutput"]   # StructuredOutput: the run's result
    if tool not in allowed:
        block(f"tool {tool} is not allowed for this role")
    if tool == "WebFetch":   # data files come only through the runner's fetch, never through an agent
        check_webfetch(str(inp.get("url") or ""))
    for key in ("file_path", "notebook_path", "path"):   # the control plane's journal and token, at any depth
        raw = inp.get(key)
        if raw:
            target = str((wt / raw).resolve() if not os.path.isabs(raw) else Path(raw).resolve())
            for d in json.loads(os.environ.get("FACTORY_DENY_PATHS", "[]")):
                if target == d or target.startswith(d.rstrip("/") + "/"):
                    block(f"{raw} is a denied path")
    if tool in ("Read", "Glob", "Grep"):
        raw = inp.get("file_path") or inp.get("path") or "."
        rel = rel_in(wt, raw)
        if rel is None or str(raw).startswith("~"):   # Claude Code may open ~ as the home folder
            block(f"read outside the worktree is not allowed: {raw}")
        f = wt / rel
        if f.is_file() and f.stat().st_nlink > 1:   # a hard link can reach the data store from inside the worktree
            block(f"read of a hard-linked file is not allowed: {raw}")
        for key in (("pattern",) if tool == "Glob" else ("glob",) if tool == "Grep" else ()):
            pat = str(inp.get(key) or "")
            if any(x[:1] in ("/", "~") for x in re.split(r"[{,]", pat)) or ".." in re.split(r"[/{},]", pat):
                block(f"{tool} {key} must stay inside the worktree: {pat}")
        rs = os.environ.get("FACTORY_READ_SCOPE")
        if rs:
            pats = json.loads(rs)
            if tool != "Read":
                block("search tools are off for this role: read the listed files directly")
            if not any(seg_match(rel, p) for p in pats):
                block(f"read outside the read scope {pats}")
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        raw = inp.get("file_path") or inp.get("notebook_path") or ""
        rel = rel_in(wt, raw)
        if rel is None:
            block(f"write outside the worktree is not allowed: {raw}")
        if protected(rel):
            block(f"write to {rel} is not allowed (instruction or config file)")
        if rel in json.loads(os.environ.get("FACTORY_FROZEN", "[]")):
            block(f"{rel} is frozen and must not change")
        scope = json.loads(os.environ["FACTORY_SCOPE"])
        if not any(seg_match(rel, pat) for pat in scope):
            block(f"{rel} is outside the write scope {scope}")
    log("allow")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as e:  # fail closed
        try:
            log("block", f"guard error: {type(e).__name__}: {e}")
        except Exception:
            pass
        print(f"guard error, blocking: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(2)
