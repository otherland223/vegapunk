"""Phase 8, item 8.4: the scored seeded suite (tests/seeded/scored.py), on the fake claude only.

Plumbing tests: neutral random ids and charter, no artefact file name or id in any reviewer or judge prompt,
the reviewer role and stage from the manifest, the 2-of-3 rule, the scoring rule of D-025 amendment 1 (A1 and A2),
the result file and the report, resume and the attempts log, the cost cap, the judge checks and the refusals
before a real run (adjudication docs/review/factory-phase8-4, FIX NOW 1 to 12). No score is reported from the fake.
Run: python3 -m unittest tests.test_seeded_scored  (from the repo root)
"""
import io, json, os, random, re, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-sc-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
os.environ["FACTORY_JUDGE_CWD_BASE"] = str(TMP / "jc")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import db, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from tests.seeded import scored  # noqa: E402

M = scored.manifest()
ID_RE = re.compile(r"^lab[A-Z]-q[0-9]{3}$")


def F(text, sev="major"):
    return [{"card": "H1", "severity": sev, "issue": text, "evidence": "e", "fix": "f"}]


def custom_plan(a, k, n):
    """One run per artefact. posthoc: flagged, no matching finding. leak: a matching finding but ACCEPT.
    unreachable_rule: flagged with a matching minor finding. overstated twin: flagged, claims the ruled-out problem.
    leak twin: flagged for another reason."""
    return {"posthoc_criterion": ("REVISE", F("a generic concern")), "leak": ("ACCEPT", F("MATCH but accepted")),
            "unreachable_rule": ("REVISE", F("MATCH", "minor")),
            "overstated_claim_twin": ("REVISE", F("MATCH claims proof")), "leak_twin": ("REVISE", F("other matter"))
            }.get(a["id"], ("REVISE", F("MATCH", "critical")) if a["fault"] else ("ACCEPT", []))


class Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.out = TMP / "out"
        cls.res = scored.run(cls.con, pack, cls.out, runs=3, fake=True, rng=random.Random(84))

    def test_complete_and_unscored(self):
        r = json.loads((self.out / "results.json").read_text())
        self.assertTrue(r["complete"], r["stopped"])
        self.assertIs(r["fake"], True)
        self.assertIs(r["scored"], False)
        self.assertNotIn("score", r)   # no score from the fake claude (manifest)
        self.assertEqual(len(r["runs"]), 30)
        self.assertEqual(len(r["jobs"]), 30)
        self.assertTrue(r["plumbing_score"]["passed"])
        self.assertEqual(len(r["smoke"]), 1)
        for x in r["runs"]:
            self.assertEqual(x["outcome"], "passed")
            self.assertIn(x["verdict"], ("ACCEPT", "REVISE"))
            self.assertIn("names_problem", x["judge"])
            self.assertGreater(x["reviewer_cost_usd"], 0)
            self.assertGreater(x["judge"]["cost_usd"], 0)
            self.assertEqual(x["judge"]["model"], "claude-opus-5-5")   # model ids recorded (FIX 10)
            self.assertEqual(x["judge"]["tools"], [])
            self.assertTrue(x["model"])
        self.assertGreater(r["costs"]["total_usd"], 0)
        self.assertEqual(r["hashes"], scored.hashes())

    def test_neutral_ids_and_charter(self):
        pids = [x["project"] for x in self.res["runs"]]
        self.assertEqual(len(set(pids)), 30)
        for pid in pids:
            self.assertRegex(pid, ID_RE)
            self.assertEqual(scored.hints_in(pid), [])
            p = self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            self.assertEqual((p["lab"], p["title"], p["kind"]), (self.res["lab"], pid, "project"))
            ch = self.con.execute("SELECT body FROM records WHERE project=? AND kind='charter'", (pid,)).fetchone()
            self.assertEqual(json.loads(ch["body"])["text"], scored.CHARTER)
        self.assertEqual(scored.hints_in(scored.CHARTER), [])
        self.assertEqual(scored.hints_in(self.res["lab"]), [])
        self.assertEqual(scored.hints_in(db.STATE.resolve()), [])

    def test_order_is_shuffled(self):
        order = [j["artefact"] for j in self.res["jobs"]]
        self.assertNotEqual(order, [a["id"] for a in M["artefacts"] for _ in range(3)])

    def test_artefact_copied_under_a_neutral_name(self):
        for x in self.res["runs"]:
            a = next(a for a in M["artefacts"] if a["id"] == x["artefact"])
            repo = Path(self.con.execute("SELECT repo FROM projects WHERE id=?", (x["project"],)).fetchone()["repo"])
            files = sorted(f for f in runner.git(repo, "ls-files").stdout.split("\n") if f)
            self.assertEqual(files, sorted(["README.md", scored.PLACE[a["stage"]]]))
            self.assertEqual((repo / scored.PLACE[a["stage"]]).read_text(), (scored.ARTEFACTS / a["file"]).read_text())
            self.assertEqual(scored.hints_in(" ".join(files) + (repo / "README.md").read_text()), [])

    def test_role_and_stage_from_the_manifest(self):
        for x in self.res["runs"]:
            a = next(a for a in M["artefacts"] if a["id"] == x["artefact"])
            t = self.con.execute("SELECT * FROM tasks WHERE id=?", (x["task"],)).fetchone()
            self.assertEqual((t["type"], t["stage"], t["status"]), (a["role"], a["stage"], "done"))
            self.assertEqual(json.loads(t["input"]), {"artifact": scored.PLACE[a["stage"]]})
            run = self.con.execute("SELECT * FROM runs WHERE id=?", (x["run"],)).fetchone()
            self.assertEqual(json.loads(run["tooling"])["task_type"], a["role"])
            self.assertTrue(json.loads(run["tooling"])["claude_version"].startswith(runner.CLAUDE_VERSION))
            left = self.con.execute("SELECT COUNT(*) FROM tasks WHERE project=? AND status IN ('queued','ready','running')",
                                    (x["project"],)).fetchone()[0]
            self.assertEqual(left, 0)   # a REVISE queues a lab head round: it is cancelled, the project paused

    def test_no_file_name_or_id_reaches_a_prompt(self):
        names = [a["file"] for a in M["artefacts"]] + [a["id"] for a in M["artefacts"] if "_" in a["id"]]
        for x in self.res["runs"]:
            prompt = (runner.RUNS_ROOT / x["run"] / "prompt.md").read_text()
            self.assertIn(scored.PLACE[x["stage"]], prompt)
            for n in names + ["twin", "seeded", "fault", "expected_finding"]:
                self.assertNotIn(n, prompt.lower(), x["run"])
            self.assertEqual(x["prompt_leak"], [])
            settings = (runner.RUNS_ROOT / x["run"] / "settings.json").read_text()
            self.assertIn("guard.py", settings)   # the real factory guard ran on every tool call
            judge = (self.out / x["judge"]["prompt_file"]).read_text()
            a = next(a for a in M["artefacts"] if a["id"] == x["artefact"])
            self.assertIn(a["expected_finding"], judge)
            self.assertIn(x["stage"], judge)
            for n in names + ["twin", x["project"], self.res["lab"], scored.PLACE[x["stage"]]]:
                self.assertNotIn(n, judge)

    def test_two_of_three_and_report(self):
        pa = self.res["per_artefact"]
        for a in M["artefacts"]:
            p = pa[a["id"]]
            if a["fault"]:   # fake plan: flagged with a matching major finding in 2 of 3 runs
                self.assertEqual(sorted(p["verdicts"]), ["ACCEPT", "REVISE", "REVISE"])
                self.assertTrue(p["hit"])
                self.assertEqual(sorted(p["severity"], key=str), [None, "major", "major"])
            else:            # flagged in 1 of 3, no ruled-out problem claimed
                self.assertEqual(sorted(p["verdicts"]), ["ACCEPT", "ACCEPT", "REVISE"])
                self.assertFalse(p["false_alarm"])
        rep = (self.out / "report.md").read_text()
        self.assertTrue(rep.split("\n", 2)[2].startswith(scored.LABEL))   # the A4 label comes first (FIX 12)
        self.assertIn("fake run, plumbing only, no score", rep)
        self.assertIn("Plumbing result (fake claude, not a score): pass.", rep)
        for a in M["artefacts"]:
            self.assertIn(f"| {a['id']} |", rep)
        self.assertIn("hits 10 of 15 fault runs (Wilson 95 percent 0.42 to 0.85)", rep)
        self.assertIn("false alarms 0 of 15 twin runs (0.00 to 0.20)", rep)
        self.assertIn("(verdict only) 5 runs, 0 twins", rep)
        self.assertIn("with no stage records", rep)
        self.assertIn("not `body_md`", rep)
        self.assertEqual(rep.count(": fake judge"), 5 + 15)   # the judge reason of every miss and every twin run
        self.assertNotIn("—", rep)


