"""an exploratory project on a dataset under DATA_POLICY min_units may split with no holdout.

The data engineer declares `no_holdout: true` in data_units. All units go to exploration, the split records say
`no_holdout` with the unit count, release_confirm and the stage 3 signature refuse such a dataset, a confirmatory
project is refused at the data_units check and at split, and the report gets the runner's line in Summary and Data.
Run: python3 -m unittest tests.test_noholdout  (from the repo root)
"""
import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-noholdout-"))
NOWT = TMP / "nowt"   # an empty worktree: a run that changed no file (a folder that is no worktree is refused)
subprocess.run(["git", "init", "-q", str(NOWT)], check=True)
subprocess.run(["git", "-C", str(NOWT), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "empty"], check=True)
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import data, db, report  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

N_SMALL = 24   # a small dataset of 24 problems


def store(key, n, unitless=0, record=None):
    """A fetched dataset with one person table (n units, two rows each, `unitless` rows without a unit) and a reference table.
    `record` names the deposit (default: the key), so two keys can be two versions of one record."""
    root = data.store_dir(key)
    (root / "raw").mkdir(parents=True)
    rows = "".join(f"q{i:03d}\t{t}\t{(i + t) % 2}\n" for i in range(n) for t in range(2)) + "".join(f"\t9\t1\n" for _ in range(unitless))
    (root / "raw" / "runs.tab").write_text("problem\ttry\tok\n" + rows)
    (root / "raw" / "items.tab").write_text("item\tlabel\na\tone\nb\ttwo\n")
    (root / "catalogue.json").write_text(json.dumps({"key": key, "host": "test", "record": record or key, "files": [{"name": "runs.tab"}, {"name": "items.tab"}]}))
    data.make_read_only(root)
    return root


def units(no_holdout=None, ds="D-small"):
    u = {"id": ds, "unit_column": "problem", "outcome_columns": ["ok"], "reference_tables": ["items.tab"], "reason": "x"}
    return u if no_holdout is None else dict(u, no_holdout=no_holdout)


def ctx(key, u, mode="exploratory"):
    return {"units": [u], "keys": {u["id"]: key}, "policy": pack.DATA_POLICY, "final": [], "mode": mode}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def project(self, pid, mode="exploratory", stage="2-data"):
        cli.cmd_project(self.con, pid, pid, "labN", stage, mode, "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def record(self, pid, kind, body, stage="2-data"):
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, kind, stage, json.dumps(body), "runner", time.time()))



