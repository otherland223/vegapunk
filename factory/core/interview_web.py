"""The web page of an expert interview: a small server, standard library only. `factory interview serve`.

It shows one interview to whoever has its link, and nothing else of the factory. The token stands behind the # of the link, so
it is in no log, and is exchanged for a cookie of this one interview. The cookie counts as long as the link does: a new link or
its end closes every page that is still open. The server listens on this computer only, unless an option says otherwise.
"""
import collections
import contextlib
import hashlib
import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import signal
import sys
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import db, interviewer as iv, interviews, invitations

PAGE = Path(__file__).resolve().parents[1] / "interview_page"
LOOK = Path(__file__).resolve().parents[2] / "cp" / "static"    # colours, sizes and typeface have one source: the page of the owner
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
# a released file may hold anything. Also when it is opened alone it runs no script and loads nothing. A picture may bring its own style
FILE_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"
BODY = 128 << 10        # bytes of one request
WAIT_S = 20             # a page waits this long for something new, then asks again
SOCKETS, EACH, WAITING = 96, 32, 8  # connections at once; of one address; waiting pages of one interview and role
HEAD_S, IDLE_S, BODY_S = 5, 8, 15  # a request has this long in all to say what it wants, however slowly it talks; the pause before the next one; its body
PAUSES = (5, 15, 45)                # seconds after a turn that broke off, then nothing starts until the person asks for it
RATES = {"enter": 30, "say": 20, "act": 90, "file": 120}    # a minute: wrong links (all callers together), messages, other actions and opened files of one interview
RUNS = 3                # agent runs at once
WHY = {"not_found": 404, "session": 401, "rate": 429, "read_only": 403, "secret": 422, "bad": 400, "too_big": 413, "binary": 415}   # else 409


