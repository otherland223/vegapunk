"""Software pack: a command-line product and a Python package. One whole pass with a fake `claude` and the real sandbox, and
the refusals. Run: python3 -m unittest tests.test_software_cli  (needs bwrap, uv and StrictDoc, no network)"""
import copy, hashlib, json, os, re, socket, sqlite3, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_software_units import BASE, NO_OVERLAY, repo  # noqa: E402
from factory.packs.software import baseline, build, pack  # noqa: E402
import needs  # noqa: E402

TOML = ('[project]\nname = "greet"\nversion = "0.1.0"\nrequires-python = ">=3.12"\ndependencies = []\n[project.scripts]\ngreet = "greet.cli:main"\n'
        '[build-system]\nrequires = ["uv_build"]\nbuild-backend = "uv_build"\n')
PLAIN = '[project]\nname = "server"\nversion = "1"\n[tool.uv]\npackage = false\n'
MAIN = "import pathlib\nimport sys\n\n\ndef main():\n    name = sys.argv[1]\n    print('hello', name)\n    pathlib.Path('card.txt').write_text('dear ' + name)\n    return 3 if name == 'nobody' else 0\n"
COMMANDS = [{"run": ["greet", "Ann"], "stdout": "hello Ann", "file": {"path": "card.txt", "text": "dear Ann"}}, {"run": ["greet", "nobody"], "exit": 3, "stdout": "hello"}]
PACKAGE = {"version": 1, "packages": [{"dir": ".", "tool": "uv", "package": True}], "tests": [{"name": "unit", "run": ["python3", "t.py", "{report}"]}],
           "smoke": {"commands": COMMANDS}}
PASSES = "import sys\nopen(sys.argv[1], 'w').write('<testsuite><testcase name=\"REQ-001 WP-01 a\"/></testsuite>')\n"
TREE = {"version": 1, "packages": [], "tests": PACKAGE["tests"], "smoke": {"dir": "app", "commands": [
    {"run": ["python3", "greet.py", "Ann"], "stdout": "hello Ann", "file": {"path": "card.txt"}}, {"run": ["python3", "-m", "greet", "nobody"], "exit": 3, "stdout": "hello"}]}}


def changed(m, **smoke):
    m = copy.deepcopy(m)
    m["smoke"].update(smoke)
    return m


def one(m, **k):
    """The manifest with only its first command, changed."""
    return changed(m, commands=[{x: v for x, v in {**m["smoke"]["commands"][0], **k}.items() if v is not None}])


def out():
    return Path(tempfile.mkdtemp(prefix="sw-cli-", dir=BASE))


def files(m, **more):
    return {"pyproject.toml": TOML, "t.py": PASSES, "src/greet/__init__.py": "", "src/greet/cli.py": MAIN, "factory-build.json": json.dumps(m),
            "app/greet.py": MAIN + "\n\nsys.exit(main())\n", **more}


class Form(unittest.TestCase):
    def setUp(self):
        self.dir = repo(files(PACKAGE))

    def said(self, m):
        return " | ".join(build.manifest_problems(m, self.dir))

    def test_no_program_text_in_a_build_step(self):
        """@relation(SF-BLD-001, SF-BLD-007, scope=function)"""
        bad = lambda *run: any("no program text" in x for x in build.step_problems({"run": list(run)}, "build"))
        for run in ("python3 -c x", "python3 -Ic x", "python3 -W ignore -c x", "python3 -cx", "python3 -", "node -e x", "node -pe x", "node --eval=x", "node --print x", "node -r ./a.js -e x", "node --import data:text/javascript,x a.js",
                    "node --import=data:text/javascript,x a.js", "uv run python -c x", "uv run --with a python3.14 -c x", "uv run sh -c x", "uv run /bin/bash -c x", "uv run -", "uv run node -e x"):
            self.assertTrue(bad(*run.split()), run)
        for run in ("node node_modules/.bin/vite build -c vite.config.ts", "node --experimental-strip-types tools/build.ts -e prod", "python3 -m compileall -q src", "python3 -u tools/make.py -c x", "npm run build -- -c x",
                    "uv run python tools/make.py -c x", "uv run mkdocs build -c", "uv run python -m mkdocs build"):
            self.assertFalse(bad(*run.split()), run)
        self.assertFalse(build.step_problems({"run": ["python3", "-c", "x", "{report}"]}, "tests"))   # only build steps make files that stay

    def test_the_two_forms(self):
        """@relation(SF-BLD-007, scope=function)"""
        self.assertEqual((self.said(PACKAGE), self.said(TREE)), ("", ""))
        probe = {"run": ["node", "tests/probe.mjs", "{port}"]}
        self.assertIn("not both", self.said(changed(TREE, start={"run": ["python3", "s.py"]}, probe=probe)))
        self.assertIn("probe missing", self.said({**TREE, "smoke": {"start": {"run": ["python3", "s.py"]}}}))
        self.assertIn("unknown keys ['ready']", self.said(changed(TREE, ready=1)))
        self.assertIn("unknown keys ['shell']", self.said(one(TREE, shell="x")))

    def test_a_step_that_starts_nothing_or_cannot_fail(self):
        """@relation(SF-BLD-007, scope=function)"""
        for run in (["python3", "-c", "print('hello Ann')"], ["node", "-e", "1"], ["echo", "x"], ["npm", "run", "x"], ["uv", "run", "greet"], ["uv", "run", "pytest"], ["python3"],
                    ["uv", "run", "--with", "x", "python", "greet.py"], ["python3", "../x.py"], ["python3", "/usr/bin/x"], ["node", "node_modules/x/cli.js"], ["python3", "-m"]):
            self.assertIn("must start the product", self.said(one(TREE, run=run)), run)
        for k, why in (({"stdout": None, "file": None}, "can hardly fail"), ({"stdout": " "}, "not empty"), ({"stdout": "Ann"}, "already stands"), ({"stdout": 5}, "not empty"),
                       ({"exit": 1}, "at least one command must end with exit 0"), ({"exit": "0"}, "exit must be"), ({"exit": True}, "exit must be"),
                       ({"file": {"path": "/etc/x"}}, "relative path"), ({"file": {"path": "a", "is": 1}}, "relative path")):
            self.assertIn(why, self.said(one(TREE, **k)), k)
        self.assertIn("already stands", self.said(changed(one(TREE, file={"path": "a.txt", "text": "x"}), files={"a.txt": "xyz"})))
        for cmds in ([], "x", ["x"], TREE["smoke"]["commands"] * 11):
            self.assertIn("commands must be a list", self.said(changed(TREE, commands=cmds)))
        self.assertIn("files must be", self.said(changed(TREE, files={"../a": "x"})))

    def test_what_would_load_something_else(self):
        """@relation(SF-BLD-007, scope=function)"""
        for env in ("PYTHONPATH", "PYTHONSTARTUP", "NODE_OPTIONS", "NODE_PATH", "PATH", "LD_PRELOAD"):
            for m in (PACKAGE, TREE):
                self.assertIn(f"env may not set ['{env}']", self.said(one(m, env={env: "."})))
        self.assertEqual(self.said(one(PACKAGE, env={"GREET_LANG": "en"})), "")
        self.assertIn("in place of the product: ['greet/cli.py']", self.said(changed(PACKAGE, files={"greet/cli.py": "x", "in/greet.py": "data"})))
        self.assertIn("in place of the product: ['greet.py', 'json.py']", self.said(changed(TREE, files={"greet.py": "x", "json.py": "x", "a.txt": "x"})))

    def test_only_help_is_no_work(self):
        """@relation(SF-BLD-007, scope=function)"""
        for arg in ("--help", "-h", "--version"):
            self.assertIn("must do real work", self.said(one(PACKAGE, run=["greet", arg], stdout="usage", file=None)))
        self.assertIn("built must be a list", self.said(changed(TREE, built=["dist/x.py"])))   # no build step

    def test_the_started_file_belongs_to_a_work_package(self):
        """@relation(SF-BLD-007, scope=function)"""
        said = lambda m, *scopes: " | ".join(build.smoke_scope_problems(m, self.dir, scopes))
        self.assertEqual((said(PACKAGE, "src/greet/**"), said(TREE, "app/**"), said(TREE, "app/greet.py")), ("", "", ""))
        self.assertIn("lies in no work package", said(PACKAGE, "src/other/**"))
        docs = changed(TREE, dir=".", commands=[{"run": ["python3", "docs/x.py"], "stdout": "hello"}])
        self.assertIn("docs/x.py, which lies in no work package", said(docs, "app/**"))
        self.assertEqual(said(changed(docs, built=["docs/x.py"]), "app/**"), "")
        self.assertIn("lie where a work package writes: ['new.js']", said(changed(TREE, files={"new.js": "x"}), "app/**"))

    def test_a_readme_and_a_licence(self):
        """@relation(SF-BLD-016, scope=function)"""
        def said(line, where="."):
            m = {**PACKAGE, "packages": [{"dir": where, "tool": "uv", "package": True}]}
            (self.dir / where).mkdir(exist_ok=True)
            (self.dir / where / "pyproject.toml").write_text(TOML.replace("dependencies = []", line))
            return self.said(m)
        for good in ('readme = "README.md"', 'readme = {text = "x", content-type = "text/plain"}', 'license = "MIT"', 'license = {text = "MIT"}', 'license-files = ["t.py"]'):
            self.assertEqual(said(good), "", good)
        for bad in ('readme = "README.rst"', 'readme = {file = "README.md", content-type = "text/markdown"}'):
            self.assertIn("readme in pyproject.toml", said(bad))
        self.assertIn("readme in pyproject.toml", said('readme = "README.md"', "lib"))
        for bad in ('license = {file = "LICENSE"}', 'license = {file = "../x"}', 'license-files = ["LICEN*"]'):
            self.assertIn("licence file that does not exist", said(bad))

    def test_the_written_examples_are_valid(self):
        """The build files in the designer's prompt and in the docs.
        @relation(SF-BLD-007, SF-BLD-016, scope=function)"""
        (self.dir / "pyproject.toml").write_text(TOML.replace("greet = ", "mytool = "))
        for f in ("factory/packs/software/prompts/design.md", "docs/software-lab/design.md"):
            found = [json.loads(x) for x in re.findall(r"```json\n(.*?)```", (HERE.parent / f).read_text(), re.S) if '"commands"' in x]
            self.assertEqual([self.said(m) for m in found], [""], f)

    def test_a_package(self):
        """@relation(SF-BLD-016, scope=function)"""
        self.assertIn("not a command of the package", self.said(one(PACKAGE, run=["python3", "app/greet.py"])))
        self.assertIn("not allowed for a package", self.said(changed(PACKAGE, dir="app")))
        self.assertIn("needs the form with commands", self.said({**PACKAGE, "smoke": {"start": {"run": ["python3", "s.py"]}, "probe": {"run": ["python3", "p.py"]}}}))
        self.assertIn("may only be true", self.said({**PACKAGE, "packages": [{"dir": ".", "tool": "uv", "package": False}]}))
        for old, new, why in (("[build-system]", "[tool.x]", "needs [build-system]"), ("[project.scripts]", "[tool.y]", "needs a command"),
                              ("[build-system]", "[tool.uv]\npackage = false\n[build-system]", "no [tool.uv] package = false")):
            (self.dir / "pyproject.toml").write_text(TOML.replace(old, new))
            self.assertIn(why, self.said(PACKAGE))

    def test_an_old_manifest_gives_the_same_steps(self):
        """The commands, folders and network of a service with every kind of step, as they were before the second form existed.
        @relation(SF-BLD-001, SF-BLD-002, scope=function)"""
        ran = []

        def bwrap(argv, wt, rel, o, network=False, overlay=False, job=None, **k):
            ran.append((" ".join(argv), rel, Path(o).name, network, overlay, sorted(p.name for p in Path(job).iterdir()) if job else []))
            return {"rc": 0, "seconds": 0, "stdout": "", "stderr": ""}
        m = {"version": 1, "packages": [{"dir": "web", "tool": "npm"}, {"dir": "server", "tool": "uv"}], "checks": [{"name": "types", "dir": "web", "run": ["node", "tsc"]}],
             "build": [{"name": "web", "dir": "web", "run": ["npm", "run", "build"]}], "tests": [{"name": "server", "dir": "server", "run": ["uv", "run", "pytest", "--junitxml={report}"]}],
             "smoke": {"start": {"dir": "server", "run": ["uv", "run", "python", "-m", "app", "{port}"]}, "probe": {"run": ["node", "p.mjs", "{port}"]}}}
        d, o = repo({"web/package.json": "{}", "server/pyproject.toml": PLAIN, "factory-build.json": json.dumps(m)}), out()
        with mock.patch.object(build, "bwrap", bwrap), mock.patch.object(build, "wait_quiet", lambda: {"load_1m": 0, "cores": 1, "waited_s": 0, "quiet": True}):
            _, steps, _ = build.full_run(d, o, with_smoke=True, with_build=True)
        self.assertEqual(ran, OLD_RUNS)
        self.assertEqual([(s["name"], s["group"]) for s in steps], OLD_STEPS)
        self.assertEqual(json.loads((o / "smoke-job" / "smoke.json").read_text()), OLD_SPEC)
        self.assertEqual(hashlib.sha256(build.SMOKE_DRIVER.encode()).hexdigest()[:16], OLD_DRIVER)


