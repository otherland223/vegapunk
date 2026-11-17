"""Inside the trial sandbox: the PreToolUse hook of a restricted cell (the main study, worker access factor).

Claude Code runs it before every tool call, with the hook input as JSON on stdin. The input has `agent_id` only when
the call comes from a subagent (a worker); the main agent (the orchestrator) is never limited.

For a worker:
- Read, Write, Edit, MultiEdit, NotebookEdit: the resolved path (symlinks and `..` resolved) must be inside /work/app.
  Else the call is denied (exit 2, the reason goes back to the worker).
- Grep, Glob: the search root (path, or the working folder) must be inside /work/app, Glob's pattern and Grep's glob must not
  hold `..` or start with `/` (Grep's regex pattern is not a path and is not checked), and no symlink under the root may
  point outside /work/app. Else denied.
- Bash: the command is rewritten to run in a nested bwrap that sees only /usr, a fresh /tmp, its own /proc (new PID
  namespace, so /proc/<pid>/root of an outer process is not visible) and /work/app (read-write). docs/, TASK.md and
  every other file of /work are not there.
- Other tools: allowed unchanged.
- Any error while checking a worker call: denied (fail closed).

Every call is logged as one JSON line to /run/factory/guard.jsonl (best effort). The harness copies the log into the
trial folder and checks it: a restricted trial whose workers used file tools but whose log has no worker entry is
an infra trial (the hook did not run).
"""
import json
import os
import shlex
import sys
import time

ALLOW = "/work/app"
WORK = "/work"
LOG = "/run/factory/guard.jsonl"
PATH_TOOLS = {"Read": "file_path", "Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path",
              "NotebookEdit": "notebook_path"}
SEARCH_TOOLS = ("Grep", "Glob")
MARK = "factory guard (restricted cell)"
NESTED = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-pid", "--ro-bind", "/usr", "/usr",
          "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
          "--ro-bind-try", "/etc/ssl", "/etc/ssl", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
          "--tmpfs", "/home", "--dir", "/home/trial", "--dir", WORK, "--bind", ALLOW, ALLOW]
CHDIR = '"$(case "$PWD" in /work/app|/work/app/*) printf %s "$PWD";; *) printf %s /work;; esac)"'


def log(entry):
    try:
        with open(LOG, "a") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
    except OSError:
        pass


def inside(path, cwd):
    p = path if os.path.isabs(path) else os.path.join(cwd or WORK, path)
    r = os.path.realpath(p)
    return r == ALLOW or r.startswith(ALLOW + "/"), r


def outward_links(root, limit=20000):
    """Symlinks under root (a folder or a file) whose target resolves outside ALLOW, first ones only. Fail closed:
    a walk over more than `limit` entries counts as outward."""
    if os.path.islink(root) or not os.path.isdir(root):
        return [] if inside(root, WORK)[0] else [root]
    out, n = [], 0
    for d, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            n += 1
            p = os.path.join(d, name)
            if os.path.islink(p) and not inside(p, WORK)[0]:
                out.append(p)
            if n > limit or len(out) >= 3:
                return out or [root]
    return out


def wrap(command):
    """The Bash command, run in the nested sandbox. The working folder stays when it is inside /work/app, else it is
    /work (which there holds only app/, so `python3 -c "import app.stages..."` works as before)."""
    return " ".join(shlex.quote(a) for a in NESTED) + " --chdir " + CHDIR + " /bin/bash -c " + shlex.quote(command)


def decide(h):
    """(decision, reason, new tool input or None) for one hook input. decision: pass, deny or rewrite."""
    if not h.get("agent_id"):
        return "pass", "main agent", None
    tool, inp, cwd = h.get("tool_name"), h.get("tool_input") or {}, h.get("cwd") or WORK
    if tool in PATH_TOOLS:
        path = inp.get(PATH_TOOLS[tool])
        if not isinstance(path, str) or not path:
            return "deny", f"{tool} without a path", None
        ok, r = inside(path, cwd)
        return ("pass", r, None) if ok else ("deny", f"{r} is outside {ALLOW}", None)
    if tool in SEARCH_TOOLS:
        root = inp.get("path") or cwd
        ok, r = inside(root, cwd) if isinstance(root, str) else (False, repr(root))
        # path patterns only: Glob's pattern and Grep's glob. Grep's pattern is a regex, `..` there is no path.
        pats = [inp.get(k) for k in (("pattern",) if tool == "Glob" else ("glob",)) if isinstance(inp.get(k), str)]
        bad = [x for x in pats if ".." in x or x.startswith("/")]
        if not ok:
            return "deny", f"search root {r} is outside {ALLOW}: pass path app/", None
        if bad:
            return "deny", f"pattern {bad[0]!r} leaves {ALLOW}", None
        out = outward_links(r)
        if out:   # Grep and Glob follow links: a link under the root that points outside app/ would leak
            return "deny", f"{out[0]} under the search root points outside {ALLOW}", None
        return "pass", r, None
    if tool == "Bash":
        cmd = inp.get("command")
        if not isinstance(cmd, str):
            return "deny", "Bash without a command", None
        return "rewrite", "nested sandbox", dict(inp, command=wrap(cmd))
    return "pass", "not a file tool", None


def main():
    raw = sys.stdin.read()
    try:
        h = json.loads(raw)
        worker = isinstance(h, dict) and bool(h.get("agent_id"))
        decision, reason, new = decide(h)
    except Exception as e:   # noqa: BLE001  fail closed for a worker; the main agent has no agent_id
        worker = '"agent_id"' in raw
        decision, reason, new, h = ("deny" if worker else "pass"), f"guard error {type(e).__name__}", None, {}
    log({"t": round(time.time(), 3), "worker": worker, "agent_id": str(h.get("agent_id") or "")[:80],
         "tool": str(h.get("tool_name") or "")[:40], "tool_use_id": str(h.get("tool_use_id") or "")[:80],
         "decision": decision, "reason": str(reason)[:300]})
    if decision == "deny":
        sys.stderr.write(f"{MARK}: denied. Workers in this cell see only the handover and the files under app/. {reason}\n")
        sys.exit(2)
    if decision == "rewrite":
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                            "permissionDecisionReason": MARK, "updatedInput": new}}))
    sys.exit(0)


if __name__ == "__main__":
    main()
