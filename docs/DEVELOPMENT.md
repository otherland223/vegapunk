# Development

## Tests

```sh
tests/check.sh              # the quick checks: links, length of the pages, figures, syntax, requirements. A few seconds
python3 tests/parts.py -j 4 # all Python tests, four modules at a time
node --test cp/test/*.test.ts
```

The tests run each team's whole life cycle with a fake `claude`, so they cost no tokens. While a test runs, the core opens only a state folder marked for tests, and starts only a fake `claude`. A test with a real model needs `FACTORY_LIVE_TEST=1`. They may download only the analysis environment of `factory env`. GitHub runs all of them for each change. A test that cannot run on a machine is skipped, and the end of the run names it with the reason. `tests/test_software_trace.py` fails when a system requirement in [`docs/requirements/`](requirements) has no code or test that cites it.

An error that somebody finds gets a test before it is repaired, or a line in the list for reviewers. [Review](REVIEW.md) has the steps and the list.

### What the test of the teams compares

`tests/test_teams.py` compares the `team.toml` of every [team](TEAMS.md) with its code: stages, order, gates, workers, tools, files, who gives a verdict, and which questions exist and who may answer them. For the three included teams it also compares the records of each worker and the numbers of the limits, and it runs the ways back, except the two in the software team that follow your answer to a project that hangs.

Not compared, only checked for their form: the texts (`purpose`, `meaning`, `when`, `owner`, `once_per`, `outside`, `sandbox`, `online`), the choice of `hands_over` and `files`, and the `from` and `modes` of a question. For `takes`, the test sees only that the team's code reads such a record.

`tests/test_profile.py` keeps the [profiles](TEAMS.md#the-profile) true: the pages in `docs/teams` are up to date, and the places in each sandbox are those of the real command. After a change of rights, run `factory teams docs`.

## Versions

The [list of changes](../CHANGELOG.md) says what is new in each version. A tag makes a [release](../../../releases) when all tests pass. The numbers follow [Semantic Versioning](https://semver.org). Before 1.0.0 a change of the second number may break something.

## Repository map

| Path | What |
|---|---|
| `factory/core/` | **The shared core:** ledger, runner, guard, sandbox, gates, HIPs, supervisor, digest |
| `factory/packs/research/` · `software/` · `experiment/` | **The teams**, one pack each: stages, roles, prompts, checks |
| `cp/` | Control plane (local web page) and its unit `factory-cp.service` |
| `cp/views/` | **The views**, one folder each: drawings of the factory for the start page |
| `cp/demo/` | The demo with invented projects |
| `systemd/` | User units: pilots, supervisor, oversight |
| `docs/` | Operations and design notes (see [Docs](../README.md#docs)), requirements |
| `labs/` | Example lab charter |
| `tests/` | The suite, fake `claude` binaries, drivers, the quick checks |
| `bin/` | The commands `factory` and `factory-sw` |
| `assets/` | The figures of the README and the docs |
| `.github/` | Checks for each change, and the release |
| `strictdoc.toml` | StrictDoc settings for the requirement trace |

## Names in the code

- The numbers in test file names such as `test_phase5.py`, and in some test names, are only labels.
- Some research-pack prompts are adapted from earlier agent definitions. Each prompt file names its origin in its first line.
