# Factory control plane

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

- `/` what needs you (answer buttons, sign commands to copy), projects, what runs now, latest runs.
- `/project/<id>` gate, tasks (requeue, cancel), runs, decisions, records, the lab definition's detail sections.
- `/run/<id>` one run: outcome, cost, tooling, hashes, context, files, records, tool calls.
- `/datasets` the data store and the data access log.
- `/spec` the living specification with its diagrams (pinned local Mermaid 11.4.1, MIT, `static/vendor/`).

## Security

Host header check (421), a session cookie on every route (401), JSON POST with own Origin and `X-Factory-CP` (403),
a strict CSP with no inline scripts, and all ledger text escaped. Agents cannot reach it: the guard blocks WebFetch to
local addresses and denies the control directories.

## Tests

`node --test cp/test/server.test.ts` (uses a temporary state and the fake claude).
