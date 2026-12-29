"""Task families of the experiment pack: the family switch (taskgen.family), replicates, and the handover log of Agent calls.
Fake pinned claude and fake model API from test_experiment. No real trial, no model call, no cost.
Run from tests/ (python3 -m unittest test_experiment_families, or discover -s tests) or from the repo root
(python3 -m unittest tests.test_experiment_families).
"""
import json
import random
import unittest
from unittest import mock
from pathlib import Path

if __package__:   # imported as tests.test_experiment_families from the repo root: one copy of test_experiment, as a package module
    from tests.test_experiment import SIZE, Base, spec  # noqa: F401  (sets FACTORY_STATE, the fake claude and the fake API)
else:
    from test_experiment import SIZE, Base, spec  # noqa: F401
from factory.packs.experiment import design as xd, harness, pack as xp, taskgen

# a second family, as an owner would add one: here the same module under another name
SECOND = mock.patch.multiple(xd, FAMILIES={**xd.FAMILIES, "own": ("taskgen.py", taskgen)}, FAMILY_ALIASES={**xd.FAMILY_ALIASES, "own": "own"},
                             SIZE_BOUNDS={**xd.SIZE_BOUNDS, "own": {**xd.SIZE_BOUNDS["v1"], "stages": (2, 36)}})


def old_order(cells, tasks, seed):   # trial_order before replicates
    pairs = [(t, c) for t in sorted(tasks) for c in sorted(cells)]
    random.Random(f"order:{seed}").shuffle(pairs)
    return [{"index": i, "task": t, "cell": c} for i, (t, c) in enumerate(pairs)]


class FamilyAndReplicateRules(unittest.TestCase):
    def test_every_generator_is_pinned_by_the_harness_sha(self):
        for file, module in xd.FAMILIES.values():
            self.assertIn(file, xd.HARNESS_FILES)
            self.assertEqual(module.GRADE_FILES, xd.GRADE_FILES)

    def test_family_lookup(self):
        self.assertIs(xd.generator({}), taskgen)
        self.assertIs(xd.generator({"family": "v1"}), taskgen)
        self.assertIs(xd.generator({"family": "factory-taskgen-v1"}), taskgen)
        with SECOND:
            self.assertEqual(xd.family_of({"family": "own"}), "own")
        with self.assertRaises(ValueError):
            xd.generator({"family": "d"})

    def test_unknown_family_and_bad_generator_sha_refused(self):
        for fam in ("d", "", None, 3, ["q"]):
            s = spec("fam-bad", n=1)
            s["taskgen"]["family"] = fam
            self.assertTrue(any(x.startswith("taskgen.family") for x in xd.problems(s)), (fam, xd.problems(s)))
        s = spec("fam-sha", n=1)
        s["taskgen"].update(family="v1", generator_sha256="0" * 64)
        self.assertTrue(any("generator_sha256" in x for x in xd.problems(s)))
        s["taskgen"]["generator_sha256"] = xd.generator_sha("v1")
        self.assertEqual(xd.problems(s), [])

    def test_bad_replicates_refused(self):
        for r in (0, 6, -1, 2.0, "2", True, None):
            s = spec("rep-bad", n=1, replicates=r)
            self.assertTrue(any(x.startswith("replicates") for x in xd.problems(s)), (r, xd.problems(s)))
        for r in (1, 3, 5):
            self.assertEqual(xd.problems(spec("rep-ok", n=1, replicates=r)), [])

    def test_v1_order_and_record_unchanged(self):
        cells, tasks = ["a", "b", "c"], ["t1", "t2", "t3", "t4"]
        self.assertEqual(xd.trial_order(cells, tasks, 7), old_order(cells, tasks, 7))
        s = spec("v1-same", n=2)
        tasks = [{"id": "t1", "source": "x"}, {"id": "t2", "source": "x"}]
        d = xd.build(s, tasks)
        self.assertEqual(d["order"], old_order([c["id"] for c in s["cells"]], ["t1", "t2"], s["order_seed"]))
        self.assertNotIn("replicates", d)
        self.assertNotIn("family", d["taskgen"])
        self.assertIn("One replicate per task and cell. Hashes", xd.render_md(d, "0" * 64))
        self.assertNotIn("Task family", xd.render_md(d, "0" * 64))

    def test_replicate_order_blocks(self):
        cells, tasks = ["a", "b"], ["t1", "t2", "t3"]
        o = xd.trial_order(cells, tasks, 11, 3)
        self.assertEqual([e["index"] for e in o], list(range(18)))
        self.assertEqual([e["replicate"] for e in o], [1] * 6 + [2] * 6 + [3] * 6)
        blocks = [[(e["task"], e["cell"]) for e in o if e["replicate"] == r] for r in (1, 2, 3)]
        self.assertEqual([(e["task"], e["cell"]) for e in old_order(cells, tasks, 11)], blocks[0])   # block 1 = no replicates
        for b in blocks:
            self.assertEqual(sorted(b), sorted((t, c) for t in tasks for c in cells))
        self.assertNotEqual(blocks[1], blocks[2])
        self.assertEqual(o, xd.trial_order(cells, tasks, 11, 3))   # seeded


