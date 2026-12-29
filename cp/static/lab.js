// The page of one lab: a click on a stage shows its rules, a second click or Escape closes them. On a wide screen they open in the plan, right
// under the row of projects. On a narrow one they open below the stage itself. The page scrolls only when the rules would lie below the
// screen, and it glides only when the reader allows movement. The open stage stands in the address, so a link, reload and Back work.
// Without this script the link of a stage loads the page with its rules open.
(() => {
  const ways = [], still = matchMedia("(prefers-reduced-motion: reduce)"), asked = () => new URLSearchParams(location.search).get("stage") || "";
  for (const way of document.querySelectorAll("[data-way]")) {
    const box = way.querySelector("[data-sheets]"), band = () => way.querySelector(".belt"); if (!box || !band()) continue;
    const home = document.createComment("the rules of a stage"); box.before(home);
    const narrow = () => getComputedStyle(band()).display === "block", links = () => [...way.querySelectorAll("a[data-stage]")], has = (id) => [...box.children].some((s) => s.dataset.sheet === id);
    let on = box.querySelector(".sheet.on")?.dataset.sheet || "", was = narrow(), inside = null;
    const link = () => links().find((a) => a.dataset.stage === on);
    function put() {   // the plan can be new after a refresh of the page, the rules stay the same element
      const thin = narrow(), a = on ? link() : null, col = a?.closest("[data-col]"), at = a ? (thin ? col : col.closest(".belt") || col) : null;
      for (const x of links()) { const me = x === a; x.setAttribute("aria-expanded", me); x.closest("[data-col]").classList.toggle("on", me); }
      for (const s of box.children) s.classList.toggle("on", s.dataset.sheet === on);
      box.classList.toggle("in", !!at && at === col); box.hidden = !on;
      if (at) { if (box.parentElement !== at) at.append(box); } else if (box.previousSibling !== home) home.after(box);
      if (inside?.isConnected && document.activeElement === document.body) inside.focus({ preventScroll: true });
    }
    function reveal() {   // as much of the rules as fits, but the name of the stage stays on the screen
      const a = link(); if (!a) return; const top = a.getBoundingClientRect().top - 12, below = box.getBoundingClientRect().bottom + 12 - innerHeight, by = top < 0 ? top : Math.max(0, Math.min(top, below));
      if (by) scrollBy({ top: by, behavior: still.matches ? "instant" : "smooth" });
    }
    function set(id, a) {
      const top = a?.getBoundingClientRect().top; on = id; put(); if (a) scrollBy({ top: a.getBoundingClientRect().top - top, behavior: "instant" });
      if (on) reveal();
    }
    function choose(a) {
      const id = a.dataset.stage === on ? "" : a.dataset.stage, q = new URLSearchParams(location.search); if (id) q.set("stage", id); else q.delete("stage");
      history.pushState(null, "", location.pathname + (q.size ? "?" + q : "")); for (const w of ways) if (w.way !== way) w.set(""); set(id, a);
    }
    way.addEventListener("click", (e) => { const a = e.target.closest("a[data-stage]"); if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return; e.preventDefault(); choose(a); });
    way.addEventListener("keydown", (e) => {   // the arrow keys go along the stages, Escape closes the rules
      if (e.key === "Escape" && on) { const a = link(); if (a) { choose(a); a.focus({ preventScroll: true }); } return; }
      const a = e.target.closest("a[data-stage]"), step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!a || !step || e.ctrlKey || e.metaKey || e.altKey) return;
      const all = links(), b = all[all.indexOf(a) + step]; if (b) { e.preventDefault(); b.focus(); }
    });
    box.addEventListener("focusin", (e) => (inside = e.target)); box.addEventListener("focusout", (e) => { if (e.relatedTarget) inside = null; });
    document.addEventListener("cp:swapped", put);
    addEventListener("resize", () => { if (narrow() !== was) { was = !was; put(); } });
    ways.push({ way, set, has, get on() { return on; } }); put(); if (on) reveal();
  }
  addEventListener("popstate", () => { const id = asked(); for (const w of ways) { const next = w.has(id) ? id : ""; if (w.on !== next) w.set(next, w.way.querySelector(`a[data-stage="${CSS.escape(next || w.on)}"]`)); } });
})();
