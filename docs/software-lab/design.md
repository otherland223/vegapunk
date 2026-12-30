[← 1 Requirements](requirements.md) · [Overview](README.md) · [3 Tests →](tests.md)

# Stage 2: Design

**The question of this stage: how will it work, who may write which file, and how will each requirement be proven?**

## What comes in

- The accepted [requirements](requirements.md), as document and record.
- The charter, the machine survey, and all questions answered so far.

## Who works

The **designer** ([prompt](../../factory/packs/software/prompts/design.md)). It writes the design and the manifests, but no code. There is one design phase for the whole product.

## What must come out

| File | Strict form |
|---|---|
| `docs/design.md` ([example](example/tool-shelf/docs/design.md)) | Free text. The prompt asks for components, interfaces, data flow, security, decisions, the requirement trace and the work packages |
| `factory-build.json` ([example](example/tool-shelf/factory-build.json)) | The build manifest: every command that will ever install, check, build, test or start the product. Closed form ([`manifest_problems`](../../factory/packs/software/build.py)) |
| `package.json`, `pyproject.toml`, `tsconfig.json`, where used ([example](example/tool-shelf/package.json)) | All dependencies. Nobody can add one later without a new design round |
| The record `design` ([example](example/records/design.json)) | Components, decisions, trace, deferred requirements, work packages, test folders, verification plan, toolchain |

Two parts of the record steer everything that follows. **Work packages** say who may write where:

```json
{
  "id": "WP-02",
  "title": "HTTP server",
  "scope": ["src/server/**"],
  "reqs": ["REQ-001", "REQ-002", "REQ-003"],
  "depends": ["WP-01"],
  "contracts": ["GET /tools", "POST /loans", "the content of the log"]
}
```

The **verification plan** says how each requirement will be proven:

```json
{
  "req": "REQ-003",
  "instrument": "code-inspection",
  "level": "system",
  "how": "read every log statement under src/ and what it receives"
}
```

| Instrument | Fits a requirement verified by |
|---|---|
| `unit-test`, `ui-test`, `smoke` | test |
| `screenshot-judge`, `code-inspection` | inspection |
| `owner-demonstration` | demonstration |

### A command-line product

The smoke step in the build manifest has two forms, and the design chooses one: `start` and `probe` for a service, as in the example, or `commands`. This is the whole manifest of a Python package with the command `mytool`:

```json
{
  "version": 1,
  "packages": [{"dir": ".", "tool": "uv", "package": true}],
  "checks": [{"name": "types", "run": ["uv", "run", "mypy", "tests"]}],
  "tests": [{"name": "suite", "run": ["uv", "run", "pytest", "--junitxml={report}", "tests"]}],
  "smoke": {
    "files": {"in/a.csv": "x,1\ny,2\n"},
    "commands": [
      {"run": ["mytool", "sum", "in/a.csv", "--out", "sum.txt"], "stdout": "2 rows", "file": {"path": "sum.txt", "text": "3"}},
      {"run": ["mytool", "sum", "none.csv"], "exit": 2, "stderr": "no such file"}
    ]
  }
}
```

Each command needs its exit code (0 when left out) and a text or a file that must come out. The program refuses a command that starts no file of the product, one that expects nothing or only a text from its own arguments, settings that would load something else, and a step in which no command does real work and ends with 0 ([`command_problems`](../../factory/packs/software/build.py)).

With `"package": true` the program builds a wheel without network, from the files that git keeps, and installs it into a fresh environment. The wheel may hold only what a work package wrote. The commands run there, without the source tree. Its `pyproject.toml` may say `readme = "README.md"`: until the release writes that file, the build uses one line in its place. Without `package`, a command is `node <file>`, `python3 <file>` or `python3 -m <module>`. The file belongs to a work package, or `built` names it as the output of a build step. The build then runs once more without the code of the work packages, and a file that comes out the same is refused.

## What the program checks

[`design_check_task`](../../factory/packs/software/pack.py):

- Every MUST has a design element and a work package. To defer one, the designer must raise a blocking question that names it.
- No two work packages may write the same file, and none may write the tests, the documents or the manifests ([`overlaps`, `scope_problems`](../../factory/packs/software/pack.py)).
- Every requirement has an entry in the verification plan, with an instrument that fits.
- The manifest is valid, the dependencies install, and no npm or Python package has a licence on the banned list ([`BANNED_LICENCES`](../../factory/packs/software/build.py)).
- No code of the project runs during an install. The metadata of a Python project is plain text in `pyproject.toml`, npm gets only versions from the registry, and there is no `.npmrc` ([`python_problems`, `npm_problems`](../../factory/packs/software/build.py)). No test folder covers a file that an install reads.
- The build backend of a Python package builds it with empty modules, without network.
- If the plan uses screenshots or a smoke step, the manifest declares them. Declare a smoke step in any case: the later checks fail without one.

The program then writes `design-trace.sdoc` ([example](example/tool-shelf/docs/sdoc/design-trace.sdoc)): each component and work package, linked to its requirements.

## Who reviews

The primed and the unprimed reviewer, then the adjudicator. The unprimed reviewer opens the design, the manifests and the requirements.

## What is handed over

| To | What |
|---|---|
| [Tests](tests.md) | The interfaces in `docs/design.md`, the test folders and the verification plan |
| [Build](build.md) | The work packages, in order, each with its write scope |

On ACCEPT the manifests are **frozen**: later runs cannot change them ([`on_accept`](../../factory/packs/software/pack.py)).

## When it goes back

For projects from before 31 December 2026. Newer ones [repair the part and stay in their stage](repairs.md).

| What happens | Where it goes |
|---|---|
| The check fails, or the adjudicator says REVISE | The designer |
| The adjudicator finds the defect in the requirements | [Requirements](requirements.md) |
| StrictDoc itself fails, and nothing else is wrong (here and in all later stages) | The owner |
| Tests or build show later that the design is wrong | Back to this stage. Manifests and tests are unfrozen ([`reopen`](../../factory/packs/software/pack.py)) |

---

[← 1 Requirements](requirements.md) · [Overview](README.md) · [3 Tests →](tests.md)
