# Install

The [demo](../README.md#try-the-demo) needs none of this, only Node and Python.

## Ubuntu 24.04, step by step

You need Linux with systemd user units. On Ubuntu 24.04, first the system packages and Node:

```sh
sudo apt update && sudo apt install -y git curl python3 openssh-client poppler-utils
curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash - && sudo apt install -y nodejs
```

Then the repository (skip the first line if you are in its folder), a newer bubblewrap for the sandbox, uv, and Claude Code in the version that the factory was tested with:

```sh
git clone https://github.com/otherland223/vegapunk.git && cd vegapunk
docs/ubuntu/bubblewrap.sh
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://claude.ai/install.sh | bash -s "$(sed -n 's/^CLAUDE_VERSION = "\([0-9.]*\)".*/\1/p' factory/core/runner.py)"
mkdir -p ~/.local/bin && ln -s "$PWD/bin/factory" "$PWD/bin/factory-sw" "$PWD/cp/factory-cp" ~/.local/bin/
```

Open a new terminal, so that `~/.local/bin` is on your `PATH`. Start `claude` once to log in. Then:

```sh
factory --version
factory env                # research team: builds the analysis environment (about 350 MB on disk)
factory selfcheck --quick  # says what is missing
```

Claude Code updates itself, and the factory refuses a version that it was not tested with. [Pin the version](#pin-claude-code) before you start real work.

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

## Why Ubuntu needs a script

The [bubblewrap script](ubuntu/bubblewrap.sh) is needed on Ubuntu 24.04 for two reasons. The bubblewrap of Ubuntu 24.04 is too old for the software team, so the script builds a newer one. And Ubuntu lets no program make a sandbox without root unless a [profile](ubuntu/bwrap.apparmor) allows it, so the script adds one for `bwrap` only.

Node comes from NodeSource because Ubuntu 24.04 has an older one, and because the sandbox needs it at `/usr/bin/node`. A Node in your home folder is enough for the demo and the control plane.

## Other systems

Install the parts of the table with your package manager, then go on with the clone and the links [above](#ubuntu-2404-step-by-step). A distribution with bubblewrap 0.11 or later does not need the script.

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

## First steps with a software lab

The software team also needs StrictDoc and a headless Chromium ([two commands](#for-the-software-team)). The third line below starts real agents:

```sh
factory-sw lab labT --title "Lab T" --charter-file labs/example-charter.md --judge-level 2
factory-sw view points      # the questions that wait for you
factory-sw pilot            # works until everything is done or waits for you
factory-sw answer RECORD "OPTION" --writer owner:cli --source terminal   # both stand in the list of questions
cat "$(factory-sw digest)"  # what happened, what it cost, what was decided for you
```

The [example charter](../labs/example-charter.md) asks for Tool Shelf, the small service of the [walk through](software-lab/README.md).

