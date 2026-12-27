// The isometric view: the switch to it, the three steps (all labs, one lab, one study), and the picture to keep.
// The server draws everything. Links work without this script; with it a click stays on the page.
(() => {
  const root = document.getElementById("iso"); if (!root) return;
  const view = root.querySelector("[data-iso-view]"), card = root.querySelector("[data-iso-card]"), body = root.querySelector("[data-iso-body]"), back = root.querySelector('[data-iso="back"]'), name = root.querySelector("[data-iso-lab]"), hint = root.querySelector("[data-iso-hint]");
  let lab = "", focus = "", from = null, turn = 0, size = "";
  const get = async (url) => { try { const r = await fetch(url, { credentials: "same-origin" }); return r.ok ? await r.text() : null; } catch { return null; } };
  const find = (box, attr, value) => [...box.querySelectorAll(`[${attr}]`)].find((e) => e.getAttribute(attr) === value);

  // the view for this window: about 150 px of page stand above it. With an open card the chosen lab stands left of it.
  const fits = () => [Math.max(1180, Math.min(1440, root.clientWidth)), Math.max(560, Math.min(740, innerHeight - 160))];
  async function redraw(id = turn) {
    if (root.hidden || !root.clientWidth) return false;
    const [w, h] = fits(), q = new URLSearchParams({ w, h }); if (lab) q.set("lab", lab);
    if (focus) { q.set("focus", focus); q.set("free", (1 - (Math.min(392, root.clientWidth * 0.5) + 60) / root.clientWidth).toFixed(3)); }
    const url = "/frag/iso?" + q; if (url === view.dataset.frag) return true;
    const html = await get(url); if (id !== turn || !html) return false;
    view.dataset.frag = url; view.innerHTML = html; size = `${w} ${h}`; mark();
    return true;
  }
  // step 2: one lab, and back
  async function zoom(to, title) {
    const id = ++turn, was = lab, wasFocus = focus; lab = to; focus = "";
    if (!(await redraw(id))) { if (id === turn) { lab = was; focus = wasFocus; } return; }
    hide(); back.hidden = !to; name.textContent = title || ""; hint.hidden = !!to;
    (to ? back : find(view, "data-lab", was))?.focus({ preventScroll: true });
  }
  // step 3: one study, or the list behind "+n"
  async function open(url, key, near) {
    const id = ++turn, html = await get(url); if (id !== turn) return;
    if (html === null) { body.textContent = "This could not be read. Try again."; delete body.dataset.frag; } else { body.innerHTML = html; body.dataset.frag = url; }
    from ??= key; card.hidden = false; card.scrollTop = 0; mark(); card.focus({ preventScroll: true });
    focus = near || focus; redraw(id);
  }
  function hide() { card.hidden = true; body.replaceChildren(); delete body.dataset.frag; from = null; mark(); }
  async function close() {
    if (card.hidden) return;
    const id = ++turn, key = from; hide(); focus = ""; await redraw(id);
    if (id === turn && key) find(view, key[0], key[1])?.focus({ preventScroll: true });
  }
  const shown = () => (body.dataset.frag || "").match(/^\/frag\/study\/(.+)$/)?.[1];
  function mark() { const id = shown(); view.querySelectorAll("[data-study]").forEach((a) => a.classList.toggle("hot", !!id && a.dataset.study === decodeURIComponent(id))); }

  root.addEventListener("click", (e) => {
    const a = e.target.closest("a"), b = e.target.closest("button[data-iso]");
    if (b) { const k = b.dataset.iso; if (k === "back") zoom(""); else if (k === "close") close(); else save(k); return; }
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    const d = a.dataset, inside = view.contains(a);
    if (d.study) { e.preventDefault(); if (inside) from = ["data-study", d.study]; open("/frag/study/" + encodeURIComponent(d.study), ["data-study", d.study], d.in); }
    else if (d.more) { e.preventDefault(); from = ["data-more", d.more]; open("/frag/cell/" + d.more, from, d.in); }
    else if (d.lab) { e.preventDefault(); zoom(d.lab, a.textContent); }
  });
  // Escape goes back one step; in a note it stays in the note
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || root.hidden || e.defaultPrevented || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "")) return;
    if (!card.hidden) close(); else if (lab) zoom("");
  });

  // the picture: 2400 x 1350, codes only, drawn by the server
  async function save(kind) {
    const url = "/factory.svg" + (lab ? "?lab=" + encodeURIComponent(lab) : ""), text = await get(url); if (!text) return;
    let blob = new Blob([text], { type: "image/svg+xml" });
    if (kind === "png") {
      const img = new Image(); img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(text);
      try { await img.decode(); } catch { return; }
      const c = document.createElement("canvas"); c.width = 2400; c.height = 1350; c.getContext("2d").drawImage(img, 0, 0, 2400, 1350);
      blob = await new Promise((r) => c.toBlob(r, "image/png")); if (!blob) return;
    }
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "factory." + kind; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }

  // the switch between the flat belts and this view
  const press = () => document.querySelectorAll("button[data-floor]").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.floor === "iso") === !root.hidden)));
  function show(k) { root.hidden = k !== "iso"; document.documentElement.classList.toggle("isoon", k === "iso"); press(); redraw(); try { localStorage.setItem("floor", k); } catch { /* private window */ } }
  document.addEventListener("click", (e) => { const b = e.target.closest("button[data-floor]"); if (b) show(b.dataset.floor); });
  let wait = 0; addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(() => { if (size !== fits().join(" ")) redraw(); }, 150); });
  document.addEventListener("cp:swapped", () => { press(); mark(); });   // app.js replaced a part of the page
  let start = location.hash === "#iso" ? "iso" : null; try { start ??= localStorage.getItem("floor"); } catch { /* private window */ }
  show(start === "iso" || start === "3d" ? "iso" : "flat");   // "3d" is what the old view left behind
})();
