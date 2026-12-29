import { test } from "node:test";
import assert from "node:assert/strict";
import { Shelf } from "../src/shelf/shelf.ts";

test("WP-01 REQ-001 lends a free tool", () => {
  const shelf = new Shelf(["drill", "saw"]);
  assert.equal(shelf.lend("drill", "Kim"), "lent");
  assert.deepEqual(shelf.list(), [{ id: "drill", lent: true }, { id: "saw", lent: false }]);
});

test("WP-01 REQ-002 keeps the first loan when a tool is asked for twice", () => {
  const shelf = new Shelf(["drill"]);
  shelf.lend("drill", "Kim");
  assert.equal(shelf.lend("drill", "Robin"), "taken");
  assert.equal(shelf.borrower("drill"), "Kim");
});
