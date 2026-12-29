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

If `factory env` says that its Python is not available, run `uv python install 3.14.8` once. `factory env` also removes old environments, so run it when no task runs.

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

Install the parts of the table with your package manager, then go on with the clone and the links [of the Ubuntu steps](#ubuntu-2404-step-by-step). A distribution with bubblewrap 0.11 or later does not need the script.

## Pin Claude Code

Claude Code updates itself, and the factory refuses an agent run under any version but the pinned one. So give each factory its own copy of the pinned version:

```sh
v=$(sed -n 's/^CLAUDE_VERSION = "\([0-9.]*\)".*/\1/p' factory/core/runner.py)
factory freeze-claude "$v" --writer owner:cli --reason "pin"      # research and experiments
factory-sw freeze-claude "$v" --writer owner:cli --reason "pin"   # software
FACTORY_PACK=discovery FACTORY_STATE=~/.local/share/factory-discovery factory freeze-claude "$v" --writer owner:cli --reason "pin"   # discovery
```

The command copies the program from `~/.local/share/claude/versions/`, so that version must be installed there first. When it is gone, copy it from another team: `--from ~/.local/share/factory/claude/$v/claude`. After that, updates of your own Claude Code do not matter to the factory. Do it again when a new version of the factory names another number. Do not change the number yourself: it moves only after a test that agents are still held (`tests/isolation_live.py`).

## Services

You can start everything in a terminal: `factory` runs the research and experiment teams, `factory-sw` the software team with its own state folder, and `factory-cp` the web page. To let it run by itself, install the systemd user units. You do this yourself, because the factory installs nothing on your system.

```sh
mkdir -p ~/.config/systemd/user
cp systemd/*.service systemd/*.timer cp/factory-cp.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now factory-cp.service factory-oversight.timer        # web page, daily backup and report
systemctl --user enable factory-pilot.service                                   # research: starts at the next boot
systemctl --user enable --now factory-sw-cp.service factory-sw-supervise.timer  # software
loginctl enable-linger $USER                                                    # run while you are logged out
```

**From then on agents may start by themselves:** in the software team whenever a lab has work, in the research team after a reboot. The units expect the commands in `~/.local/bin` and the default state folders. If you move either, change the units. They set `DISABLE_AUTOUPDATER=1`, which stops updates of Claude Code only for what they start.

The web page of the research factory is at http://factory.localhost:7480, the one of the software factory at http://factory-sw.localhost:7470. `factory-cp open` logs you in.

## First steps with a software lab

The software team also needs StrictDoc and a headless Chromium ([two commands](#for-the-software-team)). `factory-sw pilot` starts real agents. No real software project has a known total cost, so set a [limit](COSTS.md#cost-limits) first:

```sh
export FACTORY_DAILY_USD=20   # this terminal starts no new task once a day has cost 20 USD
factory-sw lab labT --title "Lab T" --charter-file labs/example-charter.md
factory-sw view points      # the questions that wait for you
factory-sw pilot            # works until everything is done or waits for you
factory-sw answer RECORD "OPTION" --writer owner:cli --source terminal   # both stand in the list of questions
cat "$(factory-sw digest)"  # what happened, what it cost, what was decided for you
```

You answer every question yourself. With `--judge-level 2` in the second line, AI judges would answer the questions of level 1 and 2 ([risk levels](HIPS.md#risk-levels-who-may-decide-what)).

The [example charter](../labs/example-charter.md) asks for Tool Shelf, the small service of the [walk through](software-lab/README.md).

## On a server

The whole factory can run on another Linux machine. Install it there as on your own computer, with your Claude login on that machine. The web page listens only on the server itself. You reach it through an SSH tunnel:

```sh
ssh -L 7480:127.0.0.1:7480 you@server     # on the laptop, keep it open
factory-cp open                           # on the server: prints a login link when there is no Firefox
```

Open the link on the laptop. The address stays `http://factory.localhost:7480`, because the page answers to this name only. This follows from the code of the page. It has not been tried between two machines.

- **Do not put the page on the internet.** It has no encryption and one user. The setting `bind` adds a network address: use it only inside a private network that encrypts, such as WireGuard.
- **Leave `noLoginFrom` empty.** With `127.0.0.1` in it, everybody with a login on the server, and every tunnel, gets in without the login of the page.
- Some actions stay in a terminal on the server, such as signing.

**Not built:** a hosted service, several users, encryption in the page itself, a container image, and a factory whose workers run on several machines. Backups stay on the disk of the server until you copy them.
