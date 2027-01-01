// The strip above the picture (lib/facts.ts): it shows the facts of the project or the lab that the pointer rests on or the focus is on, else of
// the chosen one, else of the whole factory. All of them came with the page, so nothing is asked for here. A finger gets no preview: a tap opens the sheet.
(() => {
  const frame = document.querySelector("[data-desk]"), box = frame?.querySelector("#facts"); if (!box) return;
  const side = frame.querySelector("[data-side]"), REST = 120, LEAVE = 300, project = (t) => { const a = t?.closest?.("a[data-study]"); return a && frame.contains(a) && !side.contains(a) ? a : null; };
  const chosen = () => (side.hasAttribute("data-first-shown") ? "" : side.dataset.id); let base = chosen(), seen = null, next = null, timer = 0, held = null, at = "";   // seen: a passing look, null when there is none. held: what has the focus by keyboard. at: where the pointer was last
  // a text that is too long for its place ends at a whole word. It gives up its room in this order: what it is about, then the rest
  function fit(e) {
    const all = (e.dataset.full ??= e.textContent); e.textContent = all; const words = all.split(" "), over = () => e.scrollWidth > e.clientWidth + 1; if (!over()) return;
    let lo = 0, hi = words.length - 1; while (lo < hi) { const n = Math.ceil((lo + hi) / 2); e.textContent = words.slice(0, n).join(" ") + "…"; if (over()) hi = n - 1; else lo = n; }
    e.textContent = lo > 1 ? words.slice(0, lo).join(" ").replace(/[,:;.]$/, "") + "…" : "";
    if (lo <= 1 && e.dataset.keep !== undefined) { let n = all.length; do e.textContent = all.slice(0, --n).trimEnd() + "…"; while (n > 1 && over()); }   // one long word: a name is cut inside it
  }
  function draw() {
    const xs = [...box.children], has = (id) => xs.some((x) => x.dataset.facts === id), id = [seen, base].find((x) => x !== null && has(x)) ?? "";
    for (const x of xs) x.hidden = x.dataset.facts !== id;
    const on = xs.find((x) => !x.hidden); if (on) for (const e of [...on.querySelectorAll("[data-fit]")].reverse()) fit(e);
  }
  function look(id, wait) { if (next === id && timer) return; clearTimeout(timer); next = id; timer = setTimeout(() => { timer = 0; seen = id ?? held; draw(); }, wait); }
  const stay = () => { clearTimeout(timer); timer = 0; };
  document.addEventListener("pointerover", (e) => {
    const was = at; at = `${e.screenX} ${e.screenY}`; if (e.pointerType === "touch" || was === at) return;   // the page moved under a still pointer, as it does when the focus goes on
    const a = project(e.target);
    if (a) { if (a.dataset.study === seen) stay(); else look(a.dataset.study, REST); }
    else if (e.target.closest?.(".draw,#facts")) stay();   // between two rooms: the last one stays
    else if (seen !== held || timer) look(null, LEAVE);
  });
  document.addEventListener("pointermove", (e) => {   // after a scroll another project can lie under the pointer, and the browser said so while the pointer stood still
    const was = at; at = `${e.screenX} ${e.screenY}`; if (e.pointerType === "touch" || was === at) return; const a = project(e.target); if (a && a.dataset.study !== (timer ? next : seen)) look(a.dataset.study, REST);
  }, { passive: true });
  document.documentElement.addEventListener("pointerleave", () => { if (seen !== held || timer) look(null, LEAVE); });
  document.addEventListener("focusin", (e) => { const a = project(e.target); if (!a?.matches(":focus-visible")) return; stay(); seen = held = a.dataset.study; draw(); a.setAttribute("aria-describedby", "facts"); });
  document.addEventListener("focusout", (e) => { const a = project(e.target); if (!a?.hasAttribute("aria-describedby")) return; a.removeAttribute("aria-describedby"); held = null; if (!project(e.relatedTarget)) { stay(); seen = null; draw(); } });
  document.addEventListener("cp:marked", () => { const now = chosen(); if (now !== base) { base = now; stay(); seen = null; } draw(); });   // another choice, or a new reading of the page
  document.addEventListener("cp:swapped", draw); addEventListener("resize", draw); document.fonts?.ready.then(draw); draw();
})();
