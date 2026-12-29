# Tool Shelf: verification

*Illustration, not a product of the lab.*

## Requirement matrix

| Requirement | Verdict | Method | Evidence |
|---|---|---|---|
| REQ-001 | verified | test | runner matrix: 2 of 2 cited tests passed; the smoke probe got 201 |
| REQ-002 | verified | test | runner matrix: 2 of 2 cited tests passed; the smoke probe got 409 for the second loan |
| REQ-003 | verified | inspection | `src/server/server.ts:35` is the only log statement; it gets the method, the path without the query, and the status |

## Residuals

| Item | Bucket | Note |
|---|---|---|
| Loans are lost at a restart | classified | accepted with design decision D1: loans live in memory |
