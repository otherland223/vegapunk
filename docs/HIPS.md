# HIPs: decisions for you

A HIP is a human interaction point. It comes as a decision memo: question, evidence with locators, two or more options (one of them "do nothing"), a recommendation, a default and what it blocks. The agent goes on with its recommendation in the meantime. If the answer is different, the stage gets a new round that applies it.

<p align="center">
<img src="../assets/hip-routing.svg" width="900" alt="How a HIP is routed: the HIP is raised, its importance is raised to its class floor, owner-only points go to the owner, points at or below the judge level go to the judge panel (primed judge, unprimed judge, adjudicator) or are acknowledged by policy, points above it go to the owner. The owner can overrule the panel. A failed panel or a refused effect sends the point to the owner.">
</p>

## What a HIP looks like

The shape that the software pack writes, shortened:

```json
{
  "class": "plan",
  "importance": 3,
  "action": "stuck",
  "stage": "3-build",
  "question": "These failures are the same in the last 3 checks of 3-build. Which stage owns them?",
  "evidence": [{"locator": "ledger records green_check/focus_check at 3-build (newest 3)",
                "note": "REQ-002 a second loan gets 409: AssertionError ..."}],
  "options": ["one more fix round with this evidence", "reopen the tests stage",
              "reopen the design stage", "stop the project"],
  "do_nothing_option": "stop the project",
  "recommendation": "one more fix round with this evidence",
  "default": "stop the project"
}
```

This is the "stuck" brake of the software pack. At judge level 3 or more the judge panel answers it. Below that it goes to the owner.

## Importance

The author sets the importance. The runner raises it to the floor of the HIP's class and never lowers it. A security HIP marked 1 becomes 3.

| Importance | Meaning | Lowest importance for these classes |
|:-:|---|---|
| 1 | Local, cheap to reverse | interpretation, information |
| 2 | One component or one stage, reversible | scope, plan, design, verification, targets, dispute |
| 3 | Scope, design cut or acceptance, costly to reverse | external, release, compliance, security, conflict |
| 4 | Irreversible: data loss, money, security, outside effect | (no class floor: set by the author) |

## Who answers: the judge level

The lab's **judge level** (0 to 4) sets the line. At or below it, the judge panel answers: two judges (one primed with the charter and earlier decisions, one that sees only the memo and its evidence) and an adjudicator, all on the top model. The panel must pick one of the memo's options. Above the line, the owner answers. Only the software team uses the panel so far.

| HIP | Level 0 | Level 1 | Level 2 | Level 3 | Level 4 |
|---|:-:|:-:|:-:|:-:|:-:|
| Importance 4 | 🟧 owner | 🟧 owner | 🟧 owner | 🟧 owner | 🟦 panel |
| Importance 3 | 🟧 owner | 🟧 owner | 🟧 owner | 🟦 panel | 🟦 panel |
| Importance 2 | 🟧 owner | 🟧 owner | 🟦 panel | 🟦 panel | 🟦 panel |
| Importance 1 | 🟧 owner | 🟦 panel | 🟦 panel | 🟦 panel | 🟦 panel |
| Information point | 🟧 owner | 🟩 acknowledged | 🟩 acknowledged | 🟩 acknowledged | 🟩 acknowledged |
| Owner-only point | 🟧 owner | 🟧 owner | 🟧 owner | 🟧 owner | 🟧 owner |

Level 0 is the default: every HIP waits for the owner. Information points need no answer, so from level 1 the runner acknowledges them by policy.

These points always go to the owner, whatever the level:

- a held task whose commit already reached main
- the state disk below its free-space floor
- a point with no options to choose from
- a round limit of a stage that is not improving
- a software project that hangs: eight checks without a saved version, or a money limit that you set
- a stage that is sent back again and again, after a HIP already allowed more rounds
- one more contradiction between design, requirements and frozen tests, after three in the same stage
- a trace export that fails for a reason no author can fix
- a stage that stands still again after an answer to the same question
- a review that is still incomplete after a HIP already allowed another try
- a panel answer whose effect the runner refused
- a panel that failed, was held or was cancelled

Every answer is a decision row with its writer. A panel answer has the writer `judge:panel` and never counts as an owner answer. The owner can overrule it, and the panel's answer stays in the record. In the software factory, a supervisor pushes open owner points at once, then after 24 h, 72 h and 168 h.

## Settings and commands

| What | Command | Notes |
|---|---|---|
| Lab default | `factory-sw lab <lab> --judge-level 2 ...` | Set when the lab is made. Without it the level is 0. |
| One project | `factory-sw hip-policy <project> --judge-level 3 --writer owner:cli --reason "..."` | Beats the lab's level. The newest policy wins. Each change is a decision row. |
| Answer a HIP | `factory answer <record> "<choice>" --writer owner:cli` | The choice must be one of the memo's options. |
| Overrule the panel | `factory-sw overrule <record> "<choice>" --writer owner:cli` | Owner writers only. The runner applies the owner's choice. |

No agent can set the policy from inside a run.

Planned, not built: the HIP interviewer ([requirements](requirements/hip-interviewer.sdoc)). It lets the owner discuss a HIP in the browser and delegate named HIPs to an expert, as advice or with authority to answer. Owner-only HIPs and importance 4 can only get advice.