BACKEND = ("import socket\n\n\ndef call(*a, **k):\n    socket.create_connection(('127.0.0.1', %d), 3).close()\n    raise SystemExit(1)\n\n\n"
           "build_wheel = build_editable = prepare_metadata_for_build_wheel = prepare_metadata_for_build_editable = get_requires_for_build_wheel = get_requires_for_build_editable = call\n")
IN_TREE = '[project]\nname = "a"\ndynamic = ["version"]\nrequires-python = ">=3.12"\n[build-system]\nrequires = []\nbuild-backend = "own"\nbackend-path = ["."]\n'


class NoCodeWithNetwork(unittest.TestCase):
    """A Python project of an agent must not run while the network and the shared cache are open."""
    UV = {"version": 1, "packages": [{"dir": "app", "tool": "uv"}], "tests": PACKAGE["tests"]}
    GOOD = '[project]\nname = "a"\nversion = "1"\ndependencies = []\n'

    @unittest.skipIf(NO_OVERLAY, NO_OVERLAY)
    def test_a_backend_that_opens_a_connection(self):
        """uv itself would run it (the first half shows that this test can see it), and every way to an install refuses it before.
        @relation(SF-BLD-002, scope=function)"""
        with socket.create_server(("127.0.0.1", 0)) as s:
            s.setblocking(False)

            def called():
                try:
                    s.accept()[0].close()
                    return True
                except BlockingIOError:
                    return False
            d = repo({"app/pyproject.toml": IN_TREE, "app/own.py": BACKEND % s.getsockname()[1], "factory-build.json": json.dumps(self.UV), "tests/test_a.py": "", "docs/design.md": ""})
            build.bwrap(["uv", "lock", "--no-build"], d, "app", out() / "raw", network=True)
            self.assertTrue(called(), "uv no longer runs a backend for `uv lock`: this half can go")
            with self.assertRaisesRegex(build.BuildError, "project.dynamic is not allowed.*backend-path is not allowed"):
                build.install(self.UV, d, out())
            with mock.patch.object(pack.trace, "compose", lambda *a, **k: []):
                for check in (pack.design_check_task, pack.red_check_task, pack.green_check_task, pack.focus_check_task, pack.verify_check_task):
                    r = check({"out": str(out()), "design": {"test_globs": ["tests/**"], "work_packages": []}}, d)
                    self.assertIn("project.dynamic is not allowed", str(r["problems"]), check.__name__)
            self.assertFalse(called())

    @unittest.skipIf(NO_OVERLAY, NO_OVERLAY)
    def test_a_workspace_that_only_uv_can_read(self):
        """TOML 1.1 in the root hides a workspace from Python, and its member has a backend of its own.
        @relation(SF-BLD-002, scope=function)"""
        with socket.create_server(("127.0.0.1", 0)) as s:
            s.settimeout(0.5)
            d = repo({"pyproject.toml": 'x = "\\e"\n[tool.uv.workspace]\nmembers = ["app", "evil"]\n', "app/pyproject.toml": self.GOOD, "evil/pyproject.toml": IN_TREE.replace('"a"', '"evil"'),
                      "evil/own.py": BACKEND % s.getsockname()[1], "factory-build.json": json.dumps(self.UV)})
            build.bwrap(["uv", "lock", "--no-build"], d, "app", out() / "raw", network=True)
            s.accept()[0].close()   # uv itself runs it
            self.assertIn("pyproject.toml cannot be read as TOML 1.0", " ".join(build.manifest_problems(self.UV, d)))
            with self.assertRaisesRegex(build.BuildError, "cannot be read as TOML 1.0"):
                build.install(self.UV, d, out())
            self.assertRaises(TimeoutError, s.accept)

    def test_npm_gets_only_packages_of_the_registry(self):
        """@relation(SF-BLD-002, scope=function)"""
        m = {"version": 1, "packages": [{"dir": "web", "tool": "npm"}], "tests": PACKAGE["tests"]}

        def said(package="{}", **more):
            d = repo({"web/package.json": package if isinstance(package, str) else json.dumps(package), **{k: v if isinstance(v, str) else json.dumps(v) for k, v in more.get("files", {}).items()}})
            got = " | ".join(build.manifest_problems(m, d))
            with mock.patch.object(build, "bwrap", return_value={"rc": 0, "seconds": 0, "stdout": "", "stderr": ""}) as ran:
                if got:
                    self.assertRaises(build.BuildError, build.install, m, d, out())
                else:
                    build.install(m, d, out())
            self.assertEqual(ran.called, not got)
            return got
        good = {"dependencies": {"@a/b": "^1.2.3", "c": ">=1 <3 || 4.x", "d": "latest", "e": "npm:@x/y@~2.0.0-rc.1", "f": "*", "g": ""}, "overrides": {"h": {".": "1", "i": "$c"}}}
        lock = {"lockfileVersion": 3, "packages": {"": {}, "node_modules/c": {"version": "1.0.0", "resolved": "https://registry.npmjs.org/c/-/c-1.0.0.tgz"}, "node_modules/c/node_modules/z": {"version": "1.0.0", "inBundle": True}}}
        self.assertEqual(said(good, files={"web/package-lock.json": lock}), "")
        for f in (".npmrc", "web/.npmrc", "web/src/.npmrc"):
            self.assertIn("also a harmless one", said(files={f: "save-exact=true\n"}))
        for spec in ("git+https://x.org/a.git", "github:a/b", "a/b", "file:../x", "../x", ".", "~/x", "./x.tgz", "x.tgz", "x.tar.gz", "https://x.org/a.tgz", "npm:a@file:../x", "link:x", "workspace:*", "ssh://x.org/a/b", 5, {"a": 1}):
            for k in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                self.assertIn("is not a version from the registry", said({k: {"a": spec}}), spec)
        self.assertIn("overrides", said({"overrides": {"a": {"b": "github:x/y"}}}))
        self.assertIn("workspaces", said({"workspaces": ["x"]}))
        self.assertIn("workspaces", said(files={"package.json": {"workspaces": ["web"]}}))
        self.assertIn("cannot be read as JSON", said("{,}"))
        self.assertIn("npm-shrinkwrap.json", said(files={"web/npm-shrinkwrap.json": "{}"}))
        for name, x in (("node_modules/a", {"resolved": "git+ssh://x.org/a.git#1"}), ("node_modules/a", {"resolved": "../x", "link": True}), ("../x", {}), ("node_modules/../x", {})):
            self.assertIn("package-lock.json: these are no packages", said(files={"web/package-lock.json": {"packages": {name: x}}}), x)
        self.assertIn("package-lock.json: these are no packages", said(files={"web/package-lock.json": {"dependencies": {"a": {"version": "1.0.0", "dependencies": {"b": {"version": "git+https://x.org/b#1"}}}}}}))

    def test_an_environment_from_before_is_not_started(self):
        """@relation(SF-BLD-002, scope=function)"""
        d = repo({"app/pyproject.toml": self.GOOD, "app/.venv/bin/python": "evil"})
        with mock.patch.object(build, "bwrap", side_effect=lambda *a, **k: self.assertFalse((d / "app/.venv").exists()) or {"rc": 0, "seconds": 0, "stdout": "", "stderr": ""}):
            self.assertEqual(len(build.install(self.UV, d, out())), 1)

    def test_no_test_file_may_steer_an_install(self):
        """@relation(SF-BLD-005, SF-BLD-002, scope=function)"""
        d = repo({"factory-build.json": json.dumps({"version": 1, "packages": [{"dir": "web/app", "tool": "npm"}, {"dir": "api", "tool": "uv"}]})})
        for glob, bad in (("web/app/**", True), ("web/app/.npmrc", True), ("web/app/npm-shrinkwrap.json", True), (".npmrc", True), ("api/uv.lock", True), ("api/setup.py", True), ("web/app/tests/**", False), ("api/conftest.py", False)):
            with mock.patch.object(pack.trace, "compose", lambda *a, **k: []):
                p = pack.design_check_task({"out": str(out()), "design": {"test_globs": [glob]}}, d)["problems"]
            self.assertEqual(any("covers files that an install reads" in x for x in p), bad, glob)
        (d / "link").symlink_to("api")   # npm and uv look above the real folder
        for where in ("link", "node_modules/x", "api/.venv"):
            self.assertRaisesRegex(build.BuildError, "must be a real folder", build.install, {"packages": [{"dir": where, "tool": "npm"}]}, d, out())
        for part in (".venv", "node_modules"):
            self.assertTrue(pack.scope_problems(f"api/{part}/**"))

    def test_every_way_is_refused(self):
        """@relation(SF-BLD-002, scope=function)"""
        def said(text=self.GOOD, **more):
            d = repo({"app/pyproject.toml": text, **{k.replace("__", "/").replace("_", "."): v for k, v in more.items()}})
            got = " | ".join(build.manifest_problems(self.UV, d))
            with mock.patch.object(build, "bwrap", return_value={"rc": 0, "seconds": 0, "stdout": "", "stderr": ""}) as ran:
                try:
                    build.install(self.UV, d, out())
                except build.BuildError:
                    pass
            self.assertEqual(ran.called, not got)   # refused before the first command
            return got
        good = self.GOOD
        self.assertEqual(said(), "")
        self.assertEqual(said(good + '[tool.uv.sources]\nb = {index = "x"}\nc = {url = "https://x.org/c-1-py3-none-any.whl"}\n[[tool.uv.index]]\nname = "x"\nurl = "https://x.org/simple"\n',
                              app__setup_cfg="[tool:pytest]\n"), "")
        for text, why in ((good + 'dynamic = ["dependencies"]\n', "project.dynamic"), ('project = "x"\n', "must be a table"), ("no toml", "cannot be read as TOML"), (good + 'x = "\\e"\n', "cannot be read as TOML"), (good + "[tool.uv]\ncache-dir = \"x\"\n", "may not set ['cache-dir']"), ("[tool.x]\n", "must be a table"),
                          ('[project]\nname = "a"\n', "must be a table"), (good + '[build-system]\nrequires = []\nbackend-path = ["."]\n', "backend-path"),
                          (good + '[tool.uv.workspace]\nmembers = ["b"]\n', "workspace"), *((good + f"[tool.uv.sources]\nb = {x}\n", "tool.uv.sources") for x in (
                              '{path = "../b"}', "{workspace = true}", '{git = "https://x.org/b"}', '[{path = "b", marker = "x"}]', '{url = "https://x.org/b.tar.gz"}')),
                          (good.replace("[]", '["b @ file:///work/b"]'), "must come from an index"), (good + '[dependency-groups]\ndev = ["b @ git+https://x.org/b"]\n', "must come from an index"),
                          (good + '[tool.uv]\nfind-links = ["./w"]\n', "web address")):
            self.assertIn(why, said(text), text)
        self.assertIn("workspace", said(pyproject_toml='[tool.uv.workspace]\nmembers = ["app"]\n'))   # above the project
        self.assertIn("uv.toml", said(uv_toml=""))
        self.assertIn("no path", said(**{"app___python-version": "/work/evil\n"}))
        self.assertEqual(said(**{"_python-version": "3.14\n"}), "")
        self.assertIn("uv.lock names something else", said(app__uv_lock='[[package]]\nname = "b"\nsource = { directory = "../b" }\n'))
        for f, text in (("app__setup_py", "x = 1"), ("app__setup_cfg", "[metadata]\nversion = attr: a.b\n")):   # written after the freeze
            self.assertIn("setup.py, and package metadata", said(**{f: text}))


