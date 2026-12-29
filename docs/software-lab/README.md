# The software lab, stage by stage

A project goes through six stages. Each stage has one author, a fixed list of files that must come out, a check by a program and a review. Open a stage in the table to see what it takes in, what it must deliver and who checks it.

> [!NOTE]
> The lab has not released a software project yet. All examples here show **Tool Shelf**, a small invented product. It was written by hand to show the exact form of each file. [About the example](example/README.md).

## The team

<p align="center">
<img src="../../assets/software-team.svg" width="900" alt="Eleven AI roles build one product. A lab lead turns the owner’s charter into product cards. Six authors work one after the other, and a program checks each result. Then the same reviewers judge it: one knows the project, one sees only what it needs, one looks at the screens. An adjudicator accepts or sends it back. Small questions go to AI judges, important ones to the owner, who sets the line.">
</p>

Blue is an AI role, amber is the owner, white is a program or a document. Each role is a short run of its own with its own instructions, and may write only the files named for it.

| Role | Stage | What it does | Instructions | Example of its work |
|---|---|---|---|---|
| **Lab lead** | before stage 1 | turns the charter into product cards | [prompt](../../factory/packs/software/prompts/intake.md) | [a product card](example/tool-shelf/cards/S42.md) |
| **Requirements author** | 1 | writes what must be true | [prompt](../../factory/packs/software/prompts/requirements.md) | [requirements](example/tool-shelf/docs/sdoc/requirements.sdoc) |
| **Designer** | 2 | decides how it is built and who may write where | [prompt](../../factory/packs/software/prompts/design.md) | [design](example/tool-shelf/docs/design.md) |
| **Test author** | 3 | writes the tests before the code | [prompt](../../factory/packs/software/prompts/tests.md) | [a test file](example/tool-shelf/tests/shelf.test.ts) |
| **Implementer** | 4 | writes the code, one work package at a time, and can run the frozen tests on it | [prompt](../../factory/packs/software/prompts/implement.md) | [code](example/tool-shelf/src/shelf/shelf.ts) |
| **Verifier** | 5 | gives a verdict with proof for each requirement | [prompt](../../factory/packs/software/prompts/verify.md) | [verification](example/tool-shelf/docs/verification.md) |
| **Release author** | 6 | writes the documents for the user | [prompt](../../factory/packs/software/prompts/release.md) | [operations guide](example/tool-shelf/docs/operations.md) |
| **Primed reviewer** | all | judges with the whole project in view | [prompt](../../factory/packs/software/prompts/review_primed.md) | none here |
| **Unprimed reviewer** | all | judges only from the files it needs | [prompt](../../factory/packs/software/prompts/review_unprimed.md) | [a review](example/records/review-unprimed.json) |
| **UX reviewer** | 4 to 6 | judges the screenshots of the running product | [prompt](../../factory/packs/software/prompts/review_ux.md) | none here |
| **Adjudicator** | all | rules on every finding and accepts or sends back | [prompt](../../factory/packs/software/prompts/adjudicator.md) | [an ACCEPT](example/records/adjudicator-accept.json), [a REVISE](example/records/adjudicator-revise.json) |

## The way

<p align="center">
<img src="../../assets/software-stages.svg" width="900" alt="A product card goes through six stages: requirements, design, tests, build, verify and release. Each stage hands its result to the next. The build can go back to the design or the tests; verify and release can go back to the build. After the release the owner decides.">
</p>

Solid lines: the handover. Dashed lines: the most common ways back. The table links to each stage.

| Stage | Author | Must come out | See it in the example |
|---|---|---|---|
| [1 Requirements](requirements.md) | requirements author | a strict requirements document | [`requirements.sdoc`](example/tool-shelf/docs/sdoc/requirements.sdoc) |
| [2 Design](design.md) | designer | design, build manifest, work packages | [`design.md`](example/tool-shelf/docs/design.md), [`factory-build.json`](example/tool-shelf/factory-build.json) |
| [3 Tests](tests.md) | test author | a test suite that fails, because there is no code yet | [`tests/`](example/tool-shelf/tests) |
| [4 Build](build.md) | implementer | code that passes the frozen tests | [`src/`](example/tool-shelf/src) |
| [5 Verify](verify.md) | verifier | a verdict with evidence for each requirement | [`verification.md`](example/tool-shelf/docs/verification.md) |
| [6 Release](release.md) | release author | user documents; the program adds the archive and the trace | [`README.md`](example/tool-shelf/README.md), [`operations.md`](example/tool-shelf/docs/operations.md) |

**Want the short tour?** [Follow one requirement](trace.md) from its text to the release, link by link.

## Before the first stage

The owner writes a charter for the lab. The lab lead turns it into product cards ([example](example/tool-shelf/cards/S42.md)). Two reviewers and an adjudicator review the cards. An accepted card becomes a project with its own git repo, one active project per lab at a time ([`spawn_candidates`](../../factory/packs/software/pack.py), [`spawn_ready`](../../factory/core/lifecycle.py)).

## What every stage has in common

- **Two forms of each result.** The author writes files, and returns a structured record with a closed schema. Every record also has a `handoff` note, the open questions (`hips`, human interaction points) and a list of what the author could not check (`not_verified`). Later stages get the files and the records they need ([`TASK_TYPES`](../../factory/packs/software/pack.py)).
- **The program checks first.** Reviewers see only work that passed the check. Stage 5 is different: there the check runs before the author.
- **Then the review.** One reviewer knows the project. One sees only the check result and the files needed to judge the work, for example the requirements. In stages 4 to 6 a third one looks at the screens. An adjudicator rules on every finding ([a review](example/records/review-unprimed.json), [a REVISE](example/records/adjudicator-revise.json), [an ACCEPT](example/records/adjudicator-accept.json), [the rules](../SOFTWARE.md#review)).
- **A wrong form goes straight back.** If the record breaks its schema or a required file is missing, the same author repeats the task. A write outside the allowed files stops the task and raises a question ([`post_run_checks`](../../factory/core/runner.py)).
- **No endless loops.** Each stage has a [limited number of rounds](../SOFTWARE.md#rounds). After that a [HIP](../SOFTWARE.md#hips) goes to the AI judges or the owner.
- **The gate.** The next stage opens when the record exists, the check passed, the adjudicator said ACCEPT and no blocking question is open ([`gate_status`](../../factory/core/gates.py), [`gate_checks`](../../factory/packs/software/pack.py)).

The code counts the stages from zero: `0-requirements` to `5-release`.

---

[Start with stage 1: Requirements →](requirements.md)
