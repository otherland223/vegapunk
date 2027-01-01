"""Run code written by agents inside bubblewrap: no network, no home, only the
inputs the caller mounts read-only and one writable output folder.

Agents never execute code themselves. The runner calls this with the data
view a domain pack allows for the stage.
"""
import hashlib
import itertools
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import zlib
from pathlib import Path


def rm_tree(d):
    """Remove a folder, first opening the overlay work folder (mode 000) and any folder a test locked. A link in its
    place is removed itself, never followed."""
    if os.path.islink(d):
        os.unlink(d)
        return
    if not Path(d).exists():
        return
    todo, n = [str(d)], itertools.count()
    while todo:
        x = todo.pop()
        os.chmod(x, 0o700)
        if len(os.fsencode(x)) > len(os.fsencode(d)) + 2000:   # near the path limit: the rest of the tree moves up, below `d`
            up = os.path.join(d, f".deep-{time.time_ns()}-{next(n)}")
            os.rename(x, up)
            x = up
        with os.scandir(x) as it:
            todo += [e.path for e in it if e.is_dir(follow_symlinks=False)]
    shutil.rmtree(d)


def walk(top):
    """(folder, entries) of every real folder below `top`, never through a link. Sandboxed code may have taken the permissions
    away: they are opened first, and a folder that still cannot be read fails the walk instead of being skipped.

    @relation(SF-SAF-003, scope=function)
    """
    todo = [str(top)]
    while todo:
        d = todo.pop()
        m = os.lstat(d).st_mode
        if m & 0o700 != 0o700:
            os.chmod(d, stat.S_IMODE(m) | 0o700)
        with os.scandir(d) as it:
            es = list(it)
        yield d, es
        todo += [e.path for e in es if e.is_dir(follow_symlinks=False)]


def disarm(wt, no_links=()):
    """Remove what code that could write a worktree may have left there to be run or followed on the host: a nested
    repository (git enters it and obeys its config) and links under the `no_links` folders, where the runner itself writes.
    The worktree's own .git is not touched. Everything left can be read. Returns the removed paths.

    @relation(SF-SAF-003, scope=function)
    """
    wt, bad = str(wt), []
    for d, es in walk(wt):
        for e in es:
            rel = os.path.relpath(e.path, wt)
            if (e.name == ".git" and d != wt) or (e.is_symlink() and rel.split(os.sep)[0] in no_links):
                bad.append(rel)
            elif e.is_file(follow_symlinks=False):
                try:
                    if not e.stat(follow_symlinks=False).st_mode & 0o400:
                        os.chmod(e.path, 0o600)
                except FileNotFoundError:   # git tidies its folder in the background: a lock that is gone needs no rights
                    pass
    for rel in sorted(bad, reverse=True):   # what lies in a removed folder first
        p = os.path.join(wt, rel)
        rm_tree(p) if os.path.isdir(p) else os.unlink(p)
    return sorted(bad)


def real_dir(root, rel):
    """The folder root/rel, made if needed. A link anywhere on the way is refused: the runner writes there itself.

    @relation(SF-SAF-003, scope=function)
    """
    d = Path(root)
    for part in Path(rel).parts:
        d = d / part
        if d.is_symlink():
            raise OSError(f"{d} is a link: the runner does not write through it")
        d.mkdir(exist_ok=True)
    return d


def fresh(d):
    """An empty folder at `d`, whatever was there."""
    d = Path(d)
    rm_tree(d) if d.is_symlink() or d.is_dir() else d.unlink(missing_ok=True)
    d.mkdir(parents=True)
    return d


MIN_FREE_GB = 5   # below this a sandboxed step is not started, and a running one is stopped


def room(*paths):
    """An error text when a disk of these paths is nearly full, else None."""
    for p in paths:
        while not os.path.exists(p):
            p = os.path.dirname(p)
        if (free := shutil.disk_usage(p).free) < MIN_FREE_GB << 30:
            return f"the disk of {p} has {free / (1 << 30):.1f} GB left, less than {MIN_FREE_GB} GB"
    return None