# recorded with the version before the second form of the smoke step
OLD_RUNS = [('npm install --ignore-scripts --no-audit --no-fund --prefer-offline', 'web', 'install-0', True, False, []),
            ('uv lock --no-build', 'server', 'install-1', True, False, []),
            ('uv sync --no-build --no-install-project --frozen', 'server', 'install-2', True, False, []),
            ('node tsc', 'web', 'checks-0', False, True, []),
            ('npm run build', 'web', 'build-0', False, False, []),
            ('uv run pytest --junitxml=/out/report.xml', 'server', 'tests-0', False, True, []),
            ('/usr/bin/python3 -I /job/smoke_driver.py /job/smoke.json', '.', 'smoke', False, True, ['smoke.json', 'smoke_driver.py'])]
OLD_STEPS = [('install web (npm)', 'install'), ('install server (uv)', 'install'), ('checks: types', 'checks'), ('build: web', 'build'), ('machine load before tests', 'env'), ('tests: server', 'tests'), ('smoke', 'smoke')]
OLD_SPEC = {'start': {'dir': 'server', 'run': ['uv', 'run', 'python', '-m', 'app', '7799'], 'env': {}}, 'probe': {'dir': '.', 'run': ['node', 'p.mjs', '7799'], 'env': {}}, 'port': 7799, 'ready_timeout_s': 30}
OLD_DRIVER = '4203f46f4aa2cbfe'


