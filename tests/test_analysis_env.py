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
        for p, mode in (("e1", "exploratory"), ("e2", "exploratory"), ("e3", "confirmatory")):
            cls.con.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created, kind) VALUES(?,'research',?,'3-design',?,?,?,'project')",
                            (p, p, mode, str(TMP / p), time.time()))

    def choose(self, project, name, writer=OWNER):
        with mock.patch.object(analysis, "ensure_env", return_value={"lock_sha": "x", "python": "3.12.1"}), \
                mock.patch("factory.core.gates.in_agent", return_value=False), \
                mock.patch.object(sys, "argv", ["factory", "analysis-env", project, name, "--source", "test", "--writer", writer]):
            cli.main()

    def test_the_owner_chooses_for_one_exploratory_project(self):
        self.choose("e1", "example-18")
        self.assertEqual((pack.env_name(self.con, "e1"), pack.env_name(self.con, "e2")), ("example-18", None))
        self.assertEqual(pack.missing_packages(["xgboost", "sklearn", "mne", "pycatch22"], "example-18"), [])
        self.assertEqual(pack.missing_packages(["xgboost", "mne"]), ["mne", "xgboost"])
        self.choose("e1", "default")
        self.assertIsNone(pack.env_name(self.con, "e1"))
        for args in (("e3", "example-18"), ("e2", "no-such"), ("e2", "../analysis"), ("e2", "example-18", "lab head"), ("zz", "example-18")):
            with self.assertRaises(SystemExit):
                self.choose(*args)

    def test_a_confirmatory_project_keeps_the_default(self):
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('e3','analysis_env','3-design',?,?,?)",
                         (json.dumps({"name": "example-18"}), OWNER, time.time()))
        self.assertIsNone(pack.env_name(self.con, "e3"))

    def test_the_lock_names_its_python(self):
        self.assertEqual(analysis.lock_python(pack.env_lock("example-18")), "3.12")
        self.assertEqual(analysis.lock_python(pack.env_lock()), analysis.PYTHON_PIN)


if __name__ == "__main__":
    unittest.main()
