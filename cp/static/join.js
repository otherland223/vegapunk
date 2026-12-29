// The start page: one line from each question at the left to the door of its room in the picture. The picture says where its doors are
// (data-door: x, y and the height of the lane, in its own measure). A line has right angles only and runs in the gap between list and
// picture, so it crosses no words. On a narrow screen, or for a picture without doors, there are no lines.
(() => {
  const frame = document.querySelector("[data-desk]"), out = frame?.querySelector("[data-join]"); if (!out) return;
  const seen = (e) => e.getClientRects().length > 0; let due = 0;
  function draw() {
    due = 0; if (!seen(out)) return out.replaceChildren();
    const o = out.getBoundingClientRect(), doors = new Map([...frame.querySelectorAll("a[data-door]")].filter(seen).map((a) => [a.dataset.study, a])), list = frame.querySelector(".asks"), xs = [];
    for (const a of list ? list.querySelectorAll("a.ask1") : []) {
      const d = doors.get(a.dataset.study), r = a.getBoundingClientRect(), from = r.top - o.top + Math.min(r.height / 2, 22), right = r.right - o.left;
      if (!d) {   // a project of several teams has no room, so its line ends at its row below the picture
        const p = doors.size && [...frame.querySelectorAll(".prj[data-study]")].find((e) => e.dataset.study === a.dataset.study && seen(e)), q = p && p.getBoundingClientRect(), box = p && p.closest(".tile").getBoundingClientRect();
        if (p) xs.push({ id: a.dataset.study, from, x: box.left - o.left, y: q.top + q.height / 2 - o.top, lane: q.top + q.height / 2 - o.top, left: box.left - o.left, right }); continue;
      }
      const m = d.ownerSVGElement.getScreenCTM(), [x, y, lane] = d.dataset.door.split(" ").map(Number), at = (px, py) => [m.a * px + m.e - o.left, m.d * py + m.f - o.top];
      xs.push({ id: a.dataset.study, from, x: at(x, y)[0], y: at(x, y)[1], lane: at(x, lane)[1], left: at(0, 0)[0], right });
    }
    // the order of the lines in the gap that has the fewest crossings: begin with a good guess, then exchange two as long as that helps
    const all = [...xs.filter((q) => q.lane < q.from).sort((a, b) => a.from - b.from), ...xs.filter((q) => q.lane >= q.from).sort((a, b) => b.from - a.from)];
    const between = (v, a, b) => v > Math.min(a, b) && v < Math.max(a, b), cross = () => { let c = 0; all.forEach((p, i) => all.forEach((q, j) => { if (i < j) c += between(q.from, p.from, p.lane) + between(p.lane, q.from, q.lane); })); return c; };   // j stands to the right of i: its way in crosses i, and the way on of i crosses j
    for (let c = cross(), better = true; better && c; ) { better = false; for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) { [all[i], all[j]] = [all[j], all[i]]; const d = cross(); if (d < c) { c = d; better = true; } else [all[i], all[j]] = [all[j], all[i]]; } }
    const n = (v) => Math.round(v * 2) / 2;
    const gap = all.length ? all[0].left - all[0].right : 0, step = Math.min(10, (gap - 20) / Math.max(1, all.length - 1)), first = all.length ? all[0].right + (gap - step * (all.length - 1)) / 2 : 0;
    out.replaceChildren(...all.map((q, i) => { const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", `M${n(q.right)} ${n(q.from)}H${n(first + i * step)}V${n(q.lane)}H${n(q.x)}V${n(q.y)}`); p.dataset.of = q.id; return p; })); light();
  }
  function light() { for (const p of out.children) { const a = frame.querySelector(`.asks a[data-study="${CSS.escape(p.dataset.of)}"]`); p.setAttribute("class", [a?.classList.contains("sel") ? "sel" : "", a?.classList.contains("hov") ? "hov" : ""].join(" ").trim()); } }
  const soon = () => { due ||= requestAnimationFrame(draw); };
  for (const e of ["cp:swapped", "cp:marked"]) document.addEventListener(e, soon);
  document.addEventListener("pointerover", () => requestAnimationFrame(light));
  const eye = new ResizeObserver(soon); eye.observe(frame); for (const e of frame.children) if (e !== out) eye.observe(e);
  document.fonts?.ready.then(soon); soon();
})();
