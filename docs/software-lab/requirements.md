[Overview](README.md) · [2 Design →](design.md)

# Stage 1: Requirements

**The question of this stage: what must be true when the product is done?**

## What comes in

- The charter of the lab and the product card ([example](example/tool-shelf/cards/S42.md)).
- A survey of the build machine: commands, versions, folders and the shape of the Claude Code files in your home folder. Values are left out, and keys that look like paths or ids are masked. But plain key names stay readable, for example the names of your MCP servers in `~/.claude.json`. The agents read the survey. The program writes it to `docs/context/` before the author starts ([`survey.py`](../../factory/packs/software/survey.py)).
- The list of ways the factory can verify something ([`INSTRUMENTS`](../../factory/packs/software/pack.py)).

## Who works

The **requirements author** ([prompt](../../factory/packs/software/prompts/requirements.md)). It may write one file.

## What must come out

| File | Strict form |
|---|---|
| `docs/sdoc/requirements.sdoc` ([example](example/tool-shelf/docs/sdoc/requirements.sdoc)) | A StrictDoc document. The [grammar](../../factory/packs/software/sdoc/grammar.sgra) fixes the fields and the allowed values |
| The record `requirements` ([example](example/records/requirements.json)) | The same requirements as data, plus `assumptions` |

One requirement looks like this:

```
[REQUIREMENT]
UID: REQ-002
TITLE: Refuse a tool that is already lent
STATEMENT: >>>
The service shall refuse a loan for a tool that is already lent and shall keep the first loan unchanged.
<<<
PRIORITY: MUST
KIND: FUNCTIONAL
VERIFICATION: TEST
ACCEPTANCE: >>>
- A second POST /loans for the same tool answers 409 and names the tool.
- The first loan keeps its borrower.
<<<
SOURCE: derived:REQ-001
STATUS: PROPOSED
RELATIONS:
- TYPE: Parent
  VALUE: REQ-001
```

| Field | Allowed |
|---|---|
| `UID` | `REQ-` and three digits |
| `PRIORITY` | `MUST`, `SHOULD`, `COULD` |
| `KIND` | `FUNCTIONAL`, `QUALITY`, `CONSTRAINT`, `INTERFACE` |
| `VERIFICATION` | `TEST`, `INSPECTION`, `DEMONSTRATION` |
| `SOURCE` | free text; the prompt asks for `charter`, `survey:<place>` or `derived:<id>` |
| `STATUS` | `PROPOSED`, `ACCEPTED`, `DEFERRED`. The author writes `PROPOSED`, and it stays: acceptance is recorded in the ledger, not in this field |

## What the program checks

[`req_check_task`](../../factory/packs/software/pack.py) and [`check_requirements`](../../factory/packs/software/trace.py):

- StrictDoc reads the document without an error.
- Document and record say the same: title, statement, priority, kind, verification and acceptance criteria.
- No id appears twice, and the document names no unknown id.
- A requirement verified by test has at least one concrete acceptance criterion (more than 15 characters).
- No statement contains "fast", "user-friendly", "etc", "and so on" or "as appropriate".
- There is at least one MUST.

## When they are too large

The check also counts requirements, criteria, words and references ([`size.py`](../../factory/packs/software/size.py)). Above 1.5 words for each word of the charter, and above 600 words, the author gets a **cutting round** before the review. It merges requirements and moves what is design into notes for the designer. The check then wants to know for each point of the charter which requirement covers it, and for each requirement that is gone where it went. There is one such round for each version of the charter.

So the gate asks for requirements that are within the limit, or were cut once for this charter. When they are still over it after the cut, the program lets them pass, and the first review after the cut gets the numbers and judges whether the rest is needed.

The program checks that these answers exist. Whether they are true, the reviewers judge.

## Who reviews

The primed and the unprimed reviewer, then the adjudicator. The unprimed reviewer opens only the requirements document. Both are asked whether the requirements are too many or too detailed. That is a blocking finding.

## What is handed over

`docs/sdoc/requirements.sdoc` and its record go to every later stage. The ids stay the same to the end: design, tests and verdicts all point back to them.

## When it goes back

For projects from before 31 December 2026. Newer ones [repair the part and stay in their stage](repairs.md).

| What happens | Where it goes |
|---|---|
| The check fails, or the adjudicator says REVISE | The requirements author, with the list of problems |
| A later stage finds that a requirement is wrong | Back to this stage, when the adjudicator or the answer to a question names it |
| The owner adds a requirement during the project (`factory amend`) | Back to this stage. All later stages run again ([`amend`](../../factory/packs/software/pack.py)) |

---

[Overview](README.md) · [2 Design →](design.md)
