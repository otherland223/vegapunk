// Live factory floor. On every ledger event it fetches the fragment and changes only what differs, matched by data-k:
// running CSS animations, focus and scroll position stay. A crate whose place changed glides along its belt.
(function () {
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  // the overview may hold the slot as a normal fragment: take it over, because innerHTML would restart everything
  for (const el of document.querySelectorAll('[data-frag="/frag/floor"]')) { el.removeAttribute("data-frag"); el.setAttribute("data-floor", "/frag/floor"); }
  const slots = [...document.querySelectorAll("[data-floor]")];
  if (!slots.length) return;

  const key = (n) => (n.nodeType === 1 ? n.getAttribute("data-k") : null);
  function sync(old, neu) {
    if (old.nodeType !== 1) { if (old.nodeValue !== neu.nodeValue) old.nodeValue = neu.nodeValue; return; }
    if (old.isEqualNode(neu)) return;
    const move = old.classList.contains("crate") && old.getAttribute("style") !== neu.getAttribute("style") ? [old.getAttribute("data-t"), old.getAttribute("style")] : null;
    for (const a of [...neu.attributes]) if (old.getAttribute(a.name) !== a.value) old.setAttribute(a.name, a.value);
    for (const a of [...old.attributes]) if (!neu.hasAttribute(a.name) && a.name !== "open") old.removeAttribute(a.name);   // an open list stays open
    kids(old, neu);
    if (move) glide(old, move[0], move[1]);
  }
  function kids(old, neu) {
    const byKey = new Map();
    for (const c of old.childNodes) if (key(c)) byKey.set(key(c), c);
    let at = old.firstChild;
    for (const n of [...neu.childNodes]) {
      const k = key(n);
      let have = k ? byKey.get(k) : null;
      if (!k) { while (at && key(at)) { if (neuHas(neu, key(at))) break; const next = at.nextSibling; at.remove(); at = next; } if (at && !key(at) && at.nodeName === n.nodeName) have = at; }
      if (!have || have.nodeName !== n.nodeName) { old.insertBefore(document.importNode(n, true), at); continue; }
      byKey.delete(k);
      if (have === at) at = at.nextSibling;
      else place(old, have, at);
      sync(have, n);
    }
    while (at) { const next = at.nextSibling; at.remove(); at = next; }
  }
  const neuHas = (neu, k) => [...neu.childNodes].some((c) => key(c) === k);
  function place(parent, node, before) {   // moving a node drops its focus: give it back
    const f = node.contains(document.activeElement) ? document.activeElement : null;
    parent.insertBefore(node, before);
    if (f) f.focus({ preventScroll: true });
  }

  const xy = (s) => { const m = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px\)/.exec(s || ""); return m ? [+m[1], +m[2]] : null; };
  function glide(el, fromT, fromStyle) {
    const a = xy(fromStyle), b = xy(el.getAttribute("style")), lane = el.closest("[data-path]");
    if (still.matches || !a || !b || !el.animate) return;
    let stops = [a, b];
    const t0 = parseFloat(fromT), t1 = parseFloat(el.getAttribute("data-t"));
    if (lane && isFinite(t0) && isFinite(t1)) {   // t is the way along the belt in floor units, the corners lie between
      const pts = lane.getAttribute("data-path").split(" ").map((p) => p.split(",").map(Number));
      const un = (p, q) => { const x = (q[0] - p[0]) / 0.8660254, y = 2 * (q[1] - p[1]); return Math.hypot((y - x) / 2, (y + x) / 2); };
      let t = 0; const mid = [];
      pts.forEach((p, i) => { if (i) t += un(pts[i - 1], p); if (t > Math.min(t0, t1) + 1 && t < Math.max(t0, t1) - 1) mid.push(p); });
      stops = [a, ...(t1 < t0 ? mid.reverse() : mid), b];
    }
    const len = [0]; stops.forEach((p, i) => { if (i) len.push(len[i - 1] + Math.hypot(p[0] - stops[i - 1][0], p[1] - stops[i - 1][1])); });
    const all = len[len.length - 1] || 1;
    el.animate(stops.map((p, i) => ({ transform: `translate(${p[0]}px,${p[1]}px)`, offset: len[i] / all })), { duration: Math.min(3200, 700 + all * 5), easing: "ease-in-out" });
  }

  async function load(slot) {
    if (slot.busy) { slot.again = true; return; }
    slot.busy = true;
    try {
      const r = await fetch(slot.getAttribute("data-floor"), { credentials: "same-origin" });
      if (r.ok) {
        const t = document.createElement("template");
        t.innerHTML = await r.text();
        const first = !slot.querySelector(".floor");
        kids(slot, t.content);
        if (first) centre(slot);
      }
    } catch (e) { /* the next event retries */ }
    slot.busy = false;
    if (slot.again) { slot.again = false; load(slot); }
  }
  function centre(slot) {   // on a narrow screen the scene scrolls sideways: start at the core
    const s = slot.querySelector(".fl-scroll"), g = s && s.querySelector("svg");
    if (g && s.scrollWidth > s.clientWidth) s.scrollLeft = g.clientWidth * parseFloat(g.getAttribute("data-core")) - s.clientWidth / 2;
  }
  const refresh = () => slots.forEach(load);
  document.addEventListener("cp:ledger", () => { if (!document.hidden) refresh(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  slots.forEach((s) => (s.querySelector(".floor") ? centre(s) : load(s)));

  // readout for hover and focus
  const tip = document.createElement("div");
  tip.className = "fl-tip"; tip.hidden = true; tip.setAttribute("aria-hidden", "true");
  document.body.append(tip);
  function show(el, x, y) {
    const [head, ...rest] = el.getAttribute("data-tip").split("\n");
    const b = document.createElement("b"), s = document.createElement("span");
    b.textContent = head; s.textContent = rest.join("\n");
    tip.replaceChildren(b, s); tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.max(8, Math.min(x + 16, innerWidth - w - 8)) + "px";
    tip.style.top = (y + 18 + h > innerHeight ? Math.max(8, y - h - 14) : y + 18) + "px";
  }
  const hit = (e) => e.target.closest && e.target.closest(".floor [data-tip]");
  document.addEventListener("pointermove", (e) => { const el = hit(e); if (el) show(el, e.clientX, e.clientY); else if (!tip.hidden) tip.hidden = true; });
  document.addEventListener("focusin", (e) => { const el = hit(e); if (el && el.matches(":focus-visible")) { const r = el.getBoundingClientRect(); show(el, r.right - 10, r.top + r.height / 2); } });
  document.addEventListener("focusout", () => { tip.hidden = true; });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") tip.hidden = true; });
  document.addEventListener("click", (e) => {   // a "+n" stack leads to the list: open it first
    const a = e.target.closest && e.target.closest('.floor a[href^="#fl-lane-"]');
    if (a) { const d = a.closest(".floor").querySelector(".fl-list"); if (d) d.open = true; }
  });
})();