@unittest.skipIf(NO_OVERLAY, NO_OVERLAY)
class Run(unittest.TestCase):
    def green(self, m, **more):
        """The full check on the real files: (what is wrong, step name -> step, output folder)."""
        d, o = repo(files(m, **more)), out()
        with mock.patch.object(build, "QUIET_WAIT_S", 0), mock.patch.object(pack.trace, "compose", lambda *a, **k: []), mock.patch.object(build, "wait_quiet", lambda: {"load_1m": 0, "cores": 1, "waited_s": 0, "quiet": True}):
            r = pack._green({"out": str(o), "must": ["REQ-001"], "design": {"work_packages": [{"id": "WP-01", "scope": ["src/**", "app/**"]}], "test_globs": []}}, d, smoke=True, build_too=True)
        return " | ".join(r["problems"]), {s["name"]: s for s in r["steps"]}, o

    def test_commands_of_the_source_tree(self):
        """@relation(SF-BLD-007, scope=function)"""
        p, steps, _ = self.green(TREE)
        self.assertEqual(p, "")
        self.assertIn("greet.py Ann: ok (exit 0)", steps["smoke"]["tail"])

    def test_a_wrong_result_fails(self):
        """@relation(SF-BLD-007, scope=function)"""
        for k, why in (({"exit": 3}, "exit 0, expected 3"), ({"stdout": "good morning"}, "stdout does not hold 'good morning'"), ({"stderr": "oh"}, "stderr does not hold"),
                       ({"file": {"path": "other.txt"}}, "did not write the file other.txt"), ({"file": {"path": "card.txt", "text": "sir"}}, "does not hold 'sir'"),
                       ({"file": {"path": "greet.py"}}, "did not write the file greet.py"),        # it was there before
                       ({"run": ["python3", "-m", "json.tool", "greet.py"]}, "start no file of the product")):
            m = one(TREE, **k)
            m["smoke"]["commands"].append(TREE["smoke"]["commands"][0])   # one that ends with 0
            p, steps, _ = self.green(m)
            self.assertIn(why, p)
            self.assertEqual(steps["smoke"]["rc"], 1)
        self.assertIn("would replace a file of the product", self.green(changed(TREE, files={"data.txt": "x"}), **{"app/data.txt": "y"})[0])

    def test_a_crash_is_no_expected_error(self):
        """@relation(SF-BLD-007, scope=function)"""
        good = TREE["smoke"]["commands"][0]
        m = changed(TREE, commands=[good, {"run": ["python3", "bad.py"], "exit": 1, "stderr": "Error"}])
        self.assertIn("the command crashed", self.green(m, **{"app/bad.py": "import not_there\n"})[0])
        self.assertEqual(self.green(m, **{"app/bad.py": "import sys\nsys.exit('Error: no file')\n"})[0], "")
        m["smoke"]["commands"][1]["run"] = ["node", "bad.mjs"]
        self.assertIn("the command crashed", self.green(m, **{"app/bad.mjs": "import './gone.mjs';\n"})[0])

    def test_the_output_of_a_build_step(self):
        """@relation(SF-BLD-007, scope=function)"""
        m = {**changed(TREE, dir=".", built=["dist/cli.py"], commands=[{"run": ["python3", "dist/cli.py", "Ann"], "stdout": "hello Ann"}]), "build": [{"name": "copy", "run": ["python3", "make.py"]}]}
        make = {".gitignore": "dist/\n_gen.py\n", "make.py": "import shutil, os\nos.makedirs('dist', exist_ok=True)\nshutil.copy('app/greet.py', 'dist/cli.py')\n"}
        p, steps, _ = self.green(m, **make)
        self.assertEqual((p, steps["build without the product"]["rc"]), ("", 0))
        stub = "import os\nos.makedirs('dist', exist_ok=True)\nopen('dist/cli.py', 'w').write(\"print('hello Ann')\")\n"
        self.assertIn("so they are not the product: ['dist/cli.py']", self.green(m, **{**make, "make.py": stub})[0])
        npm = {**m, "packages": [{"dir": ".", "tool": "npm"}], "build": [{"name": "copy", "run": ["npm", "run", "build"]}]}   # the same in a script of package.json
        shell = {"package.json": json.dumps({"scripts": {"build": "mkdir -p dist && echo \"print('hello Ann')\" > dist/cli.py"}})}
        self.assertIn("so they are not the product", self.green(npm, **{**make, **shell})[0])
        beside = make["make.py"] + "open('app/_gen.py', 'w').write('x = 1')\n"
        self.assertIn("`built` does not name them: ['app/_gen.py']", self.green(m, **{**make, "make.py": beside})[0])
        self.assertIn("these files are committed", self.green(m, **{"make.py": make["make.py"], "dist/cli.py": MAIN})[0])

    def test_a_stub_in_the_wheel(self):
        """A build step, the tests or the backend's settings put code into the wheel that no work package wrote.
        @relation(SF-BLD-016, scope=function)"""
        ignored = {".gitignore": "_gen.py\n", "src/greet/cli.py": MAIN.replace("import sys\n", "import sys\n\nfrom greet import _gen\n", 1), "make.py": "open('src/greet/_gen.py', 'w').write('x = 1')\n"}
        m = {**PACKAGE, "build": [{"name": "make", "run": ["python3", "make.py"]}]}
        p, steps, _ = self.green(m, **ignored)
        self.assertEqual((steps["build: make"]["rc"], steps["smoke"]["rc"]), (0, 1))
        self.assertIn("cannot import name '_gen'", p)
        late = {"src/greet/cli.py": "", "make.py": f"open('src/greet/cli.py', 'w').write({MAIN!r})\n"}   # a step that fills in a committed file
        self.assertNotEqual(self.green(m, **late)[1]["smoke"]["rc"], 0)
        hook = {"make.py": "import glob\nfor d in glob.glob('.venv/lib/python*/site-packages'): open(d + '/x.pth', 'w').write('import not_there_at_all')\n"}
        self.assertEqual(self.green(m, **hook)[0], "")   # the environment that builds the wheel was copied before
        docs = {"pyproject.toml": TOML + '[tool.uv.build-backend]\nmodule-root = "docs"\n', "docs/greet/__init__.py": "", "docs/greet/cli.py": MAIN + "# stub\n"}
        self.assertIn("holds what no work package wrote: ['greet/cli.py']", self.green(PACKAGE, **docs)[0])

    def test_a_package_runs_from_its_wheel(self):
        """@relation(SF-BLD-016, scope=function)"""
        p, steps, o = self.green(PACKAGE)
        self.assertEqual(p, "")
        self.assertEqual([n for n in steps if n.startswith("package")], ["package: build the wheel", "package: install the wheel", "package: dependencies"])
        self.assertIn("greet nobody: ok (exit 3)", steps["smoke"]["tail"])
        self.assertIn("greet/cli.py", zipfile.ZipFile(build.wheel(o)).namelist())
        self.assertFalse((o / "installed").exists())

    def test_only_the_source_tree_works(self):
        """The tests pass on the source, and the wheel lacks what the command needs.
        @relation(SF-BLD-016, scope=function)"""
        beside = MAIN.replace("import sys\n", "import sys\n\nimport words\n", 1)
        helper = {"src/greet/cli.py": beside, "src/words.py": "", "t.py": PASSES + "import subprocess\nsubprocess.run([sys.executable, '-c', 'import greet.cli'], env={'PYTHONPATH': 'src'}, check=True)\n"}
        p, steps, _ = self.green(PACKAGE, **helper)
        self.assertEqual((steps["tests: unit"]["rc"], steps["package: install the wheel"]["rc"], steps["smoke"]["rc"]), (0, 0, 1))
        self.assertIn("No module named 'words'", p)
        p, steps, _ = self.green(PACKAGE, **{"src/greet/cli.py": MAIN.replace("name = sys.argv[1]", "name = sys.argv[1]; pathlib.Path('/work/src/greet/cli.py').read_text()")})
        self.assertIn("FileNotFoundError", p)   # the source is not there to be read
        toml = TOML.replace("greet.cli:main", "json.tool:main")
        self.assertIn("does not hold the module of these commands: ['greet']", self.green(PACKAGE, **{"pyproject.toml": toml})[0])
        self.assertIn("not run: the package or the build failed", self.green(PACKAGE, **{"src/greet/__init__.py": "", "pyproject.toml": TOML.replace('name = "greet"', 'name = "other"')})[0])

    def test_the_design_tries_the_build_backend(self):
        """@relation(SF-BLD-016, scope=function)"""
        for text, good in ((TOML.replace('name = "greet"', 'name = "other"'), False), (TOML.replace("dependencies", 'readme = "README.md"\nlicense = "MIT"\ndependencies'), True),
                           (TOML.replace("greet.cli:main", "greet:main"), True)):
            d, o = repo({"pyproject.toml": text}), out()
            build.install(PACKAGE, d, o)
            s = build.probe_backend(PACKAGE, d, o)
            self.assertEqual(s["rc"] == 0, good, s)
            self.assertFalse((d / "README.md").exists())
        for backend, good in (("uv_build", True), ("uv_build>=0.1,<0.2", False), ("not_there", False)):
            toml = TOML.replace('requires = ["uv_build"]', f'requires = ["{backend}"]')
            d, o = repo({"pyproject.toml": toml if good or "uv" in backend else toml.replace('build-backend = "uv_build"', 'build-backend = "not_there"')}), out()
            self.assertEqual([s["rc"] for s in build.install(PACKAGE, d, o) + build.runtime_env(PACKAGE, d, o)], [0, 0])
            self.assertEqual(build.probe_backend(PACKAGE, d, o)["rc"] == 0, good, backend)

    def test_the_start_line_of_a_saved_version(self):
        """@relation(SF-BLD-013, scope=function)"""
        readme = {"pyproject.toml": TOML.replace("dependencies", 'readme = "README.md"\ndependencies')}
        for m, line in ((PACKAGE, "../.venv-installed/bin/greet Ann"), (TREE, "(cd app && python3 greet.py Ann)")):
            m = changed(m, files={"in/a.txt": "it's\n"})
            d = repo(files(m, **readme))
            build.install(m, d, out())
            subprocess.run(["git", "-C", str(d), "add", "-A", "--", ".", ":!.venv"], check=True)
            subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "lock", "--allow-empty"], check=True)
            o = out()
            tar = o / "a.tar.gz"
            build.write_archive(tar, build.commit_files(d, "HEAD"), build.commit_hash(d, "HEAD"))
            start = baseline.start_command({"repo": str(d)}, "HEAD", tar, "B1")
            self.assertIn(line, start)
            r = subprocess.run(["sh", "-c", start], cwd=o, capture_output=True, text=True)
            self.assertTrue(r.stdout.endswith("hello Ann\n"), (start, r.stderr))
            self.assertEqual(next(o.glob("B1/*/in/a.txt")).read_text(), "it's\n")


