"""Exploratory re-derivation sees the analyst's checking files (one point, option a): run_rederive mounts the
dump_* files, dump_manifest.json and result_notes.json of the main result's stored /out read-only at /data/analyst_out,
never results.json, gates.json or figures. Their hashes key the checkpoint folder. The blind critic is told the names
and the manifest. A confirmatory project gets none of it."""
import json, os, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-aout-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
FAKE = ROOT / "tests" / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
from factory.core import analysis, data, db, lifecycle, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests.test_checkpoints import FULL, make_split, table  # noqa: E402

pack.ANALYSIS_LOCK = EMPTY_LOCK   # again after the import of test_checkpoints, which sets its own
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
os.environ["FACTORY_STATE"] = str(db.STATE)

# One script for both roles (the fake critic writes the same file): it writes checking files to /out, and when
# /data/analyst_out is there it proves what it can and cannot see there, in numbers the runner compares by name only.
SCRIPT = """import os, factoryplot
rows = [l.split("\\t") for l in open("/data/toy/data.tab").read().splitlines()[1:]]
import struct
def npy(path, vals):   # a minimal int64 .npy (no numpy in the test environment)
    hdr = ("{'descr': '<i8', 'fortran_order': False, 'shape': (%d,), }" % len(vals)).encode()
    hdr += b" " * (64 - (10 + len(hdr) + 1) % 64) + b"\\n"
    open(path, "wb").write(b"\\x93NUMPY\\x01\\x00" + struct.pack("<H", len(hdr)) + hdr + struct.pack("<%dq" % len(vals), *vals))
def unnpy(path):
    b = open(path, "rb").read()
    n = struct.unpack("<H", b[8:10])[0]
    return list(struct.unpack("<%dq" % ((len(b) - 10 - n) // 8), b[10 + n:]))
npy("/out/dump_choice.npy", [int(r[2]) for r in rows])
open("/out/dump_manifest.json", "w").write('{"files": {"dump_choice.npy": {"shape": [%d], "dtype": "int64", "rows": %d}}}' % (len(rows), len(rows)))
open("/out/result_notes.json", "w").write('{"note": "toy"}')
open("/out/gates.json", "w").write('{"g": 1}')
seen = os.path.isdir("/data/analyst_out")
if seen:
    names = sorted(os.listdir("/data/analyst_out"))
    assert names == ["dump_choice.npy", "dump_manifest.json", "result_notes.json"], names
    vals = unnpy("/data/analyst_out/dump_choice.npy")
    assert vals == [int(r[2]) for r in rows]
    try:
        open("/data/analyst_out/dump_choice.npy", "a").write("x")
        raise SystemExit("analyst_out is writable")
    except OSError:
        pass
print("seen", seen)
factoryplot.results({"n_persons": len({r[0] for r in rows}), "mean_choice": sum(int(r[2]) for r in rows) / len(rows)})
"""


