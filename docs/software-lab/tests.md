[← 2 Design](design.md) · [Overview](README.md) · [4 Build →](build.md)

# Stage 3: Tests

**The question of this stage: which tests will show that the product does what was asked, before anybody writes it?**

## What comes in

- The accepted [requirements](requirements.md) with their acceptance criteria.
- The accepted [design](design.md): interfaces, verification plan, test folders and test commands.

## Who works

The **test author** ([prompt](../../factory/packs/software/prompts/tests.md)). It is not the later implementer. It may write only in the test folders that the design names.

## What must come out

| File | Strict form |
|---|---|
| Test files in the test folders ([`shelf.test.ts`](example/tool-shelf/tests/shelf.test.ts), [`api.test.ts`](example/tool-shelf/tests/api.test.ts)) | Each test has a fixed id, and a comment line links it to what it proves: `REQ-002`, `WP-01` or both |
| The smoke probe of a service, where the manifest names one ([`probe.mjs`](example/tool-shelf/tests/probe.mjs)) | A small program that asks the running service and exits with 0 or an error |
| The record `tests` ([example](example/records/tests.json)) | Each file with its requirements and its number of cases, plus `fixtures` |

There are two levels, and the link shows which one it is:

```ts
// System level: the product from the outside, against a requirement
// @test TST-0002 REQ-002
test("TST-0002 a second loan gets 409 and names the tool", ...)

// Component level: one work package against its contract in the design
// @test TST-0005 WP-02
test("TST-0005 answers 404 for an unknown tool or path and 400 for a bad body", ...)
```

The program reads these lines. They become the links in the [trace](trace.md), and the id stays the same when other tests come or go.

The example was made before tests had fixed ids. It keeps the old form, with the requirement in the name of the test. Older projects still work this way.

## What the program checks

[`red_check_task`](../../factory/packs/software/pack.py) runs the suite in the sandbox. The suite must fail for the right reason:

- Every MUST that is verified by test is cited in a test file. Every work package is cited too.
- The suite runs and writes a JUnit report.
- No MUST has only passing tests. A test that passes with no product tests nothing. (After a return from the build this rule is off, because the code exists.)
- No test is skipped.
- Every test has its own id, and no link stands in the name.
- Static checks may fail because product code is missing, but not because of an error in a test file. The messages of TypeScript, mypy and pyright are known ([`suite_errors`](../../factory/packs/software/build.py)).

For the example, the check gives this result (shortened):

```json
{ "all_pass": true, "cases": 2, "declared": 5, "passing_before_code": 0 }
```

`all_pass` means that the **check** passed, not the tests. Both test files fail to load, because there is no code. That is correct. The five declared tests become the floor: later checks fail if fewer cases run.

## Who reviews

The primed and the unprimed reviewer, then the adjudicator. The unprimed reviewer opens the tests, the design and the requirements.

## What is handed over

The test suite goes to [Build](build.md). On ACCEPT it is **frozen**: the program stores the hash of each file, and a run that changes one fails ([`freeze`](../../factory/packs/software/pack.py), [`post_run_checks`](../../factory/core/runner.py)). The implementer can read the tests.

The program also writes `test-trace.sdoc`. At this point it lists the test files with the result `NOT_RUN`.

## When it goes back

For projects from before 31 December 2026. Newer ones [repair the part and stay in their stage](repairs.md).

| What happens | Where it goes |
|---|---|
| The check fails, or the adjudicator says REVISE | The test author |
| The design cites an unknown requirement, or a MUST has no design element | [Design](design.md) |
| The adjudicator finds the defect in an earlier stage | That stage |
| The build shows later that a test is wrong or cannot run in the sandbox | Back to this stage. The tests are unfrozen |

---

[← 2 Design](design.md) · [Overview](README.md) · [4 Build →](build.md)
