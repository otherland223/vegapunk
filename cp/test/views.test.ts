// Every visualization in cp/views holds the interface, in all fixed cases and sizes; a bad one is found out.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { folders, START, VIEWS } from "../lib/catalog.ts";
import { air, boxes, check, read, toml } from "../lib/viewcheck.ts";
import { carries, KINDS } from "../lib/carries.ts";
import { CASES_OF } from "../views/cases.ts";
import { studies, text, wide } from "../views/kit.ts";

const HERE = dirname(fileURLToPath(import.meta.url));
const some = (xs: string[]) => `${xs.length} complaints\n${xs.slice(0, 40).join("\n")}`;

test("the fixed cases are what they say", () => {
  const n = (k: string) => { const s = CASES_OF[k], xs = studies(s); return [s.labs.length, xs.length - s.outside.length, s.waiting.length, s.running.length]; };
  assert.deepEqual(n("today"), [5, 18, 3, 2]); assert.deepEqual(n("worn, five wait"), [5, 19, 5, 0]); assert.deepEqual(n("nothing waits").slice(2), [0, 5]); assert.deepEqual(n("12 wait, 5 run"), [6, 45, 12, 5]); assert.deepEqual(n("9 labs, 60 studies"), [9, 60, 6, 3]); assert.deepEqual(n("projects of teams"), [5, 6, 2, 2]); assert.deepEqual(n("no labs"), [0, 0, 0, 0]);
  for (const s of Object.values(CASES_OF)) assert.equal(new Set(studies(s).map((x) => x.id)).size, studies(s).length);
});
for (const f of folders()) test(`the visualization ${f.id} holds the interface`, async () => { const bad = await check(f.dir, CASES_OF); assert.equal(bad.length, 0, some(bad)); });

for (const v of Object.values(VIEWS)) test(`the view ${v.id} tells what its view.toml says, and nothing else`, () => {
  const was = carries(v.draw!, v.css, [CASES_OF.today, CASES_OF["worn, five wait"], CASES_OF["projects of teams"], CASES_OF["9 labs, 60 studies"]]);
  assert.deepEqual(Object.fromEntries(KINDS.map((k) => [k.key, v.tells[k.key] || "no"])), was, `write carries and room of ${v.id}/view.toml like this`);
});
test("a view that is taken out says why, and is not in the catalog while its folder stays", () => {
  const all = folders().map((f) => ({ id: f.id, t: toml(readFileSync(join(f.dir, "view.toml"), "utf8")) })), out = all.filter((v) => v.t.shown === "no");
  assert.ok(out.length > 0 && out.length < all.length);
  for (const v of all) assert.ok(v.t.shown === undefined || v.t.shown === "no", `${v.id}: shown can only be "no"`);
  for (const v of out) assert.ok((v.t.reason || "").length > 20, `${v.id} gives no reason`);
  assert.deepEqual(Object.keys(VIEWS).sort(), all.filter((v) => v.t.shown !== "no").map((v) => v.id).sort());
  for (const id of [START.first, ...START.tabs]) assert.ok(VIEWS[id]?.draw, `${id} is a tab, but not in the catalog`);
});

test("the smallest visualization passes", async () => { const bad = await check(join(HERE, "plain-view"), CASES_OF); assert.equal(bad.length, 0, some(bad)); });
test("names need air: between two on one line, and to the edge of a box that can be seen", () => {
  const css = ".shed{fill:var(--paper);stroke:var(--ink)}.need .tag{fill:var(--c)}.tint{fill:var(--s-l)}.no{fill:none;stroke:none}", w = wide("Small", 12), at = (svg: string) => air(read(svg).words, boxes(svg, css)), pair = (gap: number, dy = 0) => at(text(10, 40, "Small", { size: 12 }) + text(10 + w + gap, 40 + dy, "test", { size: 12 }));
  assert.match(pair(3)[0], /"Small" and "test" are 3\.0 px apart, they need 4\.0/); assert.match(pair(-0.5)[0], /apart/); assert.deepEqual(pair(4), []); assert.deepEqual(pair(0, 14), [], "another line");
  const boxed = (cls: string, side: number, over = 6, g = "") => at(`<g class="${g}" transform="translate(5 5)"><rect class="${cls}" x="10" y="${20 - over}" width="${(w + side + 4).toFixed(1)}" height="30"/>${text(14, 20 + 12 * 0.72, "Small", { size: 12 })}</g>`);
  assert.match(boxed("shed", 1)[0], /"Small" is 1\.\d px from the right edge of its box, it needs 2\.0/); assert.deepEqual(boxed("shed", 2), []); assert.match(boxed("shed", 5, 1)[0], /upper edge/); assert.match(boxed("shed", -3)[0], /right edge of a box runs through "Small"/);
  assert.match(boxed("tag", 1, 6, "need")[0], /right edge/); assert.deepEqual(boxed("tint", 1), [], "a tint only clears the ground"); assert.deepEqual(boxed("no", 1), []);
  assert.deepEqual(at(`<rect class="shed" x="0" y="0" width="${w + 5}" height="40"/><rect class="shed" x="-20" y="-20" width="200" height="100"/>${text(4, 20, "Small", { size: 12 })}`), [], "an edge under another box is not seen");
});
test("a bad visualization is found out, fault by fault", async () => {
  const bad = await check(join(HERE, "bad-view"), CASES_OF), all = bad.join("\n");
  for (const x of [/README\.md is missing/, /shows is missing/, /imports node:fs/, /uses fetch/, /names the stage|Is it new\?/, /css: a colour/, /css: size, weight or place/, /choosing a study changes transform/, /the second time/, /label .* is empty/, /<a> is not allowed/, /handlers and roles/, /only 704 are there/, /a fixed colour/, /does not start with size\.id/, /smaller than 12/, /is cut$/m, /cut by the edge/, /overlap/, /lie on each other/, /the study \w+ is not there/, /the question of \w+ is not there/, /does not wait, but has the class need/, /runs, but has no part/, /cannot be read/, /the lab .* is not named/, /factory is stopped/]) assert.match(all, x);
});
