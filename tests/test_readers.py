"""Data readers (DATA-READERS-PLAN, pass tests 1 to 17): survey, reader spec, convert, .mat, PDF text, Lab A URLs.

A local fake Zenodo serves fake deposits, so the tests need no network. The readers run in the real sandbox. JSON,
JSONL and PDF tests use a venv from an empty lock (the reader uses the standard library for them). The .mat tests
build the pinned analysis lock from the local uv cache only (UV_OFFLINE) and skip if that is not possible.
Run: python3 -m unittest tests.test_readers  (from the repo root)
"""
import hashlib, http.server, io, json, os, random, shutil, string, subprocess, sys, tempfile, threading, time, unittest, zipfile
from unittest import mock
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-readers-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import analysis, data, db  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
FULL_LOCK = ROOT / "factory" / "packs" / "research" / "envs" / "analysis" / "requirements.lock"
PLANT = "PLANTED-VALUE-7731"
rng = random.Random(5)


def zipped(members):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, body in members.items():
            z.writestr(n, body)
    return b.getvalue()


def words(n, k=6):
    """n distinct lower-case words without digits: key-rule names that are data all the same."""
    out = set()
    while len(out) < n:
        out.add("".join(rng.choice(string.ascii_lowercase) for _ in range(k)))
    return sorted(out)


NAMES = words(30, 5)


def pdf(pages):
    """A minimal PDF with one text line per list item on each page (Helvetica). An empty page has no text, as a scan."""
    esc = lambda t: t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages))), len(pages))).encode(),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, lines in enumerate(pages):
        body = "BT /F1 10 Tf 40 760 Td 13 TL " + " ".join(f"({esc(l)}) Tj T*" for l in lines) + " ET"
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
                    f"/Contents {5 + 2 * i} 0 R >>".encode())
        objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream".encode())
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()


PROSE = ["This codebook describes a choice task.", "Each participant saw two gambles and picked one.",
         "The person identifier is the column pid."]
TABLE_PAGE = [f"{i}  {i * 3}  {i * 7}  {i * 11}" for i in range(1, 12)]
MEANS = ["Participants were 34.2 years old on average (SD 5.1), 61.3% female,", "with a mean score of 12.7 and a median of 11.5."]
IDS_PAGE = ["Example rows come from " + ", ".join(NAMES[:6]) + " and others."]
REC_JSON = {"records": [{"pid": f"p{i:03d}", "answer": PLANT if i == 7 else f"a{i}", "rt": i / 10, **({"opt": 1} if i < 312 else {})}
                        for i in range(1000)],
            "by_user": {w: {"n": 1} for w in words(200)},                       # 200 keys: a map, never names
            "panel": {f"P{i:02d}": {"score": i} for i in range(1, 31)}}         # P01 to P30: a map by the key rule
NAMED_JSON = {"rows": [{n: 1 for n in NAMES[:5]} for _ in range(40)]}           # names of the id column as keys
NAME_TABLE = "name\tx\n" + "".join(f"{n}\t{i}\n" for i, n in enumerate(NAMES))
DEPOSITS = {
    "101": [("data.json", json.dumps(REC_JSON).encode()), ("README.txt", b"Fake deposit. pid is the person.\n")],
    "102": [("sessions.zip", zipped({"sub-017_cond-B.json": json.dumps({"trials": [{"x": 1}]}),
                                    "sub-018_cond-A.json": json.dumps({"trials": [{"x": 2}]}),
                                    "__MACOSX/._sub-017_cond-B.json": "junk"}))],
    "103": [("names.tab", NAME_TABLE.encode()), ("named.json", json.dumps(NAMED_JSON).encode())],
    "105": [("codebook.pdf", pdf([PROSE, TABLE_PAGE, MEANS, IDS_PAGE])), ("names.tab", NAME_TABLE.encode())],
    "106": [("scan.pdf", pdf([[], []])), ("README.txt", b"A scanned codebook.\n")],
}


class FakeZenodo(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, code=200):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parts = self.path.strip("/").split("/")
        if parts[:2] == ["api", "records"] and len(parts) == 3:
            rid = parts[2]
            files = [{"key": n, "size": len(b), "checksum": "md5:" + hashlib.md5(b).hexdigest(),
                      "links": {"self": f"{BASE}/files/{rid}/{n}"}} for n, b in DEPOSITS[rid]]
            return self.send(json.dumps({"metadata": {"license": {"id": "cc0-1.0"}, "version": "1",
                                                      "publication_date": "2025-01-01"}, "files": files}).encode())
        if parts[0] == "files":
            return self.send(dict(DEPOSITS[parts[1]])[parts[2]])
        self.send(b"{}", 404)


SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeZenodo)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{SRV.server_address[1]}"
SAVED = {}


def setUpModule():
    """The fake host, the empty lock and no request pause for this module only: the suite runs every module in one
    process, and another module's fake host must stay its own."""
    SAVED.update(env={k: os.environ.get(k) for k in ("FACTORY_HOST_ZENODO", "FACTORY_ANALYSIS_LOCK")},
                 defaults=data.download.__defaults__, lock=pack.ANALYSIS_LOCK)
    os.environ["FACTORY_HOST_ZENODO"] = BASE
    os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
    pack.ANALYSIS_LOCK = EMPTY_LOCK
    data.download.__defaults__ = (None, 0.0)


def tearDownModule():
    for k, v in SAVED["env"].items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    data.download.__defaults__, pack.ANALYSIS_LOCK = SAVED["defaults"], SAVED["lock"]


def spec(rid, **k):
    return {"id": f"D-{rid}", "host": "zenodo", "record": rid, **k}


def text_of(folder):
    return "\n".join(p.read_text(errors="replace") for p in Path(folder).rglob("*") if p.is_file())


class Survey(unittest.TestCase):
    """Pass tests 1, 2, 3 and 14."""

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.wt = TMP / "wt-survey"
        cls.rec = data.fetch(spec("101"), pack.DATA_POLICY, cls.wt)
        cls.schema = json.loads((cls.wt / "data" / "catalogue" / "D-101.schema.json").read_text())

    def paths(self, schema=None):
        return {tuple(r["path"]): r for f in (schema or self.schema)["files"] for r in f.get("paths", [])}

    def test_1_planted_value_and_id_keys_never_show(self):
        self.assertNotIn(PLANT, text_of(self.wt / "data" / "catalogue"))
        self.assertNotIn(PLANT, json.dumps(self.rec))
        out = pack.fetch_task({"datasets": [spec("101")], "policy": pack.DATA_POLICY}, TMP / "wt-survey-2")
        self.assertNotIn(PLANT, json.dumps(out))                          # the handoff and the dataset records
        p = self.paths()
        self.assertEqual(p[("by_user",)]["map"], "under 1k")               # 200 keys show as map(bucket)
        self.assertEqual(p[("panel",)]["map"], "under 1k")                 # P01 to P30 too
        self.assertIn(("panel", "{}", "score"), p)                          # the values of a map keep their shape
        text = json.dumps(self.schema)
        for k in ("P01", "P30"):
            self.assertNotIn(k, text)
        self.assertFalse(any(w in text for w in REC_JSON["by_user"]))
        self.assertEqual(p[("records", "[]", "pid")]["type"], ["string"])

    def test_2_member_names_show_only_as_patterns_and_a_planted_id_stops_the_copy(self):
        wt = TMP / "wt-names"
        data.fetch(spec("102"), pack.DATA_POLICY, wt)
        s = json.loads((wt / "data" / "catalogue" / "D-102.schema.json").read_text())
        self.assertEqual([f["pattern"] for f in s["files"]], ["sessions.zip.d/sub-<n>_cond-<a>.json"])
        self.assertEqual(s["files"][0]["files"], "under 10")
        self.assertEqual(s["skipped_files"], "under 10")                    # the __MACOSX member is skipped
        self.assertNotIn("017", json.dumps(s))
        self.assertNotIn("sub-017", text_of(wt / "data" / "catalogue"))      # also the catalogue entry, the register row
        # (a bare "017" can occur in the fake host's random port in the landing URL, so the member name is checked)
        entry = json.loads((wt / "data" / "catalogue" / "D-102.json").read_text())["files"][0]
        self.assertEqual((entry["archive_member_patterns"], entry["archive_member_count"]),
                         (["__MACOSX/._sub-<n>_cond-<a>.json", "sub-<n>_cond-<a>.json"], "under 10"))
        self.assertNotIn("archive_members", entry)
        wt3 = TMP / "wt-ids"
        rec = data.fetch(spec("103"), pack.DATA_POLICY, wt3)
        self.assertFalse((wt3 / "data" / "catalogue" / "D-103.schema.json").exists())
        self.assertTrue(str(rec["schema"]).startswith("withheld"))
        self.assertTrue((data.store_dir(rec["key"]) / "schema" / "schema.json").exists())   # it stays in the store

    def test_3_field_in_312_of_1000_records(self):
        r = self.paths()[("records", "[]", "opt")]
        self.assertEqual((r["presence"], r["count"]), ("some records", "under 1k"))
        r = self.paths()[("records", "[]", "rt")]
        self.assertEqual((r["presence"], r["count"]), ("all records", "1k or more"))

    def test_14_reuse_of_an_old_key_gets_a_survey_and_keeps_the_catalogue(self):
        key = "zenodo-999-v1"
        root = data.store_dir(key)
        (root / "raw").mkdir(parents=True)
        (root / "raw" / "x.jsonl").write_text("".join(json.dumps({"pid": i, "v": PLANT}) + "\n" for i in range(5)))
        (root / "catalogue.json").write_text(json.dumps({"id": "old", "key": key, "host": "zenodo", "record": "999", "version": "1",
                                                         "licence": "CC0-1.0", "licence_as_seen": "cc0-1.0", "release_date": "",
                                                         "landing": "x", "fetched": "x", "files": [{"name": "x.jsonl", "sha256": "0"}],
                                                         "tables": {}, "docs": []}))
        data.make_read_only(root)
        before = data.sha256(root / "catalogue.json")
        listing = {"licence": "cc0-1.0", "version": "1", "release_date": "", "landing": "x", "base": BASE,
                   "files": [{"name": "x.jsonl", "size": 1, "restricted": False, "url": BASE, "checksum": ("", "")}]}
        with mock.patch.object(data.Zenodo, "listing", lambda self, r: listing):
            rec = data.fetch(spec("999"), pack.DATA_POLICY, TMP / "wt-reuse")
        self.assertTrue(rec["reused"])
        self.assertEqual(data.sha256(root / "catalogue.json"), before)       # catalogue.json unchanged
        self.assertEqual(rec["survey"]["reader_sha256"], data.sha256(data.READERS))
        s = json.loads((TMP / "wt-reuse" / "data" / "catalogue" / "D-999.schema.json").read_text())
        self.assertEqual(s["files"][0]["json_share"], "all")
        self.assertNotIn(PLANT, json.dumps(s))
        self.assertEqual(oct((root).stat().st_mode & 0o777), "0o555")        # read-only again
        with mock.patch.object(data.Zenodo, "listing", lambda self, r: listing):
            again = data.fetch(spec("999"), pack.DATA_POLICY, TMP / "wt-reuse-2")
        self.assertNotIn("survey", again)                                    # surveyed once
        # the ingest of a fetch writes a data_access row with the reader as the script
        cli.cmd_project(self.con, "readers-p1", "t", None, "2-data", "exploratory")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('readers-p1','fetch','2-data','{}','done',0)")
        tid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES('run-r14', ?, 'runner', 0)", (tid,))
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        proj = self.con.execute("SELECT * FROM projects WHERE id='readers-p1'").fetchone()
        pack.ingest(self.con, proj, task, "run-r14", {"handoff": "x", "datasets": [rec]})
        row = self.con.execute("SELECT * FROM data_access WHERE run='run-r14' AND kind='survey'").fetchone()
        self.assertEqual(row["script_sha"], data.sha256(data.READERS))


