// The page of one project: a click on a room of the way opens the rounds of that stage. On a wide screen they open under the question, and
// the question becomes one line while another room than its own is open. On a narrow one they open in the room itself.
// It also draws the line from the room that waits or works to its card. Without this script a room is a link that loads the page with its rounds open.
(() => {
  const thin = matchMedia("(max-width:760px)"), $ = (s) => document.querySelector(s), all = (s) => [...document.querySelectorAll(s)], NS = "http://www.w3.org/2000/svg";
  const page = () => $(".projp[data-at], .projp.over"); if (!page()) return;
  const home = () => page().dataset.at || "", asked = new URLSearchParams(location.search).get("stage"), first = () => (thin.matches || !$(`[data-room="${home()}"]`) ? "" : home());
  let on = asked && $(`[data-room="${Number(asked) - 1}"]`) ? String(Number(asked) - 1) : null, was = thin.matches, inside = null;   // null: nobody has chosen yet
  function put() {   // the page can be new after a refresh, the choice stays
    const show = on === null ? first() : on;
    for (const a of all("[data-room]")) a.setAttribute("aria-expanded", a.dataset.room === show);
    for (const s of all(".stg")) { const me = s.dataset.stage === show, room = $(`[data-room="${s.dataset.stage}"]`)?.closest("li"), at = thin.matches && me && room ? room : $(".slot"); s.hidden = !me; if (at && s.parentElement !== at) at.append(s); }
    $(".waits1 .askrow")?.classList.toggle("shut", !thin.matches && show !== "" && show !== home());
    if (inside?.isConnected && document.activeElement === document.body) inside.focus({ preventScroll: true });
    line();
  }
  function line() {
    const p = page(), room = $(".rm[aria-current]"), card = $(".askc > .qc"), bar = $(".askrow.shut .qshort"), to = bar || card; p.querySelector(":scope > .link1")?.remove();
    if (thin.matches || !room || !to) return;
    const o = p.getBoundingClientRect(), a = room.getBoundingClientRect(), b = to.getBoundingClientRect(), x = Math.round(a.left + a.width / 2 - o.left), y = Math.round(a.bottom - o.top), x2 = Math.round(Math.min(x, b.right - o.left - 40)), y2 = Math.round(b.top - o.top);
    const make = (n, at) => { const e = document.createElementNS(NS, n); for (const k in at) e.setAttribute(k, at[k]); return e; }, end = (cx, cy) => make("rect", { x: cx - 16, y: cy, width: 32, height: 5 });
    const s = make("svg", { class: "link1", width: Math.ceil(o.width), height: y2 + 4, "aria-hidden": "true" }); s.append(make("path", { d: `M${x} ${y}V${y2 - 14}H${x2}V${y2}` }), end(x, y - 2), end(x2, y2 - 3)); p.append(s);
  }
  function choose(a, id) {
    const top = a.getBoundingClientRect().top, now = on === null ? first() : on; on = id === now && (thin.matches || id !== home()) ? first() : id;
    put(); if (a.offsetParent) scrollBy({ top: a.getBoundingClientRect().top - top, behavior: "instant" });
    const q = new URLSearchParams(location.search); if (on && on !== first()) q.set("stage", Number(on) + 1); else q.delete("stage"); history.replaceState(history.state, "", location.pathname + (q.size ? "?" + q : "") + location.hash);
  }
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-open-ask]")) { on = null; put(); const h = $(".askc .ask"); h?.focus({ preventScroll: true }); h?.scrollIntoView({ block: "nearest" }); const q = new URLSearchParams(location.search); q.delete("stage"); history.replaceState(history.state, "", location.pathname + (q.size ? "?" + q : "")); return; }
    const a = e.target.closest("[data-room]"); if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return; e.preventDefault(); choose(a, a.dataset.room);
  });
  document.addEventListener("keydown", (e) => {   // the arrow keys go along the way
    const a = e.target.closest?.("[data-room]"), step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!a || !step || e.ctrlKey || e.metaKey || e.altKey) return;
    const xs = all("[data-room]"), b = xs[xs.indexOf(a) + step]; if (b) { e.preventDefault(); b.focus(); }
  });
  document.addEventListener("focusin", (e) => (inside = e.target.closest?.(".stg") ? e.target : null));
  document.addEventListener("cp:swapped", put); document.addEventListener("toggle", line, true);
  addEventListener("resize", () => { if (thin.matches !== was) { was = !was; put(); } else line(); }); document.fonts?.ready.then(line);
  put();
})();
