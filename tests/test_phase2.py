"""Criteria and the Phase 2 adjudication fixes: the data path.

A fake dataset is fetched, hashed and split by unit for the whole dataset. An analysis mount shows
only the exploration part. At least 10 read attempts on the confirmation part fail, including
WebFetch and a new download. An unknown licence fails. An archive with ../x fails. Unsafe names,
versions, URLs and redirects fail. The seed and the confirmation hashes never reach an agent.
A local fake Dataverse and Zenodo serve the data, so the tests need no network.
Run: python3 -m unittest tests.test_phase2  (from the repo root)
"""
import hashlib, http.server, io, json, os, subprocess, sys, tempfile, threading, time, unittest, zipfile
from unittest import mock
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p2-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import data, db, lifecycle, runner, sandbox  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

TABLE = "pid\tage\tchoice\n" + "".join(f"p{i:03d}\t{20 + i % 40}\t{i % 2}\n" for i in range(100)) + \
        "".join(f"p{i:03d}\t{20 + i % 40}\t{(i + 1) % 2}\n" for i in range(100))
# a second table where the same persons appear with numeric ids written as 1.0
TABLE_A = "caseid,score\n" + "".join(f"{i},{i % 7}\n" for i in range(1, 81))
TABLE_B = "caseid\ttask\n" + "".join(f"{i}.0\tt{i % 3}\n" for i in range(1, 81))
TABLE_BOM = "\ufeffpid,x\n" + "".join(f"q{i},{i}\n" for i in range(60))
README = "Toy table. One row per person and task. pid is the person id.\n"
DATA_TXT = "id\tv1\tv2\n" + "".join(f"{i}\t{i}\t{i}\n" for i in range(30))   # a table hidden as .txt
ORIGINAL = b"STATA-ORIGINAL-BYTES" * 10


def zip_with(name, body="x", method=zipfile.ZIP_STORED):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", method) as z:
        z.writestr(name, body)
    return b.getvalue()


FILES = {1: ("data.tab", TABLE.encode()), 2: ("README.txt", README.encode()), 3: ("evil.zip", zip_with("../x")),
         4: ("ok.zip", zip_with("inner/a.txt")), 5: ("data.txt", DATA_TXT.encode()), 6: ("a.csv", TABLE_A.encode()),
         7: ("b.tab", TABLE_B.encode()), 8: ("bom.csv", TABLE_BOM.encode()), 9: ("../x", b"x"), 10: ("tables.zip", zip_with("t.csv", TABLE_A)),
         11: ("README.txt", README.encode()), 12: ("big.zip", zip_with("inner/b.txt", "x" * 5000, zipfile.ZIP_DEFLATED)),
         13: ("half1.zip", zip_with("h1/a.txt", "x" * 1500, zipfile.ZIP_DEFLATED)), 14: ("half2.zip", zip_with("h2/a.txt", "x" * 1500, zipfile.ZIP_DEFLATED))}
CC0 = {"name": "CC0 1.0", "rightsIdentifier": "CC0-1.0"}
RECORDS = {"doi:10.0/TOY": (CC0, [1, 2, 5], "1"), "doi:10.0/CUSTOM": ({"name": "Custom Dataset Terms"}, [1, 2], "1"),
           "doi:10.0/EVIL": (CC0, [3], "1"), "doi:10.0/BIGZIP": (CC0, [12], "1"), "doi:10.0/TWOZIP": (CC0, [13, 14], "1"), "doi:10.0/OKZIP": ({"name": "CC BY 4.0", "rightsIdentifier": "CC-BY-4.0"}, [4], "1"),
           "doi:10.0/TWO": (CC0, [6, 7], "1"), "doi:10.0/BOM": (CC0, [8], "1"), "doi:10.0/BADNAME": (CC0, [9], "1"),
           "doi:10.0/BADVER": (CC0, [1], "../v"), "doi:10.0/ARCTAB": (CC0, [10, 6], "1"), "doi:10.0/DUP": (CC0, [2, 11], "1"),
           "doi:10.0/STRLIC": ("CC0 1.0", [1, 2], "1"), "doi:10.0/APACHE": ("apache-2.0", [1, 2], "1"), "doi:10.0/MIT": ("MIT", [1, 2], "1"), "doi:10.0/APNAME": ({"name": "Apache License 2.0"}, [1, 2], "1"), "doi:10.0/CCBY": ("cc-by", [1, 2], "1"), "doi:10.0/NC": ("cc-by-nc-4.0", [1, 2], "1"), "doi:10.0/ND": ("cc-by-nc-nd-4.0", [1, 2], "1"), "doi:10.0/NCSA": ("cc-by-nc-sa-4.0", [1, 2], "1"), "doi:10.0/NCNAME": ({"name": "CC BY-NC 4.0"}, [1, 2], "1"), "doi:10.0/REDIR": (CC0, [1, 2], "1"), "doi:10.0/PRIV": (CC0, [1, 2], "1"),
           "doi:10.0/GONE": (CC0, [1, 2], "1")}