def run_capped(cmd, timeout, keep, all_or_stop=False, to=None, disks=()):
    """Run a command, no stdin, and hold at most about `keep` bytes of each output: the end of it, or with `all_or_stop`
    everything, and a command that says more is stopped. `to`: a file for the full stdout. `disks`: stop when one of them is
    nearly full. Returns (exit code, stdout, stderr, why it was stopped or None). A return means that every process that held
    the outputs is gone.

    @relation(SF-SAF-003, scope=function)
    """
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=to or subprocess.PIPE, stderr=subprocess.PIPE)
    bufs, why, end = {}, [], time.monotonic() + timeout

    def drain(name, f):
        buf = bufs[name] = bytearray()
        while chunk := os.read(f.fileno(), 1 << 16):
            buf += chunk
            if all_or_stop and len(buf) > keep:
                why.append(f"more than {keep} bytes of output")
                p.kill()
                buf.clear()
            elif len(buf) > 2 * keep:
                del buf[:-keep]
    ts = [threading.Thread(target=drain, args=(n, f), daemon=True) for n, f in (("out", p.stdout), ("err", p.stderr)) if f]
    for x in ts:
        x.start()
    try:
        while True:
            try:
                p.wait(max(0.01, min(1.0, end - time.monotonic())))
                break
            except subprocess.TimeoutExpired:
                full = room(*disks)
                if full or time.monotonic() >= end:
                    why.append(full or f"timeout after {timeout} s")
                    p.kill()   # bwrap dies, and with it the sandbox (--die-with-parent)
                    p.wait()
                    break
    except BaseException:
        p.kill()
        p.wait()
        raise
    for x in ts:
        x.join(60)
        if x.is_alive():
            raise OSError("a process of the sandbox is still there after its end")
    for f in (p.stdout, p.stderr):
        if f:
            f.close()
    return p.returncode, bytes(bufs.get("out", b""))[-keep:], bytes(bufs["err"])[-keep:], why[0] if why else None


# ---- git on a worktree that agents or sandboxed code wrote --------------------------------------------------------------


class GitError(subprocess.SubprocessError):
    pass


GIT_S = 300          # time limit of one git call
GIT_OUT = 64 << 20   # a listing is complete or an error
GIT_FLAGS = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", "-c", "core.attributesFile=/dev/null"]


def git_dirs(wt):
    """(worktree, its git folder, the common git folder). A pointer file counts only when the folder it names points back."""
    wt = Path(wt).resolve()
    g = wt / ".git"
    m = os.lstat(g).st_mode if os.path.lexists(g) else 0
    if stat.S_ISDIR(m):
        return wt, g, g
    try:
        d = (wt / g.read_text().removeprefix("gitdir:").strip()).resolve() if stat.S_ISREG(m) else None
        if d and d.parent.name == "worktrees" and (d / (d / "gitdir").read_text().strip()).resolve() == g:
            return wt, d, d.parent.parent
    except (OSError, ValueError):
        pass
    raise GitError(f"{wt} is not a git worktree")


def take_objects(src, dst):
    """Move the loose objects a git box wrote into the repo's store: only regular files whose content has the hash that is
    their name. Existing objects are never touched.

    @relation(SF-SAF-003, scope=function)
    """
    for d, es in walk(src):
        for e in es:
            if e.is_dir(follow_symlinks=False):
                continue
            name = os.path.basename(d) + e.name
            if not e.is_file(follow_symlinks=False) or os.path.dirname(d) != str(src) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", name):
                raise GitError(f"git left something that is no object: {e.name[:80]}")
            to = Path(dst) / name[:2] / name[2:]
            if to.exists():
                continue
            h, z = hashlib.sha1() if len(name) == 40 else hashlib.sha256(), zlib.decompressobj()
            with open(e.path, "rb") as f:
                while chunk := f.read(1 << 16):
                    while chunk:
                        h.update(z.decompress(chunk, 1 << 20))
                        chunk = z.unconsumed_tail
            h.update(z.flush())
            if h.hexdigest() != name or not z.eof or z.unused_data:
                raise GitError(f"object {name} does not have the content of its name")
            to.parent.mkdir(exist_ok=True)
            tmp = to.with_name(f"tmp_{os.getpid()}_{name[2:]}")
            shutil.copyfile(e.path, tmp)
            os.chmod(tmp, 0o444)
            os.replace(tmp, to)


