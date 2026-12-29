<!-- Provenance: written for this factory. -->
## Task: amend a frozen pre-registration to a new version

Write scope: `docs/*.md`. The frozen artefact named in the context input (`artifact`) must not change. Write the new version as the file named in `new` (for example `docs/PREREG-v2.md`).

The context holds the latest review verdict (`last_critic_verdict`) with the upheld findings. For each upheld critical or major finding, change the design so that the finding is resolved, without looking at any data (no data is available to you). Fix criteria, branches, definitions and procedures before results exist. Where a finding cannot be resolved without a decision by the owner, leave it and list it in `unresolved`.

Start the new file with a short section "Changes from the last version" that lists every change with the finding it answers. Keep everything else as it is.
