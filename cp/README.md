# The website of the factory

The factory runs studies on its own and asks its owner when a decision is needed. This website shows what runs, what waits for the
owner and what came out. It runs on your own computer and needs no account and no internet.

## Try it without a factory

```
node cp/demo/demo.ts
```

Open http://demo.localhost:7499/. You need Node 24.8 or later and Python 3.12 or later, and there is nothing to install or build. The demo has 22 projects in five
labs: two research labs (City Research Lab, Transport Research Lab), one lab for experiments (AI Agents Lab) and two software labs
(Web Apps Lab, Developer Tools Lab). Two more projects go through two teams, Discovery and then Software: one is at its second team, one waits for you between the two. All of them are invented, and every page says so. You can press every button, but nothing changes and no agent starts. Ctrl+C stops the demo and
removes its data. `--port=8000` takes another port, and `--live` moves one study every eight seconds.

Good places to start: the question of [C01](http://demo.localhost:7499/?study=C01), the finished study
[T01](http://demo.localhost:7499/project/transport-01) with its report, the released [invoice app](http://demo.localhost:7499/project/web-01), and the [results](http://demo.localhost:7499/results).

## Use it with your factory

Link the command once, from the folder of the repo: `ln -s "$PWD/cp/factory-cp" ~/.local/bin/`.

```
factory-cp open     # opens the site in Firefox with a login link that works once
factory-cp serve    # runs the server in this terminal
```

To start it with your computer, copy `cp/factory-cp.service` to `~/.config/systemd/user/` and run
`systemctl --user enable --now factory-cp.service`. The site is then at http://factory.localhost:7480.

### More than one factory

The software team keeps its ledger in a folder of its own. One page can show both. Name the second one in `~/.config/factory-cp/config.json`:

```json
{"extra": [{"name": "software", "state": "/path/to/.local/share/factory-sw", "bin": "/path/to/.local/bin/factory-sw"}]}
```

Restart the page after a change of this file. A ledger that does not exist yet at the start is left out, so restart it also after the first project.
Or give the software team its own page with `systemd/factory-sw-cp.service` (http://factory-sw.localhost:7470).

### Projects with several teams

A [project with several teams](../docs/PROJECTS.md) has a ledger of its own, and so has the Discovery team. Add both beside the software team:

```json
{"extra": [
  {"name": "software", "state": "/path/to/.local/share/factory-sw", "bin": "/path/to/.local/bin/factory-sw"},
  {"name": "discovery", "state": "/path/to/.local/share/factory-discovery", "team": "discovery"},
  {"name": "projects", "state": "/path/to/.local/share/factory-projects", "bin": "/path/to/.local/bin/factory-project"}
]}
```

`team` is for a team without a command of its own: the page then calls `factory` for this team. A project shows its plan and its costs also when the ledger of a team is missing here. Then the links to its jobs are missing, and each open question comes with the command that answers it. An answer on the page is written at once. The next `factory-project run` acts on it.

## The pages

| Page | What it shows |
|---|---|
| **Overview** `/` | The whole factory as one drawing: every lab, every project at its stage, what runs (green) and what waits for you (red). Beside it the questions, the way of the chosen project, the lab teams and the newest results. Click a project, and its question and your choices stand beside it. |
| **Projects** `/studies` | All projects as a list, by state or by lab. Below it: the work in line, what changed since yesterday, and the cost of seven days. |
| **A project with several teams** `/project/<name>` | Its goal, its teams and their state, the locked results, all costs against the limit, and the questions of the project and of its jobs. In the list and on the overview it stands above its jobs. |
| **Results** `/results` | Every answer, sorted by how well it is supported. |
| **One project** `/project/<id>` | What it asks, where it stands, how it got there, what it stands on, and its report. |
| **One lab** `/lab/<key>` | Which team works there, what goes on now, and the way of its work as one plan: for each stage who works, what a program checks, who reviews, how many rounds, when you are asked, and where work can go back to. Each project stands at its stage. A value that stages share stands once, with a line over them. Click a stage for its rules. Below: projects, results, costs. A lab name on the overview or above a project leads here. |
| **Teams** `/teams` | The core as one block, the teams that are plugged into it with their stages and labs, and an empty place for your own team. |
| **All views** `/views` | The catalog of drawings. Choose which one the overview starts with and which ones are tabs. |

Teams stands in the top menu and not only on the overview, because the first thing to understand is that one core carries several teams. From
there each lab is one click away.

There are smaller ones too: one run (`/run/<id>`), older notes (`/notes`), an HTML page of your own (`/spec`, set `"spec"` in `config.json` or `FACTORY_SPEC`), and the drawing as a picture to keep
(`/factory.svg`, with codes and names of labs only).

A new browser starts with Ground floor, and has Lifted floors, Metro map and Under one deck as tabs. This stands in one place, `START` in
`lib/catalog.ts`. Your own choice is kept in your browser and always wins.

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
- It never signs a checkpoint, starts a confirmatory study, freezes, restores or creates a lab. Those stay in your terminal.
- By default it listens on your own computer only and asks for a login. Two settings change that: `bind` adds a network address, without
  encryption, and `noLoginFrom` lets an address in without a login. Leave both empty unless you trust that network.
- It answers to one host name, takes changes only from its own pages, and runs no script from a report. Worker agents have no shell, and the guard
  refuses local addresses.
- Every number comes from the records. A cost that is not known says so and stays out of the sum.

## For developers

No dependencies and no build step: `server.ts` makes the pages, and `static/` holds what the browser loads.

- `lib/model.ts` reads the ledger, `lib/rows.ts` makes one row for each study, and `lib/state.ts` makes the state that the views get.
- `lib/frame.ts` is the frame of Overview, Projects and Results, and `lib/details.ts` its right side. `lib/front.ts` sets the order of the
  questions: first what another study waits for, then faults, then the longest wait.
- `lib/teams.ts` makes the lists beside the drawing, from the same state as the drawing.
- `lib/mechanics.ts` turns the `team.toml` of a team ([docs/TEAMS.md](../docs/TEAMS.md)) into plain values for each stage. `lib/lab.ts` draws them
  as the plan and the rules of a lab, `static/lab.js` opens the rules of a stage, and `lib/teampage.ts` makes the page Teams. The data comes
  from `factory view teams --json`, which reads the team folders and never the ledger. The page asks for it at the start and then every ten
  minutes. Without it, or for a team whose file has a problem, the page shows the names of the stages and says what is missing.
- `team.toml` describes a team, the code in its `pack.py` runs it. The page says so, and it shows no gates for a team that has none in the core.
- `lib/catalog.ts` finds the views and leaves out one that breaks. `lib/viewcheck.ts` is the check that every view must pass.
- `static/tokens.css` is the only file that names a colour, a font or a size, in light and dark.
- The buttons of a question are its `options` in the ledger, all of them and nothing else. `STATE/control/words.json` can
  hold plainer texts for studies and a plainer label for a choice; the words of the factory then stand under the button.
- An answer carries the study and the text of the question that the page showed. If either is not the one in the ledger, the server refuses it.
- A new spending limit goes through its own field, never through the note. A question that holds a study stays on the overview however old it is.
- When the factory cannot be read, the page says so, shows the last known state with its time, and offers no answers. Only Stop works.
- `demo/studies.py` holds the invented labs and projects, and `demo/seed.py` writes them into a new ledger.

Tests: `node --test cp/test/*.test.ts`. They use invented data and their own folders.

The font is Space Grotesk (`static/fonts/`, OFL). The page at `/spec` can use Mermaid 11.4.1 (`static/vendor/`, MIT).
