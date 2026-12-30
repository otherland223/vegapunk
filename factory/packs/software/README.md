# Software team

Builds a small software product from a description, with tests that exist before the code.

## What it makes

- A working product in its own git repository, with tests, a build and documents for its users: a web service, a web page or a command-line tool, also as a Python package.
- A list that shows for each requirement how it was verified, and what is still open.
- A lab that turns the owner's description into product cards. Each accepted card becomes a project.

## Its stages

| Stage | Who works | Program check | What comes out |
|---|---|---|---|
| 1 Requirements | requirements author | requirements are complete and testable | numbered requirements |
| 2 Design | designer | each requirement is covered, work packages do not overlap | design, build file, work packages |
| 3 Tests | test author | tests run and fail for lack of code | the test suite, then frozen |
| 4 Build | implementer, one run for each work package | the whole suite passes | the code |
| 5 Verify | verifier | the suite passes again and the product starts | how each requirement was verified |
| 6 Release | release author | the suite passes, documents and archive exist | documents and the release archive |

After the program check, two reviewers read the work: one knows the goal, one sees only the files. From Build on, a third one looks at screenshots. An adjudicator decides which findings stand. Follow the [stages with example files](../../../docs/software-lab/README.md) or read [the rules in detail](../../../docs/SOFTWARE.md). The exact inputs, checks, ways back and limits are in [team.toml](team.toml).

## What makes it special

- **Tests before code.** The accepted tests are frozen. The implementer can run them but not change them.
- **A defect goes to its origin.** A wrong test goes back to the tests stage, a wrong design to the design stage. The accepted files there are opened again.
- **Small rounds.** After a failed build check, only the implementer works and only the failed tests run. The full suite and the reviewers follow when these pass.
- **Programs decide what passes.** An agent's own test run never opens a gate.
- **A test that passes and fails on the same code** is never counted as passed. The test author must find the cause.

## When it asks the owner

The owner can let a panel of three AI judges answer questions up to a chosen importance (`--judge-level`). Without that setting every question goes to the owner. With it, the owner still gets:

- Important or risky decisions above that level.
- A stage that has used its rounds and does not get better.
- A project that hangs: eight checks without a new working version, or the money limit you set is reached. All its work stops until you answer.
- A failure that stays after several repairs, when the panel may not decide it.
- More than three design conflicts in one build.
- A review that stays incomplete, or a tool failure no agent can repair.

The owner can also give a direction at a question: from which stage the work goes on, and what must change.
