"""One script run on a rented machine with a graphics card. Optional: without ~/.config/factory/gpu.json nothing here acts.

The way of a job: `factory gpu request` asks the owner (a HIP with machine, highest price, time limit and every file that
goes out). The answer "rent it" queues one `gpu_script` task. The task creates one machine, sends the script and the data,
fetches the results, compares the checksums and deletes the machine. One approval pays for one machine, never for two.

Three things end a machine: the job itself (also after an error), the cleaner (`clean`, in every reap: for a job whose
process died), and the machine (its main program ends at the time limit and the provider then deletes it).

STATE/remote/<request>.json tells the cleaner what was rented. It is written before the machine is created. The ledger is
written only by the local runner: the job's process hands its result over like every runner task.
What the machine or the provider wrote (the script's log, an error page, file names) stays in STATE/remote/<request>.log and
<request>.files: records and reasons can reach an agent's prompt, so they carry the exit code and the path only.

@relation(SF-REM-001, SF-REM-002, SF-REM-003, scope=file)
"""
import contextlib
import fcntl
import hashlib
import http.client
import json
import math
import os
import re
import secrets
import shutil
import signal
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import db, points
from .analysis import MAX_OUT_BYTES, MAX_OUT_FILES, AnalysisError, sha_file
from .data import SIGNALS, is_loopback_base

ROOT = db.STATE / "remote"
ACTION, RENT, REFUSE = "gpu_rent", "rent it for this one job", "do not rent"
OPEN_LICENCES = ("CC0-1.0", "CC-BY-4.0", "Apache-2.0")   # no restriction on who may hold a copy or for what use
DISK_GB, DISK_USD_GB_H = 50, 0.10 / 730                  # container disk, 0.10 USD per GB and month
STOP_MARGIN_S = 300      # the provider's own stop comes this long after the time limit. It is part of the highest price
START_S = 1200           # the machine must answer within this time (a large image takes minutes to load)
CHUNK = 16 << 20
MAX_UPLOAD = 2 << 30
NAME = re.compile(r"script\.py|data/[\w.-]+(/[\w .+()=,@-]+)+")   # the same rule as on the machine (remote_worker.py)
SHORT = re.compile(r"[A-Za-z0-9_-]{1,64}")   # an id or a data centre, as the provider names it
PLACE_TRIES = 12         # how often the provider is asked where the machine stands before the job gives up
DEFAULTS = {"gpu": "NVIDIA A40", "image": "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", "region": "EUROPE", "data_centers": [],
            "usd_per_hour": 1.0, "max_usd": 5.0, "max_minutes": 180}


class RemoteError(AnalysisError):
    """The job was refused or failed. `subject` carries what the machine cost to the run row. `detail` is text of the machine
    or the provider: it goes into the job's log file and never into a reason."""
    detail = ""
    code = None         # the HTTP status, when an address answered with an error
    no_machine = False  # sure that no machine was made: nothing to look for


def error(text, detail=""):
    e = RemoteError(text)
    e.detail = str(detail)
    return e


# ---------------- settings ----------------

def config_file():
    return Path(os.environ.get("FACTORY_GPU_CONFIG") or Path.home() / ".config" / "factory" / "gpu.json")


def config():
    """The owner's settings, or None: then no machine can be rented."""
    f = config_file()
    if not f.is_file():
        return None
    try:
        c = {**DEFAULTS, **json.loads(f.read_text())}
        if c.get("provider") not in PROVIDERS:
            raise ValueError(f"provider must be one of {sorted(PROVIDERS)}")
        for k in ("usd_per_hour", "max_usd", "max_minutes"):
            if isinstance(c[k], bool) or not isinstance(c[k], (int, float)) or not 0 < c[k] < 10000:
                raise ValueError(f"{k} must be a number above 0")
    except (ValueError, TypeError) as e:
        raise RemoteError(f"{f}: {e}")
    return c


# ---------------- providers ----------------

class Fake:
    """Runs the job in the local sandbox as if it were remote: for tests and a try without an account. It costs nothing."""
    name = "fake"

    def __init__(self, cfg):
        self.root = ROOT / "fake"

    def create(self, name, rental, end, token):
        d = self.root / f"{name}-{secrets.token_hex(3)}"
        (d / "in").mkdir(parents=True)
        return {"id": d.name, "usd_per_hour": 0.0, "place": "this computer", "places": ["this computer"]}

    def find(self, prefix):
        return [d.name for d in self.root.glob(f"{prefix}*")] if self.root.is_dir() else []

    def delete(self, mid):
        shutil.rmtree(self.root / mid, ignore_errors=True)

    def work(self, st, token, files, out, end, ctx):
        from . import analysis
        box = self.root / st["machine"]
        for name, src in files.items():
            (box / "in" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, box / "in" / name)
        data = box / "in" / "data"
        rep = analysis.run(box / "in" / "script.py", {d.name: d for d in data.iterdir()} if data.is_dir() else {}, box / "out",
                           analysis.ensure_env(ctx["lock"]), timeout=max(1, int(end - time.time())))
        if rep["timed_out"]:
            raise RemoteError("the time limit is over")
        if rep["returncode"] == 0:
            analysis.check_out_tree(box / "out")
            shutil.copytree(box / "out", out)
        return {"returncode": rep["returncode"], "seconds": rep["seconds"], "log": rep["stdout"][-5000:] + rep["stderr"][-5000:],
                "files": {str(p.relative_to(box / "out")): {"sha256": sha_file(p)} for p in (box / "out").rglob("*") if p.is_file()}}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None   # a key is never sent on to another address


