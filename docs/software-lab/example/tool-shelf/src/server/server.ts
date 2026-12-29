import { createServer } from "node:http";
import type { IncomingMessage, Server } from "node:http";
import { Shelf } from "../shelf/shelf.ts";

type Answer = [status: number, body: unknown];

async function readLoan(req: IncomingMessage): Promise<{ tool: string; borrower: string } | null> {
  let text = "";
  for await (const chunk of req) text += chunk;
  try {
    const loan = JSON.parse(text);
    return typeof loan?.tool === "string" && typeof loan?.borrower === "string" ? loan : null;
  } catch {
    return null;
  }
}

async function answer(shelf: Shelf, req: IncomingMessage): Promise<Answer> {
  if (req.method === "GET" && req.url === "/tools") return [200, shelf.list()];
  if (req.method === "POST" && req.url === "/loans") {
    const loan = await readLoan(req);
    if (!loan) return [400, { error: "tool and borrower are needed" }];
    const result = shelf.lend(loan.tool, loan.borrower);
    if (result === "taken") return [409, { error: `${loan.tool} is already lent` }];
    if (result === "unknown") return [404, { error: "unknown tool" }];
    return [201, { tool: loan.tool }];
  }
  return [404, { error: "not found" }];
}

export function createApp(shelf: Shelf): Server {
  return createServer(async (req, res) => {
    const [status, body] = await answer(shelf, req);
    const path = (req.url ?? "").split("?")[0]; // a query can hold anything, also a name
    console.log(req.method, path, status);
    res.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(body));
  });
}

if (import.meta.main) {
  createApp(new Shelf(["drill", "saw", "ladder"])).listen(Number(process.env.PORT ?? 8080), "127.0.0.1");
}
