"""Phase 4 fixes (PHASE4-LOG F4 to F6 and item 8, review factory-phase4-fixes): the round budget in the agent
context, the dataset documents at lab stage 0 (fetch_docs) with a closed document rule, and the owner points when
the lab head waits or a stage idles.
A local fake Dataverse serves the deposits, so the tests need no network.
Run: python3 -m unittest tests.test_phase4_fixes  (from the repo root)
"""
import hashlib, http.server, json, os, sys, tempfile, threading, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p4f-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import data, db, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

UNITS = [f"u{i:03d}x" for i in range(80)]   # unit ids that must never reach a worktree
TABLE = b"pid\tx\n" + b"".join(f"{u}\t{i % 3}\n".encode() for i, u in enumerate(UNITS))
STATA_LOG = b"Linear regression    Number of obs = 812\n  x | Coef. Std. Err.\n  b | .42 .1\n"
FILES = {1: ("data.tab", TABLE), 2: ("README.txt", b"One row per person and screen. pid is the person id.\n"),
         3: ("descStats.tex", b"\\begin{tabular} mean & 0.42 \\end{tabular}"), 4: ("raw.dta", b"\x00\x01binary"),
         5: ("ScreeAll.eps", b"%!PS"), 6: ("clean.do", b"use raw.dta\nregress y x\n"),
         7: ("scores.txt", b"".join(f"{u} {i} {i * 2}\n".encode() for i, u in enumerate(UNITS))),
         8: ("README_data.json", json.dumps({"rows": UNITS}).encode()), 9: ("readme.xlsx", b"PK\x03\x04"),
         10: ("table.html", b"<table><tr><td>u001x</td><td>1</td></tr></table>"),
         11: ("codebook.xml", b"<codeBook><var><sumStat>0.42</sumStat></var></codeBook>"),
         12: ("input.do", b"input id score\n" + b"".join(f"{i} {i % 7} {i % 3}\n".encode() for i in range(10)) + b"end\n"),
         13: ("fit.r", ("x <- c(" + ", ".join(str(i % 9) for i in range(80)) + ")\n").encode()),
         14: ("results.txt", STATA_LOG),
         15: ("people.txt", b"".join(f"{u} male yes north\n".encode() for u in UNITS[:10])),
         16: ("two.do", b"input id score\n1 5\n2 6\nend\n"), 17: ("ids.md", (", ".join(UNITS) + "\n").encode()),
         18: ("blob.txt", b"\x00\x01\x02\x03" * 50), 19: ("CHANGES.txt", b"Change log: version 1.1 fixed labels.\n")}
KEEP = {"README.txt", "clean.do", "CHANGES.txt", "codebook-ddi.xml"}
CC0 = {"name": "CC0 1.0", "rightsIdentifier": "CC0-1.0"}
LICENCE = {"doi:10.7910/DVN/TOYDOC": CC0, "doi:10.7910/DVN/SECOND": CC0, "doi:10.7910/DVN/CUSTOM": {"name": "Custom Dataset Terms"}}
DDI = (b'<codeBook><fileDscr><caseQnty>80</caseQnty></fileDscr><var name="x"><labl>screen</labl><sumStat type="mean">1.1</sumStat>'
       b'<valrng><range min="0" max="2"/></valrng><catgry><labl>low</labl><catStat type="freq">512</catStat></catgry></var></codeBook>')


class FakeDataverse(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, code=200):
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        from urllib.parse import urlsplit, parse_qs, unquote
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if u.path.startswith("/api/datasets/export"):
            return self.send(DDI)
        if u.path.startswith("/api/datasets/"):
            rec = unquote(q["persistentId"][0])
            if rec.endswith("DOWN"):
                return self.send(b"busy", 503)
            lic = LICENCE.get(rec)
            if lic is None:
                return self.send(b"", 404)
            first = rec.endswith("TOYDOC")
            files = FILES if first else {2: (FILES[2][0], f"Second deposit {rec}\n".encode())}
            off = 0 if first else 100
            listing = [{"dataFile": {"id": i + off, "filename": n, "filesize": len(b), "checksum": {"type": "MD5", "value": hashlib.md5(b).hexdigest()}},
                        "restricted": False} for i, (n, b) in files.items()]
            return self.send(json.dumps({"data": {"latestVersion": {"versionNumber": 1, "versionMinorNumber": 0, "releaseTime": "2022-01-01",
                                                                    "license": lic, "files": listing}}}).encode())
        if u.path.startswith("/api/access/datafile/"):
            i = int(u.path.rsplit("/", 1)[1])
            if i >= 100:
                return self.send(b"Second deposit doi:10.7910/DVN/SECOND\n")
            return self.send(FILES[i][1])
        self.send(b"", 404)


SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeDataverse)
threading.Thread(target=SRV.serve_forever, daemon=True).start()


class Fixes4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.old_defaults = data.download.__defaults__
        data.download.__defaults__ = (None, 0.0)
        cls.old_host = os.environ.get("FACTORY_HOST_DATAVERSE")   # other test modules run their own fake host
        os.environ["FACTORY_HOST_DATAVERSE"] = f"http://127.0.0.1:{SRV.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        data.download.__defaults__ = cls.old_defaults
        if cls.old_host is None:
            os.environ.pop("FACTORY_HOST_DATAVERSE", None)
        else:
            os.environ["FACTORY_HOST_DATAVERSE"] = cls.old_host

    def lab(self, lid, kind="lab"):
        cli.cmd_project(self.con, lid, lid, lid, "0-question", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind=? WHERE id=?", (kind, lid))
        return self.con.execute("SELECT * FROM projects WHERE id=?", (lid,)).fetchone()

    def card(self, lid, cid, data_text):
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (lid, "card", "0-question", json.dumps({"id": cid, "data": data_text, "mode": "exploratory"}), "runner", time.time()))

    def fetch_docs(self, lid):
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,'fetch_docs','0-question','{}',?)", (lid, time.time()))
        done = runner.work(self.con, pack, 1, lid)
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone()
        self.assertEqual(r["outcome"], "passed", r["reason"])
        return json.loads(self.con.execute("SELECT body FROM records WHERE project=? AND kind='dataset_docs' ORDER BY id DESC", (lid,)).fetchone()["body"])

    def context(self, proj, tt):
        prompt, _ = pack.build_prompt(self.con, proj, {"id": 0, "type": tt, "stage": proj["stage"]}, {})
        return json.loads(prompt.split("## Context (from the ledger)\n```json\n", 1)[1].rsplit("\n```", 1)[0])

    def points(self, pid, action):
        return [r for r in self.con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point' ORDER BY id", (pid,))
                if json.loads(r["body"]).get("action", "").startswith(action)]

    # ---------- fetch_docs and the document rule ----------
    def test_dois_in_card_text(self):
        t = "Toy deposit, Harvard Dataverse doi:10.7910/DVN/example v1.0, also https://doi.org/10.5281/zenodo.123 and doi:10.7910/DVN/EXAMPLE."
        self.assertEqual(pack.dois_in(t), [("dataverse", "doi:10.7910/DVN/EXAMPLE"), ("zenodo", "123")])
        self.assertEqual(pack.dois_in("no doi here, 10.1000/xyz"), [])
        # PHASE4-LOG 25: a card may name a Zenodo record without a DOI or URL
        self.assertEqual(pack.dois_in("Zenodo 10000005 'ToyBench Log' or Zenodo 10000004 (90.4 MB), zenodo record 10000006 v3"),
                         [("zenodo", "10000005"), ("zenodo", "10000004"), ("zenodo", "10000006")])
        self.assertEqual(pack.dois_in("https://zenodo.org/records/10000005 is Zenodo 10000005"), [("zenodo", "10000005")])   # no double entry
        self.assertEqual(pack.dois_in("Zenodo 2025 release, zenodo 123, zenodos 45678"), [])   # a year, a short number, another word
        for t in ("Zenodo: 10000004", "Zenodo ID 10000004", "Zenodo record no. 10000004", "Zenodo #10000004", "Zenodo-10000004",
                  "Zenodo 10000004v3"):
            self.assertEqual(pack.dois_in(t), [("zenodo", "10000004")], t)
        for t in ("Zenodo 12000 downloads", "Zenodo 250000 files", "myzenodo 12345", "Zenodo \uff11\uff10\uff10\uff10\uff10\uff10\uff10\uff16"):
            self.assertEqual(pack.dois_in(t), [], t)   # counts, another word, fullwidth digits
        self.assertEqual(pack.dataset_slug("Q01", "dataverse", "doi:10.7910/DVN/EXAMPLE"), "Q01-dvn-example")
        self.assertEqual(pack.dois_in("DOI 10.7910/DVN/ABC and https://zenodo.org/records/77"), [("dataverse", "doi:10.7910/DVN/ABC"), ("zenodo", "77")])

    def test_fetch_docs_brings_documents_not_data(self):
        lab = self.lab("labDocs")
        self.card("labDocs", "D01", "Toy deposit doi:10.7910/DVN/TOYDOC, CC0.")
        self.card("labDocs", "D02", "Custom terms doi:10.7910/DVN/CUSTOM, and a host that is down doi:10.7910/DVN/DOWN.")
        rec = self.fetch_docs("labDocs")
        wt = Path(lab["repo"])
        folder = wt / "data/docs/D01-dvn-toydoc"
        self.assertEqual({p.name for p in folder.iterdir()}, KEEP)
        ddi = (folder / "codebook-ddi.xml").read_text()
        self.assertIn("screen", ddi); self.assertIn("caseQnty", ddi)   # the full-sample count stays (owner question 2, default)
        for gone in ("sumStat", "catStat", "valrng", "512", "1.1"):
            self.assertNotIn(gone, ddi)
        for p in wt.joinpath("data").rglob("*"):
            if p.is_file():
                self.assertFalse(any(u in p.read_text(errors="replace") for u in UNITS), p)
        self.assertIn("pid", (wt / "data/catalogue/D01-dvn-toydoc.columns.json").read_text())
        self.assertEqual([d["id"] for d in rec["datasets"]], ["D01-dvn-toydoc"])
        skipped = {s["id"]: s["reason"] for s in rec["skipped"]}
        self.assertIn("licence", skipped["D02-dvn-custom"]); self.assertIn("503", skipped["D02-dvn-down"])
        self.assertTrue(self.con.execute("SELECT 1 FROM data_access WHERE project='labDocs' AND kind='fetch'").fetchone())

    def test_reuse_applies_the_current_rule_and_empties_the_folder(self):
        key = data.store_key("dataverse", "doi:10.7910/DVN/OLDRULE", "1")
        root = data.store_dir(key)
        (root / "raw").mkdir(parents=True)
        body = dict(FILES.values())
        for n in ("README.txt", "descStats.tex", "raw.dta"):
            (root / "raw" / n).write_bytes(body[n])
        names = ("README.txt", "descStats.tex", "raw.dta")
        old = {"id": "x", "key": key, "host": "dataverse", "record": "doi:10.7910/DVN/OLDRULE", "version": "1", "licence": "CC0-1.0",
               "licence_as_seen": "CC0 1.0", "release_date": "", "landing": "l", "fetched": "t", "tables": {},
               "files": [{"name": n, "sha256": "s"} for n in names], "docs": [{"name": n, "sha256": "s"} for n in names]}
        wt = TMP / "wt-reuse"
        folder = wt / "data/docs/O01-dvn-oldrule"
        folder.mkdir(parents=True); (folder / "stale.txt").write_text("from another deposit")
        (root / "raw" / "clean.do").write_bytes(b"regress y x\n")   # allowed now, not in the stored list
        old["files"].append({"name": "clean.do", "sha256": "s"})
        data.write_worktree_files(dict(old, id="O01-dvn-oldrule"), root, wt)
        self.assertEqual({p.name for p in folder.iterdir()}, {"README.txt", "clean.do"})

    def test_reordered_dois_keep_their_own_folders(self):
        lab = self.lab("labOrder")
        self.card("labOrder", "R01", "doi:10.7910/DVN/TOYDOC")
        self.fetch_docs("labOrder")
        self.card("labOrder", "R01", "doi:10.7910/DVN/SECOND then doi:10.7910/DVN/TOYDOC")
        self.fetch_docs("labOrder")
        wt = Path(lab["repo"])
        self.assertIn("One row per person", (wt / "data/docs/R01-dvn-toydoc/README.txt").read_text())
        self.assertIn("Second deposit", (wt / "data/docs/R01-dvn-second/README.txt").read_text())
        self.assertIn("SECOND", json.loads((wt / "data/catalogue/R01-dvn-second.json").read_text())["record"])

    def test_projects_cannot_plan_fetch_docs(self):
        proj = self.lab("p-nofetch", kind="project")
        pack.plan_next(self.con, proj, {"id": 0, "type": "lab_head", "stage": "0-question"}, None,
                       {"status": "continue", "next_tasks": [{"type": "fetch_docs", "reason": "r"}, {"type": "critic", "reason": "r"}]})
        ev = self.con.execute("SELECT body FROM events WHERE project='p-nofetch' AND kind='tasks_filtered'").fetchone()
        self.assertIn("fetch_docs", ev["body"])
        self.assertNotIn("fetch_docs", [r[0] for r in self.con.execute("SELECT type FROM tasks WHERE project='p-nofetch'")])

    def test_lab_round_drops_novelty_after_synthesize(self):
        # PHASE4-LOG item 23: the synthesizer writes new card ids, the old shortlist cannot pass novelty
        def plan(lab, steps, status="continue"):
            self.lab(lab)
            pack.plan_next(self.con, self.con.execute("SELECT * FROM projects WHERE id=?", (lab,)).fetchone(),
                           {"id": 0, "type": "lab_head", "stage": "0-question"}, None,
                           {"status": status, "handoff": "h", "next_tasks": [{"type": t, "reason": "r"} for t in steps]})
            return [r[0] for r in self.con.execute("SELECT type FROM tasks WHERE project=? ORDER BY id", (lab,))]
        self.assertEqual(plan("labN1", ["synthesize", "critic", "novelty", "lab_head"]), ["synthesize", "critic", "lab_head"])
        self.assertIn("novelty after synthesize", self.con.execute(
            "SELECT body FROM events WHERE project='labN1' AND kind='tasks_filtered'").fetchone()["body"])
        self.assertEqual(plan("labN2", ["novelty", "synthesize", "critic", "lab_head"]), ["novelty", "synthesize", "critic", "lab_head"])
        self.assertIn("novelty", plan("labN3", ["synthesize", "lab_head", "novelty"]))   # a fresh shortlist comes first (the round adds a critic)
        self.assertEqual(plan("labN4", ["synthesize", "novelty", "critic", "synthesize", "novelty", "lab_head"]),
                         ["synthesize", "critic", "synthesize", "lab_head"])
        self.assertIsNone(self.con.execute("SELECT 1 FROM events WHERE project='labN3' AND kind='tasks_filtered'").fetchone())
        plan("labN5", ["synthesize", "critic", "novelty", "lab_head"], status="waiting_for_owner")
        held = [json.loads(b)["planned_tasks"] for (b,) in self.con.execute(
            "SELECT body FROM records WHERE project='labN5' AND kind='interaction_point'") if "planned_tasks" in json.loads(b)]
        self.assertTrue(held)
        self.assertNotIn("novelty", held[0])

    def test_critic_sees_every_claim_of_the_newest_round(self):
        # PHASE4-LOG 30: the context held the last 6 claim records, so a critic of an 11-claim round never saw C1 to C5
        proj = self.lab("p-claims", kind="project")
        self.con.execute("UPDATE projects SET stage='6-claims' WHERE id='p-claims'")
        proj = self.con.execute("SELECT * FROM projects WHERE id='p-claims'").fetchone()
        self.con.execute("PRAGMA foreign_keys=OFF")   # two fake interpret runs without run rows
        self.addCleanup(self.con.execute, "PRAGMA foreign_keys=ON")
        for run, n in (("r-old", 11), ("r-new", 11)):
            for i in range(1, n + 1):
                self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('p-claims','claim','6-claims',?,?,'runner',0)",
                                 (json.dumps({"id": f"C{i}", "text": f"{run} claim {i}"}), run))
        got = self.context(proj, "critic")["claims"]
        self.assertEqual([c["id"] for c in got], [f"C{i}" for i in range(1, 12)])
        self.assertTrue(all(c["text"].startswith("r-new") for c in got))

    def test_lab_head_sees_owner_decisions(self):
        # PHASE4-LOG 28: Lab C asked for the same owner answer three times
        lab = self.lab("labOwn")
        cli.cmd_project(self.con, "labOwn-p1", "p1", "labOwn", "0-question", "exploratory", None)
        self.con.execute("UPDATE projects SET kind='project' WHERE id='labOwn-p1'")
        proj = self.con.execute("SELECT * FROM projects WHERE id='labOwn-p1'").fetchone()
        self.lab("labOther")
        def dec(pid, text, writer="owner", scope="", holds=1, created=1.0, record=None):
            self.con.execute("INSERT INTO decisions(project, verbatim, scope, created, writer, still_holds, record) VALUES(?,?,?,?,?,?,?)",
                             (pid, text, scope, created, writer, holds, record))
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('labOwn','interaction_point','0-question',?,'runner',0)",
                         (json.dumps({"question": "D1: may the data be opened?", "status": "applied", "answer": "other", "note": "yes, all three"}),))
        rec = self.con.execute("SELECT max(id) FROM records").fetchone()[0]
        dec("labOwn", "D1 point: other (yes, all three)", "owner, relayed by claude from the chat", "interaction point", created=2.0, record=rec)
        dec("labOwn-p1", "use the 2 MB file first", created=3.0)
        dec("labOwn", "task 9 requeued", scope="task status", created=4.0)
        dec("labOwn", "builder note", writer="builder", created=5.0)
        dec("labOwn", "bot", writer="ownerless-bot", created=6.0)
        dec("labOwn", "reverted", holds=0, created=7.0)
        dec("labOther", "other lab", created=8.0)
        for ctx in (self.context(lab, "lab_head"), self.context(proj, "lab_head")):   # both directions
            rows = ctx["owner_decisions"]
            self.assertEqual([r.get("text") or r.get("answer") for r in rows], ["other", "use the 2 MB file first"])   # oldest first
            self.assertEqual((rows[0]["question"], rows[0]["note"]), ("D1: may the data be opened?", "yes, all three"))
            self.assertNotIn("owner_decisions_omitted", ctx)
        self.assertNotIn("owner_decisions", self.context(lab, "critic"))
        for k in range(12):   # past the budget: the newest rows stay, a long field is cut
            dec("labOwn", "x" * 3000, created=10.0 + k)
        ctx = self.context(lab, "lab_head")
        self.assertGreater(ctx["owner_decisions_omitted"], 0)
        self.assertTrue(ctx["owner_decisions"][-1]["text"].endswith(" [cut]"))
        self.assertLessEqual(len(json.dumps(ctx["owner_decisions"])), pack.OWNER_BUDGET + 200)

    # ---------- limits ----------
    def test_limits_carry_the_owner_extension_for_the_working_roles_only(self):
        lab = self.lab("labLim")
        for _ in range(2):
            self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('labLim','verdict','0-question',?, 'runner', 0)",
                             (json.dumps({"verdict": "REVISE"}),))
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('labLim','interaction_point','0-question',?, 'runner', 0)",
                         (json.dumps({"action": "revise_limit:0-question", "status": "applied", "answer": "other: allow 5 more rounds"}),))
        lim = self.context(lab, "lab_head")["limits"]
        self.assertEqual(lim["revise_verdicts_at_this_stage"], {"used": 2, "allowed": 6 + 5})   # D-044: a lab is exploratory
        self.assertEqual(set(self.context(lab, "critic")["limits"]), {"note"})   # reviewers judge the work, not the budget
        self.assertNotIn("limits", self.context(lab, "panel_unprimed"))

    def test_limits_follow_the_effective_mode(self):
        # D-044: exploratory projects and labs get 4 / 15 / 6, confirmatory projects keep 2 / 5 / 2
        lab, ex, co = self.lab("labMode"), self.lab("p-ex", kind="project"), self.lab("p-co", kind="project")
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id='p-co'")
        got = {p["id"]: tuple(pack.limit(self.con, p, k) for k in ("fix_rounds", "lab_head_rounds", "revise")) for p in (lab, ex, co)}
        self.assertEqual(got, {"labMode": (4, 15, 6), "p-ex": (4, 15, 6), "p-co": (2, 5, 2)})
        self.assertEqual(self.context(ex, "lab_head")["limits"]["lab_head_rounds"]["allowed"], 15)
        self.assertEqual(self.context(co, "lab_head")["limits"]["lab_head_rounds"]["allowed"], 5)
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p-co','interaction_point','0-question',?, 'runner', 0)",
                         (json.dumps({"action": "round_limit", "status": "applied", "answer": "allow 3 more rounds"}),))
        self.assertEqual(pack.lab_head_rounds(self.con, "p-co"), (0, 8))   # the owner extension adds on top
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p-ex','interaction_point','0-question',?, 'runner', 0)",
                         (json.dumps({"action": "revise_limit:0-question", "status": "applied", "answer": "allow more rounds"}),))
        self.assertEqual(pack.revise_state(self.con, "p-ex", "0-question"), (0, 12))   # no number: one more base limit

    # ---------- the owner points ----------
    def wait(self, proj, steps):
        pack.plan_next(self.con, proj, {"id": 0, "type": "lab_head", "stage": proj["stage"]}, None,
                       {"handoff": "Hold for the owner.", "status": "waiting_for_owner", "next_tasks": [{"type": t, "reason": "r"} for t in steps]})
        return self.points(proj["id"], "lab_head_wait")[-1]

    def answer(self, ip, choice):
        return pack.apply_answer(self.con, ip, json.loads(ip["body"]), choice)

    def queued(self, pid):
        return [r[0] for r in self.con.execute("SELECT type FROM tasks WHERE project=? AND status='queued' ORDER BY id", (pid,))]

    def test_lab_wait_raises_a_point_and_continue_queues_the_normal_round(self):
        lab = self.lab("labWait")
        ip = self.wait(lab, ["fetch_docs", "synthesize"])
        self.assertEqual(json.loads(ip["body"])["planned_tasks"], ["fetch_docs", "synthesize", "critic", "lab_head"])
        self.assertEqual(self.queued("labWait"), [])
        self.assertEqual(self.answer(ip, "other: continue, but skip verify"), "note recorded, the point is raised again")
        self.assertEqual(self.queued("labWait"), [])
        self.assertIn("newer", self.answer(ip, "continue with the planned tasks"))   # the old point is replaced
        self.answer(self.points("labWait", "lab_head_wait")[-1], "continue with the planned tasks")
        self.assertEqual(self.queued("labWait"), ["fetch_docs", "synthesize", "critic", "lab_head"])

    def test_project_wait_holds_the_project_and_respects_the_round_limit(self):
        proj = self.lab("p-wait", kind="project")
        ip = self.wait(proj, ["synthesize"])
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-wait'").fetchone()[0], "waiting")
        from factory.core import lifecycle
        lifecycle.step(self.con, pack, "p-wait")
        self.assertEqual(self.points("p-wait", "idle:"), [])
        self.answer(ip, "continue with the planned tasks")
        self.assertEqual(self.queued("p-wait"), ["synthesize", "critic", "lab_head"])
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-wait'").fetchone()[0], "active")
        for _ in range(pack.LIMITS["exploratory"]["lab_head_rounds"]):
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created, status) "
                             "VALUES('p-wait','lab_head','0-question','{}','lab_head run x',0,'done')")
        ip2 = self.wait(proj, ["critic"])
        self.assertIn("round limit", self.answer(ip2, "continue with the planned tasks"))
        self.assertTrue(self.points("p-wait", "round_limit"))

    def test_round_limit_allow_reactivates_and_queues_the_held_plan(self):
        proj = self.lab("p-rl", kind="project")
        for _ in range(pack.LIMITS["exploratory"]["lab_head_rounds"]):
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created, status) "
                             "VALUES('p-rl','lab_head','0-question','{}','lab_head run x',0,'done')")
        ip = self.wait(proj, ["verify"])
        self.answer(ip, "continue with the planned tasks")
        rl = self.points("p-rl", "round_limit")[-1]
        self.assertIn("raised again", self.answer(rl, "other: hm"))
        rl = self.points("p-rl", "round_limit")[-1]
        cli.main(["answer", str(rl["id"]), json.loads(rl["body"])["options"][0], "--writer", "test", "--source", "test"])
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-rl'").fetchone()[0], "active")
        self.assertEqual(self.queued("p-rl"), ["verify", "lab_head"])

    def test_wait_continue_does_not_release_a_revise_limit(self):
        proj = self.lab("p-both", kind="project")
        ip = self.wait(proj, ["critic"])
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p-both','interaction_point','0-question',?, 'runner', 0)",
                         (json.dumps({"action": "revise_limit:0-question", "options": ["allow 2 more rounds", "stop the project"]}),))
        self.assertIn("REVISE limit", self.answer(ip, "continue with the planned tasks"))
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-both'").fetchone()[0], "waiting")

    def test_revise_limit_free_note_asks_again(self):
        self.lab("p4-rev", kind="project")
        self.con.execute("UPDATE projects SET status='waiting' WHERE id='p4-rev'")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p4-rev','interaction_point','0-question',?, 'runner', 0)",
                         (json.dumps({"action": "revise_limit:0-question", "options": ["allow 2 more rounds", "stop the project"]}),))
        ip = self.points("p4-rev", "revise_limit")[0]
        self.assertIn("raised again", self.answer(ip, "other: what did the critic say?"))
        self.assertEqual(len(self.points("p4-rev", "revise_limit")), 2)

    def test_spawn_carries_the_conditions_left_for_stage_3(self):
        from factory.core import lifecycle
        lab = self.lab("labCarry")
        self.card("labCarry", "C01", "doi:10.7910/DVN/TOYDOC")
        ins = "INSERT INTO records(project, kind, stage, body, writer, created) VALUES('labCarry', ?, '0-question', ?, 'runner', 0)"
        self.con.execute(ins, ("shortlist", json.dumps({"shortlist": [{"card": "C01", "open_conditions": ["name the primary partition"]}]})))
        self.con.execute(ins, ("verdict", json.dumps({"verdict": "ACCEPT", "findings": [
            {"card": "C01", "severity": "minor", "issue": "bootstrap folds leak", "fix": "for stage 3: resample within folds"},
            {"card": "C01", "severity": "minor", "issue": "a typo", "fix": "fix it"}]})))
        pid = lifecycle.spawn(self.con, pack, lab, "C01", "exploratory", "test")
        text = json.loads(self.con.execute("SELECT body FROM records WHERE project=? AND kind='charter'", (pid,)).fetchone()["body"])["text"]
        self.assertIn("Conditions carried from the lab", text)
        self.assertIn("name the primary partition", text); self.assertIn("bootstrap folds leak", text); self.assertNotIn("a typo", text)

    def fetch_in_project(self, pid, files):
        cli.cmd_project(self.con, pid, pid, "labF", "2-data", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        spec = {"id": "toy", "host": "dataverse", "record": "doi:10.7910/DVN/TOYDOC", "version": "1.0", "licence": "CC0-1.0", "files": files,
                "commercial_use": "yes by CC0, panel terms unverified", "licence_quote": "CC0 1.0"}
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?, 'data_plan', '2-data', ?, 'runner', 0)",
                         (pid, json.dumps({"plan_file": "p.md", "datasets": [spec]})))
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?, 'fetch', '2-data', '{}', ?)", (pid, time.time()))
        done = runner.work(self.con, pack, 1, pid)
        return self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone()

    def test_fetch_takes_a_folder_path_for_the_bare_host_name(self):
        r = self.fetch_in_project("p-path", ["data.tab", "Replication/docs/README.txt"])
        self.assertEqual(r["outcome"], "passed", r["reason"])
        repo = self.con.execute("SELECT repo FROM projects WHERE id='p-path'").fetchone()[0]
        self.assertIn("panel terms unverified", (Path(repo) / "data/catalogue/toy.md").read_text())   # the plan's caveat is in the row

    def test_a_refused_fetch_goes_back_to_the_data_plan(self):
        r = self.fetch_in_project("p-badfile", ["data.tab", "nothere.pdf"])
        self.assertEqual(r["outcome"], "failed")
        t = self.con.execute("SELECT * FROM tasks WHERE project='p-badfile' AND type='data_plan' AND created_by LIKE 'fix loop%'").fetchone()
        self.assertIn("README.txt", json.loads(t["input"])["fetch_error"])   # the host's names come back to the author
        self.assertEqual(self.queued("p-badfile")[:2], ["data_plan", "fetch"])

    def test_unit_ids_in_scientific_notation_are_one_unit(self):
        self.assertEqual({data.norm_unit(x) for x in ("280713142", "2.80713142E8", "280713142.0", "\"2.80713142e+08\"")}, {"280713142"})
        self.assertEqual(data.norm_unit("007"), "007")
        self.assertEqual(data.norm_unit("2.5"), "2.5")

    def test_split_refuses_tables_whose_ids_do_not_meet(self):
        key = "test-ids-apart"
        root = data.store_dir(key)
        (root / "raw").mkdir(parents=True)
        (root / "raw" / "a.tab").write_text("id\tx\n" + "".join(f"{i}\t1\n" for i in range(100, 200)))
        (root / "raw" / "b.tab").write_text("id\ty\n" + "".join(f"p{i}\t1\n" for i in range(100, 200)))
        (root / "catalogue.json").write_text(json.dumps({"key": key, "host": "test", "record": key, "files": [{"name": "a.tab"}, {"name": "b.tab"}]}))
        with self.assertRaises(data.DataError) as e:
            data.split(key, {"unit_column": "id"}, {"split_ratio": 0.6, "min_units": 50})
        self.assertIn("share few unit ids", str(e.exception))

    def test_lab_head_schema_covers_every_allowed_project_task(self):
        enum = set(pack.TASK_TYPES["lab_head"]["schema"]["properties"]["next_tasks"]["items"]["properties"]["type"]["enum"])
        self.assertLessEqual({t for v in pack.ALLOWED_TASKS.values() for t in v}, enum)

    def test_conditions_for_later_stages_reach_the_later_contexts(self):
        proj = self.lab("p-carry", kind="project")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p-carry','verdict','2-data',?, 'runner', 0)",
                         (json.dumps({"verdict": "ACCEPT", "findings": [{"severity": "minor", "issue": "row base unknown", "fix": "for stage 5: tabulate"},
                                                                         {"severity": "minor", "issue": "typo", "fix": "fix"}]}),))
        self.assertNotIn("carried_conditions", self.context(proj, "critic"))   # stage 0: not yet
        self.con.execute("UPDATE projects SET stage='5-analysis' WHERE id='p-carry'")
        proj = self.con.execute("SELECT * FROM projects WHERE id='p-carry'").fetchone()
        cc = self.context(proj, "explore_scan")["carried_conditions"]
        self.assertEqual([(c["for_stage"], c["issue"]) for c in cc], [("5", "row base unknown")])

    def test_a_prompt_larger_than_one_argument_reaches_the_agent(self):
        lab = self.lab("labBig")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('labBig','charter','0-question',?, 'cli', 0)",
                         (json.dumps({"text": "x" * 300_000}),))   # over the 128 KB limit of one argument
        os.environ["FAKE_SCENARIO"] = "critic_ok"
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('labBig','critic','0-question','{}',?)", (time.time(),))
        done = runner.work(self.con, pack, 1, "labBig")
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone()
        self.assertNotEqual(r["failure_class"], "infra", r["reason"])

    def test_owner_compute_budget_reaches_the_sandbox_and_the_supervisor(self):
        proj = self.lab("p-budget", kind="project")
        self.assertEqual(pack.sandbox_seconds(self.con, "p-budget"), pack.SANDBOX_SECONDS)
        cli.main(["budget", "p-budget", "--sandbox-hours", "20", "--source", "test", "--writer", "test owner"])
        self.assertEqual(pack.sandbox_seconds(self.con, "p-budget"), 72000)
        self.assertEqual(pack.task_timeout(self.con, proj, {"type": "run_script"}, {"timeout_s": 3600}), 72900)
        self.assertEqual(pack.task_timeout(self.con, proj, {"type": "critic"}, {"timeout_s": 3600}), 3600)
        with self.assertRaises(SystemExit):
            cli.main(["budget", "p-budget", "--sandbox-hours", "100", "--source", "test"])
        from factory.core import analysis
        src = Path(analysis.__file__).read_text()
        self.assertIn('"FACTORY_SANDBOX_S", str(int(timeout))', src)   # the script reads the same budget

    def test_idle_free_note_raises_the_point_again(self):
        self.lab("p-idle", kind="project")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p-idle','interaction_point','0-question',?, 'runner', 0)",
                         (json.dumps({"action": "idle:0-question", "options": ["queue a lab head round", "stop the project"]}),))
        ip = self.points("p-idle", "idle:")[0]
        self.assertIn("raised again", self.answer(ip, "other: look at the scout notes first"))
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-idle'").fetchone()[0], "active")
        again = self.points("p-idle", "idle:")[-1]
        self.assertNotEqual(again["id"], ip["id"])
        self.answer(again, "queue a lab head round")
        self.assertEqual(self.queued("p-idle"), ["lab_head"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
