[← Overview](../README.md)

# The example: Tool Shelf

> [!NOTE]
> **An illustration.** Tool Shelf is invented. We wrote it by hand for these pages. No lab built it, no agent reviewed it, and it says nothing about the quality of the lab's work. A real finished project will follow when there is one.

Tool Shelf is a tiny web service that lends the tools of a neighbourhood workshop. It has three requirements, two work packages and five tests.

We ran the lab's own checks of all six stages on these files, and they passed. The records fit the output schemas, and StrictDoc reads the documents. The three trace documents and the shortened check result come from that run.

## The project

[`tool-shelf/`](tool-shelf) is what the repo of a finished project looks like. The survey of the build machine (`docs/context/`) is left out.

| Stage | Files |
|---|---|
| Card | [`cards/S42.md`](tool-shelf/cards/S42.md) |
| [Requirements](../requirements.md) | [`requirements.sdoc`](tool-shelf/docs/sdoc/requirements.sdoc), [`grammar.sgra`](tool-shelf/docs/sdoc/grammar.sgra) (a copy of the pack's grammar) |
| [Design](../design.md) | [`design.md`](tool-shelf/docs/design.md), [`factory-build.json`](tool-shelf/factory-build.json), [`package.json`](tool-shelf/package.json) |
| [Tests](../tests.md) | [`shelf.test.ts`](tool-shelf/tests/shelf.test.ts), [`api.test.ts`](tool-shelf/tests/api.test.ts), [`probe.mjs`](tool-shelf/tests/probe.mjs) |
| [Build](../build.md) | [`shelf.ts`](tool-shelf/src/shelf/shelf.ts), [`server.ts`](tool-shelf/src/server/server.ts) |
| [Verify](../verify.md) | [`verification.md`](tool-shelf/docs/verification.md) |
| [Release](../release.md) | [`README.md`](tool-shelf/README.md), [`operations.md`](tool-shelf/docs/operations.md), [`CHANGELOG.md`](tool-shelf/CHANGELOG.md) |
| Written by the program | [`design-trace.sdoc`](tool-shelf/docs/sdoc/design-trace.sdoc), [`test-trace.sdoc`](tool-shelf/docs/sdoc/test-trace.sdoc), [`verification-trace.sdoc`](tool-shelf/docs/sdoc/verification-trace.sdoc), [`package-lock.json`](tool-shelf/package-lock.json) |

## The records

In a real project these are rows in the ledger, not files. [`records/`](records) shows their form.

| Record | Returned by |
|---|---|
| [`card.json`](records/card.json) | lab lead |
| [`requirements.json`](records/requirements.json) | requirements author |
| [`design.json`](records/design.json) | designer |
| [`tests.json`](records/tests.json) | test author |
| [`build-WP-01.json`](records/build-WP-01.json), [`build-WP-02.json`](records/build-WP-02.json) | implementer, one per work package |
| [`verify-check-short.json`](records/verify-check-short.json) | the program (shortened) |
| [`verify.json`](records/verify.json) | verifier |
| [`release.json`](records/release.json) | release author |
| [`review-unprimed.json`](records/review-unprimed.json) | unprimed reviewer, for an earlier draft of the requirements |
| [`adjudicator-revise.json`](records/adjudicator-revise.json) | adjudicator, who sends that draft back |
| [`adjudicator-accept.json`](records/adjudicator-accept.json) | adjudicator, who accepts the next round |

---

[← Overview](../README.md) · [Follow one requirement](../trace.md)
