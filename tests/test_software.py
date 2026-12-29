"""Software pack: the full lifecycle with a fake `claude` and the real guard, runner and sandbox.

A lab charter becomes a card, the card a project, and the project runs requirements, design, tests, build,
verify and release to "reported" with no owner input (judge level 4). On the way: a HIP is answered by the
panel, a design REVISE starts a second round, a broken first implementation is sent back by the green check,
and a later implementer that writes to a frozen test file fails with a policy error.
The lifecycle runs in its own process (tests/sw_driver.py); this module reads its ledger.
Run: python3 -m unittest tests.test_software  (needs bwrap, node and StrictDoc, no network)
"""
import json, os, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "factory-test-tmp"
BASE.mkdir(parents=True, exist_ok=True)
os.environ["FACTORY_STATE"] = tempfile.mkdtemp(prefix="sw-state-")   # before the first factory import
sys.path[:0] = [str(HERE.parent), str(HERE)]
from factory.packs.software import pack  # noqa: E402
import needs  # noqa: E402


class SoftwareLifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        why = needs.overlay() or needs.strictdoc()
        if why:
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="factory-sw-", dir=BASE))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_"))}
        env.update(FACTORY_STATE=str(cls.tmp / "state"), FACTORY_PACK="software", FACTORY_DISK_FLOOR="0", FACTORY_QUIET_WAIT_S="0",
                   PATH=f"{HERE / 'fake_claude_sw'}:{env['PATH']}")
        cls.proc = subprocess.run([sys.executable, "-W", "ignore", str(HERE / "sw_driver.py"), str(cls.tmp)], env=env,
                                  capture_output=True, text=True, timeout=3000)
        cls.con = sqlite3.connect(cls.tmp / "state" / "ledger.sqlite")
        cls.con.row_factory = sqlite3.Row

    def q(self, sql, *a):
        return self.con.execute(sql, a).fetchall()

    def test_0_driver(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr[-3000:])
        waits = [s["seconds"] for r in self.q("SELECT body FROM records WHERE kind IN ('green_check','focus_check')")
                 for s in json.loads(r["body"]).get("steps", []) if s["name"] == "machine load before tests"]
        self.assertTrue(waits and set(waits) == {0}, waits)   # the settings of the driver reach the runner's own tasks

    def test_reported(self):
        """@relation(SF-CORE-001, SF-LAB-001, scope=function)"""
        p = self.q("SELECT * FROM projects WHERE id='labT-s01'")
        self.assertTrue(p, "the card did not spawn a project")
        holds = [dict(t) for t in self.q("SELECT id, type, stage, status, note FROM tasks WHERE status IN ('hold','quarantine')")]
        self.assertEqual(p[0]["stage"], "reported", f"stage {p[0]['stage']}, holds {holds}")

    def test_every_stage_reviewed_and_adjudicated(self):
        """@relation(SF-LAB-002, SF-REV-001, scope=function)"""
        for st in pack.STAGE_ORDER:
            roles = {r["role"] for r in self.q("SELECT u.role FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='labT-s01' "
                                               "AND t.stage=? AND u.outcome='passed'", st)}
            self.assertTrue({"reviewer", "adjudicator", "runner"} <= roles, f"{st}: {roles}")
            n = self.q("SELECT COUNT(*) FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='labT-s01' AND t.stage=? "
                       "AND u.role='reviewer' AND u.outcome='passed'", st)[0][0]
            self.assertGreaterEqual(n, 2, st)

    def test_hip_answered_by_panel(self):
        """@relation(SF-HIP-003, SF-CORE-002, scope=function)"""
        pts = [json.loads(r["body"]) for r in self.q("SELECT body FROM records WHERE kind='interaction_point' AND project='labT-s01'")]
        hip = [b for b in pts if b.get("short") == "port default"]
        self.assertTrue(hip and hip[0]["status"] == "applied" and hip[0]["answered_by"] == "judge:panel", hip)
        self.assertTrue(self.q("SELECT 1 FROM decisions WHERE writer='judge:panel'"))
        self.assertEqual(self.q("SELECT COUNT(*) FROM records WHERE kind='hip_judgement'")[0][0] % 2, 0)

    def test_revise_and_fix_rounds(self):
        """@relation(SF-LAB-004, SF-LAB-005, scope=function)"""
        v = [json.loads(r["body"])["verdict"] for r in self.q(
            "SELECT body FROM records WHERE project='labT-s01' AND kind='verdict' AND stage='1-design' ORDER BY id")]
        self.assertEqual(v[:2], ["REVISE", "ACCEPT"])
        self.assertTrue(self.q("SELECT 1 FROM records WHERE project='labT-s01' AND kind='check_return' AND stage='3-build'"))

    def test_tests_frozen_and_green(self):
        """@relation(SF-BLD-004, SF-BLD-007, scope=function)"""
        frozen = {r["path"] for r in self.q("SELECT path FROM frozen WHERE project='labT-s01'")}
        self.assertTrue({"tests/add.test.ts", "factory-build.json"} <= frozen, frozen)
        g = json.loads(self.q("SELECT body FROM records WHERE project='labT-s01' AND kind='verify_check' ORDER BY id DESC LIMIT 1")[0]["body"])
        self.assertTrue(g["all_pass"], g["problems"])
        self.assertTrue(all(v["ok"] for v in g["matrix"].values()))
        self.assertTrue(any(s["group"] == "smoke" and s["rc"] == 0 for s in g["steps"]), g["steps"])

    def test_the_implementer_ran_the_frozen_tests_itself(self):
        """Through the config file and the server Claude Code would start; the broken first build shows red, the last one green.

        @relation(SF-BLD-011, scope=function)
        """
        ev = [json.loads(r["body"]) for r in self.q("SELECT body FROM events WHERE project='labT-s01' AND kind='self_run' ORDER BY id")]
        self.assertEqual(ev[0]["result"], "fail")
        self.assertTrue({"pass"} <= {e["result"] for e in ev}, ev)
        self.assertTrue(all(e["seconds"] > 0 and self.q("SELECT 1 FROM tasks WHERE id=? AND type='implement'", e["task"]) for e in ev))
        hand = json.loads(self.q("SELECT body FROM records WHERE project='labT-s01' AND kind='implementation' ORDER BY id LIMIT 1")[0]["body"])["handoff"]
        self.assertTrue(hand.endswith("fail,refused"), hand)   # the chained command was refused
        self.assertEqual([str(x) for x in (self.tmp / "state" / "runs").glob("*/work")], [])

    def test_strictdoc_trace(self):
        """@relation(SF-TRC-002, scope=function)"""
        sd = self.tmp / "state" / "projects" / "labT-s01" / "docs" / "sdoc"
        self.assertTrue((sd / "requirements.sdoc").is_file())
        tests = (sd / "test-trace.sdoc").read_text()
        self.assertIn("RESULT: PASSED", tests)
        self.assertIn("VALUE: REQ-001", tests)
        self.assertIn("VERDICT: VERIFIED", (sd / "verification-trace.sdoc").read_text())

    def test_a_test_added_in_the_middle_changes_no_other_id(self):
        """Two passes of one project: the second has a new repeated test between two others.

        @relation(SF-TRC-005, scope=function)
        """
        vs = [json.loads(r["body"]) for r in self.q("SELECT body FROM records WHERE project='labT-s01' AND kind='versions' ORDER BY id")]
        self.assertEqual({v["kind"] for v in vs}, {"design_check", "red_check", "green_check", "focus_check", "verify_check", "release_check"})
        rel = [v for v in vs if v["kind"] == "release_check"]
        old, new = rel[0]["tests"], rel[-1]["tests"]
        self.assertEqual((sorted(old), sorted(new)), (["TST-0001", "TST-0002", "TST-0003"], ["TST-0001", "TST-0002", "TST-0003", "TST-0004"]))
        self.assertEqual({t: (new[t]["file"], new[t]["links"], new[t]["results"]) for t in old},
                         {t: (old[t]["file"], old[t]["links"], old[t]["results"]) for t in old})
        self.assertEqual(new["TST-0004"]["results"], {"zero": "passed", "large number": "passed"})
        self.assertNotEqual(old["TST-0001"]["version"], new["TST-0001"]["version"])   # its file changed: the older result saw another version
        self.assertEqual(new["TST-0001"]["links"], {"REQ-001": rel[-1]["requirements"]["REQ-001"], "DE-WP-WP-01": rel[-1]["design"]["DE-WP-WP-01"]["version"]})
        sd = (self.tmp / "state" / "projects" / "labT-s01" / "docs" / "sdoc" / "test-trace.sdoc").read_text()
        self.assertIn(f"UID: TST-0003\nTITLE: test TST-0003 adds a negative number\n", sd)
        self.assertIn("UID: TST-0004-zero\n", sd)
        self.assertIn(f"VERSION: {new['TST-0001']['version']}\nSEEN: DE-WP-WP-01@", sd)
        # the records that go into prompts hold no version list
        self.assertFalse([1 for r in self.q("SELECT body FROM records WHERE kind LIKE '%_check'") if "versions" in json.loads(r["body"])])

    def test_the_archive_holds_the_verdicts(self):
        """@relation(SF-TRC-003, scope=function)"""
        import tarfile
        for r in self.q("SELECT body FROM records WHERE project='labT-s01' AND kind='release_check'"):
            with tarfile.open(json.loads(r["body"])["artefact"]["path"]) as t:
                names = t.getnames()
                self.assertEqual(len(names), len(set(names)), names)
                self.assertFalse([n for n in names if n.startswith("docs/context")])
                self.assertIn("src/add.ts", names)
                self.assertIn("verifier: verified by test", t.extractfile("docs/sdoc/verification-trace.sdoc").read().decode())

    def test_write_to_frozen_test_fails(self):
        """The guard refuses the write before it happens; the frozen file on main keeps its frozen hash.

        @relation(SF-BLD-004, scope=function)
        """
        import hashlib
        r = self.q("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.created_by='frozen test'")
        self.assertTrue(r)
        canary = (self.tmp / "state" / "runs" / r[0]["id"] / "canary.log").read_text().splitlines()
        blocked = [json.loads(x) for x in canary if '"block"' in x]
        self.assertTrue(any("tests/add.test.ts" in (b.get("target") or "") for b in blocked), canary[-5:])
        f = self.q("SELECT sha256 FROM frozen WHERE project='labT-s01' AND path='tests/add.test.ts'")[0][0]
        on_main = hashlib.sha256((self.tmp / "state" / "projects" / "labT-s01" / "tests/add.test.ts").read_bytes()).hexdigest()
        self.assertEqual(f, on_main)


if __name__ == "__main__":
    unittest.main()
