"""Build, test and smoke runs for the software pack, inside bubblewrap.

Agents have no shell. The runner reads the project's build manifest `factory-build.json` (written in the design
stage, frozen when design is accepted) and runs its steps in a sandbox: only /usr read-only, the worktree, a shared
package cache and one output folder. Dependency installs run with the network and with install scripts off.
While the network is on, npm installs with scripts off, and uv resolves and installs wheels only (--no-build,
--no-install-project). That alone does not stop `uv lock` from running the project's own build backend, or npm from starting
a program that a settings file names. So `install` first refuses every project with more than plain metadata and packages from
an index (python_problems, npm_problems). A Python package is built later, without network,
and its wheel is installed into a fresh environment for the smoke step. Every other step runs with no network
(loopback only), with the package cache read-only, and each test step writes its report into its own folder.
Greenness is computed from JUnit reports, never taken from an agent. The implementer may start the same steps on a
copy of its worktree through one tool (selfrun.py); that result is help for its work, never a gate.
"""
import ast
import hashlib
import io
import itertools
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import time
import tomllib
import xml.etree.ElementTree as ET
import zipfile
from email.parser import HeaderParser
from pathlib import Path, PurePosixPath

from ...core import db
from ...core.sandbox import disarm, fresh, git, git_z, rm_tree, room, run_capped, walk

MANIFEST = "factory-build.json"
CACHE = db.STATE / "cache"
TOOLS = {"npm", "node", "uv", "python3"}   # no npx: it asks the registry on every call; use node node_modules/.bin/<tool>
PKG_FILE = {"npm": "package.json", "uv": "pyproject.toml"}
REQ_RX = re.compile(r"(?i)(?<![a-z0-9])req[-_](\d{3})(?!\d)")   # REQ-014, REQ_014, test_req_014_... (Python names)


WP_RX = re.compile(r"(?i)(?<![a-z0-9])wp[-_](\d{2})(?!\d)")   # WP-03, WP_03, test_wp_03_... (component tests)


def wp_ids(text):
    """Work-package ids cited in a text, normalised to WP-nn."""
    return {f"WP-{d}" for d in WP_RX.findall(text or "")}


def wp_matrix(cases, wanted):
    """Work package -> component tests whose name cites it, and whether all of them passed.

    @relation(SF-BLD-009, scope=function)
    """
    out = {}
    for w in wanted:
        mine = [c for c in cases if w in case_wps(c)]
        out[w] = {"tests": len(mine), "passed": sum(c["status"] == "passed" for c in mine),
                  "failed": [c["name"] for c in mine if c["status"] in ("failed", "error")][:5],
                  "ok": bool(mine) and all(c["status"] == "passed" for c in mine)}
    return out


def req_ids(text):
    """Requirement ids cited in a text, normalised to REQ-nnn."""
    return {f"REQ-{d}" for d in REQ_RX.findall(text or "")}


def case_reqs(c):
    """The requirements a test case verifies: from its @test line (mark_cases), or, in projects without test ids, its name."""
    return c["reqs"] if "reqs" in c else req_ids(c["name"])


def case_wps(c):
    return c["wps"] if "wps" in c else wp_ids(c["name"])


SMOKE_PORT = 7799
BANNED_LICENCES = re.compile(r"\b(AGPL|SSPL|GPL-[23]|GPLv[23]|BUSL)\b", re.I)


class BuildError(Exception):
    pass


def load_manifest(wt):
    p = Path(wt) / MANIFEST
    if not p.is_file():
        raise BuildError(f"{MANIFEST} is missing")
    try:
        m = json.loads(p.read_text())
    except json.JSONDecodeError as e:
        raise BuildError(f"{MANIFEST} is not valid JSON: {e}")
    return m


def manifest_problems(m, wt):
    """Closed shape, allowed tools, relative dirs, package files present.

    @relation(SF-BLD-001, scope=function)
    """
    out = []
    if not isinstance(m, dict) or m.get("version") != 1:
        return ["manifest: version must be 1"]
    extra = set(m) - {"version", "packages", "checks", "tests", "build", "smoke", "screens"}
    if extra:
        out.append(f"manifest: unknown keys {sorted(extra)}")
    for p in m.get("packages", []):
        if p.get("tool") not in PKG_FILE:
            out.append(f"manifest: package tool {p.get('tool')!r} is not npm or uv")
            continue
        if not _safe_dir(p.get("dir", ".")):
            out.append(f"manifest: package dir {p.get('dir')!r} must be relative and inside the repo")
        elif not (Path(wt) / p.get("dir", ".") / PKG_FILE[p["tool"]]).is_file():
            out.append(f"manifest: {p.get('dir', '.')}/{PKG_FILE[p['tool']]} does not exist")
    out += install_problems(m, wt) + package_problems(m, wt)
    if not m.get("tests"):
        out.append("manifest: no test step")
    for group in ("checks", "tests", "build"):
        for s in m.get(group, []):
            out += [f"manifest {group}.{s.get('name', '?')}: {x}" for x in step_problems(s, group)]
    sc = m.get("screens")
    if sc:
        if "start" not in sc or not sc.get("shots"):
            out.append("manifest screens: start and at least one shot are needed")
        else:
            out += [f"manifest screens.start: {x}" for x in step_problems(sc["start"], "smoke")]
            for sh in sc["shots"]:
                if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", str(sh.get("name", ""))):
                    out.append(f"manifest screens shot name {sh.get('name')!r}: lowercase letters, digits and dashes")
                out += [f"manifest screens.{sh.get('name')}: {x}" for x in step_problems(sh, "smoke")]
                if not (320 <= int(sh.get("width", 1440)) <= 3840 and 320 <= int(sh.get("height", 900)) <= 2400):
                    out.append(f"manifest screens.{sh.get('name')}: width and height out of range")
    sm = m.get("smoke")
    if sm and (not isinstance(sm, dict) or "commands" in sm):
        out += [f"manifest smoke: {x}" for x in command_problems(sm, m, wt)]
    elif sm:
        for k in ("start", "probe"):
            if k not in sm:
                out.append(f"manifest smoke: {k} missing")
            else:
                out += [f"manifest smoke.{k}: {x}" for x in step_problems(sm[k], "smoke")]
    return out


def _safe_dir(d):
    return isinstance(d, str) and not d.startswith("/") and ".." not in Path(d).parts


def packaged(m):
    """The one package entry that is built and installed as a wheel (`"package": true`), or None."""
    return next((p for p in m.get("packages", []) if p.get("package")), None)


def toml(path):
    try:
        return tomllib.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}


def table(t, *keys):
    """The table under these keys; empty when it is missing or no table."""
    for k in keys:
        t = t.get(k) if isinstance(t, dict) else None
    return t if isinstance(t, dict) else {}


def pyproject(wt, p, *keys):
    return table(toml(Path(wt) / p.get("dir", ".") / "pyproject.toml"), *keys)


def scripts(wt, p):
    """The commands that the package itself declares: name -> "module:function"."""
    return {k: v for k, v in pyproject(wt, p, "project", "scripts").items() if isinstance(v, str) and re.fullmatch(r"\w+(\.\w+)*:\w[\w.]*", v)}


def strings(x):
    return [x] if isinstance(x, str) else [s for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ()) for s in strings(v)]


# the settings of [tool.uv] a project may use: none of them names a program, a folder or a file. The rest is refused
UV_KEYS = {"package", "managed", "sources", "index", "index-url", "extra-index-url", "find-links", "index-strategy", "default-groups", "dependency-groups", "dev-dependencies",
           "constraint-dependencies", "override-dependencies", "build-constraint-dependencies", "exclude-dependencies", "environments", "required-environments", "required-version",
           "conflicts", "resolution", "prerelease", "fork-strategy", "exclude-newer", "exclude-newer-package", "build-backend", "no-build", "no-binary-package", "link-mode", "compile-bytecode"}


def above(wt, home):
    """The project folder and every folder over it, up to the root of the repo: npm and uv look in all of them."""
    for up in [home, *home.parents]:
        yield up
        if up == wt:
            return


NPM_SPEC = re.compile(r"(npm:(@[\w.~-]+/)?[\w.~-]+@)?[\w^~<>=|*+][\w.^~<>=|*+ -]*|npm:(@[\w.~-]+/)?[\w.~-]+|")   # versions, ranges and tags: no address, path or repository
NPM_NAME = re.compile(r"(@[\w.~-]+/)?[\w.~-]+")
NPM_DEPS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies", "acceptDependencies")
NPM_HOME = "https://registry.npmjs.org/"


def npm_problems(wt, p):
    """What could make npm start a program of the project, or fetch something that is no package of the registry, while the
    network is on. npm reads .npmrc, package.json and the lock; the environment is the runner's own.

    @relation(SF-BLD-002, scope=function)
    """
    wt, d, out = Path(wt), p.get("dir", "."), []
    home = wt / d

    def read(f):
        try:
            t = json.loads(f.read_text())
        except (OSError, ValueError):
            t = None
        if not isinstance(t, dict):
            out.append(f"{f.relative_to(wt)} cannot be read as JSON")
        return t if isinstance(t, dict) else {}
    settings = [os.path.relpath(os.path.join(r, ".npmrc"), wt) for r, dirs, files in walk_own(wt) if ".npmrc" in files + dirs]
    if settings:
        out.append(f"{settings[:5]}: an .npmrc is not allowed, also a harmless one, because npm would start programs that it names. "
                   "Remove it: the runner sets what npm needs, and packages come from the public registry")
    for up in above(wt, home):
        if (up / "npm-shrinkwrap.json").exists():
            out.append(f"{(up / 'npm-shrinkwrap.json').relative_to(wt)} is not allowed: use package-lock.json")
        if "workspaces" in (read(up / "package.json") if os.path.lexists(up / "package.json") else {}):
            out.append(f"{(up / 'package.json').relative_to(wt)}: workspaces are not allowed. Name each folder in the packages of the manifest")
    t = read(home / "package.json") if (home / "package.json").is_file() else {}
    for k in NPM_DEPS:
        for name, spec in (t.get(k) or {}).items() if isinstance(t.get(k) or {}, dict) else [(k, None)]:
            if not npm_plain(spec) or not NPM_NAME.fullmatch(name):
                out.append(f"{d}/package.json: {k} {name}: {spec!r} is not a version from the registry (no git, file or web address)")
    if bad := [s for s in strings(t.get("overrides")) if not (npm_plain(s) or re.fullmatch(r"\$(@[\w.~-]+/)?[\w.~-]+", s))]:
        out.append(f"{d}/package.json: overrides may only name versions from the registry, not {bad[:5]}")
    if os.path.lexists(home / "package-lock.json"):
        lock, odd = read(home / "package-lock.json"), []
        for name, x in table(lock, "packages").items():
            if name and (not name.startswith("node_modules/") or ".." in name.split("/") or not isinstance(x, dict) or x.get("link") or not str(x.get("resolved", NPM_HOME)).startswith(NPM_HOME)):
                odd.append(name)
        todo = [table(lock, "dependencies")]   # the older half of a lock
        while todo:
            for name, x in todo.pop().items():
                if not isinstance(x, dict) or not npm_plain(x.get("version", "")) or not str(x.get("resolved") or NPM_HOME).startswith(NPM_HOME):
                    odd.append(name)
                todo.append(table(x, "dependencies"))
        if odd:
            out.append(f"{d}/package-lock.json: these are no packages of {NPM_HOME}: {odd[:5]}")
    return out


def npm_plain(spec):
    return isinstance(spec, str) and bool(NPM_SPEC.fullmatch(spec.strip())) and not re.search(r"(?i)\.(tgz|tar|tar\.gz)$", spec.strip())


def walk_own(wt):
    """The folders of the repo without installed packages."""
    for r, dirs, files in os.walk(wt):
        yield r, dirs, files
        dirs[:] = [x for x in dirs if x not in ("node_modules", ".venv", ".git")]


def install_problems(m, wt):
    """@relation(SF-BLD-002, scope=function)"""
    out = []
    for p in m.get("packages", []):
        if p.get("tool") in PKG_FILE and _safe_dir(d := p.get("dir", ".")):
            if {"node_modules", ".venv", ".git"} & set(Path(d).parts) or (Path(wt) / d).resolve() != Path(wt).resolve() / d:
                out.append(f"package dir {d}: it must be a real folder of the repo, no link and no folder of installed packages")
            out += (python_problems if p["tool"] == "uv" else npm_problems)(wt, p)
    return out


WEB_WHEEL = re.compile(r"https://\S+\.whl(?=$|[\s;#])")


