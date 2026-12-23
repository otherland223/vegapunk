// Live updates and owner actions. Every action is one POST with a fresh request id. The server and the
// factory CLI decide. Buttons are disabled until the answer arrives. A refresh keeps what you are doing:
// typed notes, focus and caret, open sections and scroll positions.
(function () {
  const live = document.getElementById("live");
  const toast = document.getElementById("toast");
  const last = new Map();          // fragment url -> the html shown now
  let composing = false, pressed = false, acting = 0, wanted = false, busy = false, toastTimer = 0;

  function setLive(t, cls) { if (live) { live.textContent = t; live.className = "live " + (cls || ""); } }
  function say(t, cls) {
    if (!toast) return;
    toast.textContent = t; toast.className = "on " + (cls || "");
    clearTimeout(toastTimer); toastTimer = setTimeout(() => (toast.className = ""), 8000);
  }

  // ---------- refresh without loss ----------
  // one key per control, stable over a refresh
  function keyOf(el) {
    if (el.dataset.key) return "k:" + el.dataset.key;
    if (el.dataset.action) return "a:" + ["action", "record", "task", "project", "choice"].map((k) => el.getAttribute("data-" + k) || "").join("|");
    if (el.tagName === "SUMMARY" && el.parentElement.dataset.key) return "s:" + el.parentElement.dataset.key;
    if (el.classList.contains("def")) return "d:" + (el.parentElement.textContent || "");
    if (el.getAttribute("href")) return "h:" + el.getAttribute("href");
    if (el.dataset.scroll) return "c:" + el.dataset.scroll;
    return "";
  }
  function find(root, key) {
    if (!key) return null;
    for (const el of root.querySelectorAll("a,button,input,summary,[data-key],[data-scroll]")) if (keyOf(el) === key) return el;
    return null;
  }
  function swap(box, html) {
    const next = document.createElement("template");
    next.innerHTML = html;
    const root = next.content;
    for (const d of box.querySelectorAll("details[data-key]")) {
      const n = root.querySelector('details[data-key="' + CSS.escape(d.dataset.key) + '"]');
      if (n) n.open = d.open;
    }
    const kept = [];
    for (const i of box.querySelectorAll("input.note")) {
      if (!i.value) continue;
      const n = find(root, keyOf(i));
      if (n) { n.value = i.value; continue; }
      const card = i.closest(".point");   // the point closed while you typed: keep the card and the text, without its buttons
      if (!card) continue;
      card.querySelectorAll("button[data-action]").forEach((b) => b.remove());
      if (!card.querySelector(".closed")) {
        const p = document.createElement("p");
        p.className = "closed"; p.textContent = "This point was closed elsewhere. Your note was not sent.";
        card.insertBefore(p, card.firstChild);
      }
      kept.push(card);
    }
    const f = box.contains(document.activeElement) ? document.activeElement : null;
    const fk = f ? keyOf(f) : "";
    const caret = f && f.tagName === "INPUT" ? [f.selectionStart, f.selectionEnd, f.scrollLeft] : null;
    const scrolls = [...box.querySelectorAll("[data-scroll]")].map((e) => [keyOf(e), e.scrollTop]);
    const sideways = [...box.querySelectorAll(".scroller")].map((e) => e.scrollLeft);
    box.replaceChildren(root);
    kept.forEach((c) => box.prepend(c));
    for (const [k, top] of scrolls) { const e = find(box, k); if (e) e.scrollTop = top; }
    box.querySelectorAll(".scroller").forEach((e, i) => { if (sideways[i]) e.scrollLeft = sideways[i]; });
    if (f) {
      const n = f.isConnected ? f : find(box, fk);
      if (n) {
        n.focus({ preventScroll: true });
        if (caret && n.setSelectionRange) { n.setSelectionRange(caret[0], caret[1]); n.scrollLeft = caret[2]; }
      }
    }
    setup(box);
    if (tipFor && !tipFor.isConnected) hideTip();
  }
  async function refresh() {
    if (composing || pressed || acting || busy) { wanted = true; return; }   // never under a click or a composed letter
    busy = true; wanted = false;
    const boxes = [...document.querySelectorAll("[data-frag]")];
    const got = await Promise.all(boxes.map(async (el) => {
      try {
        const r = await fetch(el.dataset.frag, { credentials: "same-origin" });
        return r.ok ? await r.text() : null;
      } catch (e) { return null; /* the next event retries */ }
    }));
    busy = false;
    if (composing || pressed || acting) { wanted = true; return; }
    boxes.forEach((el, i) => {
      const url = el.dataset.frag;
      if (got[i] === null || last.get(url) === got[i]) return;
      last.set(url, got[i]);
      swap(el, got[i]);
    });
    if (document.querySelector("[data-live-run]")) {   // an open run page reloads once its run has ended
      try { if (!(await (await fetch(location.href, { credentials: "same-origin" })).text()).includes(" data-live-run")) location.reload(); } catch (e) { /* next event */ }
    }
  }
  function settle() { if (wanted) refresh(); }
  document.addEventListener("compositionstart", () => (composing = true));
  document.addEventListener("compositionend", () => { composing = false; settle(); });
  document.addEventListener("pointerdown", () => (pressed = true));
  for (const e of ["pointerup", "pointercancel"]) document.addEventListener(e, () => { pressed = false; setTimeout(settle, 60); });   // the click comes first
  setInterval(settle, 1500);

  if (window.EventSource && live) {
    const es = new EventSource("/events");
    es.addEventListener("hello", () => { setLive("live", "ok"); if (last.size) refresh(); document.dispatchEvent(new CustomEvent("cp:ledger")); });
    es.addEventListener("ledger", (e) => {
      const d = JSON.parse(e.data);
      setLive("live, read " + new Date(d.read * 1000).toLocaleTimeString(), "ok");
      const r = document.getElementById("read");
      if (r) r.textContent = "Last ledger read: " + new Date(d.read * 1000).toLocaleString();
      refresh();
      document.dispatchEvent(new CustomEvent("cp:ledger"));   // floor.js updates its scene in place
    });
    es.addEventListener("spec", () => { if (location.pathname === "/spec") location.reload(); });
    es.onerror = () => setLive("disconnected, retrying", "bad");
  }

  // ---------- owner actions ----------
  // crypto.randomUUID exists only on https and localhost; the page is also used over plain http on the tailnet
  function uuid() {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
    return [h.slice(0, 8), h.slice(8, 12), h.slice(12, 16), h.slice(16, 20), h.slice(20)].join("-");
  }
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-action]");
    if (!b) return;
    const action = b.getAttribute("data-action");
    const args = {};
    for (const k of ["record", "choice", "task", "project"]) if (b.hasAttribute("data-" + k)) args[k] = b.getAttribute("data-" + k);
    if (b.hasAttribute("data-sha")) args.body_sha = b.getAttribute("data-sha");
    const box = b.closest(".point");
    const note = box ? box.querySelector("input.note") : null;
    const text = note ? note.value.trim() : "";
    if (action === "answer") {
      const needsText = b.hasAttribute("data-free") || /write a note/i.test(args.choice || "");
      if (needsText && !text) { note.focus(); say("Write the note first, then press the button.", "bad"); return; }
      if (b.hasAttribute("data-free")) args.choice = text; else if (text) args.note = text;
    }
    if (["stop", "cancel", "pause"].includes(action)) {
      const reason = text && action === "cancel" ? text : prompt("Reason (it goes into the decision record):", "");
      if (reason === null) return;
      args.reason = reason;
    } else if (["resume", "requeue", "unpause"].includes(action)) {
      args.reason = text || "from the control plane";
    }
    const all = (box || document).querySelectorAll("button[data-action]");
    all.forEach((x) => (x.disabled = true));
    acting++;
    let sent = false;
    try {
      const body = JSON.stringify({ action, args, request: uuid() });
      sent = true;
      const r = await fetch("/api/action", { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Factory-CP": "1" },
        body });
      const d = await r.json();
      const why = (d.out && (d.out.why || d.out.effect)) || d.why || "";
      say(action + ": " + d.status + (why ? " (" + why + ")" : ""), d.status === "applied" ? "ok" : "bad");
      if (note && d.status === "applied") note.value = "";
    } catch (e) {
      say(action + (sent ? ": no answer from the server" : ": not sent, the page has an error (" + e.message + ")"), "bad");
    }
    acting--;
    all.forEach((x) => (x.disabled = false));
    refresh();
  });

  // ---------- hover and focus details (text only, never html) ----------
  const tip = document.createElement("div");
  tip.id = "tip"; tip.setAttribute("role", "tooltip"); tip.hidden = true;
  document.body.append(tip);
  let tipFor = null;
  const tipped = (t) => (t.closest && !t.closest(".floor") ? t.closest("[data-tip]") : null);   // the floor has its own readout
  function hideTip() { tip.hidden = true; tipFor = null; }
  function showTip(el, x) {
    if (tipFor !== el) {
      tip.replaceChildren(...el.dataset.tip.split("\n").map((line, i) => {
        const e = document.createElement(i ? "span" : "b"); e.textContent = line; return e;
      }));
      tipFor = el;
    }
    tip.hidden = false;
    const r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    const cx = x === undefined || r.width < 60 ? r.left + r.width / 2 : x;
    tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, cx - w / 2)) + "px";
    const above = r.top - h - 8;
    tip.style.top = (above > 60 ? above : Math.min(innerHeight - h - 8, r.bottom + 8)) + "px";
  }
  document.addEventListener("pointermove", (e) => {
    const el = tipped(e.target);
    if (el) showTip(el, e.clientX);
    else if (tipFor && tipFor !== document.activeElement) hideTip();
  });
  document.addEventListener("focusin", (e) => { const el = tipped(e.target); if (el && el === e.target) showTip(el); else hideTip(); });
  document.addEventListener("focusout", hideTip);
  document.addEventListener("scroll", hideTip, true);

  // one tab stop per chart, arrow keys inside it
  function setup(root) {
    for (const g of root.querySelectorAll("[data-roving]")) {
      const marks = g.querySelectorAll("[data-key]");
      if (marks.length && !g.querySelector('[data-key][tabindex="0"]')) marks[marks.length - 1].tabIndex = 0;
    }
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") return hideTip();
    const g = e.target.closest && e.target.closest("[data-roving]");
    const step = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1, Home: -1e9, End: 1e9 }[e.key];
    if (!g || !step) return;
    const marks = [...g.querySelectorAll("[data-key]")].filter((m) => m.offsetParent), i = marks.indexOf(e.target);
    if (i < 0) return;
    e.preventDefault();
    const n = marks[Math.max(0, Math.min(marks.length - 1, i + step))];
    e.target.tabIndex = -1; n.tabIndex = 0; n.focus();
  });

  // ---------- running clocks ----------
  function dur(s) {   // the same form as html.ts dur()
    s = Math.max(0, s);
    if (s < 60) return Math.floor(s) + "s";
    if (s < 3600) return Math.floor(s / 60) + "m " + String(Math.floor(s % 60)).padStart(2, "0") + "s";
    if (s < 86400) return Math.floor(s / 3600) + "h " + String(Math.floor((s % 3600) / 60)).padStart(2, "0") + "m";
    return (s / 86400).toFixed(1) + " d";
  }
  function tick() { for (const t of document.querySelectorAll("[data-since]")) t.textContent = dur(Date.now() / 1000 - Number(t.dataset.since)); }
  tick(); setInterval(tick, 1000);

  setup(document);
  for (const s of document.querySelectorAll(".scroller")) {   // on a narrow screen, start at the current stage or the newest run
    const now = s.querySelector('[aria-current="step"]');
    s.scrollLeft = now ? now.offsetLeft - s.clientWidth / 2 : s.scrollWidth;
  }
})();