class FamilyDesign(Base):
    def test_v1_design_uses_taskgen_v1(self):
        s = spec("fam-v1", n=1)
        did, sha = xp.add_design(self.con, self.PID, s)
        d = json.loads((Path(self.proj()["repo"]) / xp.design_path(did)).read_text())
        self.assertEqual(d["tasks"][0]["source"], taskgen.SOURCE)
        self.assertEqual(d["harness_sha"], xd.harness_sha())
        self.assertEqual(d["order"], old_order([c["id"] for c in s["cells"]], [t["id"] for t in d["tasks"]], s["order_seed"]))

    @SECOND
    def test_a_design_with_a_second_family(self):
        s = spec("fam-own", n=2)
        s["taskgen"]["family"] = "own"
        did, sha = xp.add_design(self.con, self.PID, s)
        d = json.loads((Path(self.proj()["repo"]) / xp.design_path(did)).read_text())
        self.assertEqual([t["source"] for t in d["tasks"]], [taskgen.SOURCE] * 2)
        ts = xp.EXP_ROOT / self.PID / "tasksets" / did / d["tasks"][0]["id"]
        self.assertEqual(taskgen.tree_sha(ts / "hidden"), d["tasks"][0]["tests_sha"])
        self.assertIn("Task family own.", (Path(self.proj()["repo"]) / "designs" / did / "design.md").read_text())

    def test_unknown_family_refused_and_nothing_written(self):
        s = spec("fam-x", n=1)
        s["taskgen"]["family"] = "d"
        with self.assertRaises(SystemExit) as e:
            xp.add_design(self.con, self.PID, s)
        self.assertIn("taskgen.family", str(e.exception))
        self.assertFalse((xp.EXP_ROOT / self.PID / "tasksets" / "fam-x").exists())

    def test_bad_replicates_refused_by_add_design(self):
        with self.assertRaises(SystemExit) as e:
            xp.add_design(self.con, self.PID, spec("rep-x", n=1, replicates=9))
        self.assertIn("replicates", str(e.exception))


class FamilyTrial(Base):
    @SECOND
    def test_a_trial_of_a_second_family_runs_and_grades(self):
        s = spec("fam-own-run", "edit", cells=["small-solo"], n=1)
        s["taskgen"]["family"] = "own"
        did, sha, ids = self.trials(s)
        rows = self.runs_of(ids)[0]
        self.assertEqual(rows[-1]["outcome"], "passed", rows[-1]["reason"])
        t = self.record(rows[-1]["id"])
        self.assertGreater(t["tests_total"], 0)
        self.assertEqual(t["all_pass"], False)   # the fake subject solves nothing
        self.assertEqual(t["replicate"], 1)


