# Sources of the factory patterns

This page holds the evidence for [Factory patterns](COMPARISON.md). All pages were opened in December 2026, and those about the patterns on 29 December 2026. The notes are short forms of what the makers write. We ran none of the systems.

- [The systems](#the-systems)
- The patterns: [take in work](#take-in-work) · [plan and split](#plan-and-split) · [run agents](#run-agents) · [isolate](#isolate) · [check](#check) · [ask a human](#ask-a-human) · [merge and release](#merge-and-release) · [watch and pay](#watch-and-pay) · [learn and scale](#learn-and-scale)
- [Eight systems, feature by feature](#eight-systems-feature-by-feature): [Gas City](#gas-city) · [Symphony](#symphony) · [StrongDM](#strongdm) · [Stripe](#stripe) · [Cursor](#cursor) · [OpenHands](#openhands) · [EvoScientist](#evoscientist) · [Claude Code](#claude-code)
- [Related work on research](#related-work-on-research)
- [Read, but not counted](#read-but-not-counted)

## The systems

"State of" is the date of the text or of the version. "Documentation" without a date is the state of the day on which we read it.

| System | What it is | State of |
|---|---|---|
| [Gas City][gcread] | Open source core and teams, called packs. [Gas Town][gtread] is the older system of the same project | 1.5.3, December 2026 |
| [Symphony][syread] | Specification and sample program by OpenAI: one Codex agent for each issue. The sample is [for evaluation only][syelix] | Post April 2026, code September 2026 |
| [StrongDM][sdstory] | A company's software factory. It is not public. Its [Attractor specification][atspec] is | Post February 2026, specification March 2026 |
| [Stripe][st1] | "Minions", the coding agents inside Stripe | February 2026 |
| [Cursor][cu1] | Product with cloud agents, now named Grok Build, and published tests with very many agents | Posts January and February 2026, documentation December 2026 |
| [OpenHands][ohread] | Open source agent platform with a [guide for a software factory][ohfac] | 1.60.0, December 2026 |
| [EvoScientist][esread] | Open source research assistant with a team of agents | 0.4.9, December 2026 |
| [Claude Code][ccteam] | The coding agent that Vegapunk itself starts | Documentation |
| [Warp Factories][wfact] | Product to set up software factories | Documentation |
| [GitHub Agentic Workflows][ghabout] | Agents inside GitHub Actions | Post February 2026, documentation |
| [Devin][dvadv] | Hosted coding agent that can manage others | Documentation |
| [Factory][faarch] | Coding agents, called Droids. We read mostly about its Missions. They are being deprecated, and [Workstreams][fawork] replace them | Post April 2026, documentation |
| [Augment Intent][augint] | Workspace for several coding agents. Harness [bought parts of Augment][augsale] in October 2026 | Post February 2026, updated June 2026 |
| [Dash0 AI SDLC][dash] | Control room above coding agents, [formerly Darkplane][dashname] | AutoMerge November 2026, documentation |
| [LaunchDarkly][ldwhat] | Service for releases in small steps | Post October 2026 |
| [StackGen][stackgen] | Agents for running software | [Launched September 2026][sgnews] |
| [Mastra Factory][mfwhat] | Open source software factory, from an issue to a reviewed pull request | Post November 2026, documentation |
| [Tessl][tessl] | Platform to build a factory one workflow at a time | Documentation, launched November 2026 |
| [Anthropic][anharn] and [OpenAI][oaharn] | Reports on their own agent setups | Several posts, 2024 to 2026 |
| [BCG Platinion][bcg], [Pulumi][pulumi], [Addy Osmani][osmani] | Descriptions of the factory idea by a consultancy, a vendor and an engineer | March, May and July 2026 |
| [The AI Scientist][aisci], [AI Scientist-v2][aisci2], [Co-Scientist][cosci], [Kosmos][kosmos], [freephdlabor][freephd], [data-to-paper][d2p] | Research systems. We read the summaries of the papers, and the start page of data-to-paper | 2024 to 2025 |

## Take in work

| Pattern | Sources |
|---|---|
| 1. Written goal | StrongDM: [specifications and scenarios drive the agents][sdstory]<br>Factory: [goal, milestones and success criteria first][famiss]<br>Augment: [a specification that you approve][augint] |
| 2. Trackers and chat | Symphony: [reads issues from a tracker][syspec]<br>Stripe: [most runs start in Slack][st1]<br>OpenHands: [a triage step for GitHub issues][ohfac]<br>Warp: [Slack, Teams, Linear, Jira and code hosts][wauto]<br>Devin: [an automation that sorts what comes in][dvauto]<br>GitHub: [issue triage as an example workflow][ghtri]<br>Mastra Factory: [issues from GitHub, GitLab, Linear and Jira, and incidents][mfcap] |
| 3. Schedule or event | Warp: [schedules, webhooks and events][wauto]<br>Devin: [schedules, webhooks and events][dvauto]<br>GitHub: [triggers in the workflow file][ghtrig]<br>Cursor: [automations][cuauto]<br>OpenHands: [automations][ohread]<br>Claude Code: [routines in the cloud][ccrout]<br>Tessl: [loops start on a trigger or a schedule][tessl]<br>Factory: [automations in Workstreams][fawork] |
| 4. Agents propose work | Symphony: [agents create new issues for what they notice][sypost]<br>Co-Scientist: [generates and ranks hypotheses][cosci]<br>AI Scientist-v2: [formulates hypotheses itself][aisci2]<br>EvoScientist: [a researcher agent for ideas][espaper] |

## Plan and split

| Pattern | Sources |
|---|---|
| 5. Planner and workers | Anthropic: [a lead agent and subagents][anmulti]<br>Cursor: [planners and workers][cu1]<br>Factory: [an orchestrator and workers][faarch]<br>Gas City: [agents fan work out][gchow]<br>Devin: [one session starts and manages others][dvadv]<br>Augment: [a coordinator and implementors][augint] |
| 6. Path fixed in code | Anthropic: [steps in a chain, with program checks between them][anbuild]<br>Stripe: [blueprints of code steps and agent steps][st2]<br>StrongDM: [a graph file sets the path][atspec]<br>Gas City: [formulas][gcform]<br>Mastra Factory: [fixed stages, and you set which need a person][mfwhat] |
| 7. Several tries, keep the best | Anthropic: [runs the same task several times and votes][anbuild]<br>Co-Scientist: [a tournament of hypotheses][cosci]<br>AI Scientist-v2: [tree search over experiments][aisci2] |

## Run agents

| Pattern | Sources |
|---|---|
| 8. Queue that survives a crash | Symphony: [restarts agents and respects blocked issues][sypost]<br>Gas City: [a task store, and a new agent takes over][gcfaq]<br>OpenHands: [issue dependencies, and resumes after a planned restart][ohfac]<br>StrongDM: [goes on from the last finished step][atspec] |
| 9. New agent for each task | Anthropic: [a progress file links the sessions][anlong]<br>Factory: [each worker starts with a fresh context][faarch]<br>Cursor: [each cycle starts fresh][cu1] |
| 10. Many agents in one project | Cursor: [hundreds of agents in a test][cu1]<br>Gas Town: [20 to 30 agents][gtread]<br>OpenHands: [6 at once in the example][ohfac]<br>Stripe: [many runs side by side][st1]<br>Claude Code: [16 by default in a workflow][ccflow]<br>Anthropic: [16 agents wrote a compiler][ancc]<br>Symphony: [10 by default][syspec] |
| 11. Choice of models | Gas City: [a program and model for each agent][gcagent]<br>Warp: [a model and program for each worker][wconf]<br>OpenHands: [many vendors, and profiles for agents][ohprof]<br>StrongDM: [a list of models by kind of work][sdweather]<br>Cursor: [planner and worker models differ][cu1]<br>Factory: [a model for each role][faref]<br>EvoScientist: [several vendors][esread]<br>Mastra Factory: [a choice of vendors and default models][mfwhat] |
| 12. Teams that plug in | Gas City: [packs][gcpacks]<br>Warp: [a factory definition as files][wblue]<br>Stripe: [teams write their own blueprints][st2]<br>StrongDM: [a graph file for each flow][atspec]<br>BCG: [assembly lines for kinds of delivery][bcg] |
| 13. Library of teams | Gas City: [a registry of packs][gcpacks]<br>Warp: [shared components, also in its open format for factories][ofs]<br>OpenHands: [plugins][ohplug]<br>Cursor: [plugins][cuplug]<br>Claude Code: [plugins][ccplug]<br>EvoScientist: [skills][esskill]<br>Tessl: [a registry of skills and plugins][tessl] |
| 14. Time limit for a run | GitHub: [a timeout for each job][ghcost]<br>Symphony: [one hour for each turn by default][syspec]<br>OpenHands: [a timeout for each automation][ohauto]<br>StrongDM: [optional, by specification][atspec] |
| 15. Project knowledge for agents | OpenAI: [a short AGENTS.md as a map to a folder of documents][oaharn]<br>Stripe: [rule files for parts of the code][st2]<br>Factory: [workers follow AGENTS.md][faref]<br>Devin: [reads AGENTS.md before it starts][dvag]<br>Pulumi: [an AGENTS.md for each repository as the first step][pulumi] |

## Isolate

| Pattern | Sources |
|---|---|
| 16. Own copy of the files | Symphony: [a folder for each issue][syspec]<br>OpenHands: [a container for each run][ohfac]<br>Stripe: [a machine for each run][st2]<br>Cursor: [a machine for each agent][cucap]<br>OpenAI: [the product runs once for each worktree][oaharn]<br>Gas City: [worktrees][gpimpl]<br>Mastra Factory: [a sandbox for each session][mfwhat] |
| 17. Agent in a closed box | Stripe: [separate machines without production access][st2]<br>Warp: [hosted sandbox or your own runner][wsec]<br>Devin: [an isolated machine for each session][dvadv]<br>GitHub: [containers behind a firewall][gharch]<br>Cursor: [cloud machines][cucloud]<br>OpenHands: [optional, with Docker][ohdock] |
| 18. Few rights, always checked | GitHub: [agents read, and separate jobs write][gharch]<br>Warp: [hooks can refuse a call, with Warp's own agent only][whook]<br>Cursor: [hooks][cuhook]<br>OpenHands: [hooks][ohhook]<br>Claude Code: [hooks and permission rules][cchook] |
| 19. Secrets and network closed | GitHub: [a firewall and separate write rights][gharch]<br>Stripe: [no production access and no open network][st2]<br>Cursor: [network rules, optional][cunet]<br>Warp: [limits for credentials and network][wsec]<br>Pulumi: [short-lived credentials][pulumi]<br>OpenHands: [secrets are masked][ohsecret] |
| 20. Prepared work environments | Stripe: [machines warmed up in advance][st2]<br>Devin: [sessions start from a saved image][dvbp]<br>Warp: [a shared image and setup commands][wenv]<br>Mastra Factory: [a setup command before the agent starts][mfsand] |
| 21. Outside text is screened | GitHub: [filters content by how far its author is trusted][ghinteg]<br>Claude Code: [a check of tool results, in auto mode][ccauto] |

## Check

| Pattern | Sources |
|---|---|
| 22. Programs decide first | Stripe: [linters and tests as fixed steps][st2]<br>OpenAI: [own linters enforce the structure][oaharn]<br>OpenHands: [merges only with green checks][ohfac]<br>Gas City: [checks in formulas][gcform]<br>Anthropic: [tests keep the agents on track][ancc] |
| 23. Checks before the work | Factory: [a validation contract first, then tests before code][faarch]<br>Anthropic: [builder and evaluator agree on a contract][anharn] |
| 24. Tests hidden from the builder | StrongDM: [scenarios kept outside the code][sdstory]<br>Pulumi: [the generator never sees them][pulumi]<br>BCG: [scenarios outside the reach of the agents][bcg] |
| 25. Separate reviewer | Anthropic: [an evaluator beside the generator][anharn]<br>OpenHands: [a reviewer that cannot push][ohfac]<br>Factory: [validators with a fresh context][faarch]<br>OpenAI: [agents review each other][oaharn]<br>Devin: [reviews pull requests][dvrev]<br>Gas City: [review steps][gcfaq] |
| 26. Findings are checked too | Claude Code: [checks each finding against the code][ccrev]<br>Factory: [checks its candidate findings before it posts them][facr]<br>Cursor: [a second model in the first version of its reviewer, later replaced][cubugb] |
| 27. Reviewers are tested | The AI Scientist: [validates its automated reviewer][aisci]<br>Anthropic: [tunes the evaluator against a person's judgement][anharn]<br>Dash0: [compares its decisions with those of reviewers][damerge] |
| 28. Repairs with a limit | Stripe: [at most two CI runs][st1]<br>Pulumi: [the retries are capped][pulumi]<br>OpenHands: [a goal with a limit on turns][ohgoal]<br>Gas City: [a limit on attempts][gcform]<br>GitHub: [limits on turns and time][ghcost]<br>Symphony: [a limit on turns][syspec] |
| 29. Product used like a user | OpenAI: [drives the product and records video][oaharn]<br>Anthropic: [the evaluator clicks through the product][anharn]<br>Factory: [validators use a browser][faarch]<br>Cursor: [agents use the product][cucap]<br>OpenHands: [a guide for testing changes][ohqa] |
| 30. Copies of outside services | StrongDM: [copies of Okta, Jira, Slack and others][sddtu]<br>Pulumi: [advises to copy slow cloud interfaces][pulumi] |
| 31. Claims linked to proof | Kosmos: [each statement cites code or literature][kosmos]<br>Anthropic: [an agent adds the citations][anmulti]<br>data-to-paper: [numbers lead back to code][d2p]<br>BCG: [each action leads back to a specification][bcg] |

## Ask a human

| Pattern | Sources |
|---|---|
| 32. Approval at set points | Warp: [a gate for the plan][wgate]<br>Cursor: [proposes a plan and waits][cu3]<br>Factory: [you approve the plan][famiss]<br>Augment: [you approve the specification][augint]<br>Stripe: [people review each pull request][st1]<br>BCG: [a named person at each gate][bcg]<br>Mastra Factory: [you set at which stage a person steps in][mfwhat] |
| 33. Help when stuck | Factory: [stops and gives control back][faarch]<br>Gas Town: [escalation to a person][gtesc]<br>OpenAI: [asks a person only for judgement][oaharn] |
| 34. Risk decides who looks | Dash0: [a score for each pull request][damerge]<br>Cursor: [approves changes with low risk][cuappr]<br>OpenHands: [asks above a risk level][ohsec]<br>Gas Town: [routes by severity][gtesc] |
| 35. Talk to a running agent | Devin: [messages to running sessions][dvadv]<br>Warp: [follow-up messages to a run][wfact]<br>freephdlabor: [people can step in without blocking][freephd]<br>Gas Town: [you attach to an agent][gtread]<br>StrongDM: [new messages between two steps, by specification][atloop]<br>Cursor: [you talk directly to an agent of a project][cuproj] |
| 36. Reach you where you are | Warp: [the thread or issue where work began][wfact]<br>Cursor: [Slack][cuauto]<br>Gas Town: [mail, text message and Slack][gtesc]<br>EvoScientist: [chat programs][esagents]<br>Mastra Factory: [you talk to agents in Slack][mfwhat] |

## Merge and release

| Pattern | Sources |
|---|---|
| 37. Pull request and your CI | Stripe: [ends with a pull request][st1]<br>Symphony: [watches CI until the merge][sypost]<br>OpenHands: [pull request, review and merge][ohfac]<br>Warp: [returns a pull request][wfact]<br>Devin: [pull requests][dvrev]<br>GitHub: [pull requests as a safe output][gharch]<br>Mastra Factory: [writes pull requests to GitHub or GitLab][mfwhat] |
| 38. One place that merges | Gas Town: [a merge queue that takes changes in batches][gtread]<br>OpenHands: [a program merges only the accepted version][ohfac] |
| 39. Merge without a human | StrongDM: [no person reviews code][sdstory]<br>OpenHands: [merges when the checks pass][ohfac]<br>Dash0: [merges above a score, if switched on][damerge]<br>OpenAI: [review by people is optional][oaharn] |
| 40. Return to a good state | Cursor: [restore points in a session][cuover]<br>Claude Code: [restore points in a session][ccckpt]<br>Anthropic: [agents go back with Git][anlong] |
| 41. Release in small steps | LaunchDarkly: [rolls back when a metric gets worse][ldgr]<br>BCG: [small first releases and quick return][bcg] |
| 42. Signals from production | Osmani: [production signals feed the queue][osmani]<br>BCG: [an alert can lead to a repair][bcg]<br>Devin: [investigates and fixes alerts][dvonc]<br>StackGen: [agents for incidents][stackgen] |

## Watch and pay

| Pattern | Sources |
|---|---|
| 43. Record and live view | Gas City: [events and a dashboard][gcdash]<br>Warp: [a factory dashboard][wdash]<br>Stripe: [a web page for each run][st1]<br>OpenHands: [traces][ohotel]<br>Anthropic: [traces of each agent][anmulti]<br>Symphony: [logs and an optional page][syspec] |
| 44. Cost of each result | Warp: [spend by model, and cost for each merged change][wdash]<br>Dash0: [spend by model, team and repository][dacost]<br>OpenHands: [cost of each run][ohauto]<br>GitHub: [cost in the logs][ghcost]<br>Claude Code: [an estimate for each run][cchead] |
| 45. Limit on money | GitHub: [a cap for each run][ghcost]<br>Devin: [limits for each child session][dvadv]<br>Warp: [a budget for the whole team][wbud]<br>Cursor: [a monthly limit][cuprice]<br>Claude Code: [a limit as an option][cccli] |

## Learn and scale

| Pattern | Sources |
|---|---|
| 46. Memory across projects | EvoScientist: [memories for ideas and experiments][espaper]<br>Devin: [memory across sessions, for one user][dvmem]<br>OpenHands: [optional memory][ohmem]<br>GitHub: [memory in the repository][ghmem]<br>Gas City: [lessons from each build, in a pack][gpcomp]<br>Mastra Factory: [memory across the items on the board][mfcap] |
| 47. Factory improves itself | Warp: [repeated failures become pull requests][wself]<br>EvoScientist: [an agent changes the strategies][espaper]<br>Gas City: [learning step, in a pack][gpcomp]<br>BCG: [signals from production change the rules of the factory][bcg]<br>Cursor: [review rules learned from feedback][cubug] |
| 48. Regular clean-up | OpenAI: [agents for clean-up and old documents][oaharn]<br>GitHub: [example workflows for refactoring][ghref]<br>Osmani: [a nightly job that fixes one bad habit][osmani] |
| 49. Compare with a simpler setup | Anthropic: [the full process against one agent][anharn]<br>Warp: [benchmarks on fixed tasks][wbench]<br>GitHub: [experiments with variants][ghexp] |
| 50. Many machines | Stripe: [a fleet of machines][st2]<br>Cursor: [cloud agents][cucloud]<br>Warp: [hosted or on your own machines][whost]<br>OpenHands: [cloud][ohread]<br>Gas City: [agents on other machines][gcagent]<br>StrongDM: [optional, by specification][atloop] |
| 51. Many people, with rights | Warp: [user, editor and admin][wsec]<br>Cursor: [projects shared in a team][cuproj]<br>Devin: [admins and members][dvout] |

## Eight systems, feature by feature

This is the older, more detailed comparison. Each answer links to its source.

- **yes, partly, no** is what the source says. "Optional" means that it exists and you switch it on.
- **Nothing found** means that we did not find it in the pages we read. It is never a "no". These lists can be wrong: a spot check found three misses, which are repaired. We did not search again for the others.
- That Stripe uses Claude Code is written by Stripe. All other cells link to the maker of the system.

### Gas City

A cell says "Gas Town" if it is about the older system.

<details>
<summary>38 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Splits a goal into tasks | [yes][gchow] |
| Where tasks wait | [task store][gchow] |
| Tasks wait for other tasks | [yes][gchow] |
| Several agents at once in one project | [yes][gchow] |
| Code sets the order of steps | [yes][gchow] |
| Starts work on a schedule or event | [yes][gchow] |
| Comes ready for | [software][gcread] |
| Core has no built-in roles | [yes][gchow] |
| Define your own team or flow | [yes, TOML][gcfaq] |
| Install a team as a package | [yes, registry][gcpacks] |
| Own copy of the files per task | [yes, worktree][gpimpl] |
| Agent runs in a sandbox | [optional, by agent program][gcagent] |
| Secrets kept from the agent | [partly][gctrust] |
| A program must pass before work goes on | [yes][gcform] |
| Another agent reviews | [yes][gcfaq] |
| The findings are judged too | [partly: merged][gpgstack] |
| Looks at the running product | [yes, in a pack][gpgstack] |
| When a person is asked | [you choose][gpread] |
| Questions have an importance level | [yes, Gas Town][gtesc] |
| AI answers the smaller ones | [yes, Gas Town][gtread] |
| Where the state is kept | [Dolt database][gcread] |
| After a crash | [new agent takes it][gcfaq] |
| Web page | [yes, local][gcdash] |
| Record of what each agent did | [yes, events][gchow] |
| Cost of each run | [yes, estimate][gccli] |
| Comes to you with news | [mail, SMS, Gas Town][gtesc] |
| Limit on rounds | [yes][gcform] |
| Limit on time | [partly: checks][gcform2] |
| Learns from mistakes | [yes, in a pack][gpcomp] |
| Runs on several machines | [yes][gcagent] |
| Agents at once, as stated | [20 to 30, Gas Town][gtread] |
| Models from several vendors | [yes][gcfaq] |
| Another model for each role | [yes][gcagent] |
| Works from an issue tracker | [yes][gpgit] |
| Opens pull requests | [yes][gcread] |
| Waits for your CI | [optional][gcform2] |
| Chat such as Slack | [yes, in a pack][gpslack] |
| Licence | [MIT][gclic] |

</details>

**Nothing found:** a program checks each tool call, list of files each task may write, network closed, tests written first, then locked, acceptance tests hidden from the builder, a second agent repeats the calculation, overrule a recorded AI answer later, approval signed with a key, go back to an earlier state, limit on money, can be rented as a service, used for real work, published result.

### Symphony

<details>
<summary>36 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Splits a goal into tasks | [if you ask][sypost] |
| Where tasks wait | [issue tracker][syspec] |
| Tasks wait for other tasks | [yes][sypost] |
| Several agents at once in one project | [yes][syspec] |
| Code sets the order of steps | [no, agent][sypost] |
| Starts work on a schedule or event | [yes][syspec] |
| Comes ready for | [software][syread] |
| Core has no built-in roles | [yes][syspec] |
| Define your own team or flow | [partly, one file][syspec] |
| Own copy of the files per task | [yes, folder][syspec] |
| Agent runs in a sandbox | [up to you][syspec] |
| A program checks each tool call | [up to you][syspec] |
| List of files each task may write | [partly: its folder][syspec] |
| Secrets kept from the agent | [partly: tracker login][syspec] |
| A program must pass before work goes on | [up to you][sywork] |
| Another agent reviews | [partly: own review][sywork] |
| Looks at the running product | [yes, video][sypost] |
| When a person is asked | [reviews results][sypost] |
| Where the state is kept | [tracker and files][syspec] |
| After a crash | [reads tracker again][syspec] |
| Web page | [optional][syspec] |
| Record of what each agent did | [yes, logs][syspec] |
| Cost of each run | [tokens only][syspec] |
| Comes to you with news | [in the tracker][sywork] |
| Limit on rounds | [yes][syspec] |
| Limit on time | [yes][syspec] |
| Learns from mistakes | [by people][sypost] |
| Runs on several machines | [optional][syspec] |
| Agents at once, as stated | [10, default][syspec] |
| Models from several vendors | [no, Codex][syspec] |
| Works from an issue tracker | [yes, five][syelix] |
| Opens pull requests | [yes, by its agents][sypost] |
| Waits for your CI | [yes][sypost] |
| Used for real work | [some OpenAI teams][sypost] |
| Published result | [500% more merged pull requests in some teams, first three weeks][sypost] |
| Licence | [Apache 2.0][syread] |

</details>

**Nothing found:** install a team as a package, network closed, tests written first, then locked, acceptance tests hidden from the builder, the findings are judged too, a second agent repeats the calculation, questions have an importance level, AI answers the smaller ones, overrule a recorded AI answer later, approval signed with a key, go back to an earlier state, limit on money, can be rented as a service, another model for each role, chat such as Slack.

### StrongDM
| Chat such as Slack | [possible, by specification][atspec] |

Most answers are about the public specification, which has a gate for a human. In its own factory, [nobody reviews code][sdstory].

<details>
<summary>25 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Tasks wait for other tasks | [yes][atspec] |
| Several agents at once in one project | [yes][atspec] |
| Code sets the order of steps | [yes][atspec] |
| Comes ready for | [software][sdstory] |
| Core has no built-in roles | [yes][atspec] |
| Define your own team or flow | [yes, graph file][atspec] |
| Agent runs in a sandbox | [optional][atloop] |
| A program checks each tool call | [optional][atspec] |
| Secrets kept from the agent | [yes][atloop] |
| A program must pass before work goes on | [yes][atspec] |
| Acceptance tests hidden from the builder | [yes, often][sdstory] |
| Another agent reviews | [yes, AI judges][sdstory] |
| When a person is asked | [where you place a gate][atspec] |
| Where the state is kept | [files][atspec] |
| After a crash | [from last step][atspec] |
| Web page | [optional][atspec] |
| Record of what each agent did | [yes][atspec] |
| Limit on rounds | [optional][atspec] |
| Limit on time | [optional][atspec] |
| Runs on several machines | [optional][atloop] |
| Models from several vendors | [yes][sdweather] |
| Another model for each role | [yes][sdweather] |
| Used for real work | [by its makers][sdstory] |
| Licence | [Apache 2.0, spec only][atlic] |

</details>

**Nothing found:** splits a goal into tasks, where tasks wait, starts work on a schedule or event, install a team as a package, own copy of the files per task, list of files each task may write, network closed, tests written first, then locked, the findings are judged too, a second agent repeats the calculation, looks at the running product, questions have an importance level, AI answers the smaller ones, overrule a recorded AI answer later, approval signed with a key, go back to an earlier state, cost of each run, comes to you with news, limit on money, learns from mistakes, can be rented as a service, agents at once, as stated, works from an issue tracker, opens pull requests, waits for your CI, published result.

### Stripe

<details>
<summary>25 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Several agents at once in one project | [yes][st1] |
| Code sets the order of steps | [yes][st2] |
| Starts work on a schedule or event | [partly][st1] |
| Comes ready for | [software][st1] |
| Define your own team or flow | [yes, code][st2] |
| Own copy of the files per task | [yes, machine][st2] |
| Agent runs in a sandbox | [yes][st2] |
| A program checks each tool call | [partly: outside tools][st2] |
| Secrets kept from the agent | [partly: no production access][st2] |
| Network closed | [yes][st2] |
| A program must pass before work goes on | [yes][st2] |
| When a person is asked | [each pull request][st1] |
| Web page | [yes][st1] |
| Record of what each agent did | [yes][st1] |
| Limit on rounds | [yes, 2 CI runs][st1] |
| Runs on several machines | [yes][st2] |
| Can be rented as a service | [no, internal][st1] |
| Agents at once, as stated | [about 6 per person][st2] |
| Works from an issue tracker | [yes, internal][st1] |
| Opens pull requests | [yes][st1] |
| Waits for your CI | [yes][st1] |
| Chat such as Slack | [yes][st1] |
| Used for real work | [yes, Stripe][st1] |
| Published result | [1,300 merges a week][st2] |
| Licence | [internal][st1] |

</details>

**Nothing found:** splits a goal into tasks, where tasks wait, tasks wait for other tasks, core has no built-in roles, install a team as a package, list of files each task may write, tests written first, then locked, acceptance tests hidden from the builder, another agent reviews, the findings are judged too, a second agent repeats the calculation, looks at the running product, questions have an importance level, AI answers the smaller ones, overrule a recorded AI answer later, approval signed with a key, where the state is kept, after a crash, go back to an earlier state, cost of each run, comes to you with news, limit on time, limit on money, learns from mistakes, models from several vendors, another model for each role.

### Cursor
| Where the state is kept | [a store for each project][cuproj] |
| The findings are judged too | [yes, in the first version of Bugbot][cubugb] |

<details>
<summary>39 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Splits a goal into tasks | [yes][cuproj] |
| Where tasks wait | [task board][cuproj] |
| Several agents at once in one project | [yes][cuproj] |
| Code sets the order of steps | [no, agent][cuproj] |
| Starts work on a schedule or event | [yes][cuauto] |
| Comes ready for | [software][cuproj] |
| Define your own team or flow | [partly, agent files][cusub] |
| Install a team as a package | [yes, plugins][cuplug] |
| Own copy of the files per task | [yes, machine][cucap] |
| Agent runs in a sandbox | [yes][cucloud] |
| A program checks each tool call | [optional][cuhook] |
| Secrets kept from the agent | [optional][cunet] |
| Network closed | [optional][cunet] |
| A program must pass before work goes on | [optional][cucap] |
| Another agent reviews | [yes][cu3] |
| Looks at the running product | [yes][cucap] |
| When a person is asked | [plan, then result][cu3] |
| Questions have an importance level | [partly: change risk][cuappr] |
| AI answers the smaller ones | [yes, low risk][cuappr] |
| Go back to an earlier state | [yes][cuover] |
| Web page | [yes][cucloud] |
| Record of what each agent did | [yes][cucap] |
| Comes to you with news | [Slack][cuauto] |
| Limit on money | [yes, monthly][cuprice] |
| Learns from mistakes | [yes][cubug] |
| Runs on several machines | [yes][cucloud] |
| Can be rented as a service | [yes][cucloud] |
| Agents at once, as stated | [hundreds, a test][cu1] |
| Models from several vendors | [yes][cuprice] |
| Another model for each role | [yes][cu1] |
| Works from an issue tracker | [yes][cucloud] |
| Opens pull requests | [yes][cucloud] |
| Waits for your CI | [yes][cucap] |
| Chat such as Slack | [yes][cucloud] |
| Used for real work | [yes][cu3] |
| Published result | [merge rate as others][cu3] |
| Licence | [paid product][cuprice] |

</details>

**Nothing found:** tasks wait for other tasks, core has no built-in roles, list of files each task may write, tests written first, then locked, acceptance tests hidden from the builder, a second agent repeats the calculation, overrule a recorded AI answer later, approval signed with a key, after a crash, cost of each run, limit on rounds, limit on time.

### OpenHands

<details>
<summary>42 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Splits a goal into tasks | [yes][ohread] |
| Where tasks wait | [GitHub labels][ohfac] |
| Tasks wait for other tasks | [yes][ohfac] |
| Several agents at once in one project | [yes][ohfac] |
| Code sets the order of steps | [partly][ohfac] |
| Starts work on a schedule or event | [yes][ohread] |
| Comes ready for | [software][ohfac] |
| Define your own team or flow | [partly, agent files][ohfile] |
| Install a team as a package | [yes, plugins][ohplug] |
| Own copy of the files per task | [yes, container][ohfac] |
| Agent runs in a sandbox | [optional, Docker][ohdock] |
| A program checks each tool call | [optional][ohhook] |
| Secrets kept from the agent | [partly][ohsecret] |
| Network closed | [optional, Enterprise][ohnet] |
| A program must pass before work goes on | [yes][ohfac] |
| Another agent reviews | [yes][ohfac] |
| Looks at the running product | [yes][ohqa] |
| When a person is asked | [optional][ohsec] |
| Questions have an importance level | [partly: action risk][ohsec] |
| AI answers the smaller ones | [yes, low risk][ohsec] |
| Where the state is kept | [files][ohdock] |
| After a crash | [after planned restart][ohfac] |
| Go back to an earlier state | [partly: chat][ohconv] |
| Web page | [yes][ohread] |
| Record of what each agent did | [yes][ohotel] |
| Cost of each run | [yes][ohauto] |
| Comes to you with news | [Slack][ohread] |
| Limit on rounds | [yes][ohgoal] |
| Limit on time | [yes][ohauto] |
| Limit on money | [optional][ohmetric] |
| Learns from mistakes | [optional][ohmem] |
| Runs on several machines | [yes][ohread] |
| Can be rented as a service | [yes][ohread] |
| Agents at once, as stated | [6, example][ohfac] |
| Models from several vendors | [yes][ohllm] |
| Another model for each role | [yes][ohprof] |
| Works from an issue tracker | [yes][ohint] |
| Opens pull requests | [yes][ohfac] |
| Waits for your CI | [yes][ohfac] |
| Chat such as Slack | [yes][ohint] |
| Published result | [6 merges, example][ohfac] |
| Licence | [MIT][ohlic] |

</details>

**Nothing found:** core has no built-in roles, list of files each task may write, tests written first, then locked, acceptance tests hidden from the builder, the findings are judged too, a second agent repeats the calculation, overrule a recorded AI answer later, approval signed with a key, used for real work.

### EvoScientist

<details>
<summary>33 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Splits a goal into tasks | [yes][esplan] |
| Where tasks wait | [plan file][esprompt] |
| Tasks wait for other tasks | [agent decides][esprompt] |
| Several agents at once in one project | [yes][esprompt] |
| Code sets the order of steps | [no, agent][esprompt] |
| Starts work on a schedule or event | [yes][esread] |
| Comes ready for | [research][esread] |
| Core has no built-in roles | [no][esread] |
| Define your own team or flow | [partly, skill files][esexpert] |
| Install a team as a package | [yes, skills][esskill] |
| Own copy of the files per task | [optional, per session][esread] |
| Agent runs in a sandbox | [optional, shell only][essand] |
| A program checks each tool call | [partly: shell][essec] |
| List of files each task may write | [partly: its folder][essec] |
| Network closed | [no][essand] |
| Another agent reviews | [optional][esgoal] |
| When a person is asked | [before shell commands][esread] |
| Where the state is kept | [SQLite file][essess] |
| After a crash | [you resume it][esrub] |
| Web page | [yes, local][esread] |
| Record of what each agent did | [yes, events][esjson] |
| Cost of each run | [tokens only][esjson] |
| Comes to you with news | [yes, in chat][esagents] |
| Limit on rounds | [yes, 3 gradings][esrub] |
| Limit on time | [partly: each command][esset] |
| Learns from mistakes | [yes][esread] |
| Runs on several machines | [no, local tool][essec] |
| Models from several vendors | [yes][esread] |
| Another model for each role | [partly: helper tasks][esset] |
| Chat such as Slack | [yes][esread] |
| Used for real work | [6 accepted papers][esread] |
| Published result | [own test against 7 systems][espaper] |
| Licence | [Apache 2.0][eslic] |

</details>

**Nothing found:** secrets kept from the agent, a program must pass before work goes on, tests written first, then locked, acceptance tests hidden from the builder, the findings are judged too, a second agent repeats the calculation, looks at the running product, questions have an importance level, AI answers the smaller ones, overrule a recorded AI answer later, approval signed with a key, go back to an earlier state, limit on money, can be rented as a service, agents at once, as stated, works from an issue tracker, opens pull requests, waits for your CI.

### Claude Code

<details>
<summary>43 of 51 features are described</summary>

| Feature | What the source says |
|---|---|
| Splits a goal into tasks | [yes, experimental, off by default][ccteam] |
| Where tasks wait | [task list, experimental, off by default][ccteam] |
| Tasks wait for other tasks | [yes, experimental, off by default][ccteam] |
| Several agents at once in one project | [yes][ccflow] |
| Code sets the order of steps | [optional][ccflow] |
| Starts work on a schedule or event | [yes, in cloud][ccrout] |
| Comes ready for | [software, web research][ccflow] |
| Define your own team or flow | [yes, scripts][ccflow] |
| Install a team as a package | [yes, plugins][ccplug] |
| Own copy of the files per task | [optional, worktree][cctree] |
| Agent runs in a sandbox | [optional, shell only][ccbox] |
| A program checks each tool call | [optional][cchook] |
| List of files each task may write | [optional, by rule][ccperm] |
| Secrets kept from the agent | [partly][ccboxset] |
| Network closed | [asks, in sandbox][ccbox] |
| A program must pass before work goes on | [optional][ccgoal] |
| Another agent reviews | [optional][ccbest] |
| The findings are judged too | [yes, paid][ccrev] |
| A second agent repeats the calculation | [partly: sources][ccflow] |
| Looks at the running product | [optional][ccbest] |
| When a person is asked | [before actions][ccmode] |
| AI answers the smaller ones | [yes, tool calls][ccmode] |
| Where the state is kept | [files][ccsess] |
| After a crash | [you resume it][ccsess] |
| Go back to an earlier state | [yes][ccckpt] |
| Web page | [in the terminal][ccview] |
| Record of what each agent did | [yes][ccotel] |
| Cost of each run | [yes, estimate][cchead] |
| Comes to you with news | [terminal signal][ccview] |
| Limit on rounds | [optional][cccli] |
| Limit on money | [optional][cccli] |
| Learns from mistakes | [yes, notes][ccmem] |
| Runs on several machines | [in the cloud][ccweb] |
| Can be rented as a service | [yes][ccweb] |
| Agents at once, as stated | [16, default][ccflow] |
| Models from several vendors | [no, Claude][ccmodel] |
| Another model for each role | [yes, Claude only][ccsub] |
| Works from an issue tracker | [partly][ccrout] |
| Opens pull requests | [yes][ccweb] |
| Waits for your CI | [yes, in cloud][ccweb] |
| Chat such as Slack | [as Claude Tag, Team and Enterprise plans][cctag] |
| Used for real work | [yes, Stripe too][st2] |
| Licence | [not open source][cclic] |

</details>

**Nothing found:** core has no built-in roles, tests written first, then locked, acceptance tests hidden from the builder, questions have an importance level, overrule a recorded AI answer later, approval signed with a key, limit on time, published result.

## Related work on research

None of these ideas of the research team is new. We found no single system that has all four, but our search was short.

| Part | In Vegapunk | Done before by |
|---|---|---|
| A second calculation | Another agent writes its own analysis from the plan, without the results of the first one, and the runner compares the numbers ([`critic_rederive`](../factory/packs/research/pack.py), [`compare`](../factory/core/analysis.py)) | [Double programming](https://www.clinicalleader.com/doc/is-double-programming-really-required-for-validation-0001) in clinical trials |
| Numbers that can be traced | Every result in a report comes from a registered analysis run. A result typed in digits fails the build ([`report.py`](../factory/core/report.py)) | [data-to-paper](https://github.com/Technion-Kishony-lab/data-to-paper), where a number links to the code line that made it |
| Signed plans | In a confirmatory study, held-back data opens only after the owner signs the plan with a key ([`owner.py`](../factory/core/owner.py)) | Preregistration, and for AI agents [Science Superpowers](https://arxiv.org/abs/2612.15554) (its own test found better traceability, but no measurable drop in false findings), [CONFIRM](https://arxiv.org/abs/2611.01449) and [Blinding the AI Co-Scientist](https://neurips.cc/virtual/2026/166242). StrongDM also holds tests back |
| A test for the reviewers | Texts with planted faults, and clean copies, can measure hits and false alarms ([`scored.py`](../tests/seeded/scored.py)) | [Auditing AI peer reviewers](https://arxiv.org/abs/2611.17052), with 357 errors and twelve systems |

A [study of AI judges](https://arxiv.org/abs/2605.29800) is a reason to be careful with reviewers that share a model: on language inference tasks, nine models gave about as much information as two independent votes.

## Read, but not counted

- **Pattern guides:** [Augment][augpat], [Microsoft](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns), [Google Cloud](https://docs.cloud.google.com/architecture/choose-design-pattern-agentic-ai-system), [Awesome Agentic Patterns](https://github.com/nibzard/awesome-agentic-patterns). They helped us to find patterns. They describe how agents talk to each other more than how a factory works.
- **Levels of autonomy:** [Dan Shapiro](https://www.danshapiro.com/blog/2026/01/the-five-levels-from-spicy-autocomplete-to-the-software-factory/) and [Dash0][dalev]. They grade how much a person still looks at, which is not a pattern.
- **Other coding agents:** [GitHub Copilot][x7], [Codex][x8], [Jules][x9]. We did not check them pattern by pattern.
- **[Agent Laboratory][x4]:** a research system with three given phases.
- **LangGraph and CrewAI:** libraries to build a factory with, not factories.
- **Added late:** [Mastra Factory][mfwhat], [Tessl][tessl] and [Workstreams][fawork] of Factory stand where a page we read describes the pattern. We did not check them against all patterns. Of the [Open Factory Spec][ofs] by Warp we read the start page, not the specification.
- **MetaGPT:** its last release is from April 2024.

[aisci]: https://arxiv.org/abs/2408.06292
[aisci2]: https://arxiv.org/abs/2504.08066
[anbuild]: https://www.anthropic.com/research/building-effective-agents
[ancc]: https://www.anthropic.com/research/building-c-compiler
[anharn]: https://www.anthropic.com/research/harness-design-long-running-apps
[anlong]: https://www.anthropic.com/research/effective-harnesses-for-long-running-agents
[anmulti]: https://www.anthropic.com/research/multi-agent-research-system
[atlic]: https://github.com/strongdm/attractor/blob/fb57a55ed97372a27ac90102f436947e29f48426/LICENSE
[atloop]: https://github.com/strongdm/attractor/blob/fb57a55ed97372a27ac90102f436947e29f48426/coding-agent-loop-spec.md
[atspec]: https://github.com/strongdm/attractor/blob/fb57a55ed97372a27ac90102f436947e29f48426/attractor-spec.md
[augint]: https://www.augmentcode.com/blog/intent-a-workspace-for-agent-orchestration
[augpat]: https://www.augmentcode.com/guides/agentic-design-patterns
[augsale]: https://sdtimes.com/software-factory/harness-acquires-augment-code-assets-to-advanced-autonomous-sdlc/
[bcg]: https://www.bcgplatinion.com/insights/the-agentic-software-factory
[ccauto]: https://code.claude.com/docs/en/permission-modes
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
[cctag]: https://claude.com/docs/claude-tag/overview
[ccteam]: https://code.claude.com/docs/en/agent-teams
[cctree]: https://code.claude.com/docs/en/worktrees
[ccview]: https://code.claude.com/docs/en/agent-view
[ccweb]: https://code.claude.com/docs/en/claude-code-on-the-web
[cosci]: https://arxiv.org/abs/2502.18864
[cu1]: https://cursor.com/blog/scaling-agents
[cu3]: https://cursor.com/blog/long-running-agents
[cuappr]: https://docs.grok.com/build/agents-window/approval-agents
[cuauto]: https://docs.grok.com/build/agents-window/cloud-agent/automations
[cubug]: https://docs.grok.com/build/agents-window/bugbot
[cubugb]: https://cursor.com/blog/building-bugbot
[cucap]: https://docs.grok.com/build/agents-window/cloud-agent/capabilities
[cucloud]: https://docs.grok.com/build/agents-window/cloud-agent
[cuhook]: https://docs.grok.com/build/agents-window/hooks
[cunet]: https://docs.grok.com/build/agents-window/cloud-agent/security-network
[cuover]: https://docs.grok.com/build/agents-window/agent/overview
[cuplug]: https://docs.grok.com/build/agents-window/plugins
[cuprice]: https://docs.grok.com/build/agents-window/models-and-pricing
[cuproj]: https://docs.grok.com/build/agents-window/agent/projects
[cusub]: https://docs.grok.com/build/agents-window/subagents
[d2p]: https://github.com/Technion-Kishony-lab/data-to-paper
[dacost]: https://www.dash0.com/docs/dash0/ai-sdlc/insights/track-cost
[dalev]: https://www.dash0.com/knowledge/the-six-levels-of-agentic-software-engineering
[damerge]: https://www.dash0.com/docs/dash0/ai-sdlc/automerge
[dash]: https://www.dash0.com/docs/dash0/ai-sdlc/overview
[dashname]: https://www.dash0.com/blog/beyond-observability
[dvadv]: https://docs.devin.ai/work-with-devin/advanced-capabilities
[dvag]: https://docs.devin.ai/onboard-devin/agents-md
[dvauto]: https://docs.devin.ai/product-guides/automations
[dvbp]: https://docs.devin.ai/onboard-devin/environment/blueprints
[dvmem]: https://docs.devin.ai/product-guides/memory
[dvonc]: https://docs.devin.ai/product-guides/devin-oncall
[dvout]: https://docs.devin.ai/cloud/outposts/overview
[dvrev]: https://docs.devin.ai/work-with-devin/devin-review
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
[faarch]: https://factory.com/news/missions-architecture
[facr]: https://docs.factory.com/automations/code-review-ci
[famiss]: https://docs.factory.com/missions/overview
[faref]: https://docs.factory.com/missions/reference
[fawork]: https://docs.factory.com/workstreams/overview
[freephd]: https://arxiv.org/abs/2510.15624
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
[ghabout]: https://blog.github.com/ai-and-ml/automate-repository-tasks-with-github-agentic-workflows/
[gharch]: https://github.github.com/gh-aw/introduction/architecture/
[ghcost]: https://github.github.com/gh-aw/reference/cost-management/
[ghexp]: https://github.github.com/gh-aw/reference/experiments/
[ghinteg]: https://github.github.com/gh-aw/reference/integrity/
[ghmem]: https://github.github.com/gh-aw/reference/repo-memory/
[ghref]: https://github.github.com/gh-aw/blog/2026-01-13-meet-the-workflows-continuous-refactoring/
[ghtri]: https://github.github.com/gh-aw/blog/2026-01-13-meet-the-workflows/
[ghtrig]: https://github.github.com/gh-aw/reference/triggers/
[gpcomp]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/compound-engineering/README.md
[gpgit]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/github/README.md
[gpgstack]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/gstack/README.md
[gpimpl]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/gascity/formulas/implementation-base.formula.toml
[gpread]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/gascity/README.md
[gpslack]: https://github.com/gastownhall/gascity-packs/blob/d2eca32560b1669c20eca3fd1f20cdeaaf4b163c/slack-full/README.md
[gtesc]: https://github.com/gastownhall/gastown/blob/c781c1204077a55db0f0a5413293d518ca69ee43/docs/design/escalation.md
[gtread]: https://github.com/gastownhall/gastown/blob/c781c1204077a55db0f0a5413293d518ca69ee43/README.md
[kosmos]: https://arxiv.org/abs/2511.02824
[ldgr]: https://launchdarkly.com/docs/home/releases/guarded-rollouts
[ldwhat]: https://launchdarkly.com/blog/what-is-an-ai-software-factory/
[mfcap]: https://mastra.ai/blog/announcing-new-capabilities-in-mastra-factory
[mfsand]: https://factory.mastra.ai/configure/sandboxes
[mfwhat]: https://factory.mastra.ai/what-is-factory
[oaharn]: https://openai.com/index/harness-engineering/
[ofs]: https://www.warp.dev/open-source/open-factory-spec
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
[osmani]: https://addyosmani.com/blog/software-factories/
[pulumi]: https://www.pulumi.com/blog/dark-factory-pattern-pulumi-autonomous-iac/
[sddtu]: https://factory.strongdm.ai/techniques/dtu
[sdstory]: https://factory.strongdm.ai/
[sdweather]: https://factory.strongdm.ai/weather-report
[sgnews]: https://siliconangle.com/2026/09/15/stackgen-launches-autonomous-operations-factory-to-govern-production-agents/
[st1]: https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents
[st2]: https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2
[stackgen]: https://stackgen.com/
[syelix]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/elixir/README.md
[sypost]: https://openai.com/index/open-source-codex-orchestration-symphony/
[syread]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/README.md
[syspec]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/SPEC.md
[sywork]: https://github.com/openai/symphony/blob/be10a1b79df723d6d7612b5651c8522704dafb2e/elixir/WORKFLOW.md
[tessl]: https://docs.tessl.io/
[wauto]: https://docs.warp.dev/factories/automations/
[wbench]: https://docs.warp.dev/factories/benchmarks/
[wblue]: https://docs.warp.dev/factories/blueprints/
[wbud]: https://docs.warp.dev/factories/api-and-sdk/troubleshooting/errors/budget-exceeded/
[wconf]: https://docs.warp.dev/factories/factory-agents/configuration/
[wdash]: https://docs.warp.dev/factories/factory-dashboard/
[wenv]: https://docs.warp.dev/factories/environments/
[wfact]: https://docs.warp.dev/factories/
[wgate]: https://docs.warp.dev/factories/blueprints/gates/
[whook]: https://docs.warp.dev/factories/agent-hooks/
[whost]: https://docs.warp.dev/factories/self-hosting/
[wsec]: https://docs.warp.dev/factories/security/
[wself]: https://docs.warp.dev/factories/measure-and-improve/self-improvement/
[x4]: https://github.com/SamuelSchmidgall/AgentLaboratory
[x7]: https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-on-github
[x8]: https://learn.chatgpt.com/docs/cloud
[x9]: https://jules.google/docs/