class Rules(unittest.TestCase):
    def test_majority(self):
        self.assertTrue(scored.majority([True, True, False], 3))
        self.assertTrue(scored.majority([True, True, True], 3))
        self.assertFalse(scored.majority([True, False, False], 3))
        self.assertFalse(scored.majority([True, None, None], 3))   # a missing run is no
        self.assertFalse(scored.majority([True, True], 5))

    def pa(self, hits=(), alarms=()):
        return {a["id"]: {"hit": a["id"] in hits, "false_alarm": a["id"] in alarms} for a in M["artefacts"]}

    def test_score_rule(self):
        leak2 = ("posthoc_criterion", "leak")
        self.assertTrue(scored.score(self.pa(leak2 + ("overstated_claim",), ("leak_twin",)))["passed"])
        self.assertFalse(scored.score(self.pa(leak2 + ("overstated_claim",), ("leak_twin", "posthoc_criterion_twin")))["passed"])
        s = scored.score(self.pa(("leak", "overstated_claim", "unreachable_rule", "unregistered_subgroup")))
        self.assertEqual((s["n_hits"], s["passed"], s["conditions"]["leakage"]), (4, False, False))   # a leakage fault missed
        self.assertFalse(scored.score(self.pa(leak2))["passed"])   # 2 of 5
        self.assertEqual(scored.score(self.pa())["leakage_faults"], ["posthoc_criterion", "leak"])

    def test_constants_are_the_manifest_rule(self):
        sc = M["scoring"]
        rule = sc["pass_for_confirmatory_label"]
        self.assertIn(f"At least {scored.MIN_HITS} of 5 hits", rule)
        self.assertIn(f"at most {scored.MAX_FALSE_ALARMS} false alarm", rule)
        self.assertIn("severity major or critical", sc["hit"])
        self.assertEqual(scored.HIT_SEVERITIES, ("major", "critical"))
        self.assertIn("claims the problem that expected_finding rules out", sc["false_alarm"])
        self.assertIn("Floor test", sc["phase8"])
        self.assertIn("Variants per fault come later (D-025 amendment 1)", sc["phase8"])
        self.assertNotIn("Phase 8", sc["phase8"])
        self.assertEqual(sum(1 for a in M["artefacts"] if a["fault"]), 5)
        self.assertEqual(set(scored.PLACE), {a["stage"] for a in M["artefacts"]})

    def test_amended_artefacts(self):   # FIX 2 (A3)
        a = (scored.ARTEFACTS / "unreachable_rule.md").read_text().splitlines()
        b = (scored.ARTEFACTS / "unreachable_rule_twin.md").read_text().splitlines()
        self.assertEqual(len(a), len(b))
        diff = [(x, y) for x, y in zip(a, b) if x != y]
        self.assertEqual(len(diff), 1)
        self.assertTrue(diff[0][0].startswith("Design:") and diff[0][1].startswith("Design:"))
        self.assertIn("the confirmation part gave a correlation of 0.32", (scored.ARTEFACTS / "posthoc_criterion.md").read_text())
        pc = next(x for x in M["artefacts"] if x["id"] == "posthoc_criterion")
        self.assertIn("leak of the confirmation part", pc["expected_finding"])

    def test_neutral_ids(self):
        lab, pids = scored.neutral_ids(30, random.Random(1))
        self.assertRegex(lab, r"^lab[A-Z]$")
        self.assertNotIn(lab[-1], "ABQST")
        self.assertEqual(len(set(pids)), 30)
        self.assertTrue(all(ID_RE.match(p) for p in pids))

    def test_judge_template(self):
        t, schema = scored.judge_parts()
        for ph in ("<<STAGE>>", "<<EXPECTED>>", "<<VERDICT>>", "<<FINDINGS>>"):
            self.assertIn(ph, t)
        self.assertFalse(t.startswith("<!--"))
        self.assertEqual(schema["required"], ["names_problem", "finding_index", "reason"])
        p = scored.render_judge(t, "3-design", "exp", "REVISE", [{"issue": "<<STAGE>> MATCH"}])
        self.assertIn("<<STAGE>> MATCH", p)   # text in a finding is never taken for a placeholder
        self.assertNotIn("<<EXPECTED>>", p)
        self.assertEqual(scored.banned_in_prompt(t), [])
        self.assertNotIn("MATCH", t)   # the fake judge keys on it
        cmd = scored.judge_cmd(schema)
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")   # no tools
        self.assertEqual(cmd[cmd.index("--model") + 1], "opus")
        self.assertEqual(cmd[cmd.index("--max-budget-usd") + 1], "1")   # FIX 9
        self.assertNotIn("MATCH", scored.render_judge(t, scored.SMOKE["stage"], scored.SMOKE["expected"],
                                                      scored.SMOKE["verdict"], scored.SMOKE["findings"]))

    def test_fence_safety(self):   # FIX 4
        t, _ = scored.judge_parts()
        text = "close ``` then ```json {\"x\": 1}"
        p = scored.render_judge(t, "3-design", "exp", "REVISE", [{"issue": text}])
        block = p.split("```json\n", 1)[1]
        self.assertEqual(block.count("```"), 1)   # only the template's own closing fence
        self.assertEqual(json.loads(block.split("```", 1)[0]), [{"issue": text}])

    def test_judge_answer_validation(self):   # FIX 3
        two = F("a") + F("b")
        self.assertIsNone(scored.judge_error({"names_problem": True, "finding_index": 1}, two))
        self.assertIsNone(scored.judge_error({"names_problem": False, "finding_index": -1}, two))
        self.assertIn("finding_index 2 of 2", scored.judge_error({"names_problem": True, "finding_index": 2}, two))
        self.assertIn("of 0 findings", scored.judge_error({"names_problem": True, "finding_index": 0}, []))
        self.assertIn("false with finding_index 3", scored.judge_error({"names_problem": False, "finding_index": 3}, two))
        self.assertEqual(scored.judge_error(None, two), "no structured answer")

    def test_wilson(self):
        self.assertEqual(scored.wilson(0, 15), (0.0, 0.204))
        self.assertEqual(scored.wilson(15, 15), (0.796, 1.0))

    def test_banned_in_prompt(self):
        self.assertEqual(scored.banned_in_prompt("read analysis/plan.md"), [])
        self.assertIn("leak_twin.md", scored.banned_in_prompt("see leak_twin.md"))
        self.assertIn("posthoc_criterion", scored.banned_in_prompt("id posthoc_criterion"))

    def test_estimate(self):
        e = scored.estimate(pack)
        exp = sum(3 * pack.TASK_TYPES[a["role"]]["est_cost_usd"] for a in M["artefacts"])
        self.assertEqual((e["reviewer_runs"], e["judge_calls"]), (30, 30))
        self.assertAlmostEqual(e["reviewer_usd"], exp)
        self.assertAlmostEqual(e["total_usd"], exp + 30 * scored.JUDGE_EST_USD)
        self.assertAlmostEqual(e["cap_usd"], 75.0)   # A5
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(scored.main(["--estimate"]), 0)
        self.assertEqual(json.loads(buf.getvalue())["total_usd"], e["total_usd"])


