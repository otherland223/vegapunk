"""Definition of done item 1 (BUILD-PLAN-v2.1, PHASE8-PLAN P1): the full lifecycle with the fake `claude`.

- One exploratory project goes from a card in a lab to stage 9 and "reported" with no owner input: the lab's
  synthesizer, critic and lab head make and approve the card, the factory spawns the project, and the runner
  drives stages 0 to 9 itself (stage 2 fetches from a local fake Dataverse, stage 5 runs in the sandbox).
- One confirmatory project stops at each owner checkpoint of its stage table (0, 3 and 10): the gate stays
  closed until the owner signs (test key), and no other stage needs the owner.
- A relabelled confirmatory card neither spawns nor advances.
Definition of done item 2: every role of the role table (BUILD-PLAN-v2.1, "Role table") has a task type with schema,
tools, write scope and checks, and a fake run of that task type that passes (test_role_table).
The fake `claude` calls the real guard on every tool call. Everything reuses the fixtures of the phase tests.
Run: python3 -m unittest tests.test_lifecycle  (from the repo root)
"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-life-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
import inspect  # noqa: E402
from factory.core import gates, lifecycle, meta, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests import owner_testkit as kit  # noqa: E402
from tests.test_phase2 import spec as ds_spec, units as ds_units  # noqa: E402  (also starts the local fake hosts)
from tests.test_phase3 import FULL, make_split  # noqa: E402
from tests.test_phase6 import Base, LATER, STAGE3, store_fixture, project_data  # noqa: E402

pack.ANALYSIS_LOCK = EMPTY_LOCK
EXPLORATORY = {**FULL, "novelty": "novelty_ok", "data_plan": "data_plan_ok", "data_units": "data_units_ok", "memorisation": "memo_ok",
               "write_report": "report_ok", "panel_primed": "critic_ok", "panel_unprimed": "critic_ok", "adjudicator": "critic_ok",
               "synthesize_line": "line_ok", "lab_head": "head_continue"}
OWNER_WRITERS = ("owner", "test")   # the writers an owner action carries in these tests
# The role table of BUILD-PLAN-v2.1 ("Role table (role, phase)"): role -> the task types that carry it.
ROLE_TABLE = {"lab head": ["lab_head"], "critic": ["critic", "critic_rederive"], "reviewer (proposals only)": ["meta_audit"],
              "data engineer": ["data_plan", "data_units"], "explorer": ["explore_scan"], "analyst": ["analysis_plan", "analysis_script"],
              "interpreter": ["interpret"], "convergence": ["converge"], "synthesis": ["synthesize_line"], "documenter": ["write_report"]}


class FullLifecycle(Base):
    explored = None   # the exploratory project, driven once for both tests

    def tearDown(self):   # the scenario settings must not steer the modules that run after this one
        for k in [k for k in os.environ if k.startswith("FAKE_")]:
            os.environ.pop(k)

    def explored_project(self):
        if FullLifecycle.explored is None:
            FullLifecycle.explored = self.exploratory()
        return FullLifecycle.explored

    def lab(self, lid):
        cli.cmd_project(self.con, lid, lid, lid.split("-")[0], "0-question", "exploratory", "lab charter")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id=?", (lid,))

    def advanced(self, pid):
        return [json.loads(e["body"])["to"] for e in self.con.execute("SELECT body FROM events WHERE project=? AND kind='advanced' ORDER BY id", (pid,))]

    def owner_inputs(self, pid):
        """Every trace an owner input leaves: verdicts, answered points, decisions by an owner writer, owner action events."""
        c = self.con
        n = c.execute("SELECT COUNT(*) FROM owner_verdicts WHERE project=?", (pid,)).fetchone()[0]
        n += sum(1 for d in c.execute("SELECT writer FROM decisions WHERE project=?", (pid,))
                 if str(d["writer"] or "").startswith(OWNER_WRITERS))
        n += c.execute("SELECT COUNT(*) FROM events WHERE project=? AND kind IN ('answer_applied', 'owner_action', 'owner_signed')", (pid,)).fetchone()[0]
        return n

    def drive(self, pid, until, n=60):
        for _ in range(n):
            if self.proj(pid)["stage"] == until or self.proj(pid)["status"] == until:
                return
            if not runner.work(self.con, pack, 1, pid):
                lifecycle.tick(self.con, pack)

    def exploratory(self):
        """A card in the lab, approved by the lab head, spawned and driven to "reported" by the factory alone."""
        c = self.con
        self.lab("lfE-life")
        for ttype, sc in (("synthesize", "synth_ok"), ("critic", "critic_ok"), ("lab_head", "head_approve")):
            r = self.one("lfE-life", ttype, tasks={ttype: sc})
            self.assertEqual(r["outcome"], "passed", r["reason"])
        os.environ["FAKE_DATASET"] = json.dumps(ds_spec(ds_id="toy", record="doi:10.0/TOY-life"))
        os.environ["FAKE_UNITS"] = json.dumps(ds_units("toy"))
        os.environ["FAKE_READ"] = "data/docs/toy/README.txt"
        os.environ["FAKE_TASKS"] = json.dumps(EXPLORATORY)
        lifecycle.tick(c, pack)
        pid = "lfE-t01"
        p = self.proj(pid)
        self.assertIsNotNone(p, "the approved exploratory card did not spawn")
        self.assertEqual((p["mode"], p["stage"]), ("exploratory", "0-question"))
        self.drive(pid, "reported")
        p = self.proj(pid)
        bad = [(r["type"], r["stage"], r["outcome"], r["reason"]) for r in self.runs(pid) if r["outcome"] != "passed"]
        self.assertEqual((p["stage"], p["status"]), ("reported", "reported"), bad or self.gate(pid))
        self.assertEqual(self.advanced(pid), list(pack.stages("exploratory"))[1:] + ["reported"])
        self.assertEqual(self.owner_inputs(pid), 0)   # no owner input from card to report
        types = {r["type"] for r in self.runs(pid) if r["outcome"] == "passed"}
        for t in ("critic", "novelty", "data_plan", "fetch", "data_units", "split", "analysis_plan", "analysis_script", "run_script",
                  "critic_rederive", "run_rederive", "interpret", "write_report", "build_report", "panel_primed", "panel_unprimed", "adjudicator"):
            self.assertIn(t, types)
        self.assertTrue((Path(p["repo"]) / "report/report.md").is_file())
        return pid

    def confirmatory(self):
        """A confirmatory project: the gate holds at stages 0, 3 and 10 until the owner signs, and only there."""
        c = self.con
        self.lab("lfC-life")
        record = "doi:10.7910/DVN/LIFE01"
        key = store_fixture(c, "dataverse", record)
        c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", ("lfC-life", "synthesize", "0-question", "{}", "done", 0))
        tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES(?,?,?,?,?,?)", ("synth-life", tid, "synthesizer", 0, "passed", 1))
        card = {"id": "T01", "question": "Does choice differ from one half?", "source": "s", "charter_fit": "c", "novelty": "n",
                "data": f"Dataverse {record}", "power": "p", "cost": "c", "unblocks": "u", "tier": 1, "mode": "confirmatory", "new_human_data": False}
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  ("lfC-life", "card", "0-question", json.dumps(card), "synth-life", "runner", time.time()))
        c.execute("BEGIN IMMEDIATE")
        pid = lifecycle.spawn(c, pack, self.proj("lfC-life"), "T01", "confirmatory", "the owner's pick", writer="test")
        c.execute("COMMIT")
        owner_stages = [s for s, d in pack.stages("confirmatory").items() if d.get("owner")]
        self.assertEqual(owner_stages, ["0-question", "3-design", "10-release"])
        signs = {"0-question": "T01", "3-design": "prereg", "10-release": "release"}
        held = []

        def checkpoint(stage):
            """The factory stops here: every other need is met, the gate waits for the owner, advance does not move."""
            g = self.gate(pid)
            self.assertFalse(g["ok"])
            self.assertTrue(g["missing"] and all("owner" in m or "sign" in m for m in g["missing"]), g["missing"])
            self.assertFalse(gates.advance(c, pack, pid)["ok"])
            lifecycle.tick(c, pack)
            self.assertEqual(self.proj(pid)["stage"], stage)
            held.append(stage)
            kit.sign(c, pack, pid, stage, signs[stage], "approve", "ots: test-timestamp-ref" if stage == "10-release" else "")

        for stage in pack.stages("confirmatory"):
            self.assertEqual(self.proj(pid)["stage"], stage)
            if stage == "2-data":   # the data fixture replaces the Phase 2 runs, as in test_phase6 (no Phase 6 change there)
                c.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='queued'", (pid,))
                project_data(c, pid, key)
                self.one(pid, "critic", tasks=LATER)
            else:
                os.environ["FAKE_CARD"] = "T01"
                self.work(pid, n=20, tasks={**LATER, **STAGE3} if stage == "3-design" else LATER)
            if stage in owner_stages:
                checkpoint(stage)
            nxt = pack.stages("confirmatory")[stage]["next"]
            g = gates.advance(c, pack, pid)
            self.assertTrue(g["ok"], (stage, g, [(r["type"], r["outcome"], r["reason"]) for r in self.runs(pid)[-4:]]))
            self.assertEqual(self.proj(pid)["stage"], nxt)
        self.assertEqual(held, owner_stages)
        self.assertEqual([r["stage"] for r in c.execute("SELECT stage FROM owner_verdicts WHERE project=? ORDER BY id", (pid,))], owner_stages)
        self.assertEqual(self.proj(pid)["status"], "released")
        return pid

    def relabelled(self):
        """A card the synthesizer wrote as confirmatory and someone relabelled by hand: no spawn, and no advance."""
        c = self.con
        self.lab("lfR-life")
        os.environ["FAKE_CARD_MODE"] = "confirmatory"
        self.assertEqual(self.one("lfR-life", "synthesize", tasks={"synthesize": "synth_ok"})["outcome"], "passed")
        os.environ.pop("FAKE_CARD_MODE")
        card = json.loads(c.execute("SELECT body FROM records WHERE project='lfR-life' AND kind='card' ORDER BY id DESC LIMIT 1").fetchone()["body"])
        card["mode"] = "exploratory"   # the relabel, as an operator with a shell would write it
        c.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                  ("lfR-life", "card", "0-question", json.dumps(card), "operator:claude", time.time()))
        r = self.one("lfR-life", "lab_head", tasks={"lab_head": "head_approve"})
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "policy"))
        lifecycle.tick(c, pack)
        self.assertIsNone(self.proj("lfR-t01"))
        # the same card in a project made by hand: the project counts as confirmatory and never advances by itself
        cli.cmd_project(c, "lfR-hand", "lfR-hand", "lfR", "0-question", "exploratory", "charter")
        c.execute("UPDATE projects SET kind='project', card='T01' WHERE id='lfR-hand'")
        tid = c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('lfR-hand', 'synthesize', '0-question', "
                        "'{}', 'done', 0)").lastrowid
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES('syn-lfR-hand', ?, 'synthesizer', 0, 'passed', 1)", (tid,))
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  ("lfR-hand", "card", "0-question", json.dumps(dict(card, mode="confirmatory")), "syn-lfR-hand", "runner", time.time()))
        c.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                  ("lfR-hand", "card", "0-question", json.dumps(card), "operator:claude", time.time()))
        self.assertEqual(gates.effective_mode(c, "lfR-hand"), "confirmatory")
        self.assertEqual(self.one("lfR-hand", "critic", tasks={"critic": "critic_ok"})["outcome"], "passed")
        lifecycle.tick(c, pack)
        self.assertFalse(gates.advance(c, pack, "lfR-hand")["ok"])
        missing = gates.gate_status(c, pack, "lfR-hand")["missing"]   # held for the owner signature, and for nothing else
        self.assertTrue(missing and all("owner" in m for m in missing), missing)
        self.assertEqual(self.proj("lfR-hand")["stage"], "0-question")

    def test_full_lifecycle(self):
        with self.subTest("exploratory card to stage 9 with no owner input"):
            self.explored_project()
        for k in [k for k in os.environ if k.startswith("FAKE_")]:
            os.environ.pop(k)
        with self.subTest("confirmatory project stops at each owner checkpoint"):
            self.confirmatory()
        for k in [k for k in os.environ if k.startswith("FAKE_")]:
            os.environ.pop(k)
        with self.subTest("relabelled confirmatory card neither spawns nor advances"):
            self.relabelled()

    def test_role_table(self):
        """DoD 2: each role has a task type with schema, tools, write scope and checks, and a passing fake run."""
        c = self.con
        self.explored_project()
        for k in [k for k in os.environ if k.startswith("FAKE_")]:
            os.environ.pop(k)
        # the runs the lifecycle does not make: the lab's line synthesis, a meta audit, an exploration scan
        os.environ["FAKE_TASKS"] = json.dumps({"synthesize_line": "line_ok", "meta_audit": "meta_ok"})
        self.assertTrue(c.execute("SELECT 1 FROM tasks WHERE project='lfE-life' AND type='synthesize_line' AND status='queued'").fetchone())
        c.execute("UPDATE tasks SET status='cancelled' WHERE project='lfE-life' AND status='queued' AND type!='synthesize_line'")
        os.environ["FAKE_PREMISE"] = "lfE-t01:C1"
        runner.work(c, pack, 1, "lfE-life")
        meta.trigger(c, "owner_correction", "lfE-t01", "9-paper-review", None, item="report", verdict="correct", note="role table test")
        os.environ["FAKE_PROPOSAL"] = "proposals/role-table.md"
        runner.work(c, pack, 1, "meta")
        cli.cmd_project(c, "lfE-scan", "lfE-scan", "lfE", "3-design", "exploratory", "charter")
        c.execute("UPDATE projects SET kind='project' WHERE id='lfE-scan'")
        make_split(c, "lfE-scan", "test-lfE-scan-v1")
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        lifecycle.queue_plan(c, pack, "lfE-scan", "3-design", "exploratory")
        for _ in range(12):
            if self.proj("lfE-scan")["stage"] == "5-analysis":
                break
            runner.work(c, pack, 1, "lfE-scan")
        c.execute("UPDATE tasks SET status='cancelled' WHERE project='lfE-scan' AND status='queued'")
        self.one("lfE-scan", "explore_scan", tasks={**FULL, "explore_scan": "explore_ok"})
        checks_src = inspect.getsource(pack.check_output)
        fake_src = (FAKE / "claude").read_text()
        for role, types in ROLE_TABLE.items():
            for t in types:
                with self.subTest(role=role, task_type=t):
                    tt = pack.TASK_TYPES[t]
                    sch = tt["schema"]
                    self.assertTrue(sch and sch.get("required"), "schema with required fields")
                    self.assertFalse(set(sch["required"]) - set(sch["properties"]))
                    self.assertTrue(tt["tools"] and "Bash" not in tt["tools"], tt["tools"])
                    self.assertIsInstance(tt["scope"], list)   # the write scope ([] for a read-only role)
                    self.assertRegex(checks_src, rf'tt (==|in \()[^\n]*"{t}"', "a step check in check_output")
                    self.assertTrue((pack.PROMPTS / f"{t}.md").is_file())
                    self.assertFalse(tt.get("runner_task"))
                    runs = c.execute("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.type=? AND u.outcome='passed' AND u.merged=1 "
                                     "AND u.tooling IS NOT NULL",
                                     (t,)).fetchall()
                    self.assertTrue(runs, f"no passing fake run of {t}")
                    self.assertTrue(all(json.loads(r["tooling"])["claude_version"].startswith("2.1.319") for r in runs))   # the fake claude
                    self.assertIn(tt["role"], {r["role"] for r in runs})
        self.assertIn('"meta_ok"', fake_src)


if __name__ == "__main__":
    unittest.main()