class NoHoldout(Base):
    def test_under_the_minimum_without_the_field_fails_as_before(self):
        store("test-few-v1", N_SMALL)
        for u in (units(), units(no_holdout=False)):
            with self.assertRaises(data.DataError) as e:
                pack.split_task(ctx("test-few-v1", u), TMP / "wt")
            self.assertIn(f"only {N_SMALL} units in 'problem'", str(e.exception))
        why = pack.split_reason(f"DataError: {e.exception}")
        self.assertIn("no_holdout: true", why)
        self.assertFalse((data.store_dir("test-few-v1") / "split").exists())

    def test_exploratory_split_has_no_confirmation_part(self):
        root = store("test-nh-v1", N_SMALL, unitless=3)
        out = pack.split_task(ctx("test-nh-v1", units(True)), TMP / "wt")
        pub, priv = out["datasets"][0]["public"], out["datasets"][0]["private"]
        self.assertEqual((pub["no_holdout"], pub["units"], pub["ratio"]), (True, N_SMALL, 1.0))
        self.assertEqual((priv["no_holdout"], priv["units"]), (True, N_SMALL))
        self.assertIn("no holdout", pub["rule"])
        t = next(x for x in pub["tables"] if x["file"] == "runs.tab")
        self.assertEqual((t["units_explore"], t["units_confirm"], t["rows_confirm"], t["rows_explore"], t["rows_without_unit"]),
                         (N_SMALL, 0, 0, 2 * N_SMALL + 3, 3))
        self.assertFalse((root / "split" / "confirm").exists())
        self.assertFalse(any("confirm_sha256" in x for x in priv["tables"]))
        self.assertEqual(len((root / "split" / "explore" / "runs.tab").read_text().splitlines()), 2 * N_SMALL + 3 + 1)
        self.assertTrue(data.is_no_holdout("test-nh-v1"))
        # a reuse keeps the record, and must name the same declaration (never silent)
        again = pack.split_task(ctx("test-nh-v1", units(True, ds="D-again")), TMP / "wt")["datasets"][0]["public"]
        self.assertTrue(again["reused"] and again["no_holdout"])
        with self.assertRaises(data.DataError) as e:
            pack.split_task(ctx("test-nh-v1", units()), TMP / "wt")
        self.assertIn("already split with no_holdout true", str(e.exception))
        self.assertEqual(pack.split_reason(f"DataError: {e.exception}"),
                         "the dataset is already split with no_holdout true: declare no_holdout true to reuse it")
        # every confirmatory path refuses it: release_confirm, the views, the sign check
        with self.assertRaises(data.DataError) as e:
            data.release_confirm(self.con, "any-project", "test-nh-v1")
        self.assertIn("no holdout", str(e.exception))
        for call in (lambda: data.part_path("test-nh-v1", "confirm", con=self.con, project="any-project"),
                     lambda: data.view(self.con, "test-nh-v1", "confirm", "any-project", None)):
            with self.assertRaises(data.DataError):
                call()
        self.assertEqual(data.part_path("test-nh-v1", "explore"), root / "split" / "explore")

    def test_confirmatory_project_is_refused(self):
        store("test-conf-v1", N_SMALL)
        with self.assertRaises(data.DataError) as e:
            pack.split_task(ctx("test-conf-v1", units(True), mode="confirmatory"), TMP / "wt")
        self.assertIn("refused in a confirmatory project", str(e.exception))
        self.assertFalse((data.store_dir("test-conf-v1") / "split").exists())
        self.assertIn("no holdout is refused in a confirmatory project", pack.split_reason(f"DataError: {e.exception}"))
        # an exploratory project split it: a confirmatory project cannot reuse that split
        pack.split_task(ctx("test-conf-v1", units(True)), TMP / "wt")
        for u in (units(True), units()):
            with self.assertRaises(data.DataError):
                pack.split_task(ctx("test-conf-v1", u, mode="confirmatory"), TMP / "wt")
        # the data_units check refuses the field in a confirmatory project, not in an exploratory one
        out = {"handoff": "x", "notes_file": "data/plans/D-small-units.md", "datasets": [units(True)]}
        task = {"id": 0, "type": "data_units", "stage": "2-data", "input": "{}"}
        conf = pack.check_output(self.con, self.project("nh-conf", "confirmatory"), task, out, str(NOWT))
        expl = pack.check_output(self.con, self.project("nh-expl"), task, out, str(NOWT))
        self.assertTrue(any("no_holdout is for exploratory projects only" in x for x in conf), conf)
        self.assertFalse(any("no_holdout" in x for x in expl), expl)
        # the stage 3 signature of a confirmatory project bound to such a dataset is refused
        p = self.project("nh-sign", "confirmatory", stage=pack.PREREG_STAGE)
        self.record("nh-sign", "split", {"id": "D-small", **json.loads(data.store_dir("test-conf-v1").joinpath("split", "meta.json").read_text())["public"]})
        refused = pack.signable(self.con, p, pack.PREREG_STAGE, "prereg", "approve")
        self.assertTrue(any("split with no holdout" in x for x in refused), refused)

    def test_at_or_above_the_minimum_the_field_is_refused(self):
        m = pack.DATA_POLICY["min_units"]
        store("test-big-v1", m)
        with self.assertRaises(data.DataError) as e:
            pack.split_task(ctx("test-big-v1", units(True)), TMP / "wt")
        self.assertIn(f"has {m} units, at least the minimum {m}", str(e.exception))
        self.assertEqual(pack.split_reason(f"DataError: {e.exception}"),
                         "no_holdout is declared but the dataset has enough units for a split: remove it")
        self.assertFalse((data.store_dir("test-big-v1") / "split").exists())
        pub = pack.split_task(ctx("test-big-v1", units(False)), TMP / "wt")["datasets"][0]["public"]   # false: a normal split
        self.assertNotIn("no_holdout", pub)
        self.assertTrue((data.store_dir("test-big-v1") / "split" / "confirm").exists())
        self.assertFalse(data.is_no_holdout("test-big-v1"))

    def test_report_has_the_no_holdout_line(self):
        store("test-rep-v1", N_SMALL)
        pub = pack.split_task(ctx("test-rep-v1", units(True)), TMP / "wt")["datasets"][0]["public"]
        p = self.project("nh-rep", stage="8-writing")
        self.record("nh-rep", "split", {"id": "D-small", **pub})
        rc = pack.report_context(self.con, p)
        line = rc["no_holdout_line"]
        self.assertIn(f"No holdout: D-small has {N_SMALL} units, all used for exploration", line)
        self.assertIn(line, rc["limitations"]); self.assertIn(line, rc["data"])
        draft = ("# Report\n\n## Summary\nIt was found {{claim:C1}}.\n\n## Question\nq\n\n## Data\nversion one\n\n## Method\nm\n\n"
                 "## Results\nThe mean was {{num:mean_choice}} {{claim:C1}}.\n\n## Limitations\nl\n\n## Discussion\nexploratory\n")
        wt = TMP / "wt-rep"
        (wt / "analysis").mkdir(parents=True)
        (wt / "analysis" / "report.md").write_text(draft)
        bctx = {"mode": "exploratory", "draft": "analysis/report.md", "numbers": {"mean_choice": ["r1", 0.5], "r1:mean_choice": 0.5},
                "claims": {"C1": {"id": "C1", "strength": "moderate", "number_refs": ["r1:mean_choice"]}}, "sources": {},
                "registry": {}, "deviations": [], "attempts": {}, "limitations": rc["limitations"], "data": rc["data"], "env": {},
                "summary_line": "", "no_holdout_line": line}
        pack.build_report_task(bctx, wt)
        secs = report.sections((wt / pack.REPORT_OUT).read_text())
        self.assertEqual(secs["Summary"].splitlines()[0], f"*{line}*")
        self.assertEqual(secs["Data"].splitlines()[0], f"*{line}*")
        # an exploratory project on a normal split has no line
        self.assertEqual(pack.report_context(self.con, self.project("nh-none", stage="8-writing"))["no_holdout_line"], "")
        self.assertEqual(report.with_section_line("# T\n\n## Data\nd\n", "Data", ""), "# T\n\n## Data\nd\n")
        with self.assertRaises(report.ReportError):
            report.with_section_line("# T\n\n## Summary\ns\n", "Data", line)


