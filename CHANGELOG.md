# List of changes

What is new in each version, newest first. The numbers follow [Semantic Versioning](https://semver.org). Before 1.0.0 a change of the second number may break something.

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
