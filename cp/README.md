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
  (flat belts or the isometric view), run tape, cost per day, cost and time by role, review results
  by stage, event log, projects, latest runs.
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

## Isometric view

`lib/iso.ts`: `iso(blocks, options)` draws the same labs and studies as the flat belts, as one SVG with a fixed 2:1 projection.
`static/iso.js` handles the switch, the zoom, the card and the export. A phone shows the flat view.

- Place = lab and stage. Height = known money spent (to $10, $50, $100, more; dashed when no cost is known). Colour = state.
- The number on a stack = how often the deciding reviewer sent the study back since it came to this stage (`lib/pace.ts`).
  The time beside a code: how long it waits for you, how long its run goes on, or how long ago its last run was.
- A belt moves only under a running study. A study that runs or needs you is never folded into "+n". Studies that ended early
  are a count beside the lab name and lie flat in the zoom.
- A line on the plate ties every occupied stage to its name. The name is white; the names of empty stages are dimmer.
- Click a study for its card (`lib/brief.ts`): what it is about, where it stands, its stages with the send-backs, your decision,
  and links to the full study. The first text comes from `title`, `ask` and `about[0]` in words.json, else from the study's own
  card in the ledger. The view shrinks into the part left of the card. Click a lab name for the zoom, Escape for one step back.
- `/factory.svg` is the picture to keep, 2400 x 1350. It has codes and lab names, but no title and no question.

Demo with an invented ledger, view only: `node cp/demo/demo.ts [--port=7499] [--live]`. It uses its own state, port and host name.

## Security

Host header check (421), a session cookie on every route (401), JSON POST with own Origin and `X-Factory-CP` (403),
a strict CSP with no inline scripts, and all ledger text escaped. Agents cannot reach it: the guard blocks WebFetch to
local addresses and denies the control directories.

## Tests

`node --test cp/test/*.test.ts` (`server.test.ts` uses a temporary state and the fake claude, `room.test.ts` in-memory ledgers).
