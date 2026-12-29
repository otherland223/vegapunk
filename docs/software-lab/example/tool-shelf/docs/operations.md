# Tool Shelf: operations

*Illustration, not a product of the lab.*

- **Install:** copy the folder. There are no dependencies (`package.json`).
- **Start:** `PORT=8080 node src/server/server.ts`. The service listens on `127.0.0.1` only (`src/server/server.ts`).
- **Configuration:** `PORT`, default 8080.
- **Log:** method, path and status code on standard output. No borrower names.
- **Restart:** all loans are lost, because they live in memory.
- **Upgrade and uninstall:** replace or delete the folder.
