# The web page of the factory

It shows what runs, what waits for you and what came out, and you can answer questions on it. It runs on your own computer and needs no internet.

To see it with invented projects, start [the demo](../README.md#try-the-demo). Good places to begin there are the question of [C01](http://demo.localhost:7499/?study=C01), the finished study [T01](http://demo.localhost:7499/project/transport-01) with its report, and the [invoice app](http://demo.localhost:7499/project/web-01). `--live` moves one study every eight seconds.

## Use it with your factory

After the [installation](../docs/INSTALL.md#services) the page is at http://factory.localhost:7480.

```
factory-cp open     # opens the page in Firefox with a login link that works once
factory-cp serve    # runs the server in this terminal, without the service
```

### More than one factory

The software team keeps its ledger in a folder of its own. One page can show both. Name the second one in `~/.config/factory-cp/config.json`:

```json
{"extra": [{"name": "software", "state": "/path/to/.local/share/factory-sw", "bin": "/path/to/.local/bin/factory-sw"}]}
```

Or give the software team its own page with `systemd/factory-sw-cp.service` (http://factory-sw.localhost:7470).

## The pages

| Page | What it shows |
|---|---|
| **Overview** `/` | The whole factory as one drawing: every lab, every project at its stage, what runs (green) and what waits for you (red). Click a project, and its question and your choices stand beside it. |
| **Projects** `/studies` | All projects as a list, by state or by lab. Below it: the work in line, what changed since yesterday, and the cost of seven days. |
| **Results** `/results` | Every answer, sorted by how well it is supported. |
| **One project** `/project/<id>` | What it asks, where it stands, how it got there, what it stands on, and its report. |
| **One lab** `/lab/<key>` | Which team works there and its plan: for each stage who works, what is checked, when you are asked, and where work can go back to. Click a stage for its rules. Below are the projects, results and costs of the lab. |
| **Money** `/money` | Where the money went and what it bought, for 7 days, 30 days or all. Labs and projects show the same for themselves ([Costs](../docs/COSTS.md#where-the-money-went)). |
| **Teams** `/teams` | The core as one block, the teams that are plugged into it with their stages and labs, and an empty place for your own team. |
| **All views** `/views` | The catalog of drawings. Choose which one the overview starts with and which ones are tabs. |

Smaller pages: one run (`/run/<id>`), older notes (`/notes`), the drawing as a picture (`/factory.svg`, with codes and names of labs only), and an HTML page of your own (`/spec`, set `"spec"` in `config.json`).

A new browser starts with the view Ground floor. Your own choice is kept in your browser.

Keys: N goes to the next question, the arrow keys change the study, Enter goes into the question, Escape goes back. The keys 1 to 9 point
at an answer but do not give it.

## Add a view

A view is one drawing of the whole factory. Each one is a folder in `views/`, and the site finds it there by itself.

1. Copy `cp/test/plain-view/` to `cp/views/<name>/`. It is the smallest view that works.
2. Change `draw.ts`. It gets the state of the factory and a size, and returns the drawing and the place of each study.
3. Run `node cp/views/try.ts <name>`. It draws invented factories, small and large, and lists what is wrong.
4. Run `node --test cp/test/views.test.ts`. When it passes, the view is ready and stands in the catalog.

[views/README.md](views/README.md) has the details. Clicks, keys and answers belong to the site, so a view only draws.

## What it may do

- It only reads the records of the factory. To change something it runs a `factory` command from a fixed list, one at a time, and notes each
  request in `STATE/control/requests.jsonl`.
- It never signs a checkpoint, starts a confirmatory study, freezes, restores or creates a lab. Those stay in your terminal, with [one exception for small experiments](../docs/OPERATIONS.md#commands-for-the-owner).
- By default it listens on your own computer only and asks for a login. Two settings change that: `bind` adds a network address, without
  encryption, and `noLoginFrom` lets an address in without a login. Leave both empty unless you trust that network.
- It answers to one host name, takes changes only from its own pages, and runs no script from a report. Worker agents have no shell, and the guard
  refuses local addresses.
- Every number comes from the records. A cost that is not known says so and stays out of the sum.
- The buttons of a question are its `options` in the ledger, all of them and nothing else. `STATE/control/words.json` can hold plainer words for a study or a choice, and the words of the factory then stand under the button.
- An answer carries the text of the question that the page showed. If it is not the one in the ledger any more, the answer is refused.
- When the factory cannot be read, the page says so, shows the last known state with its time, and offers no answers. Only Stop works.

## For developers

No dependencies and no build step: `server.ts` makes the pages, `lib/` holds the parts, and `static/` holds what the browser loads. Each file says at its top what it does. These are the places to start:

| To change | Look at |
|---|---|
| What is read from the ledger | `lib/model.ts`, `lib/rows.ts`, `lib/state.ts` |
| The frame of the pages, the order of the questions | `lib/frame.ts`, `lib/front.ts` |
| The plan of a lab and the page Teams | `lib/mechanics.ts` reads the [`team.toml`](../docs/TEAMS.md) of each team, `lib/lab.ts` and `lib/teampage.ts` draw it |
| The money | `lib/money.ts` gives each run its group and makes the sums, no other file does. `lib/moneypage.ts` draws them |
| The level of a question | `lib/risk.ts` |
| Colours, fonts and sizes | `static/tokens.css`, the only file that names them |
| The demo | `demo/studies.py` holds the invented labs and projects |

Tests: `node --test cp/test/*.test.ts`. They use invented data and their own folders.

The font is Space Grotesk (`static/fonts/`, OFL). The page at `/spec` can use Mermaid 11.4.1 (`static/vendor/`, MIT).