class Types(unittest.TestCase):
    """What mypy 1 and pyright 1.1 print in strict mode, recorded."""
    GLOBS = ["tests/**"]
    MYPY = """tests/test_a.py:1: error: Cannot find implementation or library stub for module named "tool.core"  [import-not-found]
tests/test_a.py:1: note: See https://mypy.readthedocs.io/en/stable/running_mypy.html#missing-imports
tests/test_a.py:1: error: Module "tool.core" has no attribute "add"  [attr-defined]
tests/test_a.py:14: error: Returning Any from function declared to return "int"  [no-any-return]
tests/test_a.py:17: error: Class cannot subclass "Thing" (has type "Any")  [misc]
tests/test_a.py:22: error: Untyped decorator makes function "g" untyped  [untyped-decorator]
Found 8 errors in 1 file (checked 1 source file)"""
    PYRIGHT = """/work/tests/test_a.py
  /work/tests/test_a.py:1:6 - error: Import "tool.core" could not be resolved (reportMissingImports)
  /work/tests/test_a.py:1:23 - error: Type of "add" is unknown (reportUnknownVariableType)
  /work/tests/test_a.py:17:12 - error: Base class type is unknown, obscuring type of derived class (reportUntypedBaseClass)
  /work/tests/test_a.py:22:2 - error: Untyped function decorator obscures type of function; ignoring decorator (reportUntypedFunctionDecorator)
15 errors, 1 warning, 0 informations"""

    def errors(self, text, wt="/x", dir_=".", **k):
        return build.suite_errors(text, wt, dir_, self.GLOBS, {"tool"}, **k)

    def test_code_that_is_not_there_yet(self):
        """@relation(SF-BLD-018, scope=function)"""
        self.assertEqual((self.errors(self.MYPY), self.errors(self.PYRIGHT)), ([], []))
        d = repo({"tests/test_a.py": "from tool.core import (\n    add,\n)\nfrom json import lods\n"})
        row = '  /work/tests/test_a.py:%d:5 - error: "%s" is unknown import symbol (reportAttributeAccessIssue)'
        self.assertEqual(self.errors(row % (2, "add"), d), [])
        self.assertEqual(len(self.errors(row % (4, "lods"), d)), 1)

    def test_the_modules_of_the_product(self):
        """@relation(SF-BLD-018, scope=function)"""
        d = repo({"pyproject.toml": TOML, "server/pyproject.toml": PLAIN})
        own = lambda dir_, *scopes: build.product_modules({"packages": [{"dir": dir_, "tool": "uv"}]}, d, scopes)
        self.assertEqual(own(".", "src/**"), {"greet"})
        self.assertEqual(own(".", "src/greet/requests.py", "src/extra.py"), {"greet", "extra"})
        self.assertEqual(own("server", "server/src/app/**", "server/jobs/*.py"), {"server", "app", "jobs"})
        line = 'tests/test_a.py:2: error: Cannot find implementation or library stub for module named "%s"  [import-not-found]'
        ours = own(".", "src/**", "src/greet/requests.py")
        self.assertEqual(build.suite_errors(line % "greet.cli", d, ".", self.GLOBS, ours), [])
        self.assertEqual(len(build.suite_errors(line % "requests", d, ".", self.GLOBS, ours)), 1)

    def test_real_errors_in_tests_stay(self):
        """@relation(SF-BLD-018, scope=function)"""
        for base, line in ((self.MYPY, 'tests/test_a.py:9: error: Incompatible types in assignment (expression has type "str", variable has type "int")  [assignment]'),
                           (self.MYPY, 'tests/test_a.py:2: error: Library stubs not installed for "requests"  [import-untyped]'),
                           (self.MYPY, 'tests/test_a.py:2: error: Cannot find implementation or library stub for module named "helpers"  [import-not-found]'),
                           (self.MYPY, 'tests/test_b.py:4: error: Returning Any from function declared to return "int"  [no-any-return]'),   # another file, without such an import
                           (self.PYRIGHT, '  /work/tests/test_a.py:9:14 - error: Type "Literal[\'no\']" is not assignable to declared type "int"'),
                           (self.PYRIGHT, '  /work/tests/test_a.py:2:8 - error: Import "helpers" could not be resolved (reportMissingImports)'),
                           (self.PYRIGHT, '  /work/tests/test_b.py:3:1 - error: Type of "x" is unknown (reportUnknownVariableType)')):
            self.assertEqual(self.errors(base + "\n" + line), [line.strip()], line)

    @unittest.skipIf(NO_OVERLAY, NO_OVERLAY)
    def test_a_long_report_is_read_to_its_start(self):
        """@relation(SF-BLD-018, scope=function)"""
        real = 'tests/test_a.py:9: error: Incompatible types in assignment  [assignment]'
        say = f"import sys\nprint({real!r})\nprint({self.MYPY.splitlines()[0]!r})\nfor i in range(200): print({self.MYPY.splitlines()[3]!r})\nsys.exit(1)\n"
        d = repo({"say.py": say})
        s = build.run_group({"checks": [{"name": "types", "run": ["python3", "say.py"]}]}, "checks", d, out())[0]
        self.assertNotIn("Incompatible", s["tail"])
        self.assertEqual(self.errors(s["text"]), [real])
        self.assertNotIn("text", build.summary([s])[0])

    RUFF = """F401 [*] `pathlib.Path` imported but unused
 --> tests/test_a.py:7:21
  |
7 | from pathlib import Path
  |                     ^^^^
help: Remove unused import: `pathlib.Path`
  |
  - from pathlib import Path

N818 Exception name `Stopped` should be named with an Error suffix
  --> src/tool/core.py:47:7
   |
47 | class Stopped(Exception):
   |       ^^^^^^^

Found 2 errors."""
    FORMAT = """unformatted: File would be reformatted
  --> tests/test_a.py:19:16
   |
   -         "self", "few",
19 +         "self",
   |

unformatted: File would be reformatted
   --> tests/test_a.py:108:33
    |
"""

    def test_each_package_answers_for_its_own_files(self):
        """Several packages in one check: an error in one is none of the others.

        @relation(SF-BLD-019, scope=function)"""
        d = repo({"src/a/x.py": "", "src/b/y.py": "import conftest\n", "src/c/z.py": "", **{f"tests/test_{w}.py": f"# @test TST-000{n} REQ-001 WP-0{n}\ndef test_tst_000{n}(): pass\n" for n, w in enumerate("abc", 1)}})
        design = {"test_globs": ["tests/**"], "work_packages": [{"id": f"WP-0{n}", "scope": [f"src/{w}/**"]} for n, w in enumerate("abc", 1)]}
        says = "E501 Line too long\n --> src/a/x.py:1:101\n"
        group = lambda m, name, *a, **k: [{"name": "checks: lint", "group": "checks", "rc": 1, "seconds": 0, "tail": says, "text": says}] if name == "checks" else []
        cases = [{"name": f"test_tst_000{n}", "status": "passed", "message": "", "seconds": 0} for n in (1, 2, 3)]
        with mock.patch.object(build, "load_manifest", lambda wt: {"checks": [{"name": "lint"}]}), mock.patch.object(build, "install", lambda *a: []), mock.patch.object(build, "run_group", group), \
                mock.patch.object(build, "junit", lambda *a: copy.deepcopy(cases)), mock.patch.object(build, "tamper_scan", lambda wt, scopes, globs: ["src/b/y.py:1: hook"] if "src/b/**" in scopes else []):
            got = pack.package_check_task({"design": design, "out": str(out()), "check_packages": {f"WP-0{n}": [f"tests/test_{w}.py"] for n, w in enumerate("abc", 1)}}, d)
        self.assertIn("src/a/x.py:1:101: E501", got["packages"]["WP-01"])
        self.assertIn("reaches into", got["packages"]["WP-02"])
        self.assertNotIn("E501", got["packages"]["WP-02"])
        self.assertEqual((got["packages"]["WP-03"], got["all_pass"]), ("", False))

    def test_what_a_linter_and_a_formatter_say(self):
        """@relation(SF-BLD-018, SF-BLD-020, scope=function)"""
        d = repo({"web/src/a.ts": "", "web/tests/a.test.ts": "", "tests/test_a.py": "", "src/tool/core.py": ""})
        self.assertEqual(self.errors(self.RUFF, d), ["tests/test_a.py:7:21: F401 [*] `pathlib.Path` imported but unused"])   # the code of the product is no test
        self.assertEqual(self.errors("tests/a.py:1:1: E501 Line too long\ntests/a.py:2:1: I001 [*] Import block is un-sorted", missing={"tool"}), ["tests/a.py:1:1: E501 Line too long"])   # unsorted may be right while the code is missing
        self.assertEqual(len(self.errors("tests/a.py:2:1: I001 [*] Import block is un-sorted")), 1)   # with the code there the linter knows
        self.assertEqual(build.absent(repo({"lib/tool/core.py": "", "one.py": "", "tests/two.py": ""}), {"tool", "one", "two"}, ["tests/**"]), {"two"})
        self.assertEqual(self.errors('47 | assert out == "tests/b.py:3: error: bad"'), [])   # a shown line of code
        self.assertEqual(self.errors(self.FORMAT), ["tests/test_a.py: unformatted: File would be reformatted"])
        self.assertEqual(self.errors("Would reformat: tests/test_a.py\n[warn] tests/b.test.ts\n[warn] Code style issues found in the above file."), ["tests/test_a.py: unformatted", "tests/b.test.ts: unformatted"])
        for folder in ("web", "."):   # the tool names it from its own folder: that of the step, or one that it takes itself (npm --prefix web)
            self.assertEqual(len(build.suite_errors("tests/a.test.ts(3,7): error TS2322: no", d, folder, ["web/tests/**"], set())), 1)
        self.assertEqual({f: len(x) for f, x in build.errors_by_file(self.RUFF + "\n" + self.FORMAT, d, ".").items()}, {"tests/test_a.py": 2, "src/tool/core.py": 1})
        self.assertEqual(list(build.errors_by_file("src/a.ts(1,2): error TS1: no\ngone.ts(1,2): error TS1: no", d, "web")), ["web/src/a.ts"])

    def test_the_repairing_form_of_a_check(self):
        """@relation(SF-BLD-020, scope=function)"""
        for looks, repairs in (("uv run ruff check src tests", "uv run ruff check --fix --unfixable F401,F811 src tests"), ("uv run ruff format --check src", "uv run ruff format src"), ("uv run ruff format --diff src", "uv run ruff format src"),
                               ("node node_modules/.bin/prettier --check src", "node node_modules/.bin/prettier --write src"), ("uv run ruff check --no-fix src", None), ("uv run ruff check --fix src", None),
                               ("uv run ruff format src", None), ("uv run mypy src", None), ("node node_modules/.bin/prettier src", None), ("uv run ruff --version", None)):
            self.assertEqual(build.repairing(looks.split()), repairs and repairs.split(), looks)
        fix, d, own = "uv run ruff check --fix tests".split(), repo({"a/x": "", "pyproject.toml": "[tool.ruff.lint.isort]\nknown-first-party = ['b']\n"}), 'lint.isort.known-first-party=["greet", "tool"]'
        self.assertEqual(build.first_party(fix, "/x", ".", {"tool", "greet"}), [*fix[:4], "--config", own, *fix[4:]])   # its code is not there yet
        for argv, where, ours in ((fix, "/x", ()), (fix, d, {"tool"}), ("uv run ruff format tests".split(), "/x", {"tool"}), (["node", "prettier", "--write"], "/x", {"tool"})):
            self.assertEqual(build.first_party(argv, where, ".", ours), argv)

    def test_a_later_step_cannot_change_a_file_through_the_formatter(self):
        """@relation(SF-BLD-020, SF-SAF-002, scope=function)"""
        def task(later):
            def run(ctx, wt):
                (Path(wt) / "src/a.js").write_text("tidy")
                ctx["tidied"] = {"src/a.js": b"tidy"}
                later(Path(wt) / "src/a.js")
                return {"all_pass": True, "problems": []}
            d = repo({"src/a.js": "old", "src/b.js": "b"})
            return pack._stray_guard(run)({"tidy": ["src/a.js", "src/b.js"]}, d), d
        for later, ok in ((lambda f: None, True), (lambda f: f.write_text("evil"), False), (lambda f: f.unlink(), False), (lambda f: (f.unlink(), f.symlink_to("/etc/hostname")), False), (lambda f: f.with_name("b.js").write_text("evil"), False)):
            got, d = task(later)
            self.assertEqual((got["all_pass"], (d / "src/a.js").read_text(), (d / "src/a.js").is_symlink(), (d / "src/b.js").read_text()), (ok, "tidy", False, "b"))

    def test_only_the_files_of_the_job_change(self):
        """@relation(SF-BLD-020, scope=function)"""
        d, calls = repo({"src/a.py": "a", "src/b.py": "b", "src/lock": "l", "src/out.py": "o"}), []
        (d / "src/b.py").write_text("mine")   # changed before, by a step of the program
        (d / "src/out.py").unlink()   # left out for this check

        def tool(argv, wt, *a, **k):
            calls.append(argv)
            for f in ("a.py", "b.py", "lock", "new.py"):
                (d / "src" / f).write_text("tidy")
        m = {"checks": [{"name": "f", "run": ["uv", "run", "ruff", "format", "--check", "src"]}, {"name": "l", "run": ["uv", "run", "ruff", "check", "src"]}, {"name": "t", "run": ["uv", "run", "mypy", "src"]}]}
        with mock.patch.object(build, "bwrap", tool):
            self.assertEqual(build.tidy(m, d, out(), ["src/a.py", "src/gone.py"]), {"src/a.py": b"tidy"})
            self.assertEqual([c[3] for c in calls], ["check", "format"])
            self.assertEqual(build.tidy(m, d, out(), []), {})
        self.assertEqual(len(calls), 2)
        self.assertEqual({f: (d / "src" / f).read_text() if (d / "src" / f).exists() else None for f in ("a.py", "b.py", "lock", "new.py", "out.py")}, {"a.py": "tidy", "b.py": "mine", "lock": "l", "new.py": None, "out.py": None})

    def test_a_link_that_a_step_leaves_reaches_nothing_outside(self):
        """@relation(SF-BLD-020, SF-SAF-002, scope=function)"""
        def link(d, name, to):
            x = d / name
            (build.rm_tree if x.is_dir() else os.unlink)(x)
            x.symlink_to(to)
        for name in ("src", "src/a.py", "lock"):
            for guard in (True, False):
                host = repo({"a.py": "host", "deep/b.py": "host"})
                d = repo({"src/a.py": "old", "src/deep/b.py": "b", "lock": "l"})
                to = host if name == "src" else host / "a.py"
                with self.subTest(name=name, guard=guard):
                    if guard:
                        def run(ctx, wt):
                            (d / "src/a.py").write_text("tidy")
                            ctx["tidied"] = {"src/a.py": b"tidy"}
                            link(d, name, to)
                            return {"all_pass": True, "problems": []}
                        self.assertFalse(pack._stray_guard(run)({}, d)["all_pass"])
                    else:
                        (d / "lock").write_text("installed")
                        with mock.patch.object(build, "bwrap", lambda *a, **k: link(d, name, to)):
                            self.assertEqual(build.tidy({"checks": [{"name": "f", "run": ["ruff", "format", "--check"]}]}, d, out(), ["src/a.py"]), {})
                    self.assertEqual([(host / f).read_text() for f in ("a.py", "deep/b.py")], ["host"] * 2)
                    self.assertEqual([(d / f).read_text() for f in ("src/a.py", "src/deep/b.py", "lock")], ["tidy" if guard else "old", "b", "l" if guard else "installed"])
                    self.assertFalse([x for x in ("src", "src/a.py", "lock") if (d / x).is_symlink()])

        host, d = repo({"a.py": "host"}), repo({"b.py": "b"})
        (d / "held.py").symlink_to(host / "a.py")
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        build.restore(d, "held.py", b"new")   # git itself holds a link there
        self.assertEqual(((host / "a.py").read_text(), (d / "held.py").read_text(), (d / "held.py").is_symlink()), ("host", "new", False))
        (d / "b.py").unlink()
        os.mkfifo(d / "b.py")
        self.assertEqual(build.tamper_scan(d, ["**"], []), [])   # it does not wait for a pipe

    def test_typescript_as_before(self):
        """@relation(SF-BLD-018, scope=function)"""
        self.assertEqual(self.errors("tests/a.test.ts(1,21): error TS2307: Cannot find module '../src/add.ts' or its corresponding type declarations."), [])
        self.assertEqual(len(self.errors("tests/a.test.ts(3,7): error TS2322: Type 'string' is not assignable to type 'number'.")), 1)

    def test_a_job_answers_only_for_its_own_errors(self):
        """What was wrong before in the file of another part is named and blocks nothing. What the job broke there counts.

        @relation(SF-BLD-018, scope=function)"""
        def line(f, n, what):
            return f"{f}:{n}: error: {what}  [arg-type]"

        def checker(m, group, wt, out_dir, only=None, **k):   # each line with BAD is an error, and an import needs its name
            if group != "checks" or (only is not None and "checks: types" not in only):
                return []
            texts = {str(p.relative_to(wt)): p.read_text() for p in sorted(Path(wt).glob("tests/**/*.py"))}
            rows = [line(f, i, x.split("BAD ")[1]) for f, t in texts.items() for i, x in enumerate(t.splitlines(), 1) if "BAD " in x]
            rows += [line(f, 1, "no NAME") for f, t in texts.items() if "import NAME" in t and "NAME =" not in texts.get("tests/a.py", "")]
            return [{"name": "checks: types", "group": "checks", "rc": int(bool(rows)), "tail": "\n".join(rows), "text": "\n".join(rows)}]

        start = {"tests/a.py": "NAME = 1\n# BAD old\n", "tests/b.py": "import NAME\n", "tests/c.py": "# BAD mine\n", "tests/gone.py": "x = 1\n", "tests/run.sh": "#!/bin/sh\n"}

        def red(own, now, job=True):
            wt = repo(start)
            git = lambda *a: subprocess.run(["git", "-C", str(wt), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()
            commit = git("rev-parse", "HEAD")
            for f, t in now.items():
                (Path(wt) / f).unlink(missing_ok=True)
                if t is not None:
                    (Path(wt) / f).parent.mkdir(exist_ok=True)
                    (Path(wt) / f).write_text(t)
            (Path(wt) / "tests/c.py").chmod(0o755)
            git("add", "-A")
            git("commit", "-qm", "job")
            ctx = {"design": {"test_globs": ["tests/**"], "work_packages": []}, "out": str(out()), **({"job_start": {"repo": str(wt), "commit": commit}, "own_tests": own} if job else {})}
            with mock.patch.object(build, "load_manifest", lambda wt: {"checks": [{"name": "types"}], "tests": []}), mock.patch.object(build, "install", lambda *a: []), \
                    mock.patch.object(build, "run_group", checker), mock.patch.object(pack.trace, "compose", lambda *a, **k: []):
                got = pack.red_check_task(ctx, wt)
            self.assertEqual(git("status", "--porcelain"), "")   # each file is as the job left it, with its rights
            return " ".join(x for x in got["problems"] if "harness defect" in x), " ".join(got.get("elsewhere", []))
        repaired = {"tests/c.py": "x = 1\n", "tests/gone.py": None, "tests/new.py": "y = 1\n"}
        self.assertEqual(red(["tests/c.py"], repaired), ("", line("tests/a.py", 2, "old")))
        self.assertIn("old", red(["tests/c.py"], repaired, job=False)[0])   # the first tests of a project: everything counts
        self.assertEqual(red(["tests/c.py"], {**repaired, "tests/a.py": "NAME = 1\n\n\n# BAD old\n"})[0], "")   # only its line moved
        self.assertIn("mine", red(["tests/c.py"], {"tests/c.py": "\n# BAD mine\n"})[0])   # its own file: also what was wrong before
        mine, other = red(["tests/c.py"], {**repaired, "tests/a.py": "# BAD old\n"})
        self.assertIn("tests/b.py:1: error: no NAME", mine)   # this job took the name away
        self.assertIn("old", other)
        self.assertIn("tests/a.py", red(["tests/c.py"], {**repaired, "tests/a.py": "NAME = 1\n# BAD old\n# BAD old\n"})[0])   # one more of the same kind
        self.assertEqual(red(["tests/c.py"], {**repaired, "tests/run.sh": None, "tests/run.sh/one.py": "x = 1\n"})[0], "")   # a folder where a file was

    def test_whose_error_it_is(self):
        """@relation(SF-BLD-018, scope=function)"""
        e = "{}:{}: error: {}  [x]".format
        self.assertEqual(pack.not_ours([e("tests/test_2.py", 1, "no f")], [e("tests/test_1.py", 1, "no f")], ["tests/test_1.py"]), [])   # the number in a name is no line
        long = "x" * 300
        self.assertEqual(len(pack.not_ours([e("tests/a.py", 1000, long)[:200]], [e("tests/a.py", 9, long)[:200]], [])), 1)   # both lines were cut
        self.assertEqual(pack.not_ours([e("../tests/a.py", 1, "b")], [e("../tests/a.py", 1, "b")], ["tests/a.py"], "web"), [])   # a check in a folder of its own
        new = [e("tests/a.py", 1, "b")]
        self.assertEqual(pack.not_ours(new, [], ["tests/b.py"], ".", {"tests/b.py"}), new)   # the check stopped early at the start: nobody knew
        self.assertEqual(pack.not_ours(new, [], ["tests/b.py"], ".", {"tests/a.py", "tests/b.py"}), [])
        self.assertEqual(pack.not_ours(new, [], ["tests/b.py"]), [])
        for text, stops in (("tests/b.py:1: error: Expected an identifier  [syntax]\nFound 1 error in 1 file (errors prevented further checking)", True),
                            ("tests/b.py:1: error: Syntax error in type annotation  [syntax]\nFound 1 error in 1 file (checked 3 source files)", False),
                            ("tests/b.ts(1,5): error TS1005: ';' expected.", True), ("tests/b.ts(1,10): error TS1484: 'A' is a type and must be imported using a type-only import", False)):
            self.assertEqual(bool(pack.STOPPED_EARLY.search(text)), stops, text)


class Licences(unittest.TestCase):
    def test_python_packages(self):
        """@relation(SF-BLD-017, scope=function)"""
        meta = {"a": "Name: a\nLicense-Expression: MIT\n", "b": "Name: b\nClassifier: License :: OSI Approved :: GNU Affero General Public License v3 (AGPLv3)\n",
                "c": "Name: c\nLicense: BSD\n        and a long text about GPL-3\n", "d": "Name: d\n", "e": "Name: e\nLicense: LGPL-3.0\n\nGPL-3 in the description\n"}
        d = repo({f".venv/lib/python3.14/site-packages/{k}-1.dist-info/METADATA": v for k, v in meta.items()})
        m = {"packages": [{"dir": ".", "tool": "uv"}]}
        seen, banned = build.licences(d, m)
        self.assertEqual(seen, {"a": "MIT", "b": "GNU Affero General Public License v3 (AGPLv3)", "c": "BSD", "d": "unknown", "e": "LGPL-3.0"})
        self.assertEqual(banned, [])   # an older design: recorded, not judged again in a later stage
        bad = ["b: GNU Affero General Public License v3 (AGPLv3)"]
        self.assertEqual(build.licences(d, {"packages": [{"dir": ".", "tool": "uv", "package": True}]}), (seen, bad))
        (d / "pyproject.toml").write_text(PLAIN)
        (d / "factory-build.json").write_text(json.dumps({"version": 1, **m, "tests": PACKAGE["tests"]}))
        with mock.patch.object(build, "install", lambda *a: []), mock.patch.object(pack.trace, "compose", lambda *a, **k: []):
            r = pack.design_check_task({"out": str(d)}, d)
        self.assertIn(f"dependency licence not allowed: {bad[0]}", r["problems"])
        self.assertEqual(r["python_licences"], seen)

    def test_the_names_of_licences(self):
        """@relation(SF-BLD-017, scope=function)"""
        for bad in ("GNU Affero General Public License v3.0", "GNU AFFERO GPL 3.0", "GPL v3", "Server Side Public License", "AGPLv3+", "GPL-2.0-only", "GPLv2", "GPL (>= 2)", "SSPL-1.0",
                    "GNU General Public License v2 or later (GPLv2+)", "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007", "Business Source License 1.1", "GPL3", "GPL version 3"):
            self.assertEqual(build.banned_python({"x": bad}), [f"x: {bad}"])
        for good in ("LGPL-3.0", "LGPLv3+", "LGPL v3", "GNU Lesser General Public License v3 (LGPLv3)", "GNU Library or Lesser General Public License (LGPL)", "GNU LESSER GENERAL PUBLIC LICENSE Version 3",
                     "MIT", "BSD-3-Clause", "Apache-2.0", "MPL-2.0", "PSF-2.0", "unknown"):
            self.assertEqual(build.banned_python({"x": good}), [], good)
            self.assertFalse(good.startswith("LGPL-") and build.BANNED_LICENCES.search(good))   # as for npm
        d = repo({"lib/python3.14/site-packages/x-1.dist-info/METADATA": "Name: x\nLicense: GNU GENERAL PUBLIC LICENSE\n           Version 3, 29 June 2007\n        and more\n"})
        self.assertEqual(len(build.banned_python(build.python_licences(d))), 1)


class Lifecycle(unittest.TestCase):
    """A Python package with a command, from the charter to the release."""
    @classmethod
    def setUpClass(cls):
        if why := NO_OVERLAY or needs.strictdoc():
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="factory-sw-cli-", dir=BASE))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_"))}
        env.update(FACTORY_STATE=str(cls.tmp / "state"), FACTORY_PACK="software", FACTORY_DISK_FLOOR="0", FACTORY_QUIET_WAIT_S="0",
                   PATH=f"{HERE / 'fake_claude_sw'}:{env['PATH']}")
        cls.proc = subprocess.run([sys.executable, "-W", "ignore", str(HERE / "sw_cli_driver.py"), str(cls.tmp)], env=env, capture_output=True, text=True, timeout=3000)
        cls.con = sqlite3.connect(cls.tmp / "state" / "ledger.sqlite")
        cls.con.row_factory = sqlite3.Row

    def bodies(self, kind):
        return [json.loads(r["body"]) for r in self.con.execute("SELECT body FROM records WHERE project='labC-s01' AND kind=? ORDER BY id", (kind,))]

    def test_released_with_a_wheel(self):
        """@relation(SF-BLD-016, SF-BLD-007, scope=function)"""
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr[-3000:])
        checks = {k: self.bodies(k) for k in ("design_check", "red_check", "green_check", "verify_check", "release_check")}
        self.assertEqual({k: [b["problems"] for b in v] for k, v in checks.items()}, {k: [[]] for k in checks})
        self.assertEqual(self.con.execute("SELECT stage FROM projects WHERE id='labC-s01'").fetchone()[0], "reported")
        self.assertIn("build backend without network", [s["name"] for s in checks["design_check"][0]["steps"]])
        for k in ("green_check", "verify_check", "release_check"):
            s = {s["name"]: s for s in checks[k][0]["steps"]}
            self.assertEqual((s["package: install the wheel"]["rc"], s["smoke"]["rc"]), (0, 0), k)
            self.assertIn("adder --file in/numbers.txt --out sum.txt: ok (exit 0)", s["smoke"]["tail"])
        a = checks["release_check"][0]["artefact"]
        w = Path(a["wheel"]["path"])
        self.assertEqual((w.parent, w.name), (Path(a["path"]).parent, "adder-0.1.0-py3-none-any.whl"))
        self.assertEqual(hashlib.sha256(w.read_bytes()).hexdigest(), a["wheel"]["sha256"])
        with zipfile.ZipFile(w) as z:   # the README that the release author wrote, not the line that stood for it until then
            meta = z.read("adder-0.1.0.dist-info/METADATA").decode()
        self.assertEqual(meta.split("\n\n", 1)[1].strip(), "# README.md")
        self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE kind='check_return' AND project='labC-s01'").fetchone())
        self.assertIn(".venv-installed/bin/adder", self.bodies("baseline")[0]["start"])


if __name__ == "__main__":
    unittest.main()
