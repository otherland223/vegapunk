# Vegapunk control plane

A local web page for the owner of the factory (decision D-019, design in studies `docs/factory/control-plane/DESIGN.md`).

- Node 26, no dependencies, no build step. `node cp/server.ts` runs it on 127.0.0.1:7480.
- It reads the ledger read-only and takes computed data (gates, states, owner points) from `factory view ... --json`.
- It changes state only by running allow-listed `factory` commands with `FACTORY_CHANNEL=web`, one at a time.
  Each request is written to `STATE/control/requests.jsonl` before and after it runs.
- It never signs a checkpoint, spawns a confirmatory project, freezes, restores or creates a lab. Those stay in your terminal.

## Use

```
cp/factory-cp open          # opens Firefox at a one-time login link (token in ~/.config/factory-cp/token)
cp/factory-cp serve         # runs the server in the foreground
systemctl --user enable --now factory-cp.service   # after copying cp/factory-cp.service to ~/.config/systemd/user/
```

## Pages

- `/` the control room. In this order: does anything need you, headline numbers, open points with their answer buttons, the lab teams
  (the floor, when `lib/floor.ts` and `static/floor.js` are installed), run tape, cost per day, cost and time by role, review results
  by stage, event log, projects, latest runs.
- `/floor` the factory floor alone: one belt per lab team around the core.
- `/project/<id>` headline numbers, open points, stage line with every send-back, run timeline, tasks (requeue, cancel), runs, decisions,
  records, the lab definition's detail sections.
- `/run/<id>` what the run reported or why it failed, attempts at the same task, tools, tokens, tool calls; hashes and tooling below.
- `/datasets` the data store and the data access log.
- `/spec` the living specification with its diagrams (pinned local Mermaid 11.4.1, MIT, `static/vendor/`).

## Control room

`lib/stats.ts` has the queries, `lib/charts.ts` turns data into plain HTML and CSS charts, `lib/pages.ts` puts pages together.

- Every number comes from the ledger or from `factory view`. The `?` beside a title gives its definition, also on keyboard focus.
- A run without a cost is "unknown" and stays out of the sum. A run that is still open is not counted as unknown.
- Colour is a role: blue = an agent works, amber = waits for a human, green = passed, crimson = failed or sent back, dashed = planned.
  Each also has a glyph, a word or a direction (passed up, failed down).
- An open point "looks overtaken" when its task has left hold, quarantine and failed, or its project has ended. The page lists these
  points apart, with all their buttons, and changes nothing in the ledger.
- A point without options takes a free answer: write it in the note field and press "Answer with this note".
- A live refresh replaces only parts that changed. It keeps typed notes, focus, open sections and scroll positions.

## Factory floor

`cp/lib/floor.ts`: `buildFloorModel(overview, points, db)` makes a plain `FloorModel`, and `renderFloor(model)` turns it into HTML with one SVG.
The look is one dim slate theme (`static/dim.css` for the pages, `static/floor.css` for the scene). Colour is only for state.

- Stations are the stages of the view contract for the modes a lab uses. A project without a stage table (experiments) gets its task types
  as stations, with counts: a tray stands for the same number of tasks, so hundreds of trials stay a few shapes.
- A belt moves only while a run of that lab has a valid lease. After a failed view the last picture stays, and nothing moves.
- An amber gate stands where a project waits for you. The belt is blue only where an agent works. The dashed line shows the last send-back until the project passes that stage again.
- To embed it: `<div data-floor="/frag/floor"></div>` plus `/static/floor.css` and `/static/floor.js`. `floor.js` changes only what differs.

Demo with an invented ledger, view only: `node cp/demo/demo.ts [--port=7499] [--live]`. It uses its own state, port and host name.

## Security

Host header check (421), a session cookie on every route (401), JSON POST with own Origin and `X-Factory-CP` (403),
a strict CSP with no inline scripts, and all ledger text escaped. Agents cannot reach it: the guard blocks WebFetch to
local addresses and denies the control directories.

## Tests

`node --test cp/test/*.test.ts` (`server.test.ts` uses a temporary state and the fake claude, `room.test.ts` in-memory ledgers).
