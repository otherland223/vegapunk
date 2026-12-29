# Research team

Answers one question with open data and writes a report that shows where each number and source comes from.

## What it makes

- A report with claims, their strength, their limits and their sources.
- For each number in it: the script, the data and the environment that produced it.
- A lab that finds new questions and hands them out as cards. Each approved card becomes a project.

A project has one of two modes. **Exploratory** looks for something interesting and ends as "reported". **Confirmatory** tests one prediction that was fixed before, on data nobody has seen, and ends as "released".

## Its steps

| Step | Who works | What comes out |
|---|---|---|
| 0 Question | critic | an accepted question card |
| 1 Novelty | novelty searcher, critic | what is already known |
| 2 Data | data engineer, factory programs, critic | the dataset, split into two parts |
| 3 Design | analyst, critic | the plan, before any result. Confirmatory: also the scripts and a passed simulation |
| 4 Access | factory program | access to the part of the data the project may see |
| 5 Analysis | analyst, critic | the numbers, and the same numbers from a second script |
| 6 Claims | interpreter, critic | what the numbers say |
| 7 Verify | domain scientist, critic | whether the claims support each other |
| 8 Write | writer, factory program | the report |
| 9 Review | two reviewers, adjudicator | accept, or back to writing |
| 10 Release | owner (confirmatory only) | the signed release |
| 11 After | factory program (confirmatory only) | the release record and the date for checking the sources again |

A lab head plans extra work in a step when the critic is not satisfied. The exact inputs, checks, ways back and limits are in [team.toml](team.toml).

## What makes it special

- **Two scripts, one result.** A critic writes a second script from the plan without seeing the first result. Exploratory: a number that does not match goes on with a visible mark. Confirmatory: all must match.
- **Data nobody sees.** The factory splits the data by person or other unit. Agents never see the held-back part. Only a signed confirmatory plan opens it, for the final run.
- **Numbers come from the records.** The writer puts in markers. A program fills in the numbers and refuses a report that breaks its rules.
- **Scripts run in a closed box** without network. The agents that write them cannot run anything themselves.

## When it asks the owner

- To pick a card for a confirmatory project.
- To sign the question, the plan and the release of a confirmatory project.
- When a step has used its rounds: allow more, or stop. After the paper review of an exploratory project also: back to analysis.
- When the lab head needs a decision. During an exploratory analysis the owner can then also send the project back to design.
- When the main number differs between the two scripts, or the data cannot give it.
- When the held-back data of a confirmatory project cannot be opened, or the second script does not give the same numbers on it.
- When the audit of the factory's rules proposes to loosen a check.
- When work is held or no work is planned. The core asks this for every team.