class Replicates(Base):
    def test_schedule_records_and_one_review(self):
        s = spec("rep3", "edit", cells=["small-solo", "large-solo"], n=1, replicates=3)
        did, sha = self.ready(s)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE project=? AND type='design_review' AND "
                                          "json_extract(input, '$.design_id')=?", (self.PID, did)).fetchone()[0], 1)
        ids = xp.schedule(self.con, self.PID, did)
        self.assertEqual(len(ids), 6)
        inps = [json.loads(self.con.execute("SELECT input FROM tasks WHERE id=?", (i,)).fetchone()["input"]) for i in ids]
        keys = [(i["task_id"], i["cell_id"], i["replicate"]) for i in inps]
        self.assertEqual(len(set(keys)), 6)
        self.assertEqual(sorted(i["replicate"] for i in inps), [1, 1, 2, 2, 3, 3])
        self.assertEqual([i["order_index"] for i in inps], list(range(6)))
        self.assertEqual(xp.schedule(self.con, self.PID, did), [])   # every (task, cell, replicate) is queued once
        self.work(6)
        recs = []
        for rows in self.runs_of(ids):
            self.assertEqual(rows[-1]["outcome"], "passed", rows[-1]["reason"])
            recs.append(self.record(rows[-1]["id"]))
        self.assertEqual(sorted((r["task_id"], r["cell_id"], r["replicate"]) for r in recs), sorted(keys))
        st = xp.status(self.con, self.PID, did)
        self.assertEqual(st["planned"], 6)
        self.assertEqual(sum(c["runs"] for c in st["cells"].values()), 6)
        # the export prompt keeps one trial per task, cell and replicate
        task = {"type": "export", "input": json.dumps({"design_id": did, "design_sha": sha})}
        ctx, rec_ids = xp.build_prompt(self.con, self.proj(), task, json.loads(task["input"]))
        self.assertEqual(len(json.loads(ctx)["trials"]), 6)
        self.assertEqual(xp.csv_row(recs[0])["replicate"], recs[0]["replicate"])

    def test_limit_takes_replicate_one_first(self):
        s = spec("rep2-lim", "edit", cells=["small-solo", "large-solo"], n=1, replicates=2)
        did, sha = self.ready(s)
        ids = xp.schedule(self.con, self.PID, did, limit=2)
        reps = [json.loads(self.con.execute("SELECT input FROM tasks WHERE id=?", (i,)).fetchone()["input"])["replicate"]
                for i in ids]
        self.assertEqual(reps, [1, 1])
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)

    def test_replicate_outside_the_design_refused(self):
        s = spec("rep2-bad", "edit", cells=["small-solo"], n=1, replicates=2)
        did, sha = self.ready(s)
        d = json.loads((Path(self.proj()["repo"]) / xp.design_path(did)).read_text())
        c = d["cells"][0]
        for rep in (3, 0, "1"):
            inp = {"design_id": did, "design_sha": sha, "task_id": d["tasks"][0]["id"], "cell_id": c["id"], "order_index": 0,
                   "replicate": rep, "model": c["model"], "subagent_model": c.get("subagent_model")}
            msg = xp.task_refusal(self.con, self.proj(), {"type": "trial", "input": json.dumps(inp)})
            self.assertIn("replicate", msg)


def _line(o):
    return json.dumps(o) + "\n"


