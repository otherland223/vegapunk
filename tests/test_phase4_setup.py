"""The pilot subsample, the DDI codebook without
statistics, the environment built before the first lease.
Run: python3 -m unittest tests.test_phase4_setup  (from the repo root)
"""
import json, os, re, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-p4s-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import data, db  # noqa: E402
from factory.packs.research import pack  # noqa: E402


def make_store(key, n=400):
    root = data.store_dir(key)
    (root / "raw").mkdir(parents=True)
    (root / "raw" / "data.tab").write_text("caseid\tx\n" + "".join(f"{i}\t{i % 5}\n" for i in range(1, n + 1)))
    (root / "catalogue.json").write_text(json.dumps({"key": key, "host": "test", "record": key, "files": [{"name": "data.tab"}]}))
    return root


class Setup4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.connect()

    def test_pilot_subsample_is_stable_and_inside_the_exploration_part(self):
        make_store("pilot-a")
        data.split("pilot-a", {"unit_column": "caseid"}, {"split_ratio": 0.6, "min_units": 50})
        p1 = data.part_path("pilot-a", "explore", [], 200)
        p2 = data.part_path("pilot-a", "explore", [], 200)
        self.assertEqual(p1, p2)
        rows = (p1 / "data.tab").read_text().splitlines()[1:]
        units = {r.split("\t")[0] for r in rows}
        self.assertEqual(len(units), 200)
        explore = {r.split("\t")[0] for r in (data.store_dir("pilot-a") / "split/explore/data.tab").read_text().splitlines()[1:]}
        self.assertTrue(units <= explore)
        self.assertEqual(set(data.pilot_units_of("pilot-a", 200)[1]), units)

    def test_ddi_codebook_loses_its_statistics(self):
        xml = b"""<codeBook xmlns="ddi:codebook:2_5"><dataDscr><var name="risk" ID="v1"><labl>Risk aversion</labl>
        <sumStat type="mean">0.42</sumStat><sumStat type="stdev">0.1</sumStat><valrng><range min="0" max="1"/></valrng>
        <catgry><catValu>1</catValu><labl>yes</labl><catStat type="freq">512</catStat></catgry></var></dataDscr></codeBook>"""
        out = data.strip_ddi_stats(xml).decode()
        self.assertIn("Risk aversion", out)
        self.assertIn("yes", out)
        for gone in ("sumStat", "catStat", "0.42", "512", "valrng"):
            self.assertNotIn(gone, out)

    def test_env_is_built_by_a_command(self):
        lock = TMP / "empty.lock"; lock.write_text("")
        from factory.core import analysis
        info = analysis.ensure_env(lock)
        self.assertTrue(Path(info["venv"], "bin", "python").exists())
        self.assertEqual(analysis.ensure_env(lock), info)   # built once

    def test_a_missing_python_or_uv_is_named(self):
        """A machine without the pinned Python gets one line with the version and the command, no traceback."""
        from factory import cli
        from factory.core import analysis
        lock = TMP / "missing.lock"; lock.write_text("# not built yet\n")
        with mock.patch.object(analysis, "PYTHON_PIN", "3.14.999"), self.assertRaises(SystemExit) as e:
            cli.built_env(lock)
        for part in ("pinned Python 3.14.999 not available", "uv python install 3.14.999"):
            self.assertIn(part, str(e.exception.code))
        with mock.patch.dict(os.environ, PATH=str(TMP / "nothing")), self.assertRaises(SystemExit) as e:
            cli.built_env(lock)
        self.assertIn("needs `uv`", str(e.exception.code))

    def test_the_folders_of_uv_reach_the_runner_and_the_web_pilot(self):
        """uv may keep its Pythons and its cache elsewhere (UV_PYTHON_INSTALL_DIR, UV_CACHE_DIR): every process must look there."""
        from factory.core import runner
        with mock.patch.dict(os.environ, UV_PYTHON_INSTALL_DIR="/x/py", UV_CACHE_DIR="/x/cache"):
            env = runner.agent_env()
        self.assertEqual((env.get("UV_PYTHON_INSTALL_DIR"), env.get("UV_CACHE_DIR")), ("/x/py", "/x/cache"))
        ts = (Path(__file__).resolve().parents[1] / "cp/lib/factory.ts").read_text()
        listed = re.findall(r'"([^"]+)"', re.search(r"const ENV_ALLOW = \[(.*?)\];", ts, re.S)[1])
        self.assertEqual(set(listed) | {"FACTORY_TEST_PROCESS"}, runner.ENV_ALLOW)   # two copies of one list; the page passes every FACTORY_ value


if __name__ == "__main__":
    unittest.main(verbosity=2)