def http_request(method, url, key, body=None, timeout=60):
    """One request with a bearer key. Returns the raw answer. An error names the address and the status. The text of the
    answer is only in its `detail`, and the key is in neither.
    @relation(SF-REM-001, scope=function)
    """
    at = url.split("?")[0]
    if not url.startswith("https://") and not is_loopback_base(url):
        raise RemoteError(f"{at} is not an https address")

    def hide(text):
        return text.replace(key, "[key]") if key else text
    try:
        req = urllib.request.Request(url, data=body, method=method, headers={
            "Authorization": f"Bearer {key}", "User-Agent": "vegapunk", "Content-Type": "application/json" if method == "POST" else "application/octet-stream"})
        with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as r:
            return r.read(CHUNK * 4)
    except urllib.error.HTTPError as e:
        try:
            text = e.read(2000).decode("utf-8", "replace")
        except (OSError, http.client.HTTPException):
            text = ""
        err = error(hide(f"{method} {at}: HTTP {e.code}"), hide(text))
        err.code = e.code
    except OSError as e:   # URLError, a timeout, a broken connection: a text of this computer
        err = error(hide(f"{method} {at}: {type(e).__name__}: {e}"))
    except (ValueError, http.client.HTTPException) as e:   # may quote what the other side sent
        err = error(hide(f"{method} {at}: {type(e).__name__}"), hide(str(e)))
    raise err from None   # the first error could show the key in a traceback


