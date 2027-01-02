# List of changes

What is new in each version, newest first. The numbers follow [Semantic Versioning](https://semver.org). Before 1.0.0 a change of the second number may break something.

Not released yet, for the next version:

- **The gate of a stage names its reviewers and tells them what to look for,** in `team.toml` and no longer in the code. A new reviewer needs its name in the gate, an entry and a prompt file.
- One text speaks to all reviewers of a gate and to the one who decides. So the adjudicator and the reviewer of the pictures now also read what the others look for. This is on purpose: one text to maintain, and whoever decides knows what was asked.
- When you let a stage of an older project go on with its open findings, all reviewers of the gate review once more. In Build, Verify and Release this now includes the pictures. Before, the decision was refused there, because one review was missing.
- The size of the requirements is measured against the newest charter, whoever wrote it. Before, a project made on the command line counted as one without a charter, so it was never cut.
- A review takes the reviewers and the texts of all conditions of the gate that are about its parts. Requirements that are still too large after their cut are judged once and not in each later review.
- The reviewer without the charter now gets the page of each package and the plan of the checks. Before, it could not open them, so each review of a design with such pages was lost.
- A cancelled task no longer leaves a project with repairs standing still. Its work starts again, and after three tries you are asked.
- **A designer returns only what it changed.** Before, it had to hand in the whole design each time, and good work was refused because an entry of somebody else was missing. Its context now names the files and entries that are its own.
- A repair of a design is no longer blamed for what was missing elsewhere before. A new requirement without a planned check makes the check plan work again.
- Several reports about the same parts become one repair while it has not begun. Before, each one counted, and the third asked you.
- "Design again as a whole" gives the designer all errors that were reported about the old design. Before, judges went through each of them first.
- Stopping the factory no longer counts as a failed try of the agent that was at work.
- A second try of a design keeps what the first one returned. Before, its entries could get lost without a word.
- An expert who ends an interview at the same moment as the server closes it no longer sees an error.
- A task whose job is already over cannot start again. Before, its late result stopped the project for good.
- The repair of a test is no longer refused for an error that was in another test file before. Before, three repairs could block each other until you were asked.
- When several packages are checked together, each answers only for the errors that a static check finds in its own files. Before, one error sent all of them back.
- A programmer now sees what passing tests print in its own test runs, so a page can show measured numbers. Before, it saw only failures.
- A judge may name a numbered point of the charter as the source of a quote. Before, its correct answer was refused, and after three tries you were asked.
- A reviewer of a package sees its newest check. Before, it saw the last check of the whole product, which was older than the change, and sent good work back.
- A repair of several packages no longer stops at the first one. Before, its author and its reviewer sent it back because the next package was not repaired yet, and that one never had its turn.
- **The formatter works by itself.** When a product is checked with ruff or prettier, the program lets them repair each new file before the check. What they cannot repair goes straight to the author of the file. Before, style errors showed up only in the check of the whole product, and judges had to guess whose they are.
- A programmer can start again after a check that ran unstable tests twice. Before, the files of both runs had the same place, each start failed, and after three you were asked.
- A judge may name the source beside a quote of yours, such as "decision 91". Before, a correct quote was refused for it, and after three tries you were asked.
- **All facts about a project are in reach in every picture.** Point at it, or go to it with the keyboard, and two lines above the picture say its state, stage, cost, returns, last activity, teams, and its question, its result or why it ended. The display area and the sheet on the phone start with the same facts and say them once. The tabs of the views now stand above the picture.
- **Labs are easier to tell apart in a picture.** With the pointer on the sign of a lab only its projects stay. On the ground floor each hall has the signs of its labs, and the projects of one lab stand together. The first sign says what kind of lab works there, such as research or software.
- **The page of all views says which picture tells what,** as a list below each one and as a table. A test measures it, so no picture claims more than it draws. At the top stands what is missing in your tabs, and which view has it.
- **Five pictures answer their question at a glance.** Tracks keeps a row for each project that works or waits as long as it can, and shows what ended early. On the Metro map the rings are the strongest mark, each open project keeps its line in a window of 1440, and each stage has its sum. In the Harbour every ship says for how long nothing changed. Stage rooms say the topic on the plate. The Ground floor counts only open work, in rooms of equal width.

## 0.3.0, 2026-12-30

- **A team can invite an expert by itself.** When it lacks knowledge, it invites a person from a list that you made once. An AI interviewer asks in the browser, and only the cards that the person confirmed reach the team. This is part of the core: all four teams use it, and a team of your own needs two lines. No invitation has gone to a real person yet, and no human expert has used it in a real project. [How it works](docs/INTERVIEWS.md).
- **[What the core offers a team](docs/INTERFACE.md):** each part, who starts it and what a team writes for it.
- **The demo tells of science.** Its invented labs study climate and genes, and build tools for research groups. Before, they counted trains and shopping lists.
- **The discovery team wastes fewer tries.** A brief may name several sources for one requirement, and a new try hears every reason why the earlier ones were refused.
- **The dark version is calmer.** Walls and lines no longer shine brighter than the text, on the pages, in the figures and on the website. A test holds this rule.
- **A click on the control page is quick, also with a large ledger.** With 4000 records it took over a second, now it takes a tenth.

## 0.2.0, 2026-12-29

- **Projects with several teams.** One team hands its result to the next as a locked package, and you decide in between. A project has one spending limit for all its teams. So far this has run from start to end only in the tests. [How projects work](docs/PROJECTS.md).
- **The discovery team** goes from an idea to a brief that says whether to build it. Three searches, a check of every source, and reviews by agents that did not write the brief.
- **A new look and a new start page.** Each project is a line that ends in the stage where it stands. What waits for you is on the left, with the hardest to undo first. The pages of a project, a lab, the results and the money are new too. The rules of the look are in [IDENTITY.md](docs/IDENTITY.md).
- **Seven drawings of the factory instead of fourteen.** Each answers a question that no other one does. The others are still in the code, and two lines in a file bring one back.
- **Risk levels** are explained in one place, with what is proven and what is not. A question keeps the level that its author gave, so you see when the program raised it. [Risk levels](docs/HIPS.md#risk-levels-who-may-decide-what).
- **Links to Langfuse** from the page of a run and of a project, for a closer look. Off until you set it up. [Costs](docs/COSTS.md).
- **The comparison** goes through 51 factory patterns: 20 are covered, 17 partly, 2 are left out on purpose and 12 are missing. [Comparison](docs/COMPARISON.md).
- **Repaired:** when the guard itself fails, the tool call is now blocked. Before, a broken guard could let it pass. This needs Claude Code 2.1.295 or later.
- **Shorter documentation,** all figures in one look, each with a version for phones.

## 0.1.0, 2026-12-29

The first version with a number.

- **The core.** It keeps tasks, runs, reviews, decisions and costs in one SQLite file. Agents work in short runs, each in its own copy of the project, with a guard on every tool call and a sandbox for code. A stage ends only when the recorded checks have passed.
- **The research team** goes from a question to a checked report on open data. A second agent repeats the calculation. Studies with a signed plan are possible, and none is finished yet.
- **The software team** goes from a product brief to a release, with tests that are written and frozen before the code. It has passed its whole way only in the tests, with a fake `claude`.
- **The experiment team** runs trials with Claude Code agents and exports them as a data set. Pilots have run, and no data set is exported yet.
- **Your own team** is a folder. `factory teams` lists and checks all teams, and [a guide](docs/TEAMS.md) shows how to make one.
- **Questions to you** come with choices, and each choice is carried out by the program. Each has one of four risk levels, and the program raises a level that is too low. In the software team, AI judges can answer up to a level that you set, and you can overrule them.
- **The web page** shows projects, results and open questions, with the factory as a drawing. Fourteen drawings come with it, and a new one is a folder.
- **The page Money** shows where the money went and what it bought, for the factory, a lab and a project. A run with no known cost is named. [How to read it and how to set a limit](docs/COSTS.md).
- **A demo** with invented projects: `node cp/demo/demo.ts`. It needs only Node and Python.
- **One script on a rented GPU,** off by default. It has never run on a real rented machine ([what is not proven](docs/RENTED-GPU.md)).