class NoHoldoutFixes(Base):
    """The fixes of the review."""

    def test_two_versions_of_one_record(self):
        store("test-rec-v1", N_SMALL, record="rec-two")
        store("test-rec-v2", pack.DATA_POLICY["min_units"] + 10, record="rec-two")
        pub1 = pack.split_task(ctx("test-rec-v1", units(True)), TMP / "wt")["datasets"][0]["public"]
        mark = data.no_holdout_mark(data.seed_key("test", "rec-two"))
        self.assertTrue(mark.exists())
        self.assertEqual(json.loads(mark.read_text())["keys"], {"test-rec-v1": N_SMALL})
        # the confirmatory split of the later, larger version is refused before any split is made
        with self.assertRaises(data.DataError) as e:
            pack.split_task(ctx("test-rec-v2", units(), mode="confirmatory"), TMP / "wt")
        self.assertIn("refused in a confirmatory project", str(e.exception))
        self.assertFalse((data.store_dir("test-rec-v2") / "split").exists())
        # an exploratory project may split it normally, but its confirmation part is never released
        pub2 = pack.split_task(ctx("test-rec-v2", units()), TMP / "wt")["datasets"][0]["public"]
        self.assertNotIn("no_holdout", pub2)
        self.assertFalse(data.is_no_holdout("test-rec-v2"))
        self.assertTrue(data.holdout_burned("test-rec-v2"))
        with self.assertRaises(data.DataError) as e:
            data.release_confirm(self.con, "any-project", "test-rec-v2")
        self.assertIn("another version of its record", str(e.exception))
        with self.assertRaises(data.DataError):
            pack.split_task(ctx("test-rec-v2", units(), mode="confirmatory"), TMP / "wt")   # a reuse is refused too
        p = self.project("nh-v2-sign", "confirmatory", stage=pack.PREREG_STAGE)
        self.record("nh-v2-sign", "split", {"id": "D-small", **pub2})
        refused = pack.signable(self.con, p, pack.PREREG_STAGE, "prereg", "approve")
        self.assertTrue(any("another version of its record" in x for x in refused), refused)
        # the report line names only the split that has no holdout
        q = self.project("nh-v2-rep", stage="8-writing")
        self.record("nh-v2-rep", "split", {"id": "D-small", **pub2})
        self.assertEqual(pack.no_holdout_line(self.con, "nh-v2-rep"), "")
        self.assertTrue(pub1["no_holdout"])

    def test_no_holdout_needs_exactly_exploratory(self):
        store("test-nomode-v1", N_SMALL)
        for mode in (None, "", "Exploratory"):
            c = ctx("test-nomode-v1", units(True), mode=mode)
            if mode is None:
                del c["mode"]
            with self.assertRaises(data.DataError) as e:
                pack.split_task(c, TMP / "wt")
            self.assertIn("no holdout is refused", str(e.exception))
        self.assertFalse((data.store_dir("test-nomode-v1") / "split").exists())
        pack.split_task(ctx("test-nomode-v1", units(True)), TMP / "wt")
        c = ctx("test-nomode-v1", units(True)); del c["mode"]
        with self.assertRaises(data.DataError):   # a reuse with no mode is refused as well
            pack.split_task(c, TMP / "wt")

    def test_amendment_and_relabelled_card_are_refused(self):
        store("test-amend-v1", N_SMALL)
        pub = pack.split_task(ctx("test-amend-v1", units(True)), TMP / "wt")["datasets"][0]["public"]
        p = self.project("nh-amend", "confirmatory", stage="5-analysis")
        self.record("nh-amend", "split", {"id": "D-small", **pub})
        refused = pack.signable(self.con, p, "5-analysis", "amendment", "approve")
        self.assertTrue(any("split with no holdout" in x for x in refused), refused)
        # an exploratory project whose card is relabelled confirmatory after the split
        q = self.project("nh-relabel", stage=pack.PREREG_STAGE)
        self.record("nh-relabel", "split", {"id": "D-small", **pub})
        self.assertEqual(pack.signable(self.con, q, pack.PREREG_STAGE, "prereg", "approve"),
                         ["signed statements are for confirmatory projects: exploratory owner gates keep the old rule"])
        self.record("nh-relabel", "card", {"id": "C1", "mode": "confirmatory"}, stage="0-question")
        refused = pack.signable(self.con, q, pack.PREREG_STAGE, "prereg", "approve")
        self.assertTrue(any("split with no holdout" in x for x in refused), refused)
        out = {"handoff": "x", "notes_file": "data/plans/D-small-units.md", "datasets": [units(True)]}
        task = {"id": 0, "type": "data_units", "stage": "2-data", "input": "{}"}
        self.assertTrue(any("exploratory projects only" in x for x in pack.check_output(self.con, q, task, out, str(NOWT))))

    def test_line_reason_rows_without_unit_and_unit_fallback(self):
        store("test-line-v1", N_SMALL, unitless=3)
        pub = pack.split_task(ctx("test-line-v1", units(True)), TMP / "wt")["datasets"][0]["public"]
        self.project("nh-line", stage="8-writing")
        self.record("nh-line", "data_units", {"datasets": [dict(units(True), reason="24 problems; a trajectory would leak")]})
        bare = {k: v for k, v in pub.items() if k not in ("units", "tables")}   # an older split record without the count
        self.record("nh-line", "split", {"id": "D-small", **bare})
        line = pack.no_holdout_line(self.con, "nh-line")
        self.assertIn(f"D-small has {N_SMALL} units, all used for exploration (3 rows have no unit id and are kept)", line)
        self.assertIn("reason given: 24 problems; a trajectory would leak", line)
        self.assertIn("in-sample", line)
        self.assertNotIn("None", line)

    def test_critic_item_and_in_sample_claims(self):
        store("test-crit-v1", N_SMALL)
        pub = pack.split_task(ctx("test-crit-v1", units(True)), TMP / "wt")["datasets"][0]["public"]
        p = self.project("nh-crit")
        self.record("nh-crit", "split", {"id": "D-small", **pub})
        task = {"id": 0, "type": "critic", "stage": "2-data", "input": "{}"}
        crit = {"handoff": "x", "verdict": "ACCEPT", "findings": [], "strongest_alternative": "x", "body_md": "fine"}
        self.assertTrue(any("No holdout check D-small" in x for x in pack.check_output(self.con, p, task, crit, str(NOWT))))
        crit["body_md"] = "No holdout check D-small: the problem is the unit of the card, the reason holds."
        self.assertFalse(any("No holdout" in x for x in pack.check_output(self.con, p, task, crit, str(NOWT))))
        prompt, _ = pack.build_prompt(self.con, p, task, {})
        self.assertIn('"no_holdout_check"', prompt)
        # stage 6: the claims step and its critic see the line, each claim says in-sample
        q = self.project("nh-claims", stage="6-claims")
        self.record("nh-claims", "split", {"id": "D-small", **pub})
        for tt in ("interpret", "critic"):
            prompt, _ = pack.build_prompt(self.con, q, {"id": 0, "type": tt, "stage": "6-claims", "input": "{}"}, {})
            self.assertIn("No holdout: D-small", prompt)
        claim = {"id": "C1", "text": "t", "claim_kind": "effect", "evidence_class": "INFERENCE", "number_refs": [], "caveats": [],
                 "strength_proposed": "weak"}
        itask = {"id": 0, "type": "interpret", "stage": "6-claims", "input": "{}"}
        probs = pack.check_output(self.con, q, itask, {"handoff": "x", "claims": [claim]}, str(NOWT))
        self.assertTrue(any('add a caveat that says "in-sample"' in x for x in probs), probs)
        claim["caveats"] = ["In-sample: all 24 problems were explored"]
        probs = pack.check_output(self.con, q, itask, {"handoff": "x", "claims": [claim]}, str(NOWT))
        self.assertFalse(any("in-sample" in x for x in probs), probs)


if __name__ == "__main__":
    unittest.main()
