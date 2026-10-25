"""Run code written by agents inside bubblewrap: no network, no home, only the
inputs the caller mounts read-only and one writable output folder.

Agents never execute code themselves. The runner calls this with the data
view a domain pack allows for the stage.
"""
import subprocess
from pathlib import Path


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
