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
    if tool in ("Read", "Glob", "Grep"):
        raw = inp.get("file_path") or inp.get("path") or "."
        rel = rel_in(wt, raw)
        if rel is None:
            block(f"read outside the worktree is not allowed: {raw}")
        for key in (("pattern",) if tool == "Glob" else ("glob",) if tool == "Grep" else ()):
            pat = str(inp.get(key) or "")
            if pat.startswith("/") or pat.startswith("~") or ".." in pat.split("/"):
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
