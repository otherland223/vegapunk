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

- `/` the factory as a drawing, and beside it one area of fixed size: what needs you and what runs, or the details of the study you
  chose with its decision. Below: what came out, what waits on the belts, what changed since yesterday with the cost of seven days.
- `/studies` all studies by lab, the ones that ended early, the ones from outside the factory, and what is ready to run.
- `/results` every answer with its evidence. `/notes` older questions and messages.
- `/project/<id>` the question, what it is about, where it stands with your decision, how it got here, what it stands on, the report, and
  the runs, tasks and records.
- `/run/<id>` what the run reported or why it failed, attempts at the same task, tools, tokens, tool calls; hashes and tooling below.
- `/spec` the living specification with its diagrams (pinned local Mermaid 11.4.1, MIT, `static/vendor/`).

## How it is built

- `lib/rows.ts`: one row for each study (question, answer, evidence, state, cost, dates). Studies, Results and the home page read only this.
- `lib/home.ts` the parts below the first screen, `lib/details.ts` the details of a study, `lib/figure.ts` small figures.
- Every number comes from the ledger or from `factory view`. A cost that is not known says so and stays out of the sum.
- `static/tokens.css` is the only file that names a colour, a font or a size step, in light and dark. Red = needs you, blue = runs.
  `static/theme.js` sets the theme of this browser before the first paint. The font is Schibsted Grotesk (`static/fonts/`, OFL).
- An open point is an older note when its task has moved on or its project has ended. The page lists these apart, with their buttons.
- A live refresh replaces only parts that changed. It keeps typed notes, focus, open sections and scroll positions.

## The drawing

`lib/plate.ts`: `plate(blocks, { w, h, dir, compact, sel, pace })` gives one SVG of that size. `static/plate.css` has its classes.

- Place = lab and stage. Height = known money spent (to $10, $50, $100, more; dashed when no cost is known). Colour = state.
- "3× back" = how often the deciding reviewer sent the study back since it came to this stage (`lib/pace.ts`).
- A study that runs or needs you is never folded into "+n more". Its flag shows the code and `short` from words.json (at most 24
  letters), else the code alone.
- `static/pick.js`: a click or Enter chooses a study. It marks the stack and fills the details area. The page does not scroll and the drawing
  does not change. The address becomes `#Z30`. Back and Escape undo it, the arrow keys go to the next study.
- `/factory.svg` and `/factory.svg?theme=dark` are the picture to keep, 2400 x 1350, with the font inside. It has codes and lab names,
  but no title and no question.

Demo with an invented ledger, view only: `node cp/demo/demo.ts [--port=7499] [--live]`. It uses its own state, port and host name.

## Security

Host header check (421), a session cookie on every route (401), JSON POST with own Origin and `X-Factory-CP` (403),
a strict CSP with no inline scripts, and all ledger text escaped. Agents cannot reach it: the guard blocks WebFetch to
local addresses and denies the control directories.

## Tests

`node --test cp/test/*.test.ts` (`server.test.ts` uses a temporary state and the fake claude, `room.test.ts` in-memory ledgers).