def key():
    """The key behind the cookies, made once: a restarted server still knows the open pages."""
    f = db.STATE / "interviews" / "serve.key"
    f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with os.fdopen(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as w:
            w.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    k = f.read_bytes()
    if len(k) != 32:
        raise RuntimeError(f"{f} is not a key. Delete it, then every person opens the link again")
    return k


INVITE_S = 60   # how often the page looks for requests that it may answer with an invitation


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, host="127.0.0.1", port=7475, origin=None):
        """`origin`: how the browser reaches the server when something stands in front of it, for example https://talk.example.org"""
        super().__init__((host, port), Handler)
        self.port = self.server_address[1]
        if origin and not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:\d+)?", origin):
            raise ValueError(f"origin must look like https://name, not {origin!r}")
        self.origins = {f"http://{h}:{self.port}" for h in {host, "127.0.0.1", "localhost"} - {"0.0.0.0"}} | ({origin} if origin else set())
        self.hosts = {o.split("://")[1] for o in self.origins}
        self.secure = bool(origin and origin.startswith("https"))
        self.url = origin or f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{self.port}"
        self.key, self.free, self.runs = key(), threading.BoundedSemaphore(SOCKETS), threading.BoundedSemaphore(RUNS)
        self.lock, self.times, self.waits = threading.Lock(), collections.defaultdict(collections.deque), collections.Counter()
        self.working, self.looking, self.wake, self.done = set(), {}, threading.Event(), False
        self.broken, self.from_ = {}, collections.Counter()   # rid: (turns that broke off, no turn before)
        self.each = SOCKETS if origin else EACH   # behind a proxy all callers have one address, and the proxy holds the silent ones

    def process_request(self, request, client_address):
        with self.lock:
            ok = self.from_[client_address[0]] < self.each and self.free.acquire(blocking=False)
            self.from_[client_address[0]] += ok
        if not ok:
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:   # no thread for it
            self._free(client_address)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._free(client_address)

    def _free(self, client_address):
        self.free.release()
        with self.lock:
            self.from_[client_address[0]] -= 1
            if not self.from_[client_address[0]]:
                del self.from_[client_address[0]]

    def handle_error(self, request, client_address):   # a page that went away is no error
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            print(f"interview page: {type(sys.exc_info()[1]).__name__}", file=sys.stderr)   # never the text of a request

    def rate(self, kind, who=""):
        with self.lock:
            q, now = self.times[kind, who], time.monotonic()
            while q and q[0] < now - 60:
                q.popleft()
            if len(q) >= RATES[kind]:
                raise iv.Refused("rate")
            q.append(now)

    # the agent's side: one thread looks for talks that wait for a turn, each turn has a thread of its own

    def start_worker(self):
        threading.Thread(target=self._work, daemon=True).start()

    def start_inviting(self):
        t = threading.Thread(target=self._invite, daemon=True)
        t.start()
        return t

    def _invite(self):
        """The page itself sends the invitations of its team, because nobody can be invited while it is off. So this works for every team, with or without a supervisor.
        @relation(SF-INT-017, scope=function)"""
        while not self.done:
            try:
                con = db.connect()
                try:
                    invitations.sweep(con, time.time())
                finally:
                    con.close()
            except Exception as e:
                self.log("invitations", e)
            for _ in range(INVITE_S):
                if self.done:
                    return
                time.sleep(1)

    def _work(self):
        idle, tried = {}, {}
        while not self.done:
            self.wake.clear()
            recs = []
            try:
                con = db.connect(readonly=True)
                try:
                    recs = [r for r in interviews.listed(con) if r["status"] in ("approved", "running")]
                finally:
                    con.close()
            except Exception as e:
                self.log("worker", e)
                time.sleep(2)
            for rec in recs:
                rid, mark = rec["record"], None
                try:   # each talk alone: a damaged one must not stop the others
                    f = interviews.folder(rid) / "talk.jsonl"
                    mark = (rec["status"], f.stat().st_size if f.exists() else 0)
                    if rid in self.working or idle.get(rid) == mark or time.monotonic() < self.broken.get(rid, (0, 0))[1]:
                        continue
                    s = iv.fold(rec, iv.events(rid))
                    if iv.due(rec, s):
                        self.working.add(rid)
                        threading.Thread(target=self._turn, args=(rid,), daemon=True).start()
                    elif not s["over"]:
                        idle[rid] = mark
                    elif time.monotonic() - tried.get(rid, -60) >= 60:   # the talk has ended and the ledger does not know it: a server was killed, or it was busy
                        tried[rid] = time.monotonic()
                        self.write(iv.settle, rid)
                except Exception as e:
                    self.log(rid, e)
                    if mark and rid not in self.working:
                        idle[rid] = mark   # said once. A change of the file is a new start
            self.wake.wait(1)

    def _turn(self, rid):
        try:
            with self.runs:
                self.write(iv.step, rid)
            self.broken.pop(rid, None)
        except Exception as e:
            self.log(rid, e)
            n = self.broken.get(rid, (0, 0))[0]
            if n < len(PAUSES):
                self.broken[rid] = (n + 1, time.monotonic() + PAUSES[n])
            else:
                self.broken[rid] = (n + 1, float("inf"))   # `look` shows a fault, "try again" on the page starts anew
                with contextlib.suppress(Exception):
                    if self.write(iv.give_up, rid):
                        del self.broken[rid]
        finally:
            self.working.discard(rid)
            self.wake.set()

    @staticmethod
    def log(who, e):
        print(f"interview {who}: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr)

    def write(self, f, *args, **kw):
        con = db.connect()
        try:
            return f(con, *args, **kw)
        finally:
            con.close()

    def close_all(self):
        self.done = True
        self.wake.set()
        iv.stop_runs()
        self.server_close()

    def session(self, rec, role):
        """What the cookie of this link must be. None when the link does not count."""
        sha = iv.link_sha(rec, role)
        return sha and f"{role}.{hmac.new(self.key, f'{rec["record"]}|{role}|{sha}'.encode(), 'sha256').hexdigest()}"


class Slow(io.RawIOBase):
    """Reads a connection until `handler.until` and no longer. A timeout for each read alone lets one byte a minute hold a place for ever."""

    def __init__(self, handler):
        self.h = handler

    def readable(self):
        return True

    def readinto(self, b):
        left = self.h.until - time.monotonic()
        if left <= 0:
            raise TimeoutError
        self.h.connection.settimeout(left)
        return self.h.connection.recv_into(b)


class Handler(BaseHTTPRequestHandler):
    protocol_version, timeout = "HTTP/1.1", 30
    server_version, sys_version = "interview", ""

    def setup(self):
        super().setup()
        self.rfile.close()
        self.rfile, self.until = io.BufferedReader(Slow(self)), time.monotonic() + HEAD_S

    def handle_one_request(self):
        super().handle_one_request()
        self.until = time.monotonic() + IDLE_S

    def log_message(self, *a):
        pass

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        self.out(code, b"", "text/plain")

    def out(self, code, body, kind="application/json", **head):
        self.connection.settimeout(self.timeout)
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind + ("" if kind.startswith(("font", "image")) else "; charset=utf-8"), "Content-Length": str(len(body)), "Content-Security-Policy": CSP,
                     "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin",
                     "Cross-Origin-Opener-Policy": "same-origin", "X-Robots-Tag": "noindex", **{k.replace("_", "-"): v for k, v in head.items()}}.items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding"):   # a body here would be read as the next request
            self.close_connection = True
            return self.out(400, {"why": "bad", "field": "body"})
        self.answer(self.get)

    def do_POST(self):
        self.answer(self.post)

    def answer(self, f):
        try:
            if self.headers.get("Host") not in self.server.hosts:   # also stops a foreign name that points to this computer
                self.close_connection = True
                return self.out(421, {"why": "host"})
            f(urlsplit(self.path))
        except iv.Refused as e:
            self.out(WHY.get(e.code, 409), {"why": e.code, **e.more})
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print(f"interview page: {type(e).__name__} in {f.__name__}", file=sys.stderr)
            self.close_connection = True
            self.out(500, {"why": "server"})

    FILES = {"/page.css": (PAGE / "page.css", "text/css"), "/page.js": (PAGE / "page.js", "text/javascript"), "/words.js": (PAGE / "words.js", "text/javascript"), "/pane.js": (PAGE / "pane.js", "text/javascript"),
             "/static/tokens.css": ("tokens.css", "text/css"), "/theme.js": ("theme.js", "text/javascript"),
             "/static/fonts/bricolage-grotesque-wght.woff2": ("fonts/bricolage-grotesque-wght.woff2", "font/woff2")}

    def get(self, url):
        if url.path in self.FILES:   # a fixed list: no path of a request is ever opened
            f, kind = self.FILES[url.path]
            return self.out(200, (LOOK / f).read_bytes(), kind)
        if re.fullmatch(r"/(?:i/(?:\d{1,12})?)?", url.path):
            return self.out(200, (PAGE / "page.html").read_bytes(), "text/html")
        if m := re.fullmatch(r"/api/(\d{1,12})/file/(\d{1,3})", url.path):
            role = self.who(int(m[1]))
            self.server.rate("file", (m[1], role))
            with contextlib.closing(db.connect(readonly=True)) as con:
                kind, body = iv.released_file(con, int(m[1]), int(m[2]))
            return self.out(200, body if isinstance(body, bytes) else body.encode(), kind, Content_Security_Policy=FILE_CSP)
        m = re.fullmatch(r"/api/(\d{1,12})/(state|copy)", url.path)
        if not m:
            raise iv.Refused("not_found")
        rid = int(m[1])
        if m[2] == "copy":
            role = self.who(rid)
            return self.out(200, self.copy(self.look(rid, role)).encode(), "text/plain", Content_Disposition=f'attachment; filename="interview-{rid}.txt"')
        self.wait(rid, parse_qs(url.query).get("v", [""])[0])

    def who(self, rid):
        """The role this browser has in this interview. Asked again for every look, so a replaced link ends an open page."""
        try:
            c = SimpleCookie(self.headers.get("Cookie") or "").get(f"iv{rid}")
        except CookieError:
            c = None
        con = db.connect(readonly=True)
        try:
            rec = interviews.get(con, rid) if c else None
            for role in ("expert", "owner"):
                want = rec and self.server.session(rec, role)
                if want and hmac.compare_digest(want, c.value):
                    return role
        finally:
            con.close()
        raise iv.Refused("session")

    def look(self, rid, role):
        con = db.connect(readonly=True)
        try:
            v = iv.view(con, rid, role, rid in self.server.working)
        finally:
            con.close()
        if self.server.broken.get(rid, (0, 0))[1] == float("inf"):
            v["error"] = v["error"] or "model"
        v["owner_here"] = time.monotonic() - self.server.looking.get(rid, -99) < 2 * WAIT_S
        v["v"] = hashlib.sha256(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()[:16]
        return v

    def wait(self, rid, known):
        """The state, as soon as it is another one than the page knows."""
        srv, end = self.server, time.monotonic() + WAIT_S
        role = self.who(rid)
        with srv.lock:
            if srv.waits[rid, role] >= WAITING:
                raise iv.Refused("rate")
            srv.waits[rid, role] += 1
        try:
            while True:
                if role == "owner":
                    srv.looking[rid] = time.monotonic()
                v = self.look(rid, role)
                if v["v"] != known or time.monotonic() > end or srv.done:
                    return self.out(200, v)
                time.sleep(.4)
                self.who(rid)
        finally:
            with srv.lock:
                srv.waits[rid, role] -= 1

    def post(self, url):
        n = self.headers.get("Content-Length") or ""
        if not re.fullmatch("[0-9]{1,9}", n) or int(n) > BODY or len(self.headers.get_all("Content-Length")) > 1 or self.headers.get("Transfer-Encoding"):
            self.close_connection = True   # what follows is not read
            return self.out(413, {"why": "too_long", "field": "text", "most": iv.TEXT})
        self.until = time.monotonic() + BODY_S
        raw = self.rfile.read(int(n))
        # only our own page can send this: another site has another origin and cannot set the header
        if self.headers.get("Origin") not in self.server.origins or self.headers.get("X-Interview") != "1" or not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self.out(403, {"why": "origin"})
        try:
            b = json.loads(raw)
        except (ValueError, RecursionError):
            b = None
        if not isinstance(b, dict):
            raise iv.Refused("bad", field="body")
        for k, x in b.items():   # here once, so that no action meets a type it does not expect
            if x is not None and type(x) is not {"minutes": int, "cards": list, "new": dict, "on": bool, "sure": bool}.get(k, str):
                raise iv.Refused("bad", field=k[:40])
        if url.path == "/api/enter":
            return self.enter(b)
        m = re.fullmatch(r"/api/(\d{1,12})/([a-z]+)", url.path)
        if not m or m[2] not in ACTS:
            raise iv.Refused("not_found")
        rid = int(m[1])
        if self.who(rid) != "expert":
            raise iv.Refused("read_only")
        self.server.rate("say" if m[2] == "say" else "act", rid)
        if m[2] == "retry":
            self.server.broken.pop(rid, None)
        e = self.server.write(ACTS[m[2]], rid, b)
        self.server.wake.set()
        self.out(200, {"ok": True, "n": e["n"] if m[2] == "say" and e else 0})   # the page keeps a sent message in view until its state has event n

    def enter(self, b):
        con = db.connect(readonly=True)
        try:
            hit = iv.link_role(con, b.get("token") or "")
            if not hit:
                self.server.rate("enter")   # only wrong links count, so nobody can shut out a person with a right one
                raise iv.Refused("not_found")
            rid, role, _ = hit
            rec = interviews.get(con, rid)
            value = self.server.session(rec, role)
        finally:
            con.close()
        age = max(60, int((rec.get("link_until") if role == "expert" else time.time() + iv.LOOK_DAYS * 86400) - time.time()))
        self.out(200, {"record": rid, "role": role},
                 Set_Cookie=f"iv{rid}={value}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict" + ("; Secure" if self.server.secure else ""))

    def copy(self, v):
        """The talk and the cards as plain text, for the person's own files."""
        q = {t["id"]: t["question"] for t in v["topics"]}
        name = {"interviewer": "Interviewer, AI", "person": v["person"] or "Expert", "owner": "Question from the owner"}
        out = [f"{v['project']}: {v['field']}", "", "THE TALK", ""]
        out += [f"{name[m['from']]}{' (corrected later)' if m.get('corrected') else ' (correction)' if m.get('corrects') else ''}:\n{m.get('say') or m.get('text') or '(' + m['kind'] + ')'}\n" for m in v["log"] if m["from"] in name]
        out += ["", "THE CARDS", ""]
        for c in v.get("results") or v["cards"]:
            how = "confirmed" if "results" in v or c.get("verdict") == "right" else "not confirmed"
            out += [f"{c['id']} ({c['type']}, {c['strength']}, {how})", f"Question: {q.get(c['topic'], c['topic'])}", c["statement"]]
            out += [f"{label}: {c[k]}" for k, label in (("reason", "Because"), ("holds_for", "Holds for"), ("not_for", "Not for"), ("otherwise_when", "Decide otherwise when"), ("referral", "Ask")) if c.get(k)]
            out += [f"Your words: \"{x}\"" for x in c["quotes"]] + (["Your exact words stay in the private talk"] if c.get("words_private") or c.get("share") == "statement" else []) + [""]
        return "\n".join(out)


def take_back(con, rid, b):
    """@relation(SF-INT-014, scope=function)"""
    rec = interviews.get(con, rid)
    if b.get("card") not in [c["id"] for c in interviews.cards(con, rec["project"]) if c.get("interview") == rid]:
        raise iv.Refused("bad", field="card")
    why = iv.clean(b.get("why") or "", 500, "why", card=True) or "taken back by the person who gave it"
    iv.no_secrets({"why": why}, b.get("sure"))
    if interviews.withdraw(con, b["card"], why, rec.get("role") or "expert", "interview page", project=rec["project"])["status"] == "refused":
        raise iv.Refused("not_yours")


def close_cards(con, rid, b):
    shas = b.get("cards")
    if not isinstance(shas, list) or not all(isinstance(x, str) for x in shas):
        raise iv.Refused("bad", field="cards")
    iv.finish(con, rid, shas)


ACTS = {   # what the page of the expert can do. Every one checks the state again
    "accept": lambda con, rid, b: iv.accept(con, rid, b.get("minutes"), b.get("language")),
    "decline": lambda con, rid, b: iv.stop(con, rid, b.get("field") or "", b.get("note") or ""),
    "say": lambda con, rid, b: iv.say(con, rid, b.get("cid"), b.get("kind"), b.get("text") or "", b.get("answers"), b.get("sure"), b.get("corrects")),
    "why": lambda con, rid, b: iv.why(con, rid, b.get("about")),
    "time": lambda con, rid, b: iv.set_time(con, rid, b.get("minutes")),
    "retry": lambda con, rid, b: iv.retry(con, rid),
    "closing": lambda con, rid, b: iv.closing(con, rid, b.get("on")),
    "verdict": lambda con, rid, b: iv.verdict(con, rid, b.get("card"), b.get("sha"), b.get("verdict")),
    "edit": lambda con, rid, b: iv.edit(con, rid, b.get("card"), b.get("sha"), b.get("new"), b.get("sure")),
    "finish": close_cards,
    "stop": lambda con, rid, b: iv.stop(con, rid),
    "withdraw": take_back,
}


def private(host):
    """This computer, or the Tailscale range, whose traffic is encrypted between the devices of the owner."""
    try:
        a = ipaddress.ip_address("127.0.0.1" if host == "localhost" else host)
    except ValueError:   # another name, or none, which means every address
        return False
    return a.is_loopback or a in ipaddress.ip_network("100.64.0.0/10")


def serve(host="127.0.0.1", port=7475, origin=None):
    """Runs until it is stopped. Prints one line when it is ready. FACTORY_INTERVIEW_ORIGIN: how the browser reaches it, when
    something stands in front of it."""
    origin = origin or os.environ.get("FACTORY_INTERVIEW_ORIGIN")
    if not private(host) and not (origin or "").startswith("https://"):
        raise SystemExit(f"not on {host}: others could read the talk on its way. Use 127.0.0.1 or an address of your Tailscale network, or put HTTPS in front and name it in FACTORY_INTERVIEW_ORIGIN")
    srv = Server(host, port, origin)

    def end(*_):
        srv.done = True
        threading.Thread(target=srv.shutdown, daemon=True).start()
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, end)
        signal.signal(signal.SIGINT, end)
    srv.start_worker()
    srv.start_inviting()
    print(f"expert interviews on {srv.url}", flush=True)
    try:
        srv.serve_forever()
    finally:
        srv.close_all()


main = serve
