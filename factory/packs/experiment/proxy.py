"""Metering proxy for one trial (E2 Network, pass 2).

Plain HTTP on a Unix socket on the host. The trial sandbox has only loopback; a forwarder inside it
(sandbox/launch.py) connects 127.0.0.1:<port> to this socket, and Claude Code reaches it through
ANTHROPIC_BASE_URL. The proxy
- forwards only POST requests to the exact paths in PATHS, and only for the trial's allowed models (the cell model,
  its subagent model, the design's background models): a batch, another path or another model is refused, so the
  subject's Bash cannot spend the credential on anything the meter does not see,
- removes every auth header the sandbox sends and adds the owner's credential,
- logs per request the model, the effort fields, the status and the token usage (never a header, never a body),
- refuses every request once the estimated trial cost reached the trial ceiling.

The credential comes from the owner's config file (FACTORY_EXPERIMENT_PROXY_CONF, default
~/.config/factory-experiment/proxy.json): {"kind": "api_key" | "oauth", "file": "<path of a file with the secret>"}.
The proxy reads the secret into memory at start and never writes it anywhere. Max OAuth through this proxy is
[unverified]: it is the first pilot check (E5).
"""
import http.client
import http.server
import json
import os
import socketserver
import ssl
import threading
import time
import urllib.parse
from pathlib import Path

DEFAULT_UPSTREAM = "https://api.anthropic.com"
CONF_DEFAULT = Path.home() / ".config" / "factory-experiment" / "proxy.json"
HOP = {"authorization", "x-api-key", "host", "connection", "proxy-authorization", "proxy-connection", "accept-encoding",
       "content-length", "transfer-encoding", "keep-alive", "te", "upgrade", "cookie", "trailer"}
OAUTH_BETA = "oauth-2025-04-20"
PLACEHOLDER = "factory-proxy-placeholder"   # what the sandbox holds instead of a credential
PATHS = ("/v1/messages", "/v1/messages/count_tokens")   # exact paths, POST only (no batches, no files, no models list)


class ProxyError(Exception):
    pass


def conf_path():
    return Path(os.environ.get("FACTORY_EXPERIMENT_PROXY_CONF") or CONF_DEFAULT)


def upstream_ok(url):
    """Only the real API over https, or a loopback http server (the tests' fake upstream)."""
    u = urllib.parse.urlsplit(url)
    if url.rstrip("/") == DEFAULT_UPSTREAM:
        return True
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1")


def load_auth(path=None):
    """(kind, auth headers, upstream) from the owner's config. The secret stays in memory."""
    p = Path(path or conf_path())
    try:
        conf = json.loads(p.read_text())
        kind = conf["kind"]
        secret = Path(conf["file"]).expanduser().read_text().strip()
    except (OSError, ValueError, KeyError) as e:
        raise ProxyError(f"proxy config {p} unreadable or incomplete ({type(e).__name__}): the owner sets it up") from None
    up = conf.get("upstream", DEFAULT_UPSTREAM)
    if not upstream_ok(up):
        raise ProxyError(f"upstream {up!r} refused: only {DEFAULT_UPSTREAM} or a loopback test server")
    if not secret:
        raise ProxyError("the credential file is empty")
    if kind == "api_key":
        return kind, {"x-api-key": secret}, up
    if kind == "oauth":
        return kind, {"authorization": f"Bearer {secret}"}, up
    raise ProxyError(f"unknown credential kind {kind!r} (api_key or oauth)")


def effort_of(body):
    """The effort the request asks for: output_config.effort (the Messages API field)."""
    oc = body.get("output_config") if isinstance(body, dict) else None
    return oc.get("effort") if isinstance(oc, dict) else None


def cost(usage, prices):
    """Estimated USD of one request's usage at the design's prices per million tokens (for the ceiling only)."""
    u = usage or {}
    return (u.get("input_tokens", 0) * prices.get("input", 0) + u.get("output_tokens", 0) * prices.get("output", 0)
            + u.get("cache_read_input_tokens", 0) * prices.get("cache_read", 0)
            + u.get("cache_creation_input_tokens", 0) * prices.get("cache_write", 0)) / 1e6


class Meter:
    def __init__(self, log_path, ceiling_usd, prices):
        self.log_path, self.ceiling, self.prices = Path(log_path), float(ceiling_usd), prices or {}
        self.lock = threading.Lock()
        self.spent, self.refused, self.n = 0.0, 0, 0

    def over(self):
        with self.lock:
            return self.spent >= self.ceiling

    def log(self, entry):
        with self.lock:
            self.n += 1
            entry["i"] = self.n
            if entry.get("usage"):
                c = cost(entry["usage"], self.prices)
                entry["est_usd"] = round(c, 6)
                self.spent += c
            if entry.get("refused"):
                self.refused += 1
            entry["est_total_usd"] = round(self.spent, 6)
            with open(self.log_path, "a") as f:
                f.write(json.dumps(entry, sort_keys=True) + "\n")