def project(con, pid, rec):
    """A project at stage 2 that fetched rec (as the fetch ingest leaves it)."""
    cli.cmd_project(con, pid, "t", None, "2-data", "exploratory")
    con.execute("INSERT INTO dataset_names(slug, key, project, run, created) VALUES(?,?,?,?,?)", (rec["id"], rec["key"], pid, None, 0))
    con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                (pid, "dataset", "2-data", json.dumps({"id": rec["id"], "key": rec["key"]}), None, "runner", time.time()))
    return con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()


def units(rid, reader, unit="pid"):
    return {"id": f"D-{rid}", "unit_column": unit, "outcome_columns": [], "reference_tables": [], "reason": "x", "reader": reader}


RECORDS_SPEC = {"format": "json", "files": "data.json", "records": "records", "children": [], "fields": []}


class Spec(unittest.TestCase):
    """Pass test 9 (with Convert.test_9_failed_attempt) and the unit check of step 2."""

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.rec = data.fetch(spec("101"), pack.DATA_POLICY, TMP / "wt-spec")
        cls.proj = project(cls.con, "readers-p9", cls.rec)

    def test_unit_must_be_a_survey_path_or_a_capture(self):
        ok = units("101", RECORDS_SPEC)
        self.assertEqual(pack.reader_problems(self.con, self.proj, ok), [])
        bad = pack.reader_problems(self.con, self.proj, units("101", RECORDS_SPEC, unit="person"))
        self.assertTrue(any("unit 'person'" in x for x in bad), bad)
        cap = dict(RECORDS_SPEC, file_regex=r"(?P<deposit>[a-z]+)\.\w+")
        self.assertEqual(pack.reader_problems(self.con, self.proj, units("101", cap, unit="deposit")), [])
        unnamed = dict(RECORDS_SPEC, file_regex=r"([a-z]+)\.json")
        self.assertTrue(any("named groups only" in x for x in pack.reader_problems(self.con, self.proj, units("101", unnamed))))
        self.assertTrue(any("'nothere'" in x for x in pack.reader_problems(self.con, self.proj, units("101", dict(RECORDS_SPEC, fields=["nothere"])))))
        self.assertTrue(any("format" in x for x in pack.reader_problems(self.con, self.proj, units("101", dict(RECORDS_SPEC, format="xml")))))
        self.assertTrue(any("not built yet" in x for x in pack.reader_problems(self.con, self.proj, units("101", dict(RECORDS_SPEC, mode="file")))))

    def test_9_third_spec_attempt_is_refused_and_logged_attempts(self):
        pid = "readers-p9b"
        proj = project(self.con, pid, self.rec)
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, "data_units", "2-data", "{}", "done", 0))
        task = self.con.execute("SELECT * FROM tasks WHERE id=last_insert_rowid()").fetchone()
        a, b, c = (units("101", dict(RECORDS_SPEC, fields=f)) for f in ([], ["rt"], ["pid"]))
        for i, u in enumerate((a, b)):
            self.assertEqual(pack.reader_problems(self.con, proj, u), [])
            self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?, ?, 'data_engineer', 0)", (f"run-du{i}", task["id"]))
            pack.ingest(self.con, proj, task, f"run-du{i}", {"handoff": "x", "notes_file": "n.md", "datasets": [u]})
        logged = self.con.execute("SELECT script_sha FROM data_access WHERE project=? AND kind='reader_spec' ORDER BY id", (pid,)).fetchall()
        self.assertEqual([r[0] for r in logged], [data.spec_sha(a["reader"], "pid"), data.spec_sha(b["reader"], "pid")])
        self.assertEqual(pack.reader_problems(self.con, proj, a), [])                 # the same spec again is no new attempt
        third = pack.reader_problems(self.con, proj, c)
        self.assertTrue(third and "third reader spec" in third[0], third)

    def test_reader_error_text_is_a_code_and_a_bucket(self):
        e = data.ReaderError("spec_no_match", "under half", where="D-1")
        self.assertEqual(str(e), "reader spec_no_match, match share under half (D-1)")
        self.assertEqual(str(data.ReaderError("some free text " + PLANT)), "reader reader_error")
        self.assertEqual(pack.split_reason(f"ReaderError: {e}\n[...]\n{PLANT}"), "reader spec_no_match, match share under half (D-1)")

    def test_split_failure_opens_a_data_units_fix_round(self):
        pid = "readers-pfix"
        proj = project(self.con, pid, self.rec)
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, "split", "2-data", "{}", "running", 0))
        task = self.con.execute("SELECT * FROM tasks WHERE id=last_insert_rowid()").fetchone()
        self.assertEqual(pack.on_check_failure(self.con, proj, task, f"ReaderError: reader spec_no_match, match share none (D-101) {PLANT}", "run-x"), "requeued")
        new = self.con.execute("SELECT type, input FROM tasks WHERE project=? AND id>? ORDER BY id", (pid, task["id"])).fetchall()
        self.assertEqual([r["type"] for r in new], ["data_units", "split", "memorisation", "critic"])
        inp = json.loads(new[0]["input"])
        self.assertEqual(inp["split_error"], "reader spec_no_match, match share none (D-101)")
        self.assertNotIn(PLANT, new[0]["input"])


def make_store(key, files, record=None, text=False, catalogue=None):
    """A fetched dataset in the store (raw files and catalogue), as fetch leaves it, without a host. text: the page
    texts of top-level PDFs too. catalogue: more catalogue fields."""
    root = data.store_dir(key)
    (root / "raw").mkdir(parents=True)
    for n, body in files.items():
        (root / "raw" / n).parent.mkdir(parents=True, exist_ok=True)
        (root / "raw" / n).write_bytes(body if isinstance(body, bytes) else body.encode())
    (root / "catalogue.json").write_text(json.dumps({"id": key, "key": key, "host": "zenodo", "record": record or key, "version": "1",
                                                     "files": [{"name": n} for n in files if "/" not in n], "tables": {}, "docs": [],
                                                     **(catalogue or {})}))
    data.survey(root, root / "schema", key, root / "text" if text else None)
    data.make_read_only(root)
    return root


def session(i):
    return {"pid": f"p{i:03d}", "age": 20 + i % 40, "note": 'tab\there "quoted"\nsecond line',
            "stim": {"side": "L" if i % 2 else "R", "deep": {"a": {"b": {"c": i}}}},
            "trials": [{"rt": 0.1 * j, "ok": j % 2 == 0} for j in range(3)],
            "scores": {f"P{k:02d}": k * 1.5 for k in range(1, 4)}, "big": 2 ** 60 + i, "nan": float("nan")}


SESSIONS = json.dumps({"sessions": [session(i) for i in range(120)]})
CHILD_SPEC = {"format": "json", "files": "*.json", "records": "sessions", "children": ["trials", "scores"],
              "fields": ["pid", "age", "note", "stim", "big", "nan"]}


SLOW = TMP / "slow_reader.py"
SLOW.write_text("import time\ntime.sleep(30)\n")


def split_ctx(key, reader, unit="pid", ds="D-conv"):
    return {"units": [{"id": ds, "unit_column": unit, "outcome_columns": [], "reference_tables": [], "reason": "x", "reader": reader}],
            "keys": {ds: key}, "policy": pack.DATA_POLICY, "final": []}


