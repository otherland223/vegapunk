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

After the program check, two reviewers read the work: one knows the goal, one sees only the files. From Build on, a third one looks at screenshots. An adjudicator decides which findings stand. Follow the [stages with example files](../../../docs/software-lab/README.md) or read [the rules in detail](../../../docs/SOFTWARE.md). Who may read, write and run what, the sandbox and the risk are in its [profile](../../../docs/teams/software.md), the exact inputs and checks in [team.toml](team.toml).

## What makes it special

- **Tests before code.** The accepted tests are frozen. The implementer can run them but not change them.
- **A defect goes to its origin.** A wrong test goes to the test author, a wrong design to the designer. The project stays in its stage, and only what depends on [the repaired part](../../../docs/software-lab/repairs.md) waits.
- **Small rounds.** After a failed build check, only the implementer works and only the failed tests run. The full suite and the reviewers follow when these pass.
- **Programs decide what passes.** An agent's own test run never opens a gate.
- **A test that passes and fails on the same code** is never counted as passed. The test author must find the cause.

## When it asks the owner

The [profile of this team](../../../docs/teams/software.md#people) lists every question with its level and who may answer it. You can let a panel of three AI judges answer up to a chosen level (`--judge-level`). Without that setting every question comes to you.

You can also give a direction at a question: from which stage the work goes on, and what must change. A project hangs after eight checks without a new working version, or when your money limit is reached. All its work stops until you answer.