def python_problems(wt, p):
    """What could make uv run code of the project, or read another project of the repo, while the network is on. Judged on the
    files as they are now, before every install.

    @relation(SF-BLD-002, scope=function)
    """
    wt, d, out = Path(wt), p.get("dir", "."), []
    home = wt / d
    for up in above(wt, home):   # uv also looks for a workspace and settings above the project
        f = up / "pyproject.toml"
        if os.path.lexists(f):
            try:
                tomllib.loads(f.read_text())
            except (OSError, ValueError) as e:   # uv reads more than Python does (TOML 1.1), so what is not understood here is refused
                out.append(f"{f.relative_to(wt)} cannot be read as TOML 1.0: {e}")
            if "workspace" in table(toml(f), "tool", "uv"):
                out.append("[tool.uv.workspace] is not allowed, also not in a folder above")
        if os.path.lexists(up / "uv.toml"):
            out.append("uv.toml is not allowed: use [tool.uv]")
        for f in (up / ".python-version", up / ".python-versions"):
            if os.path.lexists(f) and (not plain(f, 1) or re.search(r"[^\w.\s#+-]", f.read_text(errors="replace"))):
                out.append(f"{f.relative_to(wt)} may only hold a version, no path")
    if out or not (home / "pyproject.toml").is_file():
        return [f"{os.path.normpath(d)}: {x}" for x in out]   # without the file uv itself fails
    t, name = toml(home / "pyproject.toml"), os.path.normpath(f"{d}/pyproject.toml")
    pr, uv = t.get("project"), table(t, "tool", "uv")
    if not isinstance(pr, dict) or not all(isinstance(pr.get(k), str) for k in ("name", "version") if k not in str(pr.get("dynamic"))):
        out.append("[project] must be a table with name and version as text")
    if "dynamic" in table(t, "project"):
        out.append("project.dynamic is not allowed: write the metadata itself")
    if "backend-path" in table(t, "build-system"):
        out.append("backend-path is not allowed: the build backend is an installed package")
    if bad := sorted(set(uv) - UV_KEYS):
        out.append(f"[tool.uv] may not set {bad}: take it out. Allowed are {sorted(UV_KEYS)}")
    src = [s for v in table(uv, "sources").values() for s in (v if isinstance(v, list) else [v])]
    if any(not isinstance(s, dict) or not ("index" in s or WEB_WHEEL.fullmatch(str(s.get("url", "")))) for s in src):
        out.append("[tool.uv.sources] may only name an index or the https address of a wheel, no path, workspace or git")
    wants = strings([table(t, "project").get("dependencies"), table(t, "project").get("optional-dependencies"), t.get("dependency-groups"), table(t, "build-system").get("requires"),
                     *(uv.get(f"{k}-dependencies") for k in ("dev", "constraint", "override", "build-constraint"))])
    if bad := [s for s in wants if "@" in s and not WEB_WHEEL.search(s)]:
        out.append(f"dependencies must come from an index or be an https address of a wheel: {bad[:5]}")
    index = uv.get("index")
    urls = [i.get("url") for i in index if isinstance(i, dict)] if isinstance(index, list) else []
    if any(not re.match("https?://", str(u)) for u in urls + strings([uv.get(k) for k in ("index-url", "extra-index-url", "find-links")])):
        out.append("a package index must be a web address")
    if (home / "setup.py").exists() or re.search(r"(?m)^\s*\[(metadata|options)", (home / "setup.cfg").read_text(errors="replace") if plain(home / "setup.cfg") else ""):
        out.append("setup.py, and package metadata in setup.cfg, are not allowed: everything stands in pyproject.toml")
    if os.path.lexists(home / "uv.lock"):
        try:
            lock = tomllib.loads((home / "uv.lock").read_text())
        except (OSError, ValueError):
            lock = None
        src = [table(x, "source") for x in lock.get("package", []) if isinstance(x, dict)] if isinstance(lock, dict) and isinstance(lock.get("package", []), list) else [{}]
        if any(not s or not all(str(v) == "." if k in ("virtual", "editable") else k in ("registry", "url") and str(v).startswith(("https://", "http://")) for k, v in s.items()) for s in src):
            out.append("uv.lock names something else than packages of an index")
    return [f"{name}: {x}" for x in out]


def package_problems(m, wt):
    """@relation(SF-BLD-016, scope=function)"""
    out, mine = [], [p for p in m.get("packages", []) if "package" in p]
    for p in mine:
        if p["package"] is not True or p.get("tool") != "uv":
            out.append("manifest: package may only be true, and only for a uv package")
    if out or not mine:
        return out
    if len(mine) > 1:
        return ["manifest: at most one package is built as a wheel"]
    p, pr = mine[0], pyproject(wt, mine[0], "project")
    if not pyproject(wt, p, "build-system") or pyproject(wt, p, "tool", "uv").get("package") is False:
        out.append("manifest: package is true, so its pyproject.toml needs [build-system] and no [tool.uv] package = false")
    readme, lic, home = pr.get("readme"), pr.get("license"), Path(wt) / p.get("dir", ".")
    if readme is not None and not (readme == README and os.path.normpath(p.get("dir", ".")) == "." or isinstance(readme, dict) and "text" in readme and "file" not in readme):
        out.append(f'manifest: readme in pyproject.toml may only be "{README}" (of a package in the root folder; the release stage writes it) or a text')
    if isinstance(lic, dict) and "file" in lic and not (_safe_file(lic["file"]) and (home / lic["file"]).is_file()) or any(
            not _safe_dir(g) or not any(home.glob(g)) for g in strings(pr.get("license-files"))):
        out.append('manifest: pyproject.toml names a licence file that does not exist, so no wheel can be built: name the licence, as in license = "MIT"')
    if not scripts(wt, p):
        out.append("manifest: package is true, so its pyproject.toml needs a command in [project.scripts]")
    if m.get("smoke") and not (isinstance(m["smoke"], dict) and "commands" in m["smoke"]):
        out.append("manifest: package is true, so the smoke step needs the form with commands: they run from the installed wheel")
    return out


README = "README.md"
MAX_COMMANDS = 20
STEERS = re.compile(r"(?i)(PYTHON|NODE_|UV_|LD_).*|PATH")   # these could start or load something else than the product
HELP = {"--help", "-h", "help", "--version", "-V", "version"}


def command_problems(sm, m, wt):
    """The second form of the smoke step: commands of a command-line product. Each names what must come out, and starts the
    product: a command of the package, or a file or module of the product.

    @relation(SF-BLD-007, scope=function)
    """
    if not isinstance(sm, dict):
        return ["it must be an object"]
    if {"start", "probe", "ready_timeout_s"} & set(sm):
        return ["use either start and probe (a service) or commands (a command-line product), not both"]
    out, pk, cmds, files = [], packaged(m), sm["commands"], sm.get("files", {})
    if extra := set(sm) - {"commands", "files", "dir", "built"}:
        out.append(f"unknown keys {sorted(extra)}")
    if not _safe_dir(sm.get("dir", ".")) or pk and "dir" in sm:
        out.append("dir must be relative and inside the repo, and is not allowed for a package: its commands run outside of the source tree")
    if not isinstance(files, dict) or not all(_safe_file(k) and isinstance(v, str) for k, v in files.items()):
        return out + ["files must be an object of relative paths and their text"]
    built = sm.get("built", [])
    if not isinstance(built, list) or not all(_safe_file(f) for f in built) or built and (pk or not m.get("build")):
        return out + ["built must be a list of files that a build step makes, and is not allowed for a package"]
    if not isinstance(cmds, list) or not 1 <= len(cmds) <= MAX_COMMANDS or not all(isinstance(c, dict) for c in cmds):
        return out + [f"commands must be a list of 1 to {MAX_COMMANDS} objects"]
    ours = {v.split(":")[0].split(".")[0] for v in scripts(wt, pk).values()} if pk else set()
    python = not pk and any("python" in str(a) for c in cmds for a in strings(c.get("run"))[:3])
    if bad := [f for f in files if Path(f).parts[0].split(".")[0] in ours or python and re.search(r"\.(py[cdiw]?|so|pth|zip)$", f)]:
        out.append(f"these files could be loaded in place of the product: {bad}")
    for i, c in enumerate(cmds):
        run, f, p = c.get("run"), c.get("file"), []
        if extra := set(c) - {"run", "env", "exit", "stdout", "stderr", "file"}:
            p.append(f"unknown keys {sorted(extra)}")
        if not isinstance(run, list) or not run or not all(isinstance(a, str) for a in run):
            out.append(f"commands[{i}]: run must be a list of strings")
            continue
        if pk and run[0] not in scripts(wt, pk):
            p.append(f"{run[0]!r} is not a command of the package (its [project.scripts]: {sorted(scripts(wt, pk))})")
        if not pk and not product_paths(sm, run):
            p.append("it must start the product: node <file>, python3 <file> or python3 -m <module>, the last two also after uv run, "
                     "with a file of the product and no option before it")
        if not isinstance(c.get("env", {}), dict):
            p.append("env must be an object")
        elif bad := [k for k in c.get("env", {}) if STEERS.fullmatch(k)]:
            p.append(f"env may not set {bad}: they decide what is started or loaded")
        if type(c.get("exit", 0)) is not int or not 0 <= c.get("exit", 0) <= 255:
            p.append("exit must be a number from 0 to 255")
        if f is not None and (not isinstance(f, dict) or set(f) - {"path", "text"} or not _safe_file(f.get("path"))):
            p.append("file needs a relative path, and may have a text")
            f = None
        texts = [c[k] for k in ("stdout", "stderr") if k in c] + ([f["text"]] if f and "text" in f else [])
        if not texts and not f:
            p.append("it expects no stdout, stderr or file, so it can hardly fail")
        if not all(isinstance(t, str) and t.strip() for t in texts):
            p.append("an expected text must be a text that is not empty")
        elif any(c.get(k) and c[k] in a for k in ("stdout", "stderr") for a in run[1:]) or f and f.get("text") and f["text"] in files.get(f["path"], ""):
            p.append("the expected text already stands in the arguments or in the given file: expect something that the product makes")
        out += [f"commands[{i}]: {x}" for x in p]
    if all(c.get("exit", 0) != 0 for c in cmds):
        out.append("at least one command must end with exit 0: a product that always fails does not work")
    elif all(c.get("exit", 0) != 0 or HELP & set(strings(c.get("run"))[1:]) for c in cmds):
        out.append("at least one command that ends with exit 0 must do real work, not only show the help or the version")
    return out


def _safe_file(f):
    return _safe_dir(f) and Path(f).name != "" and not {".git", ".venv", "node_modules"} & set(Path(f).parts)


def product_paths(sm, run):
    """Where the file that this command starts may lie, relative to the repo; empty when it starts no file that a program can name."""
    a = run[2:] if run[:2] == ["uv", "run"] else run
    if a is run and a[0] == "node" and len(a) > 1:
        rest = a[1:]
    elif len(a) > 1 and a[0] in ("python3", "python")[:1 if a is run else 2]:
        rest = a[1:]
        if rest[0] == "-m":
            if len(rest) < 2 or not re.fullmatch(r"\w+(\.\w+)*", rest[1]):
                return []
            mod = rest[1].replace(".", "/")
            return [os.path.normpath(f"{sm.get('dir', '.')}/{mod}{end}") for end in (".py", "/__main__.py")]
    else:
        return []
    return [os.path.normpath(f"{sm.get('dir', '.')}/{rest[0]}")] if not rest[0].startswith("-") and _safe_file(rest[0]) else []


def smoke_scope_problems(m, wt, scopes):
    """What the smoke commands start must be written by a work package, or be named as the output of a build step; and no given
    file may lie where a work package writes. For the design check, after manifest_problems.

    @relation(SF-BLD-007, scope=function)
    """
    sm, pk = m.get("smoke") or {}, packaged(m)
    if "commands" not in sm:
        return []
    inside = lambda f: any(db.seg_match(f, g) for g in scopes)
    out, d = [], pk.get("dir", ".") if pk else sm.get("dir", ".")
    for c in sm["commands"]:
        if pk:
            mod = scripts(wt, pk)[c["run"][0]].split(":")[0].replace(".", "/")
            paths = [os.path.normpath(f"{d}/{src}{mod}{end}") for src in ("src/", "") for end in (".py", "/__init__.py")]
        else:
            paths = product_paths(sm, c["run"])
        if not any(inside(f) or f in map(os.path.normpath, sm.get("built", [])) for f in paths):
            out.append(f"smoke: {c['run']} starts {paths[0]}, which lies in no work package" + ("" if pk else " and is not named in `built`"))
    if bad := [f for f in sm.get("files", {}) if not pk and inside(os.path.normpath(f"{d}/{f}"))]:
        out.append(f"smoke: these files lie where a work package writes: {bad}")
    return out


def step_problems(s, group=""):
    """@relation(SF-BLD-001, scope=function)"""
    p = []
    run = s.get("run")
    if not isinstance(run, list) or not run or not all(isinstance(a, str) for a in run):
        return ["run must be a list of strings"]
    if run[0] not in TOOLS:
        p.append(f"command {run[0]!r} is not one of {sorted(TOOLS)}")
    if run[0] == "npm" and (len(run) < 2 or run[1] not in ("run", "test")):
        p.append("npm steps may only be npm run <script> or npm test")
    if run[0] == "npm" and group in ("tests", "smoke"):   # package.json scripts are not frozen: tests call the runner directly
        p.append("test and smoke steps call node, uv or python3 directly, not npm scripts")
    if group == "build" and inline_code(run):
        p.append("a build step runs a file or a tool on the code of the product: no program text in the command (-c, -e), no shell")
    if group == "tests" and not any("{report}" in a for a in run):
        p.append("a test step must write its JUnit report to {report}")
    if not _safe_dir(s.get("dir", ".")):
        p.append("dir must be relative and inside the repo")
    return p


SHELLS = {"sh", "bash", "dash", "zsh", "fish", "ksh", "env", "perl", "ruby", "awk", "gawk", "sed", "tee", "xargs", "busybox", "dd", "cp", "install", "php", "lua"}
TAKES_VALUE = {"-W", "-X", "--check-hash-based-pycs", "-r", "--require", "--import", "-C", "--conditions", "--loader", "--experimental-loader"}


def inline_code(run):
    """Does this command hold its program itself? It looks only at the options before the file or module that is run."""
    a = run[1:]
    if run[0] == "uv":
        at = next((i for i, x in enumerate(run) if re.fullmatch(r"python[\d.]*|node", Path(x).name)), None)
        if at is None:
            return any(Path(x).name in SHELLS for x in run[2:3]) or "-" in run[:3]
        a, node = run[at + 1:], Path(run[at]).name == "node"
    else:
        node = run[0] == "node"
    skip = False
    for x in a if run[0] != "npm" else ():
        if "data:" in x and skip or x.startswith("-") and "data:" in x:
            return True
        if skip:
            skip = False
        elif x == "-" or x.split("=")[0] in ("--eval", "--print") or re.match(r"-[ep]" if node else r"-[^WXm-]*c", x):
            return True
        elif x in TAKES_VALUE:
            skip = True
        elif x == "-m" or not x.startswith("-"):
            return False
    return False


def browser():
    """A headless Chromium for screenshots: FACTORY_BROWSER, else Playwright's headless shell in ~/.cache."""
    import glob
    c = os.environ.get("FACTORY_BROWSER") or next(iter(sorted(glob.glob(str(Path.home() / ".cache/ms-playwright/chromium_headless_shell-*/"
                                                                             "chrome-headless-shell-linux64/chrome-headless-shell")), reverse=True)), None)
    return c if c and Path(c).is_file() else None