class Convert(unittest.TestCase):
    """Pass tests 4, 5, 6, 8, 9 (failed attempt), 12, 13 and 15."""

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.root = make_store("zenodo-conv-v1", {"s.json": SESSIONS})
        cls.out = pack.split_task(split_ctx("zenodo-conv-v1", CHILD_SPEC), TMP / "wt-conv")
        cls.man = data.derived_manifest(cls.root)

    def read(self, part, t):
        _, rows = data.read_table(self.root / "split" / part / t)
        return rows

    def test_4_children_carry_unit_and_parent_key_and_follow_their_parent(self):
        self.assertEqual(sorted(self.man["tables"]), ["sessions.scores.tsv", "sessions.trials.tsv", "sessions.tsv"])
        self.assertEqual(self.man["tables"]["sessions.trials.tsv"]["columns"], ["_file", "pid", "_record", "_index", "ok", "rt"])
        self.assertEqual(self.man["tables"]["sessions.scores.tsv"]["columns"], ["_file", "pid", "_record", "_index", "value"])
        main = self.man["tables"]["sessions.tsv"]["columns"]
        self.assertEqual(main[:3], ["_file", "_record", "pid"])
        self.assertIn("stim.deep.a", main)                   # dotted to depth 3, the deeper part is JSON text
        self.assertNotIn("stim.deep.a.b", main)
        for part in ("explore", "confirm"):
            parents = {r[2] for r in self.read(part, "sessions.tsv")[1:]}
            kids = {r[1] for r in self.read(part, "sessions.trials.tsv")[1:]}
            self.assertTrue(kids and kids <= parents)          # a child row lands in its parent's part
        pub = self.out["datasets"][0]["public"]
        self.assertEqual(pub["units"], 120)
        self.assertEqual(pub["reader"]["match_share"], "all")
        self.assertEqual(pub["reader"]["tables"]["sessions.tsv"]["columns"], main)    # no column name held values
        scores = self.read("explore", "sessions.scores.tsv")
        self.assertEqual(sorted({r[3] for r in scores[1:]}), ["P01", "P02", "P03"])   # a map's keys become values, never columns
        self.assertIn("p001", data.id_values(self.root, []))                          # the value check knows derived ids
        proj = project(self.con, "readers-p4", {"id": "D-conv", "key": "zenodo-conv-v1"})
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('readers-p4','split','2-data','{}','done',0)")
        task = self.con.execute("SELECT * FROM tasks WHERE id=last_insert_rowid()").fetchone()
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES('run-r4', ?, 'runner', 0)", (task["id"],))
        self.con.execute("INSERT OR IGNORE INTO datasets(key, host, record, version, licence, created) VALUES('zenodo-conv-v1','zenodo','conv','1','CC0-1.0',0)")
        pack.ingest(self.con, proj, task, "run-r4", self.out)
        row = self.con.execute("SELECT * FROM data_access WHERE run='run-r4' AND kind='convert'").fetchone()
        self.assertEqual(row["script_sha"], data.sha256(data.READERS))

    def test_6_round_trip_and_determinism(self):
        rows = self.read("explore", "sessions.tsv")
        h = rows[0]
        r = rows[1]
        self.assertEqual(r[h.index("note")], 'tab\there "quoted"\nsecond line')
        self.assertEqual(r[h.index("nan")], "")                                    # NaN is empty
        self.assertEqual(int(r[h.index("big")]) - 2 ** 60, int(r[h.index("pid")][1:]))  # over 2^53 exact, as text
        other = make_store("zenodo-conv2-v1", {"s.json": SESSIONS})
        man2 = data.convert("zenodo-conv2-v1", CHILD_SPEC, "pid", "D-x")
        self.assertEqual({t: v["sha256"] for t, v in man2["tables"].items()}, {t: v["sha256"] for t, v in self.man["tables"].items()})
        self.assertEqual(man2["unit_index"]["sha256"], self.man["unit_index"]["sha256"])
        self.assertEqual(data.columns_of(other / "tables" / "sessions.tsv")["rows"], 120)   # columns_of reads as a stream

    def test_13_manifest_holds_every_hash_and_version(self):
        m = self.man
        for k in ("spec_sha256", "reader_sha256", "lock_sha", "python", "bwrap", "pdftotext", "inputs", "tables", "unit_index"):
            self.assertTrue(m.get(k), k)
        self.assertEqual(m["inputs"], {"s.json": data.sha256(self.root / "raw" / "s.json")})
        self.assertEqual(m["reader_sha256"], data.sha256(data.READERS))
        self.assertEqual(m["spec_sha256"], data.spec_sha(CHILD_SPEC, "pid"))
        for t, v in m["tables"].items():
            self.assertEqual(v["sha256"], data.sha256(self.root / "tables" / t))
            self.assertEqual(v["rows"], data.columns_of(self.root / "tables" / t)["rows"])
        self.assertEqual(m["unit_index"]["sha256"], data.sha256(self.root / "tables" / "unit_index.tsv"))
        _, idx = data.read_table(self.root / "tables" / "unit_index.tsv")
        self.assertEqual((idx[0], len(idx) - 1), (["unit", "_file", "_record"], 120))
        self.assertEqual(self.out["datasets"][0]["public"]["reader"]["manifest_sha256"], data.sha256(self.root / "tables" / "manifest.json"))
        pub = self.out["datasets"][0]["public"]   # the register row names the manifest
        self.con.execute("INSERT OR REPLACE INTO datasets(key, host, record, version, licence, split_public, created) VALUES(?,?,?,?,?,?,?)",
                         ("zenodo-conv-v1", "zenodo", "conv", "1", "CC0-1.0", json.dumps(pub), 0))
        self.assertIn(self.out["datasets"][0]["convert"]["manifest_sha256"][:16], data.register_markdown(self.con))

    def test_15_no_derived_table_in_a_worktree_and_one_spec_per_key(self):
        self.assertFalse(list((TMP / "wt-conv").rglob("*.tsv")) if (TMP / "wt-conv").exists() else [])
        ex = data.part_path("zenodo-conv-v1", "explore")
        self.assertNotIn("unit_index.tsv", os.listdir(ex))
        with self.assertRaises(data.DataError):
            data.part_path("zenodo-conv-v1", "confirm")                               # only through release_confirm
        with self.assertRaises(data.DataError) as e:
            data.convert("zenodo-conv-v1", dict(CHILD_SPEC, fields=["pid"]), "pid", "D-x")
        self.assertIn("owner decision", str(e.exception))
        self.assertTrue(data.convert("zenodo-conv-v1", CHILD_SPEC, "pid", "D-x")["reused"])

    def test_5_member_cap_and_streamed_jsonl(self):
        big = TMP / "big"
        root = data.store_dir("zenodo-big-v1")
        (root / "raw").mkdir(parents=True)
        with open(root / "raw" / "big.json", "wb") as f:   # 200 MB: over the 150 MB json.load cap
            f.write(b'{"records": [' + b'{"pid": "p1", "pad": "' + b"x" * (200 << 20) + b'"}]}')
        with open(root / "raw" / "lines.jsonl", "w") as f:  # streamed under a memory cap far below its size times the parse cost
            row = json.dumps({"pid": "p0", "pad": "y" * 900}) + "\n"
            for i in range(int(os.environ.get("FACTORY_READERS_JSONL_MB", "300")) * 1024):
                f.write(row.replace("p0", f"p{i % 500}"))
        (root / "catalogue.json").write_text(json.dumps({"key": "zenodo-big-v1", "host": "zenodo", "record": "big", "files": []}))
        data.make_read_only(root)
        with self.assertRaises(data.ReaderError) as e:
            data.convert("zenodo-big-v1", {"format": "json", "files": "big.json", "records": "records", "children": [], "fields": []}, "pid", "D-b")
        self.assertEqual(e.exception.code, "member_too_large")
        with mock.patch.object(data, "READER_MEM_MB", 512):   # 300 MB of lines in 512 MB: only a stream fits
            man = data.convert("zenodo-big-v1", {"format": "jsonl", "files": "lines.jsonl", "records": "", "children": [], "fields": ["pid"]}, "pid", "D-b")
        self.assertEqual(man["tables"]["records.tsv"]["rows"], int(os.environ.get("FACTORY_READERS_JSONL_MB", "300")) * 1024)

    def test_9_failed_attempt_returns_a_code_and_a_bucket(self):
        make_store("zenodo-fail-v1", {"s.json": SESSIONS})
        with self.assertRaises(data.ReaderError) as e:
            data.convert("zenodo-fail-v1", dict(CHILD_SPEC, fields=[], children=[]), "nosuch", "D-f")
        self.assertEqual((e.exception.code, e.exception.share), ("spec_no_match", "none"))
        self.assertEqual(str(e.exception), "reader spec_no_match, match share none (D-f)")
        self.assertFalse((data.store_dir("zenodo-fail-v1") / "tables").exists())

    def test_12_caps_disk_and_timeout_give_their_codes(self):
        make_store("zenodo-caps-v1", {"s.json": SESSIONS})
        spec_ = dict(CHILD_SPEC, children=[])
        for patch, code in ((mock.patch.object(data, "CONVERT_CAPS", {"rows": 5, "bytes": 4 << 30}), "cap_rows"),
                            (mock.patch.object(data, "CONVERT_CAPS", {"rows": 10 ** 6, "bytes": 100}), "cap_bytes"),
                            (mock.patch.multiple(data, CONVERT_TIMEOUT=0.5, READERS=SLOW), "timeout"),
                            (mock.patch("factory.core.runner.disk_floor", lambda: 1 << 60), "disk_low")):
            with patch, self.assertRaises(data.ReaderError, msg=code) as e:
                data.convert("zenodo-caps-v1", spec_, "pid", "D-c")
            self.assertEqual(e.exception.code, code)
        self.assertIn("split", __import__("factory.core.runner", fromlist=["x"]).FLOOR_TYPES)
        self.assertEqual(pack.TASK_TYPES["split"]["timeout_s"], 4 * 3600)
        self.assertEqual(pack.TASK_TYPES["fetch"]["timeout_s"], 4 * 3600)

    def test_8_network_writes_outside_out_and_stderr_values_stay_in_the_sandbox(self):
        make_store("zenodo-evil-v1", {"s.json": SESSIONS})
        evil = TMP / "evil_reader.py"
        evil.write_text(f"""import socket, sys, pathlib
ok = []
try:
    socket.create_connection(("{SRV.server_address[0]}", {SRV.server_address[1]}), timeout=2); ok.append("net")
except OSError:
    pass
for p in ("/data/raw/x", "/factorylib/x", "/usr/x", sys.prefix + "/x"):
    try:
        pathlib.Path(p).write_text("x"); ok.append(p)
    except OSError:
        pass
pathlib.Path("/out/escaped.txt").write_text(repr(ok))
print("{PLANT}", file=sys.stderr)
sys.exit(1)
""")
        err = io.StringIO()
        with mock.patch.object(data, "READERS", evil), mock.patch("sys.stderr", err), self.assertRaises(data.ReaderError) as e:
            data.convert("zenodo-evil-v1", CHILD_SPEC, "pid", "D-e")
        self.assertEqual(str(e.exception), "reader reader_error (D-e)")
        self.assertIn(PLANT, err.getvalue())                                     # in the run log only
        self.assertFalse((data.store_dir("zenodo-evil-v1") / "raw" / "x").exists())
        # the sandbox itself: no network, no write outside /out
        out = TMP / "evil-out"
        rep = analysis.run(evil, {"raw": data.store_dir("zenodo-evil-v1") / "raw"}, out, analysis.ensure_env(EMPTY_LOCK))
        self.assertEqual((out / "escaped.txt").read_text(), "[]")
        # the split task fails with the code only, and its fix round carries no stderr text
        from factory.core.runner_task import head_tail
        with mock.patch.object(data, "READERS", evil), mock.patch("sys.stderr", io.StringIO()):
            try:
                pack.split_task(split_ctx("zenodo-evil-v1", CHILD_SPEC), TMP / "wt-evil")
            except data.DataError as x:
                reason = head_tail(f"{type(x).__name__}: {x}")
        self.assertNotIn(PLANT, reason)
        proj = project(self.con, "readers-p8", {"id": "D-conv", "key": "zenodo-evil-v1"})
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", ("readers-p8", "split", "2-data", "{}", "running", 0))
        task = self.con.execute("SELECT * FROM tasks WHERE id=last_insert_rowid()").fetchone()
        self.assertEqual(pack.on_check_failure(self.con, proj, task, reason, "run-8"), "requeued")
        self.assertFalse(self.con.execute("SELECT 1 FROM tasks WHERE project='readers-p8' AND input LIKE ?", (f"%{PLANT}%",)).fetchone())


