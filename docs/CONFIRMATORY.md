# Confirmatory studies

A confirmatory study tests a question that was fixed before the data was seen. The owner signs the plan, and the runner releases the held-out part of the data only for the signed script. The keys and the setup are in [Operations](OPERATIONS.md#owner-steps). This page says how the rules work, and what they do not cover.

## The hold

A new factory refuses every task of a confirmatory project, and never releases a confirmation part, until you lift the hold:

```
factory lift-hold --reason "<why>"
```

Run it in your own terminal. It asks you to type `lift confirmatory hold`. It is refused from the control plane, an agent run and a Claude session. The decision is recorded with the code version. Exploratory projects are not affected.

The hold exists because these gaps are open. Lift it only if you accept them for your study:

- **Web pages.** Agents that check sources can open web pages, and a page may print results of the held-out persons. Download addresses of the data hosts are blocked, other pages are not.
- **PDF documents.** The text of a PDF is checked by rules for printed data before an agent sees it. A page the rules miss gets through.
- **The list of signers.** A list in your home folder is enough to open the signature gates. Only the release of the confirmation part needs the root-owned one (owner step O2).
- **The Claude Code version.** The check compares the start of the version text, and `FACTORY_ALLOW_VERSION` turns it off for an agent run. The run record shows that.
- **The control plane** passes all `FACTORY_` variables of its own environment on to the command it starts.
- **Instructions hidden in data or web pages.** Only the prompts tell agents to treat such text as data. The guard still limits what an agent can read and write.
- **The ledger** has no protection against changes by a program that runs as your user.

## How it works

- **Signatures.** `factory sign` signs one canonical JSON line plus a newline with your key. A gate counts only a statement that verifies. In test mode the tests make a throwaway key for each run, and rows signed with it are refused outside test mode. A ledger can be marked for tests only while it has no project and no owner verdict.
- **What the stage 3 statement binds.** The plan, the scripts, the lock, the data hashes, the simulation record and your compute budget (`sandbox_seconds`).
- **Who may change a signed script.** `analysis_script` is refused at confirmatory stage 5, so you commit the change to `main` yourself. A critic task with input `{"amendment": true}` sees only the diff and the error class and sets `change_class`. Then you sign the amendment. No amendment is signed before the primary attempt.
- **Frozen files.** The check after a run compares only the files the run changed, because your amendment commit comes before its signature.
- **Reads by the lab.** Nothing can tell whether a read showed an outcome of the full sample. So any read of the card's data by the lab or its projects, including a search over the whole tree, makes the stage 0 gate ask for a note in the stage 0 statement.
- **Python version.** Simulation and confirmation runs need exactly Python 3.14.8, the version `factory env` builds with.
- **Simulation.** A failed `simulate` goes back to `analysis_script` as a fix round, before any data is used.
- **Holdout lock.** A `fetch` or `fetch_docs` of a record under a holdout lock is refused. The guard blocks reads of hard-linked files.
- **A failed primary run.** The main result is then the first passing secondary run, and later amendments do not move it. The limits line says that the numbers come from an amended script written after reading the failed output. With any `plan_change` the claims are labelled an exploratory deviation.
- **Release record.** The stage 11 `after` task writes `report/release.md`: the stage 10 statement, split seeds, ratio, unit column, table hashes, the external timestamp reference from the stage 10 note and a check list. If the stage 10 statement no longer holds, the task fails and the `11-after` gate stays closed.
- **What the report shows early.** The report appendix prints every signed statement, and the stage 3 statement carries the hashes of the confirmation tables. So the hashes are in the report from stage 8. The seed comes out only after stage 10.
- **Mode.** A card that says confirmatory makes its project confirmatory, whatever the project row says. This rule applies to projects, not to labs.

The tests are in `tests/test_phase6.py`. They use a local data fixture and no network.

## Known limits

The threat model is in [Operations](OPERATIONS.md#known-limits).

- The simulation catches honest mistakes only. Each simulated `analyse` call runs in its own sandbox laid out like the real run, and the runner counts the decisions outside. But a generator and analyser that collude through the data, or a script that acts differently on the real data, are caught only by the critic and by you reading the code.
- A fake traceback lets a script on the confirmation part choose one builtin exception name (about 6 bits, once per held run).
- The `test_ledger` marker in `meta` is a mistake guard only. A program with your user rights can insert it with sqlite.
- A crash or kill after the confirmation part was mounted turns the primary into a failed run with no class.
- Every confirmatory owner-gate check hashes the stored data parts again, which is slow for large datasets.
