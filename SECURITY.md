# Security

## Report a problem

Use **Security > Report a vulnerability** on GitHub. Only the maintainer sees it. Please do not open a public issue. Only the newest version gets repairs.

## What it is built for

One owner on one Linux machine. Worker agents have no shell, and a guard checks their tool calls. Agents under test in the experiment team have a shell, but only inside the sandbox. Scripts and builds run in a sandbox (bubblewrap). The control plane listens on your own computer and asks for a login, unless you change that in its settings.

## What it does not protect against

- Other programs under your user account. They can read and change everything, also the ledger.
- Data going out. Prompts and files go to the model provider. Research and discovery agents search and open web pages.
- Wrong or manipulated output of an agent, for example because of a web page that it read.
- A control plane on a network address. It has no encryption.
- Flaws in Claude Code, bubblewrap or the kernel.
