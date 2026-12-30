[← 4 Build](build.md) · [Overview](README.md) · [6 Release →](release.md)

# Stage 5: Verify

**The question of this stage: is each requirement met, and what is the evidence?**

## What comes in

- The product from the [build](build.md).
- The requirements, and the verification plan from the [design](design.md).
- Findings that an earlier stage accepted as conditions.
- The result of the program's check. In this stage the check runs **first**, so the author reports from measured results.

## Who works

The **verifier** ([prompt](../../factory/packs/software/prompts/verify.md)). It may write one file. It takes test results from the program and reads the code for everything that a test cannot show.

## What must come out

| File | Strict form |
|---|---|
| `docs/verification.md` ([example](example/tool-shelf/docs/verification.md)) | The requirement matrix and the residuals, as text |
| The record `verification` ([example](example/records/verify.json)) | `matrix` and `residuals`, as data |

A line of the matrix:

```json
{
  "req": "REQ-003",
  "verdict": "verified",
  "method": "inspection",
  "evidence": ["src/server/server.ts:35 is the only log statement; it gets method, path without query, and status"]
}
```

| Field | Allowed |
|---|---|
| `verdict` | `verified`, `partly`, `not_verified`, `deferred` |
| `method` | `test`, `inspection`, `demonstration` |
| `bucket` of a residual | `fixed`, `classified` (a known limit), `blocked_on_human`, `unfixed_ours` |

## What the program checks

**Before the verifier**, [`verify_check_task`](../../factory/packs/software/pack.py) repeats the full check of the build and counts the tests per requirement ([example, shortened](example/records/verify-check-short.json)):

```json
"REQ-002": { "tests": 2, "passed": 2, "failed": [], "skipped": 0, "ok": true }
```

**After the verifier**, [`check_output`](../../factory/packs/software/pack.py) compares the report with that count:

- "Verified by test" is refused for a MUST planned as test, if the program has no passing test for it.
- No MUST may be missing from the matrix.

The gate stays closed while a MUST is `partly` or `not_verified` ([`gate_checks`](../../factory/packs/software/pack.py)).

## Who reviews

The primed, the unprimed and the UX reviewer, then the adjudicator. The unprimed reviewer opens the verification report and the trace documents.

## What is handed over

`docs/verification.md` and its record go to [Release](release.md). The program also writes `verification-trace.sdoc`. At this point it knows only the test results. Requirements verified by inspection still show `NOT_VERIFIED`; the verdicts of the verifier are added in the release check.

## When it goes back

For projects from before 31 December 2026. Newer ones [repair the part and stay in their stage](repairs.md).

| What happens | Where it goes |
|---|---|
| The check finds a product defect | [Build](build.md) |
| The verifier lists a defect as `unfixed_ours` | [Build](build.md) |
| Nothing fails, but tests were skipped | [Tests](tests.md) |
| The report contradicts the program's count | The verifier |
| The adjudicator says REVISE | The verifier, or the earlier stage that owns the defect |

**Known gap:** a MUST that only the owner can demonstrate has no clean way through yet. While it waits for the owner it is not verified, so the gate stays closed.

---

[← 4 Build](build.md) · [Overview](README.md) · [6 Release →](release.md)