KEEP_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".html", ".json", ".txt", ".log", ".xml", ".diff", ".md"}
KEEP_SKIP = {"node_modules", ".venv", "__pycache__", ".cache", ".pytest_cache", ".git", "dist"}
KEEP_FILE_MB, KEEP_TOTAL_MB = 20, 300


def harvest(upper, dest):
    """Copy the report-like files a test step wrote (images, logs, JSON, HTML) from its overlay upper layer to `dest`:
    evidence for the fix round. Dependency and build folders are skipped; size-capped per file and in total."""
    import shutil
    total, kept = 0, 0
    for f in sorted(Path(upper).rglob("*")):
        rel = f.relative_to(upper)
        if not f.is_file() or f.is_symlink() or f.suffix.lower() not in KEEP_EXT or KEEP_SKIP & set(rel.parts):
            continue
        n = f.stat().st_size
        if n > KEEP_FILE_MB << 20 or total + n > KEEP_TOTAL_MB << 20:
            continue
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dest / rel)
        total, kept = total + n, kept + 1
    return kept


IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")


def pair_diffs(root):
    """For each kept folder holding two sub-folders with the same image names (two runs of one capture), write
    pair-diff.json next to them: per differing pair the changed pixel count, the box of the change and the largest
    channel change. Byte-equal pairs are counted, not listed. Needs Pillow; without it nothing is written."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return 0
    n = 0
    for d in [root, *sorted(x for x in Path(root).rglob("*") if x.is_dir())]:
        subs = sorted(x for x in d.iterdir() if x.is_dir())
        if len(subs) != 2:
            continue
        a, b = subs
        names = sorted({f.name for f in a.iterdir() if f.suffix.lower() in IMG_EXT} & {f.name for f in b.iterdir()})
        if not names:
            continue
        pairs, same = [], 0
        for name in names:
            fa, fb = a / name, b / name
            if fa.read_bytes() == fb.read_bytes():
                same += 1
                continue
            x, y = (Image.open(f, formats=("PNG", "JPEG", "WEBP")).convert("RGBA") for f in (fa, fb))   # by name Pillow would also start Ghostscript
            if x.size != y.size:
                pairs.append({"file": name, "size": [list(x.size), list(y.size)]})
                continue
            diff = ImageChops.difference(x, y)
            top = max(mx for _mn, mx in diff.getextrema())
            r, g, bl, al = diff.split()   # a pixel changed when any channel changed (alpha included)
            mask = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(bl, al)).point(lambda v: 255 if v else 0)
            pairs.append({"file": name, "pixels_changed": mask.histogram()[255], "box": list(mask.getbbox() or []),
                          "max_channel_change": top, "decoded_equal": top == 0})
        (d / "pair-diff.json").write_text(json.dumps({"a": a.name, "b": b.name, "byte_equal": same, "differing": len(pairs),
                                                      "pairs": sorted(pairs, key=lambda q: -q.get("pixels_changed", 0))}, indent=1))
        n += 1
    return n


def plain(f, max_mb=200):
    """True for a regular file of a sane size. The sandbox owns its output folder: a link it leaves there would make the
    runner read a host file, a pipe would hang it."""
    try:
        s = os.lstat(f)
    except OSError:
        return False
    return stat.S_ISREG(s.st_mode) and s.st_size <= max_mb << 20


def git_state(wt):
    """What makes the worktree's own .git act: its kind and identity, and for a folder its config, hooks and attributes."""
    g = Path(wt) / ".git"
    try:
        s = os.lstat(g)
    except OSError:
        return None
    parts = [g] if stat.S_ISREG(s.st_mode) else [g / "config", g / "config.worktree", g / "info" / "attributes", *sorted((g / "hooks").glob("*"))]
    return s.st_mode, s.st_ino, [(str(f), f.read_bytes()) for f in parts if plain(f)]


def after_write(wt, before):
    """After a step that had the worktree writable, before any host-side git call or write of the runner there: refuse
    the step's work if it touched .git, left a repository, or put a link where the runner writes (docs/).

    @relation(SF-SAF-003, scope=function)
    """
    bad = disarm(wt, no_links=("docs",))
    if git_state(wt) != before:   # the read-only mount prevents it for a .git that exists: this is the second lock
        g = Path(wt) / ".git"
        if os.path.lexists(g):
            os.rename(g, Path(wt).resolve().parent / f".refused-git-{Path(wt).name}-{time.time_ns()}")
        if before and stat.S_ISREG(before[0]):
            g.write_bytes(before[2][0][1])
        bad.append(".git")
    if bad:
        raise BuildError(f"a step with the worktree writable left a git repository, or a link under docs/ (removed): {bad[:5]}")


def own_uv():
    """uv outside /usr, for example in ~/.local/bin, where its installer puts it. A step sees only /usr, so this one file is added."""
    uv = os.path.realpath(shutil.which("uv") or "/usr/bin/uv")
    return "" if uv.startswith("/usr/") or not os.path.isfile(uv) else uv


def bwrap(argv, wt, rel_dir, out_dir, network=False, env=None, timeout=900, mem_mb=8192, overlay=False, browser_dir=None, keep=None, job=None):
    """overlay=True: the step sees the worktree through a throw-away overlay (checks, tests, smoke): its writes vanish,
    except, with `keep` (a folder), the report-like files the step wrote, which are copied there (see harvest).
    `out_dir` is emptied and becomes /out: it belongs to this step alone, and the host never writes there again. `job`: a
    folder with the runner's own files for the step, read-only at /job.

    The worktree's .git is read-only in every step: git on the host obeys what it says.

    @relation(SF-BLD-001, SF-BLD-002, SF-SAF-003, scope=function)
    """
    git_before = None if overlay else git_state(wt)
    CACHE.mkdir(parents=True, exist_ok=True)
    if full := room(str(wt), str(out_dir)):
        raise BuildError(full)
    fresh(out_dir)
    if overlay:   # on the disk, not in memory: a step that writes without end meets the free-space limit
        layer = Path(out_dir).resolve().parent / f".layer-{Path(out_dir).name}"
        rm_tree(layer)
        upper, owork = layer / "upper", layer / "work"
        upper.mkdir(parents=True)
        owork.mkdir()
    cmd = ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--symlink", "usr/bin", "/bin", "--symlink", "usr/bin", "/sbin", "--proc", "/proc", "--dev", "/dev", "--size", str(8 << 30), "--tmpfs", "/tmp",
           "--ro-bind", "/etc/passwd", "/etc/passwd", "--ro-bind", "/etc/group", "/etc/group",
           "--unshare-all", "--die-with-parent", "--new-session",
           *(["--overlay-src", str(Path(wt).resolve()), "--overlay", str(upper), str(owork), "/work"]
             if overlay else ["--bind", str(Path(wt).resolve()), "/work"]),
           *(["--ro-bind", str(Path(wt).resolve() / ".git"), "/work/.git"] if (Path(wt) / ".git").exists() else []),
           "--bind" if network else "--ro-bind", str(CACHE.resolve()), "/cache",
           "--bind", str(out_dir.resolve()), "/out", *(["--ro-bind", str(Path(job).resolve()), "/job"] if job else []), "--chdir", str(Path("/work") / rel_dir)]
    if uv := own_uv():
        cmd += ["--ro-bind", uv, "/opt/tools/uv"]
    if browser_dir:   # read-only browser and fonts, a shared-memory tmpfs: Chromium needs both
        cmd += ["--ro-bind", str(browser_dir), "/opt/browser", "--tmpfs", "/dev/shm"]
        if Path("/etc/fonts").exists():
            cmd += ["--ro-bind", "/etc/fonts", "/etc/fonts"]
    if network:
        cmd += ["--share-net"]
        for f in ("/etc/resolv.conf", "/etc/hosts", "/etc/ssl", "/etc/ca-certificates", "/etc/nsswitch.conf"):
            if Path(f).exists():
                cmd += ["--ro-bind", str(Path(f).resolve()), f]
    base_env = {"HOME": "/tmp/home", "PATH": "/opt/tools:/usr/bin" if uv else "/usr/bin", "LANG": "C.UTF-8", "TMPDIR": "/tmp", "CI": "1",
                "npm_config_cache": "/cache/npm", "npm_config_update_notifier": "false", "npm_config_fund": "false",
                "npm_config_audit": "false", "npm_config_allow_git": "none", "npm_config_allow_file": "none", "npm_config_allow_directory": "none", "npm_config_allow_remote": "none", "UV_CACHE_DIR": "/cache/uv", "UV_PYTHON": "/usr/bin/python3",
                "UV_PYTHON_DOWNLOADS": "never", "UV_LINK_MODE": "copy", "NODE_ENV": "test", "NO_COLOR": "1",
                **({} if network else {"UV_OFFLINE": "1", "UV_NO_SYNC": "1", "UV_CACHE_DIR": "/tmp/uvc", "npm_config_offline": "true"})}
    base_env.update(env or {})
    cmd += ["--clearenv"]
    for k, v in base_env.items():
        cmd += ["--setenv", k, v]
    # V8 reserves far more address space than it uses, so node and npm get a process limit but no --as limit
    cmd += ["/usr/bin/prlimit", "--nproc=1024", f"--fsize={4 << 30}"] + ([] if argv[0] in ("node", "npm") or browser_dir else [f"--as={mem_mb * 1024 * 1024}"]) + ["--"]
    cmd += argv
    t0 = time.time()
    rc, so, se, why = run_capped(cmd, timeout, 400_000, disks=[str(wt), str(out_dir)])
    so, se = so.decode(errors="replace"), se.decode(errors="replace")
    text = f"{so}\n{se}"
    so, se = so[-6000:], se[-6000:]
    r = {"rc": -9 if why else rc, "seconds": round(time.time() - t0, 1), "stdout": so, "stderr": f"{se}\n{why}".strip() if why else se, "text": text}
    if not overlay:
        try:
            after_write(wt, git_before)
        except OSError as e:
            raise BuildError(f"a step left files in the worktree that cannot be read: {str(e)[:300]}") from e
    else:
        try:
            for _ in walk(upper):   # open every folder the step closed
                pass
            if keep:
                fresh(keep)
                r["kept"] = harvest(upper, Path(keep))
            if r.get("kept"):
                try:
                    pair_diffs(Path(keep))
                except Exception as e:   # a report is help, never a check failure
                    (Path(keep) / "pair-diff.error").write_text(f"{type(e).__name__}: {e}")
        except OSError as e:
            raise BuildError(f"a step left files that cannot be read: {str(e)[:300]}") from e
        finally:
            rm_tree(layer)
    return r


