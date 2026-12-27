// Live updates and owner actions. Every action is one POST with a fresh request id. The server and the
// factory CLI decide. Buttons are disabled until the answer arrives. A refresh keeps what you are doing:
// typed notes, focus and caret, open sections and scroll positions.
(function () {
  const live = document.getElementById("live");
  const toast = document.getElementById("toast");
  const last = new Map();          // fragment url -> the html shown now
  let composing = false, pressed = false, acting = 0, wanted = false, busy = false, toastTimer = 0;

  function setLive(t, cls) { if (live) { live.textContent = t; live.className = cls || ""; } }
  function say(t, cls) {
    if (!toast) return;
    toast.textContent = t; toast.className = "on " + (cls || "");
    clearTimeout(toastTimer); toastTimer = setTimeout(() => (toast.className = ""), 8000);
  }

  // ---------- refresh without loss ----------
  // one key per control, stable over a refresh
  function keyOf(el) {
    if (el.dataset.key) return "k:" + el.dataset.key;
    if (el.dataset.show) return "w:" + el.dataset.show;
    if (el.dataset.action) return "a:" + ["action", "record", "task", "project", "choice", "item", "factory"].map((k) => el.getAttribute("data-" + k) || "").join("|");
    if (el.tagName === "SUMMARY" && el.parentElement.dataset.key) return "s:" + el.parentElement.dataset.key;
    if (el.getAttribute("href")) return "h:" + el.getAttribute("href");
    return "";
  }
  function find(root, key) {
    if (!key) return null;
    for (const el of root.querySelectorAll("a,button,input,summary,[data-key]")) if (keyOf(el) === key) return el;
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
    for (const o of box.querySelectorAll("ol.how:not([hidden])")) show(root, o.id, true);
    const kept = [];
    for (const i of box.querySelectorAll("input.note,textarea.note,select[data-key]")) {
      if (!i.value) continue;
      const n = find(root, keyOf(i));
      if (n) { n.value = i.value; continue; }
      if (i.tagName === "SELECT") continue;   // a choice alone is no text to keep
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
    box.replaceChildren(root);
    kept.forEach((c) => box.prepend(c));
    document.dispatchEvent(new CustomEvent("cp:swapped"));
    if (f) {
      const n = f.isConnected ? f : find(box, fk);
      if (n) {
        n.focus({ preventScroll: true });
        if (caret && n.setSelectionRange) { n.setSelectionRange(caret[0], caret[1]); n.scrollLeft = caret[2]; }
      }
    }
  }
  function show(root, id, on) {
    const o = root.querySelector("#" + CSS.escape(id)), b = root.querySelector('[data-show="' + CSS.escape(id) + '"]');
    if (o && b) { o.hidden = !on; b.setAttribute("aria-expanded", on); }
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
      el.classList.toggle("stale", got[i] === null);   // the part still shows what it showed before, and says so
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
    es.addEventListener("hello", () => { setLive("", "ok"); if (last.size) refresh(); document.dispatchEvent(new CustomEvent("cp:ledger")); });
    es.addEventListener("ledger", (e) => {
      const d = JSON.parse(e.data);
      setLive("", "ok");
      refresh();
      document.dispatchEvent(new CustomEvent("cp:ledger"));   // floor3d.js updates its scene in place
    });
    es.addEventListener("spec", () => { if (location.pathname === "/spec") location.reload(); });
    es.onerror = () => setLive("not connected, trying again", "bad");
  }

  // ---------- owner actions ----------
  // crypto.randomUUID exists only on https and localhost; the page is also used over plain http on the tailnet
  function uuid() {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
    return [h.slice(0, 8), h.slice(8, 12), h.slice(12, 16), h.slice(16, 20), h.slice(20)].join("-");
  }
  const WORD = { applied: "Saved.", already: "This was already answered.", conflict: "This changed while you looked at it. Read it again.", busy: "The factory is busy. Try again in a moment.",
    "no effect": "Your answer is saved, but the factory could not act on it" };
  const DONE = { stop: "Stopped. No new run starts.", resume: "New runs may start again.", pilot: "The factory runs.", pause: "Paused.", unpause: "Taken up again.", requeue: "The task is back in the queue.", cancel: "Cancelled.", later: "Put off. It is in the list of waiting projects.", back: "It is back under “Needs you”." };
  document.addEventListener("click", async (ev) => {
    const w = ev.target.closest("button[data-show]");
    if (w) return show(document, w.dataset.show, w.getAttribute("aria-expanded") !== "true");
    const b = ev.target.closest("button[data-action]");
    if (!b) return;
    const action = b.dataset.action, args = {};
    for (const k of ["record", "choice", "task", "project", "note", "item"]) if (b.hasAttribute("data-" + k)) args[k] = b.getAttribute("data-" + k);
    if (b.hasAttribute("data-sha")) args.body_sha = b.getAttribute("data-sha");
    const box = b.closest(".point,.stopbox"), note = box ? box.querySelector(b.hasAttribute("data-direct") ? "textarea.note" : "input.note") : null, text = note ? note.value.trim() : "";
    if (action === "answer") {
      const direct = b.hasAttribute("data-direct"), needsText = direct || b.hasAttribute("data-free") || /write a note/i.test(args.choice || "");
      if (needsText && !text) { note.focus(); say(direct ? "Write your direction first." : "Write a note first, then press the button.", "bad"); return; }
      if (direct) { args.choice = "other: direction from " + box.querySelector(".dir select").value; args.note = text; }
      else if (b.hasAttribute("data-free")) args.choice = text; else if (text) args.note = text;
    }
    if (b.dataset.confirm && !confirm(b.dataset.confirm)) return;
    if (b.dataset.type) {
      const t = prompt(b.dataset.type, "");
      if (t === null) return;
      if (t.trim().toLowerCase() !== args.project.toLowerCase()) { say("Not started. You have to type " + args.project + ".", "bad"); return; }
      args.typed = t.trim();
    }
    if (b.dataset.reason) args.reason = b.dataset.reason;
    else if (action === "stop") args.reason = text;   // a stop asks nothing back, so nothing can cancel it by accident
    else if (["cancel", "pause"].includes(action)) {
      const reason = text && action === "cancel" ? text : prompt("Why? It goes into the record. You can leave it empty.", "");
      if (reason === null) return;
      args.reason = reason;
    } else if (["resume", "requeue", "unpause"].includes(action)) args.reason = text || "from the control plane";
    const all = (box || document).querySelectorAll("button[data-action]");
    all.forEach((x) => (x.disabled = true));
    acting++;
    let sent = false;
    try {
      const body = JSON.stringify({ action, args, factory: b.dataset.factory, request: uuid() });
      sent = true;
      const r = await fetch("/api/action", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-Factory-CP": "1" }, body });
      const d = await r.json(), ok = d.status === "applied", why = d.why || (d.out && (d.out.why || (d.status === "no effect" ? d.out.effect.replace(/^REFUSED: /, "") : ""))) || "";
      if (ok && action === "start") say(d.out.queued + " runs are queued. " + (d.out.running ? "The study runs now." : d.out.busy ? "The factory is already running and takes them next." : "But it did not start: " + d.out.why + "."), d.out.running || d.out.busy ? "ok" : "bad");
      else if (ok) say(DONE[action] || (WORD.applied + (action === "answer" && b.classList.contains("go") && !b.closest(".notes") ? (b.hasAttribute("data-auto") ? " It goes on by itself within ten minutes." : " It goes on when you start the factory.") : "")), "ok");
      else say((WORD[d.status] || "Not accepted") + (why ? ": " + why : ""), "bad");
      if (note && ok) note.value = "";
      if (ok && action === "stop") b.closest("details").open = false;
    } catch (e) {
      say(sent ? "No answer from the server. Look at the page before you press again." : "Not sent, the page has an error: " + e.message, "bad");
    }
    acting--;
    all.forEach((x) => (x.disabled = false));
    refresh();
  });

  // ---------- links into a folded part of the page ----------
  function unfold() {
    let el = null;
    try { el = location.hash.length > 1 ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null; } catch (e) { /* not an id */ }
    if (!el || !document.querySelector(".rep")) return;
    for (let d = el.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
    el.scrollIntoView();
  }
  addEventListener("hashchange", unfold);
  document.addEventListener("click", (ev) => { const a = ev.target.closest('.rep a[href^="#"]'); if (a && a.hash === location.hash) unfold(); });   // the same link twice
  unfold();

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
  function old() {   // ages of the last event; amber when something runs and nothing was heard for too long
    for (const t of document.querySelectorAll("[data-ago]")) {
      const s = Date.now() / 1000 - Number(t.dataset.ago), a = t.closest(".age");
      t.textContent = s < 3600 && s >= 60 ? Math.floor(s / 60) + "m" : dur(s);
      if (a) a.classList.toggle("old", !!t.dataset.quiet && s > Number(t.dataset.quiet));
    }
  }
  old(); setInterval(old, 5000); document.addEventListener("cp:swapped", old);

})();
