// The visualizations in cp/views: each folder with a view.toml is one. They are found by their folder; there is no list to maintain.
// The page draws them here, puts the marks on top and refuses what a drawing may not hold. A broken view never breaks the page.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { esc } from "./html.ts";
import { SIZES, studies, teamsSay, type Draw, type Size, type State, type Study } from "../views/kit.ts";
import { inside, within } from "./inside.ts";
import { checkCode, fitting, toml, unsafe, type Info } from "./viewcheck.ts";

export const ROOT = process.env.FACTORY_CP_VIEWS || join(dirname(fileURLToPath(import.meta.url)), "..", "views");   // another folder: for the tests
export const folders = (root = ROOT) => (existsSync(root) ? readdirSync(root, { withFileTypes: true }) : []).filter((d) => d.isDirectory() && /^[a-z][a-z0-9-]{0,30}$/.test(d.name) && existsSync(join(root, d.name, "view.toml"))).map((d) => ({ id: d.name, dir: join(root, d.name) })).sort((a, b) => (a.id < b.id ? -1 : 1));
export type View = Info & { id: string; css: string; draw: Draw | null; why: string; tells: Record<string, "yes" | "room"> };   // why: what keeps it out, "" when nothing does
const words = (s = "") => s.split(/\s+/).filter(Boolean);
export async function load(root: string): Promise<Record<string, View>> {
  const out: Record<string, View> = {};
  for (const f of folders(root)) {
    const t = toml(readFileSync(join(f.dir, "view.toml"), "utf8")); if (t.shown === "no") continue;   // taken out, with its reason beside it. The folder stays, and its test and try.ts still work
    const css = join(f.dir, "style.css"); let draw: Draw | null = null, why = checkCode(f.dir)[0] || "";   // code that breaks a rule is not even loaded
    if (!why) try { draw = (await import(join(f.dir, "draw.ts"))).default ?? null; if (typeof draw !== "function") { draw = null; why = "code: draw.ts has no default function"; } } catch (e) { why = `code: ${(e as Error).message.split("\n")[0]}`; } if (why) console.error(`view ${f.id} left out: ${why}`);
    out[f.id] = { id: f.id, name: t.name || f.id, what: t.what || "", shows: t.shows || "", lacks: t.lacks || "", tells: Object.fromEntries([...words(t.carries).map((k) => [k, "yes" as const]), ...words(t.room).map((k) => [k, "room" as const])]), css: !why && existsSync(css) ? readFileSync(css, "utf8") : "", draw, why };
  }
  return out;
}
export const VIEWS = await load(ROOT);
// What a browser without a choice of its own shows: the start page, and the tabs beside it. This is the only place that says so.
export const START = { first: "tracks", tabs: ["stages", "metro-map", "ground-floor", "theatre"] };
export const pick = (id: string, all = VIEWS) => (Object.hasOwn(all, id) && all[id].draw ? id : all[START.first]?.draw ? START.first : Object.keys(all).find((k) => all[k].draw) || "");
// The few views that stand as tabs on Home: the one it starts with, then the favourites in the order of the catalog.
export const MOST = 5;
export type Choice = { first: string; tabs: string[]; lost: string[] };   // lost: chosen, but left out now
export function choice(first = "", favourites = "", all = VIEWS): Choice {
  const said = favourites === "" ? START.tabs : favourites.split("."), good = (id: string) => Object.hasOwn(all, id) && !!all[id].draw, one = good(first) ? first : pick(first, all);
  return { first: one, tabs: [...new Set([...(one ? [one] : []), ...Object.keys(all).filter((id) => said.includes(id) && good(id))])].slice(0, MOST), lost: [...new Set([first, ...said])].filter((id) => Object.hasOwn(all, id) && !good(id)) };
}
// one file for all; the rules of a view hold only inside its own drawing
export const styles = (only = "") => Object.values(VIEWS).filter((v) => v.css && (!only || v.id === only)).map((v) => within(v.id, v.css)).join("\n");

