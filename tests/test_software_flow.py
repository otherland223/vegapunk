"""Software projects with repairs beside the step, from the charter to the release: a fake `claude`, the real guard, runner and sandbox.

Each scenario runs in its own process (tests/sw_flow_driver.py) and leaves its ledger, which the tests read.
Run: python3 -m unittest tests.test_software_flow  (needs bwrap, node and StrictDoc, no network)
"""
import json, os, shutil, signal, sqlite3, subprocess, sys, tempfile, time, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "factory-test-tmp"
BASE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("FACTORY_STATE", tempfile.mkdtemp(prefix="flow-state-"))   # before the first factory import
sys.path[:0] = [str(HERE.parent), str(HERE)]
from factory.core import owner_actions, teams  # noqa: E402
from factory.packs.software import flow, pack  # noqa: E402
import needs  # noqa: E402

P, STEPS = "labP-s01", ["Requirements", "Design", "Tests", "Build", "Verify", "Release"]
# name: (what the fake does, what the owner does)
RUNS = {
    "wrong_test": ("wrong_test,small", []),
    "offer": ("offer", []),
    "blame": ("blame,wrong_test", [["third time", "try again"]]),
    "design": ("blame,wrong_test,move", [["third time", "design again"]]),
    "aside": ("stuck", [["third time", "set the requirements aside"]]),
    "answer": ("answer", []),
    "condition": ("condition", []),
    "wishes": ("form", [["Build: 1 of 3", "amend: REQ-002 must hold MARKDOUBLE."], ["Build: 2 of 3", "amend: REQ-001 must hold MARKONE."], ["Release: 3 of 3", "amend: The server also tells its version."]]),
    "death": ("slow", [["Build: 0 of 3", "stop"]]),
    "expert": ("expert", []),
    "late": ("late", []),
    "remove": ("remove", []),
    "rules": ("rules", [["error in REQ-003", "no error"], ["whole or not", "whole numbers"]]),
    "chatty": ("chatty", []),
    "picky": ("picky", []),
    "large": ("large", []),
    "huge": ("large,huge", [["Build: 1 of 3", "amend: REQ-001 must hold MARKONE."]]),
    "cancel": ("plain", [["1-design", "cancel: review_unprimed"]] * 3 + [["did not succeed", "try again"]] * 2),
    "money": ("money", [["money limit", "go on"]] * 3),
    "switch": ("old", []),
    "style": ("style", []),
    "newreq": ("newreq", [["Build: 1 of 3", "amend: MARKNEW: The library also adds large numbers."]]),
}


def drive(d, mode, owner=()):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_"))}
    env.update(FACTORY_STATE=str(d / "state"), FACTORY_PACK="software", FACTORY_DISK_FLOOR="0", FACTORY_QUIET_WAIT_S="0", FLOW_OWNER=json.dumps(list(owner)),
               PATH=f"{HERE / 'fake_claude_parts'}:{env['PATH']}")
    return subprocess.Popen([sys.executable, "-W", "ignore", str(HERE / "sw_flow_driver.py"), str(d), mode], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)


def ledger(d):
    con = sqlite3.connect(d / "state" / "ledger.sqlite")
    con.row_factory = sqlite3.Row
    return con