class Runpod:
    """Runpod Pods, REST API v2. Written from the public documentation of 2026-12-29 and tested against a local fake
    server only: IT HAS NEVER RENTED A REAL MACHINE. docs/RENTED-GPU.md says what to check in the first real run."""
    name = "runpod"

    def __init__(self, cfg):
        self.cfg = cfg
        self.api, self.proxy = cfg.get("api") or "https://api.runpod.io", cfg.get("proxy") or "https://{id}-8000.proxy.runpod.net"
        if any(cfg.get(k) and not is_loopback_base(cfg[k]) for k in ("api", "proxy")):
            raise RemoteError("`api` and `proxy` are for tests: only an address of this computer")
        f = config_file().with_name("runpod.key")
        if not f.is_file():
            raise RemoteError(f"no key: put the Runpod API key into {f}")
        if stat.S_IMODE(f.stat().st_mode) & 0o077:
            raise RemoteError(f"{f} can be read by others: chmod 600 {f}")
        self.key = f.read_text(errors="replace").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", self.key):
            raise RemoteError(f"{f} must hold the key alone, on one line: only letters, digits, - and _")

    def call(self, method, path, body=None):
        raw = http_request(method, self.api + path, self.key, None if body is None else json.dumps(body).encode())
        return json.loads(raw) if raw else {}

    def places(self, rental):
        """Data centres of the approved region that have this card now."""
        q = urllib.parse.urlencode({"regions": rental["region"], "include": "GPU_AVAILABILITY"})
        have = [d["id"] for d in self.call("GET", f"/v2/catalog/datacenters?{q}")["dataCenters"] if d["region"] == rental["region"]
                and any(g["id"] == rental["gpu"] and g["availability"] in ("LOW", "MEDIUM", "HIGH") for g in d.get("gpuAvailability") or [])]
        have = [d for d in have if not rental["data_centers"] or d in rental["data_centers"]]
        if not have:
            raise RemoteError(f"no {rental['gpu']} is free in {rental['data_centers'] or rental['region']} now")
        return have

    def create(self, name, rental, end, token):
        try:
            places = self.places(rental)
        except Exception as e:
            err = error(f"no machine was asked for: {e if isinstance(e, RemoteError) else type(e).__name__}", getattr(e, "detail", "") or e)
            err.no_machine = True
            raise err
        code = Path(__file__).with_name("remote_worker.py").read_text()
        body = {
            "name": name, "image": rental["image"], "gpu": {"id": rental["gpu"], "count": 1}, "cloud": "SECURE", "dataCenterIds": places,
            "disk": DISK_GB, "ports": ["8000/http"], "entrypoint": ["python3", "-u", "-c"], "cmd": [code],
            "env": {"JOB_TOKEN_SHA256": hashlib.sha256(token.encode()).hexdigest(), "JOB_END": str(int(end)), "JOB_PORT": "8000"},
            # the machine's own end: the main program stops at JOB_END, then the provider deletes the machine. stopAt is the second limit
            "restarts": {"policy": "NEVER", "terminateOnExit": True},
            "stopAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end + STOP_MARGIN_S - 120))}
        try:
            pod = self.call("POST", "/v2/pods", body)
        except RemoteError as e:
            e.no_machine = 400 <= (e.code or 0) < 500 and e.code != 408   # refused. After any other error a machine may exist: it is looked for by its name
            raise
        if not SHORT.fullmatch(str(pod.get("id"))):   # it becomes part of an address. The machine is then found by its name
            raise error("the provider named no usable id for the new machine", pod.get("id"))
        price = pod.get("cost")
        known = type(price) in (int, float) and math.isfinite(price) and price >= 0
        return {"id": pod["id"], "usd_per_hour": price + DISK_GB * DISK_USD_GB_H if known else None, "place": self.place_of(pod), "places": places}

    @staticmethod
    def place_of(pod):
        """The data centre, or None while the provider does not say it."""
        p = pod.get("dataCenterId")
        return p if p is None or SHORT.fullmatch(str(p)) else "a place with an unusable name"

    def place(self, mid):
        return self.place_of(self.call("GET", f"/v2/pods/{urllib.parse.quote(mid, safe='')}"))

    def find(self, prefix):
        ids, cursor = [], ""
        while True:
            r = self.call("GET", "/v2/pods" + (f"?{urllib.parse.urlencode({'cursor': cursor})}" if cursor else ""))
            ids += [p["id"] for p in r["pods"] if p["name"].startswith(prefix) and p["status"] != "TERMINATED"]
            page = r.get("pagination") or {}
            if not page.get("hasNextPage"):
                return ids
            cursor = page["nextCursor"]

    def delete(self, mid):
        try:
            self.call("DELETE", f"/v2/pods/{urllib.parse.quote(mid, safe='')}")
        except RemoteError as e:
            if e.code != 404:   # 404: it is gone already
                raise

    def work(self, st, token, files, out, end, ctx):
        base = self.proxy.replace("{id}", st["machine"])

        def ask(method, path, body=None):
            """A request to the machine, tried again after a short break of the connection, until the time limit."""
            for tries in range(31):
                try:
                    return http_request(method, base + path, token, body, timeout=90)
                except RemoteError as e:
                    if e.code in (400, 401, 409) or tries == 30:
                        raise
                    pause(end, str(e), e.detail)
        up = min(end, time.time() + START_S)
        while True:   # the proxy answers 404 or 502 until the program on the machine listens
            try:
                http_request("GET", f"{base}/status", token, timeout=20)
                break
            except RemoteError as e:
                if e.code == 401:
                    raise
                pause(up, f"the machine does not answer ({e})", e.detail)
        for name, src in files.items():
            with open(src, "rb") as f:
                at = 0
                while (part := f.read(CHUNK)) or at == 0:
                    ask("PUT", f"/in/{urllib.parse.quote(name)}?at={at}", part)
                    at += len(part)
                    if not part:
                        break
        try:
            ask("POST", "/start", json.dumps({"files": ctx["rental"]["files"]}).encode())
        except RemoteError as e:
            if "started before" not in e.detail:   # the answer to a first try was lost
                raise
        while (s := json.loads(ask("GET", "/status")))["state"] != "done":
            pause(end, "the script still runs")
        if type(s["returncode"]) is not int or type(s["seconds"]) not in (int, float) or not 0 <= s["seconds"] < float("inf"):
            raise error("the machine sent no usable status", s)
        if s["returncode"] == 0:
            fetch(s, out, lambda name, at, n: ask("GET", f"/out/{urllib.parse.quote(name)}?at={at}&n={n}"))
        with contextlib.suppress(RemoteError):
            http_request("POST", f"{base}/bye", token, b"", timeout=20)
        return {**s, "log": str(s["log"])[-10000:]}


PROVIDERS = {"fake": Fake, "runpod": Runpod}
POLL_S = float(os.environ.get("FACTORY_GPU_POLL_S") or 10)


def pause(until, why, detail=""):
    """Wait before the next try. Raises when the time is over or the factory was stopped."""
    if (db.STATE / "STOP").exists():
        raise RemoteError("the factory was stopped: the machine is deleted")
    if time.time() + POLL_S >= until:
        raise error(f"the time limit is over: {why}", detail)
    time.sleep(POLL_S)


def fetch(s, out, read):
    """The files of the machine's list into `out`. Names, number and size are checked before anything is written, and the
    bytes that really arrive are counted."""
    files = s["files"]
    if s.get("odd"):
        raise error("/out holds something that is no plain file", s["odd"])
    bad = [n for n in files if not re.fullmatch(r"[\w .+()=,@/-]{1,300}", n) or n.startswith("/") or any(p in ("", ".", "..") for p in n.split("/"))]
    sizes = [f["bytes"] for f in files.values()]
    if bad or any(type(n) is not int or n < 0 for n in sizes) or len(files) > MAX_OUT_FILES or sum(sizes) > MAX_OUT_BYTES:
        raise error(f"the results are not taken: {len(bad)} bad names, a size that is no whole number from 0, or more than {MAX_OUT_FILES} files "
                    f"or {MAX_OUT_BYTES >> 20} MB", bad)
    out.mkdir(parents=True)
    total = 0
    for name, f in files.items():
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as fo:
            at = 0
            while at < f["bytes"]:
                part = read(name, at, min(CHUNK, f["bytes"] - at))
                total += len(part)
                if not part or len(part) > f["bytes"] - at or total > MAX_OUT_BYTES:
                    raise error("a result file came back with another size than the machine named", name)
                fo.write(part)
                at += len(part)


# ---------------- what may go out ----------------

def data_problems(con, grants):
    """Why these data parts may not leave this computer, as a list of texts.
    @relation(SF-REM-002, scope=function)
    """
    from .data import part_path
    out = []
    for g in grants:
        r = con.execute("SELECT host, licence FROM datasets WHERE key=?", (g["key"],)).fetchone()
        if g["part"] != "explore":
            out.append(f"{g['id']}: held back data never leaves this computer")
        elif not r or r["host"] in ("local", "url", None):
            out.append(f"{g['id']}: it does not come from a public data host")
        elif r["licence"] not in OPEN_LICENCES:
            out.append(f"{g['id']}: licence {r['licence']} has restrictions (allowed: {', '.join(OPEN_LICENCES)})")
        elif (Path(part_path(g["key"], "explore", g.get("withhold") or [], g.get("pilot_units"))) / SIGNALS).is_dir():
            out.append(f"{g['id']}: it holds raw recordings of single persons")
    return out


def collect(script, grants):
    """{name on the machine: local path}: the script and the exploration part of the named data sets. Nothing else is ever sent."""
    from .data import part_path
    files = {"script.py": Path(script)}
    for g in grants:
        top = Path(part_path(g["key"], "explore", g.get("withhold") or [], g.get("pilot_units")))
        for p in sorted(top.rglob("*")):
            if p.is_symlink() or not (p.is_file() or p.is_dir()):
                raise RemoteError(f"{g['id']} holds something that is no plain file")
            if p.is_file() and not NAME.fullmatch(f"data/{g['id']}/{p.relative_to(top)}"):
                raise RemoteError(f"{g['id']}: the file name {p.name!r} cannot be sent")
            if p.is_file():
                files[f"data/{g['id']}/{p.relative_to(top)}"] = p
    size = sum(p.stat().st_size for p in files.values())
    if size > MAX_UPLOAD:
        raise RemoteError(f"{size >> 20} MB to send, the limit is {MAX_UPLOAD >> 20} MB")
    return files, size


def frozen_copy(files, want, to):
    """Copies of the files in a folder of this job only. The copies are compared with the approved checksums and only they
    are sent, so a file that changes after this moment changes nothing.
    @relation(SF-REM-002, scope=function)
    """
    to.mkdir(parents=True, mode=0o700)
    out = {}
    for name, src in files.items():
        out[name] = to / name
        out[name].parent.mkdir(parents=True, exist_ok=True)
        with open(os.open(src, os.O_RDONLY | os.O_NOFOLLOW), "rb") as a, open(out[name], "xb") as b:
            shutil.copyfileobj(a, b)
        out[name].chmod(0o400)
    if {n: sha_file(p) for n, p in out.items()} != want:
        raise RemoteError("the script or the data changed since the approval: ask again")
    return out


# ---------------- the question to the owner ----------------

def highest(rate, minutes):
    """The most one job can cost: the price per hour until the provider's own stop."""
    return round(rate * (minutes + STOP_MARGIN_S / 60) / 60, 2)


def request(con, proj, script, grants, minutes, why):
    """Ask the owner for one rental. Returns the record id of the question. Nothing is rented here.
    @relation(SF-REM-001, scope=function)
    """
    from .gates import effective_mode
    from .runner import git
    cfg = config()
    if not cfg:
        raise RemoteError(f"renting is off: there is no {config_file()} (docs/RENTED-GPU.md)")
    if effective_mode(con, proj["id"]) == "confirmatory":
        raise RemoteError("a confirmatory project runs on this computer only")
    if proj["status"] in points.ENDED:
        raise RemoteError(f"the project is {proj['status']}")
    for r in con.execute("SELECT id, body FROM records WHERE kind='interaction_point' AND body LIKE ?", (f'%"action": "{ACTION}"%',)):
        b = json.loads(r["body"])
        if b.get("status") != "applied" or con.execute("SELECT 1 FROM tasks WHERE type='gpu_script' AND status IN ('queued','ready','running') "
                                                       "AND json_extract(input, '$.request')=?", (r["id"],)).fetchone():
            raise RemoteError(f"request {r['id']} is still open: one rented machine at a time")
    if problems := data_problems(con, grants):
        raise RemoteError("; ".join(problems))
    got = git(Path(proj["repo"]), "show", f"HEAD:{script}", check=False)
    here = Path(proj["repo"]) / script
    if got.returncode != 0 or not here.is_file() or here.is_symlink() or here.read_text() != got.stdout:
        raise RemoteError(f"{script} is not a committed file of the project repo")
    rate, price = float(cfg["usd_per_hour"]), highest(cfg["usd_per_hour"], minutes)
    if not 5 <= minutes <= cfg["max_minutes"] or price > cfg["max_usd"]:
        raise RemoteError(f"{minutes} minutes for at most {price} USD: your limits are 5 to {cfg['max_minutes']} minutes and {cfg['max_usd']} USD for one job")
    files, size = collect(here, grants)
    rental = {"provider": cfg["provider"], **{k: cfg[k] for k in ("gpu", "image", "region", "data_centers")}, "usd_per_hour": rate,
              "minutes": minutes, "max_usd": price, "script": script, "files": {n: sha_file(p) for n, p in files.items()}, "bytes": size, "grants": grants}
    sets = ", ".join(f"{g['id']} ({g['key']}, {con.execute('SELECT licence FROM datasets WHERE key=?', (g['key'],)).fetchone()[0]})" for g in grants) or "no data"
    where = ", ".join(cfg["data_centers"]) or cfg["region"]
    machine = "the local sandbox (provider fake, costs nothing)" if cfg["provider"] == "fake" else f"one {cfg['gpu']} at {cfg['provider']}, {where}"
    return points.add(con, proj["id"], proj["stage"], {
        "type": "decision", "class": "external", "importance": 4, "owner_only": True, "blocking": False, "raised_by": "factory gpu request",
        "action": "gpu_rent", "rental": rental, "short": f"rent a GPU machine for {script}, at most {price} USD",
        **points.memo(f"The script {script} asks for a rented machine: {machine}. Highest price {price} USD ({rate} USD per hour at most, "
                      f"{minutes} minutes, then {STOP_MARGIN_S // 60} minutes until the provider's own stop). Uploaded: the script and {len(files) - 1} data "
                      f"files, {size / 1e6:.1f} MB: {sets}. Checksum of the script (sha256): {rental['files']['script.py']}. "
                      f"Image of the machine: {rental['image']}. Reason given: {why.rstrip('. ')}.",
                      "Rent this machine for this one job?", "Only this job. The project goes on without it.",
                      {RENT: "One task rents the machine, runs the script, fetches the results and deletes the machine. The approval counts once. "
                             "The script has internet access there, which it does not have in the local sandbox.",
                       REFUSE: "Nothing is rented and nothing is sent."},
                      "", "Only you can say whether the result is worth the money, and whether the data tells anything about a person. "
                      "The program checks the licence and the source, not the content.",
                      "Nothing is rented. The question stays open.")})


def own_hand(writer):
    """The owner on the web page or in their own terminal. A relay by a Claude session, however it is worded, is not."""
    return re.fullmatch(r"owner(:cli|:web)?", str(writer or "")) is not None


def refuse_answer(con, rec, body, choice, writer):
    """Why this answer to a rental question is not taken, or "".
    @relation(SF-REM-001, scope=function)
    """
    if body.get("action") != ACTION or choice != RENT:
        return ""
    if not own_hand(writer):
        return f"only the owner can rent a machine, on the web page or in their own terminal, not {writer!r}"
    if os.environ.get("CLAUDECODE") or os.environ.get("FACTORY_RUN_ID"):
        return "a Claude session or an agent run cannot approve a rental: answer on the web page or in your own terminal"
    s = con.execute("SELECT status FROM projects WHERE id=?", (rec["project"],)).fetchone()["status"]
    return f"the project is {s}: the job would never start" if s in points.ENDED else ""


def answer(con, rec, choice):
    """Act on the owner's answer: one task, or nothing."""
    if choice != RENT:
        return "nothing is rented"
    con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                (rec["project"], "gpu_script", rec["stage"], json.dumps({"request": rec["id"]}), f"owner answer record {rec['id']}", time.time()))
    return points.told(con, rec["project"], "one GPU job queued")