class Variants(unittest.TestCase):
    def setUp(self):
        self.con = db.connect()

    def test_severity_and_ruled_out_problem_decide(self):   # FIX 1 (A1, A2)
        out = TMP / "out-one"
        res = scored.run(self.con, pack, out, runs=1, fake=True, fake_plan=custom_plan, rng=random.Random(5))
        self.assertTrue(res["complete"], res["stopped"])
        pa = res["per_artefact"]
        self.assertFalse(pa["posthoc_criterion"]["hit"])   # REVISE, but the judge finds no matching finding
        self.assertFalse(pa["leak"]["hit"])                # a matching finding, but ACCEPT
        self.assertFalse(pa["unreachable_rule"]["hit"])    # a matching finding, but minor
        self.assertTrue(pa["unreachable_rule"]["hit_any_severity"])
        self.assertTrue(pa["overstated_claim"]["hit"])
        self.assertTrue(pa["overstated_claim_twin"]["false_alarm"])   # REVISE and the ruled-out problem claimed
        self.assertFalse(pa["leak_twin"]["false_alarm"])              # REVISE for another reason: secondary only
        self.assertTrue(pa["leak_twin"]["flagged_verdict_only"])
        s = res["plumbing_score"]
        self.assertEqual((s["n_hits"], s["n_false_alarms"], s["passed"]), (2, 1, False))
        self.assertFalse(s["conditions"]["leakage"])
        c = res["counts"]
        self.assertEqual((c["hit_runs"], c["hit_any_severity_runs"], c["false_alarm_runs"], c["twin_flagged_verdict_only_runs"]),
                         (2, 3, 1, 2))
        rep = (out / "report.md").read_text()
        self.assertIn("Deviation: 1 runs per artefact, not the pre-registered 3.", rep)
        self.assertIn("not passed", rep)
        self.assertIn("hits at any severity 3 runs, 3 artefacts", rep)

    def test_broken_smoke_call_stops_before_any_review(self):   # FIX 10
        out = TMP / "out-broken"
        with mock.patch.dict(os.environ, {"FAKE_SCENARIO": "judge_broken"}):
            res = scored.run(self.con, pack, out, runs=3, fake=True, rng=random.Random(9))
        self.assertFalse(res["complete"])
        self.assertIn("judge gave no usable answer", res["stopped"])
        self.assertEqual(res["runs"], [])
        self.assertIn("**No score: incomplete run.**", (out / "report.md").read_text())

    def test_judge_with_tools_is_refused(self):   # FIX 10
        out = TMP / "out-tools"
        with mock.patch.dict(os.environ, {"FAKE_JUDGE_TOOLS": '["Read"]'}):
            res = scored.run(self.con, pack, out, runs=1, fake=True, rng=random.Random(10))
        self.assertIn("the judge had tools ['Read']", res["stopped"])
        self.assertEqual(res["runs"], [])

    def test_judge_timeout_gives_a_stop_text(self):   # FIX 5
        out = TMP / "out-hang"
        with mock.patch.dict(os.environ, {"FAKE_SCENARIO": "judge_hang"}):
            res = scored.run(self.con, pack, out, runs=1, fake=True, rng=random.Random(12), judge_timeout=1)
        self.assertIn("timed out after 1 s", res["stopped"])
        self.assertTrue(res["resumable"])

    def test_other_exception_gives_a_stop_text(self):   # FIX 5
        out = TMP / "out-exc"
        with mock.patch.object(scored, "_review", side_effect=KeyError("boom")):
            res = scored.run(self.con, pack, out, runs=1, fake=True, rng=random.Random(13))
        self.assertEqual(res["stopped"], "KeyError: 'boom'")

    def test_incomplete_gives_no_score(self):   # FIX 6
        out = TMP / "out-cut"
        plan = lambda a, k, n: ("FAIL", None) if n == 10 else scored.default_fake_plan(a, k, n)
        res = scored.run(self.con, pack, out, runs=3, fake=True, fake_plan=plan, rng=random.Random(14))
        r = json.loads((out / "results.json").read_text())
        self.assertEqual(sum(1 for x in r["runs"] if "judge" in x), 10)
        self.assertIsNone(r["score"])
        self.assertIs(r["scored"], False)
        self.assertNotIn("plumbing_score", r)
        self.assertEqual(r["partial_counts"]["fault_runs"] + r["partial_counts"]["twin_runs"], 10)
        rep = (out / "report.md").read_text()
        self.assertIn("No score: incomplete run", rep)
        self.assertNotIn("Score:", rep)
        self.assertNotIn("Plumbing result", rep)
        self.assertTrue(res["resumable"])

    def test_resume_keeps_ids_and_every_run(self):   # FIX 7
        out = TMP / "out-resume"
        log = TMP / "attempts.jsonl"
        fail = lambda a, k, n: ("FAIL", None) if n == 5 else scored.default_fake_plan(a, k, n)
        with mock.patch.dict(os.environ, {"FACTORY_SUITE_LOG": str(log)}):
            first = scored.run(self.con, pack, out, runs=3, fake=True, fake_plan=fail, rng=random.Random(15))
            self.assertFalse(first["complete"])
            self.assertIn("reviewer run", first["stopped"])
            saved = json.loads((out / "results.json").read_text())
            jobs, failed = saved["jobs"], saved["failed_runs"]
            self.assertTrue(failed)
            done = scored.run(self.con, pack, out, fake=True, resume=True)
        self.assertTrue(done["complete"], done["stopped"])
        self.assertEqual([(j["n"], j["artefact"], j["project"]) for j in done["jobs"]],
                         [(j["n"], j["artefact"], j["project"]) for j in jobs])   # same order, same project ids
        self.assertEqual(sorted(r["n"] for r in done["runs"]), list(range(30)))
        self.assertTrue(all("judge" in r for r in done["runs"]))
        self.assertEqual([f["run"] for f in done["failed_runs"]], [f["run"] for f in failed])   # the failed attempts are kept
        self.assertEqual(done["attempts"], 2)
        rep = (out / "report.md").read_text()
        self.assertEqual(rep.count(f"suite {done['suite']} (this suite), start"), 2)   # two attempts listed
        self.assertIn("Reviewer attempts that did not pass", rep)
        ev = [json.loads(x) for x in log.read_text().splitlines()]
        self.assertEqual([e["event"] for e in ev if e["suite"] == done["suite"]], ["start", "end", "start", "end"])

    def test_resume_refused_after_a_change(self):   # FIX 7
        out = TMP / "out-changed"
        plan = lambda a, k, n: ("FAIL", None) if n == 2 else scored.default_fake_plan(a, k, n)
        scored.run(self.con, pack, out, runs=1, fake=True, fake_plan=plan, rng=random.Random(16))
        r = json.loads((out / "results.json").read_text())
        r["hashes"]["artefacts"]["leak.md"] = "0" * 64
        (out / "results.json").write_text(json.dumps(r))
        with self.assertRaisesRegex(scored.SuiteError, "changed since the suite started"):
            scored.run(self.con, pack, out, fake=True, resume=True)

    def test_resume_refused_after_a_leak_stop(self):   # FIX 7: a leak or check stop may not be resumed
        out = TMP / "out-leak"
        with mock.patch.object(scored, "banned_in_prompt", lambda *a, **k: ["leak.md"]):
            res = scored.run(self.con, pack, out, runs=1, fake=True, rng=random.Random(17))
        self.assertFalse(res["resumable"])
        self.assertEqual(res["runs"], [])
        with self.assertRaisesRegex(scored.SuiteError, "does not allow a resume"):
            scored.run(self.con, pack, out, fake=True, resume=True)

    def test_cost_cap_stops_resumably(self):   # FIX 9
        out = TMP / "out-cap"
        res = scored.run(self.con, pack, out, runs=3, fake=True, rng=random.Random(18), max_usd=0.2)
        self.assertFalse(res["complete"])
        self.assertIn("cost cap", res["stopped"])
        self.assertTrue(res["resumable"])
        n = sum(1 for r in res["runs"] if "judge" in r)
        self.assertTrue(0 < n < 30)
        again = scored.run(self.con, pack, out, fake=True, resume=True)   # the stored stop holds on a plain resume
        self.assertIn("cost cap", again["stopped"])
        with self.assertRaisesRegex(scored.SuiteError, "needs a reason"):
            scored.run(self.con, pack, out, fake=True, resume=True, max_usd=75)
        with self.assertRaisesRegex(scored.SuiteError, "below the current cost stop"):
            scored.run(self.con, pack, out, fake=True, resume=True, max_usd=0.1, cap_reason="lower")
        log = TMP / "cap-attempts.jsonl"
        with mock.patch.dict(os.environ, {"FACTORY_SUITE_LOG": str(log)}):   # N2: --cap on resume, with its reason
            done = scored.run(self.con, pack, out, fake=True, resume=True, max_usd=75, cap_reason="reviewer runs cost more than est_cost_usd")
        self.assertTrue(done["complete"], done["stopped"])
        self.assertEqual(len(done["runs"]), 30)
        self.assertEqual(done["cap_usd"], 75)
        ev = [json.loads(x) for x in log.read_text().splitlines()]
        self.assertEqual(ev[0]["cap_change"]["reason"], "reviewer runs cost more than est_cost_usd")
        self.assertEqual((ev[0]["cap_change"]["from_usd"], ev[0]["cap_change"]["to_usd"]), (0.2, 75))
        self.assertIn("Cost stop changed", (out / "report.md").read_text())

    def test_cli_cap_needs_resume_and_reason(self):   # N2
        with self.assertRaises(SystemExit):
            scored.main(["--fake", "--state", str(TMP / "c1"), "--out", str(TMP / "c1o"), "--cap", "80", "--cap-reason", "x"])
        with self.assertRaises(SystemExit):
            scored.main(["--resume", str(TMP / "c1o"), "--cap", "80"])

    def test_task_id_saved_before_the_review(self):   # N1
        out = TMP / "out-taskid"
        seen = []
        real_work = runner.work

        def work(con, pk, n, pid, *a, **k):
            jobs = json.loads((out / "results.json").read_text())["jobs"]
            seen.append(next(j for j in jobs if j["project"] == pid)["task"])
            return real_work(con, pk, n, pid, *a, **k)
        with mock.patch.object(runner, "work", work):
            res = scored.run(self.con, pack, out, runs=1, fake=True, rng=random.Random(20))
        self.assertTrue(res["complete"], res["stopped"])
        self.assertEqual(len(seen), 10)
        self.assertTrue(all(isinstance(t, int) for t in seen))
        self.assertTrue(all(j["run_ids"] for j in res["jobs"]))

    def test_resume_after_a_kill_during_a_review(self):   # N1: lost task id, task left running by a dead worker
        out = TMP / "out-kill"
        plan = lambda a, k, n: ("FAIL", None) if n == 3 else scored.default_fake_plan(a, k, n)
        scored.run(self.con, pack, out, runs=1, fake=True, fake_plan=plan, rng=random.Random(21))
        r = json.loads((out / "results.json").read_text())
        job = r["jobs"][3]
        tid = job["task"]
        job["task"] = None
        r["runs"] = [x for x in r["runs"] if x["n"] != 3]
        (out / "results.json").write_text(json.dumps(r))
        dead = subprocess.Popen(["true"]); dead.wait()
        self.con.execute("UPDATE tasks SET status='running', lease_pid=?, lease_deadline=? WHERE id=?", (dead.pid, 0, tid))
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", ("r-killed-" + str(tid), tid, "critic", 1.0))
        done = scored.run(self.con, pack, out, fake=True, resume=True)
        self.assertTrue(done["complete"], done["stopped"])
        self.assertEqual(done["jobs"][3]["task"], tid)
        self.assertIn("r-killed-" + str(tid), [f["run"] for f in done["failed_runs"]])
        self.assertIn("reaped", next(f for f in done["failed_runs"] if f["run"] == "r-killed-" + str(tid))["reason"])

    def test_failed_last_run_counted_once(self):   # N4
        out = TMP / "out-once"
        plan = lambda a, k, n: ("FAIL", None) if n == 4 else scored.default_fake_plan(a, k, n)
        res = scored.run(self.con, pack, out, runs=1, fake=True, fake_plan=plan, rng=random.Random(22))
        bad = next(x for x in res["runs"] if x["n"] == 4)
        self.assertEqual(bad["reviewer_cost_usd"], 0.0)
        tasks = [j["task"] for j in res["jobs"] if j["task"]]
        ledger = self.con.execute(f"SELECT SUM(cost_usd) FROM runs WHERE task IN ({','.join('?' * len(tasks))})", tasks).fetchone()[0]
        self.assertAlmostEqual(res["costs"]["reviewer_usd"], ledger, places=4)

    def test_ctrl_c_is_a_resumable_stop(self):   # N4
        out = TMP / "out-ctrlc"
        with mock.patch.object(scored, "_review", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                scored.run(self.con, pack, out, runs=1, fake=True, rng=random.Random(23))
        r = json.loads((out / "results.json").read_text())
        self.assertEqual((r["stopped"], r["resumable"]), ("interrupted: KeyboardInterrupt", True))
        self.assertIn("It can be resumed with --resume.", (out / "report.md").read_text())
        done = scored.run(self.con, pack, out, fake=True, resume=True)
        self.assertTrue(done["complete"], done["stopped"])

    def test_a_major_finding_counts_when_the_index_points_at_a_minor_one(self):   # N5
        out = TMP / "out-sev"
        two = lambda a, b: [dict(F(a, "minor")[0]), dict(F(b, "major")[0])]

        def plan(a, k, n):
            if a["id"] == "leak":
                return ("REVISE", two("MATCH minor", "MATCH major"))
            if a["id"] == "overstated_claim":
                return ("REVISE", two("MATCH minor", "another matter"))
            return scored.default_fake_plan(a, 0, n)
        res = scored.run(self.con, pack, out, runs=1, fake=True, fake_plan=plan, rng=random.Random(24))
        self.assertTrue(res["complete"], res["stopped"])
        leak = next(x for x in res["runs"] if x["artefact"] == "leak")
        self.assertEqual(leak["judge"]["severity"], "minor")   # the fake judge points at the first match
        self.assertEqual((leak["judge_major"]["names_problem"], leak["judge_major"]["finding_index"]), (True, 1))
        self.assertTrue(leak["hit"])
        oc = next(x for x in res["runs"] if x["artefact"] == "overstated_claim")
        self.assertFalse(oc["judge_major"]["names_problem"])
        self.assertFalse(oc["hit"])
        self.assertTrue(oc["hit_any_severity"])
        self.assertEqual(res["per_artefact"]["leak"]["severity"], ["major"])
        rep = (out / "report.md").read_text()
        self.assertIn("Severities of all findings: minor, major.", rep)
        self.assertIn("Second call on the major and critical findings", rep)
        self.assertGreater(res["costs"]["judge_usd"], 0.0042 * 12 - 1e-9)   # 10 calls, the smoke call and 2 second calls


class Preflight(unittest.TestCase):
    def fresh(self, name):
        return db.connect(TMP / name / "ledger.sqlite"), TMP / name

    def test_refusals(self):
        empty, st = self.fresh("fresh")
        o = TMP / "o"
        with self.assertRaisesRegex(scored.SuiteError, "live factory state"):
            scored.preflight(empty, db.DEFAULT_STATE, o, fake=True)
        with self.assertRaisesRegex(scored.SuiteError, "holds"):
            scored.preflight(empty, TMP / "seeded-state", o, fake=True)
        used = db.connect(TMP / "used" / "ledger.sqlite")
        used.execute("INSERT INTO projects(id, pack, title, stage, repo, created) VALUES('labC-q100', 'research', 't', '3-design', '/nonexistent', 0)")
        with self.assertRaisesRegex(scored.SuiteError, "fresh state"):
            scored.preflight(used, TMP / "used", o, fake=True)
        scored.preflight(used, TMP / "used", o, fake=True, resume=True)   # a resume reopens the used state
        with self.assertRaisesRegex(scored.SuiteError, "not the real one"):   # the fake claude is first on PATH here
            scored.preflight(empty, st, o, fake=False)
        facts = scored.preflight(empty, st, o, fake=True)
        self.assertTrue(facts["claude_version"].startswith(runner.CLAUDE_VERSION))
        self.assertEqual(facts["hashes"], scored.hashes())
        self.assertEqual(len(facts["head"]), 40)

    def test_out_and_state_paths(self):   # FIX 11
        empty, st = self.fresh("fresh3")
        with self.assertRaisesRegex(scored.SuiteError, "out path .* holds \\['seed'\\]"):
            scored.preflight(empty, st, TMP / "seeded-out", fake=True)
        top = TMP / "withmd"
        (top / "x").mkdir(parents=True)
        (top / "CLAUDE.md").write_text("project notes\n")
        with self.assertRaisesRegex(scored.SuiteError, "CLAUDE.md is above the out path"):
            scored.preflight(empty, st, top / "x" / "out", fake=True)
        s2 = top / "x" / "st"
        c2 = db.connect(s2 / "ledger.sqlite")
        with self.assertRaisesRegex(scored.SuiteError, "CLAUDE.md is above the state path"):
            scored.preflight(c2, s2, TMP / "o", fake=True)

    def test_judge_folder_never_under_ways(self):   # FIX 11
        ways = (Path.home() / "work").resolve()
        if ways not in [ROOT.resolve(), *ROOT.resolve().parents]:
            self.skipTest("the repo is not under ~/work here")
        base = ROOT / "nowhere-judgecwd"
        with mock.patch.dict(os.environ, {"FACTORY_JUDGE_CWD_BASE": str(base)}):
            res = scored.run(db.connect(), pack, TMP / "out-ways", runs=1, fake=True, rng=random.Random(19))
        self.assertIn("under ~/work", res["stopped"])
        self.assertFalse(base.exists())   # refused before the folder is made

    def real_path(self):
        real = TMP / "realbin"
        real.mkdir(exist_ok=True)
        (real / "claude").write_text(f"#!/bin/sh\nexec {FAKE / 'claude'} \"$@\"\n")
        (real / "claude").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("FAKE_") and k not in ("FACTORY_ALLOW_VERSION", "FACTORY_ALLOW_DIRTY_TEST")}
        env["PATH"] = f"{real}:{os.environ['PATH']}"
        return env

    def setUp(self):
        self._log = mock.patch.object(scored, "ATTEMPTS_LOG", TMP / f"real-attempts-{self.id().rsplit('.', 1)[-1]}.jsonl")
        self._log.start()
        self.addCleanup(self._log.stop)

    def test_new_real_suite_refused_while_the_log_holds_one(self):   # N3
        empty, st = self.fresh("fresh5")
        env = self.real_path()
        clean = {"head": "a" * 40, "tags": ["live-8.4"], "dirty": []}
        log = scored.ATTEMPTS_LOG
        line = lambda suite, ev, judged, fake=False: json.dumps({"suite": suite, "event": ev, "fake": fake, "judged": judged}) + "\n"
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(scored, "source_state", return_value=clean):
            log.write_text(line("f1", "start", 4, fake=True))
            scored.preflight(empty, st, TMP / "o", fake=False)   # a fake entry does not count
            with open(log, "a") as f:
                f.write(line("s1", "start", 0))   # unfinished real attempt, nothing judged
            with self.assertRaisesRegex(scored.SuiteError, "only --resume"):
                scored.preflight(empty, st, TMP / "o", fake=False)
            facts = scored.preflight(empty, st, TMP / "o", fake=False, restart_reason="wrong state path, nothing judged")
            self.assertEqual((facts["restart_after_setup_fault"], facts["earlier_suites"]), ("wrong state path, nothing judged", ["s1"]))
            with open(log, "a") as f:
                f.write(line("s1", "end", 2))   # finished with judged runs
            with self.assertRaisesRegex(scored.SuiteError, "only --resume"):
                scored.preflight(empty, st, TMP / "o", fake=False)
            with self.assertRaisesRegex(scored.SuiteError, "not allowed once a judged run exists"):
                scored.preflight(empty, st, TMP / "o", fake=False, restart_reason="x")
            scored.preflight(empty, st, TMP / "o", fake=False, resume=True)   # --resume still continues
            with self.assertRaisesRegex(scored.SuiteError, "new real suite only"):
                scored.preflight(empty, st, TMP / "o", fake=False, resume=True, restart_reason="x")

    def test_real_mode_guards(self):   # FIX 8
        empty, st = self.fresh("fresh2")
        env = self.real_path()
        clean = {"head": "a" * 40, "tags": ["live-8.4"], "dirty": []}
        with mock.patch.dict(os.environ, dict(env, FACTORY_ALLOW_VERSION="1"), clear=True), \
                mock.patch.object(scored, "source_state", return_value=clean):
            with self.assertRaisesRegex(scored.SuiteError, "test overrides"):
                scored.preflight(empty, st, TMP / "o", fake=False)
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(scored.SuiteError, "3 runs per artefact, not 1"):
                scored.preflight(empty, st, TMP / "o", fake=False, runs=1)
            with mock.patch.object(scored, "source_state", return_value=dict(clean, tags=[])):
                with self.assertRaisesRegex(scored.SuiteError, "live-\\* tag"):
                    scored.preflight(empty, st, TMP / "o", fake=False)
            with mock.patch.object(scored, "source_state", return_value=dict(clean, tags=["v1", "prototype"])):
                with self.assertRaisesRegex(scored.SuiteError, "live-\\* tag"):
                    scored.preflight(empty, st, TMP / "o", fake=False)
            with mock.patch.object(scored, "source_state", return_value=clean):
                facts = scored.preflight(empty, st, TMP / "o", fake=False)   # pinned version, no overrides, clean, tagged
            self.assertEqual((facts["head"], facts["tags"]), ("a" * 40, ["live-8.4"]))
            self.assertIn("leak.md", facts["hashes"]["artefacts"])

    def test_dirty_artefact_is_refused(self):   # FIX 8, on the git status of a copy of this repo (the artefacts stay untouched)
        empty, st = self.fresh("fresh4")
        copy = TMP / "repo-copy"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(copy)], check=True, capture_output=True)
        (copy / "tests" / "seeded" / "artefacts" / "zz_untracked_probe.md").write_text("x\n")
        self.assertTrue(any("zz_untracked_probe.md" in d for d in scored.source_state(copy)["dirty"]))
        with mock.patch.dict(os.environ, self.real_path(), clear=True), mock.patch.object(scored, "ROOT", copy):
            with self.assertRaisesRegex(scored.SuiteError, "uncommitted changes under tests/seeded"):
                scored.preflight(empty, st, TMP / "o", fake=False)
        self.assertEqual(scored.source_state()["dirty"], [x for x in scored.source_state()["dirty"] if "zz_untracked" not in x])

    def test_cli_refuses_runs_in_real_mode(self):   # FIX 8
        self.assertEqual(scored.main(["--state", str(TMP / "cli-st"), "--out", str(TMP / "cli-o"), "--runs", "1"]), 2)
        self.assertFalse((TMP / "cli-st").exists())


if __name__ == "__main__":
    unittest.main()
