# Tool Shelf

*Illustration, not a product of the lab.*

A small web service that lends the tools of a neighbourhood workshop. It needs Node 26 and nothing else.

```sh
PORT=8080 node src/server/server.ts
curl http://127.0.0.1:8080/tools
curl -d '{"tool": "drill", "borrower": "Kim"}' http://127.0.0.1:8080/loans
```

The requests and answers are in [docs/design.md](docs/design.md). How to run it: [docs/operations.md](docs/operations.md).
