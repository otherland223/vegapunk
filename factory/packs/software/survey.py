"""Environment survey for a software project: facts from the machine, not from the caller's description.

Runs as a runner task (factory code, not an agent). It records the shape of things and plain key names, never values:
command help texts, versions, which Claude config folders exist and how many sessions they hold, the key
structure of transcript lines, terminal multiplexer sessions, and the hosts named in the charter. No transcript
text, no tokens, no keys and no file contents from home are copied.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HOME = Path.home()
SECRETISH = re.compile(r"(token|secret|key|password|auth|oauth|credential|session_?key|cookie)", re.I)


def sh(argv, timeout=20):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return (p.stdout + p.stderr).strip()
    except Exception as e:
        return f"(could not run {argv[0]}: {type(e).__name__})"


IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,39}$")
HEXISH = re.compile(r"^[0-9a-f-]{16,}$", re.I)


def safe_key(k):
    """A key is kept only when it is a plain identifier (not a path, file name, uuid or host): keys can be data."""
    return k if IDENT.match(k) and not HEXISH.match(k) else "<key>"


def shape(v, depth=0):
    """Type skeleton of a JSON value: identifier keys and types, never values; data-like keys become <key>.

    @relation(SF-LAB-003, scope=function)
    """
    if depth > 4:
        return "..."
    if isinstance(v, dict):
        out = {}
        for k, x in list(v.items())[:200]:
            sk = safe_key(k)
            if sk in out:
                continue
            out[sk] = "<redacted>" if SECRETISH.search(k) else shape(x, depth + 1)
            if len(out) >= 40:
                break
        return out
    if isinstance(v, list):
        return [shape(v[0], depth + 1)] if v else []
    return type(v).__name__


def merge_shapes(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = merge_shapes(out[k], v) if k in out else v
        return out
    return a


def config_dirs():
    cands = [HOME / ".claude"] + sorted(p for p in HOME.glob(".claude-*") if p.is_dir())
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    if env:
        cands.append(Path(env))
    seen, out = set(), []
    for c in cands:
        if c.is_dir() and c.resolve() not in seen:
            seen.add(c.resolve())
            out.append(c)
    return out


def transcript_facts(cfg):
    proj = cfg / "projects"
    files = sorted(proj.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True) if proj.is_dir() else []
    types, shapes = {}, {}
    for f in files[:12]:
        try:
            with f.open(errors="replace") as fh:
                for i, line in enumerate(fh):
                    if i > 400:
                        break
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    t = str(d.get("type", "?"))
                    types[t] = types.get(t, 0) + 1
                    shapes[t] = merge_shapes(shapes.get(t, {}), shape(d))
        except OSError:
            continue
    subagents = len(list(proj.glob("*/*/subagents/*.jsonl"))) if proj.is_dir() else 0
    return {"config_dir": str(cfg).replace(str(HOME), "~"), "project_folders": len(list(proj.glob("*"))) if proj.is_dir() else 0,
            "transcripts": len(files), "subagent_transcripts": subagents,
            "folder_name_example": "-home-<user>-<path with / replaced by ->",
            "line_types_seen": types, "line_shapes": shapes,
            "entries": sorted({p.name for p in cfg.iterdir() if p.name in KNOWN_ENTRIES})}


KNOWN_ENTRIES = {"projects", "settings.json", "settings.local.json", "history.jsonl", "todos", "shell-snapshots", "statsig",
                 "ide", "plugins", "agents", "commands", "skills", "hooks", "sessions", "file-history", "plans", "debug", "teams"}


def main(ctx, wt):
    """@relation(SF-LAB-003, scope=function)"""
    out = {"claude_version": sh(["claude", "--version"]),
           "help": {name: sh(["claude", *args, "--help"]) for name, args in
                    (("claude", []), ("claude agents", ["agents"]), ("claude attach", ["attach"]), ("claude logs", ["logs"]),
                     ("claude stop", ["stop"]), ("claude respawn", ["respawn"]), ("claude rm", ["rm"]))},
           "config_dirs": [transcript_facts(c) for c in config_dirs()],
           "claude_json_shape": None, "tools": {}, "hosts": ctx.get("hosts", [])}
    cj = HOME / ".claude.json"
    if cj.is_file():
        try:
            out["claude_json_shape"] = shape(json.loads(cj.read_text()))
        except Exception:
            pass
    tm = shutil.which("tmux")
    out["tmux"] = {"version": sh(["tmux", "-V"]), "help": sh(["tmux", "list-commands"])[:20000]} if tm else None
    for t in ("node", "npm", "uv", "python3", "tmux", "ssh", "tailscale", "git"):
        out["tools"][t] = (sh([t, "--version"]).splitlines() or [""])[0][:120] if shutil.which(t) else None
    out["agents_json_shape"] = None
    raw = sh(["claude", "agents", "--json"], timeout=30)
    try:
        out["agents_json_shape"] = shape(json.loads(raw))
    except Exception:
        out["agents_json_shape"] = f"(not JSON: {raw[:200]})"
    ctxdir = Path(wt) / "docs" / "context"
    ctxdir.mkdir(parents=True, exist_ok=True)
    (ctxdir / "environment.json").write_text(json.dumps(out, indent=2))
    md = ["# Environment survey", "", "Written by the factory survey (runner code). Shapes and counts only: no transcript text, no secrets.", "",
          f"- Claude Code: {out['claude_version']}",
          *[f"- Config dir {c['config_dir']}: {c['transcripts']} transcripts in {c['project_folders']} project folders, "
            f"{c['subagent_transcripts']} subagent transcripts" for c in out["config_dirs"]],
          f"- tools: {json.dumps(out['tools'])}", f"- hosts named in the charter: {json.dumps(out['hosts'])}", "",
          "Full facts (help texts, line shapes) are in `docs/context/environment.json`."]
    (ctxdir / "environment.md").write_text("\n".join(md) + "\n")
    return {"all_pass": True, "files": ["docs/context/environment.json", "docs/context/environment.md"],
            "config_dirs": [c["config_dir"] for c in out["config_dirs"]], "claude_version": out["claude_version"]}
