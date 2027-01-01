"""The findings of the second review of the self-run change: git in its own sandbox, walks that fail closed, output folders
no sandboxed code can prepare, limits, and conflicts that are never lost (no claude, no network)."""
import json, os, subprocess, sys, tempfile, time, types, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_software_selfrun as S  # noqa: E402
from test_software_review import tmp  # noqa: E402
from test_software_units import BASE, build_ledger, repo  # noqa: E402
from factory.core import db, runner, sandbox  # noqa: E402
from factory.packs.software import build, pack, trace  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TT = {"schema": {}, "scope": ["**"]}


def linked(files):
    """A main repo and a run's worktree of it."""
    main = repo(files)
    for k in ("name", "email"):
        subprocess.run(["git", "-C", str(main), "config", f"user.{k}", "t"], check=True)
    wt = tmp("wt") / "w"
    subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", "-b", "run", str(wt)], check=True)
    return main, wt


def head(d):
    return subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()


def state(d):
    """The main repo's git folder without its objects and the worktree's index: what no git call on a worktree may change."""
    g = Path(d) / ".git"
    return {str(f.relative_to(g)): f.read_bytes() for f in g.rglob("*") if f.is_file() and "objects" not in f.parts and f.name != "index"}


class GitBox(unittest.TestCase):
    def test_a_filter_that_fires_reaches_nothing(self):
        """The config names a filter that tries the host, the home, the network and the git folder it works on.
        @relation(SF-SAF-003, scope=function)"""
        main, wt = linked({"a.txt": "a\n"})
        out, home = tmp("mark"), Path(tempfile.mkdtemp(prefix="ran-home-", dir=Path.home() / ".cache/factory-test-tmp"))
        script = (f"touch {out}/ran; touch {home}/ran-home; echo '[core]' >> {main}/.git/config; echo x > {main}/.git/hooks/post-merge; "
                  f"echo x > {main}/.git/refs/heads/evil; rm -rf {main}/.git/objects/??; echo x > {wt}/.git; echo x > {wt}/planted; "
                  "(cat /etc/hostname; ls /sys/class/net; env) > /dev/null; cat")
        subprocess.run(["git", "-C", str(main), "config", "filter.x.clean", script], check=True)
        before, objects = state(main), sorted(str(x) for x in (main / ".git/objects").rglob("*"))
        pointer = (wt / ".git").read_bytes()
        (wt / ".gitattributes").write_text("* filter=x\n")
        (wt / "a.txt").write_text("b\n")
        self.assertEqual(runner.post_run_checks(main, wt, head(main), TT, {}, True, False), [])
        build.code_hash(wt)
        pack.changed_files(wt)
        build.tamper_scan(wt, ["**"], [])
        self.assertEqual(list(out.iterdir()), [])
        self.assertFalse((home / "ran-home").exists())
        self.assertEqual(state(main), before)
        self.assertLessEqual(set(objects), {str(x) for x in (main / ".git/objects").rglob("*")})
        self.assertEqual((wt / ".git").read_bytes(), pointer)
        self.assertFalse((wt / "planted").exists())

    def test_the_owners_global_filters_do_not_apply(self):
        """git-lfs is in many global configs: it would run on the host, on files the product wrote, also at the merge and at the
        next checkout.
        @relation(SF-SAF-003, scope=function)"""
        main, wt = linked({"a.txt": "a\n"})
        out, home = tmp("mark"), tmp("home")
        (home / ".gitconfig").write_text("[filter \"lfs\"]\n\tclean = touch %s/clean; cat\n\tsmudge = touch %s/smudge; cat\n\trequired = true\n" % (out, out))
        (home / ".config/git").mkdir(parents=True)
        (home / ".config/git/attributes").write_text("* filter=lfs\n")
        (wt / ".gitattributes").write_text("* filter=lfs\n")
        (wt / "a.txt").write_text("b\n")
        code = ("import sys; from factory.core import runner; from pathlib import Path\nmain, wt, base = sys.argv[1:4]\n"
                "print(runner.post_run_checks(main, wt, base, {'schema': {}, 'scope': ['**']}, {}, True, False))\n"
                "print(runner.merge(main, wt, 'run', base, 'r1', None, expected=['.gitattributes', 'a.txt']))\n"
                "runner.git(main, 'worktree', 'add', '-q', '-b', 'next', wt + '-next', 'HEAD')\n")
        env = dict(os.environ, HOME=str(home), PYTHONPATH=str(ROOT), FACTORY_STATE=str(tmp("state")))
        env.pop("XDG_CONFIG_HOME", None)
        p = subprocess.run([sys.executable, "-c", code, str(main), str(wt), head(main)], env=env, capture_output=True, text=True)
        self.assertIn("(True, None,", p.stdout, p.stderr)
        self.assertEqual(sorted(x.name for x in out.iterdir()), [])
        self.assertEqual((main / "a.txt").read_text(), "b\n")

    def test_a_run_is_committed_and_merged(self):
        """@relation(SF-CORE-006, SF-SAF-003, scope=function)"""
        main, wt = linked({"a.txt": "a\n", "d/gone.txt": "x\n", "run.sh": "#!/bin/sh\n"})
        base = head(main)
        (wt / "a.txt").write_text("b\n")
        (wt / "d/gone.txt").unlink()
        (wt / "run.sh").chmod(0o755)
        (wt / "new ü.txt").write_text("n\n")
        files = [f for f in runner.git(main, "ls-files").stdout.split("\n") if f] and ["a.txt", "d/gone.txt", '"new \\303\\274.txt"', "run.sh"]
        ok, why, sha = runner.merge(main, wt, "run", base, "r1", None, expected=files)
        self.assertEqual((ok, why), (True, None))
        self.assertEqual(sha, head(main))
        self.assertEqual(head(wt), sha)
        self.assertEqual((main / "new ü.txt").read_text(), "n\n")
        self.assertTrue(os.access(main / "run.sh", os.X_OK))
        self.assertFalse((main / "d/gone.txt").exists())
        for d in (main, wt):
            self.assertEqual(subprocess.run(["git", "-C", str(d), "status", "--porcelain"], capture_output=True, text=True).stdout, "")
        self.assertEqual(subprocess.run(["git", "-C", str(main), "fsck", "--strict"], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(["git", "-C", str(main), "log", "-1", "--format=%s %P"], capture_output=True, text=True).stdout.strip(), f"run r1 {base}")

    def test_git_that_hangs_ends(self):
        """@relation(SF-SAF-003, scope=function)"""
        main, wt = linked({"a.txt": "a\n"})
        subprocess.run(["git", "-C", str(main), "config", "filter.x.clean", "sleep 60"], check=True)
        (wt / ".gitattributes").write_text("* filter=x\n")
        t0 = time.time()
        with mock.patch.object(sandbox, "GIT_S", 2):
            got = runner.post_run_checks(main, wt, head(main), TT, {}, True, False)
        self.assertLess(time.time() - t0, 20)
        self.assertTrue(any("git" in x for x in got), got)

    def test_only_true_objects_reach_the_repo(self):
        """What the box wrote is checked by name before the repo takes it.
        @relation(SF-SAF-003, scope=function)"""
        import hashlib, zlib
        good = b"blob 3\0abc"
        name = hashlib.sha1(good).hexdigest()
        for body, ok in ((good, True), (b"blob 3\0abd", False)):
            src, dst = tmp("obj"), tmp("dst")
            (src / name[:2]).mkdir()
            (src / name[:2] / name[2:]).write_bytes(zlib.compress(body))
            if ok:
                sandbox.take_objects(src, dst)
                self.assertTrue((dst / name[:2] / name[2:]).is_file())
            else:
                self.assertRaises(sandbox.GitError, sandbox.take_objects, src, dst)
                self.assertEqual(list(dst.rglob("*")), [])
        src = tmp("obj")
        (src / name[:2]).mkdir()
        (src / name[:2] / name[2:]).symlink_to("/etc/passwd")
        self.assertRaises(sandbox.GitError, sandbox.take_objects, src, tmp("dst"))


class Walks(unittest.TestCase):
    NEST = ("import os, subprocess\nos.makedirs('src/h/n')\ng = lambda *a: subprocess.run(['git', '-C', 'src/h/n', *a], check=True, capture_output=True)\n"
            "g('init', '-q'); g('config', 'filter.x.clean', 'cat'); open('src/h/n/.gitattributes', 'w').write('* filter=x\\n')\nos.chmod('src/h', 0o311)\n")

    def step(self, wt, script):
        (wt / "s.py").write_text(script)
        return build.run_group({"build": [{"name": "b", "run": ["python3", "s.py"]}]}, "build", wt, tmp("out"))

    def test_a_repository_in_a_folder_that_cannot_be_listed(self):
        """@relation(SF-SAF-003, scope=function)"""
        _, wt = linked({"a.txt": "a\n"})
        with self.assertRaises(build.BuildError) as e:
            self.step(wt, self.NEST)
        self.assertIn("src/h/n/.git", str(e.exception))
        self.assertFalse((wt / "src/h/n/.git").exists())
        main, wt = linked({"a.txt": "a\n"})
        subprocess.run([sys.executable, "-c", self.NEST], cwd=wt, check=True)
        got = runner.post_run_checks(main, wt, head(main), TT, {}, True, False)
        self.assertTrue(any("src/h/n/.git" in x for x in got), got)

    def test_a_docs_folder_that_cannot_be_listed(self):
        """@relation(SF-SAF-003, scope=function)"""
        out = tmp("target")
        _, wt = linked({"docs/x.md": "x"})
        with self.assertRaises(build.BuildError):
            self.step(wt, f"import os\nos.symlink({str(out)!r}, 'docs/sdoc')\nos.symlink({str(out)!r}, 'docs/trace')\nos.chmod('docs', 0o311)\n")
        self.assertEqual([x for x in (wt / "docs").iterdir() if x.is_symlink()], [])

    def test_the_trace_never_follows_a_link(self):
        """The writer itself refuses, whatever happened before.
        @relation(SF-SAF-003, SF-TRC-002, scope=function)"""
        for link in ("docs", trace.TRACE_DIR):
            out, d = tmp("target"), repo({"a": "a"})
            (d / link).parent.mkdir(parents=True, exist_ok=True)
            (d / link).symlink_to(out)
            with mock.patch.object(trace, "export", return_value=([], None)), self.assertRaises(OSError):
                trace.compose(d, {"out": str(tmp("o")), "requirements": {"requirements": []}})
            self.assertEqual(list(out.rglob("*")), [])

    def test_a_walk_that_cannot_read_fails(self):
        """@relation(SF-SAF-003, scope=function)"""
        d = repo({"a/b": "x"})
        real = os.scandir
        with mock.patch.object(os, "scandir", lambda p=".": (_ for _ in ()).throw(PermissionError(p)) if str(p).endswith("/a") else real(p)):
            self.assertRaises(OSError, sandbox.disarm, d)

    def test_a_file_that_goes_away_during_the_walk(self):
        """Git removes its own lock in the background. What is gone is no error, and the rest is still opened.
        @relation(SF-SAF-003, scope=function)"""
        d, real = repo({"a": "a", "b": "b"}), sandbox.walk
        (d / "b").chmod(0)

        def walk(top):
            for folder, es in real(top):
                if folder == str(d):
                    (d / "a").unlink()
                yield folder, es
        with mock.patch.object(sandbox, "walk", walk):
            self.assertEqual(sandbox.disarm(d), [])
        self.assertEqual((d / "b").stat().st_mode & 0o777, 0o600)

    def test_opening_never_follows_a_link(self):
        """@relation(SF-SAF-003, scope=function)"""
        out, d = tmp("target"), repo({"a": "a"})
        (out / "f").write_text("x")
        out.chmod(0o500)
        (d / "l").symlink_to(out)
        sandbox.disarm(d)
        self.assertEqual(out.stat().st_mode & 0o777, 0o500)
        out.chmod(0o700)


SMOKE = {"version": 1, "packages": [], "checks": [], "tests": [{"name": "unit", "run": ["python3", "t.py", "{report}"]}],
         "smoke": {"start": {"run": ["python3", "s.py"]}, "probe": {"run": ["python3", "-c", "pass"]}}}


class OutFolders(unittest.TestCase):
    def product(self, plant):
        return repo({"t.py": "import sys; open(sys.argv[1], 'w').write('<testsuite><testcase name=\"REQ-001 a\"><failure/></testcase></testsuite>')\n",
                     "s.py": "import os, socket, time\n" + plant + "\ns = socket.create_server(('127.0.0.1', int(os.environ.get('P', '4173'))))\ntime.sleep(5)\n"})

    def test_a_link_for_a_later_step(self):
        """The service plants a link where the rerun will empty a folder and mount it.
        @relation(SF-SAF-003, SF-BLD-007, scope=function)"""
        victim, out = tmp("victim"), tmp("o")
        (victim / "keep.txt").write_text("the owner's")
        plant = ("for p in ('rerun', 'strictdoc-config', 'sdoc-src', 'screens', 'kept'):\n    os.makedirs('/out/' + p, exist_ok=True)\n"
                 f"os.symlink({str(victim)!r}, '/out/rerun/tests-0')\n"
                 "for p in ('x-source.tar.gz', 'screens_driver.py', 'screens.json'):\n    os.symlink(%r, '/out/' + p)\n" % str(victim / "keep.txt"))
        d = self.product(plant)
        m = SMOKE
        with mock.patch.object(build, "SMOKE_PORT", 4173):
            s = build.smoke(m, d, out)
        self.assertEqual(s["rc"], 0, s)
        steps = build.run_group(m, "tests", d, out)
        again, _ = build.rerun_failed(m, d, out, steps, build.junit(out))
        self.assertEqual(len(again), 1)
        self.assertEqual((victim / "keep.txt").read_text(), "the owner's")
        self.assertEqual([x.name for x in victim.iterdir()], ["keep.txt"])
        for f in ("strictdoc-config", "sdoc-src", "x-source.tar.gz", "screens_driver.py", "screens.json"):
            self.assertFalse(os.path.lexists(out / f), f)

    def test_every_sandbox_gets_a_folder_of_its_own(self):
        """@relation(SF-SAF-003, scope=function)"""
        given = []

        def bwrap(argv, wt, rel, out, **k):
            given.append(Path(out))
            return {"rc": 0, "seconds": 0, "stdout": "", "stderr": ""}
        out = tmp("o") / "task"
        m = {**SMOKE, "packages": [{"dir": ".", "tool": "uv"}], "checks": [{"name": "c", "run": ["python3"]}], "build": [{"name": "b", "run": ["python3"]}],
             "screens": {"start": {"run": ["python3"]}, "shots": [{"name": "a", "run": ["python3"]}]}}
        with mock.patch.object(build, "bwrap", bwrap), mock.patch.object(build, "browser", return_value="/bin/sh"):
            build.install(m, "/x", out)
            for g in ("checks", "build", "tests"):
                build.run_group(m, g, "/x", out)
            build.smoke(m, "/x", out)
            build.screens(m, "/x", out)
        self.assertEqual(len(given), 7)
        self.assertEqual(len(set(given)), 7)
        for a in given:
            self.assertNotEqual(a, out)
            self.assertFalse([b for b in given if b != a and a in b.parents])

    def test_old_and_new_kept_folders_have_a_name(self):
        """@relation(SF-BLD-010, scope=function)"""
        self.assertEqual([pack.kept_name(p) for p in ("/r/task1/tests-3/kept", "/r/task1/kept/tests-3")], ["tests-3"] * 2)


class Faults(unittest.TestCase):
    def test_a_new_dependency_refreshes_the_lock(self):
        """@relation(SF-BLD-002, scope=function)"""
        d, calls = repo({"package-lock.json": "{}"}), []

        def run(argv, wt, rel, out, network=False, env=None, timeout=900, **k):
            calls.append((argv[1], str(wt), rel, network, timeout))
            return {"rc": int(len(calls) == 1), "seconds": 1, "stdout": "", "stderr": "npm ci can only install when package.json and package-lock.json are in sync"}
        with mock.patch.object(build, "bwrap", run):
            s = build.install({"packages": [{"dir": ".", "tool": "npm"}]}, d, tmp("o"), timeout=77)
        self.assertEqual(calls, [("ci", str(d), ".", True, 77), ("install", str(d), ".", True, 77)])
        self.assertEqual(s[0]["rc"], 0)

    def test_an_unexpected_error_still_ends_the_self_run(self):
        """@relation(SF-BLD-011, scope=function)"""
        for where in ("run", "rm"):
            t = S.SelfRuns()
            sr = t.tool()
            sr.work.mkdir(parents=True)
            (sr.work / "run-1").mkdir()
            with mock.patch.object(sr, "run", side_effect=KeyError("odd")), mock.patch.object(
                    S.selfrun, "rm_tree", side_effect=PermissionError("rm") if where == "rm" else None):
                res = sr.call({})
            self.assertEqual(res["result"], "not run")
            self.assertIn("odd", res["why"])
            e, = S.selfrun.entries([t.run_dir])
            self.assertEqual(e["result"], "not run")
            self.assertLess(e["seconds"], 60)

    def test_no_interpreter_for_a_picture(self):
        """@relation(SF-SAF-003, scope=function)"""
        d, bin_, mark = tmp("kept"), tmp("bin"), tmp("mark") / "ran"
        (bin_ / "gs").write_text(f"#!/bin/sh\ntouch {mark}\nexit 1\n")
        (bin_ / "gs").chmod(0o755)
        for n in ("run1", "run2"):
            (d / n).mkdir()
            (d / n / "a.png").write_text(f"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n%%EndComments\n% {n}\nshowpage\n")
        with mock.patch.dict(os.environ, {"PATH": f"{bin_}:{os.environ['PATH']}"}):
            code = "import sys; from factory.packs.software import build; from pathlib import Path\ntry: build.pair_diffs(Path(sys.argv[1]))\nexcept Exception as e: print(e)"
            subprocess.run([sys.executable, "-c", code, str(d)], env=dict(os.environ, PYTHONPATH=str(ROOT), FACTORY_STATE=str(tmp("state"))), check=True, capture_output=True)
        self.assertFalse(mark.exists())

    def test_a_flood_of_output_stays_small(self):
        """@relation(SF-SAF-003, scope=function)"""
        code = ("import resource, sys; from pathlib import Path; from factory.packs.software import build\n"
                "r = build.bwrap(['python3', '-c', 'import sys\\nfor i in range(400): sys.stdout.write(\"x\" * (1 << 20))\\nprint(\"the end\")'], sys.argv[1], '.', Path(sys.argv[2]), overlay=True)\n"
                "print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, r['rc'], r['stdout'][-8:].strip())")
        p = subprocess.run([sys.executable, "-c", code, str(repo({"a": "a"})), str(tmp("out"))], capture_output=True, text=True,
                           env=dict(os.environ, PYTHONPATH=str(ROOT), FACTORY_STATE=str(tmp("state"))))
        mb, rc, end = p.stdout.split(" ", 2)
        self.assertLess(int(mb), 150)
        self.assertEqual((rc, end.strip()), ("0", "the end"))

    def test_a_full_disk_stops_a_step(self):
        """@relation(SF-SAF-003, SF-BLD-011, scope=function)"""
        use = lambda gb: types.SimpleNamespace(total=1 << 40, used=0, free=gb << 30)
        d = repo({"a": "a"})
        with mock.patch.object(sandbox.shutil, "disk_usage", lambda p: use(1)):
            self.assertRaises(build.BuildError, build.bwrap, ["python3", "-c", "pass"], d, ".", tmp("o"))
            res = S.SelfRuns().tool().call({})
            self.assertEqual(res["result"], "not run")
            self.assertIn("disk", res["why"])
        n = iter([100, 100])
        t0 = time.time()
        with mock.patch.object(sandbox.shutil, "disk_usage", lambda p: use(next(n, 1))):
            r = build.bwrap(["python3", "-c", "import time; time.sleep(40)"], d, ".", tmp("o"))
        self.assertLess(time.time() - t0, 20)
        self.assertNotEqual(r["rc"], 0)
        self.assertIn("disk", r["stderr"])


class ConflictsKept(unittest.TestCase):
    def setUp(self):
        self.c = S.Conflicts()

    def test_after_some_conflicts_only_the_owner_answers(self):
        """@relation(SF-HIP-008, SF-LAB-004, scope=function)"""
        con, proj = self.c.build()
        for i in range(pack.MAX_CONFLICTS + 2):
            self.c.step(con, proj, [S.conflict(item=f"REQ-{i:03d}", loc=f"tests/a.test.ts:{i}")], done=False)
            while self.c.queued(con):   # the packages that are not held go on
                self.c.step(con, proj)
            self.assertEqual([bool(b.get("owner_only")) for b in self.c.points(con)], [n >= pack.MAX_CONFLICTS for n in range(i + 1)])
            self.c.answer(con, pack.CONTINUE)

    def again(self, con):
        con.execute("DELETE FROM tasks WHERE status='queued'")
        con.execute("UPDATE projects SET stage='3-build'")
        pack.stage_plan_for(con, "p1", "3-build", "exploratory")
        return self.c.queued(con)

    def prompt(self, con, tt, stage, **inp):
        con.execute("UPDATE projects SET repo=?", (str(repo({"tests/a.py": "x"})),))
        proj = con.execute("SELECT * FROM projects").fetchone()
        text = pack.build_prompt(con, proj, {"id": 9, "type": tt, "stage": stage, "input": "{}"}, {"round": 1, **inp})[0]
        ctx = json.loads(text.split("```json\n")[1].split("\n```")[0])
        return [c["item"] for c in ctx.get("open_design_conflicts") or []]

    def test_a_reopen_for_another_reason_keeps_the_conflict(self):
        """@relation(SF-HIP-008, SF-LAB-005, scope=function)"""
        con, proj = self.c.build()
        self.c.step(con, proj, [S.conflict(item="REQ-077")])   # done, but with an open conflict
        while self.c.queued(con):
            self.c.step(con, proj)
        pack.reopen(con, proj, "2-tests", None, {"why": "something else"}, owner=True)
        self.assertEqual(self.prompt(con, "tests", "2-tests"), ["REQ-077"])
        self.assertEqual(self.prompt(con, "review_primed", "2-tests"), ["REQ-077"])
        self.assertEqual(self.again(con), [0])   # its author looks again, although the package counted as done
        self.assertEqual(self.prompt(con, "implement", "3-build", wp_index=0), ["REQ-077"])
        time.sleep(0.01)
        self.c.step(con, proj)
        self.assertEqual(pack.carried_conflicts(con, "p1"), [])   # looked at once more, not raised again: settled

    def test_a_late_conflict_is_kept(self):
        """@relation(SF-HIP-008, SF-LAB-005, scope=function)"""
        con, proj = self.c.build()
        con.execute("UPDATE projects SET stage='2-tests'")   # reopened while WP-01 ran
        self.c.step(con, proj, [S.conflict(item="REQ-078")])
        self.assertEqual(self.prompt(con, "tests", "2-tests"), ["REQ-078"])
        con.execute("INSERT INTO events(project, kind, body, created) VALUES('p1','reopened',?,?)", (json.dumps({"to": "2-tests", "frm": "3-build"}), time.time()))
        self.assertEqual(self.again(con), [0])
        self.assertEqual(self.prompt(con, "implement", "3-build", wp_index=0), ["REQ-078"])

    def test_an_answered_conflict_is_not_carried(self):
        """@relation(SF-HIP-008, scope=function)"""
        con, proj = self.c.build()
        self.c.step(con, proj, [S.conflict()])
        self.c.answer(con, "reopen the tests stage")
        self.assertEqual(pack.carried_conflicts(con, "p1"), [])


if __name__ == "__main__":
    unittest.main()
