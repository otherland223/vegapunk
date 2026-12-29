# Compared with other agent factories

Vegapunk is [one core and teams that plug into it](CORE.md). This page compares it, feature by feature, with eight other ways to let AI agents do long work.

**In short**

- Most of Vegapunk is the usual pattern. The idea of a core without roles and teams as folders is not new either: Gas City has it, needs no code for a new team, and has a registry for sharing teams.
- Agents for research are not rare either: EvoScientist and others have them. What we found in none of the eight is one core with a full research team and a full software team, tests that are locked before the code is written, and overruling an AI judge later. Two more parts are less common: a list of files for each task, and a level that sets which questions AI judges may answer.
- Missing in Vegapunk: more than one machine, more than one model vendor, parallel work inside a project, issue trackers, pull requests, chat, other users, and a measurement that it works better than a simpler setup.

[What is compared](#what-is-compared) · [The features](#the-features) · [What is rare here](#what-vegapunk-has-that-is-rare) · [What others have](#what-others-have-that-vegapunk-lacks) · [Size](#size) · [The usual pattern](#the-usual-pattern) · [Related work](#what-the-research-team-adds-and-who-did-it-before) · [Not proven](#what-is-missing-or-not-proven-yet)

## What is compared

All pages were opened in December 2026. "State of" is the date of the text or of the version.

| System | What it is | State of | Why it is here |
|---|---|---|---|
| **Vegapunk** | Core and teams, for one owner on one machine | 0.1.0, December 2026 | This repository |
| [**Gas City**][gcread] | Open source core and teams ("packs"). [Gas Town][gtread] is the older system by the same project. A cell says so if it is about Gas Town | 1.5.3, December 2026 | The nearest to the idea of Vegapunk |
| [**Symphony**][syread] | Specification and sample program by OpenAI: one Codex agent per issue. The sample is [for evaluation only][syelix] | Post April 2026, code September 2026 | The issue tracker as the control page |
| **StrongDM** | A company's [software factory][sdstory]. The factory is not public, its [Attractor specification][atspec] is. Most cells are about the specification | Post February 2026, specification March 2026 | No human reads the code |
| **Stripe** | "Minions", the [coding agents inside Stripe][st1] | February 2026 | Numbers from daily use in a large company |
| **Cursor** | Product with cloud agents, now named Grok Build, and [published tests][cu1] with very many agents | Posts January and February 2026, documentation December 2026 | The largest number of agents at once |
| [**OpenHands**][ohread] | Open source agent platform, with a [guide for a software factory][ohfac] | 1.60.0, December 2026 | You can run it yourself, from issue to merge |
| [**EvoScientist**][esread] | Open source research assistant with a team of agents: plan, literature, code, data analysis, writing | 0.4.9, December 2026 | The research system in this comparison, still changing daily |
| **Claude Code** | One session of the [coding agent][ccteam] that Vegapunk itself starts, with its own options | December 2026 | The baseline: do you need a factory at all? |

**Left out**

- **[freephdlabor][x1]**, also for research, is near to our idea: users can [modify, add or remove agents][x2]. We took EvoScientist because its documentation covers more of the features. [AI Scientist-v2][x3] and [Agent Laboratory][x4] are for research too: the first works on machine learning, the second goes through three given phases.
- **Devin, Factory (Droids), GitHub Copilot cloud agent, Codex cloud, Jules** are hosted products or services in which agents do coding tasks, in most cases up to a pull request ([Devin][x5], [Factory][x6], [Copilot][x7], [Codex][x8], [Jules][x9]). Cursor stands for this group, because it also published tests with very many agents.
- **LangGraph and CrewAI** are libraries to build a factory with. LangGraph was a column before. It had the least to say: 29 of 51 cells were "not stated" or "you program it yourself". EvoScientist [is built on it][esagents].
- **MetaGPT**: its last release is from April 2024.

## The features

- **yes, partly, no**: what the source says. "Optional" means it exists and you switch it on.
- **not stated**: we did not find it in the pages we read. It is not a "no".
- **Each cell is a link** to its source: for Vegapunk the code or a page here, for the others a page of the maker. Exception: that Stripe uses Claude Code is written by Stripe.
- These are the makers' own words, shortened by us. We did not run the other systems.

### Organise the work

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Splits a goal into tasks** | [yes](../factory/packs/software/pack.py) | [yes][gchow] | [if you ask][sypost] | not stated | not stated | [yes][cuproj] | [yes][ohread] | [yes][esplan] | [yes][ccteam] |
| **Where tasks wait** | [ledger](../factory/core/db.py) | [task store][gchow] | [issue tracker][syspec] | not stated | not stated | [task board][cuproj] | [GitHub labels][ohfac] | [plan file][esprompt] | [task list][ccteam] |
| **Tasks wait for other tasks** | [yes](../factory/core/runner.py) | [yes][gchow] | [yes][sypost] | [yes][atspec] | not stated | not stated | [yes][ohfac] | [agent decides][esprompt] | [yes][ccteam] |
| **Several agents at once in one project** | [no, one at a time](../factory/core/runner.py) | [yes][gchow] | [yes][syspec] | [yes][atspec] | [yes][st1] | [yes][cuproj] | [yes][ohfac] | [yes][esprompt] | [yes][ccflow] |
| **Code sets the order of steps** | [yes](../factory/core/gates.py) | [yes][gchow] | [no, agent][sypost] | [yes][atspec] | [yes][st2] | [no, agent][cuproj] | [partly][ohfac] | [no, agent][esprompt] | [optional][ccflow] |
| **Starts work on a schedule or event** | [partly: starts when tasks wait](../factory/core/supervisor.py) | [yes][gchow] | [yes][syspec] | not stated | [partly][st1] | [yes][cuauto] | [yes][ohread] | [yes][esread] | [yes, in cloud][ccrout] |

### Kinds of work and teams

A team here is a set of agent roles with their steps, prompts and checks.

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Comes ready for** | [re&shy;search, soft&shy;ware, partly experi&shy;ments](../factory/packs) | [soft&shy;ware][gcread] | [soft&shy;ware][syread] | [soft&shy;ware][sdstory] | [soft&shy;ware][st1] | [soft&shy;ware][cuproj] | [soft&shy;ware][ohfac] | [re&shy;search][esread] | [soft&shy;ware, web re&shy;search][ccflow] |
| **Core has no built-in roles** | [partly](CORE.md#where-the-line-is-not-clean-yet) | [yes][gchow] | [yes][syspec] | [yes][atspec] | not stated | not stated | not stated | [no][esread] | not stated |
| **Define your own team or flow** | [yes: a folder with Python and prompts](TEAMS.md) | [yes, TOML][gcfaq] | [partly, one file][syspec] | [yes, graph file][atspec] | [yes, code][st2] | [partly, agent files][cusub] | [partly, agent files][ohfile] | [partly, skill files][esexpert] | [yes, scripts][ccflow] |
| **Install a team as a package** | [no, you copy a folder](TEAMS.md) | [yes, registry][gcpacks] | not stated | not stated | not stated | [yes, plugins][cuplug] | [yes, plugins][ohplug] | [yes, skills][esskill] | [yes, plugins][ccplug] |

### Isolation and safety

A worktree is a second working copy of a Git repository. A sandbox limits what a program can read, write and reach.

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Own copy of the files per task** | [yes, work&shy;tree](../factory/core/runner.py) | [yes, work&shy;tree][gpimpl] | [yes, folder][syspec] | not stated | [yes, machine][st2] | [yes, machine][cucap] | [yes, container][ohfac] | [optional, per session][esread] | [optional, work&shy;tree][cctree] |
| **Agent runs in a sandbox** | [partly: only its scripts and builds](../factory/core/sandbox.py) | [optional, by agent program][gcagent] | [up to you][syspec] | [optional][atloop] | [yes][st2] | [yes][cucloud] | [optional, Docker][ohdock] | [optional, shell only][essand] | [optional, shell only][ccbox] |
| **A program checks each tool call** | [yes](../factory/core/hooks/guard.py) | not stated | [up to you][syspec] | [optional][atspec] | [partly: outside tools][st2] | [optional][cuhook] | [optional][ohhook] | [partly: shell][essec] | [optional][cchook] |
| **List of files each task may write** | [yes](../factory/core/runner.py) | not stated | [partly: its folder][syspec] | not stated | not stated | not stated | not stated | [partly: its folder][essec] | [optional, by rule][ccperm] |
| **Secrets kept from the agent** | [partly](../factory/core/runner.py) | [partly][gctrust] | [partly: tracker login][syspec] | [yes][atloop] | [partly: no pro&shy;duction access][st2] | [optional][cunet] | [partly][ohsecret] | not stated | [partly][ccboxset] |
| **Network closed** | [partly: scripts and tests](../factory/core/sandbox.py) | not stated | not stated | not stated | [yes][st2] | [optional][cunet] | [optional, Enterprise][ohnet] | [no][essand] | [asks, in sandbox][ccbox] |

### Checking

"Not stated" in a whole row means: we did not find it in the pages we read. It does not prove that nobody does it.

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **A program must pass before work goes on** | [yes](../factory/core/gates.py) | [yes][gcform] | [up to you][sywork] | [yes][atspec] | [yes][st2] | [optional][cucap] | [yes][ohfac] | not stated | [optional][ccgoal] |
| **Tests written first, then locked** | [yes, software](SOFTWARE.md#stages) | not stated | not stated | not stated | not stated | not stated | not stated | not stated | not stated |
| **Acceptance tests hidden from the builder** | [no, but in experi&shy;ments](../factory/packs/experiment/README.md#what-makes-it-special) | not stated | not stated | [yes, often][sdstory] | not stated | not stated | not stated | not stated | not stated |
| **Another agent reviews** | [yes, most stages](CORE.md#reviews) | [yes][gcfaq] | [partly: own review][sywork] | [yes, AI judges][sdstory] | not stated | [yes][cu3] | [yes][ohfac] | [optional][esgoal] | [optional][ccbest] |
| **The findings are judged too** | [yes, not at each research stage](CORE.md#reviews) | [partly: merged][gpgstack] | not stated | not stated | not stated | not stated | not stated | not stated | [yes, paid][ccrev] |
| **A second agent repeats the calculation** | [yes, research](../factory/packs/research/pack.py) | not stated | not stated | not stated | not stated | not stated | not stated | not stated | [partly: sources][ccflow] |
| **Looks at the running product** | [yes, software](../factory/packs/software/build.py) | [yes, in a pack][gpgstack] | [yes, video][sypost] | not stated | not stated | [yes][cucap] | [yes][ohqa] | not stated | [optional][ccbest] |

### The human

StrongDM: the cell is about its public specification, which has a gate for a human. In its own factory, [nobody reviews code][sdstory].

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **When a person is asked** | [open question, rounds used up](HIPS.md) | [you choose][gpread] | [reviews results][sypost] | [where you place a gate][atspec] | [each pull request][st1] | [plan, then result][cu3] | [optional][ohsec] | [before shell commands][esread] | [before actions][ccmode] |
| **Questions have an importance level** | [yes, 4 levels](HIPS.md#importance) | [yes, Gas Town][gtesc] | not stated | not stated | not stated | [partly: change risk][cuappr] | [partly: action risk][ohsec] | not stated | not stated |
| **AI answers the smaller ones** | [yes, software: you set the line](HIPS.md#who-answers-the-judge-level) | [yes, Gas Town][gtread] | not stated | not stated | not stated | [yes, low risk][cuappr] | [yes, low risk][ohsec] | not stated | [yes, tool calls][ccmode] |
| **Overrule a recorded AI answer later** | [yes, software](HIPS.md#who-answers-the-judge-level) | not stated | not stated | not stated | not stated | not stated | not stated | not stated | not stated |
| **Approval signed with a key** | [yes, research: none finished yet](CONFIRMATORY.md) | not stated | not stated | not stated | not stated | not stated | not stated | not stated | not stated |

### State and recovery

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Where the state is kept** | [SQLite file](../factory/core/db.py) | [Dolt database][gcread] | [tracker and files][syspec] | [files][atspec] | not stated | not stated | [files][ohdock] | [SQLite file][essess] | [files][ccsess] |
| **After a crash** | [task starts again](../factory/core/runner.py) | [new agent takes it][gcfaq] | [reads tracker again][syspec] | [from last step][atspec] | not stated | not stated | [after planned restart][ohfac] | [you resume it][esrub] | [you resume it][ccsess] |
| **Go back to an earlier state** | [yes, software versions](SOFTWARE.md#saved-versions) | not stated | not stated | not stated | not stated | [yes][cuover] | [partly: chat][ohconv] | not stated | [yes][ccckpt] |

### Seeing what happens

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Web page** | [yes, local](../cp/README.md) | [yes, local][gcdash] | [optional][syspec] | [optional][atspec] | [yes][st1] | [yes][cucloud] | [yes][ohread] | [yes, local][esread] | [in the terminal][ccview] |
| **Record of what each agent did** | [yes](../factory/core/trace.py) | [yes, events][gchow] | [yes, logs][syspec] | [yes][atspec] | [yes][st1] | [yes][cucap] | [yes][ohotel] | [yes, events][esjson] | [yes][ccotel] |
| **Cost of each run** | [yes](../factory/core/runner.py) | [yes, estimate][gccli] | [tokens only][syspec] | not stated | not stated | not stated | [yes][ohauto] | [tokens only][esjson] | [yes, estimate][cchead] |
| **Comes to you with news** | [digest, push in software](../factory/core/supervisor.py) | [mail, SMS, Gas Town][gtesc] | [in the tracker][sywork] | not stated | not stated | [Slack][cuauto] | [Slack][ohread] | [yes, in chat][esagents] | [terminal signal][ccview] |

### Limits and learning

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Limit on rounds** | [yes](SOFTWARE.md#rounds) | [yes][gcform] | [yes][syspec] | [optional][atspec] | [yes, 2 CI runs][st1] | not stated | [yes][ohgoal] | [yes, 3 gradings][esrub] | [optional][cccli] |
| **Limit on time** | [yes](../factory/core/runner.py) | [partly: checks][gcform2] | [yes][syspec] | [optional][atspec] | not stated | not stated | [yes][ohauto] | [partly: each command][esset] | not stated |
| **Limit on money** | [optional, off by default](COSTS.md#cost-limits) | not stated | not stated | not stated | not stated | [yes, monthly][cuprice] | [optional][ohmetric] | not stated | [optional][cccli] |
| **Learns from mistakes** | [partly: research, proposals only](../factory/core/meta.py) | [yes, in a pack][gpcomp] | [by people][sypost] | not stated | not stated | [yes][cubug] | [optional][ohmem] | [yes][esread] | [yes, notes][ccmem] |

### Scale, models and connections

CI is the server that builds and tests each change.

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Runs on several machines** | [no](INSTALL.md#what-you-need) | [yes][gcagent] | [optional][syspec] | [optional][atloop] | [yes][st2] | [yes][cucloud] | [yes][ohread] | [no, local tool][essec] | [in the cloud][ccweb] |
| **Can be rented as a service** | [no](INSTALL.md#what-you-need) | not stated | not stated | not stated | [no, internal][st1] | [yes][cucloud] | [yes][ohread] | not stated | [yes][ccweb] |
| **Agents at once, as stated** | [1 per project](../factory/core/runner.py) | [20 to 30, Gas Town][gtread] | [10, default][syspec] | not stated | [about 6 per person][st2] | [hun&shy;dreds, a test][cu1] | [6, example][ohfac] | not stated | [16, default][ccflow] |
| **Models from several vendors** | [no, Claude only](../factory/core/runner.py) | [yes][gcfaq] | [no, Codex][syspec] | [yes][sdweather] | not stated | [yes][cuprice] | [yes][ohllm] | [yes][esread] | [no, Claude][ccmodel] |
| **Another model for each role** | [possible, not used](../factory/core/runner.py) | [yes][gcagent] | not stated | [yes][sdweather] | not stated | [yes][cu1] | [yes][ohprof] | [partly: helper tasks][esset] | [yes, Claude only][ccsub] |
| **Works from an issue tracker** | [no](HOW-IT-WORKS.md) | [yes][gpgit] | [yes, five][syelix] | not stated | [yes, internal][st1] | [yes][cucloud] | [yes][ohint] | not stated | [partly][ccrout] |
| **Opens pull requests** | [no](HOW-IT-WORKS.md#safeguards) | [yes][gcread] | [yes, by its agents][sypost] | not stated | [yes][st1] | [yes][cucloud] | [yes][ohfac] | not stated | [yes][ccweb] |
| **Waits for your CI** | [no, own checks](CORE.md#5-the-program-checks-the-result) | [optional][gcform2] | [yes][sypost] | not stated | [yes][st1] | [yes][cucap] | [yes][ohfac] | not stated | [yes, in cloud][ccweb] |
| **Chat such as Slack** | [no](../factory/core/supervisor.py) | [yes, in a pack][gpslack] | not stated | not stated | [yes][st1] | [yes][cucloud] | [yes][ohint] | [yes][esread] | [yes, Team plans][cctag] |

### Maturity

| Feature | Vega&shy;punk | Gas City | Sym&shy;phony | Strong&shy;DM | Stripe | Cursor | Open&shy;Hands | Evo&shy;Sci&shy;en&shy;tist | Claude Code |
|---|---|---|---|---|---|---|---|---|---|
| **Used for real work** | [6 own studies, no soft&shy;ware release](../README.md) | not stated | [some OpenAI teams][sypost] | [by its makers][sdstory] | [yes, Stripe][st1] | [yes][cu3] | not stated | [6 accepted papers][esread] | [yes, Stripe too][st2] |
| **Published result** | [none against a simpler setup](#what-is-missing-or-not-proven-yet) | not stated | [merges up 500%][sypost] | not stated | [1,300 merges a week][st2] | [merge rate as others][cu3] | [6 merges, example][ohfac] | [own test against 7 systems][espaper] | not stated |
| **Licence** | [MIT](../LICENSE) | [MIT][gclic] | [Apache 2.0][syread] | [Apache 2.0, spec only][atlic] | [internal][st1] | [paid product][cuprice] | [MIT][ohlic] | [Apache 2.0][eslic] | [not open source][cclic] |

## What Vegapunk has that is rare

First the core and the teams. "Not stated" is again about the pages we read.

1. **One core for research and for software.** Both teams use the same code for tasks, guard, gates, record and web page. Six of the eight others come ready for software, EvoScientist for research, and Claude Code for software with a ready flow for web research. A new team in Gas City could do other work, but we found no such pack described. The third team of Vegapunk, experiments, is not a module of the same kind: it works inside the research factory, commands start its steps, and it [has no gates](TEAMS.md#what-does-not-fit-well).
2. **Tests are locked before the code is written.** In the software team one agent writes the tests, the runner freezes them, and the agent that writes the code cannot change them. None of the eight others states this. StrongDM goes further in another way: it keeps its tests outside the code.
3. **Each task has a list of files it may write.** The guard, a program that checks every tool call, enforces it, and the runner checks the result again. In Claude Code you can write such rules by hand. Symphony and EvoScientist keep an agent in its folder.
4. **You set which questions reach you.** Each question has one of four levels of importance, and one setting per lab decides up to which level AI judges answer. You can overrule a judge later. So far only the software team uses the judges. Near to it: Gas Town sends problems on by severity, and Cursor and OpenHands let low-risk actions pass. Overruling a recorded AI answer is not stated for any of the eight.

The four additions of the research team are [further below](#what-the-research-team-adds-and-who-did-it-before).

## What others have that Vegapunk lacks

| Missing in Vegapunk | Who has it |
|---|---|
| **Many machines or a cloud.** Vegapunk runs on one Linux computer | All but EvoScientist, for some only as an option |
| **Parallel work inside a project.** Projects run side by side, but the tasks of one project run one after the other | All eight |
| **Models from several vendors.** Vegapunk starts only Claude Code, by default with one model for all roles. Authors and reviewers can then share blind spots | Gas City, StrongDM, Cursor, OpenHands, EvoScientist |
| **Issue tracker, pull request, CI.** The software team ends with a tested version in a local repository. It does not push | Gas City, Symphony, Stripe, Cursor, OpenHands, Claude Code |
| **Chat.** A push message can go out through a command that you choose, but you cannot answer in a chat | Gas City (early version), Stripe, Cursor, OpenHands, EvoScientist, Claude Code |
| **The agent itself in a sandbox or its own machine.** In Vegapunk the scripts, builds and tests run in a sandbox. The agent process does not: it has no shell, and the guard checks its tool calls | Stripe, Cursor, Claude Code in the cloud, and as an option OpenHands and StrongDM. Gas City can switch on the sandbox of the agent program, for each agent. Claude Code and EvoScientist can put the shell commands in one |
| **Tests that the builder cannot see**, for software | StrongDM |
| **Teams without Python, and a place to share them** | Gas City. Cursor, OpenHands and Claude Code share plugins, EvoScientist shares skills |
| **Learning from past work.** In Vegapunk only the research team has it, as proposals that change nothing by themselves | Gas City, Cursor, EvoScientist, Claude Code, OpenHands (optional) |
| **A video of the running product.** The software team makes screenshots | Symphony, Cursor |
| **Several users.** Vegapunk has one owner and no accounts | Cursor, for example, has [shared projects for teams][cuproj] |
| **Daily use and numbers from it.** The software team has not released a real project. The research team has published six studies, all by the owner of this repository | Stripe, OpenAI for Symphony, Cursor. EvoScientist reports [six accepted papers][esread] at one conference |

## Size

Vegapunk is small: one owner, one machine, one agent at a time in each project. The rows "Agents at once" and "Published result" [above](#scale-models-and-connections) give the numbers of the others, up to hundreds of agents and 1,300 merged changes a week.

## The usual pattern

In published agent factories, a planner splits the work, isolated agents do it, and checks, a separate reviewer and a person decide what passes. "Usual" here means that at least three independent sources name the building block. We opened these: Anthropic ([1](https://www.anthropic.com/engineering/building-effective-agents), [2](https://www.anthropic.com/engineering/harness-design-long-running-apps), [3](https://www.anthropic.com/engineering/multi-agent-research-system)), OpenAI ([1](https://openai.com/index/harness-engineering/), [2](https://github.com/openai/symphony/blob/main/SPEC.md)), Cursor ([1](https://cursor.com/blog/scaling-agents), [2](https://cursor.com/blog/self-driving-codebases)), Stripe ([1](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents), [2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)), [StrongDM](https://factory.strongdm.ai/), [Gas Town](https://github.com/gastownhall/gastown), [Addy Osmani](https://addyosmani.com/blog/software-factories/) and two research surveys ([A](https://arxiv.org/abs/2404.04834), [B](https://arxiv.org/abs/2409.02977)).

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
| Human gate | A person reviews, or is asked when agents are stuck | Anthropic, OpenAI, Stripe, Gas Town, Osmani | The owner sets per lab which questions reach them. In software, AI judges answer the rest, and the owner can overrule them ([`hips.py`](../factory/core/hips.py)). Similar: Gas Town [routes problems by severity](https://github.com/gastownhall/gastown/blob/main/docs/design/escalation.md) in a settings file, and Osmani decides per loop where a person reviews |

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

This is about Vegapunk itself, not about the others.

- **No comparison with a simpler setup.** This repository has no measurement that shows the full process beats one agent with good tests. For software, a comparison is planned. Anthropic [published one such pair](https://www.anthropic.com/engineering/harness-design-long-running-apps) for its own setup: one agent alone took 20 minutes and 9 dollars and its main feature was broken, the full process took 6 hours and 200 dollars and worked. Later models made some of the parts unnecessary, so each part has to earn its place again.
- **The software team is not tested on a real product.** Its whole path has run only in tests with a stand-in for the agent.
- **The signed plan has not been used to the end.** No confirmatory study is finished.
- **The second calculation is only partly independent.** Both scripts follow the same plan and often the same random seed. In exploratory studies the second script may read some intermediate files of the first one. All six studies that the factory has published in [Emerald Works](https://github.com/otherland223/emerald-works) had a second calculation, and none passed in full: some numbers differed, others were not computed again. Each study says which.
- **The check for typed numbers sees digits.** A number written as a word is not caught.
- **Reviewers may share blind spots.** Authors and reviewers use the same model by default ([`runner.py`](../factory/core/runner.py)). A [study of AI judges](https://arxiv.org/abs/2605.29800) found that, on language inference tasks, nine models gave about as much information as two independent votes.
- **The reviewer test is easy, and no score is published yet.** It covers two research roles, the critic and the primed panel reviewer. Its faults are stated openly. It does not show that reviewers find hidden ones.
- **No hidden acceptance tests for software.** The tests are frozen, but the implementer can read and run them.
- **No spending limit by default.** Costs are recorded. A daily limit exists, but you must switch it on ([Costs](COSTS.md#cost-limits)).

[atlic]: https://github.com/strongdm/attractor/blob/fb57a55ed97372a27ac90102f436947e29f48426/LICENSE
[atloop]: https://github.com/strongdm/attractor/blob/fb57a55ed97372a27ac90102f436947e29f48426/coding-agent-loop-spec.md
[atspec]: https://github.com/strongdm/attractor/blob/fb57a55ed97372a27ac90102f436947e29f48426/attractor-spec.md
[ccbest]: https://code.claude.com/docs/en/best-practices
[ccbox]: https://code.claude.com/docs/en/sandboxing
[ccboxset]: https://code.claude.com/docs/en/sandbox-setup
[ccckpt]: https://code.claude.com/docs/en/checkpointing
[cccli]: https://code.claude.com/docs/en/cli-reference
[ccflow]: https://code.claude.com/docs/en/workflows
[ccgoal]: https://code.claude.com/docs/en/goal
[cchead]: https://code.claude.com/docs/en/headless
[cchook]: https://code.claude.com/docs/en/hooks
[cclic]: https://github.com/anthropics/claude-code/blob/main/LICENSE.md
[ccmem]: https://code.claude.com/docs/en/memory
[ccmode]: https://code.claude.com/docs/en/permission-modes
[ccmodel]: https://code.claude.com/docs/en/model-config
[ccotel]: https://code.claude.com/docs/en/monitoring-usage
[ccperm]: https://code.claude.com/docs/en/permissions
[ccplug]: https://code.claude.com/docs/en/plugins/overview
[ccrev]: https://code.claude.com/docs/en/code-review
[ccrout]: https://code.claude.com/docs/en/routines
[ccsess]: https://code.claude.com/docs/en/sessions
[ccsub]: https://code.claude.com/docs/en/sub-agents
[cctag]: https://code.claude.com/docs/en/slack
[ccteam]: https://code.claude.com/docs/en/agent-teams
[cctree]: https://code.claude.com/docs/en/worktrees
[ccview]: https://code.claude.com/docs/en/agent-view
[ccweb]: https://code.claude.com/docs/en/claude-code-on-the-web
[cu1]: https://cursor.com/blog/scaling-agents
[cu3]: https://cursor.com/blog/long-running-agents
[cuappr]: https://docs.grok.com/build/agents-window/approval-agents
[cuauto]: https://docs.grok.com/build/agents-window/cloud-agent/automations
[cubug]: https://docs.grok.com/build/agents-window/bugbot
[cucap]: https://docs.grok.com/build/agents-window/cloud-agent/capabilities
[cucloud]: https://docs.grok.com/build/agents-window/cloud-agent
[cuhook]: https://docs.grok.com/build/agents-window/hooks
[cunet]: https://docs.grok.com/build/agents-window/cloud-agent/security-network
[cuover]: https://docs.grok.com/build/agents-window/agent/overview
[cuplug]: https://docs.grok.com/build/agents-window/plugins
[cuprice]: https://docs.grok.com/build/agents-window/models-and-pricing
[cuproj]: https://docs.grok.com/build/agents-window/agent/projects
[cusub]: https://docs.grok.com/build/agents-window/subagents
[esagents]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/AGENTS.md
[esexpert]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/EvoScientist/subagents/expert_container.py
[esgoal]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/docs/guides/goal.md
[esjson]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/docs/guides/stream-json.md
[eslic]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/LICENSE
[espaper]: https://arxiv.org/abs/2603.08127
[esplan]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/EvoScientist/subagents/planner.yaml
[esprompt]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/EvoScientist/prompts.py
[esread]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/README.md
[esrub]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/docs/guides/rubric.md
[essand]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/EvoScientist/sandbox/__init__.py
[essec]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/SECURITY.md
[essess]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/EvoScientist/sessions.py
[esset]: https://github.com/EvoScientist/EvoScientist/blob/e294af502cd23ce0aa7aeeb1da6e8b1aa2efe9df/EvoScientist/config/settings.py
[esskill]: https://github.com/EvoScientist/EvoSkills/blob/3b675e74ec224737fbdb7567bcd3f916418cc805/README.md
[gcagent]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/guides/configuring-an-agent.md
[gccli]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/reference/cli.md
[gcdash]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/getting-started/dashboard.md
[gcfaq]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/getting-started/faq.md
[gcform]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/tutorials/05-formulas.md
[gcform2]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/reference/specs/formula-spec-v2.md
[gchow]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/getting-started/how-gas-city-works.md
[gclic]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/LICENSE
[gcpacks]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/guides/understanding-packs.md
[gcread]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/README.md
[gctrust]: https://github.com/gastownhall/gascity/blob/855bfe3943f192a978ced80163142fbc3f5c0012/docs/reference/trust-boundaries.md
[gpcomp]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/compound-engineering/README.md
[gpgit]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/github/README.md
[gpgstack]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/gstack/README.md
[gpimpl]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/gascity/formulas/implementation-base.formula.toml
[gpread]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/gascity/README.md
[gpslack]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/slack-full/README.md
[gtesc]: https://github.com/gastownhall/gastown/blob/c781c1204077a55db0f0a5413293d518ca69ee43/docs/design/escalation.md
[gtread]: https://github.com/gastownhall/gastown/blob/c781c1204077a55db0f0a5413293d518ca69ee43/README.md
[ohauto]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/agent-canvas/managing-automations.mdx
[ohconv]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/agent-canvas/conversations.mdx
[ohdock]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/agent-canvas/backend-setup/docker-execution.mdx
[ohfac]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/use-cases/software-factory.mdx
[ohfile]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/agent-file-based.mdx
[ohgoal]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/convo-goal.mdx
[ohhook]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/customization/hooks.mdx
[ohint]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/settings/integrations-settings.mdx
[ohlic]: https://github.com/OpenHands/OpenHands/blob/0451ea0a9d616bdd23297fc439e4b4eed999dc8a/LICENSE
[ohllm]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/llms/llms.mdx
[ohmem]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/persistent-memory.mdx
[ohmetric]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/metrics.mdx
[ohnet]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/enterprise/k8s-install/sandbox-network-access.mdx
[ohotel]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/observability.mdx
[ohplug]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/plugins.mdx
[ohprof]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/agent-canvas/agent-profiles.mdx
[ohqa]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/openhands/usage/use-cases/qa-changes.mdx
[ohread]: https://github.com/OpenHands/OpenHands/blob/0451ea0a9d616bdd23297fc439e4b4eed999dc8a/README.md
[ohsec]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/security.mdx
[ohsecret]: https://github.com/OpenHands/docs/blob/c7bb3021b23cc79334f814520abb9eba15ae6ab8/sdk/guides/secrets.mdx
[sdstory]: https://factory.strongdm.ai/
[sdweather]: https://factory.strongdm.ai/weather-report
[st1]: https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents
[st2]: https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2
[syelix]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/elixir/README.md
[sypost]: https://openai.com/index/open-source-codex-orchestration-symphony/
[syread]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/README.md
[syspec]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/SPEC.md
[sywork]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/elixir/WORKFLOW.md
[x1]: https://github.com/ltjed/freephdlabor
[x2]: https://arxiv.org/abs/2510.15624
[x3]: https://github.com/SakanaAI/AI-Scientist-v2
[x4]: https://github.com/SamuelSchmidgall/AgentLaboratory
[x5]: https://docs.devin.ai/work-with-devin/advanced-capabilities
[x6]: https://docs.factory.com/workstreams/quickstart
[x7]: https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-on-github
[x8]: https://learn.chatgpt.com/docs/cloud
[x9]: https://jules.google/docs/