def context(con, proj, inp, lock):
    """What the job's process gets from the ledger. `refused` when the approval does not hold now, whoever queued the task.
    @relation(SF-REM-001, scope=function)
    """
    from .gates import effective_mode
    r = con.execute("SELECT * FROM records WHERE id=? AND kind='interaction_point' AND project=?", (inp.get("request"), proj["id"])).fetchone()
    b = json.loads(r["body"]) if r else {}
    d = con.execute("SELECT writer FROM decisions WHERE id=? AND record=?", (b.get("decision"), r["id"] if r else None)).fetchone()
    why = ""
    if b.get("action") != ACTION or b.get("status") != "applied" or b.get("answer") != RENT or not d or not own_hand(d["writer"]):
        why = "the owner has not approved this rental"
    elif effective_mode(con, proj["id"]) == "confirmatory":
        why = "a confirmatory project runs on this computer only"
    elif con.execute("SELECT 1 FROM records WHERE project=? AND kind='gpu_result' AND json_extract(body, '$.request')=?", (proj["id"], r["id"])).fetchone():
        why = f"the approval {r['id']} was used before: its result is in the ledger"
    else:
        why = "; ".join(data_problems(con, b["rental"]["grants"]))
    lid = con.execute("SELECT value FROM meta WHERE key='ledger_id'").fetchone()[0][:8]
    return {"request": r["id"] if r else None, "asked": r["created"] if r else None, "rental": b.get("rental"), "refused": why, "project": proj["id"], "ledger": lid, "lock": str(lock)}


