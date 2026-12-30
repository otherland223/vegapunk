// The rules of docs/IDENTITY.md that a program can check. Each one stands here because it was broken once.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../.."), read = (f: string) => readFileSync(join(ROOT, f), "utf8");
type Values = Record<string, string>;
const values = (css: string): Values => Object.fromEntries([...css.matchAll(/--([\w-]+):\s*([^;}]+)/g)].map((m) => [m[1], m[2].trim()]));
const css = read("cp/static/tokens.css").replace(/\/\*[\s\S]*?\*\//g, ""), blocks = [...css.matchAll(/(:root[^{]*)\{([^}]*)\}/g)], of = (dark: boolean) => values(blocks.filter((b) => dark || !b[1].includes("dark")).map((b) => b[2]).join(";"));
const LIGHT = of(false), DARK = of(true);
function shine(c: string): number {
  const h = c.length === 4 ? [...c.slice(1)].map((x) => x + x).join("") : c.slice(1); assert.match(h, /^[0-9a-f]{6}$/i, c);
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((v) => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b;
}
const contrast = (a: string, b: string) => { const [x, y] = [shine(a), shine(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
const TEXT: [string, string][] = [...["ink", "grey", "need"].flatMap((t) => ["ground", "paper", "soft"].map((g): [string, string] => [t, g])), ["ink", "need-g"], ["grey", "need-g"], ["need", "need-g"], ["act", "ground"], ["act", "paper"], ["act-on", "act"],
  ...["a", "b", "c", "d", "e", "f"].map((x): [string, string] => ["lab-on", `lab-${x}`])];

for (const [name, v] of [["light", LIGHT], ["dark", DARK]] as const) test(`every text can be read, ${name}`, () => {
  for (const [t, g] of TEXT) assert.ok(contrast(v[t], v[g]) >= 4.5, `--${t} on --${g} has ${contrast(v[t], v[g]).toFixed(1)} to 1, at least 4.5 is needed`);
  for (const g of ["ground", "paper"]) assert.ok(contrast(v.wall, v[g]) >= 3, `a wall cannot be seen on --${g}`);
});

/** What is wrong with a set of dark colours: there, brightness is rank. */
function glare(v: Values, light: Values): string[] {
  const bad: string[] = [], order = ["ink", "mark", "wall", "hair"];
  for (let i = 1; i < order.length; i++) if (shine(v[order[i]]) > shine(v[order[i - 1]]) * .75) bad.push(`--${order[i]} shines nearly as much as --${order[i - 1]}`);
  if (shine(v.act) >= shine(v.need)) bad.push("--act shines more than --need: what waits for a human comes first");
  if (contrast(v.ink, v.ground) > 13) bad.push("text is too bright for long reading");
  if (contrast(v.wall, v.ground) > 5.5) bad.push("walls shine");
  for (const w of Object.keys(light).filter((k) => /^w\d$/.test(k))) if (+v[w] >= +light[w]) bad.push(`--${w}: a bright line on dark looks thicker, so it must be thinner than in light`);
  return bad;
}
test("in dark, brightness is rank: text, then marks, then walls, then rules, and the signal before the action", () => {
  assert.deepEqual(glare(DARK, LIGHT), []);
  const before = { ...LIGHT, ink: "#f4f4f2", mark: "#f4f4f2", wall: "#f4f4f2", hair: "#43464a", act: "#9fd6ff", need: "#ff9c80", ground: "#1d1f21" };   // the version that was too bright
  assert.ok(glare(before, LIGHT).length >= 5, "the test does not find the old fault");
});

test("no wall and no line is drawn in the colour of the text", () => {
  const files = ["cp/static/style.css", "cp/static/draw.css", "cp/views/forms.css", ...readdirSync(join(ROOT, "cp/views"), { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => `cp/views/${d.name}/style.css`)];
  for (const f of files) for (const [, name, body] of read(f).matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if (/:hover|\.hov\b|^\s*\.nr\b/.test(name)) continue;   // under the pointer an edge may light up; .nr is a dotted line below a word
    assert.ok(!/(stroke|border[a-z-]*|outline):[^;]*var\(--ink\)/.test(body), `${f}: ${name.trim()} uses --ink for a line. Take --wall for an edge and --mark for a bar or a track`);
  }
});

test("the figures and the site have the same colours as the pages", () => {
  const py = read("assets/figures.py"), site = read("docs/site/index.html"), one = (n: string) => py.match(new RegExp(`"${n}": \\("([^"]+)", "([^"]+)"\\)`))!.slice(1, 3);
  for (const [fig, page] of [["ground", "ground"], ["surface", "paper"], ["raised", "soft"], ["line", "hair"], ["ink", "ink"], ["quiet", "grey"], ["edge", "wall"], ["mark", "mark"], ["signal", "need"]]) {
    const same = (c: string) => shine(c).toFixed(4); assert.deepEqual(one(fig).map(same), [DARK[page], LIGHT[page]].map(same), `assets/figures.py: ${fig} is not --${page}`);
  }
  const roots = [...site.matchAll(/:root\{([^}]*)\}/g)].map((m) => values(m[1])); assert.equal(roots.length, 2);
  for (const [i, v] of [LIGHT, DARK].entries()) for (const k of ["ground", "paper", "soft", "hair", "ink", "wall", "grey", "act"]) assert.equal(roots[i][k], v[k], `docs/site/index.html: --${k}`);
});

test("in the figures the human keeps the signal colour in dark, and the core is no white area", () => {
  for (const f of readdirSync(join(ROOT, "assets")).filter((x) => x.endsWith(".svg") && !x.startsWith("vegapunk-"))) {
    const dark = read(`assets/${f}`).split("prefers-color-scheme:dark){")[1] || "", last = (c: string) => [...dark.matchAll(new RegExp(`\\.${c}(?=[,{])[^{}]*\\{[^}]*?(?:fill|stroke):(#[0-9a-f]+)`, "g"))].pop()?.[1];
    for (const c of ["ir", "lr", "you"]) assert.equal(last(c), DARK.need, `${f}: .${c}`);
    assert.ok(shine(last("core")!) < .15, `${f}: the core shines`);
  }
});

/** The figures of the finished start page, and what is wrong with them. */
function siteFigures(page: string): { names: string[]; bad: string[] } {
  const figs = [...page.matchAll(/<svg [^>]*id="([\w-]+)" class="fig[^>]*>[\s\S]*?<\/svg>/g)], bad: string[] = [];
  for (const [, src] of page.matchAll(/(?:src|srcset)="([^"]+\.svg)"/g)) bad.push(`${src} is an image: it cannot load the font of the page`);
  for (const [svg, id] of figs) {
    const fonts = [...svg.matchAll(/font(?:-family)?:([^;}"]+)|font-family="([^"]+)"/g)].map((m) => (m[1] ?? m[2]).trim());
    if (!fonts.length || fonts.some((f) => f !== "inherit")) bad.push(`${id} has a font of its own: ${fonts}`);
    for (const k of ["title", "desc"]) if (!svg.includes(`<${k} id="${id}-${k}">`)) bad.push(`${id} has no ${k}`);
  }
  const ids = [...page.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]);
  for (const id of new Set(ids)) if (ids.filter((x) => x === id).length > 1) bad.push(`the id ${id} stands twice`);
  return { names: figs.map((m) => m[1]), bad };
}
test("the site starts with the same figure as the README, and its figures have the font of the page", () => {
  const page = execFileSync("python3", [join(ROOT, "docs/site/figures.py")], { encoding: "utf8" }), { names, bad } = siteFigures(page);
  const first = read("README.md").match(/<img src="assets\/(?!vegapunk-)([\w-]+)\.(?:svg|png)"/)![1];
  assert.deepEqual(names.slice(0, 2), [first, `${first}-phone`], "the first picture of docs/site/index.html is not the first one of README.md");
  assert.ok(page.indexOf('class="fig') < page.indexOf("<img"), "a screenshot stands before the first figure"); assert.deepEqual(bad, []);
  const before = '<img src="img/core-and-teams.svg"><svg id="x" class="fig"><style>text{font-family:system-ui,sans-serif}</style></svg>';   // the page that looked old
  assert.ok(siteFigures(before).bad.length >= 2, "the test does not find the old fault");
});