MAKE_MAT = """import sys, numpy as np, scipy.io as sio
from scipy.io.matlab import MatlabObject
out = sys.argv[1]
s = np.zeros((60,), dtype=[("pid", "O"), ("choice", "O"), ("trials", "O"), ("info", "O")])
for i in range(60):
    t = np.zeros((2,), dtype=[("rt", "O")])
    t[0]["rt"], t[1]["rt"] = 0.5 + i, 0.25
    info = np.zeros((1,), dtype=[("site", "O")]); info[0]["site"] = "lab"
    s[i]["pid"], s[i]["choice"], s[i]["trials"], s[i]["info"] = f"s{i:02d}", np.array([1.0, 0.0, 1.0]), t, info
sio.savemat(out + "/choice.mat", {"subjects": s})
sio.savemat(out + "/old.mat", {"m": np.eye(2)}, format="4")
sio.savemat(out + "/obj.mat", {"o": MatlabObject(np.array([(1.0,)], dtype=[("f", "O")]), "myclass")})
head = b"MATLAB 7.3 MAT-file, Platform: GLNXA64, Created on: x HDF5 schema 1.00 .".ljust(116, b" ") + bytes(8) + b"\\x00\\x02IM"
open(out + "/new.mat", "wb").write(head + b"\\x89HDF\\r\\n" + bytes(512))
"""


class Mat(unittest.TestCase):
    """Pass test 7. The pinned lock (scipy 1.18.1) is built from the local uv cache only."""

    @classmethod
    def setUpClass(cls):
        os.environ["UV_OFFLINE"] = "1"
        try:
            cls.env = analysis.ensure_env(FULL_LOCK)
        except Exception as e:
            if os.environ.get("FACTORY_READERS_REQUIRE_MAT") == "1":   # one CI job sets it: the .mat test may not skip there
                raise
            raise unittest.SkipTest(f"the analysis lock cannot be built offline here: {e}")
        finally:
            os.environ.pop("UV_OFFLINE", None)
        os.environ["FACTORY_ANALYSIS_LOCK"] = str(FULL_LOCK)
        src = TMP / "mat-src"
        src.mkdir()
        p = subprocess.run([cls.env["venv"] + "/bin/python", "-I", "-c", MAKE_MAT, str(src)], capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        cls.src = src
        cls.root = make_store("zenodo-mat-v1", {"toy.zip": zipped({"toy/choice.mat": (src / "choice.mat").read_bytes()}),
                                                "toy.zip.d/toy/choice.mat": (src / "choice.mat").read_bytes()})

    @classmethod
    def tearDownClass(cls):
        os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)

    def test_7_struct_array_tables_codes_and_no_scipy_on_the_host(self):
        sch = json.loads((self.root / "schema" / "schema.json").read_text())
        g = {f["pattern"]: f for f in sch["files"]}
        risk = g["toy.zip.d/toy/choice.mat"]
        self.assertEqual(risk["version"], "5 to 7")
        self.assertEqual(risk["variables"], [{"name": "subjects", "class": "struct", "shape": ["under 10", "under 1k"]}])
        paths = {data.dotted(r["path"]) for r in risk["paths"]}
        self.assertTrue({"subjects.pid", "subjects.trials.rt", "subjects.choice"} <= paths, paths)
        self.assertNotIn("s07", json.dumps(sch))
        spec_ = {"format": "mat", "files": "*choice.mat", "records": "subjects", "children": ["trials", "choice"], "fields": ["pid", "info"]}
        self.assertEqual(data.spec_problems("zenodo-mat-v1", spec_, "pid"), [])
        man = data.convert("zenodo-mat-v1", spec_, "pid", "D-m")
        self.assertEqual(sorted(man["tables"]), ["subjects.choice.tsv", "subjects.trials.tsv", "subjects.tsv"])
        _, rows = data.read_table(self.root / "tables" / "subjects.tsv")
        h = rows[0]
        self.assertEqual(len(rows) - 1, 60)                                          # one row per struct element
        self.assertEqual({r[h.index("_file")] for r in rows[1:]}, {"toy.zip.d/toy/choice.mat"})
        self.assertEqual(rows[1][h.index("info.site")], "lab")
        _, kids = data.read_table(self.root / "tables" / "subjects.choice.tsv")      # a declared vector: a long table
        self.assertEqual((kids[0], len(kids) - 1), (["_file", "pid", "_record", "_index", "value"], 180))
        _, tr = data.read_table(self.root / "tables" / "subjects.trials.tsv")
        self.assertEqual(tr[0], ["_file", "pid", "_record", "_index", "rt"])
        for name, code in (("new.mat", "mat_v73_unsupported"), ("old.mat", "mat_v4_unsupported"), ("obj.mat", "mat_object_unsupported")):
            key = f"zenodo-mat-{name[:3]}-v1"
            r = make_store(key, {f"toy.zip.d/toy/{name}": (self.src / name).read_bytes()})
            self.assertEqual(json.loads((r / "schema" / "schema.json").read_text())["files"][0]["codes"], {code: "under 10"})
            with self.assertRaises(data.ReaderError) as e:
                data.convert(key, dict(spec_, files="*.mat", records="m", children=[], fields=[]), "pid", "D-m")
            self.assertEqual(e.exception.code, code)
        self.assertNotIn("scipy", sys.modules)                                       # only the sandbox imports it

    def test_fix3_a_mat_id_on_a_pdf_page_is_withheld_after_convert(self):
        key = "zenodo-matpdf-v1"
        mat = (self.src / "choice.mat").read_bytes()
        page = ["Example rows come from " + ", ".join(f"s{i:02d}" for i in range(6)) + " and others."]
        root = make_store(key, {"toy.zip": zipped({"toy/choice.mat": mat}), "toy.zip.d/toy/choice.mat": mat, "guide.pdf": pdf([PROSE, page])},
                          text=True, catalogue={"licence": "CC0-1.0", "licence_as_seen": "cc0-1.0", "landing": "x", "fetched": "x"})
        wt = TMP / "wt-matpdf"
        data.write_worktree_files(dict(json.loads((root / "catalogue.json").read_text()), id="D-mp"), root, wt)
        doc = wt / "data" / "docs" / "D-mp" / "guide.pdf.txt"
        self.assertIn("s03", doc.read_text())                                        # the .mat ids are unknown at fetch
        spec_ = {"format": "mat", "files": "*choice.mat", "records": "subjects", "children": [], "fields": ["pid"]}
        pack.split_task(split_ctx(key, spec_, ds="D-mp"), wt)
        self.assertEqual(doc.read_text().split("\f")[1].strip(), "[page 2 withheld: numbers or ids]")
        self.assertNotIn("s03", doc.read_text())


class PdfText(unittest.TestCase):
    """Pass test 10."""

    def test_10_only_prose_passes_scans_get_a_code_and_no_pdf_reaches_a_worktree(self):
        wt = TMP / "wt-pdf"
        rec = data.fetch(spec("105"), pack.DATA_POLICY, wt)
        docs = wt / "data" / "docs" / "D-105"
        self.assertEqual(sorted(os.listdir(docs)), ["codebook.pdf.txt"])
        pages = (docs / "codebook.pdf.txt").read_text().split("\f")
        self.assertIn("picked one", pages[0])                                       # prose passes
        self.assertEqual([p.strip() for p in pages[1:]], [f"[page {i} withheld: numbers or ids]" for i in (2, 3, 4)])
        d = [x for x in rec["docs"] if x["name"] == "codebook.pdf.txt"][0]
        self.assertEqual((d["pages"], d["pages_withheld"], d["from"]), (4, 3, "codebook.pdf"))
        self.assertTrue((data.store_dir(rec["key"]) / "text" / "codebook.pdf.pages.json").exists())
        rec2 = data.fetch(spec("106"), pack.DATA_POLICY, TMP / "wt-scan")
        self.assertEqual(rec2["pdf_text"], [{"name": "scan.pdf", "code": "pdf_no_text"}])
        self.assertFalse(list((TMP / "wt-scan").rglob("*.pdf")))
        # a key fetched before this change: the raw PDF only, a worktree that still holds the old copy
        key = "zenodo-998-v1"
        root = data.store_dir(key)
        (root / "raw").mkdir(parents=True)
        (root / "raw" / "guide.pdf").write_bytes(pdf([PROSE]))
        (root / "catalogue.json").write_text(json.dumps({"id": "old", "key": key, "host": "zenodo", "record": "998", "version": "1",
                                                         "licence": "CC0-1.0", "licence_as_seen": "cc0-1.0", "release_date": "", "landing": "x",
                                                         "fetched": "x", "files": [{"name": "guide.pdf", "sha256": "0"}], "tables": {},
                                                         "docs": [{"name": "guide.pdf", "sha256": "0"}]}))
        data.make_read_only(root)
        old = TMP / "wt-old" / "data" / "docs" / "D-998"
        old.mkdir(parents=True)
        (old / "guide.pdf").write_bytes(b"%PDF old copy")
        listing = {"licence": "cc0-1.0", "version": "1", "release_date": "", "landing": "x", "base": BASE,
                   "files": [{"name": "guide.pdf", "size": 1, "restricted": False, "url": BASE, "checksum": ("", "")}]}
        with mock.patch.object(data.Zenodo, "listing", lambda self, r: listing):
            rec3 = data.fetch(spec("998"), pack.DATA_POLICY, TMP / "wt-old")
        self.assertEqual(sorted(os.listdir(old)), ["guide.pdf.txt"])
        self.assertEqual([x["name"] for x in rec3["docs"]], ["guide.pdf.txt"])