class SSEUsage:
    """Usage and model from a streamed Messages response, read as it passes through."""

    def __init__(self):
        self.buf, self.usage, self.model = b"", {}, None

    def feed(self, chunk):
        self.buf += chunk
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            line = line.strip()
            if not line.startswith(b"data:"):
                continue
            try:
                ev = json.loads(line[5:].strip())
            except ValueError:
                continue
            if ev.get("type") == "message_start":
                m = ev.get("message") or {}
                self.model = m.get("model")
                self.usage.update({k: v for k, v in (m.get("usage") or {}).items() if isinstance(v, int)})
            elif ev.get("type") == "message_delta":
                self.usage.update({k: v for k, v in (ev.get("usage") or {}).items() if isinstance(v, int)})


def make_handler(meter, auth_kind, auth, upstream, models):
    up = urllib.parse.urlsplit(upstream)
    models = frozenset(models)

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"   # one request per connection, the body ends with the connection

        def log_message(self, *a):   # no request line, no header ever reaches a log
            pass

        def address_string(self):
            return "trial"

        def _send_json(self, status, obj):
            b = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _body(self):
            if self.headers.get("transfer-encoding", "").lower() == "chunked":
                out = b""
                while True:
                    n = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                    if n == 0:
                        self.rfile.readline()
                        return out
                    out += self.rfile.read(n)
                    self.rfile.readline()
            return self.rfile.read(int(self.headers.get("content-length") or 0))

        def _handle(self):
            t0 = time.time()
            path = urllib.parse.urlsplit(self.path).path
            raw = self._body()
            entry = {"t": round(t0, 3), "method": self.command, "path": path}
            if self.command != "POST" or path not in PATHS:
                entry.update(status=403, refused="path")
                meter.log(entry)
                return self._send_json(403, {"type": "error", "error": {"type": "permission_error",
                                                                         "message": "factory proxy: path not allowed"}})
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                body = {}
            if not isinstance(body, dict):
                body = {}
            entry.update(model=body.get("model"), effort=effort_of(body), stream=bool(body.get("stream")),
                         thinking=body.get("thinking") if isinstance(body.get("thinking"), dict) else None)
            if entry["model"] not in models:
                entry.update(status=403, refused="model")
                meter.log(entry)
                return self._send_json(403, {"type": "error", "error": {"type": "permission_error",
                                                                         "message": "factory proxy: model not allowed for this trial"}})
            if meter.over():
                entry.update(status=400, refused="ceiling")
                meter.log(entry)
                return self._send_json(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                                         "message": "factory proxy: trial ceiling reached"}})
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            headers.update(auth)
            headers["accept-encoding"] = "identity"
            if auth_kind == "oauth":
                beta = headers.get("anthropic-beta", "")
                if OAUTH_BETA not in beta:
                    headers["anthropic-beta"] = ",".join(x for x in (beta, OAUTH_BETA) if x)
            if up.scheme == "https":
                conn = http.client.HTTPSConnection(up.hostname, up.port or 443, timeout=900, context=ssl.create_default_context())
            else:
                conn = http.client.HTTPConnection(up.hostname, up.port or 80, timeout=900)
            try:
                q = urllib.parse.urlsplit(self.path).query
                conn.request(self.command, path + (f"?{q}" if q else ""), body=raw, headers=headers)
                r = conn.getresponse()
                self.send_response(r.status)
                for k, v in r.getheaders():
                    if k.lower() not in HOP and k.lower() not in ("content-encoding", "set-cookie"):
                        self.send_header(k, v)
                self.send_header("connection", "close")
                self.end_headers()
                sse = SSEUsage() if "event-stream" in (r.getheader("content-type") or "") else None
                whole = b""
                while True:
                    chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    if sse:
                        sse.feed(chunk)
                    elif len(whole) < 50 << 20:
                        whole += chunk
                if sse:
                    usage, model = sse.usage, sse.model
                else:
                    try:
                        o = json.loads(whole or b"{}")
                    except ValueError:
                        o = {}
                    usage = {k: v for k, v in (o.get("usage") or {}).items() if isinstance(v, int)} if isinstance(o, dict) else {}
                    model = o.get("model") if isinstance(o, dict) else None
                entry.update(status=r.status, usage=usage, response_model=model)
            except (OSError, http.client.HTTPException) as e:
                entry.update(status=502, error=type(e).__name__)
                try:
                    self._send_json(502, {"type": "error", "error": {"type": "api_error", "message": "factory proxy: upstream failed"}})
                except OSError:
                    pass
            finally:
                conn.close()
                entry["seconds"] = round(time.time() - t0, 3)
                meter.log(entry)

        do_POST = do_GET = do_PUT = do_DELETE = do_PATCH = _handle

    return Handler


class UnixProxy(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def start(sock_path, log_path, ceiling_usd, prices, conf=None, models=()):
    """Start the proxy on a Unix socket. Returns (server, meter); call stop(server) at the end of the trial.
    models: the model ids this trial may use. Every other model is refused (none given: every request is refused)."""
    kind, auth, upstream = load_auth(conf)
    meter = Meter(log_path, ceiling_usd, prices)
    Path(sock_path).unlink(missing_ok=True)
    srv = UnixProxy(str(sock_path), make_handler(meter, kind, auth, upstream, models))
    os.chmod(sock_path, 0o600)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
    srv.auth_kind = kind
    return srv, meter


def stop(srv):
    srv.shutdown()
    srv.server_close()


def read_log(path):
    p = Path(path)
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