# ---------------- the job (in the process of a runner task) ----------------

def _start_ticks(pid):
    return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19] + Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def alive(st):
    """The process of this job still runs (not another one that got its number later)."""
    try:
        return _start_ticks(st["pid"]) == st["pid_start"]
    except (OSError, IndexError, KeyError):
        return False


def save(st, new=False):
    ROOT.mkdir(parents=True, exist_ok=True)
    f = ROOT / f"{st['request']}.json"
    if new:
        with open(f, "x"):   # one approval, one machine: the second try fails here
            pass
    tmp = f.with_suffix(".tmp")
    with open(tmp, "w") as h:
        h.write(json.dumps(st, indent=1))
        h.flush()
        os.fsync(h.fileno())
    os.replace(tmp, f)


def cost(st):
    """USD of a machine from its creation to its end. One that ended by itself, or that could not be deleted, counts until its
    last possible moment. A machine without a known price counts with the approved one: an upper estimate, see `estimated`."""
    if st.get("no_machine"):
        return 0.0
    last = st["end"] + STOP_MARGIN_S
    end = min(st.get("deleted") or (time.time() if alive(st) and not st.get("delete_error") else last), last)
    rate = st.get("usd_per_hour")
    return round((st["approved_usd_per_hour"] if rate is None else rate) * max(0.0, end - st["created"]) / 3600, 6)


