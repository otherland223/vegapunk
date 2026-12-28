// The metro map on a phone, like the line map inside a train: the stations stand below each other, the studies run down,
// and the red lines leave to the right, where one trunk leads up to you.
import { headline, longest, n, text, wide, wrap, type Lab, type Mark, type State, type Study } from "../kit.ts";
import { AIR, circle, isLive, line, man, nets, plate, says, status, tasks, waits } from "./parts.ts";

export function phone(s: State, W: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], head = headline(s), by = new Map(s.labs.flatMap((l) => l.studies).map((x) => [x.id, x])), list = s.waiting.map((i) => by.get(i)!).filter(Boolean), many = list.length > 0;
  let y = 0, body = "", red = "", over = "", casing = "";
  body += line(0, 17, [[`${head.waits}.`, many ? "waits" : ""]], 19) + line(0, 41, [[`${head.runs}.`, s.running.length && !s.stopped ? "runs" : ""]], 19); y = 58;
  const R = 32, xYou = W - R - 4, yYou = y + R, bus = W - 5;
  const N = waits(list, s, 0, 0, y, W - 2 * R - 26, true); marks.push(...N.marks); body += N.svg; if (!many) body += text(0, yYou + 4, s.labs.length ? "Nothing to decide" : "No lab yet. The first one gets its line here.", { size: 12.5, cls: "soft" });
  const you = `<g class="${many ? "need" : ""}">${circle(xYou, yYou, R, "you")}${circle(xYou, yYou, R - 5, "you2")}${man(xYou, yYou + 1, 23)}${text(xYou, yYou + 17, "You", { size: 16, weight: 700, anchor: "middle", cls: "name" })}</g>`;
  y = Math.max(N.h, yYou + R) + 16; if (s.labs.length) { body += text(0, y + 10, "Every line is a study. Every loop is one time", { size: 12.5, cls: "soft" }) + text(0, y + 26, "sent back. Under the lines stand the answers.", { size: 12.5, cls: "soft" }); y += 46; }
  const reds: { y: number; k: number }[] = [];
  for (const net of nets(s)) {
    const left = Math.min(98, Math.max(56, longest(net.stages.flatMap((q) => wrap(q.name, 92, 12.5)), 12.5) + 8)), names = net.stages.map((q) => wrap(q.name, left - 6, 12.5)), all = net.labs.flatMap((l) => l.studies), pitch = Math.max(27, longest(all.map((x) => x.code), 12, 700) + 4, longest(all.filter(isLive).map((x) => x.code), 12, 700) + 5.2), per = Math.max(1, Math.floor((W - 18 - left - 6) / pitch));
    // blocks: as many labs side by side as there is room; a lab with more studies goes on in the next block
    type Part = { l: Lab; xs: Study[]; more: boolean }; const blocks: Part[][] = [[]]; const used = () => blocks[blocks.length - 1].reduce((a, p) => a + Math.max(p.xs.length, 1), 0), rank = (x: Study) => (x.state === "wait" ? 3 : x.state === "run" ? 2 : x.state === "done" ? 0 : 1);
    for (const l of net.labs) { const xs = l.studies.map((x, i) => ({ x, i })).sort((a, b) => rank(a.x) - rank(b.x) || b.x.stage - a.x.stage || a.i - b.i).map((q) => q.x); if (used() && used() + Math.max(1, xs.length) > per) blocks.push([]); let i = 0; do { if (used() >= per) blocks.push([]); const k = per - used(); blocks[blocks.length - 1].push({ l, xs: xs.slice(i, i + k), more: i > 0 }); i += k; } while (i < xs.length); }
    for (const b of blocks) {
      // names of the labs, each over its first line
      let c = 0; const at = b.map((p) => { const x = left + 14 + c * pitch; c += Math.max(p.xs.length, 1); return x; }), rows = b.map((p, i) => { const t = p.more ? "goes on" : [p.l.note, ...status(p.l)].filter(Boolean).join(", "), w = wide(p.l.name, 13, 700), one = w + 8 + wide(t, 12) <= W - 14; return { p, t, w, one, x: at[i] - 10, h: one ? 18 : 33 }; });
      const yCode = y + rows.reduce((a, r) => a + r.h, 0) + 2; let ny = y;
      rows.forEach((r, i) => { const full = r.one ? r.w + 8 + wide(r.t, 12) : Math.max(r.w, wide(r.t, 12)), x = Math.max(0, Math.min(r.x, W - 14 - full)), k = Math.max(r.p.xs.length, 1), a = at[i] - 11, z = at[i] + (k - 1) * pitch + 11;
        body += `<path class="brace" d="M${n(a)} ${n(ny + 17)}V${n(yCode)}H${n(z)}v4"/>`;
        over += `<rect class="back" x="${n(x - 2)}" y="${n(ny + 1)}" width="${n(full + 4)}" height="${r.one ? 16 : 31}"/>${text(x, ny + 13, r.p.l.name, { size: 13, weight: 700 })}${r.t ? (r.one ? text(x + r.w + 8, ny + 13, r.t, { size: 12, cls: "soft" }) : text(x, ny + 28, r.t, { size: 12, cls: "soft" })) : ""}`; ny += r.h; });
      const y0 = yCode + 27, H = 29, Y = net.stages.map((_, i) => y0 + 32 + i * H), end = net.stages.length - 1, x1 = left + 14, x2 = left + 14 + (c - 1) * pitch;
      body += `<rect class="${s.stopped ? "off" : "band"}" x="${n(x1 - 10)}" y="${n(y0 - 2)}" width="${n(x2 - x1 + 20)}" height="5"/>`;
      names.forEach((l, i) => { l.forEach((t, j) => (body += text(left - 4, Y[i] + 4.4 + (j - (l.length - 1) / 2) * 13, t, { size: 12.5, anchor: "end", weight: i === end ? 700 : 500 }))); body += `<rect class="cap" x="${n(x1 - 8)}" y="${n(Y[i] - 4.5)}" width="${n(x2 - x1 + 19)}" height="9" rx="4.5"/>`; });
      const out: Study[] = [], hold = new Map<number, number[]>();
      b.forEach((p, i) => p.xs.forEach((x, j) => { const px = at[i] + j * pitch, py = Y[x.stage], live = isLive(x);
        let q = live ? plate(px - Math.max(pitch - 1, wide(x.code, 12, 700) + 4.4) / 2, yCode + 5, Math.max(pitch - 1, wide(x.code, 12, 700) + 4.4), 18) + text(px, yCode + 18.4, x.code, { size: 12, weight: 700, anchor: "middle", cls: "on" }) : text(px, yCode + 18.4, x.code, { size: 12, weight: x.state === "done" ? 700 : 500, anchor: "middle", cls: "code" });
        q += `<path class="l" d="M${n(px)} ${n(y0 + 3)}V${n(py)}"/>`; if (x.state === "run") q += `<path class="moves flows" d="M${n(px)} ${n(y0 + 3)}V${n(py - 8)}"/>`;
        x.rounds.forEach((k, r) => { if (!(k > 0) || r > x.stage) return; const low = Y[r] - (r === x.stage && live ? 9 : 6), rad = 3.2, prev = x.rounds.slice(0, r).findLastIndex((v) => v > 0), fits = Math.min(12, Math.floor((low - (prev < 0 ? y0 + 5 : Y[prev] + 6) - 2 * rad) / 3.6) + 1); q += k <= fits ? Array.from({ length: k }, (_, v) => circle(px + rad, low - rad - v * 3.6, rad, "loop")).join("") : circle(px + rad, low - rad + 1, rad, "loop") + text(px + 2.5, low - 8.4, `${k}×`, { size: 12, weight: 600 }); });
        q += x.state === "run" ? circle(px, py, 9.5, "halo turns") + circle(px, py, 6, "stop") : circle(px, py, x.state === "wait" ? 6.8 : 4.2, "stop"); if (x.state === "ended") q += `<path class="end" d="M${n(px - 5)} ${n(py + 8.5)}h10"/>`;
        body += `<g data-for="${x.id}" class="${says(x)}">${q}</g>`; marks.push({ id: x.id, what: "study", x: px - pitch / 2 + 0.5, y: yCode + 2, w: pitch - 1, h: 24 });
        if (x.state === "done" && x.answer) out.push(x); if (x.state === "wait") hold.set(x.stage, [...(hold.get(x.stage) || []), px]); }));
      hold.forEach((xs, i) => { const py = Y[i], c = py + H / 2; xs.sort((a, b) => a - b); xs.forEach((x, j) => { const w = Math.min(7, 2.6 + j * 0.8), d = `M${n(x)} ${n(py + 7.5)}V${n(c - 5)}Q${n(x)} ${n(c)} ${n(x + 5)} ${n(c)}H${n(xs[j + 1] !== undefined ? xs[j + 1] + 5 : bus)}`; casing += `<path class="under" stroke-width="${n(w + 4)}" d="${d}"/>`; red += `<path class="reds" stroke-width="${n(w)}" d="${d}"/>`; }); reds.push({ y: c, k: xs.length }); });
      y = Y[end] + 16;
      if (out.length) { let ax = left + 4, ay = y + 12; for (const x of out) { const w = wide(x.code, 12) + AIR + wide(x.answer, 12.5, 700); if (ax > left + 4 && ax + w > W - 14) { ax = left + 4; ay += 17; } body += `<g data-for="${x.id}" class="done">${text(ax, ay, x.code, { size: 12, cls: "soft" })}${text(ax + wide(x.code, 12) + AIR, ay, x.answer, { size: 12.5, weight: 700 })}</g>`; ax += w + 18; } y = ay + 6; }
      y += 22;
    }
  }
  reds.sort((a, b) => b.y - a.y); let k = 0; reds.forEach((r, i) => { k += r.k; const w = Math.min(8, 2.6 + (k - 1) * 0.5), d = `M${n(bus)} ${n(r.y + 1)}V${n(reds[i + 1]?.y ?? yYou)}`; casing += `<path class="under" stroke-width="${n(w + 4)}" d="${d}"/>`; red += `<path class="reds" stroke-width="${n(w)}" d="${d}"/>`; });
  if (s.labs.length) { const t = tasks(0, y, s, W - 20, true); body += t.svg; y += t.h; } else { const t = tasks(0, y, s, W, false); body += t.svg; y += t.h; }
  if (s.outside.length) { y += 14; body += text(0, y + 6, "Made outside the factory", { size: 12, cls: "soft" }); y += 12; for (const x of s.outside) { body += `<g data-for="${x.id}" class="done">${circle(5, y + 12, 4, "stop")}${text(16, y + 16.4, x.code, { size: 12, cls: "soft" })}${text(16 + AIR + wide(x.code, 12), y + 16.4, x.answer, { size: 12.5, weight: 700 })}</g>`; marks.push({ id: x.id, what: "study", x: 0, y, w: Math.max(40, 19 + AIR + wide(x.code, 12) + wide(x.answer, 12.5, 700)), h: 24 }); y += 25; } }
  return { h: y + 6, svg: body + (many ? `<g>${casing}</g><g class="need">${red}</g>` : "") + over + you, marks };
}
