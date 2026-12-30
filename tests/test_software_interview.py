"""Software team: an author asks for an expert, and the cards reach the work. Real runner, guard and checks, a fake `claude`.

Run: python3 -m unittest tests.test_software_interview  (needs bwrap and StrictDoc, no network)
"""
import json, os, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "factory-test-tmp"
BASE.mkdir(parents=True, exist_ok=True)
sys.path[:0] = [str(HERE.parent), str(HERE)]
import needs  # noqa: E402


class Interview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if why := needs.overlay() or needs.strictdoc():
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="factory-swi-", dir=BASE))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_", "CLAUDE"))}
        env.update(FACTORY_STATE=str(cls.tmp / "state"), FACTORY_PACK="software", FACTORY_DISK_FLOOR="0", FACTORY_QUIET_WAIT_S="0", PATH=f"{HERE / 'fake_claude_sw'}:{env['PATH']}")
        p = subprocess.run([sys.executable, "-W", "ignore", str(HERE / "sw_interview_driver.py"), str(cls.tmp)], env=env, capture_output=True, text=True, timeout=900)
        if p.returncode:
            raise AssertionError(p.stderr[-3000:])
        cls.seen = json.loads(p.stdout.splitlines()[-1])
        cls.con = sqlite3.connect(cls.tmp / "state" / "ledger.sqlite")
        cls.con.row_factory = sqlite3.Row

    def test_the_work_goes_on_up_to_the_gate(self):
        """@relation(SF-INT-004, scope=function)"""
        x = self.seen["asked"]
        self.assertEqual((x["stage"], x["verdicts"], x["file"], x["held"]), ("1-design", 1, None, 0))   # designed and reviewed on the assumption
        self.assertEqual((len(x["missing"]), [a.split(":")[0] for a in x["open"]]), (1, ["interview"]))   # nothing else is missing, and nobody calls it idle

    def test_no_agent_reads_a_talk(self):
        """@relation(SF-INT-015, scope=function)"""
        r = self.con.execute("SELECT body FROM records WHERE kind='requirements' ORDER BY id LIMIT 1").fetchone()
        self.assertEqual(json.loads(r["body"])["handoff"], "talks denied")

    def test_the_cards_start_one_round_and_a_departure_waits(self):
        """@relation(SF-INT-013, scope=function)"""
        x = self.seen["departed"]
        self.assertEqual((x["stage"], x["verdicts"], x["open"], x["held"]), ("1-design", 2, ["card_departure:EC-01"], 0))
        self.assertIn("Offer only TLS 1.3.", x["file"])
        back = [r["reason"] for r in self.con.execute("SELECT u.reason FROM runs u JOIN tasks t ON t.id=u.task WHERE t.type='design' AND u.outcome='failed'")]
        self.assertEqual((len(back), "no answer for EC-01" in back[0]), (1, True))   # the author that left the card out was sent back

    def test_the_card_is_followed(self):
        x = self.seen["followed"]
        self.assertEqual((x["stage"], x["verdicts"], x["open"], x["held"]), ("2-tests", 3, [], 0))
        use = [json.loads(r["body"])["status"] for r in self.con.execute("SELECT body FROM records WHERE kind='card_use' ORDER BY id")]
        self.assertEqual(use, ["departs", "follows"])
        self.assertFalse(self.con.execute("SELECT 1 FROM events WHERE kind IN ('tick_error','expert_cards_error')").fetchall())

    def test_who_read_the_card(self):
        got = {}
        for r in self.con.execute("SELECT u.id, t.type FROM runs u JOIN tasks t ON t.id=u.task WHERE t.stage='1-design' AND u.outcome='passed' AND u.role NOT IN ('interviewer','runner') ORDER BY u.started"):
            got[r["type"]] = "Offer only TLS 1.3." in (self.tmp / "state" / "runs" / r["id"] / "prompt.md").read_text()   # the newest run of each
        self.assertEqual({t for t, on in got.items() if on}, {"design", "review_primed", "adjudicator"})
        self.assertIn("review_unprimed", got)


if __name__ == "__main__":
    unittest.main()
