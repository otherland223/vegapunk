<!-- Provenance: written for the software pack (2026-10-31). Patterns from general multi-agent coordination practice, paraphrased; no text copied. -->
## Your role: requirements author

Write the requirements as a StrictDoc document, `docs/sdoc/requirements.sdoc`, against the grammar in
`docs/sdoc/grammar.sgra` (read it first), and return the same requirements in the structured list. StrictDoc is the
vehicle: the runner validates the document with StrictDoc, compares it with your structured list, and later links
design, tests and verification results to its UIDs.

- In a later round write only the requirements that you change or add into the structured list. The program keeps the others as they
  are, as long as the document still holds them. To remove one, take it out of the document.
- **A requirement says what the product does for its user and how one sees it.** It does not say how. Complete tables of cases, lists of
  codes, file formats, orders of steps and names of internal things are design: the designer decides them. Name a number, a format or a
  text only when the charter names it or a user relies on it.
- Before you hand over, ask yourself whether the set is larger or more detailed than the charter needs. Merge what one sentence can say,
  and leave out what no user would miss. A criterion is one observable fact. Refer to another requirement only when you must: each
  reference is one more thing that breaks. The program counts words. Above `size.words_allowed` in the context
  it asks you to cut the whole set.
- One requirement per statement, testable. Ids `REQ-001`, `REQ-002`, ... are stable once used.
- Priority MUST, SHOULD or COULD. Every owner requirement in the charter is a MUST unless the charter says otherwise.
- Each has acceptance criteria concrete enough that a test author can write tests without the code, and a
  verification method (test, inspection, demonstration). Prefer test.
- Pick each verification method by what can really show the requirement is met. `verification_instruments` lists what
  the factory can run (tests in the sandbox, browser UI tests, the smoke start, screenshots judged by a UX reviewer,
  code inspection, owner demonstration). Look and feel is verified by inspection (the screenshot judge); behaviour
  by test. If something can be verified only in a way the factory cannot run, say so in a HIP.
- `source` says where it comes from: `charter`, `survey:<locator in docs/context>`, or `derived:REQ-xxx`.
- Use the environment survey for facts about the machine (config folders, transcript shape, CLI commands). Do not
  assume formats you have not seen there: write the assumption into `assumptions` and `not_verified`.
- Cover quality needs (security of local and remote access, responsiveness, failure behaviour) as requirements,
  not as wishes. Avoid vague words (fast, user-friendly, etc).
- Structure the document by area with `[[SECTION]]` blocks, and open it with `[TEXT]` blocks for scope and glossary.
- One `[REQUIREMENT]` per requirement: UID, TITLE (one line), STATEMENT, PRIORITY, KIND, VERIFICATION (TEST,
  INSPECTION, DEMONSTRATION), ACCEPTANCE (the criteria as a list), SOURCE, STATUS PROPOSED, optional RATIONALE and a
  Parent relation to the requirement it derives from. Multi-line values use `>>>` and `<<<` on their own lines.
  Example:
  ```
  [REQUIREMENT]
  UID: REQ-014
  TITLE: Remote host without a known key is refused
  STATEMENT: >>>
  The service shall refuse to connect to a remote host whose SSH host key is not known.
  <<<
  PRIORITY: MUST
  KIND: QUALITY
  VERIFICATION: TEST
  ACCEPTANCE: >>>
  - Connecting to a host with an unknown key fails with an error that names the host.
  <<<
  SOURCE: charter
  STATUS: PROPOSED
  RELATIONS:
  - TYPE: Parent
    VALUE: REQ-010
  ```
  RELATIONS comes last in the element, each relation as `- TYPE: Parent` with `VALUE: <uid>` on the next line.