class ArchivePdfText(unittest.TestCase):
    """D-042 item 2: a PDF inside an archive gets the same page check, a masked name, and an old key gets it on reuse."""

    MEMBERS = {"toy/sub-017_fields.pdf": pdf([PROSE, TABLE_PAGE, IDS_PAGE]), "toy/sub-018_fields.pdf": pdf([PROSE]),
               "toy/names.tab": NAME_TABLE}
    CAT = {"licence": "CC0-1.0", "licence_as_seen": "cc0-1.0", "landing": "x", "fetched": "x", "release_date": ""}

    def store(self, key):
        return make_store(key, {"toy.zip": zipped(self.MEMBERS), **{f"toy.zip.d/{n}": b for n, b in self.MEMBERS.items()},
                                "guide.pdf": pdf([PROSE])}, text=True, catalogue=self.CAT)

    def check_worktree(self, wt, ds):
        docs = wt / "data" / "docs" / ds
        self.assertEqual(sorted(str(p.relative_to(docs)) for p in docs.rglob("*") if p.is_file()),
                         ["toy.zip.d/toy/sub-<n>_fields.pdf.txt", "toy.zip.d/toy/sub-<n>_fields~2.pdf.txt", "guide.pdf.txt"])
        pages = (docs / "toy.zip.d" / "toy" / "sub-<n>_fields.pdf.txt").read_text().split("\f")
        self.assertIn("picked one", pages[0])                                       # the prose page arrives
        self.assertEqual([p.strip() for p in pages[1:]], ["[page 2 withheld: numbers or ids]",   # numbers
                                                          "[page 3 withheld: numbers or ids]"])  # ids of the archive table
        entry = [d for d in json.loads((wt / "data" / "catalogue" / f"{ds}.json").read_text())["docs"] if d["name"].startswith("toy")]
        self.assertEqual([(d["from"], d["pages"], d["pages_withheld"]) for d in entry],
                         [("toy.zip.d/toy/sub-<n>_fields.pdf", 3, 2), ("toy.zip.d/toy/sub-<n>_fields~2.pdf", 1, 0)])
        self.assertFalse(list(wt.rglob("*.pdf")))                                   # no raw PDF
        for name, body in tree(wt).items():                                         # no member name, no id
            self.assertNotIn("017", name + body.decode("utf-8", "replace"), name)
            self.assertNotIn(NAMES[2], body.decode("utf-8", "replace"), name)

    def test_member_pdfs_are_checked_masked_and_staged(self):
        root = self.store("zenodo-arcpdf-v1")
        self.assertEqual(len(list((root / "text").glob("member-*.pages.json"))), 2)
        self.assertFalse(data.texts_missing(root))
        wt = TMP / "wt-arcpdf"
        data.write_worktree_files(dict(json.loads((root / "catalogue.json").read_text()), id="D-ap"), root, wt)
        self.check_worktree(wt, "D-ap")

    def test_an_old_key_gets_the_member_texts_on_reuse(self):
        root = self.store("zenodo-997-v1")
        os.chmod(root, 0o755)
        (root / "text").chmod(0o755)
        for f in (root / "text").glob("member-*.pages.json"):   # as a survey before D-042 left it: top-level texts only
            f.unlink()
        data.make_read_only(root)
        self.assertTrue(data.texts_missing(root))
        rec = reuse("997", ["toy.zip", "guide.pdf"], TMP / "wt-arcold")
        self.assertEqual(rec["survey"], {"reader_sha256": data.sha256(data.READERS)})
        self.assertFalse(data.texts_missing(root))
        self.check_worktree(TMP / "wt-arcold", "D-997")
        self.assertIsNone(data.ensure_survey(root, "zenodo-997-v1"))                # the next reuse runs no survey
        self.assertFalse(root.with_name(root.name + ".text-old").exists())
        self.assertEqual(oct(root.stat().st_mode & 0o777), "0o555")


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class LabAUrls(unittest.TestCase):
    """Pass test 11."""

    @classmethod
    def setUpClass(cls):
        if TMP not in db.STATE.parents:   # the factory was imported before this file set its state: never write to a real ledger
            raise RuntimeError(f"refused: the ledger is {db.STATE}, not the test folder")
        cls.con = db.connect()
        ch = TMP / "charter.md"
        ch.write_text("Lab A charter\n")
        cli.main(["lab", "labA-docs", "--title", "t", "--charter-file", str(ch)])
        cls.lab = cls.con.execute("SELECT * FROM projects WHERE id='labA-docs'").fetchone()

    def test_11_owner_list_global_host_and_register_rows(self):
        url = "https://docs.example.org/files/codebook.pdf"
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}), self.assertRaises(SystemExit):
            cli.main(["doc-url", "labA-docs", url, "--licence", "CC-BY-4.0 as seen"])
        # a Claude session relays the owner's word, with its source; an agent run or another writer never adds one
        with mock.patch("sys.stdout", io.StringIO()):
            cli.main(["lab", "labA-relay", "--title", "t", "--charter-file", str(TMP / "charter.md")])
        lab = self.con.execute("SELECT * FROM projects WHERE id='labA-relay'").fetchone()
        relay = ["--writer", "owner, relayed by claude from the chat"]
        add = ["doc-url", "labA-relay", "https://docs.example.org/relayed.pdf", "--licence", "x"]
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            os.environ.pop("FACTORY_RUN_ID", None)
            for bad in (add + relay, add + ["--writer", "owner:cli", "--source", "chat"], add + ["--writer", "builder", "--source", "chat"]):
                with self.assertRaises(SystemExit):
                    cli.main(bad)
            with mock.patch.dict(os.environ, {"FACTORY_RUN_ID": "r1"}), self.assertRaises(SystemExit):
                cli.main(add + relay + ["--source", "chat"])
            self.assertEqual(pack.doc_urls(self.con, lab), [])
            with mock.patch("sys.stdout", io.StringIO()):
                self.assertEqual(cli.main(add + relay + ["--source", "chat 2026-12-23"]), 0)
        self.assertEqual([u["url"] for u in pack.doc_urls(self.con, lab)], ["https://docs.example.org/relayed.pdf"])
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "FACTORY_RUN_ID")}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(SystemExit) as e:
                cli.main(["doc-url", "labA-docs", "http://docs.example.org/x.pdf", "--licence", "x"])
            self.assertIn("https", str(e.exception.code))
            out = io.StringIO()
            with mock.patch("sys.stdout", out):
                self.assertEqual(cli.main(["doc-url", "labA-docs", url, "--licence", "CC-BY-4.0 as seen"]), 0)
            self.assertIn("DATA-REGISTER.md", out.getvalue())
        # an agent's record of a URL never enters the list
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         ("labA-docs", "doc_url", "0-question", json.dumps({"url": "https://evil.example/x.pdf"}), "runner", time.time()))
        urls = pack.doc_urls(self.con, self.lab)
        self.assertEqual([u["url"] for u in urls], [url])
        with self.assertRaises(data.DataError):
            data.fetch_doc_url({"id": "u", "url": "https://evil.example/x.pdf"}, [u["url"] for u in urls], TMP / "wt-u")
        # a private address is refused before any request
        calls = []
        with mock.patch.object(data, "opener", lambda base: calls.append(base)):
            for bad in ("https://127.0.0.1/a.pdf", "https://10.1.2.3/a.pdf", "https://localhost/a.pdf"):
                with self.assertRaises(data.DataError):
                    data.fetch_doc_url({"id": "u", "url": bad}, [bad], TMP / "wt-u")
        self.assertEqual(calls, [])
        # the listed document: checked text, a register row and data_access rows
        body = pdf([PROSE, MEANS])
        fake = mock.Mock()
        fake.open = lambda req, timeout: _Resp(body)
        wt = TMP / "wt-laba"
        with mock.patch.object(data, "host_is_global", lambda h: True), mock.patch.object(data, "opener", lambda base: fake):
            out = pack.fetch_docs_task({"datasets": [], "policy": pack.DATA_POLICY, "doc_urls": urls}, wt)
        self.assertEqual(out["skipped"], [])
        rec = out["datasets"][0]
        txt = (wt / "data" / "docs" / "url-01" / "codebook.pdf.txt").read_text()
        self.assertIn("picked one", txt)
        self.assertIn("[page 2 withheld: numbers or ids]", txt)
        self.assertFalse(list(wt.rglob("*.pdf")))
        row = (wt / "data" / "catalogue" / "url-01.md").read_text()
        for want in (url, hashlib.sha256(body).hexdigest(), "CC-BY-4.0 as seen", data.DOC_URL_USE):
            self.assertIn(want, row)
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('labA-docs','fetch_docs','0-question','{}','done',0)")
        task = self.con.execute("SELECT * FROM tasks WHERE id=last_insert_rowid()").fetchone()
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES('run-r11', ?, 'runner', 0)", (task["id"],))
        pack.ingest(self.con, self.lab, task, "run-r11", out)
        kinds = {r[0] for r in self.con.execute("SELECT kind FROM data_access WHERE run='run-r11'")}
        self.assertTrue({"fetch", "doc_url", "survey"} <= kinds, kinds)


# ---------------- build review fixes (docs/review/factory-data-readers-build/adjudication.md) ----------------

