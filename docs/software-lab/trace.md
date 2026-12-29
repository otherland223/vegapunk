[← 6 Release](release.md) · [Overview](README.md) · [The example files →](example/README.md)

# Follow one requirement

This page follows `REQ-002` of the invented product Tool Shelf: **a tool that is already lent is refused.** Each step is one link. You can open every file.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../../assets/trace-req-002-phone.svg">
<img src="../../assets/trace-req-002.svg" width="900" alt="Three things point to the requirement REQ-002, a tool that is already lent is refused. The design: two components and two work packages, Shelf and HTTP server. The tests: TC-0002 and TC-0005, both passed. The verdict: VR-REQ-002, verified. TC-0005 also points to the work package Shelf.">
</picture>
</p>

An arrow means "belongs to". Every link points back to what it serves, so the requirement does not change when something is added below it.

## 1. The wish

The [product card](example/tool-shelf/cards/S42.md) says: "Never lend the same tool twice." The card is not part of the trace. The reviewers check that the requirements say what the card says.

## 2. The requirement

Here the trace starts. The requirements author turns the wish into a testable statement in [`requirements.sdoc`](example/tool-shelf/docs/sdoc/requirements.sdoc):

```
UID: REQ-002
STATEMENT: The service shall refuse a loan for a tool that is already lent and shall keep the first loan unchanged.
ACCEPTANCE:
- A second POST /loans for the same tool answers 409 and names the tool.
- The first loan keeps its borrower.
```

(Shortened. [The full form](requirements.md#what-must-come-out).)

## 3. The design

The [design](example/tool-shelf/docs/design.md) gives the job to two components. The shelf decides, the server answers. The program writes the link in [`design-trace.sdoc`](example/tool-shelf/docs/sdoc/design-trace.sdoc):

```
[DESIGN_ELEMENT]
UID: DE-WP-WP-01
TITLE: Shelf
STATEMENT: >>>
Write scope: src/shelf/**
<<<
KIND: WORK_PACKAGE
RELATIONS:
- TYPE: Parent
  VALUE: REQ-001
- TYPE: Parent
  VALUE: REQ-002
```

## 4. The tests

Two tests name the requirement, one for each acceptance criterion:

| Test | File | Shows |
|---|---|---|
| `REQ-002 a second loan gets 409 and names the tool` | [`api.test.ts`](example/tool-shelf/tests/api.test.ts) | The answer to the caller |
| `WP-01 REQ-002 keeps the first loan when a tool is asked for twice` | [`shelf.test.ts`](example/tool-shelf/tests/shelf.test.ts) | The first loan stays |

## 5. The code

The write scope of the work package leads to the code. In [`shelf.ts`](example/tool-shelf/src/shelf/shelf.ts), this line does it:

```ts
if (current !== null) return "taken";
```

The trace goes to the work package and its folder, not to single lines of code.

## 6. The result

(In a new project the test has a fixed id such as `TST-0002`, see [Tests](tests.md).) The program runs the tests and writes each result into [`test-trace.sdoc`](example/tool-shelf/docs/sdoc/test-trace.sdoc):

```
[TEST]
UID: TC-0002
TITLE: test REQ-002 a second loan gets 409 and names the tool
STATEMENT: >>>
test REQ-002 a second loan gets 409 and names the tool
Level: system
<<<
RESULT: PASSED
RELATIONS:
- TYPE: Parent
  VALUE: REQ-002
```

## 7. The verdict

At the release, [`verification-trace.sdoc`](example/tool-shelf/docs/sdoc/verification-trace.sdoc) puts plan, result and verdict side by side:

```
[VERIFICATION]
UID: VR-REQ-002
TITLE: Verification of REQ-002
STATEMENT: >>>
plan: unit-test: two POST /loans for one tool in tests/api.test.ts; the second gets 409
plan: smoke: tests/probe.mjs lends the drill twice from the running service
runner: 2 of 2 cited tests passed
verifier: verified by test; evidence: verify_check matrix: 2 of 2 cited tests passed; smoke probe: 409 for the second loan
<<<
VERDICT: VERIFIED
RELATIONS:
- TYPE: Parent
  VALUE: REQ-002
```

## 8. The release

StrictDoc turns the four documents into web pages, which are kept with the release. There, one requirement shows all its links:

<img src="example/strictdoc-req-002.png" width="640" alt="StrictDoc page for REQ-002: its parent REQ-001, two components, two work packages, two test cases and its verification, followed by statement, acceptance criteria and source">

## Who writes what

An agent writes the requirements document. **The program writes the other three** from the records and the test reports ([`compose`](../../factory/packs/software/trace.py)). So an agent cannot write a test result.

## When a link is missing

| Missing or wrong | What fails |
|---|---|
| The document and the record of the requirements differ | every full check |
| Design or tests name a requirement that does not exist | every full check from that stage on |
| A MUST has no design element | every full check from the design on |
| A MUST verified by test has no test | every full check from the tests on |
| A MUST is not verified | the gate of verify, and the release check |

The full check runs again at verify and at release, so a link that got lost later is noticed there too.

What no program checks: whether the requirement really says what the card meant, and whether a test really proves what its name says. That is the work of the [reviewers](../SOFTWARE.md#review).

## See it yourself

With [StrictDoc](https://strictdoc.readthedocs.io) installed, from the root of this repository:

```sh
strictdoc export --formats html docs/software-lab/example/tool-shelf/docs/sdoc --output-dir /tmp/tool-shelf-trace
```

---

[← 6 Release](release.md) · [Overview](README.md) · [The example files →](example/README.md)