class HandoverExtraction(Base):
    def test_fixture_trajectory(self):
        p = Path(xp.EXP_ROOT) / "fixture-traj.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        long = "x" * (harness.HANDOVER_TEXT_CAP + 10)
        p.write_text("".join([
            _line({"type": "system", "subtype": "init", "tools": ["Agent"]}),
            "not json\n", _line([1, 2]), _line({"type": "assistant", "message": "odd"}),
            _line({"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
                {"type": "text", "text": "launching"},
                {"type": "tool_use", "id": "a1", "name": "Agent", "input": {"prompt": "do stage 1", "description": "s1"}},
                {"type": "tool_use", "id": "a2", "name": "Task", "input": {"prompt": long}},
                {"type": "tool_use", "id": "b1", "name": "Bash", "input": {"command": "ls"}}]}}),
            _line({"type": "assistant", "parent_tool_use_id": "a1", "message": {"content": [
                {"type": "tool_use", "id": "inner", "name": "Agent", "input": {"prompt": "nested, not the main agent"}}]}}),
            _line({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "a1", "content": [{"type": "text", "text": "done 1"}, {"type": "image"}]},
                {"type": "tool_result", "tool_use_id": ["bad"], "content": "ignored"},
                {"type": "tool_result", "tool_use_id": "b1", "content": "bash output"}]}}),
            _line({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "a3", "name": "Agent", "input": "not a dict"}]}}),
        ]))
        h = harness.handovers(p)
        self.assertEqual(h["agent_calls"], 3)
        self.assertEqual(h["first_message_agent_calls"], 2)
        self.assertEqual(h["with_result"], 1)
        a1, a2, a3 = h["calls"]
        self.assertEqual((a1["id"], a1["prompt"], a1["report"], a1["description"]), ("a1", "do stage 1", "done 1", "s1"))
        self.assertEqual((a1["prompt_chars"], a1["report_chars"], a1["has_result"]), (10, 6, True))
        self.assertEqual(a2["prompt_chars"], len(long))
        self.assertEqual(len(a2["prompt"]), harness.HANDOVER_TEXT_CAP)
        self.assertTrue(a2["prompt_truncated"])
        self.assertEqual((a2["has_result"], a2["report_chars"]), (False, None))
        self.assertEqual((a3["prompt"], a3["prompt_chars"]), ("", 0))
        self.assertEqual(h["prompt_chars"], 10 + len(long))
        p.unlink()

    def test_no_agent_calls_and_missing_file(self):
        p = Path(xp.EXP_ROOT) / "fixture-empty.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_line({"type": "result", "subtype": "success"}) + "\x00garbage\n")
        for path in (p, p.with_name("missing.jsonl")):
            h = harness.handovers(path)
            self.assertEqual((h["agent_calls"], h["calls"], h["with_result"]), (0, [], 0))
        p.unlink()

    def test_caps_bound_the_record(self):
        p = Path(xp.EXP_ROOT) / "fixture-many.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        n = harness.HANDOVER_ITEMS_CAP + 5
        blocks = [{"type": "tool_use", "id": f"c{i}", "name": "Agent", "input": {"prompt": "p" * 5000}} for i in range(n)]
        res = [{"type": "tool_result", "tool_use_id": f"c{i}", "content": "r" * 5000} for i in range(n)]
        p.write_text(_line({"type": "assistant", "message": {"content": blocks}}) + _line({"type": "user", "message": {"content": res}}))
        h = harness.handovers(p)
        self.assertEqual((h["agent_calls"], h["with_result"]), (n, n))
        kept = sum(len(c.get("prompt", "")) + len(c.get("report", "")) for c in h["calls"])
        self.assertLessEqual(kept, harness.HANDOVER_TOTAL_CAP)
        self.assertNotIn("prompt", h["calls"][-1])
        self.assertEqual(h["calls"][-1]["prompt_chars"], 5000)
        flags = [c["dropped_by_total_cap"] for c in h["calls"][:harness.HANDOVER_ITEMS_CAP]]
        self.assertFalse(flags[0])                 # the first calls keep their capped texts in full
        self.assertTrue(flags[-1])                 # the total cap took the texts of the last kept calls
        self.assertEqual(flags, sorted(flags))     # once the budget is gone, every later call is cut
        self.assertNotIn("dropped_by_total_cap", h["calls"][-1])   # beyond the items cap: no texts, no flag
        p.unlink()

    def test_one_message_over_several_lines(self):
        p = Path(xp.EXP_ROOT) / "fixture-split.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)

        def agent(i, prompt="p", **extra):
            return {"type": "tool_use", "id": i, "name": "Agent", "input": dict(prompt=prompt, **extra)}
        p.write_text("".join([   # stream-json splits one assistant message with parallel calls into lines with one id
            _line({"type": "assistant", "message": {"id": "msg_A", "content": [{"type": "text", "text": "two at once"}]}}),
            _line({"type": "assistant", "message": {"id": "msg_A", "content": [agent("x1", "first")]}}),
            _line({"type": "assistant", "message": {"id": "msg_A", "content": [agent("x2", "second")]}}),
            _line({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "x1", "content": "r1"},
                                                            {"type": "tool_result", "tool_use_id": "x2", "content": "r2",
                                                             "is_error": True}]}}),
            _line({"type": "assistant", "message": {"id": "msg_A", "content": [agent("x1", "first again")]}}),   # repeated id
            _line({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "x2", "content": "late"}]}}),
            _line({"type": "assistant", "message": {"content": [agent("y1")]}}),   # no id: each line is its own message
            _line({"type": "assistant", "message": {"content": [agent("y2")]}}),
            _line({"type": "assistant", "message": {"id": "msg_B", "content": [agent("z1"), agent("z2"), agent("z3")]}}),
        ]))
        h = harness.handovers(p)
        self.assertEqual(h["first_message_agent_calls"], 2)
        self.assertEqual(h["agent_calls"], 7)
        x1, x2 = h["calls"][:2]
        self.assertEqual((x1["prompt"], x1["report"], x1["is_error"]), ("first", "r1", False))   # the repeat reset nothing
        self.assertEqual((x2["report"], x2["is_error"]), ("r2", True))   # a second result does not replace the first
        self.assertEqual(h, harness.parse_trajectory(p, 200000)["handovers"])   # one pass gives the same log
        q = p.with_name("fixture-noid.jsonl")
        q.write_text(_line({"type": "assistant", "message": {"content": [agent("y1")]}}) +
                     _line({"type": "assistant", "message": {"content": [agent("y2"), agent("y3")]}}))
        self.assertEqual(harness.handovers(q)["first_message_agent_calls"], 1)
        p.unlink()
        q.unlink()

    def test_background_calls_flagged_and_fields_capped(self):
        p = Path(xp.EXP_ROOT) / "fixture-bg.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        long_id = "i" * 500
        p.write_text(_line({"type": "assistant", "message": {"id": "m1", "content": [
            {"type": "tool_use", "id": "bg1", "name": "Agent", "input": {"prompt": "go", "run_in_background": True}},
            {"type": "tool_use", "id": long_id, "name": "Agent", "input": {"prompt": "fg", "subagent_type": "t" * 500}}]}}) +
            _line({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "bg1", "content": "Async agent launched, id abc"},
                {"type": "tool_result", "tool_use_id": long_id, "content": "real report"}]}}))
        h = harness.handovers(p)
        bg, fg = h["calls"]
        self.assertEqual((bg["background"], bg["report_is_launch_stub"], bg["has_result"]), (True, True, True))
        self.assertEqual((fg["background"], fg["report_is_launch_stub"], fg["report"]), (False, False, "real report"))
        self.assertEqual(h["background_calls"], 1)
        self.assertEqual((len(fg["id"]), len(fg["subagent_type"])), (harness.HANDOVER_FIELD_CAP, harness.HANDOVER_FIELD_CAP))
        p.unlink()

    def test_trial_record_carries_handovers(self):
        did, sha, ids = self.trials(spec("ho-trial", "handover", cells=["small-team"]))
        rows = self.runs_of(ids)[0]
        self.assertEqual(rows[-1]["outcome"], "passed", rows[-1]["reason"])
        t = self.record(rows[-1]["id"])
        h = t["handovers"]
        self.assertEqual((h["agent_calls"], h["first_message_agent_calls"], h["with_result"]), (2, 2, 2))
        a, b = h["calls"]
        self.assertEqual((a["prompt"], a["report"], a["subagent_type"]), ('{"goal": "write app/stage1.py"}', '{"status": "done"}',
                                                                          "general-purpose"))
        self.assertEqual((b["prompt_chars"], b["prompt_truncated"], b["is_error"], b["report"]), (5000, True, True, "stage 2 failed"))
        self.assertEqual(t["subagent_calls"], 2)
        self.assertEqual(t, self.store_record(did, rows[-1]["id"]))

    def test_trial_without_agent_calls(self):
        did, sha, ids = self.trials(spec("ho-none", "edit", cells=["small-solo"]))
        t = self.record(self.runs_of(ids)[0][-1]["id"])
        self.assertEqual((t["handovers"]["agent_calls"], t["handovers"]["calls"]), (0, []))


