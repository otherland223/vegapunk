# Tool Shelf: design

*Illustration, not a product of the lab.*

## Context and constraints

One process, one shelf in memory, loopback only. Node 26 runs the TypeScript files directly. No dependencies.

## Components

| Id | Component | Interface |
|---|---|---|
| C1 | Shelf (`src/shelf/shelf.ts`) | `lend(tool, borrower)` returns `"lent"`, `"taken"` or `"unknown"`; `list()` returns `{id, lent}` per tool; `borrower(tool)` returns the name or `null` |
| C2 | HTTP server (`src/server/server.ts`) | `createApp(shelf)` returns a Node HTTP server; started as a program, it listens on `127.0.0.1` at the port in `PORT` |

| Request | Answer |
|---|---|
| `GET /tools` | 200, the list of tools with `id` and `lent`, no borrower |
| `POST /loans` with `{"tool": "drill", "borrower": "Kim"}`, tool free | 201, `{"tool": "drill"}` |
| the same, tool already lent | 409, `{"error": "drill is already lent"}` |
| the same, tool not on the shelf | 404, `{"error": "unknown tool"}` |
| `POST /loans` with a body that is not valid | 400, `{"error": "tool and borrower are needed"}` |
| any other request | 404, `{"error": "not found"}` |

## Data flow

A request goes to the server (C2), which asks the shelf (C1). Only the shelf knows whether a tool is free. The
check and the change are one synchronous call, so two requests cannot both get the tool.

## Security

The server listens on loopback only. Its log holds the method, the path without the query, and the status code. Nothing from the query or the body.

## Decisions

| Id | Decision | Alternative | Why |
|---|---|---|---|
| D1 | Keep loans in memory | a file or a database | the card asks for no history |

## Requirement trace

| Requirement | Design elements | Work packages |
|---|---|---|
| REQ-001 | C1, C2 | WP-01, WP-02 |
| REQ-002 | C1, C2 | WP-01, WP-02 |
| REQ-003 | C2 | WP-02 |

## Work packages

| Id | Title | May write | Needs |
|---|---|---|---|
| WP-01 | Shelf | `src/shelf/**` | |
| WP-02 | HTTP server | `src/server/**` | WP-01 |

Tests live in `tests/**`.
