// Choosing a study on the home page. The drawing stays exactly as it is: this script only marks the stack and fills the
// details area, which has a fixed size. The address follows (#Z30) without a jump; Back and Escape undo it, the arrow
// keys go from study to study. Links work without this script: they open the full page of the study.
(() => {
  const area = document.querySelector("[data-details]"); if (!area) return;
  const body = area.querySelector("[data-details-body]"), rest = area.querySelector("[data-details-rest]"), shut = area.querySelector('[data-pick="close"]');
  const drafts = new Map(), here = location.pathname + location.search; let chosen = "", turn = 0, timer = 0;
  const all = () => [...document.querySelectorAll("[data-plate] a[data-study]")].filter((a) => a.getClientRects().length).sort((a, b) => a.dataset.at.localeCompare(b.dataset.at, "en", { numeric: true }));
  const link = (id) => all().find((a) => a.dataset.study === id), byCode = (code) => { const a = [...document.querySelectorAll("a[data-study]")].find((x) => x.dataset.code === code); return a ? a.dataset.study : ""; };
  const hash = () => { try { return decodeURIComponent(location.hash.slice(1)); } catch { return ""; } };

  function mark() {
    for (const a of document.querySelectorAll("a[data-study]")) { if (area.contains(a)) continue; const on = !!chosen && a.dataset.study === chosen; a.classList.toggle("hot", on); if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); }
  }
  function keep() { for (const i of body.querySelectorAll("input.note[data-key],textarea.note[data-key]")) { if (i.value) drafts.set(i.dataset.key, i.value); else drafts.delete(i.dataset.key); } }
  async function fill(url) {
    const id = ++turn; let html = null;
    try { const r = await fetch(url, { credentials: "same-origin" }); html = r.ok ? await r.text() : null; } catch { /* said below */ }
    if (id !== turn) return;
    keep();
    if (html === null) { body.textContent = "This could not be read. Try again."; delete body.dataset.frag; } else { body.innerHTML = html; body.dataset.frag = url; }
    for (const i of body.querySelectorAll("[data-key]")) if (drafts.has(i.dataset.key) && "value" in i) i.value = drafts.get(i.dataset.key);
    body.hidden = false; if (rest) rest.hidden = true; if (shut) shut.hidden = false; area.scrollTop = 0;
    document.dispatchEvent(new CustomEvent("cp:swapped"));
  }
  function clear() { turn++; keep(); chosen = ""; body.hidden = true; body.replaceChildren(); delete body.dataset.frag; if (rest) rest.hidden = false; if (shut) shut.hidden = true; mark(); }
  // how: "push" for a click, "replace" while the arrow keys move on, "" when the address has changed already
  function choose(id, how, wait = 0) {
    if (id === chosen) return;
    if (!id) return clear();
    const code = (link(id) || document.querySelector(`a[data-study="${CSS.escape(id)}"]`))?.dataset.code; if (!code) return clear();
    if (how) history[how === "push" && !history.state?.pick ? "pushState" : "replaceState"]({ pick: how === "push" || !!history.state?.pick }, "", "#" + encodeURIComponent(code));
    chosen = id; mark(); clearTimeout(timer); timer = setTimeout(() => fill("/frag/study/" + encodeURIComponent(id)), wait);
  }
  function undo() {
    const id = chosen; if (!id && body.hidden) return;
    if (history.state?.pick) history.back(); else { history.replaceState(null, "", here); clear(); }
    link(id)?.focus({ preventScroll: true });
  }

  document.addEventListener("click", (e) => {
    if (e.target.closest('[data-pick="close"]')) return undo();
    const save1 = e.target.closest("button[data-save]"); if (save1) return save(save1.dataset.save);
    const a = e.target.closest("a[data-study],a[data-more]"); if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    e.preventDefault();
    if (a.dataset.more) { chosen = ""; mark(); fill("/frag/cell/" + a.dataset.more); return; }
    if (a.dataset.study === chosen && e.detail === 0) return area.focus({ preventScroll: true });   // Enter on the chosen one goes into its details
    choose(a.dataset.study, "push");
  });
  document.addEventListener("keydown", (e) => {
    const t = document.activeElement; if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(t?.tagName || "")) return;
    if (e.key === "Escape") return undo();
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!step || !t?.closest("[data-plate]")) return;
    const xs = all(), i = xs.findIndex((a) => a === t || (chosen && a.dataset.study === chosen)), a = xs[(i + step + xs.length) % xs.length]; if (!a) return;
    e.preventDefault(); a.focus({ preventScroll: true }); choose(a.dataset.study, history.state?.pick ? "replace" : "push", 120);
  });
  const follow = () => { const id = byCode(hash()); if (id !== chosen || (!id && !body.hidden)) choose(id, ""); };
  addEventListener("popstate", follow);
  document.addEventListener("cp:swapped", mark);   // app.js put a new drawing in the place of the old one
  if (location.hash) follow();

  // the picture to keep: 2400 x 1350, codes and lab names only, drawn by the server in the theme of this page
  async function save(kind) {
    let text = ""; try { const r = await fetch("/factory.svg" + (document.documentElement.dataset.theme === "dark" ? "?theme=dark" : ""), { credentials: "same-origin" }); if (r.ok) text = await r.text(); } catch { /* nothing to save */ } if (!text) return;
    let blob = new Blob([text], { type: "image/svg+xml" });
    if (kind === "png") {
      const img = new Image(); img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(text);
      try { await img.decode(); } catch { return; }
      const c = document.createElement("canvas"); c.width = 2400; c.height = 1350; c.getContext("2d").drawImage(img, 0, 0, 2400, 1350);
      blob = await new Promise((r) => c.toBlob(r, "image/png")); if (!blob) return;
    }
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "factory." + kind; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
})();
