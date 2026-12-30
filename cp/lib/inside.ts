// The wall between the page and a drawing. Both name their classes freely, so the frame gives every class of a view the prefix d-, in the
// drawing and in its style.css. No rule of the page then meets a part of a drawing. The rules of a view hold only inside .view-<name>, which
// is the drawing itself without the marks on top. The page (lib/catalog.ts) and views/try.ts both go through here.
export const SHARED = new Set(["need", "run", "sel", "off", "turns", "flows", "beats", "laba", "labb", "labc", "labd", "labe", "labf", "teampast", "teamnow", "teamlater", "teamsign"]);   // the words of the frame itself, static/draw.css
const own = (c: string) => (SHARED.has(c) ? c : `d-${c}`);
export const inside = (id: string, svg: string) => `<g class="view-${id}" aria-hidden="true">${svg.replace(/<[a-zA-Z](?:[^>"']|"[^"]*"|'[^']*')*>/g, (tag) => tag.replace(/(\sclass\s*=\s*)(?:"([^"]*)"|'([^']*)')/g, (_, k, a, b) => `${k}"${(a ?? b).split(/\s+/).filter(Boolean).map(own).join(" ")}"`))}</g>`;
export const within = (id: string, css: string) => `.view-${id}{\n${css.replace(/\/\*[^]*?\*\//g, " ").replace(/"[^"\n]*"|'[^'\n]*'|\.(-?[_a-zA-Z][\w-]*)/g, (all, c) => (c ? `.${own(c)}` : all))}\n}`;
