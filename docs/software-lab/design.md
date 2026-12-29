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

## What the program checks

[`design_check_task`](../../factory/packs/software/pack.py):

- Every MUST has a design element and a work package. To defer one, the designer must raise a blocking question that names it.
- No two work packages may write the same file, and none may write the tests, the documents or the manifests ([`overlaps`, `scope_problems`](../../factory/packs/software/pack.py)).
- Every requirement has an entry in the verification plan, with an instrument that fits.
- The manifest is valid, the dependencies install, and no npm package has a licence on the banned list ([`BANNED_LICENCES`](../../factory/packs/software/build.py)).
- If the plan uses screenshots or a smoke start, the manifest declares them. Declare a smoke start in any case: the later checks fail without one.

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

| What happens | Where it goes |
|---|---|
| The check fails, or the adjudicator says REVISE | The designer |
| The adjudicator finds the defect in the requirements | [Requirements](requirements.md) |
| StrictDoc itself fails, and nothing else is wrong (here and in all later stages) | The owner |
| Tests or build show later that the design is wrong | Back to this stage. Manifests and tests are unfrozen ([`reopen`](../../factory/packs/software/pack.py)) |

---

[← 1 Requirements](requirements.md) · [Overview](README.md) · [3 Tests →](tests.md)