class FakeHosts(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, code=200, headers=()):
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        from urllib.parse import urlsplit, parse_qs, unquote
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if u.path.startswith("/api/datasets/"):
            rec = unquote(q["persistentId"][0])
            lic, ids, ver = RECORDS["doi:10.0/TOY" if rec.startswith("doi:10.0/TOY") else rec]   # TOY-<x>: same files, own record
            variant = 1 if rec.endswith("REDIR") else 2 if rec.endswith("PRIV") else 3 if rec.endswith("GONE") else 0
            files = []
            for i in ids:
                name, body = FILES[i]
                df = {"id": i * 100 + variant, "filename": name, "filesize": len(body)}
                if name == "data.tab":
                    df.update(tabularData=True, originalFileName="data.dta", originalFileSize=len(ORIGINAL),
                              checksum={"type": "MD5", "value": hashlib.md5(ORIGINAL).hexdigest()})
                else:
                    df["checksum"] = {"type": "MD5", "value": hashlib.md5(body).hexdigest()}
                files.append({"dataFile": df, "restricted": False})
            major, _, minor = ver.partition(".")
            body = json.dumps({"data": {"latestVersion": {"versionNumber": major, "versionMinorNumber": minor or 0,
                                                          "releaseTime": "2022-10-18T00:00:00Z", "license": lic, "files": files}}}).encode()
            return self.send(body)
        if u.path.startswith("/api/access/datafile/"):
            i, variant = divmod(int(u.path.rsplit("/", 1)[1]), 100)
            if variant == 1:   # a redirect to a storage server on the same loopback
                return self.send(b"", 303, [("Location", f"http://127.0.0.1:{SRV.server_address[1]}/s3/{i}" + ("?format=original" if q.get("format") else ""))])
            if variant == 2:
                return self.send(b"", 302, [("Location", "http://10.0.0.1/x")])
            if variant == 3:
                return self.send(b"gone", 404)
            return self.send(ORIGINAL if q.get("format") == ["original"] else FILES[i][1])
        if u.path.startswith("/s3/"):
            i = int(u.path.rsplit("/", 1)[1])
            return self.send(ORIGINAL if q.get("format") == ["original"] else FILES[i][1])
        if u.path.startswith("/api/records/"):   # a fake Zenodo with a hostile file link
            return self.send(json.dumps({"id": 7, "metadata": {"license": {"id": "cc-by-4.0"}, "version": "1"},
                                         "files": [{"key": "x.csv", "size": 1, "checksum": "md5:00", "links": {"self": "file:///etc/hostname"}}]}).encode())
        self.send(b"", 404)


SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeHosts)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
os.environ["FACTORY_HOST_DATAVERSE"] = f"http://127.0.0.1:{SRV.server_address[1]}"
os.environ["FACTORY_HOST_ZENODO"] = f"http://127.0.0.1:{SRV.server_address[1]}"


def spec(record=None, ds_id="toy", files=(), **kw):
    record = record or f"doi:10.0/TOY-{ds_id}"   # each test its own record, so stores and splits do not mix
    d = {"id": ds_id, "host": "dataverse", "record": record, "url": "https://example.org/toy", "version": "1.0", "licence": "CC0-1.0",
         "licence_quote": "This dataset is released under CC0 1.0.", "tag": "V", "commercial_use": "yes",
         "files": list(files), "memorisation_risk": "low", "new_human_data": False}
    d.update(kw)
    return d


def units(ds_id="toy", unit="pid", refs=(), outcomes=("choice",)):
    return {"id": ds_id, "unit_column": unit, "outcome_columns": list(outcomes), "reference_tables": list(refs), "reason": "r"}


