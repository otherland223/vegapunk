# Confirmatory studies

A confirmatory study tests a question that was fixed before the data was seen. You sign the plan with a key, and the runner releases the held-back part of the data only for the signed script. **No such study is finished yet.**

## The hold

A new factory refuses every task of a confirmatory project, and never releases held-back data, until you lift the hold in your own terminal:

```
factory lift-hold --reason "<why>"
```

It asks you to type `lift confirmatory hold`, and records the decision with the version of the code. It is refused on the web page, in an agent run and in a Claude session.

The hold exists because these gaps are open. Lift it only if you accept them for your study:

- **Web pages.** A page that an agent opens to check a source may print results of the held-back persons. Download addresses of the data hosts are blocked, other pages are not.
- **PDF documents.** Rules look for printed data in the text of a PDF before an agent sees it. A page that the rules miss gets through.
- **The list of signers.** A list in your home folder is enough to open the signature gates. Only the release of the held-back data needs the one that belongs to root (step 2 below).
- **The Claude Code version.** The check compares the start of the version text, and `FACTORY_ALLOW_VERSION` turns it off for an agent run. The run record shows that.
- **The web page** passes all `FACTORY_` variables of its own environment on to the command that it starts.
- **Instructions hidden in data or web pages.** Only the prompts tell agents to treat such text as data. The guard still limits what an agent can read and write.
- **The same data under another number.** The lock on held-back data knows the host and the record number. The same data under another record is not noticed.
- **A program with your user rights** can change the ledger and read the held-back data ([known limits](OPERATIONS.md#known-limits)). No confirmatory study should be released before step 7 below is done.

## Set it up

Without these steps the gates of a real confirmatory project do not open. `factory keysetup` prints the commands for the first three. Messages of the program call the steps O1 to O7.

1. **Make a key.** With a hardware key: `ssh-keygen -t ed25519-sk -O verify-required -C factory-owner -f ~/.ssh/factory_owner`. Without one: the same with `-t ed25519` and without `-O verify-required`, and a strong passphrase. Never add it with `ssh-add`.
2. **Make a list of signers that belongs to root:** `/etc/factory/allowed_signers` with your public key, mode 0644.
3. **Name the key** in `~/.config/factory/owner.conf`: `key = ~/.ssh/factory_owner`.
4. **No sudo without a password:** `sudo -n true` must fail.
5. **Publish the fingerprint** of the key outside this machine.
6. **For each study, get a time stamp from outside** (OpenTimestamps or OSF) for the hash of the signed plan. Give its reference in the note when you sign the release.
7. **Put the held-back data out of reach** of your normal user, with a separate Unix user or encryption. The factory does not do this for you.

`factory spawn <lab> <card> --mode confirmatory` starts a study from a card, in your own terminal.

## How it works

You sign three times with `factory sign`: the question, the plan and the release. A gate counts only a signature that can be verified. Messages of the program call these the statements of stage 0, 3 and 10.

1. **The question.** Nothing can tell whether somebody who read the data saw a result in it. So if the lab or its projects read any data of the card before, you must write a note about it in your statement.
2. **The plan.** Your signature covers the plan, the scripts, the list of packages, the hashes of the data, the record of the simulation and the time budget. The simulation runs before any data is used, and a failed one goes back to the author of the script. While a study holds the lock on a data record, the factory fetches that record for nobody else.
3. **The run.** The held-back data is opened once, for the signed script. No agent sees it. The simulation and this run need exactly Python 3.14.8, which `factory env` installs.
4. **The release.** The factory writes `report/release.md` with your statement, the way the data was split, its hashes, the time stamp and a check list. If your statement no longer holds, the project does not end.

The hashes of the held-back data are in the report from the writing stage on, and the number that started the random split only after the release.

**When the signed script fails,** an agent cannot change it. After the first try you commit the change yourself. A critic sees only the difference and the kind of error and says what kind of change it is. Then you sign the amendment. The main result is then the first later run that passes, and the report says that its script was changed after the failed output was read. If the plan was changed too, the claims are labelled as an exploratory deviation.

A card that says confirmatory makes its project confirmatory, whatever else is set.

## Known limits

- The simulation catches honest mistakes only. A script that acts differently on the real data, or a generator and an analysis that work together through the data, are found only by the critic and by you reading the code.
- A script on the held-back data can tell a little through the kind of error with which it ends, about 6 bits for each run.
- The mark that a ledger is for tests guards against mistakes only. A program with your user rights can set it.
- A crash after the held-back data was opened counts as a failed main run without a kind of error.
- Each gate with a signature calculates the hashes of the data again, which is slow for large data.
