#!/usr/bin/env python3
"""PreToolUse guard for agent runs. Exit 2 blocks the tool call.

It writes one canary line per call (the runner fails a run with no canary),
blocks everything after a STOP file appears, and blocks writes outside the
run's worktree, outside its write scope, or into .claude/.
"""
import fnmatch
import json
import os
import sys
import time
from pathlib import Path


def main():
    data = json.load(sys.stdin)
    canary = os.environ.get("FACTORY_CANARY")
    if canary:
        with open(canary, "a") as f:
            f.write(json.dumps({"t": time.time(), "tool": data.get("tool_name")}) + "\n")
    stop = os.environ.get("FACTORY_STOP")
    if stop and Path(stop).exists():
        print("factory STOP file present: all tool calls are blocked", file=sys.stderr)
        sys.exit(2)
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    read_scope = os.environ.get("FACTORY_READ_SCOPE")
    if read_scope and tool in ("Read", "Glob", "Grep"):
        wt = Path(os.environ["FACTORY_WORKTREE"]).resolve()
        raw = inp.get("file_path") or inp.get("path") or "."
        target = (wt / raw).resolve() if not os.path.isabs(raw) else Path(raw).resolve()
        try:
            rel = target.relative_to(wt).as_posix()
        except ValueError:
            rel = None
        pats = json.loads(read_scope)
        if tool == "Read" and (rel is None or not any(fnmatch.fnmatch(rel, p) for p in pats)):
            print(f"read outside the read scope {pats}", file=sys.stderr)
            sys.exit(2)
        if tool in ("Glob", "Grep"):
            print("search tools are off for this role: read the listed files directly", file=sys.stderr)
            sys.exit(2)
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        wt = Path(os.environ["FACTORY_WORKTREE"]).resolve()
        raw = inp.get("file_path") or inp.get("notebook_path") or ""
        target = (wt / raw).resolve() if not os.path.isabs(raw) else Path(raw).resolve()
        try:
            rel = target.relative_to(wt).as_posix()
        except ValueError:
            print(f"write outside the worktree is not allowed: {raw}", file=sys.stderr)
            sys.exit(2)
        if rel.split("/")[0] in (".claude", ".git") or rel.startswith(".mcp"):
            print(f"write to {rel} is not allowed", file=sys.stderr)
            sys.exit(2)
        scope = json.loads(os.environ.get("FACTORY_SCOPE", "[]"))
        if not any(fnmatch.fnmatch(rel, pat) for pat in scope):
            print(f"{rel} is outside the write scope {scope}", file=sys.stderr)
            sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