def git(wt, *args, write="", check=True, to=None):
    """Run git on a worktree whose files are not trusted, in a sandbox of its own: only /usr, the worktree and the git folder,
    both read-only, no network, no home, no global or system config, an empty environment, a time limit. A filter or a
    monitor that still fires has nothing to reach. `write`: "index" (add, write-tree) works on a copy of the index and an empty
    object store, which the host takes over after a check; "tree" (checkout) can also write the worktree. Refs, config, hooks
    and existing objects are read-only in every mode. Output is bytes; `to` is a file for stdout.

    @relation(SF-SAF-003, scope=function)
    """
    wt, own, common = git_dirs(wt)
    scratch = Path(tempfile.mkdtemp(prefix="factory-box-", dir=common)) if write else None
    try:
        env = {"PATH": "/usr/bin", "HOME": "/nonexistent", "LANG": "C.UTF-8", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
        cmd = ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
               "--proc", "/proc", "--dev", "/dev", "--size", str(256 << 20), "--tmpfs", "/tmp", "--unshare-all", "--die-with-parent", "--new-session",
               "--clearenv", "--bind" if write == "tree" else "--ro-bind", str(wt), str(wt), "--ro-bind", str(common), str(common)]
        if own != common:
            cmd += ["--ro-bind", str(wt / ".git"), str(wt / ".git")]
        alt = common / "objects/info/alternates"
        for x in alt.read_text().split("\n") if alt.is_file() else []:   # the main repo's own setting, never the worktree's
            if x.startswith("/") and Path(x).is_dir():
                cmd += ["--ro-bind", x, x]
        if write:
            (scratch / "objects/info").mkdir(parents=True)
            (scratch / "objects/pack").mkdir()
            if (own / "index").is_file():
                shutil.copy2(own / "index", scratch / "index")
            cmd += ["--bind", str(scratch), "/scratch"]
            env.update(GIT_INDEX_FILE="/scratch/index", GIT_OBJECT_DIRECTORY="/scratch/objects", GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
        for k, v in env.items():
            cmd += ["--setenv", k, v]
        argv = ["git", *GIT_FLAGS, "-c", "core.bigFileThreshold=4g", "-C", str(wt), *args]   # no packs: every new object is a loose one
        rc, out, err, why = run_capped([*cmd, "/usr/bin/prlimit", f"--fsize={4 << 30}", "--", *argv], GIT_S, GIT_OUT, all_or_stop=True, to=to, disks=[common])
        if why:
            raise GitError(f"git {args[0]}: {why}")
        if check and rc != 0:
            raise GitError(f"git {args[0]} failed ({rc}): {err[-500:].decode(errors='replace').strip()}")
        if write and rc == 0:
            take_objects(scratch / "objects", common / "objects")
            if not stat.S_ISREG(os.lstat(scratch / "index").st_mode):
                raise GitError("git left no index file")
            os.replace(scratch / "index", own / "index")
        return subprocess.CompletedProcess(argv, rc, out, err)
    finally:
        if scratch:
            rm_tree(scratch)


def git_text(wt, *args, **k):
    return os.fsdecode(git(wt, *args, **k).stdout)


def git_z(wt, *args):
    """The entries of a git listing with -z: exact names, also those that are not UTF-8 (as os.fsdecode gives them)."""
    return [os.fsdecode(x) for x in git(wt, args[0], "-z", *args[1:]).stdout.split(b"\0") if x]


def run_script(script: Path, inputs: dict, out_dir: Path, timeout=600, mem_mb=4096):
    """inputs: mount point inside the sandbox -> host path (read-only)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
           "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
           "--unshare-all", "--die-with-parent", "--new-session",
           "--ro-bind", str(script.resolve()), "/job/script.py",
           "--bind", str(out_dir.resolve()), "/out", "--chdir", "/job"]
    for mount, host in inputs.items():
        cmd += ["--ro-bind", str(Path(host).resolve()), mount]
    cmd += ["/usr/bin/prlimit", f"--as={mem_mb * 1024 * 1024}", "--",
            "/usr/bin/python3", "-I", "/job/script.py"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"returncode": p.returncode, "stdout": p.stdout[-20000:], "stderr": p.stderr[-20000:]}
    except subprocess.TimeoutExpired:
        return {"returncode": -9, "stdout": "", "stderr": "timeout"}
