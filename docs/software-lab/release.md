[← 5 Verify](verify.md) · [Overview](README.md) · [Follow one requirement →](trace.md)

# Stage 6: Release

**The question of this stage: can somebody else install, run and trust it?**

## What comes in

- The verified product and the [verification](verify.md) record.
- The requirements and the design.

## Who works

The **release author** ([prompt](../../factory/packs/software/prompts/release.md)). It writes documents and service files. It cannot change the product.

## What must come out

| File | Written by | Strict form |
|---|---|---|
| `README.md` ([example](example/tool-shelf/README.md)) | release author | What it is, and a quick start |
| `docs/operations.md` ([example](example/tool-shelf/docs/operations.md)) | release author | Install, configure, upgrade, remove, solve problems |
| `CHANGELOG.md` ([example](example/tool-shelf/CHANGELOG.md)) | release author | What changed |
| `deploy/**`, where useful | release author | Service files, for example a systemd unit |
| The record `release` ([example](example/records/release.json)) | release author | `files`, `install_steps`, `known_limits` |
| Source archive with its SHA-256 | the program | `<project>-source.tar.gz`, without the machine survey |
| The wheel of a Python package with its SHA-256 | the program | Beside the archive: the file that this check installed and ran |
| The trace as web pages | the program | The StrictDoc export of all links |

## What the program checks

[`release_check_task`](../../factory/packs/software/pack.py):

- The full check of the build passes once more, with the smoke step.
- `README.md`, `docs/operations.md` and `CHANGELOG.md` exist.
- Every MUST is `VERIFIED` in the verification trace ([example](example/tool-shelf/docs/sdoc/verification-trace.sdoc)). Here the program puts the test results and the verdicts of the verifier together ([`coverage`](../../factory/packs/software/trace.py)). The only exception is a requirement that the owner set aside when the project hung. The release must name it.

The program does not run the documented install steps. That is left to the reviewers.

## Who reviews

The primed, the unprimed and the UX reviewer, then the adjudicator. The unprimed reviewer opens only the release documents.

## What is handed over

The project ends with the status `reported`. The owner gets the project repo, the archive with its hash and the trace pages. **The factory never pushes or publishes, and installs nothing on your system.** (Its agents use Claude Code, so what they read [goes to Anthropic](../OPERATIONS.md#what-leaves-the-machine).) What happens next is the owner's decision.

## When it goes back

For projects from before 31 December 2026. Newer ones [repair the part and stay in their stage](repairs.md).

| What happens | Where it goes |
|---|---|
| The product fails the check, or a MUST is not verified | [Build](build.md) |
| Nothing fails, but tests were skipped | [Tests](tests.md) |
| A release document is missing | The owner, as an open question |
| The adjudicator says REVISE | The release author, or the earlier stage that owns the defect |

---

[← 5 Verify](verify.md) · [Overview](README.md) · [Follow one requirement →](trace.md)
