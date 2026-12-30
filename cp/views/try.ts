// Shows and checks a visualization while you draw it:  node cp/views/try.ts <folder> [where to write]
// The styles are those of the site, in the same order, and the drawing stands in the same elements.
// It writes light.html and dark.html with every fixed case in every size and prints the complaints of the test. It opens no port.
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { inside, within } from "../lib/inside.ts";
import { check, fitting } from "../lib/viewcheck.ts";
import { CASES_OF } from "./cases.ts";
import { esc, SIZES, type Draw } from "./kit.ts";

const HERE = import.meta.dirname, name = process.argv[2]; if (!name) { console.error("node cp/views/try.ts <folder> [where to write]"); process.exit(2); }
const dir = name.includes("/") ? resolve(name) : join(HERE, name), to = process.argv[3] ? resolve(process.argv[3]) : mkdtempSync(join(tmpdir(), "view-")), bad = await check(dir, CASES_OF);
console.log(bad.length ? `${bad.length} complaints\n${bad.slice(0, 60).join("\n")}` : "It holds the interface.");
const read = (f: string) => { try { return readFileSync(f, "utf8"); } catch { return ""; } }, css = `${read(join(HERE, "../static/tokens.css")).replaceAll("/static/", `file://${join(HERE, "../static")}/`)}\n${read(join(HERE, "../static/draw.css"))}\n${read(join(HERE, "../static/style.css"))}\n${within("try", read(join(dir, "style.css")))}\nbody{margin:24px}h2{margin:32px 0 8px}.view.try{padding:0;min-height:0}.draw svg.on.on{outline:1px dashed var(--hair);display:block;width:auto;max-width:none;max-height:none}`;
const draw: Draw | null = await import(join(dir, "draw.ts")).then((m) => m.default, () => null); mkdirSync(to, { recursive: true });
for (const theme of ["light", "dark"]) { const parts: string[] = [];
  if (draw) for (const [k, s] of [...Object.entries(CASES_OF), ["today, stopped", { ...CASES_OF.today, stopped: true }] as const]) for (const z of SIZES) try { const d = fitting(draw, s, { ...z, id: `${parts.length}-` }, css);
    parts.push(`<section id="${esc(`${k}-${z.name}`.replace(/[^a-z0-9]+/gi, "-"))}"><h2>${esc(k)}, ${z.name}, ${z.w} x ${Math.round(d.h)}</h2><div class="view try"><div class="draw${s.stopped ? " halt" : ""}"><svg class="on ${z.name}" width="${z.w}" height="${Math.ceil(d.h)}" viewBox="0 0 ${z.w} ${Math.ceil(d.h)}">${inside("try", d.svg)}</svg></div></div></section>`); } catch (e) { parts.push(`<h2>${esc(k)}, ${z.name}: ${esc((e as Error).message)}</h2>`); }
  writeFileSync(join(to, `${theme}.html`), `<!doctype html><html lang="en" data-theme="${theme}"><meta charset="utf-8"><title>${esc(name)}, ${theme}</title><style>${css}</style>${parts.join("\n")}</html>`); }
console.log(`${to}/light.html\n${to}/dark.html`); process.exit(bad.length ? 1 : 0);