def install(m, wt, out_dir, timeout=900, until=None):
    """Dependency install with the network, install scripts off. Creates the lockfile if there is none. `timeout` is per
    command, `until` one deadline for all of them. A Python project that could run its own code here is refused.

    @relation(SF-BLD-002, scope=function)
    """
    if bad := install_problems(m, wt):
        raise BuildError("; ".join(bad))
    for p in m.get("packages", []):
        if p["tool"] == "uv":   # uv starts the Python of an environment that is there already, and a build step could write to it
            rm_tree(Path(wt) / p.get("dir", ".") / ".venv")
    steps, n = [], itertools.count()

    def step(argv, d):
        left = timeout if until is None else min(timeout, int(until - time.time()))
        if left < 1:
            return {"rc": -9, "seconds": 0, "stdout": "", "stderr": "not run: no time left for the install"}
        return bwrap(argv, wt, d, Path(out_dir) / f"install-{next(n)}", network=True, timeout=left)
    for p in m.get("packages", []):
        d = p.get("dir", ".")
        if p["tool"] == "npm":
            lock = (Path(wt) / d / "package-lock.json").is_file()
            argv = ["npm", "ci" if lock else "install", "--ignore-scripts", "--no-audit", "--no-fund", "--prefer-offline"]
        else:
            argv = ["uv", "lock", "--no-build"]
        r = step(argv, d)
        if p["tool"] == "npm" and lock and r["rc"] != 0 and "in sync" in (r["stdout"] + r["stderr"]):
            # the manifest gained a dependency the lock does not have: refresh the lock (scripts still off)
            r = step(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", "--prefer-offline"], d)
        if p["tool"] == "uv" and r["rc"] == 0:
            r = step(["uv", "sync", "--no-build", "--no-install-project", "--frozen"], d)
        steps.append({"name": f"install {d} ({p['tool']})", "group": "install", **_short(r)})
    return steps


PLACEHOLDER = "The README is written with the release."
BUILD_WITH_README = (f"import os, sys\nif not os.path.lexists('{README}'): open('{README}', 'w').write('{PLACEHOLDER}')\n"
                     "os.execvp(sys.argv[1], sys.argv[1:])")


def wheel_argv(python, to, readme):
    """Build the wheel without network. A readme that only the release writes is replaced by a line until then: it is written
    beside the source, which in a check is a throw-away overlay."""
    argv = ["uv", "build", "--wheel", "--no-build-isolation", "--python", python, "--out-dir", to]
    return ["python3", "-I", "-c", BUILD_WITH_README, *argv] if readme == README else argv


def lost_commands(w, mods):
    """The commands whose module the wheel does not hold. Raises BuildError for a file that is no wheel."""
    try:
        with zipfile.ZipFile(w) as z:
            names = z.namelist()
    except (zipfile.BadZipFile, OSError) as e:
        raise BuildError(f"the wheel cannot be read: {e}") from e
    return sorted(k for k, v in mods.items() if not any(n.startswith((x + ".", x + "/__init__.")) for n in names for x in [v.split(":")[0].replace(".", "/")]))


RUNTIME_SYNC = ["uv", "sync", "--no-build", "--no-install-project", "--frozen", "--no-default-groups"]


def runtime_env(m, wt, out_dir):
    """Part of the install, with the network: the fresh environment of a package, with its locked runtime dependencies and
    without its development tools. It lies outside of the worktree, with only pyproject.toml and the lock beside it.

    @relation(SF-BLD-002, SF-BLD-016, scope=function)
    """
    p = packaged(m)
    if not p:
        return []
    if not (Path(wt) / p.get("dir", ".") / "uv.lock").is_file():
        return [{"name": "install runtime dependencies of the package", "group": "install", "rc": 1, "seconds": 0, "tail": "uv wrote no uv.lock beside pyproject.toml"}]
    home = fresh(Path(out_dir) / "installed")
    for f in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(Path(wt) / p.get("dir", ".") / f, home / f)
    r = bwrap(RUNTIME_SYNC, home, ".", Path(out_dir) / "install-runtime", network=True)
    return [{"name": "install runtime dependencies of the package", "group": "install", **_short(r)}]


def source_copy(m, wt, out_dir):
    """What the wheel is built from: the files that git keeps, and the environment as it was installed. Taken before any build
    step runs, so nothing that a step writes can come into the wheel.

    @relation(SF-BLD-016, scope=function)
    """
    if not (p := packaged(m)):
        return
    to, home = fresh(Path(out_dir) / "source"), p.get("dir", ".")
    kept = set(git_z(wt, "ls-files", "--cached")) - set(git_z(wt, "ls-files", "--cached", "--ignored", "--exclude-standard"))
    for f, (mode, blob) in worktree_files(wt).items():
        if f in kept and not {".git", ".venv", ".."} & set(Path(f).parts):
            (to / f).parent.mkdir(parents=True, exist_ok=True)
            if mode == "120000":
                os.symlink(os.fsdecode(blob), to / f)
            else:
                (to / f).write_bytes(blob)
                (to / f).chmod(0o755 if mode == "100755" else 0o644)
    subprocess.run(["cp", "-a", "--reflink=auto", str(Path(wt) / home / ".venv"), str(to / home / ".venv")], check=True, capture_output=True)


def foreign(w, src, wt, p, scopes):
    """What the wheel holds that no work package wrote: a stub from the tests, the documents or a build hook is not the product."""
    ours = {hashlib.sha256((src / f).read_bytes()).hexdigest() for f in git_z(wt, "ls-files", "--cached") if any(db.seg_match(f, g) for g in scopes) and plain(src / f)}
    out, entry = [], None
    try:
        with zipfile.ZipFile(w) as z:
            if sum(i.file_size for i in z.infolist()) > 1 << 30:
                return ["(more than 1 GB)"]
            for i in z.infolist():
                info = re.fullmatch(r"[^/]+\.dist-info/(.+)", i.filename)
                if info and info.group(1) == "entry_points.txt":
                    entry = z.read(i).decode(errors="replace")
                if not i.is_dir() and (".." in i.filename.split("/") or not info and hashlib.sha256(z.read(i)).hexdigest() not in ours):
                    out.append(i.filename)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as e:
        raise BuildError(f"the wheel cannot be read: {e}") from e
    said = dict(re.findall(r"(?m)^\s*([^\s=\[#]+)\s*=\s*(\S+)\s*$", (entry or "").partition("[console_scripts]")[2].partition("\n[")[0]))
    return out + [f"the command {k}, which starts {said.get(k)}" for k, v in scripts(wt, p).items() if said.get(k) != v]


def made_without_product(m, wt, out_dir, scopes):
    """The files of `built`, and other ignored files that a build step left among the code of the work packages: is each made from
    the product? The build runs once more on a copy without that code. A file that comes out the same is not the product.

    @relation(SF-BLD-007, scope=function)
    """
    sm = m.get("smoke") or {}
    if "commands" not in sm or packaged(m) or not m.get("build"):
        return []
    inside, top = lambda f: any(db.seg_match(f, g) for g in scopes), fresh(Path(out_dir) / "without-product")
    built, copy = [os.path.normpath(f) for f in sm.get("built", [])], top / "tree"
    loose = [f for f in git_z(wt, "ls-files", "--others", "--ignored", "--exclude-standard") if inside(f) and f not in built
             and not {"node_modules", ".venv", "__pycache__"} & set(Path(f).parts)]
    res = {"name": "build without the product", "group": "package", "rc": 0, "seconds": 0, "tail": ""}
    if loose:
        return [{**res, "rc": 1, "tail": f"a build step wrote these files among the code, and `built` does not name them: {loose[:10]}"}]
    if not built:
        return []
    subprocess.run(["cp", "-a", "--reflink=auto", str(wt), str(copy)], check=True, capture_output=True)
    rm_tree(copy / ".git") if (copy / ".git").is_dir() else (copy / ".git").unlink(missing_ok=True)
    (copy / ".git").write_text("gitdir: /none\n")
    for f in [*built, *filter(inside, git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard"))]:
        if os.path.lexists(copy / f):
            rm_tree(copy / f) if (copy / f).is_dir() else (copy / f).unlink()
    t0 = time.time()
    run_group(m, "build", copy, top / "out")
    same = [f for f in built if plain(copy / f) and plain(Path(wt) / f) and (copy / f).read_bytes() == (Path(wt) / f).read_bytes()]
    rm_tree(top)
    return [{**res, "rc": int(bool(same)), "seconds": round(time.time() - t0, 1),
             "tail": f"these files come out the same without any code of the work packages, so they are not the product: {same}" if same else "the built files need the code of the work packages"}]


def probe_backend(m, wt, out_dir):
    """Can the build backend build a wheel from this pyproject.toml without the network, with the commands in it? Tried in the
    design stage with empty modules, because the file is frozen later: a missing backend or another module name would block every build.

    @relation(SF-BLD-016, scope=function)
    """
    p = packaged(m)
    job, home = fresh(Path(out_dir) / "backend-job"), Path(wt) / p.get("dir", ".")
    lic = pyproject(wt, p, "project").get("license")
    named = [home / lic["file"]] if isinstance(lic, dict) and "file" in lic else []
    for f in [home / "pyproject.toml", *named, *(f for g in strings(pyproject(wt, p, "project").get("license-files")) for f in home.glob(g))]:
        if plain(f):
            (job / f.relative_to(home)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, job / f.relative_to(home))
    for v in scripts(wt, p).values():
        parts = v.split(":")[0].split(".")
        for i in range(1, max(2, len(parts))):
            d = job / "src" / "/".join(parts[:i])
            d.mkdir(parents=True, exist_ok=True)
            (d / "__init__.py").touch()
        if len(parts) > 1:
            (job / "src" / ("/".join(parts) + ".py")).touch()
    copy = "import shutil, subprocess, sys; shutil.copytree('/job', '/tmp/p'); sys.exit(subprocess.run(sys.argv[1:], cwd='/tmp/p').returncode)"
    r = bwrap(["python3", "-I", "-c", copy, *wheel_argv(os.path.normpath(f"/work/{p.get('dir', '.')}/.venv/bin/python"), "/out", pyproject(wt, p, "project").get("readme"))],
              wt, ".", Path(out_dir) / "backend", overlay=True, job=job)
    s, w = {"name": "build backend without network", "group": "package", **_short(r)}, wheel(out_dir, "backend")
    if s["rc"] == 0 and (not w or lost_commands(w, scripts(wt, p))):
        s.update(rc=1, tail="the wheel does not hold the modules of [project.scripts] from src/: the module needs the name of the project, or the build backend its setting")
    return s


def wheel(out_dir, folder="package"):
    """The one wheel of this check, or None."""
    found = [f for f in sorted((Path(out_dir) / folder).glob("*.whl")) if plain(f)]
    return found[0] if len(found) == 1 else None


def package(m, wt, out_dir, scopes):
    """Build the wheel from the checked files and install it into the fresh environment, both without the network.

    @relation(SF-BLD-016, scope=function)
    """
    p, out = packaged(m), Path(out_dir)
    r = bwrap(wheel_argv(".venv/bin/python", "/out", pyproject(wt, p, "project").get("readme")), out / "source", p.get("dir", "."), out / "package", overlay=True)
    steps, w = [{"name": "package: build the wheel", "group": "package", **_short(r)}], wheel(out)
    if r["rc"] != 0 or not w:
        steps[0]["rc"] = r["rc"] or 1
        steps[0]["tail"] += "" if w else "\nthe build left no single wheel"
        return steps
    if gone := lost_commands(w, scripts(wt, p)):
        steps[0].update(rc=1, tail=f"the wheel does not hold the module of these commands: {gone}")
        return steps
    if odd := foreign(w, out / "source", wt, p, scopes):
        steps[0].update(rc=1, tail=f"the wheel holds what no work package wrote: {odd[:10]}")
        return steps
    job = fresh(out / "wheel-job")
    shutil.copyfile(w, job / w.name)
    for name, argv in (("install the wheel", ["uv", "pip", "install", "--no-deps", "--python", ".venv/bin/python", f"/job/{w.name}"]),
                       ("dependencies", ["uv", "pip", "check", "--python", ".venv/bin/python"])):
        r = bwrap(argv, out / "installed", ".", out / f"package-{name.split()[0]}", job=job)
        steps.append({"name": f"package: {name}", "group": "package", **_short(r)})
        if r["rc"] != 0:
            break
    return steps


def _short(r):
    tail = (r["stdout"][-1500:] + "\n" + r["stderr"][-2500:]).strip()
    return {"rc": r["rc"], "seconds": r["seconds"], "tail": tail}


def fill(argv, **kw):
    return [a.replace("{report}", kw.get("report", "")).replace("{port}", str(kw.get("port", SMOKE_PORT))) for a in argv]


RERUN_S = 7200       # all reruns of one check: the task limits in pack.py hold a check and this
REPORT_MB = 20       # a larger test report is not read: parsing takes many times its size in memory
BROKEN_RUN = 40      # a check with this many failures (the list is full) is a broken run: it says nothing about one case
MAX_STEP_S = 3600   # a large browser suite takes 25-30 min; the limit must not sit on its normal duration


def step_failed(step_out):
    """Failing cases of one test step (from its own folder): (failed, total)."""
    cases = junit_dir(Path(step_out))
    return sum(c["status"] in ("failed", "error") for c in cases), len(cases)


def run_group(m, group, wt, out_dir, only=None, stop_dead=False, until=None, printed=False):
    """`only`: the step names to run (a focused fix-round check); None runs every step. `stop_dead`: stop after a test
    step in which no case passed (a broken harness or service fails every later step the same way). `until`: a time after
    which no step starts or goes on (a self-run). Each step gets its own output folder: a check or build step cannot plant a test report, and the runner
    reads a test report only from the folder of the step that wrote it, only if it was written during that step.
    `printed`: pytest also reports what passing tests print (a self-run; in a check it could make the report too large).
    @relation(SF-BLD-003, scope=function)
    """
    steps = []
    for i, s in enumerate(m.get(group, [])):
        if only is not None and f"{group}: {s.get('name', i)}" not in only:
            continue
        left = MAX_STEP_S if until is None else int(until - time.time())
        if left < 1:
            steps.append({"name": f"{group}: {s.get('name', i)}", "group": group, "rc": None, "seconds": 0, "tail": "not run: no time left"})
            continue
        step_out = fresh(Path(out_dir) / f"{group}-{i}")
        kept = Path(out_dir) / "kept" / f"{group}-{i}"   # beside the step's folder, not in it
        t0 = time.time()
        b = browser()
        envs = {k: str(v) for k, v in (s.get("env") or {}).items()}
        if b and group == "tests":   # UI tests (playwright-core) use the runner's headless browser; nothing is downloaded
            envs.setdefault("FACTORY_BROWSER", "/opt/browser/chrome-headless-shell")
        if printed and group == "tests":
            envs.setdefault("PYTEST_ADDOPTS", "-o junit_logging=system-out")
        argv = fill(s["run"], report="/out/report.xml")
        if group == "tests" and argv[0] == "node" and "--test" in argv:   # a streaming progress log: a hang names its test
            argv = argv[:1] + ["--test-reporter=tap", "--test-reporter-destination=/out/progress.tap"] + argv[1:]
        r = bwrap(argv, wt, s.get("dir", "."), step_out,
                  env=envs, timeout=min(int(s.get("timeout_s", MAX_STEP_S)), MAX_STEP_S, left),
                  overlay=group != "build",   # only build output (dist/, ignored) stays for the smoke start
                  browser_dir=Path(b).parent if (b and group == "tests") else None,
                  keep=kept if group == "tests" else None)
        rep = step_out / "report.xml"
        st = {"name": f"{group}: {s.get('name', i)}", "group": group, **_short(r)}
        if group == "checks":
            st["text"] = r.get("text")   # for suite_errors, in no record: a type checker says more than the tail holds
        prog = step_out / "progress.tap"
        if r["rc"] != 0 and plain(prog):   # where the run stood when it ended (the newest tests, a hang last)
            lines = [l for l in prog.read_text(errors="replace").splitlines() if l.strip().startswith(("ok", "not ok", "# Subtest"))]
            st["tail"] = (st["tail"] + "\nprogress (last tests):\n" + "\n".join(lines[-25:]))[-5000:]
        if group == "tests":
            st["report"] = str(rep)
            st["report_ok"] = plain(rep, REPORT_MB) and rep.stat().st_mtime >= t0 - 1
            st["failed"], st["cases"] = step_failed(step_out)
            if r.get("kept"):
                st["kept"] = str(kept)   # files the step wrote (screens, reports): evidence for the fix round
        steps.append(st)
        if stop_dead and group == "tests" and r["rc"] != 0 and st["failed"] >= st["cases"]:
            break
    return steps


TAP_RX = re.compile(r"^(ok|not ok) \d+ - (.*?)(?:\s+#\s*(SKIP|TODO).*)?$")


def tap_cases(path):
    """Top-level results from a TAP progress log: the partial result of a step that ended without its report."""
    out = []
    for line in Path(path).read_text(errors="replace").splitlines():
        m = TAP_RX.match(line)
        if m:
            st = "skipped" if m.group(3) else ("passed" if m.group(1) == "ok" else "failed")
            out.append({"name": m.group(2).strip(), "status": st, "message": "" if st != "failed" else "(from the progress log)",
                        "seconds": 0.0, "partial": True})
    return out


def junit(out_dir):
    """Per-test results from the report of each test step (tests-<i>/report.xml); for a step that ended without its
    report (killed at its time limit), the partial results of its progress log.

    @relation(SF-BLD-003, scope=function)
    """
    cases = []
    for d in sorted(Path(out_dir).glob("tests-*")):
        cases += [dict(c, step=d.name) for c in junit_dir(d)]
    return cases


PYTEST_HEAD = re.compile(r"^-+ Captured \w+ -+$", re.M)


def junit_dir(d):
    """The cases of one step folder: its JUnit report, or the progress log of a step killed before writing it."""
    f, prog = d / "report.xml", d / "progress.tap"
    root = None
    if plain(f, 1 << 20) and not plain(f, REPORT_MB):
        return [{"name": f"(report {d.name}/report.xml is larger than {REPORT_MB} MB: not read)", "status": "error", "message": ""}]
    if plain(f):
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError as e:   # a reporter killed mid-run leaves a truncated file
            if not plain(prog):
                return [{"name": f"(report {d.name}/report.xml does not parse: {e})", "status": "error", "message": ""}]
    if root is None:
        return tap_cases(prog) if plain(prog) else []
    cases = []
    for tc in root.iter("testcase"):
        name = " ".join(x for x in (tc.get("classname"), tc.get("name")) if x)
        try:
            secs = float(tc.get("time") or 0)
        except ValueError:
            secs = 0.0
        st, msg = "passed", ""
        for child in tc:
            if child.tag in ("failure", "error"):
                st, msg = ("failed" if child.tag == "failure" else "error"), (child.get("message") or child.text or "")[:6000]
                break
            if child.tag == "skipped":
                st = "skipped"
        said = PYTEST_HEAD.sub("", "\n".join(c.text or "" for c in tc if c.tag == "system-out")).strip() if st == "passed" else ""
        cases.append({"name": name, "title": tc.get("name") or "", "status": st, "message": msg, "seconds": round(secs, 2), **({"printed": said[:2000]} if said else {})})
    return cases


def code_hash(wt, skip=()):
    """One hash over the worktree's files (paths and content; ignored files and the globs in `skip` left out): two test
    runs with the same hash ran on the same code and the same suite.

    @relation(SF-BLD-012, scope=function)
    """
    return tree_hash(wt, [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard")
                          if not any(db.seg_match(f, g) for g in skip)])


def tree_hash(wt, files):
    """One hash over the paths and contents of these files of the worktree."""
    h = hashlib.sha256()
    for f in sorted(set(files)):
        p = Path(wt) / f
        if p.is_symlink():
            h.update(os.fsencode(f"{f}\0link {os.readlink(p)}\0"))
        elif p.is_file():
            h.update(os.fsencode(f"{f}\0{hashlib.sha256(p.read_bytes()).hexdigest()}\0"))
    return h.hexdigest()[:16]


def commit_files(repo, commit, only=None):
    """path -> (git mode, content) of a commit, read from the project's own repository without a checkout and without its
    attributes. `only`: globs."""
    from ...core.runner import git_cmd
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
    run = lambda *a, **k: subprocess.run(git_cmd(repo, *a), capture_output=True, check=True, env=env, **k).stdout
    meta, at, out = {}, 0, {}
    for e in run("ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        m, _, path = e.partition(b"\t")
        path = os.fsdecode(path)
        if path and m.split()[1] == b"blob" and (only is None or any(db.seg_match(path, g) for g in only)):
            meta[path] = m.split()
    data = run("cat-file", "--batch", input=b"".join(x[2] + b"\n" for x in meta.values()))
    for f, x in meta.items():
        end = data.index(b"\n", at)
        n = int(data[at:end].split()[2])
        out[f], at = (x[0].decode(), data[end + 1:end + 1 + n]), end + n + 2
    return out


def worktree_files(wt, only=None):
    """The same for a worktree: the files code_hash reads. A file below a link is left out: it lies outside the worktree."""
    wt, out = Path(wt).resolve(), {}
    for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard"):
        p = wt / f
        if not f or only is not None and not any(db.seg_match(f, g) for g in only) or p.parent.resolve() != p.parent:
            continue
        if p.is_symlink():
            out[f] = "120000", os.fsencode(os.readlink(p))
        elif p.is_file():
            out[f] = "100755" if p.stat().st_mode & 0o100 else "100644", p.read_bytes()
    return out


def files_hash(files, skip=()):
    """The code_hash of such files."""
    h = hashlib.sha256()
    for f, (mode, blob) in sorted(files.items()):
        if not any(db.seg_match(f, g) for g in skip):
            h.update(os.fsencode(f + "\0") + (b"link " + blob if mode == "120000" else hashlib.sha256(blob).hexdigest().encode()) + b"\0")
    return h.hexdigest()[:16]


def commit_hash(repo, commit, skip=()):
    """@relation(SF-BLD-013, scope=function)"""
    return files_hash(commit_files(repo, commit), skip)


NOT_ARCHIVED = ["docs/context/**"]   # the environment survey describes the build machine


def write_archive(to, files, code, skip=()):
    """A source archive of exactly these files, without NOT_ARCHIVED. It is not made by `git archive`, which obeys the project's
    .gitattributes: they can leave files out and change others. Then it is read back: with the files left out on purpose it
    must have the checked code hash.

    @relation(SF-BLD-013, scope=function)"""
    kept = {f: x for f, x in files.items() if not any(db.seg_match(f, g) for g in NOT_ARCHIVED)}
    with tarfile.open(to, "w:gz", format=tarfile.PAX_FORMAT) as t:
        for f, (mode, blob) in sorted(kept.items()):
            i = tarfile.TarInfo(f)
            i.mtime, i.mode = int(time.time()), 0o755 if mode == "100755" else 0o644
            if mode == "120000":
                i.type, i.linkname = tarfile.SYMTYPE, os.fsdecode(blob)
            else:
                i.size = len(blob)
            t.addfile(i, io.BytesIO(blob) if i.isreg() else None)
    back = {f: x for f, x in files.items() if f not in kept}
    with tarfile.open(to) as t:
        for i in t:
            back[i.name] = ("120000", os.fsencode(i.linkname)) if i.issym() else ("100644", t.extractfile(i).read())
    if (got := files_hash(back, skip)) != code:
        raise BuildError(f"the source archive holds other files than the check saw (code hash {got}, checked {code})")


def outcomes(cases):
    """(step folder, case name) -> passed or failed, over every case of that name; other results are left out."""
    seen = {}
    for c in cases:
        seen.setdefault((c.get("step"), c["name"]), []).append(c["status"])
    return {k: "failed" if {"failed", "error"} & set(v) else "passed" for k, v in seen.items()
            if {"failed", "error"} & set(v) or set(v) == {"passed"}}


def rerun_failed(m, wt, out_dir, steps, cases):
    """Run each test step with a failing case once more on the unchanged code. Returns its steps and cases. A step that
    ran out of time, and a run with BROKEN_RUN or more failures, is not repeated: that is no unstable case.

    @relation(SF-BLD-012, scope=function)
    """
    n = sum(c["status"] in ("failed", "error") for c in cases)
    names = [s["name"] for s in steps if s["group"] == "tests" and s["rc"] not in (-9, None) and s.get("failed")]
    if not names or n >= BROKEN_RUN:
        return [], []
    out = Path(out_dir) / "rerun"
    again = run_group(m, "tests", wt, out, only=names, until=time.time() + RERUN_S)
    return [dict(s, group="rerun", name=s["name"].replace("tests:", "rerun:", 1)) for s in again], junit(out)


def smoke(m, wt, out_dir):
    """Start the service and run the probe in one sandbox (one network namespace, loopback only).

    @relation(SF-BLD-007, scope=function)
    """
    sm = m.get("smoke")
    if not sm:
        return {"name": "smoke", "group": "smoke", "rc": None, "seconds": 0, "tail": "no smoke step in the manifest"}
    if "commands" in sm:
        return smoke_commands(m, wt, out_dir)
    job = fresh(Path(out_dir) / "smoke-job")   # the driver and its plan: the service can read them, not change them
    (job / "smoke_driver.py").write_text(SMOKE_DRIVER)
    spec = {"start": {"dir": sm["start"].get("dir", "."), "run": fill(sm["start"]["run"]), "env": sm["start"].get("env") or {}},
            "probe": {"dir": sm["probe"].get("dir", "."), "run": fill(sm["probe"]["run"]), "env": sm["probe"].get("env") or {}},
            "port": SMOKE_PORT, "ready_timeout_s": min(int(sm.get("ready_timeout_s", 30)), 90)}
    (job / "smoke.json").write_text(json.dumps(spec))
    r = bwrap(["/usr/bin/python3", "-I", "/job/smoke_driver.py", "/job/smoke.json"], wt, ".", Path(out_dir) / "smoke", timeout=180, overlay=True, job=job)
    return {"name": "smoke", "group": "smoke", **_short(r)}


COMMAND_S = 60


def smoke_commands(m, wt, out_dir):
    """Run the declared commands of a command-line product, one after the other in one sandbox. Those of a package run from the
    installed wheel, in a sandbox without the source tree.

    @relation(SF-BLD-007, SF-BLD-016, scope=function)
    """
    sm, pk, res = m["smoke"], packaged(m), {"name": "smoke", "group": "smoke"}
    ours = {*(git_z(wt, "ls-files", "--cached") if not pk else []), *map(os.path.normpath, sm.get("built", []))}
    gone = [c["run"] for c in sm["commands"] if not pk and not any(f in ours and (Path(wt) / f).is_file() for f in product_paths(sm, c["run"]))]
    if gone:
        return {**res, "rc": 1, "seconds": 0, "tail": f"these commands start no file of the product: {gone}"}
    if sm.get("built") and (kept := [f for f in sm["built"] if git_z(wt, "ls-files", "--cached", "--", f)[:1] not in ([], [""])]):
        return {**res, "rc": 1, "seconds": 0, "tail": f"named as built, but these files are committed: {kept}"}
    job = fresh(Path(out_dir) / "smoke-job")
    (job / "cli_driver.py").write_text(CLI_DRIVER)
    cmds = [{**c, "run": [f"/work/.venv/bin/{c['run'][0]}", *c["run"][1:]] if pk else c["run"]} for c in sm["commands"]]
    (job / "smoke.json").write_text(json.dumps({"dir": "run" if pk else sm.get("dir", "."), "files": sm.get("files", {}), "commands": cmds, "timeout_s": COMMAND_S}))
    r = bwrap(["/usr/bin/python3", "-I", "/job/cli_driver.py", "/job/smoke.json"], Path(out_dir) / "installed" if pk else wt, ".",
              Path(out_dir) / "smoke", timeout=60 + COMMAND_S * len(cmds), overlay=True, job=job)
    return {**res, **_short(r)}


def screens(m, wt, out_dir):
    """Start the service and take the manifest's screenshots with a headless browser, in one sandbox (loopback only).
    Each shot's command prints the URL to open (for example an authenticated deep link) on its last stdout line.
    A shot is taken only when its screen is showing: when the shot (or the screens template, `{name}` filled in) names a
    `ready` CSS selector, or the command prints a line `ready: <selector>` before the URL, the driver waits for that
    element and fails the shot if it never appears; without one it waits until the page stops changing. Two shots with
    different names and byte-identical images fail too: one of them shows the wrong screen.

    @relation(SF-BLD-008, scope=function)
    """
    sc = m.get("screens")
    if not sc:
        return {"name": "screens", "group": "screens", "rc": None, "seconds": 0, "tail": "no screens in the manifest", "files": []}
    b = browser()
    if not b:
        return {"name": "screens", "group": "screens", "rc": 1, "seconds": 0, "tail": "no headless browser on the runner machine", "files": []}
    own, job = Path(out_dir) / "screens", fresh(Path(out_dir) / "screens-job")
    (job / "screens_driver.py").write_text(SCREENS_DRIVER)
    spec = {"start": {"dir": sc["start"].get("dir", "."), "run": fill(sc["start"]["run"]), "env": sc["start"].get("env") or {}},
            "shots": [{"name": x["name"], "dir": x.get("dir", "."), "run": fill(x["run"]), "env": x.get("env") or {},
                       "width": int(x.get("width", 1440)), "height": int(x.get("height", 900)),
                       "wait_ms": min(int(x.get("wait_ms", 4000)), 20000),
                       "ready": x.get("ready") or (sc.get("ready") or "").replace("{name}", x["name"]) or None,
                       "ready_timeout_ms": min(int(x.get("ready_timeout_ms", sc.get("ready_timeout_ms", 15000))), 60000)}
                      for x in sc["shots"][:MAX_SHOTS]],
            "port": SMOKE_PORT, "ready_timeout_s": min(int(sc.get("ready_timeout_s", 30)), 90)}
    n = len(spec["shots"])
    limit = min(3600, 180 + 20 * n)
    spec["budget_s"] = max(limit * 0.7, limit - 300)   # the driver stops taking shots before the sandbox is killed, so its lines survive
    (job / "screens.json").write_text(json.dumps(spec))
    r = bwrap(["/usr/bin/python3", "-u", "-I", "/job/screens_driver.py", "/job/screens.json"], wt, ".", own,
              timeout=limit, overlay=True, browser_dir=Path(b).parent, job=job)

    odd = []

    def pngs(d, names):   # only what the driver writes: product code runs beside it. A link in place of the folder would show pictures of the host
        have = [] if d.is_symlink() else sorted(d.glob("*.png"))
        ok = [p for p in have if p.stem in names and plain(p, MAX_SHOT_MB) and p.stat().st_size > 0]
        odd.extend(p.name for p in have if p not in ok)
        return [str(p) for p in ok]
    files = pngs(own / "screens", {x["name"] for x in spec["shots"]})
    sheets = pngs(own / "sheets", {f"sheet-{k + 1:02d}" for k in range((n + 8) // 9)})
    res = {"name": "screens", "group": "screens", "files": files, "sheets": sheets, **_short(r)}
    if len(sc["shots"]) > MAX_SHOTS:   # a note, not a failure: the frozen manifest cannot be changed by the implementer
        res["note"] = f"the manifest declares {len(sc['shots'])} shots; the first {MAX_SHOTS} were taken"
    gone = sorted({x["name"] for x in spec["shots"]} - {Path(f).stem for f in files}) if r["rc"] == 0 else []   # else the driver names them
    res["problems"] = [*([f"{len(odd)} pictures not taken over (not declared, empty or over {MAX_SHOT_MB} MB): {odd[:5]}"] if odd else []),
                       *([f"declared screenshots without a usable picture: {gone[:20]}"] if gone else [])]
    return res


MAX_SHOTS = 160
MAX_SHOT_MB = 30


SCREENS_DRIVER = r'''
import json, os, socket, subprocess, sys, time
spec = json.load(open(sys.argv[1]))
os.mkdir("/out/screens")
def env(e):
    x = dict(os.environ); x.update({k: str(v).replace("{port}", str(spec["port"])) for k, v in e.items()}); return x
st = spec["start"]
srv = subprocess.Popen(st["run"], cwd=os.path.join("/work", st["dir"]), env=env(st["env"]), stdout=open("/out/screens-server.log", "w"), stderr=subprocess.STDOUT)
t0 = time.time(); up = False
while time.time() - t0 < spec["ready_timeout_s"]:
    if srv.poll() is not None: break
    try:
        socket.create_connection(("127.0.0.1", spec["port"]), timeout=1).close(); up = True; break
    except OSError: time.sleep(0.3)
if not up:
    srv.kill(); print("server did not listen"); print(open("/out/screens-server.log").read()[-2000:]); sys.exit(3)
import base64, hashlib, select
DEADLINE = time.time() + spec.get("budget_s", 1e9)   # past it the remaining shots fail fast, so every line is printed
class CDP:
    """The browser over --remote-debugging-pipe (fd 3 in, fd 4 out, NUL-separated JSON): no driver library needed."""
    def __init__(self):
        r1, w1 = os.pipe(); r2, w2 = os.pipe()
        def pre():
            os.dup2(r1, 3); os.dup2(w2, 4)
        self.p = subprocess.Popen(["/opt/browser/chrome-headless-shell", "--no-sandbox", "--headless", "--disable-gpu", "--hide-scrollbars",
                                   "--remote-debugging-pipe", "about:blank"], pass_fds=(3, 4), preexec_fn=pre,
                                  stdout=subprocess.DEVNULL, stderr=(log := open("/out/screens-browser.log", "a")))
        log.close()   # the child keeps its own copy
        os.close(r1); os.close(w2); self.w, self.r, self.n, self.buf = w1, r2, 0, b""
    def send(self, method, params=None, sid=None, timeout=30):
        self.n += 1; i = self.n; m = {"id": i, "method": method, "params": params or {}}
        if sid: m["sessionId"] = sid
        os.write(self.w, json.dumps(m).encode() + b"\0")
        end = time.time() + timeout
        while time.time() < end:
            while b"\0" not in self.buf:
                if not select.select([self.r], [], [], max(0.0, end - time.time()))[0]:
                    raise TimeoutError(method)
                c = os.read(self.r, 1 << 20)
                if not c: raise RuntimeError("the browser closed")
                self.buf += c
            raw, self.buf = self.buf.split(b"\0", 1); msg = json.loads(raw)
            if msg.get("id") == i:
                if "error" in msg: raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})
        raise TimeoutError(method)
    def js(self, sid, expr, timeout=30):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, sid, timeout)
        return r.get("result", {}).get("value")
    def close(self):
        try: self.send("Browser.close", timeout=5)
        except Exception: pass
        try: self.p.wait(5)
        except Exception:
            self.p.kill()
            try: self.p.wait(5)
            except Exception: pass
        for fd in (self.w, self.r):
            try: os.close(fd)
            except OSError: pass
QUIET = """new Promise(res => { let last = Date.now(); const o = new MutationObserver(() => { last = Date.now(); });
  o.observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  const t0 = Date.now(); (function poll() { if (document.readyState === 'complete' && Date.now() - last > 500 || Date.now() - t0 > %d)
  { o.disconnect(); res(true); } else setTimeout(poll, 100); })(); })"""
SETTLE = "document.fonts.ready.then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true)))))"
def shoot(cdp, sh, url, ready):
    t = cdp.send("Target.createTarget", {"url": "about:blank"})["targetId"]
    try:
        sid = cdp.send("Target.attachToTarget", {"targetId": t, "flatten": True})["sessionId"]
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": sh["width"], "height": sh["height"], "deviceScaleFactor": 1, "mobile": False}, sid)
        cdp.send("Page.navigate", {"url": url}, sid)
        if ready:
            t0, sel = time.time(), json.dumps(ready)
            while True:
                try:
                    if cdp.js(sid, f"!!document.querySelector({sel})", timeout=10):
                        break
                except RuntimeError as e:   # the page navigated (a client redirect) while the check ran: poll again
                    if "browser closed" in str(e):
                        raise
                if time.time() > DEADLINE:
                    return "not taken, the screens step ran out of time"
                if time.time() - t0 > sh["ready_timeout_ms"] / 1000:
                    return f"the ready selector {ready} did not appear within {sh['ready_timeout_ms']} ms (the screen never showed)"
                time.sleep(0.1)
        else:
            cdp.js(sid, QUIET % sh["wait_ms"], timeout=sh["wait_ms"] / 1000 + 30)
        cdp.js(sid, SETTLE)
        png = base64.b64decode(cdp.send("Page.captureScreenshot", {"format": "png"}, sid, 60)["data"])
        open(f"/out/screens/{sh['name']}.png", "wb").write(png)
        return None
    finally:
        try: cdp.send("Target.closeTarget", {"targetId": t}, timeout=10)
        except Exception: pass
bad = 0
cdp = CDP()
for sh in spec["shots"]:
    if time.time() > DEADLINE:
        print(f"shot {sh['name']}: not taken, the screens step ran out of time"); bad += 1; continue
    try:
        p = subprocess.run(sh["run"], cwd=os.path.join("/work", sh["dir"]), env=env(sh["env"]), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        print(f"shot {sh['name']}: its command did not finish within 60 s"); bad += 1; continue
    lines = [l.strip() for l in p.stdout.splitlines() if l.strip()]
    url = lines[-1] if lines else ""
    ready = sh.get("ready") or next((l[6:].strip() for l in reversed(lines[:-1]) if l.startswith("ready:")), None)
    if p.returncode != 0 or not url.startswith("http://127.0.0.1"):
        print(f"shot {sh['name']}: the command gave no loopback URL (exit {p.returncode}): {p.stderr[-300:]}"); bad += 1; continue
    if time.time() > DEADLINE:
        print(f"shot {sh['name']}: not taken, the screens step ran out of time"); bad += 1; continue
    try:
        err = shoot(cdp, sh, url, ready)
    except Exception as e:
        err = f"the browser failed: {type(e).__name__}: {str(e)[:300]}"
        cdp.close(); cdp = CDP()
    if err:
        print(f"shot {sh['name']}: {err}"); bad += 1
    else:
        print(f"shot {sh['name']}: ok" + (f" (ready {ready})" if ready else " (page settled)"))
cdp.close()
seen = {}
for f in sorted(os.listdir("/out/screens")):
    if f.endswith(".png"):
        seen.setdefault(hashlib.sha256(open(f"/out/screens/{f}", "rb").read()).hexdigest(), []).append(f[:-4])
for names in seen.values():
    if len(names) > 1:
        print(f"shots {', '.join(names)}: byte-identical images under different names (one of them shows the wrong screen)"); bad += 1
srv.terminate()
try: srv.wait(5)
except Exception: srv.kill()
# contact sheets: 3x3 labelled thumbnails per sheet, so a reviewer sees every screen at once
import html as _h
os.makedirs("/out/sheets", exist_ok=True)
shots = sorted(f for f in os.listdir("/out/screens") if f.endswith(".png"))
for k in range(0, len(shots), 9):
    cells = "".join(f"<figure><img src='file:///out/screens/{f}'><figcaption>{_h.escape(f)}</figcaption></figure>" for f in shots[k:k + 9])
    page = ("<html><head><style>body{margin:0;background:#777;font:14px sans-serif}main{display:grid;grid-template-columns:repeat(3,1fr);"
            "gap:10px;padding:10px}figure{margin:0;background:#fff}img{width:100%;display:block}figcaption{padding:4px 6px}</style></head>"
            f"<body><main>{cells}</main></body></html>")
    hp = f"/out/sheets/sheet-{k // 9 + 1:02d}.html"
    open(hp, "w").write(page)
    subprocess.run(["/opt/browser/chrome-headless-shell", "--no-sandbox", "--headless", "--disable-gpu", "--hide-scrollbars",
                    "--allow-file-access-from-files", "--window-size=1800,1250", "--virtual-time-budget=3000",
                    f"--screenshot=/out/sheets/sheet-{k // 9 + 1:02d}.png", "file://" + hp], capture_output=True, timeout=90)
sys.exit(1 if bad else 0)
'''


SMOKE_DRIVER = r'''
import json, os, socket, subprocess, sys, time
spec = json.load(open(sys.argv[1]))
def env(e):
    x = dict(os.environ); x.update({k: str(v).replace("{port}", str(spec["port"])) for k, v in e.items()}); return x
st = spec["start"]
srv = subprocess.Popen(st["run"], cwd=os.path.join("/work", st["dir"]), env=env(st["env"]), stdout=open("/out/smoke-server.log", "w"), stderr=subprocess.STDOUT)
t0 = time.time(); up = False
while time.time() - t0 < spec["ready_timeout_s"]:
    if srv.poll() is not None: break
    try:
        socket.create_connection(("127.0.0.1", spec["port"]), timeout=1).close(); up = True; break
    except OSError: time.sleep(0.3)
if not up:
    srv.kill(); print("server did not listen on port", spec["port"], "exit", srv.poll()); print(open("/out/smoke-server.log").read()[-3000:]); sys.exit(3)
pr = spec["probe"]
p = subprocess.run(pr["run"], cwd=os.path.join("/work", pr["dir"]), env=env(pr["env"]), capture_output=True, text=True, timeout=120)
print(p.stdout[-3000:]); print(p.stderr[-3000:], file=sys.stderr)
srv.terminate()
try: srv.wait(5)
except Exception: srv.kill()
sys.exit(p.returncode)
'''


CLI_DRIVER = r'''
import json, os, subprocess, sys, tempfile
spec = json.load(open(sys.argv[1]))
os.makedirs(os.path.join("/work", spec["dir"]), exist_ok=True); os.chdir(os.path.join("/work", spec["dir"]))
def stop(why): print(why, flush=True); sys.exit(1)
for f, text in spec["files"].items():
    if os.path.lexists(f): stop(f"the smoke file {f} would replace a file of the product")
    os.makedirs(os.path.dirname(f) or ".", exist_ok=True); open(f, "w").write(text)
def state(f):
    try: s = os.stat(f)
    except OSError: return None
    return s.st_ino, s.st_size, s.st_mtime_ns
def head(f): return open(f, "rb").read(1 << 22).decode(errors="replace")
for c in spec["commands"]:
    line, want, bad = " ".join([os.path.basename(c["run"][0]), *c["run"][1:]]), c.get("file"), []
    before = state(want["path"]) if want else None
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/o", "wb") as o, open(d + "/e", "wb") as e:
            try: rc = subprocess.run(c["run"], env=dict(os.environ, **{k: str(v) for k, v in (c.get("env") or {}).items()}), stdin=subprocess.DEVNULL, stdout=o, stderr=e, timeout=spec["timeout_s"]).returncode
            except subprocess.TimeoutExpired: rc = f"none after {spec['timeout_s']} s"
            except OSError as x: rc = f"none, it did not start ({x})"
        got = {"stdout": head(d + "/o"), "stderr": head(d + "/e")}
    if rc != c.get("exit", 0): bad.append(f"exit {rc}, expected {c.get('exit', 0)}")
    bad += [f"{k} does not hold {c[k]!r}" for k in got if k in c and c[k] not in got[k]]
    if "Traceback (most recent call last)" in got["stderr"] or rc and any(l.startswith("Node.js v") for l in got["stderr"].splitlines()): bad.append("the command crashed: an uncaught error on stderr" + (". A file that git ignores or that a build step makes never enters the package: put it under git" if "No module named" in got["stderr"] else ""))
    if want and (not os.path.isfile(want["path"]) or state(want["path"]) == before): bad.append(f"the command did not write the file {want['path']}")
    elif want and want.get("text", "") not in head(want["path"]): bad.append(f"the file {want['path']} does not hold {want['text']!r}")
    if bad: stop(f"{line}: {'; '.join(bad)}\nstdout: {got['stdout'][-600:]}\nstderr: {got['stderr'][-600:]}")
    print(f"{line}: ok (exit {rc})", flush=True)
'''


def req_matrix(cases, wanted):
    """Requirement -> tests whose name cites it, and whether all of them passed.

    @relation(SF-BLD-003, scope=function)
    """
    out = {}
    for rid in wanted:
        mine = [c for c in cases if rid in case_reqs(c)]
        out[rid] = {"tests": len(mine), "passed": sum(c["status"] == "passed" for c in mine),
                    "failed": [c["name"] for c in mine if c["status"] in ("failed", "error")][:5],
                    "skipped": sum(c["status"] == "skipped" for c in mine),
                    "ok": bool(mine) and all(c["status"] == "passed" for c in mine)}   # a skipped test verifies nothing
    return out


def static_wp_refs(wt, files):
    refs = {}
    for f in files:
        try:
            for w in wp_ids((Path(wt) / f).read_text(errors="replace")):
                refs.setdefault(w, []).append(f)
        except OSError:
            pass
    return refs


def static_refs(wt, globs):
    """REQ ids cited in the test files (by path glob), from the files, not from the author's report."""
    from ...core.db import seg_match
    files = [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard")
             if f and any(seg_match(f, g) for g in globs)]
    refs = {}
    for f in files:
        try:
            for rid in req_ids((Path(wt) / f).read_text(errors="replace")):
                refs.setdefault(rid, []).append(f)
        except OSError:
            pass
    return files, refs


def python_licences(venv):
    """Licence of every Python package installed in this environment: its expression, else its short licence field and classifiers."""
    out = {}
    for f in sorted(Path(venv).glob("lib/python*/site-packages/*.dist-info/METADATA")):
        if not plain(f, 5):
            continue
        h = HeaderParser().parsestr(f.read_text(errors="replace"))
        first, *rest = (h.get("License") or "").strip().split("\n")   # some packages put the whole text here
        field = " ".join([first[:200], *(x.strip()[:40] for x in rest[:1] if x.strip().lower().startswith("version"))])
        classes = [c.split("::")[-1].strip() for c in h.get_all("Classifier") or [] if c.startswith("License ::")]
        out[h.get("Name") or f.parent.name] = h.get("License-Expression") or "; ".join(x for x in (field, *classes) if x) or "unknown"
    return out


LONG_NAMES = [(re.compile(rf"(?i)\b(gnu\s+)?{x}"), y) for x, y in (
    (r"affero\s+(general\s+public\s+licen[sc]e|gpl)", "AGPL"), (r"(lesser|library)(\s+or\s+(lesser|library))?\s+(general\s+public\s+licen[sc]e|gpl)", "LGPL"),
    (r"general\s+public\s+licen[sc]e", "GPL"), (r"server\s+side\s+public\s+licen[sc]e", "SSPL"), (r"business\s+source\s+licen[sc]e", "BUSL"))]


def banned_python(seen):
    """Python packages write a licence in many ways: they are brought to the short names, which BANNED_LICENCES knows."""
    def short(s):
        for rx, name in LONG_NAMES:
            s = rx.sub(name, s)
        return re.sub(r"(?i)\b([AL]?GPL|SSPL|BUSL)[\s,(>=-]*(?:version|v\.?)?[\s-]*(\d)", r"\1-\2", s)
    return [f"{k}: {v}" for k, v in seen.items() if BANNED_LICENCES.search(short(v))]


def licences(wt, m):
    """Licence of every installed npm package (from node_modules) and Python package (from .venv), flagged when it is on the
    banned list. For a Python project without `package` only the design check does that: its design may be older than this rule.

    @relation(SF-BLD-017, scope=function)
    """
    seen, banned = {}, []
    for p in m.get("packages", []):
        if p["tool"] == "uv":
            mine = python_licences(Path(wt) / p.get("dir", ".") / ".venv")
            seen.update(mine)
            banned += banned_python(mine) if p.get("package") else []
            continue
        nm = Path(wt) / p.get("dir", ".") / "node_modules"
        for pj in list(nm.glob("*/package.json")) + list(nm.glob("@*/*/package.json")):
            try:
                d = json.loads(pj.read_text())
            except Exception:
                continue
            lic = d.get("license") if isinstance(d.get("license"), str) else json.dumps(d.get("license"))
            seen[d.get("name", pj.parent.name)] = lic
            if lic and BANNED_LICENCES.search(lic):
                banned.append(f"{d.get('name')}: {lic}")
    return seen, banned


def summary(steps):
    return [{k: s[k] for k in ("name", "group", "rc", "seconds", "tail", "failed", "cases", "kept", "excused") if k in s} for s in steps]


QUIET_WAIT_S = int(os.environ.get("FACTORY_QUIET_WAIT_S", "120"))   # tests of the factory set 0


def wait_quiet(max_s=QUIET_WAIT_S):
    """Timing-sensitive tests (render and latency budgets) are meaningless on a saturated machine: wait until the
    1-minute load is under 3/4 of the cores, at most max_s. Returns the load seen and how long it waited."""
    cores = os.cpu_count() or 1
    t0 = time.time()
    while True:
        load = os.getloadavg()[0]
        if load < 0.75 * cores or time.time() - t0 >= max_s:
            return {"load_1m": round(load, 1), "cores": cores, "waited_s": round(time.time() - t0), "quiet": load < 0.75 * cores}
        time.sleep(30)


def full_run(wt, out_dir, with_smoke=False, with_build=False, only_tests=None, stop_dead=False, scopes=()):
    """Install, checks, (build), tests, (smoke). Returns steps, test cases and the manifest. `scopes`: where the work packages write.
    `only_tests`: run only these test steps (a focused check); None runs them all."""
    m = load_manifest(wt)
    probs = manifest_problems(m, wt)
    if probs:
        raise BuildError("; ".join(probs))
    steps = install(m, wt, out_dir)
    if with_smoke and all(s["rc"] == 0 for s in steps):
        steps += runtime_env(m, wt, out_dir)
        source_copy(m, wt, out_dir)
    if any(s["rc"] != 0 for s in steps):
        return m, steps, []
    steps += run_group(m, "checks", wt, out_dir)
    if with_build:
        steps += run_group(m, "build", wt, out_dir)
    q = wait_quiet()
    steps.append({"name": "machine load before tests", "group": "env", "rc": 0, "seconds": q["waited_s"],
                  "tail": f"1-min load {q['load_1m']} on {q['cores']} cores after waiting {q['waited_s']} s"
                          + ("" if q["quiet"] else ": still busy, timing budgets in the tests may fail for this reason")})
    steps += run_group(m, "tests", wt, out_dir, only=only_tests, stop_dead=stop_dead)
    cases = junit(out_dir)
    if with_smoke:
        made = package(m, wt, out_dir, scopes) if packaged(m) else made_without_product(m, wt, out_dir, scopes)
        steps += made
        steps.append(smoke(m, wt, out_dir) if all(s["rc"] == 0 for s in made) else
                     {"name": "smoke", "group": "smoke", "rc": 1, "seconds": 0, "tail": "not run: the package or the build failed its check"})
        if made:
            rm_tree(Path(out_dir) / "installed")
            rm_tree(Path(out_dir) / "source")
    return m, steps, cases


# Product code that reaches into the test harness or the report folder (a frozen test can be made to pass by
# patching assert inside the product). Scanned in the work-package scopes, never in the test globs.
TAMPER_RX = re.compile(r"""(['"](node:)?(test|assert(/strict)?)['"]|\bimport\s+(pytest|unittest|_pytest)\b|\bfrom\s+(pytest|unittest|_pytest)\b|"""
                       r"""['"]/out(/|['"])|junit|report\.xml|--test-reporter|getBuiltinModule|createRequire)""")
TAMPER_FILES = re.compile(r"(^|/)(conftest\.py|sitecustomize\.py|usercustomize\.py|[^/]*\.pth|pytest\.ini|\.pytest\.ini|tox\.ini|setup\.cfg)$")


def tamper_scan(wt, scopes, test_globs):
    """@relation(SF-BLD-006, scope=function)"""
    from ...core.db import seg_match
    hits = []
    files = [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard") if f]
    for f in files:
        if not any(seg_match(f, g) for g in scopes) or any(seg_match(f, g) for g in test_globs):
            continue
        if TAMPER_FILES.search(f):
            hits.append(f"{f}: interpreter or test-runner hook file in product code")
            continue
        if not f.endswith((".ts", ".tsx", ".js", ".mjs", ".cjs", ".py", ".mts", ".cts")) or not (Path(wt) / f).is_file():   # a pipe would hang the check
            continue
        try:
            for n, line in enumerate((Path(wt) / f).read_text(errors="replace").splitlines(), 1):
                if TAMPER_RX.search(line):
                    hits.append(f"{f}:{n}: {line.strip()[:120]}")
        except OSError:
            pass
    return hits


TEST_FILE_RX = re.compile(r"(\.(test|spec)\.[cm]?[jt]sx?$|[-_]test\.[cm]?[jt]sx?$|(^|/)test-[^/]*\.[cm]?[jt]sx?$|(^|/)test_[^/]*\.py$|_test\.py$"
                          r"|(^|/)tests?/(?!.*(fixture|helper|conftest))[^/]*\.[cm]?[jt]sx?$)")
COMMENT_RX = re.compile(r"^\s*(//|#|\*|/\*)")
TEST_DECL_RX = re.compile(r"(^|[^\w.])(test|it)\s*\(\s*[`'\"]|^\s*(async\s+)?def\s+test_\w*\s*\(", re.M)
SKIP_RX = re.compile(r"\b(test|it|describe)\.(skip|todo)\b|\{\s*(skip|todo)\s*:\s*(true|[\x22\x27])|pytest\.mark\.(skip|xfail)(?![a-z])|@unittest\.skip")


def declared_tests(wt, files):
    """Test declarations in the frozen test files (a floor for the number of cases a green run must report),
    and declarations that skip.
    @relation(SF-BLD-003, scope=function)
    """
    n, skips = 0, []
    for f in files:
        if not TEST_FILE_RX.search(f):   # fixtures, helpers and conftest declare no test cases
            continue
        try:
            t = "\n".join(l for l in (Path(wt) / f).read_text(errors="replace").splitlines() if not COMMENT_RX.match(l))
        except OSError:
            continue
        n += len(TEST_DECL_RX.findall(t))
        skips += [f"{f}: {m.group(0)}" for m in SKIP_RX.finditer(t)]
    return n, skips


# ---- fixed test ids (projects with pack.test_ids) ---------------------------------------------------------------------
# A line `@test TST-0042 REQ-014 WP-03` in a comment of the test file declares the id and holds its links. The test's name
# carries the id, because the name is all a JUnit report of any test runner gives back: `TST-0042 rejects ...`, or
# `test_tst_0042_rejects_...` in Python. A repeated case adds its parameter: `TST-0042[no-key] ...`, pytest's own `[no-key]`.

MARK_RX = re.compile(r"^\s*(?://|#|\*|/\*+)\s*@test\s+TST-(\d{4})\b(.*)$")
TID_RX = re.compile(r"(?i)(?<![a-z0-9])tst[-_](\d{4})(?!\d)(?:\[([^\]]*)\])?")
DECL_NAME_RX = re.compile(r"(?:^|[^\w.])(?:test|it)\s*\(\s*([`'\"])(.*?)\1|^\s*(?:async\s+)?def\s+(test_\w*)\s*\(([^)]*)", re.M)


def test_marks(wt, globs):
    """The tests the files under the test globs declare, and what is wrong with the declarations: (marks, problems).
    A mark: id -> file, reqs, wps, args (of a Python test) and version, `<hash of its file>.<hash of the support files>`:
    support is every file under the globs that declares no test, so a changed fixture gives every test a new version.

    @relation(SF-TRC-005, scope=function)
    """
    files = [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard") if f and any(db.seg_match(f, g) for g in globs)]
    marks, named, p, bare, linked, own = {}, {}, [], [], [], set()
    for f in files:
        try:
            lines = (Path(wt) / f).read_text(errors="replace").splitlines()
        except OSError:
            continue
        here = {}
        for m in filter(None, map(MARK_RX.match, lines)):
            tid = f"TST-{m.group(1)}"
            if tid in marks or tid in here:
                p.append(f"{tid} has more than one @test line ({(marks.get(tid) or here[tid])['file']}, {f})")
                continue
            here[tid] = {"file": f, "reqs": req_ids(m.group(2)), "wps": wp_ids(m.group(2)), "args": set()}
            if not (here[tid]["reqs"] or here[tid]["wps"]):
                p.append(f"{tid} ({f}): its @test line names no requirement and no work package")
        code = "\n".join(l for l in lines if not COMMENT_RX.match(l))
        for m in DECL_NAME_RX.finditer(code) if TEST_FILE_RX.search(f) else ():
            name = m.group(2) if m.group(3) is None else m.group(3)
            if req_ids(name) or wp_ids(name):
                linked.append(f"{f}: {name[:80]}")
            t = TID_RX.search(name)
            if not t:
                bare.append(f"{f}: {name[:80]}")
                continue
            tid = f"TST-{t.group(1)}"
            named.setdefault(tid, []).append(f)
            if tid in here:
                here[tid]["args"] = {a.split(":")[0].split("=")[0].strip() for a in (m.group(4) or "").split(",")}
        used = {f"TST-{d}" for d, _ in TID_RX.findall(code)}
        if lost := sorted(set(here) - used):
            p.append(f"@test lines in {f} without a test of that id in the file: {lost[:10]}")
        if loose := sorted({t for t, fs in named.items() if f in fs} - set(here)):
            p.append(f"tests in {f} without their @test line in the file: {loose[:10]}")
        own |= {f} if here else set()
        marks.update(here)
    p += [f"{t} names {len(fs)} tests ({', '.join(sorted(set(fs)))})" for t, fs in sorted(named.items()) if len(fs) > 1]
    p += [f"{len(bare)} tests have no id in their name: {bare[:8]}"] if bare else []
    p += [f"{len(linked)} test names hold a requirement or work package id, which belongs in the @test line: {linked[:8]}"] if linked else []
    support = tree_hash(wt, [f for f in files if f not in own])[:8]
    for m in marks.values():
        m["version"] = f"{tree_hash(wt, [m['file']])[:8]}.{support}"
    return marks, [f"test ids: {x}" for x in p]


def mark_cases(cases, marks, files):
    """Give each reported case its id, parameter and links. Returns what is wrong: a case without a declared id, two cases
    of one step with the same id and parameter, a pytest parameter that is only a position. The entry of a file that could
    not be loaded (the red suite) is no test, and a partial log names groups too: neither is judged.

    @relation(SF-TRC-005, scope=function)
    """
    def is_file(title):
        t = title.replace("/", ".")
        return any(x == t or x.endswith("." + t) or t.endswith("." + x) for x in names)
    names = {x.replace("/", ".") for f in files for x in (f, f.rsplit(".", 1)[0])}
    none, twice, place, seen = [], [], [], set()
    for c in cases:
        title = c.get("title", c["name"])
        t = TID_RX.search(title)
        tid = f"TST-{t.group(1)}" if t else None
        mark = marks.get(tid)
        c.update(id=tid if mark else None, param="", reqs=mark["reqs"] if mark else set(), wps=mark["wps"] if mark else set())
        if not mark:
            if not (c.get("partial") or title and is_file(title) or c["name"].startswith("(report ")):
                none.append(c["name"][:120])
            continue
        c["param"] = title[title.index("[") + 1:-1] if title.startswith("test_") and title.endswith("]") else t.group(2) or ""
        key = (c.get("step"), tid, c["param"])
        if key in seen:
            twice.append(f"{tid}[{c['param']}]")
        seen.add(key)
        if any((n := re.fullmatch(r"(\w*?)\d+", x)) and n.group(1) in mark["args"] - {""} for x in c["param"].split("-")):
            place.append(f"{tid}[{c['param']}]")
    return ([f"test ids: {len(none)} reported cases have no declared id: {none[:8]}"] if none else []) + (
        [f"test ids: repeated cases without a parameter of their own: {sorted(set(twice))[:8]}"] if twice else []) + (
        [f"test ids: pytest parameters that are only a position (give each its own name with `ids`): {place[:8]}"] if place else [])


def suite_tests(files):
    """id -> its links and its text (the words from its @test line to the next one, without the id) in these test files."""
    out = {}
    for f, (mode, blob) in sorted(files.items()):
        tid = None
        for line in blob.decode(errors="replace").splitlines() if mode != "120000" else ():
            if m := MARK_RX.match(line):
                tid = f"TST-{m.group(1)}"
                tid = None if tid in out else tid   # named twice: test_marks reports it
                if tid:
                    out[tid] = {"links": req_ids(m.group(2)) | wp_ids(m.group(2)), "text": []}
            elif tid:
                out[tid]["text"] += re.findall(r"\w+|[^\w\s]", TID_RX.sub("", line))
    return out


SAME_TEST = 0.5   # share of common words. A test changed between two suites of one project kept 0.72 or more; of two different tests 95 % share less than 0.5


def id_changes(old, new):
    """Test ids that no longer mean what they meant in the earlier suite, and links that got lost. A report, no fault: a test
    may change for good reasons.

    @relation(SF-TRC-005, scope=function)"""
    out, words = [], lambda t: {w for w in t if len(w) > 2}
    where = {}
    for t, x in old.items():
        where.setdefault(tuple(x["text"]), t)
    for t, x in sorted(old.items()):
        if t not in new:
            out.append(f"{t} is gone")
            continue
        n = new[t]
        if n["text"] != x["text"]:
            a, b, from_ = words(x["text"]), words(n["text"]), where.get(tuple(n["text"]))
            if from_:
                out.append(f"{t} now names the test that was {from_}")
            elif len(a & b) < SAME_TEST * min(len(a), len(b)):
                out.append(f"{t} has another text: hardly a word of the earlier test is left")
        if lost := sorted(x["links"] - n["links"]):
            out.append(f"{t} lost its link to {', '.join(lost)}" + ("" if n["links"] & x["links"] else ": no earlier link is left"))
    return out


# ---- static checks before the code exists ------------------------------------------------------------------------------

MISSING_CODE = re.compile(r"TS2307|TS2305|TS2614|TS2724|TS2339|Cannot find module|has no exported member|"
                          r"ModuleNotFoundError|No module named|ImportError|does not exist on type")
# mypy and pyright name the module. It must be one of the product: a missing library or test helper is a defect of the suite
MISSING_MODULE = re.compile(r"""named "([\w.]+)"\s+\[import-not-found\]|Module "([\w.]+)" has no attribute .*\[attr-defined\]|"""
                            r"""Import "([\w.]+)" could not be resolved \(reportMissingImports\)|is not a known attribute of module "([\w.]+)["]""")
UNKNOWN_SYMBOL = re.compile(r""":(\d+):\d+ - error: "(\w+)" is unknown import symbol""")
# what both report in strict mode only because such an import has no type yet
FOLLOWS = re.compile(r"""reportUnknown(Variable|Member|Argument|Lambda)Type|reportUntyped(BaseClass|FunctionDecorator|ClassDecorator)|\[no-any-return\]|"""
                     r"""Class cannot subclass .*\(has type "Any"\)|\[untyped-decorator\]""")
ERROR_FILE = re.compile(r"[\w./-]+\.(?:tsx?|mts|pyi?|mjs|js)")


def _imported_from(path, line, name):
    """The module that this line of a Python file imports the name from."""
    try:
        tree = ast.parse(Path(path).read_text(errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return ""
    return next((n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.lineno <= line <= n.end_lineno
                 and any(a.name == name for a in n.names)), "")


def product_modules(m, wt, scopes):
    """The top-level Python modules of the product: those of its commands, its own name, and what the scopes name below the project
    folder and src/. A file deeper in a scope is no top-level module: src/tool/requests.py does not make `requests` one."""
    out = set()
    for p in [p for p in m.get("packages", []) if p.get("tool") == "uv"] or [{}]:
        name = pyproject(wt, p, "project").get("name")
        out |= {v.split(":")[0].split(".")[0] for v in scripts(wt, p).values()} | ({re.sub(r"[-.]+", "_", name)} if isinstance(name, str) else set())
        d = os.path.normpath(p.get("dir", "."))
        for g in scopes:
            first = g.removeprefix(f"{d}/").removeprefix("src/").split("/")[0].removesuffix(".py")
            out |= {first} if re.fullmatch(r"\w+", first) else set()
    return out - {"src"}


BELOW = re.compile(r"^\s*-->\s+(\S+?\.\w+)((?::\d+)*)\s*$")   # ruff: the message stands above, the file below it
CONCISE = re.compile(r"^(\S+\.\w+)(?::\d+){2}: [A-Z]+\d+ ")   # ruff with --output-format concise
FRAME = re.compile(r"\s*\d+ +\|")   # a line of the code that a tool shows
UNFORMATTED = re.compile(r"^(?:Would reformat: |\[warn\] )(\S+\.\w+)$")   # ruff before 0.16, prettier


def error_lines(text):
    """(line, files) for each error of a static check. A message that stands in another line than its file is put in front of it."""
    title = ""
    for line in text.splitlines():
        if m := BELOW.match(line):
            yield (f"{m[1]}: {title}" if title.startswith("unformatted") else f"{m[1]}{m[2]}: {title}"), [m[1]]
        elif m := UNFORMATTED.match(line):
            yield f"{m[1]}: unformatted", [m[1]]
        elif m := CONCISE.match(line):
            yield line, [m[1]]
        elif not FRAME.match(line) and re.search(r"\berror\b", line, re.I) and (files := ERROR_FILE.findall(line)):
            yield line, [f.removeprefix("/work/") for f in files]   # pyright names the path in the sandbox
        if line.strip() and not re.match(r"\s*(?:[|+-]|\d+ |\.\.\.)", line):
            title = line.strip()


def errors_by_file(text, wt, dir_):
    """{file of the repo: its error lines}, for a failed static check of the whole product."""
    out = {}
    for line, files in error_lines(text):
        if f := next((x for x in (os.path.normpath(os.path.join(dir_, files[0])), files[0]) if (Path(wt) / x).is_file()), None):
            rows = out.setdefault(f, [])
            if (row := line.strip()[:200]) not in rows and len(rows) < 12:
                rows.append(row)
    return dict(list(out.items())[:200])


def style_tool(run):
    """Where a check names its formatter or linter, or None. Such a tool knows whose error it is: the file that it names is wrong. A type
    checker does not: it names the place where two parts do not fit."""
    return next((i for i, x in enumerate(run) if Path(x).name in ("ruff", "prettier", "prettier.cjs")), None)


def repairing(run):
    """The command of a formatter or linter that only looks, as the command that repairs. None for every other check."""
    if (at := style_tool(run)) is None:
        return None
    tool, rest = Path(run[at]).name, run[at + 1:]
    if tool != "ruff":
        looks = {"--check", "-c"}
        return [*run[:at + 1], "--write", *[x for x in rest if x not in looks]] if looks & set(rest) else None
    if rest[:1] == ["format"] and {"--check", "--diff"} & set(rest):
        return [*run[:at + 1], *[x for x in rest if x not in ("--check", "--diff")]]
    # an import that looks unused can be a fixture of pytest or be there for its effect: its author decides
    return [*run[:at + 2], "--fix", *([] if "--unfixable" in rest else ["--unfixable", "F401,F811"]), *rest[1:]] if rest[:1] == ["check"] and not {"--fix", "--no-fix", "--diff"} & set(rest) else None


def first_party(argv, wt, dir_, ours):
    """Ruff sorts the modules of the product as its own, also while their code is not there yet."""
    at = style_tool(argv)
    if not ours or Path(argv[at]).name != "ruff" or argv[at + 1] != "check" or any("known-first-party" in (Path(wt) / d / f).read_text(errors="replace")
            for d in (dir_, ".") for f in ("pyproject.toml", "ruff.toml", ".ruff.toml") if plain(Path(wt) / d / f, 1)):
        return argv
    return [*argv[:at + 2], "--config", f"lint.isort.known-first-party={json.dumps(sorted(ours))}", *argv[at + 2:]]


def links_above(wt, f):
    """The folders above this file, inside the worktree, that are no folders but links or files."""
    return [x for x in (Path(wt) / p for p in reversed(PurePosixPath(f).parents) if str(p) != ".") if os.path.lexists(x) and (x.is_symlink() or not x.is_dir())]


def own_file(wt, f):
    """A regular file that really lies in the worktree: a step can put a link to a folder of the host where a folder was."""
    return not links_above(wt, f) and plain(Path(wt) / f)


def restore(wt, f, data):
    """Write this file of the worktree again, whatever a step has put there. Nothing outside is read, written or deleted."""
    for x in links_above(wt, f):   # the first one is enough: what stood below it is not there
        x.unlink()
        break
    x = Path(wt) / f
    if os.path.lexists(x):
        x.unlink() if x.is_symlink() or not x.is_dir() else rm_tree(x)
    git(wt, "checkout", "--", f, write="tree", check=False)   # the rights of the file, when git knows it
    if x.is_symlink():   # git itself can hold a link there
        x.unlink()
    x.parent.mkdir(parents=True, exist_ok=True)
    x.write_bytes(data)


def absent(wt, modules, test_globs):
    """Those of these Python modules that have no code yet."""
    there = {name for f in git_z(wt, "ls-files", "--", "*.py") if not any(db.seg_match(f, g) for g in test_globs) for name in (*PurePosixPath(f).parts[:-1], PurePosixPath(f).stem)}
    return set(modules) - there


def tidy(m, wt, out_dir, files, ours=()):
    """Let the formatter and the linter of the product repair these files, before they are checked. What they change elsewhere is undone.
    An author does not do by hand what a program does. `ours`: the modules of the product that have no code yet. Returns the changed
    files with their new content.

    @relation(SF-BLD-020, scope=function)"""
    todo = [(s, argv) for s in m.get("checks", []) if (argv := repairing(s.get("run", [])))]
    files = {f for f in files if own_file(wt, f)}
    if not todo or not files:
        return {}
    read = lambda names: {f: (Path(wt) / f).read_bytes() if own_file(wt, f) else None for f in names}
    dirty = read({line[3:] for line in git_z(wt, "status", "--porcelain", "--untracked-files=all", "--no-renames") if line[3:]} - files)
    was = read(files)
    for i, (s, argv) in enumerate(sorted(todo, key=lambda x: "format" in x[1] or "--write" in x[1])):   # the formatter last: a repair of the linter may need it
        bwrap(first_party(argv, wt, s.get("dir", "."), ours), wt, s.get("dir", "."), Path(out_dir) / f"tidy-{i}", env={k: str(v) for k, v in (s.get("env") or {}).items()}, timeout=300)
    stray_changes(wt, [*files, *dirty])
    for f, old in [*dirty.items(), *((f, old) for f, old in was.items() if not own_file(wt, f))]:   # a file of the job that is none any more, too
        if old is not None and read([f])[f] != old:
            restore(wt, f, old)
    return {f: now for f, now in sorted(read(files).items()) if now is not None and now != was[f]}


def suite_errors(text, wt, dir_, test_globs, ours, missing=()):
    """The error lines of a failed static check that show a defect in a test file, not code that is not there yet. `ours`: the
    top-level Python modules of the product. `missing`: those without code. A linter cannot say yet how
    their imports are sorted.

    @relation(SF-BLD-018, scope=function)
    """
    rows, waiting = [], set()
    for line, files in error_lines(text):
        m = MISSING_MODULE.search(line)
        mod = next(filter(None, m.groups()), "") if m else ""
        if (m := UNKNOWN_SYMBOL.search(line)) and files:
            mod = next((x for f in (files[0], f"{dir_}/{files[0]}") if (x := _imported_from(Path(wt) / f, int(m.group(1)), m.group(2)))), "")
        if mod.split(".")[0] in ours:
            waiting |= set(files[:1])
        elif not MISSING_CODE.search(line) and not (missing and re.search(r": I001 ", line)):
            rows.append((line, files))
    return list(dict.fromkeys(line.strip()[:200] for line, files in rows if not (FOLLOWS.search(line) and set(files[:1]) & waiting)
                              for f in files if any(in_globs(f, wt, dir_, g) for g in test_globs)))


def in_globs(f, wt, dir_, glob):
    """A tool names a file from the repo or from the folder of its step. One that changes the folder by itself (npm --prefix web) is known by the rest of the path."""
    full = os.path.normpath(os.path.join(dir_, f))
    return db.seg_match(f, glob) or db.seg_match(full, glob) or not any((Path(wt) / x).exists() for x in (f, full)) and db.seg_match(f, glob.split("/", 1)[-1])


def stray_changes(wt, keep_globs):
    """Worktree changes a runner step made outside the paths it may write (locks): undone, and reported as a
    check problem (a bounded fix round), not left for the merge to refuse.
    @relation(SF-SAF-002, scope=function)
    """
    from ...core.db import seg_match
    stray = []
    for line in git_z(wt, "status", "--porcelain", "--untracked-files=all", "--no-renames"):
        path = line[3:]
        if path and not any(seg_match(path, g) for g in keep_globs):
            stray.append(path)
    for path in stray:
        if git(wt, "ls-files", "--error-unmatch", "--", path, check=False).returncode == 0:
            git(wt, "checkout", "--", path, write="tree", check=False)
        else:
            try:
                (Path(wt) / path).unlink()
            except OSError:
                pass
    return stray
