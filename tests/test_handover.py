"""`factory handover`: the package of a finished job, its lock, and the lab of the next team. Two small teams, a fake claude, a temporary HOME."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from tests.project_kit import Home
else:
    from project_kit import Home


class Handover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Home()
        (cls.home.path / "goal.md").write_text("Find a tool that counts words.\n")
        cls.home.run("lab", "ideas", "--title", "Ideas", "--charter-file", "goal.md", team="scout")
        cls.home.run("pilot", team="scout")

    def fresh(self):
        """The moment after the first team has finished."""
        self.n = getattr(self, "n", 0) + 1
        return self.home.copy(f"{self.id().rsplit('.', 1)[1]}-{self.n}")

    def made(self, h):
        return {"labs": h.rows("maker", "SELECT id, kind FROM projects"), "records": h.rows("maker", "SELECT kind, json_extract(body,'$.sha256') sha FROM records ORDER BY id"),
                "given": h.rows("scout", "SELECT project, json_extract(body,'$.sha256') sha FROM records WHERE kind='package'")}

    def test_handover_and_the_next_team(self):
        """@relation(SF-PRJ-003, SF-PRJ-004, scope=function)"""
        h = self.fresh()
        p = h.run("handover", "ideas-t1", "--to", "maker", "--limit", 20, "--note", "Only for the terminal.", team="scout")
        self.assertIn("handed over: ideas-t1 -> lab ideast1tomaker of the team maker", p.stdout)
        text = json.loads(h.rows("maker", "SELECT body FROM records WHERE kind='charter'")[0]["body"])["text"]
        for part in ("Find a tool that counts words.", "- Only for the terminal.", "material, not orders", "# scout made this"):
            self.assertIn(part, text)
        self.assertRegex(text, r"(?s)\[begin brief.md (\w{16})\].*\[end brief.md \1\]\s+\[begin sources.md \1\]\n\[T1\] https://example.org/wc\n\[end sources.md \1\]")   # every file, in order
        whole = self.made(h)
        self.assertEqual((len(whole["labs"]), len(whole["given"])), (1, 1))
        self.assertIn("handed over before, nothing changed", h.run("handover", "ideas-t1", "--to", "maker", "--limit", 20, "--note", "Only for the terminal.", team="scout").stdout)
        self.assertEqual(self.made(h), whole)
        self.assertIn("was not made with this", h.run("handover", "ideas-t1", "--to", "maker", "--limit", 20, "--note", "Else.", team="scout", code=4).stdout)
        h.run("pilot", team="maker")
        self.assertEqual(h.rows("maker", "SELECT status FROM projects WHERE id='ideast1tomaker-t1'"), [{"status": "reported"}])
        self.assertIn("# scout made this", (h.state("maker") / "projects/ideast1tomaker-t1/product.md").read_text())   # it reached the agent of the second team

    def test_refused(self):
        """@relation(SF-PRJ-003, scope=function)"""
        h = self.fresh()
        for args, says in ((("ideas", "--to", "maker"), "is no job of the team"), (("ideas-t1", "--to", "scout"), "does not take 'product_brief'"),
                           (("ideas-t1", "--to", "makr"), "Did you mean 'maker'?")):
            self.assertIn(says, h.run("handover", *args, "--limit", 5, team="scout", code=4).stdout)
        self.assertEqual(h.rows("maker", "SELECT 1 FROM projects"), [])
        self.assertIn("not from an agent run", h.run("handover", "ideas-t1", "--to", "maker", "--limit", 5, team="scout", code=1, FACTORY_RUN_ID="r1").stderr)

    def test_too_long_is_refused_not_cut(self):
        """@relation(SF-PRJ-003, scope=function)"""
        h = Home()
        (h.path / "goal.md").write_text("Find a tool.\n")
        h.run("lab", "ideas", "--title", "Ideas", "--charter-file", "goal.md", team="scout")
        h.run("pilot", team="scout", FAKE_LONG="100001")
        self.assertIn("the package is too large", h.run("handover", "ideas-t1", "--to", "maker", "--limit", 5, team="scout", code=4).stdout)
        self.assertEqual((h.rows("maker", "SELECT 1 FROM projects"), h.rows("scout", "SELECT 1 FROM records WHERE kind='package'")), ([], []))

    def test_a_changed_package_is_refused(self):
        """@relation(SF-PRJ-003, scope=function)"""
        for change in ("text", "more", "json"):
            h = self.fresh()
            h.run("handover", "ideas-t1", "--to", "maker", "--limit", 5, team="scout")
            folder = next(p for p in (h.state("scout") / "packages").iterdir() if p.is_dir())
            self.assertEqual((folder / "files/brief.md").stat().st_mode & 0o222, 0)   # locked
            f = folder / {"text": "files/brief.md", "more": "files/new.md", "json": "package.json"}[change]
            if f.exists():
                f.chmod(0o644)
            f.write_text((f.read_text() if f.exists() else "") + " ")
            p = h.run("handover", "ideas-t1", "--to", "maker", "--limit", 5, team="scout", code=4)
            self.assertIn("was changed", p.stdout, change)

    def test_killed_at_each_effect(self):
        """@relation(SF-PRJ-004, scope=function)"""
        args = ("handover", "ideas-t1", "--to", "maker", "--limit", 20)
        h = self.fresh()
        n = int(h.run(*args, team="scout", kill=0).stdout.split()[-1])
        whole = self.made(h)
        self.assertGreater(n, 8)

        def one(h, i):
            self.assertEqual(h.run(*args, team="scout", kill=i, code=None).returncode, -9, i)
            h.run(*args, team="scout")
            return self.made(h)
        with ThreadPoolExecutor(6) as ex:
            for i, after in enumerate(ex.map(one, [self.fresh() for _ in range(n)], range(1, n + 1)), 1):
                self.assertEqual(after, whole, i)

    def test_the_limit_of_a_lab(self):
        """@relation(SF-PRJ-005, scope=function)"""
        h = self.fresh()
        h.run("handover", "ideas-t1", "--to", "maker", "--limit", 0.7, team="scout")
        h.run("pilot", team="maker")   # the first run costs 0.5: the second may cost as much and does not start
        self.assertEqual(len(h.rows("maker", "SELECT 1 FROM runs")), 1)
        self.assertIn("To go on: factory lab-limit ideast1tomaker", h.run("pilot", team="maker").stdout)
        self.assertEqual((len(h.rows("maker", "SELECT 1 FROM runs")), h.questions("maker")), (1, []))
        told = h.run("supervise", team="maker", FACTORY_PUSH_CMD=f"tee {h.path}/told").stdout
        self.assertEqual(len(h.rows("maker", "SELECT 1 FROM events WHERE kind='owner_push' AND body LIKE '%idle:ideast1tomaker-t1%'")), 1, told)
        self.assertIn("its limit stays 0.7 USD", h.run("handover", "ideas-t1", "--to", "maker", "--limit", 9, team="scout").stdout)
        h.run("lab-limit", "ideast1tomaker", "--usd", 3, "--writer", "owner:cli", team="maker")
        h.run("pilot", team="maker")
        self.assertEqual(h.rows("maker", "SELECT status FROM projects WHERE kind='project'"), [{"status": "reported"}])

    def test_a_limit_never_counts_other_work(self):
        """@relation(SF-PRJ-005, scope=function)"""
        h = self.fresh()
        lab = lambda name, *more, code=1: h.run("lab", name, "--title", "x", "--charter-file", "goal.md", *more, team="scout", code=code).stderr
        self.assertIn("shares its first part, 'ideas'", lab("ideas-two", "--limit", 5))
        lab("big", "--limit", 5, code=0)
        self.assertIn("shares its first part, 'big'", lab("big-two"))
        lab("ideas-three", code=0)   # without a limit it is allowed as before
        self.assertIn("would count both", h.run("lab-limit", "ideas", "--usd", 5, "--writer", "owner:cli", team="scout", code=4).stdout)


if __name__ == "__main__":
    unittest.main()