def scenario(tmp, name):
    mode, owner = RUNS[name]
    d = tmp / name
    d.mkdir()
    p = drive(d, mode, owner)
    out, err = p.communicate(timeout=900)
    if name == "death":   # everything is killed while a programmer works, and started again
        p = drive(d, "slow")
        for _ in range(600):
            time.sleep(0.2)
            if ledger(d).execute("SELECT 1 FROM runs u JOIN tasks t ON t.id=u.task WHERE t.type='implement' AND t.status='running'").fetchone():
                break
        time.sleep(1)
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        p = drive(d, "plain")
        out, err = p.communicate(timeout=900)
    return {"dir": d, "rc": p.returncode, "err": err, "lines": json.loads(out.strip().splitlines()[-1]) if p.returncode == 0 else []}


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if why := needs.overlay() or needs.strictdoc():
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="factory-flow-", dir=BASE))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        with ThreadPoolExecutor(4) as pool:
            cls.runs = dict(zip(RUNS, pool.map(lambda n: scenario(cls.tmp, n), RUNS)))
        for r in cls.runs.values():
            r["con"] = ledger(r["dir"]) if (r["dir"] / "state" / "ledger.sqlite").exists() else None

    def rows(self, name, kind):
        return [dict(json.loads(r["body"]), id=r["id"]) for r in self.runs[name]["con"].execute("SELECT id, body FROM records WHERE project=? AND kind=? ORDER BY id", (P, kind))]

    def jobs(self, name, kind):
        return [j for j in self.rows(name, "job_end") if j["kind"] == kind]

    def prompts(self, name, task, since=0):
        """The contexts of the runs of this kind of task."""
        out = []
        for r in self.runs[name]["con"].execute("SELECT u.id, t.input FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.type=? ORDER BY t.id", (P, task)):
            if json.loads(r["input"]).get("job", 0) >= since:
                text = next((self.runs[name]["dir"] / "state" / "runs" / r["id"]).glob("prompt*")).read_text()
                out.append(json.loads(text.rsplit("```json", 1)[1].split("```", 1)[0]))
        return out

    def product(self, name, path):
        return (self.runs[name]["dir"] / "state" / "projects" / P / path).read_text()

    def test_every_project_ends_with_a_release_and_no_step_goes_back(self):
        """Also with a dead worker, a new start of everything and repairs in every step.

        @relation(SF-LAB-010, SF-LAB-011, scope=function)"""
        for name, r in self.runs.items():
            with self.subTest(name):
                self.assertEqual(r["rc"], 0, r["err"][-3000:])
                self.assertEqual(r["con"].execute("SELECT stage FROM projects WHERE id=?", (P,)).fetchone()[0], "reported", r["lines"][-3:])
                steps = [STEPS.index(x.split(":")[0]) for x in r["lines"]]
                back = [i for i in range(1, len(steps)) if steps[i] < steps[i - 1]]
                self.assertEqual(len(back), name == "design", r["lines"])   # only the owner's choice goes back
                self.assertEqual(r["con"].execute("SELECT COUNT(*) FROM tasks WHERE status IN ('hold','quarantine','running')").fetchone()[0], 0)
                self.assertNotIn("does not know how to go on", json.dumps(self.rows(name, "interaction_point")))

    def test_a_wrong_test_during_package_two(self):
        """The programmer reports it, the judges confirm it, the test is repaired while the project stays in Build.

        @relation(SF-LAB-011, SF-BLD-019, scope=function)"""
        lines = self.runs["wrong_test"]["lines"]
        self.assertIn("Build: 1 of 3 packages finished, 2 wait. 1 repair: the test tests/double.test.ts, with the tests author.", lines)
        self.assertEqual([j["parts"] for j in self.jobs("wrong_test", "author")], [["test:tests/double.test.ts"]])
        self.assertEqual(len(self.jobs("wrong_test", "whole")), 1)
        self.assertNotIn("versions", self.rows("wrong_test", "green_check")[0])   # they have a record of their own
        writers = {b["answered_by"] for b in self.rows("wrong_test", "interaction_point") if b["action"] == "report"}
        self.assertEqual(writers, {"judge:panel"})   # neither the finder nor the maker
        checks = self.rows("wrong_test", "package_check")
        self.assertIn("TST-0002", checks[1]["packages"]["WP-02"])   # its own test failed. Those of WP-03 do not count before it exists
        self.assertEqual([c["all_pass"] for c in checks], [True, False, True, True])
        con, job = self.runs["wrong_test"]["con"], self.jobs("wrong_test", "author")[0]["job"]
        task = next(t for t in con.execute("SELECT * FROM tasks WHERE type='red_check' ORDER BY id") if json.loads(t["input"])["job"] == job)
        ctx = flow.runner_context(con, dict(con.execute("SELECT * FROM projects WHERE id=?", (P,)).fetchone()), dict(task), {"deferred_ok": []})
        self.assertEqual(ctx["own_tests"], ["tests/double.test.ts", "tests/probe.mjs"])   # with its helper: so the check knows whose errors count
        self.assertRegex(ctx["job_start"]["commit"], "^[0-9a-f]{40}$")

    def test_the_formatter_works_before_the_check(self):
        """What it repairs is in the product. What it cannot repair goes back to the programmer, and only the files of a job change.

        @relation(SF-BLD-020, scope=function)"""
        for f in ("src/lib/add.ts", "src/two/double.ts", "src/app/server.ts", "tests/add.test.ts", "tests/double.test.ts", "tests/server.test.ts"):
            self.assertNotRegex(self.product("style", f), r" \n", f)
        self.assertEqual(sorted(self.rows("style", "red_check")[0]["tidied"]), ["tests/add.test.ts", "tests/double.test.ts", "tests/server.test.ts"])
        first, last = (next(v for v in rows if v["kind"] == kind)["tests"]["TST-0001"]["version"] for kind in ("red_check", "green_check") for rows in [self.rows("style", "versions")])
        self.assertEqual(first, last)   # recorded as it was committed, not as the author left it
        checks = self.rows("style", "package_check")
        self.assertEqual([c.get("tidied") for c in checks], [["src/lib/add.ts"], ["src/two/double.ts"], ["src/two/double.ts"], ["src/app/server.ts"]])
        self.assertEqual([c["all_pass"] for c in checks], [True, False, True, True])
        self.assertIn("src/two/double.ts: unformatted", checks[1]["packages"]["WP-02"])

    def test_an_offer_changes_and_one_user_fails(self):
        """@relation(SF-LAB-011, scope=function)"""
        self.assertEqual([j["parts"] for j in self.jobs("offer", "author")], [["offer:WP-01"]])
        doubt = next(j for j in self.jobs("offer", "check") if j["group"] == "package")
        self.assertEqual(doubt["outcome"], "failed")
        after = [j["parts"] for j in self.jobs("offer", "work") if j["id"] > doubt["id"]]
        self.assertEqual(after, [["WP-01"]])   # the two others only ran their tests again
        looked = next(j for j in self.jobs("offer", "check") if j["group"] == "test" and j["id"] > self.jobs("offer", "author")[0]["id"])
        seen = self.prompts("offer", "review_primed", since=looked["job"])[0]["changed_since_the_last_review"]["parts"]
        self.assertEqual({p["part"] for p in seen}, set(looked["parts"]))   # the tests themselves are as before: the reviewer sees what changed below them
        self.assertEqual({p["difference"] for p in seen}, {""})
        below = [p["difference_of_what_it_depends_on"] for p in seen]
        self.assertIn("+The result is never below 0.", below[0])
        self.assertEqual(set(below[1:]), {f"the same text as at {seen[0]['part']}"})   # each text stands in the prompt once
        self.assertIn("Math.max(0", self.product("offer", "src/lib/add.ts"))
        self.assertIn("add(-3, 1), 0", self.product("offer", "tests/add.test.ts"))

    def test_the_review_of_the_whole_finds_an_error_and_its_repair_needs_one_more_part(self):
        """@relation(SF-LAB-011, scope=function)"""
        self.assertEqual([(j["parts"], j["outcome"]) for j in self.jobs("late", "author")],
                         [(["WP-02"], "more"), (["test:tests/double.test.ts"], "passed"), (["WP-02"], "passed")])
        asked, = [b for b in self.rows("late", "interaction_point") if b["action"] == "report"]   # the error itself was confirmed already
        self.assertEqual((asked["answer"], asked["answered_by"]), (flow.ALLOW, "judge:panel"))
        self.assertEqual([j["outcome"] for j in self.jobs("late", "whole")], ["failed", "passed"])

    def test_judges_decide_about_requirements(self):
        """Three reports of one run are one panel. Two are errors and become one repair, the third is a question to the owner, and the work goes on.

        @relation(SF-LAB-012, scope=function)"""
        asked = [b for b in self.rows("rules", "interaction_point") if b["action"] == "report"]
        self.assertEqual([(b.get("answered_by"), b.get("owner_only", False)) for b in asked], [("judge:panel", False), (None, True)], [b["short"] for b in asked])
        self.assertEqual(len(asked[0]["reports"]), 3)
        self.assertEqual([(j["parts"], j["outcome"]) for kind in ("author", "review") for j in self.jobs("rules", kind)], [(["REQ-001", "REQ-002"], "passed")] * 2)
        text = self.product("rules", "docs/sdoc/requirements.sdoc")
        self.assertEqual(("MARKRULE" in text, "MARKSCOPE" in text), (True, False))
        clash, = [b for b in self.rows("rules", "interaction_point") if b["action"] == "hip"]   # importance 3 and judge level 2: it is the owner's
        self.assertEqual((clash.get("answered_by"), clash["answer"]), (None, "whole numbers"))
        self.assertEqual(self.runs["rules"]["con"].execute("SELECT COUNT(*) FROM tasks WHERE type='hip_adjudicator'").fetchone()[0], 1)

    def test_open_questions_and_findings_from_before_are_not_lost(self):
        """@relation(SF-LAB-012, SF-REV-006, scope=function)"""
        first, second = [b for b in self.rows("switch", "interaction_point") if b["action"] == "report"]
        self.assertEqual((first["answer"], second["answered_by"]), ("settled: the judges decide this now", "judge:panel"))
        self.assertIn("MARKOLD", self.product("switch", "docs/sdoc/requirements.sdoc"))
        self.assertIn("OLDSMALL", json.dumps([c.get("carried_conditions") for c in self.prompts("switch", "requirements")]))
        self.assertEqual(len([c for c in self.rows("switch", "carried") if "OLDSMALL" in json.dumps(c)]), 1)

    def advanced(self, name):
        """When each stage was entered."""
        return {json.loads(e["body"])["to"]: e["created"] for e in self.runs[name]["con"].execute("SELECT body, created FROM events WHERE project=? AND kind='advanced'", (P,))}

    def test_something_small_never_fails_a_gate(self):
        """Every review finds something small in its own part and in another one: no repair, no judge, and the project is released.

        @relation(SF-LAB-013, scope=function)"""
        self.assertIn("reported", self.advanced("chatty"))
        self.assertEqual((self.rows("chatty", "report"), self.jobs("chatty", "author"), self.jobs("chatty", "review"), self.rows("chatty", "interaction_point")), ([], [], [], []))
        notes = json.dumps(self.prompts("chatty", "design")[0]["carried_conditions"])
        self.assertIn("CHATTER", notes)
        self.assertIn("CHATREPORT", notes)

    def test_repairs_that_judges_cause_have_a_limit_in_each_stage(self):
        """Reviewers who always find one more error, and judges who always agree: after three repairs the next report waits, and is not lost.

        @relation(SF-LAB-013, scope=function)"""
        at, con = self.advanced("picky"), self.runs["picky"]["con"]
        when = {r["id"]: r["created"] for r in con.execute("SELECT id, created FROM records WHERE project=?", (P,))}
        repairs = [when[j["id"]] for j in self.jobs("picky", "review")]
        self.assertEqual([t < at["2-tests"] for t in repairs], [True, True, True, False])   # the first report came with the review that opened Design
        self.assertIn("MARKP4", self.product("picky", "docs/sdoc/requirements.sdoc"))
        self.assertIn("reported", at)

    def test_too_large_requirements_are_cut_before_their_review(self):
        """@relation(SF-LAB-014, scope=function)"""
        first, second = self.rows("large", "req_check")
        self.assertEqual((first["size"]["too_large"], second["size"]["too_large"], second["all_pass"]), (True, False, True))
        self.assertEqual([(j["kind"], j["outcome"], "cut" in j) for j in self.rows("large", "job_end") if j["group"] == "requirement"], [("work", "passed", False), ("work", "passed", True), ("check", "passed", False)])
        review = self.prompts("large", "review_unprimed")[0]
        self.assertEqual((review["the_cut"]["removed"], len(review["the_cut"]["before"])), (["REQ-004"], 4))
        self.assertIn("MARKTABLE", json.dumps(self.prompts("large", "design")[0]["carried_conditions"]))
        self.assertNotIn("REQ-004", self.product("large", "docs/sdoc/requirements.sdoc"))
        self.assertEqual([r for r in self.rows("wrong_test", "fact") if r["type"] == "cut"], [])   # a small set is not cut
        self.assertIn("reported", self.advanced("large"))

    def test_reviewers_judge_what_is_still_too_large_after_the_cut(self):
        """@relation(SF-LAB-014, scope=function)"""
        self.assertEqual(len([r for r in self.rows("huge", "fact") if r["type"] == "cut"]), 1)
        self.assertGreater(len([j for j in self.rows("huge", "job_end") if j["reviewed"] and j["group"] == "requirement"]), 1)
        for who in ("review_primed", "review_unprimed", "adjudicator"):
            size = self.prompts("huge", who)[0]["still_too_large"]["size"]
            self.assertGreater(size["words"], size["words_allowed"])
            self.assertFalse(any("still_too_large" in c for c in self.prompts("huge", who)[1:]))   # judged once
            self.assertNotIn("still_too_large", self.prompts("large", who)[0])
        self.assertIn("reported", self.advanced("huge"))

    def test_a_cancelled_task_never_leaves_the_project_without_a_question(self):
        """@relation(SF-LAB-010, scope=function)"""
        lost = [j for j in self.jobs("cancel", "check") if j["outcome"] == "lost"]
        self.assertEqual([j["why"] for j in lost], ["the task review_unprimed was cancelled"] * 3)
        self.assertNotIn("silent", [q["action"] for q in self.rows("cancel", "interaction_point")])   # the owner is asked about the work, not about an error of the program
        self.assertIn("reported", self.advanced("cancel"))

    def test_a_task_of_a_closed_job_does_not_start_again(self):
        """Its result has no place in the state: written once, no replay would work again and the project would stand still.

        @relation(SF-LAB-010, scope=function)"""
        con = sqlite3.connect(":memory:", isolation_level=None)
        self.runs["cancel"]["con"].backup(con)
        con.row_factory = sqlite3.Row
        con.execute("UPDATE projects SET status='active' WHERE id=?", (P,))   # an ended project refuses it for another reason
        gone = con.execute("SELECT * FROM tasks WHERE project=? AND type='review_unprimed' AND status='cancelled' ORDER BY id", (P,)).fetchone()
        for status in ("cancelled", "failed"):
            con.execute("UPDATE tasks SET status=? WHERE id=?", (status, gone["id"]))
            no = owner_actions.task(con, gone["id"], "requeue", "again", "owner:cli", "test")
            self.assertEqual((no["status"], "is over" in no["why"]), ("refused", True))
        before = flow.now(con, P)
        flow.ingest(con, flow.project(con, P), gone, None, {"verdict": "INCOMPLETE", "findings": [], "not_verified": ["x"]})   # one that ran already when its job ended
        self.assertEqual(flow.now(con, P), before)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM events WHERE kind='late_result'").fetchone()[0], 1)

    def test_the_reviewer_of_a_package_gets_its_newest_check(self):
        """@relation(SF-REV-007, scope=function)"""
        seen = 0
        for name in [n for n, r in self.runs.items() if r["con"]]:
            checks = self.rows(name, "package_check")
            groups = {j["id"]: j["group"] for j in self.rows(name, "job")}
            for ctx in [c for c in self.prompts(name, "review_primed") if "your_job" in c]:
                parts, check, group = ctx["your_job"]["parts"], ctx.get("check"), groups[ctx["input"]["job"]]
                if group != "package":
                    self.assertFalse({"about", "note"} & set(check or {}), (name, group))
                    continue
                end = next((j["id"] for j in self.rows(name, "job_end") if j["job"] == ctx["input"]["job"]), 10 ** 9)
                newest = [c for c in checks if c["id"] < end and set(c["packages"]) & set(parts)][-1:]
                self.assertEqual(check.get("id"), newest[0]["id"] if newest else None, (name, parts))
                seen += 1
        self.assertGreater(seen, 0)

    def test_the_blind_reviewer_gets_every_part_that_it_judges(self):
        """A part that a reviewer cannot open makes the review incomplete, and each new round ends the same way.

        @relation(SF-REV-001, scope=function)"""
        seen = 0
        for name in RUNS:
            for c in self.prompts(name, "review_unprimed"):
                offers = [p.split(":")[1] for p in (c.get("your_job") or {}).get("parts", []) if p.startswith("offer:")]
                for wp in offers:
                    self.assertIn(f"docs/offers/{wp}.md", c["files_under_review"], name)
                if "check plan" in (c.get("your_job") or {}).get("parts", []):
                    self.assertTrue(c["check_plan"], name)
                seen += len(offers)
        self.assertGreater(seen, 0)

    def test_the_gates_that_ran_are_the_gates_of_the_definition(self):
        """In a whole project every condition named in team.toml was met before the next stage was entered, by the workers it names.

        @relation(SF-LAB-015, scope=function)"""
        team = teams.load(Path(pack.__file__).parent)
        at, con = self.advanced("large"), self.runs["large"]["con"]
        ends = [*[s["id"] for s in team["steps"][1:]], "reported"]
        for s, after in zip(team["steps"], ends):
            ran = {r[0] for r in con.execute("SELECT type FROM tasks WHERE project=? AND stage=? AND status='done' AND created<=?", (P, s["id"], at[after]))}
            for g in s["gate"]:
                want = {g["run"]} if g["kind"] == "program" else {*g["agents"], *([g["decides"]] if "decides" in g else [])}
                if want != {"too_large"} and not g["passes"].startswith("only for the repair"):
                    self.assertLessEqual(want, ran, (s["id"], g))

    def test_a_removed_test_needs_a_review(self):
        """Its author removes the wrong test. The reviewer sees that less is verified, and it comes back corrected.

        @relation(SF-LAB-011, scope=function)"""
        self.assertEqual([(j["parts"], j["outcome"]) for j in self.jobs("remove", "review")], [(["test:tests/more.test.ts"], "failed"), (["test:tests/more.test.ts"], "passed")])
        self.assertIn("double(3), 6", self.product("remove", "tests/more.test.ts"))

    def test_a_new_design_moves_a_file_to_another_package(self):
        """@relation(SF-LAB-011, scope=function)"""
        self.assertEqual({j["outcome"] for j in self.jobs("design", "work") if j["group"] == "offer"}, {"passed"})
        scope = {w["id"]: w["scope"] for w in self.rows("design", "design")[-1]["work_packages"]}
        self.assertIn("src/lib/more.ts", scope["WP-02"])

    def test_blame_goes_to_the_owner_before_the_third_repair(self):
        """@relation(SF-LAB-011, scope=function)"""
        asked = [b for b in self.rows("blame", "interaction_point") if b["action"] == "limit" and "third time" in b["short"]]
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0]["owner_only"])
        self.assertEqual(asked[0]["options"], [flow.LABELS[c] for c in ("again", "design", "aside", "stop")])
        self.assertEqual(len(self.jobs("blame", "author")), 3)
        self.assertEqual([j["outcome"] for j in self.jobs("blame", "work") if j["parts"] == ["WP-02"]], ["failed"] * 3 + ["passed"])   # not his errors, so nobody is asked about WP-02

    def test_what_is_set_aside_is_named_in_the_release(self):
        """@relation(SF-LAB-011, scope=function)"""
        self.assertIn("REQ-004", self.product("aside", "README.md"))
        self.assertEqual([r["req"] for r in self.rows("aside", "set_aside")[-1]["reqs"]], ["REQ-004"])

    def test_the_judges_answer_differently(self):
        """The work went on with port 7690, the answer is port 8080: the change arrives before the release.

        @relation(SF-LAB-011, scope=function)"""
        self.assertIn("port 8080", self.product("answer", "docs/sdoc/requirements.sdoc"))
        first = next(j for j in self.jobs("answer", "work") if j["group"] == "offer")
        wish = next(j for j in self.jobs("answer", "work") if j["parts"][0].startswith("wish"))
        self.assertLess(wish["id"], first["id"])   # Design has waited for it

    def test_a_condition_of_the_judges_is_work(self):
        """The answer equals the assumption, and its condition names REQ-003.

        @relation(SF-HIP-011, scope=function)"""
        self.assertEqual(self.jobs("condition", "author"), [])
        self.assertIn("MARKPORT", json.dumps(self.prompts("condition", "design")[-1]["carried_conditions"] if self.prompts("condition", "design") else ""))

    def test_an_author_returns_only_what_it_changed(self):
        """@relation(SF-TRC-006, scope=function)"""
        drafts = [json.loads(r[0]) for r in self.runs["answer"]["con"].execute("SELECT body FROM records WHERE project=? AND kind='requirements' ORDER BY id", (P,))]
        self.assertEqual([r["id"] for r in drafts[-1]["requirements"]], ["REQ-001", "REQ-002", "REQ-003"])
        self.assertIn("port 8080", drafts[-1]["requirements"][2]["statement"])

    def test_a_requirement_that_comes_after_the_design(self):
        """Its package and its check are added by a designer who returns only these. A second try keeps what the first one returned.

        @relation(SF-TRC-006, SF-LAB-011, scope=function)"""
        since = next(j for j in self.jobs("newreq", "work") if j["group"] == "offer" and "offer for REQ-004" in j["parts"])
        self.assertEqual(since["parts"], ["offer for REQ-004", "check plan"])
        tries = [j["outcome"] for j in self.jobs("newreq", "work") if j["parts"] == since["parts"]]
        self.assertEqual(tries, ["failed", "passed"], since["why"])
        self.assertIn("overlap", since["why"])
        self.assertNotIn("does not name", json.dumps(self.rows("newreq", "job_end")))   # the new requirement itself was no change of the plan
        design = self.rows("newreq", "design")[-1]
        self.assertEqual({w["id"]: w["reqs"] for w in design["work_packages"]}, {"WP-01": ["REQ-001", "REQ-004"], "WP-02": ["REQ-002"], "WP-03": ["REQ-003"]})
        self.assertEqual([x["req"] for x in design["verification_plan"]], ["REQ-001", "REQ-002", "REQ-003", "REQ-004"])
        seen = [c for c in self.prompts("newreq", "design") if "offer for REQ-004" in c["your_job"]["parts"]]
        self.assertIn("check plan", seen[0]["you_may_change"]["parts"])
        self.assertIn("package.json", seen[0]["you_may_change"]["files"])
        self.assertIn("REQ-004", json.dumps(seen[1]["accepted_entries"]))   # the second try sees the entries of the first

    def test_small_findings_reach_the_next_author(self):
        """@relation(SF-REV-006, scope=function)"""
        self.assertIn("SMALLWORD", json.dumps(self.rows("wrong_test", "carried")))
        self.assertIn("SMALLWORD", json.dumps(self.prompts("wrong_test", "design")[0]["carried_conditions"]))
        self.assertIn("SMALLWORD", json.dumps(self.prompts("wrong_test", "review_primed", since=self.jobs("wrong_test", "work")[1]["job"])[0]["carried_conditions"]))

    def test_the_first_review_is_a_full_one(self):
        """The first document failed in the check of the program. The reviewers then see all of it, and later only the difference.

        @relation(SF-REV-007, scope=function)"""
        works = self.jobs("wishes", "work")
        self.assertEqual([j["outcome"] for j in works[:2]], ["failed", "passed"])
        reviews = self.prompts("wishes", "review_primed")
        self.assertIn("first_review", reviews[0])
        self.assertNotIn("changed_since_the_last_review", reviews[0])
        repair = next(j for j in self.jobs("wishes", "review"))
        later = self.prompts("wishes", "review_primed", since=repair["job"])[0]
        self.assertIn("MARKDOUBLE", later["changed_since_the_last_review"]["parts"][0]["difference"])
        self.assertNotIn("first_review", later)

    def test_wishes_of_the_owner(self):
        """Two during Build and one while the release is written: that release does not count.

        @relation(SF-LAB-011, scope=function)"""
        text = self.product("wishes", "docs/sdoc/requirements.sdoc")
        self.assertTrue("MARKDOUBLE" in text and "MARKONE" in text)
        self.assertEqual([j["parts"] for j in self.jobs("wishes", "author")], [["REQ-002"], ["REQ-001"]])
        self.assertEqual(len(self.jobs("wishes", "release")), 2)

    def test_a_dead_worker_is_a_failed_round(self):
        """@relation(SF-LAB-011, scope=function)"""
        self.assertEqual([(j["parts"], j["outcome"]) for j in self.jobs("death", "work") if j["group"] == "package"],
                         [(["WP-01"], "lost"), (["WP-01"], "passed"), (["WP-02"], "passed"), (["WP-03"], "passed")])

    def test_the_cards_of_an_expert_become_work(self):
        """The talk holds the end of Design, so no test is written before it. Then the authors get the card.

        @relation(SF-INT-004, scope=function)"""
        self.assertRegex(self.runs["expert"]["err"], r"talk: 2-tests .*6 need work. It waits: the interview about numbers is not over")
        wish = next(j for j in self.jobs("expert", "work") if j["parts"][0].startswith("wish"))
        self.assertLess(wish["id"], next(j for j in self.jobs("expert", "work") if j["group"] == "test")["id"])

    def test_at_the_money_limit_everything_stops_and_the_owner_is_asked(self):
        """@relation(SF-LAB-011, scope=function)"""
        asked = [b for b in self.rows("money", "interaction_point") if b["action"] == "limit"]
        self.assertTrue(asked and all("money limit" in b["short"] and b["stops_work"] and b["options"] == ["go on", "stop the project"] for b in asked), asked)
        self.assertEqual(self.rows("money", "money_limit")[-1]["usd"], 0.15 * 2 ** len(asked))

    def test_the_owner_switches_a_project(self):
        """Its amendment waits in the queue. It is refused in Design, for an agent, and a second time.

        @relation(SF-LAB-010, scope=function)"""
        said = [x[8:] for x in self.runs["switch"]["err"].splitlines() if x.startswith("switch: ")]
        self.assertEqual([x.split(":")[0] for x in said], ["refused", "refused", "applied", "refused"], said)
        text = self.product("switch", "docs/sdoc/requirements.sdoc")
        self.assertTrue("MARKDOUBLE" in text and "MARKONE" in text)   # from the queue, and from the question about more rounds
        self.assertEqual({b["answer"] for b in self.rows("switch", "interaction_point") if b["action"] in ("trace_infra", "incomplete_review", "round_limit")}, {"settled: the project works with repairs now"})
        first = self.jobs("switch", "check")[0]
        self.assertEqual(first["parts"], ["REQ-001", "REQ-002", "REQ-003"])   # one full review after the change

    def test_a_circle_of_packages(self):
        """@relation(SF-BLD-019, scope=function)"""
        self.assertEqual(pack.circle({"A": ["B"], "B": ["C"], "C": ["A"]}), ["A", "B", "C", "A"])
        self.assertIsNone(pack.circle({"A": ["B", "C"], "B": ["C"], "C": []}))


if __name__ == "__main__":
    unittest.main()