class DesignChecks(unittest.TestCase):
    @SECOND
    def test_size_keys_and_bounds_per_family(self):
        for fam, size in (("v1", dict(SIZE, stages=37)), ("own", dict(SIZE, stages=1)), ("own", dict(SIZE, decoys=-1)),
                          ("v1", dict(SIZE, notes=2.0)), ("v1", dict(SIZE, filler=True)), ("own", dict(SIZE, depth=3)),
                          ("v1", "big"), ("own", None)):
            s = spec("size-bad", n=1)
            s["taskgen"].update(family=fam, size=size)
            self.assertTrue(any(x.startswith("taskgen.size") for x in xd.problems(s)), (fam, size, xd.problems(s)))
        for fam in ("v1", "own"):
            s = spec("size-ok", n=1)
            s["taskgen"].update(family=fam, size=dict(SIZE, stages=36))
            self.assertEqual(xd.problems(s), [])

    def test_non_dict_taskgen_is_a_problem(self):
        for tg in (["q"], "q", 3):
            self.assertIsNone(xd.family_of(tg))
            s = spec("tg-bad", n=1)
            s["taskgen"] = tg
            self.assertTrue(any(x.startswith("taskgen") for x in xd.problems(s)), (tg, xd.problems(s)))
            with self.assertRaises(ValueError):
                xd.generator(tg)
        self.assertEqual(xd.family_of(None), "v1")

    def test_spend_warning_against_cost_per_cell(self):
        s = spec("warn", n=2, cells=["small-solo", "large-solo"], replicates=3, stop={"spend_usd": 10.0})
        self.assertEqual(xd.design_warnings(s), [])   # no estimate given
        s["cost_per_cell_usd"] = 1.0   # 2 tasks x 3 replicates x 2 cells = 12 trials, 12 USD
        w = xd.design_warnings(s)
        self.assertEqual(len(w), 1)
        self.assertIn("12.00 USD", w[0])
        self.assertEqual(xd.problems(s), [])   # a warning, not a refusal
        s["cost_per_cell_usd"] = {"small-solo": 0.5, "large-solo": 1.0}   # 6 x 1.5 = 9 USD: covered
        self.assertEqual(xd.design_warnings(s), [])
        s["stop"]["spend_usd"] = 8.0
        self.assertEqual(len(xd.design_warnings(s)), 1)
        d = xd.build(s, [{"id": "t1", "source": "x"}, {"id": "t2", "source": "x"}])
        md = xd.render_md(d, "0" * 64)
        self.assertIn("Warning: stop.spend_usd 8.0 USD is below the planned cost of 9.00 USD", md)
        self.assertIn("one ceiling for the whole design", md)
        self.assertIn("replicate is confounded with time", md)