def estimated(st):
    """The cost is an upper estimate: the price or the end of the machine is not known."""
    return not st.get("no_machine") and (st.get("usd_per_hour") is None or st["state"] != "deleted")


def delete(provider, st):
    """Delete the machine of a job and see that it is gone. The known id goes first, so a list that fails keeps nothing alive.
    Without an id (the answer of the create was lost) the machine is found by its name.
    @relation(SF-REM-003, scope=function)
    """
    first, ids, left = None, [], []
    if st.get("machine"):
        try:
            provider.delete(st["machine"])
        except Exception as e:   # tried again below if the list shows it
            first = e
    try:
        ids = [] if st.get("no_machine") else provider.find(st["name"])
        for mid in ids:
            provider.delete(mid)
        left = provider.find(st["name"]) if ids else []
    except Exception as e:
        raise first or e
    if first and st["machine"] not in ids:   # a list without it is no proof: a machine that still starts may be missing there
        raise first
    if left:
        raise RemoteError(f"{len(left)} machine(s) still there after the delete")
    if not ids and not st.get("machine") and not st.get("no_machine") and time.time() - st["created"] < 600:
        raise RemoteError("the create gave no answer and no machine shows up yet: looked for again until 10 minutes after the start")
    st.pop("delete_error", None)
    st.update(deleted=time.time(), state="deleted")
    save(st)


def said(e):
    """The text of an error that may stand in the ledger. Another error than ours can quote the machine: only its kind."""
    return str(e) if isinstance(e, RemoteError) else type(e).__name__


def job(ctx, wt):
    """The runner task `gpu_script`: one rental from create to delete. Returns the task's result.
    @relation(SF-REM-001, SF-REM-002, SF-REM-003, scope=function)
    """
    from . import analysis
    if ctx["refused"]:
        raise RemoteError(ctx["refused"])
    for st in states():   # the job was done, but the factory stopped before the ledger took the result: it is handed over now
        if st["request"] == ctx["request"] and st.get("asked") == ctx["asked"] and st.get("result"):
            return {**st["result"], "_subject": {"total_cost_usd": 0.0, "num_turns": 0}}   # the first run's row has the cost
    rental, run_id, cfg = ctx["rental"], os.environ["FACTORY_RUN_ID"], config()
    if not cfg or cfg["provider"] != rental["provider"]:
        raise RemoteError(f"renting is off or the provider changed since the approval ({rental['provider']})")

    def stop(*_):
        raise SystemExit("stopped")   # runs the `finally` below
    signal.signal(signal.SIGTERM, stop)
    send = send_folder(run_id)
    try:
        files = frozen_copy(collect(Path(wt) / rental["script"], rental["grants"])[0], rental["files"], send)
        return _job(ctx, rental, run_id, PROVIDERS[cfg["provider"]](cfg), files, analysis)
    finally:
        shutil.rmtree(send, ignore_errors=True)


def send_folder(run_id):
    from . import analysis
    return analysis.RESULTS_ROOT / "tmp" / f"{run_id}.send"


