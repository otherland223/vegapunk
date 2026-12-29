"""What some tests need from the machine. Each function returns "" or the reason to skip, which the end of the run shows."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def overlay():
    """The software team runs its steps on a throw-away overlay: bubblewrap 0.11 or later, and a machine that allows it."""
    if not shutil.which("bwrap"):
        return "bubblewrap is not installed"
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "factory-test-tmp"   # where these tests keep their folders
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as d:
        r = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--unshare-all", "--overlay-src", d, "--tmp-overlay", "/mnt", "true"],
                           capture_output=True, text=True)
    return "" if r.returncode == 0 else f"no overlay in the sandbox: {r.stderr.strip()[:200]}"


def space(folder, gib=2):
    free = shutil.disk_usage(folder).free / (1 << 30)
    return "" if free >= gib else f"not enough space: {folder} has {free:.1f} GiB free, and this test needs {gib}"


def strictdoc():
    from factory.packs.software import trace
    return "" if trace.strictdoc_exe() else "StrictDoc is not installed"


def installed(home):
    """The environment of a user with the links of the README's install step, in a home folder of the test: the units name
    %h/.local/bin/factory, so systemd-analyze checks the commands of this repository on every machine."""
    root = Path(__file__).resolve().parents[1]
    links = Path(home) / ".local" / "bin"
    links.mkdir(parents=True, exist_ok=True)
    for c in ("bin/factory", "bin/factory-sw", "cp/factory-cp"):
        if not (links / Path(c).name).is_symlink():
            (links / Path(c).name).symlink_to(root / c)
    return {"XDG_RUNTIME_DIR": str(home), **os.environ, "HOME": str(home)}
