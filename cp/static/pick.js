// The frame of Home, Studies and Results: switching the view and choosing a study. A click marks the study and fills the right side;
// nothing moves and the page does not scroll. View and choice stand in the address, so a link, reload and Back work. On the start page a
// lab can be chosen too (its id is "lab:city"), and a second click or Escape goes back to the most urgent question.
// Links work without this script: they open the full page of the study.
(() => {
  const frame = document.querySelector("[data-frame]"); if (!frame) return;
  const side = frame.querySelector("[data-side]"), body = side.querySelector("[data-side-body]"), first = frame.dataset.first;
  const desk = "desk" in frame.dataset, phone = matchMedia(desk ? "(max-width:1180px)" : "(max-width:1000px)"), drafts = new Map(); const asked = new URLSearchParams(location.search), start = () => document.querySelector(".asks a.need")?.dataset.study || side.dataset.start || ""; let own = !desk || asked.has("study") || asked.has("lab"), chosen = side.dataset.id, turn = 0, timer = 0, coming = null, from = null;
  const views = [...frame.querySelectorAll("[data-view]")], view = () => views.find((v) => !v.hidden);
  const seen = (a) => a.getClientRects().length > 0 && a.tabIndex >= 0, all = () => [...view().querySelectorAll("a[data-study]")].filter(seen), at = (id) => all().find((a) => a.dataset.study === id);
  const code = (id) => [...document.querySelectorAll("a[data-study]")].find((a) => a.dataset.study === id)?.dataset.code || id.replace(/^level:/, ""), labOf = (id) => (id.startsWith("lab:") ? id.slice(4) : "");

  function mark() {
    for (const a of frame.querySelectorAll("a[data-study]")) { if (side.contains(a)) continue; const on = a.dataset.study === chosen; a.classList.toggle("sel", on); if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); }
    for (const c of frame.querySelectorAll("[data-mark]")) c.classList.toggle("sel", c.dataset.mark === chosen);
    for (const c of frame.querySelectorAll(".draw [data-for]")) c.classList.toggle("sel", c.dataset.for === chosen);   // the parts of a drawing that belong to the study
    if (desk) shade(); document.dispatchEvent(new CustomEvent("cp:marked"));   // join.js draws the lines
  }
  // a chosen lab: the other labs step back, in the picture and in the list. Their words stay easy to read
  function shade() {
    const lab = labOf(chosen), home = new Map([...frame.querySelectorAll("a[data-in]")].map((a) => [a.dataset.study, a.dataset.in])), blocks = frame.querySelector('.draw [data-for^="lab:"]') !== null;
    side.toggleAttribute("data-first-shown", !own);
    for (const a of frame.querySelectorAll("[data-lab-of]")) if (a.dataset.labOf === lab) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
    for (const g of frame.querySelectorAll(".draw [data-for]")) g.classList.toggle("off", !!lab && (blocks ? g.dataset.for.startsWith("lab:") && g.dataset.for !== chosen : home.has(g.dataset.for) && home.get(g.dataset.for) !== lab));
    for (const a of frame.querySelectorAll(".asks a.ask1")) a.classList.toggle("off", !!lab && home.get(a.dataset.study) !== lab);
  }
  function show(id) {
    if (!views.some((v) => v.dataset.view === id)) id = first;
    for (const v of views) v.hidden = v.dataset.view !== id;
    for (const b of frame.querySelectorAll("[data-v]")) if (b.dataset.v === id) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
    frame.toggleAttribute("data-list", view().hasAttribute("data-long")); load(view().querySelector("[data-lazy]")); document.dispatchEvent(new CustomEvent("cp:marked"));
  }
  async function load(box) {   // a view that is shown for the first time
    if (!box) return; const url = box.dataset.lazy; let html = null;
    try { const r = await fetch(url, { credentials: "same-origin" }); html = r.ok ? await r.text() : null; } catch { /* said below */ }
    if (html === null) { box.textContent = "This view could not be read. Choose it again."; return; }
    delete box.dataset.lazy; box.dataset.frag = url; box.innerHTML = html; mark();
  }
  function address(how) {
    const q = new URLSearchParams(), v = view().dataset.view; if (v !== first) q.set("view", v); if (chosen && own) { if (labOf(chosen)) q.set("lab", labOf(chosen)); else q.set("study", code(chosen)); }
    history[how === "push" ? "pushState" : "replaceState"]({ id: chosen, view: v, own }, "", location.pathname + (q.size ? "?" + q : ""));
  }
  function keep() { for (const i of body.querySelectorAll("input.note[data-key],textarea.note[data-key]")) if (i.value) drafts.set(i.dataset.key, i.value); else drafts.delete(i.dataset.key); for (const i of body.querySelectorAll("input.money")) if (i.value !== i.defaultValue) drafts.set(i.dataset.key, i.value); else drafts.delete(i.dataset.key); }
  async function fill(id) {
    const n = ++turn, url = "/frag/side/" + encodeURIComponent(id || "none").replace("%3A", ":"); let html = null;
    try { const r = await fetch(url, { credentials: "same-origin" }); html = r.ok ? await r.text() : null; } catch { /* said below */ }
    if (n !== turn) return false;
    keep(); hold(false);
    if (html === null) { body.textContent = "This could not be read. Try again."; delete body.dataset.frag; } else { body.innerHTML = html; body.dataset.frag = url; }
    for (const i of body.querySelectorAll("[data-key]")) if (drafts.has(i.dataset.key) && "value" in i) { i.value = drafts.get(i.dataset.key); const d = i.closest("details"); if (d) d.open = true; }
    side.scrollTop = 0; document.dispatchEvent(new CustomEvent("cp:swapped")); return true;
  }
  // from the choice until its text is there, the side still shows the study before: nothing in it can be pressed, and no older reading may land in it
  function hold(on) { body.inert = on; side.classList.toggle("wait", on); body.turn = (body.turn || 0) + 1; }
  // the side is longer than the window: say so at its lower edge, and go on by one window
  const below = document.createElement("button"); below.type = "button"; below.className = "below"; below.textContent = "Scroll for more"; below.hidden = true; side.append(below);
  const more = () => { const rest = side.scrollHeight - side.clientHeight - side.scrollTop, scrolls = /auto|scroll/.test(getComputedStyle(side).overflowY); below.hidden = !scrolls || rest < 24; const foot = body.querySelector(".an,.foot1"), up = foot && getComputedStyle(foot).position === "sticky" && foot.getBoundingClientRect().bottom > side.getBoundingClientRect().bottom - 4 ? foot.offsetHeight - 1 : 0; below.style.bottom = `${up}px`; };
  below.addEventListener("click", () => { side.scrollTop += side.clientHeight * 0.8; });
  side.addEventListener("scroll", more, { passive: true }); addEventListener("resize", more); new ResizeObserver(more).observe(body); document.addEventListener("cp:swapped", more); document.addEventListener("toggle", more, true);
  // on a phone the side comes up as a dialog: the page behind it takes no key and no click until it is closed
  function sheet(on) {
    side.classList.toggle("up", on); side.toggleAttribute("aria-modal", on); if (on) { side.setAttribute("role", "dialog"); side.setAttribute("aria-modal", "true"); } else side.removeAttribute("role");
    more();
    for (let e = side; e !== document.body; e = e.parentElement) for (const x of e.parentElement.children) if (x !== e && x.id !== "toast") x.inert = on;
  }
  phone.addEventListener("change", () => sheet(false));
  function choose(id, how, wait = 0) {
    if (how !== "back") { own = true; if (phone.matches) sheet(true); }
    if (id === chosen) { mark(); if (how !== "back") address("replace"); return coming || Promise.resolve(true); }
    chosen = id; side.dataset.id = id; turn++; hold(true); mark(); if (how !== "back") address(how); clearTimeout(timer);
    return (coming = new Promise((ok) => { timer = setTimeout(() => fill(id).then((x) => { if (x) coming = null; ok(x); }), wait); }));
  }
  const into = () => (body.querySelector(".ask[tabindex]") || side).focus({ preventScroll: true });
  const down = () => { sheet(false); const a = from?.isConnected && from.dataset.study === chosen ? from : at(chosen); a?.focus({ preventScroll: true }); };

  function reset() { if (!desk || !own) return; own = false; choose(start(), "back"); address("push"); }   // nothing is chosen any more

  // the pointer on a project, or on a lab, lights the same project up in the drawing and in every list.
  // On the plate of a lab in the drawing its projects stay and all others fade, so one sees at once which are its own
  // The focus by keyboard does the same as the pointer
  function light(t) {
    const a = t?.closest?.("a[data-study]"), lab = t?.closest?.("[data-lab]"), one = a?.closest(".draw") && a.dataset.study.startsWith("lab:") ? a.dataset.in : "",
      ids = one ? [a.dataset.study, ...[...document.querySelectorAll(".draw a[data-in]")].filter((x) => x.dataset.in === one).map((x) => x.dataset.study)] : a ? [a.dataset.study] : lab ? lab.dataset.lab.split(" ") : [];
    for (const x of document.querySelectorAll("a[data-study]")) x.classList.toggle("hov", ids.includes(x.dataset.study));
    for (const x of document.querySelectorAll(".draw [data-for]")) x.classList.toggle("hov", ids.includes(x.dataset.for));
    for (const x of document.querySelectorAll(".draw")) x.classList.toggle("one-lab", !!one);
  }
  const focused = () => { const t = document.activeElement; return t?.matches(":focus-visible") && t.closest("a[data-study]") ? t : null; };
  document.addEventListener("pointerover", (e) => light(e.target.closest?.("a[data-study],[data-lab]") || focused()));
  document.addEventListener("focusin", () => { if (focused()) light(focused()); });
  document.addEventListener("focusout", (e) => { if (e.target.closest?.("a[data-study]")) light(null); });

  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-shut]")) { down(); return reset(); }
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    const v = e.target.closest("a[data-v]"), a = e.target.closest("a[data-study]"), l = e.target.closest("a[data-lab-of]");
    if (l) { e.preventDefault(); const id = l.dataset.labOf && `lab:${l.dataset.labOf}`; if (!id || (own && id === chosen)) reset(); else choose(id, "push"); return; }
    if (v) { e.preventDefault(); sheet(false); if (v.dataset.v !== view().dataset.view) { show(v.dataset.v); address("push"); } return; }
    if (!a || a.hasAttribute("data-open")) return;   // a result opens its own page
    e.preventDefault();
    const same = a.dataset.study === chosen, inside = side.contains(a), key = e.detail === 0;   // a click by Enter has no detail
    if (same && key && !inside && own) return into();
    if (same && desk && own && !inside && !phone.matches) return reset();
    if (!inside) { from = a; a.focus({ preventScroll: true }); }
    choose(a.dataset.study, "push").then((ok) => { if (ok && (inside || phone.matches)) into(); });
  });
  document.addEventListener("keydown", (e) => {
    const t = document.activeElement; if (e.key === "Enter" && e.repeat && t?.closest("[data-frame]")) return e.preventDefault();   // a key held down gives no answer
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(t?.tagName || "")) return;
    if (e.key === "Escape") { if (side.contains(t) || side.classList.contains("up")) down(); else reset(); return; }
    if (e.key === "n" || e.key === "N") {   // the next open question, in the order of the page
      const xs = all().filter((a) => a.classList.contains("need")), ids = [...new Set((document.querySelector("[data-view=questions]") ? [...document.querySelectorAll("[data-view=questions] a.need")] : xs).map((a) => a.dataset.study))]; if (!ids.length) return;
      e.preventDefault(); const i = ids.indexOf(chosen), next = i >= 0 && !side.contains(t) ? chosen : ids[(i + 1) % ids.length]; choose(next, "push").then((ok) => ok && into()); return;
    }
    if (/^[1-9]$/.test(e.key)) { const b = body.querySelectorAll(".an button")[e.key - 1]; if (b) { e.preventDefault(); b.focus({ preventScroll: true }); } return; }   // points at an answer, never gives it
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!step || !t?.closest("[data-view]")) return;
    const xs = all(), i = xs.indexOf(t), a = xs[(i + step + xs.length) % xs.length]; if (!a || i < 0) return;
    e.preventDefault(); a.focus({ preventScroll: !a.closest("[data-long]") }); if (!phone.matches) choose(a.dataset.study, "replace", 120);
  });
  addEventListener("popstate", (e) => { const q = new URLSearchParams(location.search), s = e.state; show(s?.view || q.get("view") || first); sheet(false); if (s?.id !== undefined) { own = s.own !== false; choose(own ? s.id : start(), "back"); } });
  document.addEventListener("cp:swapped", mark);   // app.js put a new drawing in the place of the old one
  const old = location.hash.slice(1), a = old && [...document.querySelectorAll("a[data-study]")].find((x) => x.dataset.code === old);   // links from before had the study behind the #
  mark(); history.replaceState({ id: chosen, view: view().dataset.view, own }, ""); if (a) choose(a.dataset.study, "replace");
})();