def _job(ctx, rental, run_id, provider, files, analysis):
    token = secrets.token_urlsafe(32)
    ROOT.mkdir(parents=True, exist_ok=True)
    out = analysis.RESULTS_ROOT / "tmp" / run_id
    with open(ROOT / "lock", "w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RemoteError("another rented machine is at work: one at a time")
        now = time.time()
        st = {"request": ctx["request"], "asked": ctx["asked"], "run": run_id, "project": ctx["project"], "provider": provider.name, "state": "creating",
              "name": f"vegapunk-{ctx['ledger']}-{ctx['request']}-", "created": now, "end": now + rental["minutes"] * 60, "pid": os.getpid(),
              "pid_start": _start_ticks(os.getpid()), "keys": [g["key"] for g in rental["grants"]], "files": rental["files"],
              "approved_usd_per_hour": rental["usd_per_hour"]}
        try:
            save(st, new=True)
        except FileExistsError:
            raise RemoteError(f"the approval {ctx['request']} was used before: one approval rents one machine")
        failure, log = None, ""
        try:
            m = provider.create(st["name"] + secrets.token_hex(2), rental, st["end"], token)
            st.update(machine=m["id"], usd_per_hour=m["usd_per_hour"], place=m["place"], state="running")
            save(st)
            for _ in range(PLACE_TRIES):   # the provider may name the place only when the machine has one
                if st["place"] is not None:
                    break
                pause(st["end"], "the provider does not say where the machine stands")
                st["place"] = provider.place(m["id"])
            if m["usd_per_hour"] is None or m["usd_per_hour"] > rental["usd_per_hour"] or st["place"] not in m["places"]:
                price = "an unknown price" if m["usd_per_hour"] is None else f"{m['usd_per_hour']:.3f} USD per hour"
                raise RemoteError(f"the machine has {price} and stands in {st['place'] or 'an unknown place'}, approved were {rental['usd_per_hour']} "
                                  "USD in the approved place: deleted before anything was sent")
            st["sent"] = True
            save(st)
            res = provider.work(st, token, files, out, st["end"], ctx)
            log = res["log"]
            if res["returncode"] == 0:
                got = {str(p.relative_to(out)): sha_file(p) for p in out.rglob("*") if p.is_file()}
                if got != {n: f["sha256"] for n, f in res["files"].items()}:
                    raise RemoteError("a result file does not have the checksum that the machine named")
        except Exception as e:
            failure, st["no_machine"] = e, getattr(e, "no_machine", False)
            log += f"\n[factory] {said(e)}\n{getattr(e, 'detail', '') or ('' if isinstance(e, RemoteError) else e)}\n"
        finally:
            for wait in (0, 2, 5):
                time.sleep(wait)
                try:
                    delete(provider, st)
                    break
                except Exception as e:   # the cleaner goes on with it, and the machine ends by itself
                    st["delete_error"] = said(e)[:300]
            save(st)
    logfile = ROOT / f"{ctx['request']}.log"
    logfile.write_text(log.replace(token, "[token]").replace(getattr(provider, "key", None) or token, "[key]"))
    paid = {"total_cost_usd": cost(st), "num_turns": 0}
    try:
        if failure is None and res["returncode"] != 0:
            failure = RemoteError(f"the script ended with code {res['returncode']}")
        if failure is not None:
            e = RemoteError(f"{said(failure)}. Log of the machine: {logfile}")
            e.subject = paid
            raise e from None   # no traceback with a text of the machine
        dst = analysis.store(run_id, out, files["script.py"])
        names = ROOT / f"{ctx['request']}.files"
        names.write_text(json.dumps(got, indent=1, sort_keys=True))
    finally:
        shutil.rmtree(out, ignore_errors=True)
    st["result"] = {
        "handoff": f"ran {rental['script']} on a rented machine ({provider.name}): {len(got)} result files", "request": ctx["request"],
        "provider": provider.name, "machine": st["machine"], "place": st["place"], "gpu": rental["gpu"], "script": rental["script"],
        "sent": rental["files"], "result_files": len(got), "files_list": str(names), "files_list_sha256": sha_file(names), "store": str(dst),
        "seconds": res["seconds"], "exit_code": 0, "log_file": str(logfile), "machine_deleted": st["state"] == "deleted", "cost_estimated": estimated(st)}
    save(st)
    return {**st["result"], "_subject": paid}


# ---------------- the cleaner (in the runner, with the ledger) ----------------

def states():
    out = []
    for f in sorted(ROOT.glob("*.json")) if ROOT.is_dir() else []:
        with contextlib.suppress(OSError, ValueError):
            out.append(json.loads(f.read_text()))
    return out


def settle(con, st):
    """Write a finished rental into the ledger once: event, data access, and the cost if the run died before it could say it."""
    paid = cost(st)
    shutil.rmtree(send_folder(st["run"]), ignore_errors=True)   # what a killed job left
    n = con.execute("UPDATE runs SET cost_usd=? WHERE id=? AND ended IS NULL AND cost_usd IS NULL", (paid, st["run"])).rowcount
    row = con.execute("SELECT cost_usd FROM runs WHERE id=?", (st["run"],)).fetchone()
    db.event(con, "gpu_rental", st["project"], request=st["request"], run=st["run"], provider=st["provider"], machine=st.get("machine"),
             place=st.get("place"), cost_usd=paid, cost_estimated=estimated(st), cost_in_run=bool(n or row and row["cost_usd"] is not None), sent=bool(st.get("sent")), files=st["files"])
    if st.get("sent"):
        from .data import log_access
        for key in st["keys"]:
            log_access(con, key, st["project"], st["run"], "sent_to_rented_machine", "explore", key, task_type="gpu_script")
    st["settled"] = True
    save(st)


def clean(con, sweep=False):
    """Delete the machine of every job whose process is gone, then write the rental into the ledger. sweep: also ask the
    provider for machines of this factory that no file here names. Without rentals it does nothing and asks nobody.
    @relation(SF-REM-003, scope=function)
    """
    done = []
    if not sweep and all(st.get("settled") for st in states()):
        return done
    ROOT.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "clean.lock", "w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return done   # another worker cleans now
        return _clean(con, sweep, done)


def _clean(con, sweep, done):
    for st in [st for st in states() if not st.get("settled") and not alive(st)]:
        try:
            if st["state"] != "deleted":
                delete(PROVIDERS[st["provider"]](config() or DEFAULTS), st)
            settle(con, st)
            done.append(st.get("machine") or st["name"])
        except Exception as e:
            try:
                st["delete_error"] = said(e)[:300]
                save(st)
                con.execute("UPDATE runs SET cost_usd=? WHERE id=? AND ended IS NULL AND cost_usd IS NULL", (cost(st), st["run"]))   # the reap closes the row next
                tell_left(con, st)
            except Exception as e2:   # one bad entry must not keep the next machines alive
                db.event(con, "gpu_clean_failed", None, request=st.get("request"), machine=st.get("machine"), error=type(e2).__name__)
    if sweep and (cfg := config()):
        provider = PROVIDERS[cfg["provider"]](cfg)
        prefix = f"vegapunk-{con.execute('SELECT value FROM meta WHERE key=?', ('ledger_id',)).fetchone()[0][:8]}-"
        if not any(alive(st) for st in states()):
            for mid in provider.find(prefix):
                provider.delete(mid)
                db.event(con, "gpu_stray_deleted", None, machine=mid)
                done.append(mid)
    return done


PAGES = {"runpod": "https://console.runpod.io/pods"}


def tell_left(con, st):
    """A machine that is not deleted: an event (at most one per hour) and one note to the owner, which the digest and the web page show.
    @relation(SF-REM-003, scope=function)
    """
    last = con.execute("SELECT MAX(created) FROM events WHERE kind='gpu_delete_failed' AND json_extract(body, '$.request')=?", (st["request"],)).fetchone()[0]
    proj = con.execute("SELECT stage FROM projects WHERE id=?", (st["project"],)).fetchone()
    if time.time() - (last or 0) > 3600:
        db.event(con, "gpu_delete_failed", st["project"] if proj else None, request=st["request"], machine=st.get("machine"), error=st.get("delete_error"))
    action = f"gpu_left:{st['run']}"
    if not proj:   # an older ledger was restored: no project can hold the note, `factory gpu status` still shows the machine
        return
    if con.execute("SELECT 1 FROM records WHERE kind='interaction_point' AND json_extract(body, '$.action')=?", (action,)).fetchone():
        return
    what = f"The rented machine {st['machine']}" if st.get("machine") else f"A rented machine whose name starts with {st['name']}"
    until = time.strftime("%Y-%m-%d %H:%M", time.localtime(st["end"] + STOP_MARGIN_S))
    points.add(con, st["project"], proj["stage"], {
        "type": "information", "blocking": False, "importance": 5, "raised_by": "runner", "action": action, "short": "a rented machine may still run and cost money",
        **points.memo(f"{what} at {st['provider']} could not be deleted ({st.get('delete_error') or 'no answer'}). Open {PAGES.get(st['provider'], 'the page of the provider')} "
                      f"and delete it there, or run `factory gpu clean`. `factory gpu status` shows whether it is gone.",
                      "Is the machine gone at the provider?", "Nothing in the factory. The machine may cost money.", {"noted": "The note closes. The factory goes on trying."},
                      "noted", "The factory cannot see the machine end.",
                      f"The factory tries again in every pass. The machine should end by itself by {until}, but only the provider's page shows that.")}, st["run"])


def tell_if_left(con, run_id):
    """After a job: tell the owner when its machine is not deleted."""
    for st in states():
        if st["run"] == run_id and st["state"] != "deleted":
            tell_left(con, st)


def failed(con, task, reason, run_id):
    """A failed job is over: its approval is used, so nothing is tried again. The project goes on and the owner is told."""
    paid = con.execute("SELECT cost_usd FROM runs WHERE id=?", (run_id,)).fetchone()["cost_usd"]
    guess = any(st["run"] == run_id and estimated(st) for st in states())
    tell_if_left(con, run_id)
    points.add(con, task["project"], task["stage"], {
        "type": "information", "blocking": False, "raised_by": "runner", "action": "gpu_failed", "short": "the GPU job failed",
        **points.memo(f"GPU job (task {task['id']}) failed: {reason[-1500:].rstrip('. ')}. Cost of this run: {'not known' if paid is None else f'{paid} USD'}"
                      f"{' (an upper estimate from the approved price: the real price or end is not known)' if guess else ''}.",
                      "For another try, ask again with `factory gpu request`.", "Nothing. The project goes on.", {"noted": "The note closes."},
                      "noted", "An approval pays for one machine, so the job is not repeated by itself.", "Nothing happens.")}, run_id)