class AnalystOut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        analysis.ensure_env(EMPTY_LOCK)

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)

    def tearDown(self):
        for k in ("FAKE_TASKS", "FAKE_VARIANT", "FAKE_SCRIPT_FILE"):
            os.environ.pop(k, None)

    def project(self, pid):
        cli.cmd_project(self.con, pid, pid, "labA", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        return make_split(self.con, pid, f"test-{pid}-v1")

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def to_stage5(self, pid, script_text):
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "exploratory")
        for _ in range(12):
            if self.proj(pid)["stage"] == "5-analysis":
                break
            runner.work(self.con, pack, 1, pid)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND stage='5-analysis' AND status='queued'", (pid,))
        self.assertEqual(self.proj(pid)["stage"], "5-analysis")
        f = TMP / f"script-{pid}.py"
        f.write_text(script_text)
        os.environ["FAKE_SCRIPT_FILE"] = str(f)

    def one(self, pid, ttype):
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)",
                         (pid, ttype, self.proj(pid)["stage"], "{}", time.time()))
        done = runner.work(self.con, pack, 1, pid)
        return self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None

    def newest(self, pid, kind):
        r = self.con.execute("SELECT body FROM records WHERE project=? AND kind=? AND writer='runner' ORDER BY id DESC LIMIT 1",
                             (pid, kind)).fetchone()
        return json.loads(r["body"]) if r else None

    def direct_run(self, wt, script_rel, text, key, ctx_extra=None, kind="run_script"):
        (Path(wt) / script_rel).parent.mkdir(parents=True, exist_ok=True)
        (Path(wt) / script_rel).write_text(text)
        os.environ["FACTORY_RUN_ID"] = f"raout-{time.time_ns()}"
        try:
            ctx = {"project": "aout-direct", "grants": [{"id": "toy", "key": key, "part": "explore"}], "sandbox_seconds": 120, **(ctx_extra or {})}
            return pack._run(ctx, wt, script_rel, kind=kind)
        finally:
            os.environ.pop("FACTORY_RUN_ID", None)

    def test_1_allow_list(self):
        d = TMP / "aout-allow"
        (d / "figures").mkdir(parents=True)
        for n in ("dump_a.npy", "dump_manifest.json", "result_notes.json", "results.json", "gates.json", "other.txt", "figures/dump_f.npy",
                  "dump_results.json"):
            (d / n).write_text("x")
        os.symlink(d / "results.json", d / "dump_link.npy")
        self.assertEqual(sorted(pack.analyst_out_files(d)), ["dump_a.npy", "dump_manifest.json", "result_notes.json"])

    def test_2_round_mounts_the_main_results_checking_files(self):
        pid = "aout-e2e"
        self.project(pid)
        self.to_stage5(pid, SCRIPT)
        for t in ("analysis_script", "run_script", "critic_rederive", "run_rederive"):
            r = self.one(pid, t)
            self.assertEqual(r["outcome"], "passed", (t, r["reason"]))
        res, red = self.newest(pid, "result"), self.newest(pid, "rederivation")
        self.assertNotIn("analyst_out", res)                      # the analyst's own run gets no such mount
        self.assertTrue(red["all_pass"], red["comparison"])
        self.assertEqual(red["result_run"], red["analyst_out"]["run"])
        self.assertEqual(red["analyst_out"]["files"], ["dump_choice.npy", "dump_manifest.json", "result_notes.json"])
        self.assertIn("analyst_out/dump_choice.npy", red["input_hashes"])
        self.assertNotIn("analyst_out/results.json", red["input_hashes"])
        self.assertTrue((Path(res["store"]) / "out" / "dump_choice.npy").is_file())   # the stored /out stays after the run
        self.assertEqual(red["ckpt"], analysis.ckpt_key("run_rederive", pid, red["script_sha"], red["env"]["lock_sha"], red["input_hashes"],
                                                         pack.sandbox_seconds(self.con, pid)))
        # the blind critic is told the mount, the names and the manifest, never the claimed values
        task = self.con.execute("SELECT * FROM tasks WHERE project=? AND type='critic_rederive' ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        prompt, _ = pack.build_prompt(self.con, self.proj(pid), task, json.loads(task["input"] or "{}"))
        ctx = json.loads(prompt.split("```json\n")[-1].split("\n```")[0])
        self.assertEqual(ctx["analyst_out"]["mount"], "/data/analyst_out")
        self.assertEqual(ctx["analyst_out"]["files"], red["analyst_out"]["files"])
        self.assertEqual(ctx["analyst_out"]["dump_manifest"], {"files": {"dump_choice.npy": {"shape": [60], "dtype": "int64"}}})
        self.assertNotIn("results.json", json.dumps(ctx["analyst_out"]))
        self.assertNotIn(str(res["store"]), prompt)

    def direct(self, wt, aout, key, mode="exploratory", run="r-1"):
        return self.direct_run(wt, "analysis/s.py", SCRIPT, key, kind="run_rederive",
                               ctx_extra={"mode": mode, "result_run": run, "analyst_out": aout})

    def test_3_inputs_key_mismatch_and_confirmatory(self):
        key = "test-aout-direct-v1"
        make_split(None, "x", key)
        d = TMP / "aout-direct"
        d.mkdir()
        rows = [l.split("\t") for l in table(range(0, 60)).splitlines()[1:]]
        import struct
        vals = [int(r[2]) for r in rows]
        hdr = ("{'descr': '<i8', 'fortran_order': False, 'shape': (%d,), }" % len(vals)).encode()
        hdr += b" " * (64 - (10 + len(hdr) + 1) % 64) + b"\n"
        (d / "dump_choice.npy").write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(hdr)) + hdr + struct.pack("<%dq" % len(vals), *vals))
        (d / "dump_manifest.json").write_text("{}")
        (d / "result_notes.json").write_text("{}")
        (d / "results.json").write_text('{"numbers": {}}')
        names = ["dump_choice.npy", "dump_manifest.json", "result_notes.json"]
        aout = {"run": "r-1", "dir": str(d), "files": names, "sha256": {n: analysis.sha_file(d / n) for n in names}}
        wt = TMP / "wt-aout"
        with_out = self.direct(wt, aout, key)
        self.assertIn("seen True", with_out["stdout_tail"])
        self.assertEqual(with_out["analyst_out"]["mount"], "/data/analyst_out")
        without = self.direct(wt, None, key)
        self.assertIn("seen False", without["stdout_tail"])
        self.assertNotEqual(with_out["ckpt"], without["ckpt"])   # the checking files key the checkpoint folder
        self.assertNotIn("analyst_out", without)
        conf = self.direct(wt, aout, key, mode="confirmatory")   # never mounted in confirmatory mode (the task takes _confirm_run anyway)
        self.assertIn("seen False", conf["stdout_tail"])
        with self.assertRaisesRegex(data.DataError, "comparison is with"):
            self.direct(wt, aout, key, run="r-other")
        with self.assertRaisesRegex(data.DataError, "changed since"):
            self.direct(wt, {**aout, "files": names + ["dump_gone.npy"]}, key)
        with self.assertRaisesRegex(data.DataError, "is gone"):
            self.direct(wt, {**aout, "dir": str(TMP / "nope")}, key)
        with self.assertRaisesRegex(data.DataError, "is gone"):
            self.direct(wt, {"run": "r-1", "missing": True}, key)
        with self.assertRaisesRegex(data.DataError, "differs from its hash"):
            self.direct(wt, {**aout, "sha256": {**aout["sha256"], "dump_choice.npy": "0" * 64}}, key)
        # other checking file content (and its recorded hash): another checkpoint key
        d2 = TMP / "aout-direct2"
        d2.mkdir()
        for n in names:
            (d2 / n).write_bytes((d / n).read_bytes())
        (d2 / "result_notes.json").write_text('{"other": 1}')
        other = self.direct(wt, {**aout, "dir": str(d2), "sha256": {n: analysis.sha_file(d2 / n) for n in names}}, key)
        self.assertNotEqual(other["ckpt"], with_out["ckpt"])
        # a dataset id analyst_out would hide the files
        with self.assertRaisesRegex(data.DataError, "hides"):
            self.direct_run(wt, "analysis/s.py", SCRIPT, key, kind="run_rederive",
                            ctx_extra={"mode": "exploratory", "result_run": "r-1", "analyst_out": aout,
                                       "grants": [{"id": "analyst_out", "key": key, "part": "explore"}]})

    def test_4_claimed_values_never_reach_the_critic(self):
        import struct
        d = TMP / "aout-claimed"
        d.mkdir()
        def npy(path, n):
            hdr = ("{'descr': '<f8', 'fortran_order': False, 'shape': (%s), }" % (f"{n}," if n is not None else "")).encode()
            hdr += b" " * (64 - (10 + len(hdr) + 1) % 64) + b"\n"
            path.write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(hdr)) + hdr + b"\0" * 8 * (n if n is not None else 1))
        npy(d / "dump_units.npy", 50)
        npy(d / "dump_scalar.npy", None)
        npy(d / "dump_one.npy", 1)
        self.assertEqual(pack.npy_size(d / "dump_units.npy"), 50)
        (d / "result_notes.json").write_text('{"seed_sensitivity": 0.4321}')
        (d / "dump_manifest.json").write_text('{"files": {"dump_units.npy": {"shape": [50], "dtype": "float64", "mean": 0.4321}}, '
                                              '"rows": "one row per id, mean 0.4321 over 50", "n": 3.5, "levels": ["a", "b"]}')
        claimed = pack.claimed_values({"effect": {"value": 0.4321}, "n": {"value": 50.0}, "ne": {"value": None}})
        self.assertEqual(claimed, [0.4321])
        held = sorted(n for n, p in pack.analyst_out_files(d).items() if pack.holds_claimed(p, claimed))
        self.assertEqual(held, ["dump_manifest.json", "dump_one.npy", "dump_scalar.npy", "result_notes.json"])   # the manifest holds the value too
        self.assertFalse(pack.holds_claimed(d / "dump_manifest.json", [0.9]))
        view = pack.manifest_view(json.loads((d / "dump_manifest.json").read_text()))
        self.assertEqual(view, {"files": {"dump_units.npy": {"shape": [50], "dtype": "float64"}},
                                "rows": "one row per id, mean <number> over 50", "levels": ["a", "b"]})
        self.assertEqual(pack.scrub_numbers("mismatch 1.25e-3 vs 3e5 at row 7"), "mismatch <number> vs <number> at row 7")

    def test_5_confirmatory_gets_no_checking_files(self):
        from unittest import mock
        res = {"run": "r-x", "body": json.dumps({"store": str(TMP), "numbers": {}, "files": {}})}
        with mock.patch.object(pack, "mode_of", return_value="confirmatory"):
            self.assertIsNone(pack.analyst_out_context(self.con, "p", res))
        with mock.patch.object(pack, "mode_of", return_value="exploratory"):
            self.assertEqual(pack.analyst_out_context(self.con, "p", res), {"run": "r-x", "missing": True})
            self.assertIsNone(pack.analyst_out_context(self.con, "p", None))


if __name__ == "__main__":
    unittest.main()
