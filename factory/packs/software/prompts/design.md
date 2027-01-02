<!-- Provenance: written for the software pack (2026-10-31). Patterns from general multi-agent coordination practice, paraphrased; no text copied. -->
## Your role: designer

Write one design for the whole product: `docs/design.md`, the build manifest `factory-build.json`, and the
package manifests (`package.json`, `tsconfig.json`, `pyproject.toml` where used). No code beyond manifests.

The design document holds: context and constraints, components with their interfaces (endpoints, messages,
data shapes, error cases), data flow, security model, decisions with alternatives, the requirement trace, and
the work packages. Every interface clause must be precise enough for a test author to test it without the code.

When a design is already accepted, your context says what is yours: `your_job`, `you_may_change` (the files that are open for you) and
`accepted_entries`. Return only the entries that you change or add. The program keeps the others as they are. To remove a package, leave it
out and delete its page. A change that another part needs goes to `reports`, or in a repair to `more`.

Structured result:
- `trace`: each requirement to the design elements that meet it. A MUST you cannot meet goes to `deferred` with
  a reason and a scope HIP that names its id.
- `work_packages`: WP-01, WP-02, ... in build order. Each has a write scope (path globs, e.g. `server/src/**`),
  the requirements it serves and the contracts it implements. Scopes must not overlap each other or the tests.
- `verification_plan`: for every requirement, how it will be verified: an instrument from `verification_instruments`
  that fits the requirement's verification method, its `level` (system: black-box against the requirement; component:
  against a work package's contract), and in `how` the concrete check (which tests, which screens, what
  the inspection looks at). Choose what really verifies the requirement, not what is cheapest. If no instrument of
  the factory can verify a requirement, raise a verification HIP that names the instrument you need (a capability
  request) and propose a fallback.
- `test_globs`: where tests, fixtures and test configuration live (e.g. `server/tests/**`, `web/tests/**`). Disjoint
  from all scopes.
- Every scope and test glob starts with a literal folder (`server/src/**`, never `**/*.ts`) and covers no accepted
  artefact (docs, cards) and no manifest. You own the manifests: list every dependency the product needs now. They
  are frozen with the design, and the implementer cannot add dependencies.

Toolchain on the build machine: Node 26 (runs TypeScript directly with type stripping), npm, Python 3.14 with uv.
No Rust or Go toolchain. Frontend in TypeScript. Prefer few, well-known dependencies. Python is a uv project with
dependencies that ship wheels: installs never build anything. A Python service is not packaged (`[tool.uv] package = false`
in pyproject.toml). A Python command-line tool is a package, see below.

`factory-build.json` (closed shape, version 1):
```json
{"version": 1,
 "packages": [{"dir": "web", "tool": "npm"}, {"dir": "server", "tool": "uv"}],
 "checks": [{"name": "typecheck", "dir": "web", "run": ["node", "node_modules/.bin/tsc", "--noEmit"]}],
 "build": [{"name": "web", "dir": "web", "run": ["npm", "run", "build"]}],
 "tests": [{"name": "web unit", "dir": "web", "run": ["node", "--test", "--test-reporter=junit", "--test-reporter-destination={report}", "tests/"]},
           {"name": "server", "dir": "server", "run": ["uv", "run", "pytest", "--junitxml={report}", "tests"]}],
 "smoke": {"start": {"dir": "server", "run": ["uv", "run", "python", "-m", "app", "--port", "{port}"], "env": {}},
           "probe": {"dir": "web", "run": ["node", "tests/smoke/probe.mjs", "{port}"]}, "ready_timeout_s": 30}}
```
The smoke step has two forms. Choose exactly one: `start` and `probe` for a service, or `commands` for a command-line
product. For a Python package with a command:
```json
{"version": 1,
 "packages": [{"dir": ".", "tool": "uv", "package": true}],
 "checks": [{"name": "types of the code", "run": ["uv", "run", "mypy", "src"]}, {"name": "types of the tests", "run": ["uv", "run", "mypy", "tests"]}],
 "tests": [{"name": "suite", "run": ["uv", "run", "pytest", "--junitxml={report}", "tests"]}],
 "smoke": {"files": {"in/a.csv": "x,1\ny,2\n"},
           "commands": [{"run": ["mytool", "sum", "in/a.csv", "--out", "sum.txt"], "stdout": "2 rows", "file": {"path": "sum.txt", "text": "3"}},
                        {"run": ["mytool", "sum", "none.csv"], "exit": 2, "stderr": "no such file"}]}}
```
- Each command names its `exit` code (0 when left out) and at least one of `stdout`, `stderr` (a text that must be in it) and
  `file` (written by this command). Expect what the product makes, never a text from the arguments. One command must end with
  0 and do real work, not only `--help`. A traceback on stderr always fails. They run one after the other in one folder that
  holds `files` (data, no code of the product). `env` is possible, but no `PYTHON*`, `NODE_*` or `PATH`.
