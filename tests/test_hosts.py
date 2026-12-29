"""The four open-data adapters (OpenNeuro, Figshare, OSF, Dryad) against a fake host: listing, names, patterns, checksums,
and the rules that must hold: no whole OpenNeuro dataset, no link to another host, the Dryad token never sent on."""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-hosts-"))
os.environ.setdefault("FACTORY_STATE", str(TMP / "state"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory.core import data   # noqa: E402

A, B = b"onset\trating\n1\t5\n", b"hello\n"
SEEN = []
HOSTILE = {"link": False}
RIGHTS = {"n": 0}


def blob(b):
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def out(self, body, code=200, head=()):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in head:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "latestSnapshot" in q["query"]:
            return self.out({"data": {"dataset": {"latestSnapshot": {"tag": "1.2.0"}}}})
        f = lambda n, b, i, **k: {"id": i, "filename": n, "size": len(b), "directory": False, "urls": [f"{BASE}/openneuro.org/ds000001/{n}?versionId=x"], **k}
        files = [f("README", B, blob(B)), f("sub-01/ses-1/func/sub-01_events.tsv", A, "SHA256E-s16--" + hashlib.sha256(A).hexdigest() + ".tsv"),
                 f("sub-02/ses-1/func/sub-02_events.tsv", A, "MD5E-s16--" + hashlib.md5(A).hexdigest() + ".tsv"),
                 f("sub-01/._junk.tsv", A, "x"), f(".datalad/config", A, "x"), {"id": "d", "filename": "sub-01", "directory": True, "size": 0, "urls": []}]
        if HOSTILE["link"]:
            files[0]["urls"] = [f"{BASE}/other-bucket/README"]
        self.out({"data": {"snapshot": {"tag": q["variables"]["t"], "created": "2026-01-02T00:00:00Z", "description": {"License": "CC0"}, "files": files}}})

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        SEEN.append((u.path, self.headers.get("Authorization")))
        p = u.path
        if p.startswith("/openneuro.org/"):
            return self.out(B if p.endswith("README") else A)
        if p.startswith("/v2/articles/123456"):
            v = int(p.rsplit("/", 1)[1]) if "/versions/" in p else 3
            return self.out({"version": v, "license": {"name": "CC BY 4.0"}, "published_date": "2026-01-01T00:00:00Z", "doi": "x", "files": [
                {"name": "Reed & Marsh (2019).csv", "size": len(A), "is_link_only": False, "download_url": f"{BASE}/files/1", "computed_md5": hashlib.md5(A).hexdigest()},
                {"name": "link", "size": 0, "is_link_only": True, "download_url": "http://evil.example/x"}]})
        if p.startswith("/v2/articles/654321"):
            return self.out({"version": 1, "license": {"name": None}, "doi": "10.6084/m9.figshare.654321", "files": [
                {"name": "a.csv", "size": len(A), "download_url": f"{BASE}/files/1", "computed_md5": hashlib.md5(A).hexdigest()}]})
        if p == "/dois/10.6084/m9.figshare.654321":
            return self.out({"data": {"attributes": {"rightsList": [{"rightsIdentifier": "cc-by-4.0"}] * RIGHTS["n"]}}})
        if p == "/files/1":
            return self.out(A)
        if p == "/v2/nodes/abcde/":
            return self.out({"data": {"attributes": {}, "embeds": {"license": {"data": {"attributes": {"name": "CC-By Attribution 4.0 International"}}}}}})
        if p.startswith("/v2/nodes/abcde/files/osfstorage/"):
            fl = lambda n, path, b: {"attributes": {"kind": "file", "name": n, "materialized_path": path, "size": len(b), "date_modified": "2025-03-04T00:00:00Z",
                                                    "extra": {"hashes": {"sha256": hashlib.sha256(b).hexdigest()}}}, "links": {"download": f"{BASE}/download/{n}"}}
            if p.endswith("/sub/"):
                return self.out({"data": [fl("a.tsv", "/raw/a.tsv", A)], "links": {"next": None}})
            return self.out({"data": [fl("b.txt", "/b.txt", B), {"attributes": {"kind": "folder", "name": "raw"}, "relationships": {"files": {"links": {"related": {
                "href": f"{BASE}/v2/nodes/abcde/files/osfstorage/sub/"}}}}}], "links": {"next": None}})
        if p.startswith("/download/"):
            return self.out(A if p.endswith("a.tsv") else B)
        if p.startswith("/api/v2/datasets/"):
            return self.out({"license": "https://spdx.org/licenses/CC0-1.0.html", "versionNumber": 5, "publicationDate": "2023-03-29", "_links": {"stash:version": {"href": "/api/v2/versions/9"}}})
        if p == "/api/v2/versions/9/files":
            return self.out({"_links": {}, "_embedded": {"stash:files": [{"path": "a.tsv", "size": len(A), "digestType": "sha-256", "digest": hashlib.sha256(A).hexdigest(),
                             "_links": {"stash:download": {"href": "/api/v2/files/7/download"}}}]}})
        if p == "/api/v2/files/7/download":
            return self.out(b"", 302, [("Location", f"{BASE}/storage/7")]) if self.headers.get("Authorization") == "Bearer tok" else self.out(b"no", 401)
        if p == "/storage/7":
            return self.out(A)
        self.out(b"", 404)


SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{SRV.server_address[1]}"
KEYS = [f"FACTORY_HOST_{h}" for h in ("OPENNEURO", "OPENNEURO_FILES", "FIGSHARE", "FIGSHARE_FILES", "DATACITE", "OSF", "OSF_FILES", "DRYAD")]
POLICY = {"hosts": ["openneuro", "figshare", "osf", "dryad"], "licences": ["CC0-1.0", "CC-BY-4.0"], "size_cap": 10 ** 6}


class Hosts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = {k: os.environ.get(k) for k in KEYS + ["FACTORY_DRYAD_TOKEN_FILE"]}
        os.environ.update({k: BASE for k in KEYS}, FACTORY_DRYAD_TOKEN_FILE=str(TMP / "tok"))
        cls.pause, cls.root = data.download.__defaults__, data.DATA_ROOT
        data.download.__defaults__, data.DATA_ROOT = (None, 0.0), TMP / "data"

    @classmethod
    def tearDownClass(cls):
        data.download.__defaults__, data.DATA_ROOT = cls.pause, cls.root
        for k, v in cls.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def fetch(self, host, record, files=(), **kw):
        wt = Path(tempfile.mkdtemp(dir=TMP))
        rec = data.fetch({"id": "toy", "host": host, "record": record, "files": list(files), **kw}, POLICY, wt)
        return rec, data.store_dir(rec["key"]) / "raw"

    def test_openneuro_needs_named_files_and_takes_patterns_of_a_fixed_version(self):
        doi = "10.18112/openneuro.ds000001.v1.1.0"
        with self.assertRaisesRegex(data.DataError, "must name its files"):
            self.fetch("openneuro", doi)
        rec, raw = self.fetch("openneuro", doi, ["README", "sub-01/ses-*/func/*_events.tsv"], version="1.1.0")
        self.assertEqual([f["name"] for f in rec["files"]], ["README", "sub-01__ses-1__func__sub-01_events.tsv"])   # nobody else's file
        self.assertEqual((rec["version"], rec["licence"]), ("1.1.0", "CC0-1.0"))
        self.assertEqual((raw / "README").read_bytes(), B)
        other, _ = self.fetch("openneuro", doi, ["sub-02/ses-1/func/sub-02_events.tsv"])
        self.assertNotEqual(other["key"], rec["key"])   # another choice of files never gets the first one's files
        self.assertTrue(self.fetch("openneuro", "ds000001", ["sub-01/*/func/*_events.tsv", "README"], version="1.1.0")[0]["reused"])
        with self.assertRaisesRegex(data.DataError, "not in the host listing"):
            self.fetch("openneuro", doi, ["sub-09/*.tsv"])
        self.assertEqual(data.seed_key("openneuro", doi), data.seed_key("openneuro", "ds000001"))
        HOSTILE["link"] = True
        try:
            with self.assertRaisesRegex(data.DataError, "outside the dataset"):
                self.fetch("openneuro", doi, ["README"])
        finally:
            HOSTILE["link"] = False

    def test_figshare_portals_versions_and_odd_names(self):
        rec, raw = self.fetch("figshare", "https://doi.org/10.26180/123456.v2")
        self.assertEqual((rec["version"], [f["name"] for f in rec["files"]]), ("2", ["Reed _ Marsh _2019_.csv"]))
        self.assertEqual(self.fetch("figshare", "10.6084/m9.figshare.123456")[0]["version"], "3")
        for r in ("10.26180/22000105", "https://portal.example.edu/articles/dataset/A_title/22000105", "10.26180/22000105.v10",
                  "https://figshare.com/articles/dataset/A_title/22000105/4", "22000105"):   # the DOI prefix is no article number
            self.assertEqual(data.norm_record("figshare", r), "22000105")
        with self.assertRaisesRegex(data.DataError, "collection"):
            self.fetch("figshare", "10.6084/m9.figshare.c.123456")

    def test_figshare_without_a_licence_takes_the_doi_registry_and_says_so(self):
        with self.assertRaisesRegex(data.DataError, "licence '' .* unknown or not allowed"):
            self.fetch("figshare", "654321")
        RIGHTS["n"] = 1
        rec, _ = self.fetch("figshare", "654321")
        self.assertEqual(rec["licence"], "CC-BY-4.0")
        self.assertIn("DOI registry", rec["licence_as_seen"])

    def test_osf_walks_folders(self):
        rec, raw = self.fetch("osf", "https://osf.io/abcde/", ["raw/a.tsv"])
        self.assertEqual((rec["version"], rec["licence"], [f["name"] for f in rec["files"]]), ("2025-03-04", "CC-BY-4.0", ["raw__a.tsv"]))

    def test_dryad_needs_the_token_and_never_sends_it_on(self):
        with self.assertRaisesRegex(data.DataError, "No plan edit can fix this"):
            self.fetch("dryad", "doi:10.5061/dryad.abc")
        (TMP / "tok").write_text("tok\n")
        SEEN.clear()
        rec, _ = self.fetch("dryad", "doi:10.5061/dryad.abc")
        self.assertEqual((rec["version"], rec["licence"]), ("5", "CC0-1.0"))
        self.assertEqual(dict(SEEN)["/storage/7"], None)
        self.assertNotIn("tok", json.dumps(rec))


if __name__ == "__main__":
    unittest.main()
