[← 3 Tests](tests.md) · [Overview](README.md) · [5 Verify →](verify.md)

# Stage 4: Build

**The question of this stage: does the code pass the tests that were written before it?**

## What comes in

- The work packages of the [design](design.md), in order.
- The frozen [test suite](tests.md) and the frozen build manifest.
- The requirements and all answered questions.

## Who works

The **implementer** ([prompt](../../factory/packs/software/prompts/implement.md)), one run per work package, one after the other. Each run may write only in the folders of its package ([`write_scope`](../../factory/packs/software/pack.py)). It has no shell. One fixed tool lets it run the static checks, the build and the frozen tests on a copy of its work ([`selfrun.py`](../../factory/packs/software/selfrun.py)), at most 12 times for each task. The result helps the agent. It opens no gate.

## What must come out

| File | Strict form |
|---|---|
| Source files inside the write scope ([`shelf.ts`](example/tool-shelf/src/shelf/shelf.ts), [`server.ts`](example/tool-shelf/src/server/server.ts)) | No imports of test tools, no test reports, no code that detects a test |
| One record `implementation` per work package ([example](example/records/build-WP-02.json)) | Below, without the common fields |

```json
{
  "wp": "WP-02",
  "files": ["src/server/server.ts"],
  "done": true,
  "open": [],
  "design_conflicts": []
}
```

`done` is only the claim of the agent. No check uses it. `design_conflicts` is for places where design and tests contradict each other: the implementer reports them and does not work around them.

## What the program checks

After the last work package, [`green_check_task`](../../factory/packs/software/pack.py) installs, checks, builds, tests and starts the product in the sandbox:

- Every step ends without an error, and every test step writes its own JUnit report.
- All tests pass, none is skipped, and no fewer cases run than the frozen suite declares.
- Every MUST that is verified by test has passing tests. Every work package has passing component tests.
- The real service starts, and the smoke probe passes. Or the commands of a [command-line product](design.md#a-command-line-product) give the declared result, for a Python package from the installed wheel ([`package`](../../factory/packs/software/build.py)).
- For a product with a web page: every named screen is photographed. If the manifest names a `ready` element for a screen, that element must appear ([`screens`](../../factory/packs/software/build.py)).
- The product code does not touch the test tools ([`tamper_scan`](../../factory/packs/software/build.py)).

The program then writes `test-trace.sdoc` again ([example](example/tool-shelf/docs/sdoc/test-trace.sdoc)), now with every test case and its result.

## Who reviews

Three reviewers, then the adjudicator:

- **Primed:** sees the whole project.
- **Unprimed:** opens only the product code, the design and the requirements.
- **UX** ([prompt](../../factory/packs/software/prompts/review_ux.md)): looks at the screenshots. It accepts at once if the product has no user interface.

## What is handed over

When the gate opens, the program saves the product as a version with a git tag (`B1`, `B2`), if the suite, the build and the start passed on exactly the accepted code ([`baseline.py`](../../factory/packs/software/baseline.py)).

The code goes to [Verify](verify.md), with the screenshots in `docs/screens/` and the test trace. Verify does not rely on the check result of this stage: it runs the full check again.

## Where it stands

`factory-sw status` says it in one sentence, for example "Build: 5 of 12 packages finished, 3 wait". `factory-sw view project <id>` gives every requirement, offer, test and package with its state, as data. Nobody sets these states: the program works them out from the records and the files ([`state.py`](../../factory/packs/software/state.py)).

## When it goes back

For projects from before 31 December 2026. Newer ones [repair the part and stay in their stage](repairs.md).

After a failed check, one implementer run may repair all work packages. It gets the failures and the files that the tests wrote. Then only the failed test steps run again ([`focus_check_task`](../../factory/packs/software/pack.py)). When they pass, the full check runs, and only then the reviewers.

A failing test runs once more on the unchanged code. If it passes then, it is **unstable**: it does not count as passed, and its cause must be named.

| What happens | Where it goes |
|---|---|
| Tests, build or start fail, or the adjudicator says REVISE | The implementer |
| The same failure survives two fix rounds | A question: one more round, the tests, the design, or stop ([`stuck_point`](../../factory/packs/software/pack.py)) |
| The implementer reports a design conflict | A question: go on, the [tests](tests.md), the [design](design.md) or the [requirements](requirements.md). The work packages that depend on it wait |
| Eight checks without a new saved version | A question to the owner: back to the last version, set requirements aside, one more budget, or stop |
| Nothing fails, but tests were skipped or a work package has no component test | [Tests](tests.md) |

---

[← 3 Tests](tests.md) · [Overview](README.md) · [5 Verify →](verify.md)