const at = (z: (typeof SIZES)[number], id: string): Size => ({ ...z, id: `${id}-${z.name}-` });
export function drawing(v: View, s: State, size: Size): { h: number; label: string; svg: string; marks: ReturnType<Draw>["marks"]; doors?: ReturnType<Draw>["doors"] } | null {
  try { const d = fitting(v.draw!, s, size, v.css), bad = unsafe(d.svg); if (bad.length || !(d.h > 0)) throw new Error(bad[0] || "no height"); return d; } catch (e) { console.error(`view ${v.id}: ${(e as Error).message}`); return null; }
}
const SAY = { wait: "waits for you", run: "running", rest: "idle", done: "finished", ended: "ended early" }, state = (x: Study) => (x.after && x.state !== "done" ? `replaced by ${x.after}` : SAY[x.state]);
// slug: how the address names the lab of a drawing, "" when it has no page. A lab that stands twice in a drawing has one slug
export function place(v: View, s: State, href: (id: string) => string, key: (id: string) => string, slug: (name: string) => string = () => ""): string {   // on the home page: the drawing for each width, with its marks
  const all = new Map(studies(s).map((x) => [x.id, x])), labs = new Map(s.labs.map((l) => [`lab:${l.key}`, { name: l.name, slug: slug(l.name) }])), home = new Map(s.labs.flatMap((l) => l.studies.map((x) => [x.id, slug(l.name)])));
  const one = (name: string) => { const z = SIZES.find((x) => x.name === name)!, d = drawing(v, s, at(z, v.id)); if (!d) return ""; const seen = new Set<string>(), door = new Map((d.doors || []).map((q) => [q.id, `${q.x.toFixed(1)} ${q.y.toFixed(1)} ${q.lane.toFixed(1)}`]));
    // a study that waits is reached at its question, any other one at its place; the second mark of a study is for the pointer alone
    const marks = d.marks.filter((m) => all.has(m.id)), plates = d.marks.filter((m) => labs.get(m.id)?.slug), main = (m: (typeof marks)[number]) => (all.get(m.id)!.state === "wait" ? "question" : "study") === m.what;
    // the order of the marks is the way through them by keyboard
    const link = (m: (typeof marks)[number]) => { const x = all.get(m.id)!, first = main(m) && !seen.has(m.id); if (first) seen.add(m.id);
      return `<a class="mark ${x.state === "wait" ? "need" : x.state}" href="${esc(href(x.id))}" data-in="${esc(home.get(x.id) || "")}" data-study="${esc(x.id)}" data-code="${esc(key(x.id))}"${first && door.has(x.id) ? ` data-door="${door.get(x.id)}"` : ""}${first ? ` aria-label="${esc(`${x.code}${x.short ? ` ${x.short}` : ""}, ${state(x)}${x.teams ? `, ${teamsSay(x)}` : ""}${x.question?.text ? `: ${x.question.text}` : ""}`)}"` : ' tabindex="-1" aria-hidden="true"'}><rect x="${m.x}" y="${m.y}" width="${m.w}" height="${m.h}"/></a>`; };   // no <title>: the strip above the picture says it (facts.ts)
    const named = new Set<string>(), lab = (m: (typeof marks)[number]) => { const l = labs.get(m.id)!, again = named.has(l.slug); named.add(l.slug); return `<a class="mark plate1" href="/?lab=${esc(encodeURIComponent(l.slug))}" data-study="lab:${esc(l.slug)}" data-code="" data-in="${esc(l.slug)}"${again ? ' tabindex="-1" aria-hidden="true"' : ` aria-label="${esc(`${l.name}, show this lab`)}"`}><rect x="${m.x}" y="${m.y}" width="${m.w}" height="${m.h}"/></a>`; };
    return `<svg class="${name}" viewBox="0 0 ${z.w} ${Math.ceil(d.h)}" role="group" aria-label="${esc(d.label)}">${inside(v.id, d.svg.replace(/ data-for="(lab:[^"]*)"/g, (_, k) => ` data-for="lab:${esc(labs.get(k)?.slug || "")}"`))}${plates.map(lab).join("")}${marks.map(link).join("")}</svg>`; };
  const h = ["broad", "wide", "mid", "slim"].map(one).join(""); return h ? `<div class="draw${s.stopped ? " halt" : ""}">${h}</div>` : "";
}
export function preview(v: View, s: State): string {   // small and only to look at
  const z = SIZES.find((x) => x.name === "wide")!, d = v.draw && drawing(v, s, at(z, `p-${v.id}`)); return d ? `<div class="draw${s.stopped ? " halt" : ""}"><svg viewBox="0 0 ${z.w} ${Math.ceil(d.h)}" role="img" aria-label="${esc(d.label)}">${inside(v.id, d.svg)}</svg></div>` : `<p class="none">Left out: ${esc(v.why || "it stopped with an error")}</p>`;
}
// the picture to keep, 2400 x 1350. s comes without topics, questions and answers (veil in state.ts)
export function keep(v: View, s: State, css: string, dark: boolean): string {
  const z = SIZES.find((x) => x.name === "large")!, d = s.labs.length ? drawing(v, s, at(z, v.id)) : null; if (!d) return "";
  return `<svg class="draw${s.stopped ? " halt" : ""}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" width="2400" height="1350"${dark ? ' data-theme="dark"' : ""}><style>${`${css}\ntext{font-family:var(--font)}\n${styles(v.id)}`.replace(/\/\*[^]*?\*\//g, "").replace(/<\//g, "").replace(/&/g, "&amp;").replace(/</g, "&lt;")}</style><rect width="1600" height="900" fill="var(--paper)"/><g transform="translate(0 ${((900 - d.h) / 2).toFixed(1)})">${inside(v.id, d.svg.replace(/ data-for="[^"]*"/g, ""))}</g></svg>`;
}