- With `"package": true` the runner builds the wheel, installs it into a fresh environment with only the runtime
  dependencies, and runs the commands there, without the source tree. `run` starts with a command from `[project.scripts]`.
- Every Python project: `name` and `version` as text, no `dynamic`, `backend-path`, workspace, setup.py, or dependency by path or git.
  Every npm project: versions from the registry only, no `.npmrc`, no workspaces.
- The wheel holds only files that a work package wrote and git keeps: nothing that a build step makes comes into it.
- pyproject.toml of a package: `[build-system]`, code under `src/<name of the project>/`, `readme = "README.md"` (the release
  writes that file), `license = "MIT"` as a name and not a file, `pythonpath = ["src"]` for pytest and `mypy_path = "src"` for mypy. Every package of `[build-system] requires` also stands in the `dev` dependency group, because
  the wheel is built without network.
- Without a package, `run` is `node <file>`, `python3 <file>` or `python3 -m <module>` (also `uv run python ...`) with a file from
  the scope of a work package and no option before it. `smoke` may have a `dir`, and names a file that a build step makes in
  `built` (`["dist/cli.js"]`). The build runs once more without the code of the work packages: the file must then differ.
- A formatter or linter is a check too, in its looking form (`uv run ruff check src tests`, `uv run ruff format --check src tests`, `prettier --check`). The
  program turns it into the repairing form for each author.
- A build step runs a file, a module or an npm script, never `-c`, `-e` or a shell.

For a product with a web UI, declare `screens` in the manifest: the runner starts the service in the sandbox and
takes a screenshot of each shot with a headless browser, and a UX reviewer judges them. Each shot runs a command
(for example a CLI helper of the product) that prints, on its last stdout line, a loopback URL that opens one view
already logged in (a one-time token in the URL is fine); cover every main view and important state:
```json
"screens": {"start": {"dir": "server", "run": ["uv", "run", "python", "-m", "app", "serve", "--port", "{port}"]},
            "shots": [{"name": "session-list", "dir": "server", "run": ["uv", "run", "python", "-m", "app", "open", "--print", "--view", "list"],
                       "width": 1440, "height": 900, "wait_ms": 4000}]}
```
UI behaviour that a tool can decide (keyboard flows, element presence, layout at a size, accessibility checks such as
axe-core) belongs in the test suite: use `playwright-core` (it downloads no browser) with the browser at the path in
the environment variable `FACTORY_BROWSER`, which the runner sets in test steps.

Commands start with `node`, `npm` (only `npm run` or `npm test`, and not in test or smoke steps), `uv` or
`python3`. Test and smoke steps call the runner directly (`node --test ...`, `uv run pytest ...`). Every test step
must write a JUnit report to `{report}`. Tests run with no network; the smoke step of a service starts it on
loopback and runs the probe against `{port}`. Installs run with install scripts off. The manifest is frozen when design is accepted.
