import { test } from "node:test";
import type { TestContext } from "node:test";
import assert from "node:assert/strict";
import type { AddressInfo } from "node:net";
import { Shelf } from "../src/shelf/shelf.ts";
import { createApp } from "../src/server/server.ts";

async function start(t: TestContext) {
  const app = createApp(new Shelf(["drill", "saw"]));
  await new Promise<void>((done) => app.listen(0, "127.0.0.1", () => done()));
  t.after(() => app.close());
  const base = `http://127.0.0.1:${(app.address() as AddressInfo).port}`;
  const post = (body: string) => fetch(`${base}/loans`, { method: "POST", body });
  return { base, post, lend: (tool: string, borrower: string) => post(JSON.stringify({ tool, borrower })) };
}

test("REQ-001 a free tool is lent over HTTP and shown as lent", async (t) => {
  const { base, lend } = await start(t);
  const answer = await lend("drill", "Kim");
  assert.equal(answer.status, 201);
  assert.deepEqual(await answer.json(), { tool: "drill" });
  const tools = await (await fetch(`${base}/tools`)).json();
  assert.deepEqual(tools, [{ id: "drill", lent: true }, { id: "saw", lent: false }]);
});

test("REQ-002 a second loan gets 409 and names the tool", async (t) => {
  const { lend } = await start(t);
  await lend("drill", "Kim");
  const answer = await lend("drill", "Robin");
  assert.equal(answer.status, 409);
  assert.deepEqual(await answer.json(), { error: "drill is already lent" });
});

test("WP-02 answers 404 for an unknown tool or path and 400 for a bad body", async (t) => {
  const { base, post, lend } = await start(t);
  assert.equal((await lend("anvil", "Kim")).status, 404);
  assert.equal((await fetch(`${base}/nothing`)).status, 404);
  assert.equal((await post("not json")).status, 400);
  assert.equal((await post("null")).status, 400);
});
