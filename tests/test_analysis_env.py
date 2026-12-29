"""A project's own analysis environment. Run: python3 -m unittest tests.test_analysis_env"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-ae-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory import cli  # noqa: E402
from factory.core import analysis, db  # noqa: E402
from factory.packs.research import pack  # noqa: E402

OWNER = "owner, relayed by claude from the chat"


class Env(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        d = TMP / "envs" / "lab-2025"   # an environment of the owner, outside the repository
        d.mkdir(parents=True)
        (d / "requirements.lock").write_text("# python: 3.12\nxgboost-cpu==2.1.4\nscikit-learn==1.6.1\n")
        cls.enterClassContext(mock.patch.dict(os.environ, FACTORY_ENVS=str(TMP / "envs")))
        for p, mode in (("e1", "exploratory"), ("e2", "exploratory"), ("e3", "confirmatory")):
            cls.con.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created, kind) VALUES(?,'research',?,'3-design',?,?,?,'project')",
                            (p, p, mode, str(TMP / p), time.time()))

    def choose(self, project, name, writer=OWNER):
        with mock.patch.object(analysis, "ensure_env", return_value={"lock_sha": "x", "python": "3.12.1"}), \
                mock.patch("factory.core.gates.in_agent", return_value=False), \
                mock.patch.object(sys, "argv", ["factory", "analysis-env", project, name, "--source", "test", "--writer", writer]):
            cli.main()

    def test_the_owner_chooses_for_one_exploratory_project(self):
        self.choose("e1", "lab-2025")
        self.assertEqual((pack.env_name(self.con, "e1"), pack.env_name(self.con, "e2")), ("lab-2025", None))
        self.assertEqual(pack.missing_packages(["xgboost", "sklearn"], "lab-2025"), [])
        self.assertEqual(pack.missing_packages(["xgboost", "lightgbm"]), ["lightgbm", "xgboost"])
        self.choose("e1", "default")
        self.assertIsNone(pack.env_name(self.con, "e1"))
        for args in (("e3", "lab-2025"), ("e2", "no-such"), ("e2", "../analysis"), ("e2", "lab-2025", "lab head"), ("zz", "lab-2025")):
            with self.assertRaises(SystemExit):
                self.choose(*args)

    def test_a_confirmatory_project_keeps_the_default(self):
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('e3','analysis_env','3-design',?,?,?)",
                         (json.dumps({"name": "lab-2025"}), OWNER, time.time()))
        self.assertIsNone(pack.env_name(self.con, "e3"))

    def test_the_lock_names_its_python(self):
        self.assertEqual(analysis.lock_python(pack.env_lock("lab-2025")), "3.12")
        self.assertEqual(analysis.lock_python(pack.env_lock()), analysis.PYTHON_PIN)

    def test_a_short_pin_takes_any_patch_release_and_a_full_one_only_itself(self):
        self.assertTrue(analysis.fits("3.12.7", "3.12") and analysis.fits("3.14.8", "3.14.8"))
        self.assertFalse(analysis.fits("3.14.10", "3.14.8") or analysis.fits("3.1.2", "3.12") or analysis.fits(None, "3.12"))


if __name__ == "__main__":
    unittest.main()