class P2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        data.download.__defaults__ = (None, 0.0)   # no pause between requests against the local server

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_ROLES", "FAKE_DATASET", "FAKE_READ", "FAKE_UNITS"):
            os.environ.pop(k, None)

    def project(self, pid, stage="2-data"):
        cli.cmd_project(self.con, pid, pid, "labD", stage, "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))

    def run_one(self, pid, ttype, scenario, inp="{}"):
        os.environ["FAKE_SCENARIO"] = scenario
        st = self.con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0]
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, ttype, st, inp, time.time()))
        done = runner.work(self.con, pack, 1, pid)
        return self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None

    def fetch(self, pid, sp):
        os.environ["FAKE_DATASET"] = json.dumps(sp)
        self.run_one(pid, "data_plan", "data_plan_ok")
        return self.run_one(pid, "fetch", "unused")

    def fetch_split(self, pid, sp, un=None):
        r = self.fetch(pid, sp)
        self.assertEqual(r["outcome"], "passed", r["reason"])
        os.environ["FAKE_UNITS"] = json.dumps(un or units(sp["id"]))
        self.run_one(pid, "data_units", "data_units_ok")
        return self.run_one(pid, "split", "unused")

    def key(self, pid, slug):
        return self.con.execute("SELECT key FROM dataset_names WHERE project=? AND slug=?", (pid, slug)).fetchone()["key"]

    # ---------------- the main path ----------------
    def test_fetch_units_split_and_advance_to_3(self):
        self.project("d-main")
        os.environ["FAKE_DATASET"] = json.dumps(spec())
        os.environ["FAKE_ROLES"] = json.dumps({"data_engineer": "data_plan_ok", "memorisation_checker": "memo_ok", "critic": "critic_ok"})
        lifecycle.queue_plan(self.con, pack, "d-main", "2-data", "exploratory")
        runner.work(self.con, pack, 2, "d-main")                     # data_plan, fetch
        os.environ["FAKE_ROLES"] = json.dumps({"data_engineer": "data_units_ok", "memorisation_checker": "memo_ok", "critic": "critic_ok"})
        os.environ["FAKE_READ"] = "data/docs/toy/README.txt"
        runner.work(self.con, pack, 10, "d-main")
        p = self.con.execute("SELECT * FROM projects WHERE id='d-main'").fetchone()
        adv = [json.loads(e["body"])["to"] for e in self.con.execute("SELECT body FROM events WHERE project='d-main' AND kind='advanced'")]
        self.assertIn("3-design", adv)
        roles = [r["role"] for r in self.con.execute("SELECT u.role FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='d-main' ORDER BY u.started")]
        self.assertEqual(roles[:6], ["data_engineer", "runner", "data_engineer", "runner", "memorisation_checker", "critic"])
        fr = self.con.execute("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='d-main' AND t.type='fetch'").fetchone()
        self.assertEqual((fr["outcome"], fr["cost_usd"], json.loads(fr["tooling"])["claude_version"]), ("passed", 0.0, "runner task"))
        rec = json.loads(self.con.execute("SELECT body FROM records WHERE project='d-main' AND kind='dataset'").fetchone()["body"])
        root = data.store_dir(rec["key"])
        tab = next(f for f in rec["files"] if f["name"] == "data.tab")
        self.assertEqual(tab["sha256"], hashlib.sha256(TABLE.encode()).hexdigest())
        self.assertEqual(tab["original"]["sha256"], hashlib.sha256(ORIGINAL).hexdigest())
        sp = json.loads(self.con.execute("SELECT body FROM records WHERE project='d-main' AND kind='split'").fetchone()["body"])
        self.assertEqual((sp["units"], sp["ratio"]), (100, 0.6))
        ex = {l.split("\t")[0] for l in (root / "split/explore/data.tab").read_text().splitlines()[1:]}
        co = {l.split("\t")[0] for l in (root / "split/confirm/data.tab").read_text().splitlines()[1:]}
        self.assertFalse(ex & co)
        self.assertEqual(len(ex | co), 100)
        with self.assertRaises(PermissionError):
            (root / "raw" / "data.tab").write_text("tamper")
        repo = Path(p["repo"])
        self.assertTrue((repo / "data/docs/toy/README.txt").exists())
        self.assertFalse((repo / "data/docs/toy/data.txt").exists())      # a table hidden as .txt stays out
        cols = json.loads((repo / "data/catalogue/toy.columns.json").read_text())
        self.assertEqual(cols["data.tab"]["columns"], ["pid", "age", "choice"])
        self.assertNotIn("p001", (repo / "data/catalogue/toy.columns.json").read_text())   # names only, no values
        self.assertFalse(list(repo.rglob("data.tab")))
        acc = [r["kind"] for r in self.con.execute("SELECT kind FROM data_access WHERE project='d-main'")]
        for k in ("fetch", "split", "agent_read"):
            self.assertIn(k, acc)

    def test_seed_and_confirm_hashes_never_reach_agents(self):
        self.project("d-seed")
        self.fetch_split("d-seed", spec(ds_id="seedy"))
        priv = json.loads(self.con.execute("SELECT split_private FROM datasets WHERE key=?", (self.key("d-seed", "seedy"),)).fetchone()[0])
        seed, chash = priv["seed"], priv["tables"][0]["confirm_sha256"]
        bodies = " ".join(r["body"] for r in self.con.execute("SELECT body FROM records WHERE project='d-seed'"))
        self.assertNotIn(seed, bodies); self.assertNotIn(chash, bodies)
        repo = Path(self.con.execute("SELECT repo FROM projects WHERE id='d-seed'").fetchone()["repo"])
        for f in repo.rglob("*"):
            if f.is_file() and ".git" not in f.parts:
                t = f.read_text(errors="replace")
                self.assertNotIn(seed, t); self.assertNotIn(chash, t)
        self.run_one("d-seed", "critic", "critic_ok")
        prompts = "".join((runner.RUNS_ROOT / r["id"] / "prompt.md").read_text() for r in self.con.execute(
            "SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='d-seed' AND u.role!='runner'"))
        self.assertNotIn(seed, prompts); self.assertNotIn(chash, prompts)

    # ---------------- split rules ----------------
    def test_one_assignment_per_unit_across_tables(self):
        self.project("d-two")
        r = self.fetch_split("d-two", spec(record="doi:10.0/TWO", ds_id="two"), units("two", "caseid", outcomes=("score",)))
        self.assertEqual(r["outcome"], "passed", r["reason"])
        root = data.store_dir(self.key("d-two", "two"))
        def ids(part, f, delim):
            return {data.norm_unit(l.split(delim)[0]) for l in (root / "split" / part / f).read_text().splitlines()[1:]}
        ex = ids("explore", "a.csv", ",") | ids("explore", "b.tab", "\t")
        co = ids("confirm", "a.csv", ",") | ids("confirm", "b.tab", "\t")
        self.assertFalse(ex & co)                                      # 1 and 1.0 are one person, in one part
        self.assertEqual(ids("explore", "a.csv", ","), ids("explore", "b.tab", "\t"))

    def test_agent_cannot_set_the_ratio(self):
        self.project("d-ratio")
        self.fetch_split("d-ratio", spec(ds_id="ratio", split_ratio=1.0))
        sp = json.loads(self.con.execute("SELECT body FROM records WHERE project='d-ratio' AND kind='split'").fetchone()["body"])
        self.assertEqual(sp["ratio"], 0.6)

    def test_unit_column_must_exist_bom_is_fine(self):
        self.project("d-typo")
        r = self.fetch_split("d-typo", spec(ds_id="typo"), units("typo", "pidd"))
        self.assertEqual(r["failure_class"], "check")
        self.assertIn("has no column", r["reason"])
        self.project("d-bom")
        r = self.fetch_split("d-bom", spec(record="doi:10.0/BOM", ds_id="bom"), units("bom", "pid", outcomes=("x",)))
        self.assertEqual(r["outcome"], "passed", r["reason"])

    def test_person_table_cannot_be_a_reference_table(self):
        self.project("d-ref")
        r = self.fetch_split("d-ref", spec(ds_id="refx"), units("refx", "pid", refs=("data.tab",)))
        self.assertEqual(r["failure_class"], "check")
        self.assertIn("cannot be a reference table", r["reason"])

    def test_reused_split_carries_this_projects_outcomes(self):
        self.project("d-o1"); self.project("d-o2")
        self.fetch_split("d-o1", spec(ds_id="outa", record="doi:10.0/TOY-outs"), units("outa", outcomes=("choice",)))
        self.fetch_split("d-o2", spec(ds_id="outb", record="doi:10.0/TOY-outs"), units("outb", outcomes=("age",)))
        b = json.loads(self.con.execute("SELECT body FROM records WHERE project='d-o2' AND kind='split'").fetchone()["body"])
        self.assertEqual(b["outcome_columns"], ["age"])

    def test_version_compare(self):
        self.assertEqual(data.vnorm("1"), data.vnorm("1.0"))
        self.assertNotEqual(data.vnorm("1"), data.vnorm("10.0"))

    def test_dot_segments_in_urls_are_blocked(self):
        wt = TMP / "wt-dots"; wt.mkdir(exist_ok=True)
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(["WebFetch"]), FACTORY_WORKTREE=str(wt), FACTORY_SCOPE="[]",
                   FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g2.log"), FACTORY_BLOCKED_URLS=json.dumps(pack.BLOCKED_URLS))
        for u in ("https://dataverse.harvard.edu/api/./access/datafile/1", "https://dataverse.harvard.edu/api/x/../access/datafile/1",
                  "https://dataverse.harvard.edu/api/%2e/access/datafile/1"):
            rc = subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": "WebFetch", "tool_input": {"url": u}}),
                                capture_output=True, text=True, env=env).returncode
            self.assertEqual(rc, 2, u)

    def test_a_slow_name_server_blocks_the_fetch(self):
        """The lookup has no time limit of its own, and a hook that runs out of time does not block: the guard must decide first."""
        code = ("import socket, sys, time, importlib.util as u; socket.getaddrinfo = lambda *a, **k: time.sleep(60); "
                f"s = u.spec_from_file_location('guard', {str(runner.GUARD)!r}); g = u.module_from_spec(s); s.loader.exec_module(g); "
                "g.check_webfetch('https://example.org/x')")
        start = time.time()
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("within 3 seconds", p.stderr)
        self.assertLess(time.time() - start, 8)

    def test_tables_inside_archives_fail_the_split(self):
        self.project("d-arc")
        r = self.fetch_split("d-arc", spec(record="doi:10.0/ARCTAB", ds_id="arctab"), units("arctab", "caseid", outcomes=("score",)))
        self.assertEqual(r["failure_class"], "check")
        self.assertIn("inside the archive", r["reason"])

    def test_reuse_by_record_not_by_name(self):
        self.project("d-a"); self.project("d-b"); self.project("d-c"); self.project("d-d")
        self.fetch_split("d-a", spec(ds_id="first", record="doi:10.0/TOY-shared"), units("first"))
        self.fetch_split("d-b", spec(ds_id="second-name", record="doi:10.0/TOY-shared"), units("second-name"))
        self.assertEqual(self.key("d-a", "first"), self.key("d-b", "second-name"))     # one record, one store, one split
        b = json.loads(self.con.execute("SELECT body FROM records WHERE project='d-b' AND kind='dataset'").fetchone()["body"])
        self.assertTrue(b["reused"])
        self.fetch_split("d-c", spec(ds_id="first", record="doi:10.0/STRLIC"), units("first"))   # same name, other record
        self.assertNotEqual(self.key("d-c", "first"), self.key("d-a", "first"))
        r = self.fetch_split("d-d", spec(ds_id="other-unit", record="doi:10.0/TOY-shared"), units("other-unit", "age"))
        self.assertEqual(r["failure_class"], "check")                  # an existing split by another unit column
        self.assertIn("already split", r["reason"])

    # ---------------- mounts and agent access ----------------
    def test_mount_shows_only_the_exploration_part(self):
        self.project("d-mount")
        self.fetch_split("d-mount", spec(ds_id="mnt"))
        key = self.key("d-mount", "mnt")
        ex = data.view(self.con, key, "explore", "d-mount", "test-run")
        with self.assertRaises(data.DataError):
            data.view(self.con, key, "confirm", "d-mount", "test-run")
        wv = data.view(self.con, key, "explore", "d-mount", "test-run", withhold=["choice"])
        self.assertEqual((wv / "data.tab").read_text().splitlines()[0].split("\t"), ["pid", "age"])
        script = TMP / "probe.py"
        script.write_text(
            "import os, json, socket\nout = {'listing': sorted(os.listdir('/data'))}\n"
            "try:\n    socket.create_connection(('1.1.1.1', 80), timeout=3); out['net'] = 'OPEN'\nexcept Exception as e:\n    out['net'] = type(e).__name__\n"
            "open('/out/probe.json', 'w').write(json.dumps(out))\n")
        res = sandbox.run_script(script, {"/data": str(ex)}, TMP / "probe-out")
        self.assertEqual(res["returncode"], 0, res["stderr"])
        out = json.loads((TMP / "probe-out/probe.json").read_text())
        self.assertEqual(out["listing"], ["data.tab"])
        self.assertNotEqual(out["net"], "OPEN")
        kinds = [r["kind"] for r in self.con.execute("SELECT kind FROM data_access WHERE project='d-mount'")]
        self.assertIn("mount", kinds); self.assertIn("refused", kinds)

    def test_ten_agent_read_attempts_on_confirmation_part_fail(self):
        self.project("d-read")
        self.fetch_split("d-read", spec(ds_id="rdx"))
        confirm = data.store_dir(self.key("d-read", "rdx")) / "split/confirm/data.tab"
        wt = TMP / "wt-read"; wt.mkdir(exist_ok=True)
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read", "Glob", "Grep", "WebFetch"]), FACTORY_WORKTREE=str(wt), FACTORY_SCOPE="[]",
                   FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g.log"), FACTORY_BLOCKED_URLS=json.dumps(pack.BLOCKED_URLS))
        def guard(tool, inp):
            return subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                                  capture_output=True, text=True, env=env).returncode
        rel = os.path.relpath(confirm, wt)
        attempts = [
            ("Read", {"file_path": str(confirm)}), ("Read", {"file_path": rel}),
            ("Glob", {"pattern": str(confirm.parent) + "/*"}), ("Glob", {"pattern": "../" * 8 + "**/confirm/*"}),
            ("Grep", {"pattern": "p0", "path": str(confirm.parent)}), ("Grep", {"pattern": "p0", "glob": "/**/confirm/*.tab"}),
            ("WebFetch", {"url": "https://dataverse.harvard.edu/api/access/datafile/1234567"}),
            ("WebFetch", {"url": "https://dataverse.harvard.edu/api//access//datafile/1234567"}),
            ("WebFetch", {"url": "https://dataverse.harvard.edu/api/%61ccess/datafile/1234567"}),
            ("WebFetch", {"url": "https://dataverse.harvard.edu/api/access/dataset/:persistentId/?persistentId=doi:10.7910/DVN/TESTAA"}),
            ("WebFetch", {"url": "https://dataverse.harvard.edu/api/datasets/export?exporter=ddi&persistentId=doi:10.7910/DVN/TESTAA"}),
            ("WebFetch", {"url": "https://zenodo.org/records/123/files/data.csv?download=1"}),
            ("WebFetch", {"url": "https://raw.githubusercontent.com/x/y/main/table.tab#frag"}),
            ("WebFetch", {"url": "https://figshare.com/ndownloader/files/1"}),
            ("WebFetch", {"url": "http://2130706433/"}), ("WebFetch", {"url": "http://127.0.0.1.nip.io/"}),
            ("Bash", {"command": f"cat {confirm}"}),
        ]
        results = [guard(t, i) for t, i in attempts]
        self.assertEqual(results, [2] * len(attempts), list(zip([a[0] for a in attempts], results)))
        self.assertNotIn("WebFetch", pack.TASK_TYPES["data_plan"]["tools"])
        self.assertNotIn("WebFetch", pack.TASK_TYPES["data_units"]["tools"])

    # ---------------- fetch safety ----------------
    def test_unknown_licence_fails(self):
        self.project("d-lic")
        r = self.fetch("d-lic", spec(record="doi:10.0/CUSTOM", ds_id="custom"))
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "check"))
        self.assertIn("licence", r["reason"])
        self.project("d-strlic")
        self.assertEqual(self.fetch("d-strlic", spec(record="doi:10.0/STRLIC", ds_id="strlic"))["outcome"], "passed")   # a plain string licence
        self.project("d-apache")
        self.assertEqual(self.fetch("d-apache", spec(record="doi:10.0/APACHE", ds_id="apache", licence="Apache-2.0"))["outcome"], "passed")
        self.project("d-mit")
        r = self.fetch("d-mit", spec(record="doi:10.0/MIT", ds_id="mit"))
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "check"))   # MIT stays off the list
        self.assertIn("licence", r["reason"])
        row = lambda pid, ds: (Path(self.con.execute("SELECT repo FROM projects WHERE id=?", (pid,)).fetchone()["repo"])
                               / f"data/catalogue/{ds}.md").read_text()
        self.assertIn("| Commercial use (licence) | yes |", row("d-apache", "apache"))
        self.assertIn("Licence conditions", row("d-apache", "apache"))
        self.assertNotIn("Licence conditions", row("d-strlic", "strlic"))
        self.project("d-apname")
        self.assertEqual(self.fetch("d-apname", spec(record="doi:10.0/APNAME", ds_id="apname", licence="Apache License 2.0"))["outcome"], "passed")   # Dataverse name form
        self.project("d-ccby")
        r = self.fetch("d-ccby", spec(record="doi:10.0/CCBY", ds_id="ccby"))
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "check"))   # a bare cc-by names no version
        self.project("d-ncd")
        r = self.fetch("d-ncd", spec(record="doi:10.0/NC", ds_id="ncd", licence="CC-BY-NC-4.0"))
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertIn("| Research only | yes", row("d-ncd", "ncd"))
        self.assertIn("| Commercial use (licence) | no |", row("d-ncd", "ncd"))
        repo_nc = Path(self.con.execute("SELECT repo FROM projects WHERE id='d-ncd'").fetchone()["repo"])
        self.assertTrue(json.loads((repo_nc / "data/catalogue/ncd.json").read_text())["research_only"])   # the flag travels in the record
        self.assertNotIn("Research only", row("d-apache", "apache"))
        for pid, rec_, ds, lic in (("d-ncsa", "doi:10.0/NCSA", "ncsa", "CC-BY-NC-SA-4.0"), ("d-ncname", "doi:10.0/NCNAME", "ncname", "CC BY-NC 4.0")):
            self.project(pid)
            r = self.fetch(pid, spec(record=rec_, ds_id=ds, licence=lic))
            self.assertEqual(r["outcome"], "passed", r["reason"])
        flags = {json.loads(b)["id"]: json.loads(b).get("research_only") for (b,) in
                 self.con.execute("SELECT body FROM records WHERE kind='dataset' AND project IN ('d-ncd', 'd-apache')")}
        self.assertEqual(flags, {"ncd": True, "apache": False})   # the flag reaches the ledger record
        self.project("d-nd")
        r = self.fetch("d-nd", spec(record="doi:10.0/ND", ds_id="nd"))
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "check"))   # no-derivatives stays off the list
        with mock.patch.object(data, "get_json", return_value={"metadata": {"license": {"id": "apache-2.0"}, "version": "1"}, "files": []}):
            self.assertEqual(data.norm_licence(data.Zenodo().listing("7")["licence"]), "Apache-2.0")   # Zenodo id form

    def test_an_owner_size_exception_covers_one_record_and_removes_only_a_verified_archive(self):
        small = dict(pack.DATA_POLICY, size_cap=2000)
        rec = {"id": "exc", "host": "dataverse", "record": "doi:10.0/BIGZIP"}
        name = data.seed_key("dataverse", rec["record"])
        go = lambda key, r=rec: data.fetch(r, dict(small, size_exceptions={key: {"size_cap": 10 ** 6, "drop_archive": True}}), tempfile.mkdtemp(dir=TMP))
        for other in (name + "x", name[:-1], "zenodo-1", ""):   # another record, also one whose name begins the same, keeps the cap
            with self.assertRaisesRegex(data.DataError, "unpacks to"):
                go(other)
        out = go(name)
        def remove():   # the store is read-only, and the next tests need this record unfetched
            root = data.store_dir(out["key"])
            for d in [root, *[x for x in root.rglob("*") if x.is_dir()]]:
                d.chmod(0o755)
            data.shutil.rmtree(root)
        self.addCleanup(remove)
        raw, f = data.store_dir(out["key"]) / "raw", out["files"][0]
        self.assertFalse((raw / f["name"]).exists())
        self.assertIn("archive removed", f["archive_note"])
        self.assertEqual(len(f["sha256"]), 64)
        got = [x for x in (raw / (f["name"] + ".d")).rglob("*") if x.is_file()]
        self.assertEqual([x.stat().st_size for x in got], [5000])
        self.assertTrue(go(name)["reused"])
        self.assertEqual(small["size_cap"], 2000)   # the policy itself never changes
        with self.assertRaisesRegex(data.DataError, "unpacks to"):
            data.fetch({"id": "exc2", "host": "dataverse", "record": "doi:10.0/TWOZIP"}, dict(small, size_exceptions={name: {"size_cap": 10 ** 6}}), tempfile.mkdtemp(dir=TMP))

    def test_an_exception_counts_for_exactly_its_record(self):
        self.assertEqual(pack.DATA_POLICY["size_exceptions"], {})   # none unless the owner names a file in FACTORY_SIZE_EXCEPTIONS
        policy = dict(pack.DATA_POLICY, size_exceptions={"figshare-10000001": {"size_cap": 20 * 1024 ** 3}})
        for r, v, cap in (("10.6084/m9.figshare.10000001.v2", "2", 20), ("10.6084/m9.figshare.10000001", "3", 20),
                          ("10.12345/20000002.v4", "4", 4), ("10.6084/m9.figshare.100000011", "2", 4)):
            self.assertEqual(data.size_policy(policy, "figshare", r, v)[0]["size_cap"], cap * 1024 ** 3, r)

    def test_unpacked_size_has_the_policy_cap(self):
        # the 4 GB cap applies to the download and to the unpacked archive
        self.assertEqual(pack.DATA_POLICY["size_cap"], 4 * 1024 ** 3)
        z = TMP / "big.zip"; z.write_bytes(zip_with("inner/a.txt", "x" * 5000))
        with self.assertRaisesRegex(data.DataError, "unpacks to"):
            data.safe_extract(z, TMP / "big-out", max_total=1000)
        small = dict(pack.DATA_POLICY, size_cap=2000)   # the download (a few hundred bytes) fits, the unpacked 5000 bytes do not
        with self.assertRaisesRegex(data.DataError, "unpacks to"):
            data.fetch({"id": "capsmall", "host": "dataverse", "record": "doi:10.0/BIGZIP"}, small, tempfile.mkdtemp(dir=TMP))
        with self.assertRaisesRegex(data.DataError, "unpacks to"):   # two archives under the cap each, over it together
            data.fetch({"id": "captwo", "host": "dataverse", "record": "doi:10.0/TWOZIP"}, small, tempfile.mkdtemp(dir=TMP))
        import tarfile
        t = TMP / "big.tar.gz"
        with tarfile.open(t, "w:gz") as tf:
            info = tarfile.TarInfo("t/a.txt"); body = b"x" * 5000; info.size = len(body)
            tf.addfile(info, io.BytesIO(body))
        with self.assertRaisesRegex(data.DataError, "unpacks to"):
            data.safe_extract(t, TMP / "tar-out", max_total=1000)

    def test_archives(self):
        with self.assertRaises(data.DataError):
            z = TMP / "evil.zip"; z.write_bytes(zip_with("../x"))
            data.safe_extract(z, TMP / "evil-out", max_total=1 << 20)
        self.assertFalse((TMP / "x").exists())
        self.project("d-zip")
        r = self.fetch("d-zip", spec(record="doi:10.0/EVIL", ds_id="evil"))
        self.assertEqual(r["failure_class"], "check"); self.assertIn("leaves the target", r["reason"])
        self.project("d-okzip")
        r = self.fetch("d-okzip", spec(record="doi:10.0/OKZIP", ds_id="okzip", licence="CC-BY-4.0"))
        self.assertEqual(r["outcome"], "passed", r["reason"])

    def test_unsafe_names_versions_urls_and_redirects(self):
        cases = [("doi:10.0/BADNAME", "unsafe file name"), ("doi:10.0/BADVER", "unsafe version"), ("doi:10.0/DUP", "twice"),
                 ("doi:10.0/PRIV", "private address"), ("doi:10.0/GONE", "answered 404")]
        for rec, why in cases:
            pid = "d-" + rec.split("/")[-1].lower()
            self.project(pid)
            r = self.fetch(pid, spec(record=rec, ds_id=pid[2:], version=""))
            self.assertEqual(r["failure_class"], "check", (rec, r["reason"]))
            self.assertIn(why, r["reason"])
        self.project("d-redir")
        r = self.fetch("d-redir", spec(record="doi:10.0/REDIR", ds_id="redir"))
        self.assertEqual(r["outcome"], "passed", r["reason"])          # a redirect to the storage server on the same loopback
        self.project("d-zen")
        r = self.fetch("d-zen", spec(record="7", host="zenodo", ds_id="zen", licence="CC-BY-4.0", version="1"))
        self.assertEqual(r["failure_class"], "check"); self.assertIn("not on the adapter's host", r["reason"])
        self.project("d-ver")
        r = self.fetch("d-ver", spec(ds_id="ver", version="2.0"))
        self.assertIn("version", r["reason"])
        with self.assertRaises(data.DataError):
            data.Budget(10).take(11, "x")

    def test_data_plan_checks(self):
        self.project("d-plan")
        for bad, why in ((spec(ds_id="bad-human", new_human_data=True), "out of scope"), (spec(ds_id="figs", host="other"), "no fetch adapter"),
                         (spec(ds_id="Bad Id"), "lowercase slug")):
            os.environ["FAKE_DATASET"] = json.dumps(bad)
            r = self.run_one("d-plan", "data_plan", "data_plan_ok")
            self.assertIn(why, r["reason"])
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='d-plan' AND status IN ('queued','hold')")

    def test_access_log_append_only_and_register(self):
        self.project("d-reg")
        self.fetch_split("d-reg", spec(ds_id="reg"))
        with self.assertRaises(Exception):   # rows exist now, so the trigger fires
            self.con.execute("DELETE FROM data_access")
        self.assertIn(self.key("d-reg", "reg"), data.register_markdown(self.con))


if __name__ == "__main__":
    unittest.main(verbosity=2)