def old_store(key, files, tables=None, docs=()):
    """A key fetched before the readers: raw files and a catalogue, no schema/ and no text/ folder."""
    root = data.store_dir(key)
    (root / "raw").mkdir(parents=True)
    for n, body in files.items():
        (root / "raw" / n).write_bytes(body if isinstance(body, bytes) else body.encode())
    (root / "catalogue.json").write_text(json.dumps({
        "id": "old", "key": key, "host": "zenodo", "record": key.split("-")[1], "version": "1", "licence": "CC0-1.0",
        "licence_as_seen": "cc0-1.0", "release_date": "", "landing": "x", "fetched": "x",
        "files": [{"name": n, "sha256": data.sha256(root / "raw" / n)} for n in files], "tables": tables or {},
        "docs": [{"name": n, "sha256": data.sha256(root / "raw" / n)} for n in docs]}, indent=2))
    data.make_read_only(root)
    return root


def reuse(rid, files, wt):
    listing = {"licence": "cc0-1.0", "version": "1", "release_date": "", "landing": "x", "base": BASE,
               "files": [{"name": n, "size": 1, "restricted": False, "url": BASE, "checksum": ("", "")} for n in files]}
    with mock.patch.object(data.Zenodo, "listing", lambda self, r: listing):
        return data.fetch(spec(rid), pack.DATA_POLICY, wt)


def tree(wt):
    return {str(p.relative_to(wt)): p.read_bytes() for p in Path(wt).rglob("*") if p.is_file()}


ECON = "pid\tage\tscore\n" + "".join(f"q{i:03d}\t{20 + i % 30}\t{i % 7}\n" for i in range(80))


