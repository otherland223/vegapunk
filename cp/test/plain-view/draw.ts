import { codeText, codeWide, headline, text, wide, wrap, type Draw, type Mark, type Study } from "../kit.ts";

const wideOf = (x: Study) => Math.max(46, codeWide(x, 13) + 10);
const draw: Draw = (s, { w, phone }) => {
  const marks: Mark[] = [], head = headline(s), left = phone ? 0 : 200, row = 28, top0 = wrap(`${head.waits}. ${head.runs}.`, w, 17, 700); let svg = top0.map((t, i) => text(0, 18 + i * 22, t, { size: 17, weight: 700 })).join(""), y = 18 + top0.length * 22;
  const box = (id: string, what: Mark["what"], label: string | Study, x: number) => { const w = typeof label === "string" ? 46 : wideOf(label); marks.push({ id, what, x, y, w, h: 24 }); return `<rect class="box" x="${x}" y="${y}" width="${w}" height="24"/>${typeof label === "string" ? text(x + 23, y + 17, label, { weight: 700, anchor: "middle" }) : codeText(x + w / 2, y + 17, label, { weight: 700, anchor: "middle" })}`; };
  for (const l of [...s.labs, ...(s.outside.length ? [{ name: "Outside", note: "", stages: [{ name: "", sign: "" }], studies: s.outside }] : [])]) {
    const name = wrap(`${l.name}${l.note ? `, ${l.note}` : ""}`, (phone ? w : left) - 10, 13, 700), top = y; svg += name.map((t, i) => text(0, y + 17 + i * 16, t, { weight: 700 })).join("");
    if (phone) y += name.length * 16 + 8; let x = left;
    l.stages.forEach((g, i) => { const xs = l.studies.filter((x) => x.stage === i); if (!xs.length) return; const n = wide(g.name, 12) + 8; if (x > left && x + n + 110 > w) { x = left; y += row; } svg += text(x, y + 17, g.name, { size: 12 }); x += n;
      for (const p of xs) { const b = wideOf(p) + 2, k = b + (p.state === "wait" ? 48 : 2); if (x + k > w) { x = left; y += row; } svg += `<g data-for="${p.id}" class="${p.state === "wait" ? "need" : p.state}">${box(p.id, "study", p, x)}${p.state === "wait" ? box(p.id, "question", "?", x + b) : ""}</g>`; x += k; } x += 8; });
    y = Math.max(y + row, top + name.length * 16 + 10);
  }
  return { h: y + 4, label: `${head.waits}. ${head.runs}.`, svg, marks };
};
export default draw;
