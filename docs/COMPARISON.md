# Compared with other agent factories

Most of Vegapunk is the usual pattern. This page shows which parts are usual, what the research team adds, who did it before, and what is not proven.

## The usual pattern

In published agent factories, a planner splits the work, isolated agents do it, and checks, a separate reviewer and a person decide what passes. "Usual" here means that at least three independent sources name the building block. We opened these: Anthropic ([1](https://www.anthropic.com/engineering/building-effective-agents), [2](https://www.anthropic.com/engineering/harness-design-long-running-apps), [3](https://www.anthropic.com/engineering/multi-agent-research-system)), OpenAI ([1](https://openai.com/index/harness-engineering/), [2](https://github.com/openai/symphony/blob/main/SPEC.md)), Cursor ([1](https://cursor.com/blog/scaling-agents), [2](https://cursor.com/blog/self-driving-codebases)), Stripe ([1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents), [2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)), [StrongDM](https://factory.strongdm.ai/), [Gas Town](https://github.com/steveyegge/gastown), [Addy Osmani](https://addyosmani.com/blog/software-factories/) and two research surveys ([A](https://arxiv.org/abs/2404.04834), [B](https://arxiv.org/abs/2409.02977)).

Except for the surveys, these are builders and practitioners describing their own systems or views. They show what is common, not what works best. Several pages of one company count as one source.

| Building block | Usual form | Named by | In Vegapunk |
|---|---|---|---|
| Planner and workers | One agent splits the work, others do one part each | Anthropic, Cursor, Gas Town, surveys A and B | A lab proposes project cards, and each stage has its own author roles ([research](../factory/packs/research/pack.py), [software](../factory/packs/software/pack.py)) |
| Small tasks | One feature or one narrow task at a time | Anthropic, OpenAI, Cursor | One task per short run, and the software build is cut into work packages ([`build.py`](../factory/packs/software/build.py)) |
| Work queue | Tasks wait in a queue or issue tracker | OpenAI, Gas Town, Osmani | Tasks are leased from the ledger ([`lease_next`](../factory/core/runner.py)) |
| Fixed path | Code, not the agent, sets the order of steps | Anthropic, Stripe, Osmani | Fixed stages, each with a gate ([`gates.py`](../factory/core/gates.py)) |
| Isolation | Own copy of the code, a sandbox or a separate machine | OpenAI, Cursor, Stripe, Gas Town, Osmani | A git worktree per run, a guard on tool calls, a sandbox for scripts and builds ([`guard.py`](../factory/core/hooks/guard.py), [`sandbox.py`](../factory/core/sandbox.py)) |
| Automatic checks | Tests, linters and builds decide first | Anthropic, OpenAI, Stripe, Osmani, survey B | The runner runs the checks and reads the results ([`build.py`](../factory/packs/software/build.py)) |
| Separate reviewer | Another agent judges the work | Anthropic, OpenAI, Cursor (later removed), Osmani, surveys A and B | In software, reviewers with and without context, then an adjudicator. In research, one critic reviews most stages, a panel reviews the final report, and access and writing have no reviewer of their own ([software](../factory/packs/software/pack.py), [research](../factory/packs/research/pack.py)) |
| Limits | A cap on rounds, turns, time or parallel agents | Anthropic, OpenAI, Stripe, Gas Town | Turns and time per run ([`runner.py`](../factory/core/runner.py)), rounds per stage and a "stuck" stop ([software](../factory/packs/software/pack.py)) |
| State that survives | Work continues after a crash or a new session | Anthropic, OpenAI, Gas Town, Osmani | One SQLite ledger, and lost tasks are queued again ([`reap`](../factory/core/runner.py)) |
| Logs and traces | You can see later what each agent did | Anthropic, OpenAI, Cursor, Gas Town | Every run, tool call and decision is recorded ([`trace.py`](../factory/core/trace.py)) |
| Human gate | A person reviews, or is asked when agents are stuck | Anthropic, OpenAI, Stripe, Gas Town, Osmani | The owner sets per lab which questions reach them. In software, AI judges answer the rest, and the owner can overrule them ([`hips.py`](../factory/core/hips.py)). Similar: Gas Town [routes problems by severity](https://github.com/steveyegge/gastown/blob/main/docs/design/escalation.md) in a settings file, and Osmani decides per loop where a person reviews |

The human gate is the point of dispute: StrongDM rules out human code review, and Cursor reports a run without any intervention.

## What the research team adds, and who did it before

None of these ideas is new. We found no single system that has all four, but our search was short.

| Part | In Vegapunk | Done before by |
|---|---|---|
| A second calculation | Another agent writes its own analysis from the plan, without the results of the first one, and the runner compares the numbers ([`critic_rederive`](../factory/packs/research/pack.py), [`compare`](../factory/core/analysis.py)) | [Double programming](https://www.clinicalleader.com/doc/is-double-programming-really-required-for-validation-0001) in clinical trials |
| Numbers that can be traced | Every result in a report comes from a registered analysis run. A result typed in digits fails the build ([`report.py`](../factory/core/report.py)) | [data-to-paper](https://github.com/Technion-Kishony-lab/data-to-paper), where a number links to the code line that made it |
| Signed plans | In a confirmatory study, held-back data opens only after the owner signs the plan with a key ([`owner.py`](../factory/core/owner.py)) | Preregistration, and for AI agents [Science Superpowers](https://arxiv.org/abs/2612.15554) (its own test found better traceability, but no measurable drop in false findings), [CONFIRM](https://arxiv.org/abs/2611.01449) and [Blinding the AI Co-Scientist](https://neurips.cc/virtual/2026/166242). StrongDM also holds tests back |
| A test for the reviewers | Texts with planted faults, and clean copies, can measure hits and false alarms ([`scored.py`](../tests/seeded/scored.py)) | [Auditing AI peer reviewers](https://arxiv.org/abs/2611.17052), with 357 errors and twelve systems |

## What is missing or not proven yet

- **No comparison with a simpler setup.** This repository has no measurement that shows the full process beats one agent with good tests. For software, a comparison is planned. Anthropic [published one such pair](https://www.anthropic.com/engineering/harness-design-long-running-apps) for its own setup: one agent alone took 20 minutes and 9 dollars and its main feature was broken, the full process took 6 hours and 200 dollars and worked. Later models made some of the parts unnecessary, so each part has to earn its place again.
- **The second calculation is only partly independent.** Both scripts follow the same plan and often the same random seed. In exploratory studies the second script may read some intermediate files of the first one. All six studies that the factory has published in [Emerald Works](https://github.com/otherland223/emerald-works) had a second calculation, and none passed in full: some numbers differed, others were not computed again. Each study says which.
- **The check for typed numbers sees digits.** A number written as a word is not caught.
- **Reviewers may share blind spots.** Authors and reviewers use the same model by default ([`runner.py`](../factory/core/runner.py)). A [study of AI judges](https://arxiv.org/abs/2605.29800) found that, on language inference tasks, nine models gave about as much information as two independent votes.
- **The reviewer test is easy, and no score is published yet.** It covers two research roles, the critic and the primed panel reviewer. Its faults are stated openly. It does not show that reviewers find hidden ones.
- **No hidden acceptance tests for software.** The tests are frozen, but the implementer can read and run them.
- **No spending limit by default.** Costs are recorded. A daily limit exists, but you must switch it on ([Operations](OPERATIONS.md#cost-limits)).