class SpendStopAcrossReplicates(Base):
    def test_stop_in_replicate_two_refuses_later_trials(self):
        did, sha = self.ready(spec("rep-spend", "edit", n=2, cells=["small-solo"], replicates=2,
                                   cell_env={"FAKE_COST": "0.6"}, stop={"spend_usd": 1.5}))
        ids = xp.schedule(self.con, self.PID, did)
        inps = {i: json.loads(self.con.execute("SELECT input FROM tasks WHERE id=?", (i,)).fetchone()["input"]) for i in ids}
        self.assertEqual([inps[i]["replicate"] for i in ids], [1, 1, 2, 2])
        self.work(10)
        ran = [i for i in ids if self.con.execute("SELECT 1 FROM runs WHERE task=?", (i,)).fetchone()]
        self.assertEqual([inps[i]["replicate"] for i in ran], [1, 1, 2])   # 3 x 0.6 passes 1.5 in replicate 2
        self.assertEqual(self.proj()["status"], "paused_spend")
        self.assertEqual(self.work(5), [])
        left = [i for i in ids if i not in ran]
        self.assertEqual([inps[i]["replicate"] for i in left], [2])
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (left[0],)).fetchone()
        self.assertIn("spend stop", xp.task_refusal(self.con, self.proj(), task))
        self.assertIn("confounded with time", (Path(self.proj()["repo"]) / "designs" / did / "design.md").read_text())


