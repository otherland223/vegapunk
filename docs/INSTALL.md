# Install

The commands for Ubuntu 24.04 are in the [README](../README.md#install). This page has the versions, other systems and the services. The [demo](../README.md#try-the-demo) needs none of this, only Node and Python.

## What you need

Linux with systemd user units, and:

| What | For | Version |
|---|---|---|
| Python, git, bubblewrap (`bwrap`), `ssh-keygen` | everything. The factory itself uses only the standard library of Python | Python 3.12 or later at `/usr/bin/python3`, bubblewrap 0.11 or later |
| [Claude Code](https://docs.claude.com/en/docs/claude-code) | every agent run | exactly the pinned one, `CLAUDE_VERSION` in [`runner.py`](../factory/core/runner.py) |
| [uv](https://github.com/astral-sh/uv), `pdftotext` (poppler) | the research team: its hashed analysis environment, and text from PDF files | one that knows Python 3.14.8 (0.13.13 does, 0.11 does not) |
| [StrictDoc](https://strictdoc.readthedocs.io), a headless Chromium | the software team: the requirement trace, and screenshots (`FACTORY_BROWSER`, or Playwright's headless shell). One test of the control plane drives a Chromium too | StrictDoc 0.30 or later |
| [Node](https://nodejs.org) | the control plane, and software projects in TypeScript | 24.8 or later (tested with 24.24 and 26). Builds run in a sandbox that sees only `/usr/bin/node` |

## For the software team

```sh
uv tool install strictdoc
npx --yes playwright install --with-deps chromium-headless-shell
```

The factory finds both by itself. `FACTORY_BROWSER` names another browser.

## Ubuntu

The [bubblewrap script](ubuntu/bubblewrap.sh) is needed on Ubuntu 24.04 for two reasons. The bubblewrap of Ubuntu 24.04 is too old for the software team, so the script builds a newer one. And Ubuntu lets no program make a sandbox without root unless a [profile](ubuntu/bwrap.apparmor) allows it, so the script adds one for `bwrap` only.

Node comes from NodeSource because Ubuntu 24.04 has an older one, and because the sandbox needs it at `/usr/bin/node`. A Node in your home folder is enough for the demo and the control plane.

## Other systems

Install the parts of the table with your package manager, then go on with the clone and the links in the [README](../README.md#install). A distribution with bubblewrap 0.11 or later does not need the script.

## Pin Claude Code

Claude Code updates itself, and the factory refuses an agent run under any version but the pinned one. So give each factory its own copy of the pinned version:

```sh
factory freeze-claude 2.1.319 --writer owner:cli --reason "pin"      # research and experiments
factory-sw freeze-claude 2.1.319 --writer owner:cli --reason "pin"   # software
```

The number must be `CLAUDE_VERSION` in [`runner.py`](../factory/core/runner.py). The command copies the program from `~/.local/share/claude/versions/`, so that version must be installed there first. After that, updates of your own Claude Code do not matter to the factory. Do it again when a new version of the factory names another number. More is in [Operations](OPERATIONS.md#install).

## The commands and services

`factory` runs the research and experiment teams, `factory-sw` the software team with its own state folder, `factory-cp` the web page. `~/.local/bin` must be on your `PATH`.

`factory selfcheck --quick` checks the machine and says what is missing. Two of its lines compare the factory with [records of your own](OPERATIONS.md#your-planning-repo) and are skipped when you have none.

The systemd user units are in `systemd/`. You install them yourself: the factory installs nothing on your system. See [Operations](OPERATIONS.md#install) and [Software factory](SOFTWARE.md#lab-and-projects).
