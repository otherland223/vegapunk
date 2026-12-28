// The wall between the page and a drawing: neither can style the other, whatever names both use.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { inside, SHARED, within } from "../lib/inside.ts";

const css = readFileSync(join(import.meta.dirname, "../static/style.css"), "utf8").replace(/\/\*[^]*?\*\//g, "");
test("a class of a view gets its own name in the drawing and in its style", () => {
  assert.equal(inside("x", `<g class="say  need" data-for="a"><text class='bar'>class=&#34;say&#34; .say</text></g>`), `<g class="view-x" aria-hidden="true"><g class="d-say need" data-for="a"><text class="d-bar">class=&#34;say&#34; .say</text></g></g>`);
  assert.equal(within("x", `/* .no */& { --a: .5 }\n.need .say:hover, .x-1.sel { stroke-width: 1.5; fill: url(#ab) }`).replace(/\s+/g, " "), ".view-x{ & { --a: .5 } .need .d-say:hover, .d-x-1.sel { stroke-width: 1.5; fill: url(#ab) } }");
});
test("no rule of the page reaches a part of a drawing", () => {
  assert.ok(!/\.(d|view)-[a-z]/.test(css), "the names of drawings are free");
  for (const m of css.matchAll(/([^{}]+)\{/g)) for (const one of m[1].split(",").map((x) => x.trim())) {
    if (/^@|^\d|^(from|to)$/.test(one)) continue; const parts = one.split(/[\s>~+]+/), last = parts.at(-1)!;
    if (/^(g|path|rect|circle|ellipse|line|polyline|polygon|text|tspan|pattern)\b/.test(last)) assert.ok(parts.length > 1 && !/^\.(view|left|frame|draw|shot)\b/.test(parts.at(-2)!), `${one} would paint a drawing`);
  }
  assert.ok([...SHARED].every((x) => /^[a-z]+$/.test(x)));
});
