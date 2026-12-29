// The page of one lab: a click on a stage shows its rules, a second click closes them. On a wide screen they open under the plan, so the plan
// stays where it is and only what lies below moves. On a narrow one they open below the stage itself, and the stage stays where it is.
// Without this script the link of a stage loads the page with its rules open.
(() => {
  for (const way of document.querySelectorAll("[data-way]")) {
    const box = way.querySelector("[data-sheets]"), plan = () => way.querySelector(".plan"); if (!box || !plan()) continue;
    const g = box.dataset.sheets, home = document.createComment("the rules of a stage"); box.before(home);
    const narrow = () => getComputedStyle(plan()).display === "block", links = () => [...way.querySelectorAll("a[data-stage]")];
    let on = box.querySelector(".sheet.on")?.dataset.sheet || "", was = narrow(), inside = null;
    function put() {   // the plan can be new after a refresh of the page, the rules stay the same element
      const thin = narrow(), show = on;
      for (const a of links()) { const me = a.dataset.stage === show; a.setAttribute("aria-expanded", me); a.closest("li").classList.toggle("on", me); }
      for (const s of box.children) s.classList.toggle("on", s.dataset.sheet === show);
      box.classList.toggle("in", thin); box.hidden = !show;
      const at = thin && show ? links().find((a) => a.dataset.stage === show)?.closest("li") : null;
      if (at) { if (box.parentElement !== at) at.append(box); } else if (box.previousSibling !== home) home.after(box);
      if (inside?.isConnected && document.activeElement === document.body) inside.focus({ preventScroll: true });
    }
    function choose(a) {
      const id = a.dataset.stage, top = a.getBoundingClientRect().top;
      on = id === on ? "" : id;
      put(); scrollBy({ top: a.getBoundingClientRect().top - top, behavior: "instant" });
      const q = new URLSearchParams(location.search); if (on) q.set("stage", on); else q.delete("stage"); history.replaceState(history.state, "", location.pathname + (q.size ? "?" + q : "") + location.hash);
    }
    way.addEventListener("click", (e) => { const a = e.target.closest("a[data-stage]"); if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return; e.preventDefault(); choose(a); });
    way.addEventListener("keydown", (e) => {   // the arrow keys go along the way
      const a = e.target.closest("a[data-stage]"), step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!a || !step || e.ctrlKey || e.metaKey || e.altKey) return;
      const all = links(), b = all[all.indexOf(a) + step]; if (b) { e.preventDefault(); b.focus(); }
    });
    box.addEventListener("focusin", (e) => (inside = e.target)); box.addEventListener("focusout", (e) => { if (e.relatedTarget) inside = null; });
    document.addEventListener("cp:swapped", put);
    addEventListener("resize", () => { if (narrow() !== was) { was = !was; put(); } });
    put();
  }
})();
