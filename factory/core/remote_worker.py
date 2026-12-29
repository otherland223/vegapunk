"""The program on a rented machine: takes the job's files over HTTP, runs the script once, gives the results back.

core/remote.py sends this file as the start command of the machine, so it uses the standard library only. It is the main
process of the container: when it ends, the provider deletes the machine. It ends at JOB_END whatever happens, so the
machine goes away although the owner's computer is off.

Every request needs the token. The machine knows only the token's hash, and the script sees neither the hash nor any
variable of the provider. As root, the script runs as the user `nobody`: it cannot read this process.
"""
import hashlib
import hmac
import json
import os
import re
import signal
import stat
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ENV = {k: os.environ.pop(k) for k in ("JOB_TOKEN_SHA256", "JOB_END", "JOB_PORT", "JOB_ROOT") if k in os.environ}
ROOT = Path(ENV.get("JOB_ROOT", "/"))
END = float(ENV["JOB_END"])
IN, OUT, LOG = ROOT / "job-in", ROOT / "out", ROOT / "job.log"
NAME = re.compile(r"script\.py|data/[\w.-]+(/[\w .+()=,@-]+)+")
job = {"state": "waiting", "returncode": None, "seconds": None, "pgid": None}
lock = threading.Lock()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(1 << 20):
            h.update(part)
    return h.hexdigest()


def inside(base, name):
    """base/name, refused when the name leaves the folder."""
    if name.startswith("/") or any(p in ("", ".", "..") for p in name.split("/")):
        raise ValueError(f"bad name {name!r}")
    return base / name


def results():
    """{name: {sha256, bytes}} of the regular files under /out. A link or a device is named and never read."""
    files, odd = {}, []
    for d, dirs, names in os.walk(OUT, followlinks=False):
        for n in names + [x for x in dirs if os.path.islink(os.path.join(d, x))]:
            p = Path(d) / n
            if stat.S_ISREG(os.lstat(p).st_mode):
                files[str(p.relative_to(OUT))] = {"sha256": sha(p), "bytes": p.stat().st_size}
            else:
                odd.append(str(p.relative_to(OUT)))
    return files, odd


def run():
    root = os.geteuid() == 0
    env = {k: v for k, v in os.environ.items() if not re.search(r"^RUNPOD_|^JOB_|KEY|TOKEN|SECRET|PASSWORD", k)}
    env.update(HOME=str(ROOT / "tmp"), JOB_ROOT=str(ROOT))
    t0 = time.time()
    with open(LOG, "wb") as log:
        p = subprocess.Popen(["python3", "-u", str(IN / "script.py")], cwd=OUT, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True, **({"user": 65534, "group": 65534, "extra_groups": []} if root else {}))
        job["pgid"] = p.pid
        rc = p.wait()
    try:   # what the script left running
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    files, odd = results()
    job.update(returncode=rc, seconds=round(time.time() - t0, 1), files=files, odd=odd, state="done")


def watchdog():
    limit = time.monotonic() + max(0.0, END - time.time())   # also right when the clock of the machine jumps
    while time.time() < END and time.monotonic() < limit:
        time.sleep(0.5)
    leave(3)


def leave(code):
    if job["pgid"]:
        try:
            os.killpg(job["pgid"], signal.SIGKILL)
        except OSError:
            pass
    os._exit(code)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def handle_one(self):
        token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        if not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), ENV["JOB_TOKEN_SHA256"]):
            return self.reply(401, {"why": "no"})
        u = urlsplit(self.path)
        path = unquote(u.path)
        try:
            q, size = {k: int(v[0]) for k, v in parse_qs(u.query).items()}, int(self.headers.get("Content-Length") or 0)
            if self.command == "GET" and path == "/status":
                tail = b""
                if LOG.exists():
                    with open(LOG, "rb") as f:
                        f.seek(max(0, LOG.stat().st_size - 20000))
                        tail = f.read()
                return self.reply(200, {**{k: v for k, v in job.items() if k != "pgid"}, "log": tail.decode("utf-8", "replace")})
            if self.command == "GET" and path.startswith("/out/") and job["state"] == "done" and path[5:] in job["files"]:
                with open(inside(OUT, path[5:]), "rb") as f:
                    f.seek(q["at"])
                    return self.reply(200, f.read(min(q["n"], 64 << 20)))
            if self.command == "PUT" and path.startswith("/in/") and job["state"] == "waiting" and NAME.fullmatch(path[4:]) and size <= 64 << 20:
                p = inside(IN, path[4:])
                p.parent.mkdir(parents=True, exist_ok=True)
                with open(p, "r+b" if q["at"] else "wb") as f:
                    f.seek(q["at"])
                    f.write(self.rfile.read(size))
                return self.reply(200, {})
            if self.command == "POST" and path == "/start" and size <= 8 << 20:
                want = json.loads(self.rfile.read(size))["files"]
                with lock:
                    if job["state"] != "waiting":
                        return self.reply(409, {"why": "the script was started before"})
                    got = {str(p.relative_to(IN)): sha(p) for p in IN.rglob("*") if p.is_file()}
                    if got != want:
                        return self.reply(409, {"why": "the files here do not have the checksums that were sent"})
                    for d in (IN / "data").iterdir() if (IN / "data").is_dir() else []:   # the script reads /data/<dataset id>, as in the local sandbox
                        (ROOT / "data").mkdir(exist_ok=True)
                        (ROOT / "data" / d.name).symlink_to(d)
                    job["state"] = "running"
                threading.Thread(target=run, daemon=True).start()
                return self.reply(200, {})
            if self.command == "POST" and path == "/bye":
                self.reply(200, {})
                leave(0)
        except (OSError, ValueError, KeyError) as e:
            return self.reply(400, {"why": f"{type(e).__name__}: {e}"[:300]})
        self.reply(404, {"why": "no such request"})

    do_GET = do_PUT = do_POST = handle_one


def main():
    threading.Thread(target=watchdog, daemon=True).start()
    for d in (IN, OUT, ROOT / "tmp"):
        d.mkdir(parents=True, exist_ok=True)
    if os.geteuid() == 0:
        os.chown(OUT, 65534, 65534)
    ThreadingHTTPServer(("0.0.0.0", int(ENV.get("JOB_PORT", "8000"))), Handler).serve_forever()


if __name__ == "__main__":
    main()