class WorkHasNoAnswers(Base):
    def test_work_has_no_cases_meta_hidden_or_solution(self):
        probe = ["/work", "/work/hidden", "/work/solution", "/work/meta.json", "/work/cases.json", "/work/hidden/cases.json"]
        s = spec("work-probe", "probe", cells=["small-solo"], cell_env={"FAKE_PROBE": json.dumps(probe)})
        did, sha, ids = self.trials(s)
        run = self.runs_of(ids)[0][-1]
        self.assertEqual(run["outcome"], "passed", run["reason"])
        diff = (xp.EXP_ROOT / self.PID / "trials" / did / run["id"] / "work.diff").read_text()
        rep = json.loads(next(l[1:] for l in diff.split("+++ b/probe.json\n", 1)[1].splitlines() if l.startswith("+")))
        self.assertTrue(rep["read"]["/work"].startswith("dir:"))
        for p in probe[1:]:
            self.assertIsNone(rep["read"][p], p)
        work = [f for f in rep["files"] if f.startswith("/work/")]
        self.assertIn("/work/app/pipeline.py", work)   # control: the probe sees the task files
        for f in work:
            parts = f.split("/")
            self.assertFalse({"hidden", "solution"} & set(parts), f)
            self.assertNotIn(parts[-1], ("cases.json", "meta.json"), f)


class ExportWithoutHandoverText(Base):
    def test_csv_and_readme_carry_no_handover_text(self):
        s = spec("ho-exp", "handover", n=1, cells=["small-team"])
        s["pilot"] = False
        orig = xd.problems
        xd.problems = lambda sp: [p for p in orig(sp) if not p.startswith("taskgen.n")]
        try:
            did, sha = self.ready(s)
        finally:
            xd.problems = orig
        ids = xp.schedule(self.con, self.PID, did)
        self.work(len(ids))
        run = self.runs_of(ids)[0][-1]
        self.assertEqual(self.record(run["id"])["handovers"]["calls"][0]["report"], '{"status": "done"}')   # in the store
        task = {"type": "export", "input": json.dumps({"design_id": did, "design_sha": sha})}
        ctx = json.loads(xp.build_prompt(self.con, self.proj(), task, json.loads(task["input"]))[0])
        for c in ctx["trials"][0]["handovers"]["calls"]:
            self.assertFalse({"prompt", "report"} & set(c), c)
        self.assertEqual(ctx["trials"][0]["handovers"]["agent_calls"], 2)
        tid = xp.enqueue_export(self.con, self.PID, did)
        self.work(1)
        r = self.con.execute("SELECT * FROM runs WHERE task=?", (tid,)).fetchone()
        self.assertEqual(r["outcome"], "passed", r["reason"])
        dest = xp.EXPORTS / did
        csv_text, readme = (dest / "trials.csv").read_text(), (dest / "README.md").read_text()
        for text in ("write app/stage1.py", '"status": "done"', "stage 2 failed", "P" * 50):
            self.assertNotIn(text, csv_text)
            self.assertNotIn(text, readme)
        # replicate keeps its position; the newest columns (worker access, strata) come after it
        tail = ["replicate", "worker_access", "stratum", "worker_docs_reads", "worker_docs_lines_seen", "guard_denied",
                "worker_docs_lines_in_work"]
        self.assertEqual(csv_text.splitlines()[0].split(",")[-len(tail):], tail)
        self.assertEqual(xp.CSV_COLUMNS[-len(tail):], tail)


if __name__ == "__main__":
    unittest.main()
