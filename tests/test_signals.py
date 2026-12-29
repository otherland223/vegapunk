"""Persons named in file names, raw recordings per person, and records that were fetched in part."""
import json, os, struct, sys, tempfile, unittest, urllib.error
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp(prefix="factory-signals-", dir=os.environ.get("FACTORY_TEST_TMP") or None)
os.environ.setdefault("FACTORY_STATE", TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from factory.core import data          # noqa: E402

POLICY = {"split_ratio": 0.5, "min_units": 50}
RX = r"(?P<participant_id>[^\W_]+-\d+)"
SIG = {"files": ["*_eeg.set", "*_eeg.fdt"], "file_regex": RX}


def store(key, persons, record="rec", table=True):
    root = data.store_dir(key)
    (root / "raw").mkdir(parents=True)
    names = []
    for i in persons:
        for n in (f"sub-{i:03d}__eeg__run-1_eeg.set", f"sub-{i:03d}__eeg__run-1_eeg.fdt"):
            (root / "raw" / n).write_text(f"{key} {n}"); names.append(n)
    if table:
        (root / "raw" / "people.tsv").write_text("participant_id\tx\n" + "".join(f"sub-{i:03d}\t{i}\n" for i in persons)); names.append("people.tsv")
    (root / "raw" / "group.set").write_text("nobody"); names.append("group.set")
    (root / "catalogue.json").write_text(json.dumps({"key": key, "host": "test", "record": record, "files": [{"name": n} for n in names],
                                                     "tables": {"people.tsv": {"columns": ["participant_id", "x"]}}}))
    data.make_read_only(root)
    return root


LISTED = {}   # record -> persons the host lists (default: more than were fetched)


def host_names(cat):
    return [f"sub-{i:03d}__eeg__run-1_eeg.set" for i in LISTED.get(cat["record"], range(500))]


data.host_names = host_names


def units(**k):
    return {"unit_column": "participant_id", "outcome_columns": [], "reference_tables": [], **k}


def people(root, part):
    return {l.split("\t")[0] for l in (root / "split" / part / "people.tsv").read_text().splitlines()[1:]}


def persons(d):
    return {f.name[:7] for f in d.iterdir()}


class Signals(unittest.TestCase):
    def test_exploration_persons_only(self):
        root = store("sig-a", range(80), "a")
        pub, _ = data.split("sig-a", units(signals=SIG), POLICY)
        ex = root / "split" / "explore"
        self.assertEqual(persons(ex / "signals"), people(root, "explore"))
        self.assertFalse(persons(ex / "signals") & people(root, "confirm"))
        self.assertFalse((root / "split" / "confirm" / "signals").exists())
        self.assertEqual(pub["signals"]["files_kept_back"], 2 * len(people(root, "confirm")))
        self.assertNotIn("group.set", {f.name for f in (ex / "signals").iterdir()})
        self.assertNotIn("sub-0", json.dumps(pub))   # no person id in the public record
        with self.assertRaisesRegex(data.DataError, "already split with signals"):
            data.split("sig-a", units(), POLICY)

    def test_views_keep_the_rule(self):
        root = store("sig-b", range(80), "b")
        data.split("sig-b", units(signals=SIG), POLICY)
        v = data.part_path("sig-b", "explore", ["x"], 5)
        self.assertEqual(len(persons(v / "signals")), 5)
        self.assertEqual((v / "people.tsv").read_text().splitlines()[0], "participant_id")
        self.assertEqual(persons(v / "signals"), {l for l in (v / "people.tsv").read_text().splitlines()[1:]})

    def test_recordings_without_a_table(self):
        store("sig-c", range(8), "c", table=False)
        pub, _ = data.split("sig-c", units(no_holdout=True, part_only=True, signals=SIG), POLICY)
        self.assertEqual((pub["units"], pub["signals"]["units_explore"]), (8, 8))

    def test_ids_that_do_not_fit(self):
        store("sig-d", range(80), "d")
        with self.assertRaisesRegex(data.DataError, "written differently"):
            data.split("sig-d", units(signals=dict(SIG, file_regex=r"b-(?P<participant_id>\d+)")), POLICY)
        self.assertTrue(data.signal_problems("sig-d", dict(SIG, file_regex=r"(?P<who>\w+)"), "participant_id"))
        self.assertTrue(data.signal_problems("sig-d", dict(SIG, files=["*.edf"]), "participant_id"))
        self.assertEqual(data.signal_problems("sig-d", SIG, "participant_id"), [])


class PartOnly(unittest.TestCase):
    def test_seen_persons_never_reach_a_confirmation_part(self):
        store("part-1", range(8), "p")
        pub, _ = data.split("part-1", units(no_holdout=True, part_only=True, signals=SIG), POLICY)
        self.assertTrue(pub["part_only"] and pub["no_holdout"])
        self.assertFalse(data.no_holdout_mark(data.seed_key("test", "p")).exists())   # the rest of the record stays usable
        self.assertTrue(data.holdout_burned("part-1"))
        full = store("part-2", range(80), "p")
        self.assertFalse(data.holdout_burned("part-2"))
        data.split("part-2", units(), POLICY)
        self.assertLessEqual({f"sub-{i:03d}" for i in range(8)}, people(full, "explore"))

    def test_other_ids_are_refused(self):
        store("part-3", range(8), "q")
        data.split("part-3", units(no_holdout=True, part_only=True, signals=SIG), POLICY)
        store("part-4", range(100, 180), "q")
        with self.assertRaisesRegex(data.DataError, "explored before under ids"):
            data.split("part-4", units(), POLICY)

    def test_a_split_made_before_is_not_released(self):
        store("part-5", range(80), "r"); data.split("part-5", units(), POLICY)
        store("part-6", range(8), "r"); data.split("part-6", units(no_holdout=True, part_only=True, signals=SIG), POLICY)
        self.assertNotEqual(data.seen_units("test-r")[1], json.loads((data.store_dir("part-5") / "split" / "meta.json").read_text())["private"]["seen_sha256"])

    def test_part_only_needs_no_holdout(self):
        store("part-7", range(8), "s")
        with self.assertRaisesRegex(data.DataError, "goes with no_holdout"):
            data.split("part-7", units(part_only=True), POLICY)


    def test_all_persons_fetched_is_no_part(self):
        LISTED["u"] = range(8)
        store("part-8", range(8), "u")
        with self.assertRaisesRegex(data.DataError, "no person of the record was left out"):
            data.split("part-8", units(no_holdout=True, part_only=True, signals=SIG), POLICY)

    def test_another_unit_column_is_refused_and_an_old_split_is_burned(self):
        store("part-9", range(80), "v"); data.split("part-9", units(), POLICY)
        self.assertFalse(data.holdout_burned("part-9"))
        store("part-10", range(8), "v")
        data.mark_seen("test-v", "session", {"1"})
        self.assertTrue(data.holdout_burned("part-9"))
        store("part-11", range(80), "v")
        with self.assertRaisesRegex(data.DataError, "another unit column"):
            data.split("part-11", units(), POLICY)


class Leaks(unittest.TestCase):
    def raw(self, key, names):
        root = store(key, range(80), key); os.chmod(root / "raw", 0o755)
        for n in names:
            (root / "raw" / n).write_text("x")
        return root

    def test_tables_and_archives_are_no_recordings(self):
        self.raw("leak-1", ["sub-001_all.tsv", "sub-001.zip"])
        got = data.signal_units(data.store_dir("leak-1"), dict(SIG, files=["*"]), "participant_id")
        self.assertFalse([n for n in got if n.endswith((".tsv", ".zip"))])

    def test_two_persons_in_one_name(self):
        self.raw("leak-2", ["sub-001_sub-079_eeg.set"])
        self.assertIn("more than one unit", str(data.signal_problems("leak-2", SIG, "participant_id")))

    def test_slow_pattern_ends(self):
        self.raw("leak-3", ["a" * 60 + "!_eeg.set"])
        with mock.patch.object(data, "REGEX_HOST_S", 1):
            self.assertIn("needs more than", str(data.signal_problems("leak-3", dict(SIG, file_regex=r"^(?P<participant_id>(?:\w+)+)$"), "participant_id")))

    def test_no_person_in_the_hashes(self):
        from factory.core import analysis
        root = store("leak-4", range(80), "leak-4"); data.split("leak-4", units(signals=SIG), POLICY)
        h = analysis.input_hashes({"d": root / "split" / "explore"})
        self.assertEqual(sorted(h), ["d/people.tsv", "d/signals/"])

    def test_refusals_reach_the_fix_round_without_details(self):
        from factory.packs.research import pack
        for m in ("the signals pattern finds more than one unit in one file name: x", "a table that `files` matches does not name its person: x",
                  "part_only is declared, but no person of the record was left out of the fetch"):
            self.assertNotIn("failed a runner check", pack.split_reason(m))


class Spec(unittest.TestCase):
    def test_own_tables_and_value_regex(self):
        store("spec-1", range(3), "t")
        root = data.store_dir("spec-1"); os.chmod(root, 0o755); (root / "schema").mkdir(); (root / "schema" / "schema.json").write_text('{"files": []}')
        r = {"format": "table", "files": "*.tsv", "records": "events", "children": [], "fields": [], "own_tables": True}
        self.assertEqual(data.spec_problems("spec-1", dict(r, value_field="participant_id", value_regex=r"^(?P<who>\w+)-"), "who"), [])
        self.assertIn("does not name its person", str(data.spec_problems("spec-1", dict(r, file_regex=RX), "participant_id")))   # people.tsv names nobody
        self.assertEqual(data.spec_problems("spec-1", dict(r, value_field="x", value_regex=r"^(?P<who>\w+)_"), "who"), [])
        self.assertTrue(data.spec_problems("spec-1", dict(r, value_field="nope", value_regex=r"^(?P<who>\w+)_"), "who"))
        self.assertTrue(data.spec_problems("spec-1", dict(r, value_regex=r"^(?P<who>\w+)_"), "who"))


class Downloads(unittest.TestCase):
    def test_dropped_connection_is_tried_again(self):
        n = []
        def once(*a, **k):
            n.append(1)
            if len(n) < 3:
                raise urllib.error.URLError("reset")
            return "file"
        with mock.patch.object(data, "download_once", once), mock.patch.object(data, "DOWNLOAD_WAITS", (0, 0, 0)):
            self.assertEqual(data.download("u", "d", "b", None), "file")
            n.clear()
            with mock.patch.object(data, "download_once", mock.Mock(side_effect=data.DataError("host answered 404"))) as m:
                self.assertRaises(data.DataError, data.download, "u", "d", "b", None)
                self.assertEqual(m.call_count, 1)


if __name__ == "__main__":
    unittest.main()