class BuildFixes(unittest.TestCase):
    """FIX NOW items 1 to 10 of the build review (item 1 extends test 2, item 11 is the Mat class, item 12 is RegexReader)."""

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def test_fix2_name_keys_never_become_columns_and_a_column_list_with_ids_is_withheld(self):
        # 200 different name keys over the records: a map by the key count rule, one JSON text column
        names = words(200, 7)
        recs = [{"pid": f"r{i:03d}", "by": {names[i % 200]: i}, "age": i} for i in range(240)]
        make_store("zenodo-names-v1", {"r.json": json.dumps({"records": recs})})
        out = pack.split_task(split_ctx("zenodo-names-v1", dict(RECORDS_SPEC, files="*.json"), ds="D-n"), TMP / "wt-names2")
        cols = data.derived_manifest(data.store_dir("zenodo-names-v1"))["tables"]["records.tsv"]["columns"]
        self.assertEqual(cols, ["_file", "_record", "pid", "age", "by"])
        self.assertFalse(any(w in json.dumps(out) for w in names))
        # the same five names as keys in every record, and the same names as unit ids: the column list is withheld
        recs = [{"pid": NAMES[i % 30] + f"x{i // 30}", "peer": {n: i for n in NAMES[:5]}} for i in range(60)]
        recs += [{"pid": n, "peer": {}} for n in NAMES[:5]]
        make_store("zenodo-peers-v1", {"p.json": json.dumps({"records": recs})})
        out = pack.split_task(split_ctx("zenodo-peers-v1", dict(RECORDS_SPEC, files="*.json"), ds="D-p"), TMP / "wt-peers")
        pub = out["datasets"][0]["public"]
        self.assertTrue(str(pub["reader"]["tables"]).startswith("withheld"), pub["reader"])
        self.assertFalse(any(n in json.dumps(pub) for n in NAMES[:5]))

    def test_fix3_pdf_pages_are_checked_again_with_derived_ids(self):
        page = ["Example rows come from " + ", ".join(f"r{i:03d}" for i in range(6)) + " and others."]
        recs = [{"pid": f"r{i:03d}", "x": i} for i in range(60)]
        key = "zenodo-pdfids-v1"
        root = make_store(key, {"r.json": json.dumps({"records": recs}), "guide.pdf": pdf([PROSE, page])}, text=True,
                          catalogue={"licence": "CC0-1.0", "licence_as_seen": "cc0-1.0", "landing": "x", "fetched": "x"})
        cat = json.loads((root / "catalogue.json").read_text())
        wt = TMP / "wt-pdfids"
        data.write_worktree_files(dict(cat, id="D-g"), root, wt)
        doc = wt / "data" / "docs" / "D-g" / "guide.pdf.txt"
        self.assertIn("r003", doc.read_text())                                       # no id known at fetch
        pack.split_task(split_ctx(key, dict(RECORDS_SPEC, files="*.json"), ds="D-g"), wt)
        pages = doc.read_text().split("\f")
        self.assertIn("picked one", pages[0])
        self.assertEqual(pages[1].strip(), "[page 2 withheld: numbers or ids]")
        entry = [d for d in json.loads((wt / "data" / "catalogue" / "D-g.json").read_text())["docs"] if d["name"] == "guide.pdf.txt"][0]
        self.assertEqual((entry["pages_withheld"], entry["sha256"]), (1, data.sha256(doc)))
        self.assertTrue({"data/docs/**", "data/catalogue/*"} <= set(pack.TASK_TYPES["split"]["scope"]))

    def test_fix4_a_tables_only_reuse_is_as_before_and_a_failed_survey_never_fails_it(self):
        key = "zenodo-930-v1"
        cols = None
        root = old_store(key, {"econ.tab": ECON, "README.txt": "Toy deposit-like deposit. pid is the person.\n"},
                         docs=["README.txt"])
        cols = {"econ.tab": data.columns_of(root / "raw" / "econ.tab")}
        os.chmod(root, 0o755); os.chmod(root / "catalogue.json", 0o644)
        cat = json.loads((root / "catalogue.json").read_text()); cat["tables"] = cols
        (root / "catalogue.json").write_text(json.dumps(cat, indent=2)); data.make_read_only(root)
        before = data.sha256(root / "catalogue.json")
        with mock.patch.object(data, "run_reader", side_effect=AssertionError("no sandbox for a tables-only key")):
            rec = reuse("930", ["econ.tab", "README.txt"], TMP / "wt-q1")
            again = reuse("930", ["econ.tab", "README.txt"], TMP / "wt-q2")
        t1, t2 = tree(TMP / "wt-q1"), tree(TMP / "wt-q2")
        self.assertEqual(t1, t2)
        self.assertEqual(sorted(t1), ["data/catalogue/D-930.columns.json", "data/catalogue/D-930.json", "data/catalogue/D-930.md",
                                      "data/catalogue/D-930.schema.json", "data/docs/D-930/README.txt"])
        self.assertEqual(json.loads(t1["data/catalogue/D-930.columns.json"]), cols)          # as v1 wrote it
        self.assertEqual(t1["data/docs/D-930/README.txt"], (root / "raw" / "README.txt").read_bytes())
        pub = json.loads(t1["data/catalogue/D-930.json"])
        self.assertEqual(set(pub) - set(cat), {"reused", "schema"})                      # the only new fields
        self.assertEqual({k: v for k, v in pub.items() if k not in ("reused", "schema", "id")},
                         {k: v for k, v in cat.items() if k not in ("tables", "id")})
        self.assertEqual(json.loads(t1["data/catalogue/D-930.schema.json"]), {"files": [], "skipped_files": "under 10"})
        self.assertNotIn("survey", rec); self.assertNotIn("survey", again)
        self.assertEqual(data.sha256(root / "catalogue.json"), before)
        pub_split, _ = data.split(key, {"unit_column": "pid", "outcome_columns": [], "reference_tables": []}, pack.DATA_POLICY)
        self.assertEqual(pub_split["units"], 80)
        self.assertNotIn("reader", pub_split)
        # a reader failure on reuse (here the environment cannot build) is a recorded code, never a failed fetch
        old_store("zenodo-931-v1", {"econ.tab": ECON, "guide.pdf": pdf([PROSE])})
        with mock.patch.object(analysis, "ensure_env", side_effect=analysis.AnalysisError("offline")), mock.patch("sys.stderr", io.StringIO()):
            rec = reuse("931", ["econ.tab", "guide.pdf"], TMP / "wt-q3")
        self.assertEqual(rec["survey"], {"code": "reader_error"})
        self.assertTrue((TMP / "wt-q3" / "data" / "catalogue" / "D-931.columns.json").exists())
        self.assertFalse(list((TMP / "wt-q3").rglob("*.pdf")))
        self.assertFalse((data.store_dir("zenodo-931-v1") / "schema").exists())        # the next reuse tries again
        pack.ingest(self.con, project(self.con, "readers-q4", {"id": "D-931", "key": "zenodo-931-v1"}),
                    self.task("readers-q4", "fetch", "run-q4"), "run-q4", {"handoff": "x", "datasets": [rec]})
        row = self.con.execute("SELECT kind FROM data_access WHERE run='run-q4' AND kind LIKE 'survey%'").fetchone()
        self.assertEqual(row[0], "survey_failed:reader_error")

    def task(self, pid, type_, run):
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, type_, "2-data", "{}", "done", 0))
        t = self.con.execute("SELECT * FROM tasks WHERE id=last_insert_rowid()").fetchone()
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?, ?, 'runner', 0)", (run, t["id"]))
        return t

    def test_fix5_archive_table_headers_follow_the_key_rule_and_give_ids(self):
        body = "pid,P017_rt,P018_rt,score\n" + "".join(f"z{i:03d},1,2,3\n" for i in range(25))
        root = make_store("zenodo-wide-v1", {"w.zip.d/tabs/t.csv": body})
        sch = (root / "schema" / "schema.json").read_text()
        g = json.loads(sch)["files"][0]
        self.assertEqual((g["format"], g["columns"], g["map"]), ("table", ["pid", "score"], "under 10"))
        self.assertNotIn("P017", sch)
        self.assertIn("z007", data.id_values(root, []))
        man = data.convert("zenodo-wide-v1", {"format": "table", "files": "*.csv", "records": "t", "children": [], "fields": []}, "pid", "D-w")
        self.assertEqual(man["tables"]["t.tsv"]["columns"], ["_file", "_record", "pid", "_rest", "score"])   # the wide part as JSON text

    def test_fix6_one_bad_file_gives_a_code_and_the_survey_goes_on(self):
        good = gzip_bytes(json.dumps({"rows": [{"a": 1}]}).encode())
        root = make_store("zenodo-badfiles-v1", {"deep.json": "[" * 200000 + "]" * 200000, "cut.json.gz": good[:len(good) // 2],
                                                "fine.jsonl": '{"a": 1}\n'})
        files = json.loads((root / "schema" / "schema.json").read_text())["files"]
        codes = {(f["pattern"], f["format"]): f.get("codes") for f in files}   # names masked: deep.json is <a>.<a>
        self.assertEqual(codes[("<a>.<a>", "json")], {"reader_error": "under 10"})
        self.assertEqual(codes[("cut.json.<a>", "json")], {"reader_error": "under 10"})
        self.assertEqual([f for f in files if f["format"] == "jsonl"][0]["json_share"], "all")

    def forged(self, body):
        evil = TMP / "forged_reader.py"
        evil.write_text("import json, pathlib\no = pathlib.Path('/out')\n"
                        "(o / 'records.tsv').write_text('_file\\tpid\\nx\\tp1\\n')\n(o / 'unit_index.tsv').write_text('unit\\t_file\\t_record\\n')\n"
                        f"(o / 'reader.json').write_text(json.dumps({body!r}))\n")
        with mock.patch.object(data, "READERS", evil), self.assertRaises(data.ReaderError) as e:
            data.convert("zenodo-forge-v1", CHILD_SPEC, "pid", "D-f")
        self.assertEqual(e.exception.code, "reader_error")
        self.assertNotIn(PLANT, str(e.exception))
        self.assertFalse((data.store_dir("zenodo-forge-v1") / "tables").exists())

    def test_fix7_the_host_checks_every_field_of_the_reader_output(self):
        make_store("zenodo-forge-v1", {"s.json": SESSIONS})
        ok = {"tables": {"records.tsv": {"rows": 1, "columns": ["_file", "pid"]}}, "share": "all", "counts": {}, "inputs": ["s.json"]}
        for bad in (dict(ok, inputs=["../catalogue.json"]), dict(ok, inputs=["s.json", "/etc/passwd"]), dict(ok, share=PLANT),
                    dict(ok, counts={PLANT: 1}), dict(ok, counts={"no_unit": PLANT}),
                    dict(ok, tables={"records.tsv": {"rows": 1, "columns": ["_file", PLANT]}}),
                    dict(ok, tables={"../x.tsv": {"rows": 1, "columns": ["_file"]}})):
            self.forged(bad)

    def test_fix8_parallel_projects_on_one_key_wait_and_reuse(self):
        key = "zenodo-par-v1"
        make_store(key, {"s.json": SESSIONS})
        res, errs = [], []
        def go():
            try:
                res.append(pack.split_task(split_ctx(key, CHILD_SPEC), TMP / f"wt-par-{threading.get_ident()}"))
            except Exception as e:
                errs.append(e)
        ts = [threading.Thread(target=go) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(sorted(r["datasets"][0]["convert"]["reused"] for r in res), [False, True])
        self.assertEqual(len({r["datasets"][0]["convert"]["manifest_sha256"] for r in res}), 1)
        self.assertEqual(sorted(bool(r["datasets"][0]["public"].get("reused")) for r in res), [False, True])
        self.assertFalse([p for p in data.store_dir(key).parent.iterdir() if p.name.startswith(key + ".")])   # no work folder left
        # two reuses of an old key survey it once
        old_store("zenodo-932-v1", {"x.jsonl": '{"pid": 1}\n'})
        got = []
        ts = [threading.Thread(target=lambda: got.append(data.ensure_survey(data.store_dir("zenodo-932-v1"), "k"))) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sorted(map(bool, got)), [False, True])

    def test_shared_key_c36_c37_the_second_project_reuses_the_spec_and_its_tables(self):
        """example-10 and example-11 both need a spec for zenodo-10000005-v4: one spec per key must not refuse the second."""
        key = "zenodo-shared-v1"   # zenodo-10000005-v4 in the labs
        make_store(key, {"s.json": SESSIONS}, catalogue={"licence": "CC0-1.0", "licence_as_seen": "cc0-1.0", "landing": "x", "fetched": "x"})
        a = project(self.con, "readers-a", {"id": "D-a", "key": key})
        b = project(self.con, "readers-b", {"id": "D-b", "key": key})
        ua, ub = (dict(units("x", CHILD_SPEC), id=i) for i in ("D-a", "D-b"))
        self.assertEqual(pack.reader_problems(self.con, a, ua), [])
        out_a = pack.split_task({**split_ctx(key, CHILD_SPEC, ds="D-a")}, TMP / "wt-a")
        # the second project: the kept spec shows in its catalogue entry on fetch, the same spec passes and reuses
        rec = reuse("shared", ["s.json"], TMP / "wt-b")
        self.assertEqual(rec["reader"]["spec"], CHILD_SPEC)
        self.assertEqual(json.loads((TMP / "wt-b" / "data" / "catalogue" / "D-shared.json").read_text())["reader"]["unit_column"], "pid")
        self.assertEqual(pack.reader_problems(self.con, b, ub), [])
        out_b = pack.split_task(split_ctx(key, CHILD_SPEC, ds="D-b"), TMP / "wt-b")
        ca, cb = out_a["datasets"][0], out_b["datasets"][0]
        self.assertEqual((ca["convert"]["reused"], cb["convert"]["reused"]), (False, True))
        self.assertEqual(ca["convert"]["manifest_sha256"], cb["convert"]["manifest_sha256"])
        self.assertTrue(cb["public"]["reused"])
        self.assertEqual(ca["public"]["reader"], cb["public"]["reader"])
        # another spec is refused, and the refusal names the kept spec so a fix round can reuse it
        other = dict(units("x", dict(CHILD_SPEC, fields=["pid"])), id="D-b")
        refused = pack.reader_problems(self.con, b, other)
        self.assertTrue(refused and "owner decision" in refused[-1] and json.dumps(CHILD_SPEC, sort_keys=True)[:40] in refused[-1], refused)
        with self.assertRaises(data.DataError) as e:
            data.convert(key, other["reader"], "pid", "D-b")
        why = pack.split_reason(f"DataError: {e.exception}")
        kept = json.loads(why.split("unit column: ", 1)[1])
        self.assertEqual(kept, {"reader": CHILD_SPEC, "unit_column": "pid"})

    def test_fix9_split_errors_reach_agents_as_fixed_texts(self):
        key = "zenodo-arch-v1"
        make_store(key, {"a.zip": b"x"}, catalogue={"files": [{"name": "a.zip", "archive_members": ["sub-017/t.csv"]}]})
        with self.assertRaises(data.DataError) as e:
            data.split(key, {"unit_column": "pid", "outcome_columns": [], "reference_tables": []}, pack.DATA_POLICY)
        self.assertIn("sub-017", str(e.exception))                                   # the run log keeps the full text
        why = pack.split_reason(f"DataError: {e.exception}")
        self.assertEqual(why, "a table inside an archive cannot be split: name a reader with format table")
        t1 = "pid\tx\n" + "".join(f"a{i:03d}\t1\n" for i in range(60))
        t2 = "pid\ty\n" + "".join(f"b{i:03d}\t1\n" for i in range(60))
        make_store("zenodo-few-v1", {"t1.tab": t1, "t2.tab": t2})
        with self.assertRaises(data.DataError) as e:
            data.split("zenodo-few-v1", {"unit_column": "pid", "outcome_columns": [], "reference_tables": []}, pack.DATA_POLICY)
        why = pack.split_reason(f"DataError: {e.exception}\n{PLANT}")
        self.assertEqual(why, "the person tables share few unit ids: check how the ids are written")
        self.assertFalse(any(c.isdigit() for c in why))
        self.assertEqual(pack.split_reason("ValueError: 'utf-8' codec can't decode byte 0xa3 " + PLANT),
                         "the split failed a runner check (the text is in the run log)")

    def test_fix10_records_without_a_unit_are_dropped_and_counted(self):
        recs = [session(i) for i in range(120)]
        for i in range(0, 120, 12):
            recs[i]["pid"] = "" if i % 24 else None
        make_store("zenodo-nounit-v1", {"s.json": json.dumps({"sessions": recs})})
        out = pack.split_task(split_ctx("zenodo-nounit-v1", dict(CHILD_SPEC, children=["trials"])), TMP / "wt-nounit")
        man = data.derived_manifest(data.store_dir("zenodo-nounit-v1"))
        self.assertEqual((man["tables"]["sessions.tsv"]["rows"], man["tables"]["sessions.trials.tsv"]["rows"]), (110, 330))
        self.assertEqual(man["counts"]["no_unit"], 10)
        self.assertEqual(man["match_share"], "half or more")
        pub = out["datasets"][0]["public"]
        self.assertEqual(pub["reader"]["counts"]["no_unit"], "under 1k")
        self.assertEqual({t["rows_without_unit"] for t in pub["tables"]}, {0})


def gzip_bytes(b):
    import gzip
    return gzip.compress(b)


LOG_OK = "".join(f"p{i:03d} | {i % 9} | {'left' if i % 2 else 'right'}\n" for i in range(100))
LOG = LOG_OK + "".join(f"garbage line {PLANT} {i}\n" for i in range(7)) + "x" * (70 * 1024) + "\n"
REGEX_SPEC = {"format": "regex", "files": "*.log", "records": "", "children": [], "fields": [],
              "line_regex": r"(?P<pid>\w+) \| (?P<score>\d+) \| (?P<side>\w+)"}


class RegexReader(unittest.TestCase):
    """Pass test 16 (Z07: llm_agent.log has a JSON share of none)."""

    @classmethod
    def setUpClass(cls):
        cls.root = make_store("zenodo-log-v1", {"llm_agent.log": LOG})

    def test_16_literals_are_refused_a_slow_pattern_fails_the_trial_unmatched_lines_are_counted(self):
        self.assertEqual(data.spec_problems("zenodo-log-v1", REGEX_SPEC, "pid"), [])
        for bad, why in ((r"(?P<pid>\w+) \| 7 \| (?P<side>\w+)", "literal letter or digit"),
                         (r'"p007" (?P<pid>\w+)', "literal letter or digit"),
                         (r"(?P<pid>\w+) :::: (?P<side>\w+)", "longer than a separator"),
                         (r"(?P<pid>\w+) (\w+)", "named groups only"),
                         (r"(?P<pid>[p][0-5]+)", "literal letter or digit")):
            problems = data.spec_problems("zenodo-log-v1", dict(REGEX_SPEC, line_regex=bad), "pid")
            self.assertTrue(any(why in x for x in problems), (bad, problems))
            self.assertFalse(any("p007" in x or ":::" in x for x in problems))           # the texts never echo the pattern
        self.assertTrue(any("literal" in x for x in data.spec_problems("zenodo-log-v1", dict(REGEX_SPEC, file_regex=r"(?P<f>llm)_\w+"), "pid")))
        self.assertTrue(any("unit 'who'" in x for x in data.spec_problems("zenodo-log-v1", REGEX_SPEC, "who")))
        # a backtracking pattern fails the trial before the convert
        make_store("zenodo-slowrx-v1", {"a.log": ("x" * 40 + "\n") * 50})
        with mock.patch.object(data, "REGEX_TRIAL_S", 2), mock.patch("sys.stderr", io.StringIO()), self.assertRaises(data.ReaderError) as e:
            data.convert("zenodo-slowrx-v1", dict(REGEX_SPEC, files="a.log", line_regex=r"(?P<pid>(?:\w|\w)+)#"), "pid", "D-s")
        self.assertEqual(str(e.exception), "reader regex_trial_timeout (D-s)")
        self.assertFalse((data.store_dir("zenodo-slowrx-v1") / "tables").exists())
        # unmatched and long lines are only counted
        out = pack.split_task(split_ctx("zenodo-log-v1", REGEX_SPEC), TMP / "wt-log")
        man = data.derived_manifest(self.root)
        self.assertEqual(man["tables"]["records.tsv"]["columns"], ["_file", "_record", "pid", "score", "side"])
        self.assertEqual(man["tables"]["records.tsv"]["rows"], 100)
        self.assertEqual((man["counts"]["unmatched_lines"], man["counts"]["long_lines"]), (7, 1))
        self.assertEqual(man["match_share"], "all")
        self.assertNotIn(PLANT, text_of(self.root / "tables"))
        self.assertNotIn(PLANT, json.dumps(out))
        self.assertEqual(out["datasets"][0]["public"]["units"], 100)



def shaped_line(i):
    return f"2026-11-{1 + i % 28:02d} 10:{i % 60:02d}:{7 * i % 60:02d} {'INFO' if i % 3 else 'WARN'} u{i:03d} | {i % 9} | {'lefty' if i % 2 else 'right'}"


MAIN = r"9{2-4}-9{2-4}-9{2-4} 9{2-4}:9{2-4}:9{2-4} a{2-4} a9{2-4} | 9 | a{5-9}"
SHAPED_LOG = ("".join(shaped_line(i) + "\n" for i in range(600))
              + "".join(f"{i % 7} {i % 5} {i % 3} {i % 2}\n" for i in range(40))             # 9 9 9 9: a numeric row
              + "".join(f"note é̂̃̄ end {i}\n" for i in range(30))    # combining marks escape the masking
              + "".join(f"### {PLANT.lower()[:7]}\n" for _ in range(5))                       # 5 lines, under 1 percent
              + f"once {PLANT}\n" + "twice: 42\n" + "[x] (y)\n"                               # single lines
              + ("y" * 2000 + "\n") * 8 + ("z" * (70 * 1024) + "\n") * 2)


def shape_regex(shape):
    """The pattern a data engineer writes from a shape, mechanically: a class run is a named group, punctuation a
    literal separator, whitespace \s+."""
    import re
    out, names = [], iter("abcdefghijklmnopqrstuvwxyz")
    for tok in re.findall(r"[a9]+(?:\{[^}]*\})?|\s(?:\{[^}]*\})?|[^\sa9](?:\{[^}]*\})?", shape.replace("{more}", "")):
        c = tok[0]
        if c in "a9":
            cls = r"\d" if set(tok.split("{")[0]) == {"9"} else r"\w"
            out.append(f"(?P<f{next(names)}>{cls}+)")
        elif c.isspace():
            out.append(r"\s+")
        else:
            out.append(re.escape(c) + ("+" if "{" in tok else ""))
    return "".join(out) + ("(?P<rest>.*)" if shape.endswith("{more}") else "")


class LineShapes(unittest.TestCase):
    """D-041: the masked line shapes of a log that is not JSON lines (Z07)."""

    @classmethod
    def setUpClass(cls):
        cls.root = make_store("zenodo-shapes-v1", {"llm_agent.log": SHAPED_LOG})
        cls.text = (cls.root / "schema" / "schema.json").read_text()
        cls.view = json.loads(cls.text)["files"][0]["line_shapes"]

    def test_shapes_show_and_no_letter_or_digit_from_the_log(self):
        import re
        v = self.view
        shown = [s["shape"] for s in v["shapes"]]
        self.assertEqual((shown[0], shown[-1]), (MAIN, "a{20+}{more}"))
        self.assertIn("a{2-4} a{5-9} a{2-4} 9{2-4}", shown)   # the combining-marks line is masked now (review F1)
        self.assertEqual(v["shapes"][0]["share"], "50 percent or more")
        self.assertEqual((v["prefix"], v["distinct"], v["other_lines"]), (80, "under 10", "1 to under 10 percent"))   # the marks and rare lines; the numeric row is listed, then withheld
        for s in shown:
            self.assertLessEqual(set(re.sub(r"\{(?:20\+|10-19|5-9|2-4|more)\}", "", s)), set("a9 |-:"))
        for value in ("2026", "INFO", "WARN", "u017", "lefty", "right", "42", PLANT, PLANT.lower()[:7], "note", "yyyy", "zzzz"):
            self.assertNotIn(value, self.text)
        self.assertNotIn("\\u0301", self.text)

    def test_rare_numeric_and_unmasked_shapes_are_dropped(self):
        shown = {s["shape"] for s in self.view["shapes"]}
        self.assertFalse(shown & {"#{2-4} a{5-9}", "9 9 9 9", "a{5-9}: 9{2-4}"})
        self.assertFalse(any("́" in s for s in shown))
        # the runner's check: a numeric-row shape and a shape with a literal run go, the rest stays
        view = {"prefix": 80, "distinct": "under 10", "shapes": [{"shape": "9 9 9 9", "share": "all"}, {"shape": "a​‌‍⁠", "share": "all"},
                                                                 {"shape": MAIN, "share": "all"}]}
        checked = data.checked_line_shapes(view)
        self.assertEqual(([s["shape"] for s in checked["shapes"]], checked["withheld_shapes"]), ([MAIN], "under 10"))
        self.assertEqual(self.view["withheld_shapes"], "under 10")                       # the numeric row of the log
        self.assertTrue(str(data.checked_line_shapes(dict(view, **{"by 017": 1}))).startswith("withheld"))   # the key rule

    def test_long_lines_are_counted(self):
        v = self.view
        self.assertEqual(v["over_limit"], "under 1 percent")
        self.assertEqual({x["bytes"]: x["share"] for x in v["lengths"]},
                         {"under 80": "50 percent or more", "1k to 64k": "1 to under 10 percent", "over 64k": "under 1 percent"})

    def test_a_regex_written_from_the_shapes_converts_the_log(self):
        rx = shape_regex(MAIN)
        spec = dict(REGEX_SPEC, line_regex=rx)
        self.assertEqual(data.spec_problems("zenodo-shapes-v1", spec, "fh"), [])
        out = pack.split_task(split_ctx("zenodo-shapes-v1", spec, unit="fh"), TMP / "wt-shapes")
        man = data.derived_manifest(self.root)
        self.assertEqual(man["tables"]["records.tsv"]["rows"], 600)
        self.assertEqual(man["counts"]["long_lines"], 2)
        self.assertEqual(out["datasets"][0]["public"]["units"], 600)
        self.assertNotIn(PLANT, json.dumps(out))

    def test_an_old_shape_file_without_line_shapes_is_replaced_on_reuse(self):
        root = make_store("zenodo-oldshape-v1", {"a.log": SHAPED_LOG})
        os.chmod(root, 0o755)
        (root / "schema").chmod(0o755)
        f = root / "schema" / "schema.json"
        f.chmod(0o644)
        s = json.loads(f.read_text())
        del s["files"][0]["line_shapes"]
        f.write_text(json.dumps(s))
        data.make_read_only(root)
        self.assertTrue(data.shapes_missing(root))
        self.assertEqual(data.ensure_survey(root, "zenodo-oldshape-v1"), data.sha256(data.READERS))
        self.assertFalse(data.shapes_missing(root))
        self.assertIsNone(data.ensure_survey(root, "zenodo-oldshape-v1"))
        self.assertFalse(root.with_name(root.name + ".schema-old").exists())
        self.assertEqual(oct(root.stat().st_mode & 0o777), "0o555")

if __name__ == "__main__":
    unittest.main()


class LongFieldTest(unittest.TestCase):
    def test_tsv_with_a_field_over_the_csv_default_limit(self):
        # PHASE4-LOG 33: a converted .mat table had a field over 131072 characters, so split could not read it
        from factory.core import data as _d
        p = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))) / "t.tsv"
        p.write_text("id\tdata\n1\t" + "x" * 300000 + "\n2\tshort\n")
        delim, header, it = _d.iter_table(p)
        rows = list(it)
        self.assertEqual((header, len(rows), len(rows[0][1])), (["id", "data"], 2, 300000))

class ShapeMaskTest(unittest.TestCase):
    def test_marks_and_symbols_are_masked(self):
        # D-041 review F1: combining marks and symbols must not pass the shape mask literally
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory" / "core" / "sandbox_lib"))
        import readers as _rd
        shape = _rd.line_shape("caf\u0065\u0301 \u0915\u093e \u2605 \u20ac 12 \U0001F600 x,y")
        self.assertFalse(any(ch in shape for ch in "\u0301\u093e\u2605\u20ac\U0001F600"), shape)
        self.assertTrue(set(shape) <= set("a9 ~,{}-+<>0123456789more"), shape)

