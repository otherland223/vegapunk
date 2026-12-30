"""What the tests of the interviewer share: a project with one approved interview, a server with the fake `claude`, and a small
HTTP client that behaves like the page. Import it before anything of the factory: it sets FACTORY_STATE when nobody has."""
import atexit
import http.client
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

TESTS = Path(__file__).resolve().parent
if not os.environ.get("FACTORY_STATE"):
    _tmp = tempfile.mkdtemp(prefix="factory-iv-")
    os.environ["FACTORY_STATE"] = _tmp + "/s"
    atexit.register(shutil.rmtree, _tmp, ignore_errors=True)
if os.environ.get("FACTORY_LIVE_TEST") != "1":
    os.environ["PATH"] = f"{TESTS / 'fake_claude_interview'}:{os.environ['PATH']}"

from factory.core import db, interview_web as web, interviewer as iv, interviews  # noqa: E402

OWNER = "owner, relayed by claude in a test"
BODY = {
    "purpose": "decide", "field": "TLS", "why": "The crypto module of a small server gets its own TLS layer. The team can write it, but nobody in it has run one for years.",
    "cost_if_wrong": "The public interface of the module changes after its first release.",
    "topics": [
        {"id": "T1", "question": "Which TLS versions should the module offer?", "decides": "the handshake code and its tests", "options": ["1.3 only", "1.2 and 1.3"],
         "done_when": "the versions are named, with the reason", "looked": [{"where": "docs/goal.md", "found": "names no version"}, {"where": "RFC 9325", "found": "recommends 1.3, allows 1.2"}],
         "assumption": "ASSUMED-ONLY-13"},
        {"id": "T2", "question": "Where should the private keys live?", "decides": "the interface to the key store", "options": [],
         "done_when": "a place is named and who can read it", "looked": [{"where": "docs/goal.md", "found": "says nothing"}, {"where": "src/store.txt", "found": "a file store exists"}],
         "assumption": "in a file that only the server can read"},
        {"id": "T3", "question": "How does the module notice that a certificate runs out?", "decides": "whether the module needs a clock and a job", "options": [],
         "done_when": "the way is named, and what happens when it fails", "looked": [{"where": "docs/goal.md", "found": "says nothing"}, {"where": "src/store.txt", "found": "says nothing"}],
         "assumption": "a check once a day"}],
    "hold_stage": None, "asked_by": "architect", "sources": ["docs/goal.md", "src/store.txt"]}
_n = [0]


def new_interview(con, begun=False, who="expert", role="TLS engineer", minutes=25, language="en", project=None, **more):
    """(record, token) of an approved interview in a project of its own."""
    _n[0] += 1
    pid = project or f"P{os.getpid()}-{_n[0]}"
    repo = db.STATE / "projects" / pid
    if not project:
        (repo / "docs").mkdir(parents=True)
        (repo / "src").mkdir()
        (repo / "docs/goal.md").write_text("# Goal\nA crypto module.\nKeys and TLS.\n")
        (repo / "src/store.txt").write_text("a file store\n")
        (repo / "private.md").write_text("NOT-RELEASED\n")
        for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "-m", "init"]):
            subprocess.run(["git", "-C", str(repo), *cmd], check=True)
        con.execute("INSERT INTO projects(id, pack, title, stage, repo, created) VALUES(?,?,?,?,?,?)", (pid, "software", "Crypto module", "2-requirements", str(repo), time.time()))
        db.event(con, "interviews_on", pid)
    proj = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    rid = interviews.request(con, proj, None, None, "architect", {**BODY, **more})
    r = interviews.approve(con, rid, who, role, minutes, language, BODY["sources"], OWNER, "test")
    assert r["status"] == "applied", r
    token = interviews.new_link(con, rid, OWNER)
    if begun:
        assert iv.step(con, rid)["type"] == "prepared"
        iv.accept(con, rid, minutes, language)
    return rid, token


class Server(web.Server):
    """A server on a free port, in this process."""

    def __enter__(self):
        self.start_worker()
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.shutdown()
        self.close_all()


def server(**k):
    return Server("127.0.0.1", k.pop("port", 0), **k)


class Page:
    """One browser: a cookie jar and the calls the page makes."""

    def __init__(self, port, token=None):
        self.port, self.cookie, self.rid, self.v = port, "", None, {}
        if token:
            code, j = self.post("/api/enter", token=token)
            assert code == 200, j
            self.rid = j["record"]

    def raw(self, method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=40)
        try:
            h = {"Cookie": self.cookie, **({"Content-Type": "application/json", "X-Interview": "1", "Origin": f"http://127.0.0.1:{self.port}"} if method == "POST" else {})}
            h.update({k.replace("_", "-"): v for k, v in head.items()})
            c.request(method, path, body, {k: v for k, v in h.items() if v is not None})
            r = c.getresponse()
            data = r.read()
            if r.headers.get("Set-Cookie"):
                self.cookie = r.headers["Set-Cookie"].split(";")[0]
            return r, data
        finally:
            c.close()

    def post(self, path, **b):
        r, data = self.raw("POST", path if path.startswith("/") else f"/api/{self.rid}/{path}", json.dumps(b))
        return r.status, json.loads(data)

    def state(self, known=""):
        r, data = self.raw("GET", f"/api/{self.rid}/state?v={known}")
        if r.status == 200:
            self.v = json.loads(data)
        return r.status, json.loads(data)

    WAIT = 20   # seconds. A real model needs minutes: interview_sim.py --live sets more

    def until(self, ok, seconds=None):
        """Wait like the page does until ok(state)."""
        seconds = seconds or self.WAIT
        end = time.monotonic() + seconds
        code, v = self.state()
        while code == 200 and not ok(v):
            if time.monotonic() > end:
                raise AssertionError(f"waited {seconds} s, the page shows: {json.dumps(v)[:1500]}")
            code, v = self.state(v["v"])
        assert code == 200, v
        return v

    def start(self, minutes=25, language="en"):
        code, j = self.post("accept", minutes=minutes, language=language)
        assert code == 200, j
        return self.until(lambda v: v["ready"] and not v["waiting"] and not v["working"] and v["current"])

    def say(self, text="", kind="text", wait=True, **k):
        code, j = self.post("say", cid=uuid.uuid4().hex, kind=kind, text=text, answers=self.v.get("current"), **k)
        assert code == 200, j
        return self.until(lambda v: not v["waiting"] and not v["working"] or v["error"]) if wait else None

    def question(self):
        return next((m["say"] for m in reversed(self.v["log"]) if m["from"] == "interviewer"), "")
