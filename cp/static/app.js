// Live updates and owner actions. Every action is one POST with a fresh request id. The server and the
// factory CLI decide. Buttons are disabled until the answer arrives. A refresh keeps what you are doing:
// typed notes, focus and caret, open sections and scroll positions.
(function () {
  const live = document.getElementById("live");
  const toast = document.getElementById("toast");
  const last = new Map();          // fragment url -> the html shown now
  let composing = false, pressed = false, acting = 0, wanted = false, busy = false, answers = 0, toastTimer = 0;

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
    if (el.dataset.study) return "t:" + el.dataset.study;
    if (el.getAttribute("href")) return "h:" + el.getAttribute("href");
    return "";
  }
  function find(root, key) {
    if (!key) return null;
    const all = [...root.querySelectorAll("a,button,input,summary,[data-key]")].filter((el) => keyOf(el) === key);
    return all.find((el) => el.isConnected && el.getClientRects().length && el.tabIndex >= 0) || all[0] || null;   // the same study can stand in a drawing for each width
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
    for (const i of box.querySelectorAll("input.money,input.fld")) if (i.value !== i.defaultValue) { const n = find(root, keyOf(i)); if (n) n.value = i.value; }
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
      } else if (f.dataset.action || f.getAttribute("tabindex") === "-1") land(box, f);   // the pressed answer, or the question that had the focus, is gone: go on with what comes next
    }
  }
  function show(root, id, on) {
    const o = root.querySelector("#" + CSS.escape(id)), b = root.querySelector('[data-show="' + CSS.escape(id) + '"]');
    if (o && b) { o.hidden = !on; b.setAttribute("aria-expanded", on); }
  }
  async function text(url) { try { const r = await fetch(url, { credentials: "same-origin" }); return r.ok ? await r.text() : null; } catch (e) { return null; /* the next event retries */ } }
  async function part(el) {   // one part at once, before the rest of the page: the place of the answer
    if (!el) return; const url = el.dataset.frag, turn = el.turn, html = await text(url);
    if (html === null || !el.isConnected || el.dataset.frag !== url || el.turn !== turn) return;
    last.set(url + " " + (turn || 0), html); swap(el, html);
  }
  async function refresh() {
    if (composing || pressed || acting || busy) { wanted = true; return; }   // never under a click or a composed letter
    busy = true; wanted = false; const asked = answers;
    // what is asked for each part, and its turn (pick.js): when another study was chosen meanwhile, this answer is about the study before
    const boxes = [...document.querySelectorAll("[data-frag]")].map((el) => ({ el, url: el.dataset.frag, turn: el.turn }));
    const got = await Promise.all(boxes.map(({ url }) => text(url)));
    busy = false;
    if (composing || pressed || acting || asked !== answers) {   // asked before an answer was given: it may still show the old question
      wanted = true; return;
    }
    boxes.forEach(({ el, url, turn }, i) => {
      if (!el.isConnected || el.dataset.frag !== url || el.turn !== turn) { wanted = true; return; }   // too late: thrown away and asked again
      el.classList.toggle("stale", got[i] === null);   // the part still shows what it showed before, and says so
      const key = url + " " + (turn || 0);
      if (got[i] === null || last.get(key) === got[i]) return;
      last.set(key, got[i]);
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
    es.addEventListener("hello", (e) => { setLive("", "ok"); if (last.size || JSON.parse(e.data).read !== Number(document.body.dataset.read)) refresh(); });   // nothing that happened before the connection is missed
    es.addEventListener("ledger", (e) => {
      const d = JSON.parse(e.data);
      setLive("", "ok");
      refresh();
    });
    es.addEventListener("spec", () => { if (location.pathname === "/spec") location.reload(); });
    es.onerror = () => setLive("not connected, trying again", "bad");
  }

  // ---------- owner actions ----------
  // crypto.randomUUID exists only on https and localhost; the page is also used over plain http in a private network
  function uuid() {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
    return [h.slice(0, 8), h.slice(8, 12), h.slice(12, 16), h.slice(16, 20), h.slice(20)].join("-");
  }
  const AMOUNT = /ceiling|limit|usd|dollar|euro|[$€]|(?<![a-z0-9])[0-9]/i;   // the same rule as new_ceiling() in the experiment pack
  // the pressed button is gone: the focus goes to what comes next, never to the top of the page
  function land(host, b) {
    const seen = (el) => el && el.isConnected && el.getClientRects().length > 0, part = host?.closest("section") || host;
    const to = [b, host?.querySelector("[data-next],.ask[tabindex]"), host?.closest("[data-side]"), part?.querySelector("h2"), host?.querySelector("summary,button"), document.querySelector("h1")].find(seen);
    if (!to) return;
    if (!to.hasAttribute("tabindex") && !/^(A|BUTTON|SUMMARY)$/.test(to.tagName)) to.setAttribute("tabindex", "-1");
    to.focus({ preventScroll: true });
  }
  const WORD = { applied: "Saved.", already: "This was already answered.", conflict: "This changed while you looked at it. Read it again.", busy: "The factory is busy. Try again in a moment.",
    "no effect": "Your answer is saved, but the factory could not act on it" };
  const DONE = { stop: "Stopped. No new run starts.", resume: "New runs may start again.", pilot: "The factory runs.", pause: "Paused.", unpause: "Taken up again.", requeue: "The task is back in the queue.", cancel: "Cancelled.", later: "Put off. It is in the list of what waits.", back: "It needs you again.",
    approve: "Approved.", link: "The new link is ready. An older one has ended.", look: "You can look on.", ask: "Your question is in the interview. It is asked next.", end: "The interview is closed.", withdraw: "The card is withdrawn." };
  document.addEventListener("click", async (ev) => {
    const w = ev.target.closest("button[data-show]");
    if (w) return show(document, w.dataset.show, w.getAttribute("aria-expanded") !== "true");
    const b = ev.target.closest("button[data-action]");
    if (!b) return;
    const action = b.dataset.action, args = {};
    for (const k of ["record", "choice", "task", "project", "note", "item", "who"]) if (b.hasAttribute("data-" + k)) args[k] = b.getAttribute("data-" + k);
    if (b.hasAttribute("data-sha")) args.body_sha = b.getAttribute("data-sha");
    const box = b.closest(".tbox,.point,.stopbox"), note = box ? box.querySelector(b.hasAttribute("data-direct") ? "textarea.note" : "input.note") : null, text = note ? note.value.trim() : "";
    if (action === "answer") {
      const direct = b.hasAttribute("data-direct"), needsText = direct || b.hasAttribute("data-free") || /write a note|^change direction$/i.test(args.choice || "");
      if (needsText && !text) { note.focus(); say(direct ? "Write your direction first." : "Write a note first, then press the button.", "bad"); return; }
      if (direct) { args.choice = "other: direction from " + box.querySelector(".dir select").value; args.note = text; }
      else if (b.hasAttribute("data-free")) args.choice = text; else if (text) args.note = args.note ? args.note + ". " + text : text;   // the note of the choice and the owner's own: both go out
    }
    if (action === "approve") for (const i of box.querySelectorAll("[data-set]")) args[i.dataset.set] = i.value.trim();
    if (action === "approve" && args.who === "expert" && !args.role) { const i = box.querySelector("[data-set=role]"), d = i.closest("details"); if (d) d.open = true; i.focus(); say("Write who the expert is first, for example TLS engineer.", "bad"); return; }
    if (["ask", "withdraw"].includes(action)) { if (!text) { note.focus(); say(action === "ask" ? "Write your question first." : "Write the reason first.", "bad"); return; } args[action === "ask" ? "text" : "reason"] = text; }
    if (action === "end") { const why = prompt(b.dataset.why, ""); if (why === null) return; args.reason = why; }
    let sure = b.dataset.confirm || "";
    if (b.hasAttribute("data-ceiling")) {   // an amount has its own field, and the owner sees it once more before it counts
      const field = box.querySelector("input.money"), usd = field.value.trim();
      if (!/^\d{1,6}(\.\d{1,2})?$/.test(usd) || !(Number(usd) > 0)) { field.focus(); say("Write the new ceiling in its field first, for example 45.", "bad"); return; }
      if (AMOUNT.test(text)) { field.focus(); say("Your note names a ceiling or a number. Write the amount in the field for the new ceiling and leave it out of the note.", "bad"); return; }
      args.ceiling = usd; sure = "This sets the ceiling to $" + usd + "." + (sure ? "\n\n" + sure : "");
    }
    if (sure && !confirm(sure)) return;
    if (b.dataset.type) {
      const t = prompt(b.dataset.type, "");
      if (t === null) return;
      if (t.trim().toLowerCase() !== args.project.toLowerCase()) { say("Not started. You have to type " + args.project + ".", "bad"); return; }
      args.typed = t.trim();
    }
    if (["end", "withdraw"].includes(action)) { /* asked above */ }
    else if (b.dataset.reason) args.reason = b.dataset.reason;
    else if (action === "stop") args.reason = text;   // a stop asks nothing back, so nothing can cancel it by accident
    else if (["cancel", "pause"].includes(action)) {
      const reason = text && action === "cancel" ? text : prompt("Why? It goes into the record. You can leave it empty.", "");
      if (reason === null) return;
      args.reason = reason;
    } else if (["resume", "requeue", "unpause"].includes(action)) args.reason = text || "from the control plane";
    const all = (box || document).querySelectorAll("button[data-action]"), host = b.closest("[data-frag]");
    // what the page shows at this moment: the server refuses an answer that belongs to anything else
    const shown = { study: (b.closest("[data-side]")?.dataset.id ?? b.closest("[data-of]")?.dataset.of) || "" };
    all.forEach((x) => (x.disabled = true));
    acting++;
    let sent = false, done = false;
    try {
      const body = JSON.stringify({ action, args, shown, factory: b.dataset.factory, request: uuid() });
      sent = true;
      const r = await fetch("/api/action", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-Factory-CP": "1" }, body });
      const d = await r.json(), ok = done = d.status === "applied", why = d.why || (d.out && (d.out.why || (d.status === "no effect" ? d.out.effect.replace(/^REFUSED: /, "") : ""))) || "";
      if (ok) { answers++; if (note) note.value = ""; await part(host); }   // first the next question, then the word "Saved"
      if (d.status === "demo") say("This is the demo. Your answer is not saved.", "ok");
      else if (ok && action === "start") say(d.out.queued + " runs are queued. " + (d.out.running ? "The study runs now." : d.out.busy ? "The factory is already running and takes them next." : "But it did not start: " + d.out.why + "."), d.out.running || d.out.busy ? "ok" : "bad");
      else if (ok && d.out && d.out.link) { say(DONE[action], "ok"); privateLink(d.out, { ...b.dataset, role: args.role || b.dataset.role, minutes: args.minutes || b.dataset.minutes }, action === "look" ? "look" : args.who === "owner" || (action === "link" && !b.dataset.role) ? "mine" : "send"); }
      else if (ok) say(DONE[action] || (WORD.applied + (action === "answer" && b.classList.contains("go") && !b.closest(".notes") ? (b.dataset.then ? " " + b.dataset.then : b.hasAttribute("data-auto") ? " It goes on by itself within ten minutes." : " It goes on when you start the factory.") : "")), "ok");
      else say((WORD[d.status] || "Not accepted").replace(/[.]$/, why ? "" : ".") + (why ? ": " + why : d.status === "already" ? "" : ": the factory gave no reason. The request is in requests.jsonl"), "bad");
      if (ok && action === "stop") document.querySelector(".stopbox")?.closest("details")?.removeAttribute("open");
    } catch (e) {
      say(sent ? "No answer from the server. Look at the page before you press again." : "Not sent, the page has an error: " + e.message, "bad");
    }
    acting--;
    const lost = !document.activeElement || document.activeElement === document.body || document.activeElement.disabled;
    if (!done) all.forEach((x) => (x.disabled = false));   // after a success the old question stays locked until the page shows what comes next
    if (lost && !done) b.focus({ preventScroll: true });
    all.forEach((x) => (x.disabled = false));   // what is still on the page is no old question any more
    refresh();
    if (lost && done && (!document.activeElement || document.activeElement === document.body || !document.activeElement.isConnected)) land(host, b);
  });

  // ---------- the private link of an interview ----------
  // It came with the answer to a click. It stands in this window until it is closed, and nowhere else: not in the page, its address or a store of the browser
  function privateLink(out, of, kind) {
    document.querySelector("dialog.lnk")?.remove();
    const el = (tag, set = {}, ...kids) => { const e = document.createElement(tag); for (const k in set) if (k in e) e[k] = set[k]; else e.setAttribute(k, set[k]); e.append(...kids); return e; };
    const day = new Date(out.until * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }), near = /^https?:\/\/(127\.|localhost[:/]|\[::1\])/.test(out.link);
    const field = el("input", { className: "note", readOnly: true, value: out.link, autocomplete: "off", spellcheck: false, "aria-label": "The private link" });
    const mail = el("textarea", { className: "note", readOnly: true, rows: 9, autocomplete: "off", "aria-label": "Text for your mail", value: `Hello,\n\nwe need advice about ${of.field}. An AI asks you the questions in the browser, in writing, for about ${of.minutes} minutes. You can pause and come back.\n\nYour private link, valid until ${day}:\n${out.link}\n\nPlease do not pass it on. The page says first what is stored and who reads it.` });
    const copy = (from, label, cls = "") => { const b = el("button", { type: "button", className: cls }, label); b.onclick = () => { const d = from.closest("details"); if (d) d.open = true; from.focus(); from.select(); b.textContent = document.execCommand("copy") ? "Copied" : "Marked, now press Ctrl+C"; setTimeout(() => (b.textContent = label), 2000); }; return b; };
    const go = el("a", { className: "btn go", href: out.link, target: "_blank", rel: "noopener noreferrer" }, kind === "look" ? "Open and look on" : "Open my interview"), shut = el("button", { type: "button", onclick: () => box.close() }, "Close");
    const box = el("dialog", { className: "lnk", "aria-labelledby": "lnk-h" }, el("h2", { id: "lnk-h" }, kind === "look" ? `Look on: ${of.field}` : kind === "mine" ? `Your interview about ${of.field}` : `The private link for: ${of.role}`),
      el("p", {}, kind === "look" ? "This link only shows the interview. Nothing can be answered with it." : kind === "mine" ? "The interviewer asks, you answer in writing. You can pause and come back." : "Whoever has this link can answer in the name of the expert. Send it to that person only."),
      field, el("p", {}, el("b", {}, `Valid until ${day}.`), " It is shown only now. If it gets lost, make a new one."),
      el("div", { className: "opts" }, ...(kind === "send" ? [copy(field, "Copy the link", "go"), copy(mail, "Copy a text for your mail")] : [go, copy(field, "Copy the link")]), shut),
      ...(kind === "send" ? [el("details", {}, el("summary", {}, "Read the text for your mail"), mail)] : []),
      el("p", { className: "mut" }, `${near ? "This address works on this computer only. An address for others is set in config.json, as interviews. " : ""}The link works while this command runs: `, el("code", {}, of.serve)));
    const gone = () => { field.value = mail.value = ""; go.removeAttribute("href"); box.remove(); removeEventListener("pagehide", gone); };   // also when the browser keeps the page for the way back
    box.addEventListener("close", gone); addEventListener("pagehide", gone); document.body.append(box); box.showModal(); field.select(); box.querySelector(".go").focus();
  }

  // ---------- the catalog of views: the choice stays in this browser, and only the previews near the screen are drawn ----------
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-use],button[data-fav]"); if (!b) return;
    const all = (k) => [...document.querySelectorAll("button[data-" + k + "]")], on = (x) => x.getAttribute("aria-pressed") === "true", keep = (k, v) => (document.cookie = k + "=" + v + "; Path=/; SameSite=Strict; Max-Age=31536000");
    if (b.dataset.use) for (const x of all("use")) x.setAttribute("aria-pressed", x === b);
    else if (!on(b) && all("fav").filter(on).length >= 5) return say("The overview has room for 5 tabs. Take one away first.", "bad");
    else b.setAttribute("aria-pressed", !on(b));
    const first = all("use").find(on)?.dataset.use || "";
    for (const x of all("fav")) { x.disabled = x.dataset.fav === first; if (x.disabled) x.setAttribute("aria-pressed", true); }
    const tabs = all("fav").filter(on); if (tabs.length > 5) tabs.filter((x) => !x.disabled).at(-1).setAttribute("aria-pressed", false);
    keep("cp_view", first); keep("cp_tabs", all("fav").filter(on).map((x) => x.dataset.fav).join("."));
  });

  // ---------- the picture to keep: 2400 x 1350, codes and lab names only, drawn by the server in the theme of this page ----------
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-save]"); if (!b) return;
    try {
      const r = await fetch("/factory.svg" + (document.documentElement.dataset.theme === "dark" ? "?theme=dark" : ""), { credentials: "same-origin" }); if (!r.ok) throw new Error("the server gave no picture");
      const text = await r.text(); let blob = new Blob([text], { type: "image/svg+xml" });
      if (b.dataset.save === "png") {
        const img = new Image(); img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(text); await img.decode();
        const c = document.createElement("canvas"); c.width = 2400; c.height = 1350; c.getContext("2d").drawImage(img, 0, 0, 2400, 1350);
        blob = await new Promise((ok) => c.toBlob(ok, "image/png"));
      }
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "factory." + b.dataset.save; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    } catch (e) { say("Not saved: " + e.message, "bad"); }
  });

  // ---------- links into a folded part of the page ----------
  function unfold() {
    let el = null;
    try { el = location.hash.length > 1 ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null; } catch (e) { /* not an id */ }
    if (!el || !document.querySelector(".rep,.moneyp")) return;
    for (let d = el.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
    el.scrollIntoView();
  }
  addEventListener("hashchange", unfold);
  document.addEventListener("click", (ev) => { const a = ev.target.closest('.rep a[href^="#"],.moneyp a[href^="#"]'); if (a && a.hash === location.hash) unfold(); });   // the same link twice
  unfold();

  // ---------- running clocks ----------
  function span(s) {   // the same words as html.ts span()
    s = Math.max(0, s); const one = (n, w) => n + " " + w + (n === 1 ? "" : "s");
    return s < 60 ? one(Math.floor(s), "second") : s < 5370 ? one(Math.round(s / 60), "minute") : s < 171000 ? one(Math.round(s / 3600), "hour") : one(Math.round(s / 86400), "day");
  }
  function tick() { for (const t of document.querySelectorAll("[data-since]")) t.textContent = span(Date.now() / 1000 - Number(t.dataset.since)); }
  tick(); setInterval(tick, 1000);
  function old() {   // ages of the last event; they stand out when something runs and nothing was heard for too long
    for (const t of document.querySelectorAll("[data-ago]")) {
      const s = Date.now() / 1000 - Number(t.dataset.ago), a = t.closest(".age");
      t.textContent = span(s);
      if (a) a.classList.toggle("old", !!t.dataset.quiet && s > Number(t.dataset.quiet));
    }
  }
  old(); setInterval(old, 5000); document.addEventListener("cp:swapped", old);

})();
