// The factory floor in 3D: own small orthographic renderer on a canvas, no library. The scene comes as JSON with the page
// and again on every change of the ledger. The camera stays where you put it.
(() => {
  const root = document.getElementById("floor3d"); if (!root) return;
  let last = document.getElementById("floor3d-data").textContent;
  const cv = root.querySelector("canvas"), g = cv.getContext("2d"), tip = root.querySelector(".tip3");
  const still = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const COL = { you: "#F0B65C", run: "#8CCFE3", pause: "#64727F", stop: "#39434D", done: "#E8ECEF" };
  const INK = { you: "#20262D", run: "#20262D", pause: "#E8ECEF", stop: "#C3CBD3", done: "#20262D" };
  const rad = Math.PI / 180, L = 1000, PITCH = 68, BW = 42, BH = 16;
  // layout: one platform per lab type, one belt per lab
  const X0 = -30, X1 = L + 130; let plats, rows, depth, mid, moving;
  function build(data) {
    let y = 0; plats = []; rows = [];
    for (const t of data) {
      const y0 = y; y += 42;
      for (const l of t.labs) { rows.push({ ...l, kind: t.kind, stages: t.stages, y: y + BW / 2 }); y += PITCH; }
      plats.push({ name: t.name, kind: t.kind, stages: t.stages, end: t.end, y0, y1: y }); y += 66;
    }
    depth = Math.max(60, y - 66); mid = [(X0 + X1) / 2, depth / 2]; moving = rows.some((w) => w.items.some((i) => i.state === "run"));
  }
  build(JSON.parse(last));
  const PRE = { corner: [-27, 34], front: [0, 42], top: [0, 88] };
  const cam = { yaw: -27, pitch: 34, zoom: 1, px: 0, py: 0 }; let W = 0, H = 0, mode = "move", hits = [], tick = 0, seen = true;
  const R = () => { const a = cam.yaw * rad, p = cam.pitch * rad; return { c: Math.cos(a), s: Math.sin(a), sp: Math.sin(p), cp: Math.cos(p) }; };
  let r = R();
  const P = (x, yy, z = 0) => { const dx = x - mid[0], dy = yy - mid[1]; return [W / 2 + cam.px + (dx * r.c - dy * r.s) * cam.zoom, H / 2 + cam.py + ((dx * r.s + dy * r.c) * r.sp - z * r.cp) * cam.zoom]; };
  function fit() {   // the zoom and offset that show the whole floor with room for the labels
    const z = cam.zoom; cam.zoom = 1; cam.px = cam.py = 0; r = R();
    const q = [[X0, 0], [X1, 0], [X0, depth], [X1, depth]].flatMap(([a, b]) => [P(a, b), P(a, b, 60)]), xs = q.map((v) => v[0]), ys = q.map((v) => v[1]);
    const m = W < 600 ? 22 : 190, out = { zoom: Math.min((W - m - (W < 600 ? 22 : 70)) / (Math.max(...xs) - Math.min(...xs)), (H - 58) / (Math.max(...ys) - Math.min(...ys))) };
    out.px = (W / 2 - (Math.max(...xs) + Math.min(...xs)) / 2) * out.zoom + (W < 600 ? 0 : 60); out.py = (H / 2 - (Math.max(...ys) + Math.min(...ys)) / 2) * out.zoom - 4; cam.zoom = z; return out;
  }
  const shade = (hex, k) => "#" + [1, 3, 5].map((i) => Math.max(0, Math.min(255, Math.round(parseInt(hex.slice(i, i + 2), 16) * k))).toString(16).padStart(2, "0")).join("");
  function poly(pts, fill, stroke, w = 1) { g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = w; g.stroke(); } }
  function line(a, b, c, w) { g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.strokeStyle = c; g.lineWidth = w; g.stroke(); }
  function box(x0, y0, x1, y1, z0, z1, col, edge) {   // only the faces the camera sees
    const f = [[0, 1, r.c, x0, y1, x1, y1], [0, -1, -r.c, x0, y0, x1, y0], [1, 0, r.s, x1, y0, x1, y1], [-1, 0, -r.s, x0, y0, x0, y1]];
    for (const [nx, , v, a, b, c, d] of f) if (v > 0.001) poly([P(a, b, z0), P(c, d, z0), P(c, d, z1), P(a, b, z1)], shade(col, nx ? 0.58 : 0.74), edge && shade(edge, 0.8));
    poly([P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], col, edge);
  }
  function belt(w) {
    const a = w.y - BW / 2, b = w.y + BW / 2, n = w.stages.length, sw = L / n, z = BH + 6;
    box(0, a, L, b, 6, z, "#4A5763", "#75828F");
    const runs = w.items.filter((i) => i.state === "run").map((i) => (i.stage + 0.5) * sw), live = (x) => runs.some((q) => Math.abs(x - q) < 90);
    for (const q of runs) poly([P(Math.max(0, q - 90), a, z), P(Math.min(L, q + 90), a, z), P(Math.min(L, q + 90), b, z), P(Math.max(0, q - 90), b, z)], "#4C7482");
    for (let x = 20; x < L; x += 20) {
      const xx = live(x) ? x + (tick % 20) - 10 : x;
      if (w.kind === "r") line(P(xx, a, z), P(xx, b, z), "#2A333C", 1.4);
      else if (w.kind === "e") for (const d of [-11, 0, 11]) poly([P(xx - 3, w.y + d - 3, z), P(xx + 3, w.y + d - 3, z), P(xx + 3, w.y + d + 3, z), P(xx - 3, w.y + d + 3, z)], "#20262D");
      else line(P(xx, x % 40 ? a : w.y, z), P(xx, x % 40 ? w.y : b, z), "#2A333C", 1.4);
    }
    if (w.kind === "s") line(P(0, w.y, z), P(L, w.y, z), "#2A333C", 1.4);
    // gates and crates, far to near
    const things = [];
    w.stages.forEach((s, i) => { if (s.mark) things.push({ x: (i + 1) * sw - 3, gate: s.mark }); });
    const by = {}; w.items.forEach((i) => (by[i.stage] ??= []).push(i));
    for (const [st, list] of Object.entries(by)) list.forEach((i, k) => things.push({ x: (+st + 0.5) * sw + (k - (list.length - 1) / 2) * Math.min(36, (sw - 34) / Math.max(1, list.length - 1 || 1)), item: i }));
    things.sort((p, q) => (p.x - q.x) * (r.s >= 0 ? 1 : -1));
    for (const t of things) {
      if (t.gate) {
        const c = t.gate === "sign" ? "#F0B65C" : "#8794A1", far = r.c >= 0 ? a - 5 : b + 2, near = r.c >= 0 ? b + 2 : a - 5;
        box(t.x, far, t.x + 4, far + 3, 6, 50, c); box(t.x, Math.min(far, near), t.x + 4, Math.max(far, near) + 3, 47, 51, c); box(t.x, near, t.x + 4, near + 3, 6, 50, c);
      } else crate(t.x, w.y, 15, z, 28, t.item, w);
    }
    const pal = w.done.map((it, k) => ({ it, x: L + 44 + (k % 2) * 34, y: w.y + (k > 1 ? 1 : -1) * (w.done.length > 2 ? 15 : 0) }));
    if (pal.length) box(L + 22, w.y - 30, L + 100, w.y + 30, 4, 8, "#39434D", "#5A6672");
    pal.sort((p, q) => ((p.x - q.x) * r.s + (p.y - q.y) * r.c)).forEach((p) => crate(p.x, p.y, 12, 9, 20, { ...p.it, quiet: pal.length > 1 }, w));
    if (pal.length > 1) tags.push({ p: P(L + 61, w.y, 34), it: { id: w.reports + " finished", state: "done" }, rank: 3 });
  }
  let tags = [];
  function crate(x, yy, h, z, up, it, w) {
    const c = COL[it.state]; g.globalAlpha = 0.35; poly([P(x - h - 3, yy - h - 3, z), P(x + h + 6, yy - h - 3, z), P(x + h + 6, yy + h + 5, z), P(x - h - 3, yy + h + 5, z)], "#11151A"); g.globalAlpha = 1;
    box(x - h, yy - h, x + h, yy + h, z, z + up, c, it.state === "stop" ? "#8A96A1" : shade(c, 1.12));
    line(P(x - h, yy, z + up), P(x + h, yy, z + up), shade(c, 0.78), 1.5);
    const p = P(x, yy, z + up); hits.push({ p: P(x, yy, z + up / 2), rad: h * 1.5 * cam.zoom, it, w });
    if (!it.quiet) tags.push({ p, it, rank: { you: 0, run: 1, pause: 2, done: 3, stop: 4 }[it.state] });
  }
  function text(s, x, yy, { col = "#A9B3BD", size = 13, bold = false, align = "left" } = {}) { g.font = `${bold ? 600 : 400} ${size}px system-ui, sans-serif`; g.textAlign = align; g.textBaseline = "middle"; g.lineWidth = 4; g.strokeStyle = "#20262D"; g.lineJoin = "round"; g.strokeText(s, x, yy); g.fillStyle = col; g.fillText(s, x, yy); }
  function draw() {
    r = R(); const dpr = devicePixelRatio || 1; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); hits = []; tags = [];
    const order = (a, b) => (a - b) * (r.c >= 0 ? 1 : -1);
    for (const p of [...plats].sort((a, b) => order(a.y0, b.y0))) box(X0, p.y0, X1, p.y1, -10, 4, "#2C353F", "#55616D");
    for (const w of [...rows].sort((a, b) => order(a.y, b.y))) belt(w);
    // labels always face the viewer; a label that would cover another one is left out
    const used = [], room = (x, yy, w, h) => { const b = [x, yy, x + w, yy + h]; if (used.some((u) => b[0] < u[2] + 3 && b[2] > u[0] - 3 && b[1] < u[3] + 2 && b[3] > u[1] - 2)) return false; used.push(b); return true; };
    for (const t of tags.sort((a, b) => a.rank - b.rank)) {
      const s = t.it.id + (t.it.count ? "  " + t.it.count : "") + (t.it.state === "you" ? "  !" : ""); g.font = "600 13px system-ui, sans-serif";
      const w = g.measureText(s).width + 14, x = t.p[0] - w / 2, yy = t.p[1] - 30; if (!room(x, yy, w, 21)) continue;
      line([t.p[0], yy + 21], t.p, COL[t.it.state === "stop" ? "pause" : t.it.state], 1.2);
      g.beginPath(); g.roundRect(x, yy, w, 21, 4); g.fillStyle = COL[t.it.state]; g.fill(); if (t.it.state === "stop") { g.strokeStyle = "#8A96A1"; g.lineWidth = 1; g.stroke(); }
      g.fillStyle = INK[t.it.state]; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(s, x + 7, yy + 11);
    }
    const flip = P(0, 0)[0] > P(L, 0)[0], small = W < 600;
    for (const w of rows) {
      const q = P(flip ? L + 120 : X0, w.y, 4), n = small ? w.short : w.name; g.font = "600 14px system-ui, sans-serif"; const tw = g.measureText(n).width, x = small ? Math.max(4, q[0]) : q[0] - tw - 12;
      if (room(x, q[1] - 9, tw, 18)) text(n, x, q[1], { col: "#E8ECEF", size: 14, bold: true });
    }
    for (const p of plats) {
      const q = P(flip ? X1 : X0, r.c >= 0 ? p.y0 : p.y1, 4); g.font = "600 14px system-ui, sans-serif"; const w = g.measureText(p.name).width + 18, x = Math.max(4, Math.min(W - w - 4, q[0] - (small ? 0 : w / 2))), yy = [30, 24, 36, 18, 44, 12].map((o) => q[1] - o).find((v) => room(x, v, w, 24));
      if (yy !== undefined) { g.beginPath(); g.roundRect(x, yy, w, 24, 3); g.fillStyle = "#C3CBD3"; g.fill(); g.fillStyle = "#20262D"; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(p.name, x + 9, yy + 12.5); }
    }
    for (const p of plats) { const e = r.c >= 0 ? p.y1 : p.y0, n = p.stages.length; p.stages.concat({ name: p.end, at: L + 60 }).forEach((s, i) => { const q = P(s.at ?? ((i + 0.5) * L) / n, e, 4); g.font = "13px system-ui, sans-serif"; const w = g.measureText(s.name).width; if (room(q[0] - w / 2, q[1] + 5, w, 16)) text(s.name, q[0], q[1] + 13, { align: "center" }); }); }
  }
  let queued = false; const redraw = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; if (!root.hidden) draw(); }); } };
  let anim = 0; function go(to) {   // glide to a view
    const from = { ...cam }, t0 = performance.now(), id = ++anim; if (still) { Object.assign(cam, to); return redraw(); }
    (function f(t) { if (id !== anim) return; const k = Math.min(1, (t - t0) / 450), e = 1 - (1 - k) ** 3; for (const q in to) cam[q] = from[q] + (to[q] - from[q]) * e; draw(); if (k < 1) requestAnimationFrame(f); })(t0);
  }
  function view(name) { const [yaw, pitch] = PRE[name], keep = { ...cam }; cam.yaw = yaw; cam.pitch = pitch; const f = fit(); Object.assign(cam, keep); go({ yaw, pitch, ...f }); }
  const clampP = (v) => Math.max(12, Math.min(88, v));
  function zoomAt(k, x = W / 2, yy = H / 2) { const z = Math.max(0.25, Math.min(5, cam.zoom * k)), f = z / cam.zoom; cam.px = x - W / 2 - (x - W / 2 - cam.px) * f; cam.py = yy - H / 2 - (yy - H / 2 - cam.py) * f; cam.zoom = z; redraw(); }
  function turn(dx, dy) { anim++; cam.yaw = ((cam.yaw + dx + 540) % 360) - 180; cam.pitch = clampP(cam.pitch + dy); redraw(); }
  const ptr = new Map(); let pinch = null, moved = 0;
  const at = (e) => { const b = cv.getBoundingClientRect(), x = e.clientX - b.left, yy = e.clientY - b.top; return { x, yy, h: hits.filter((q) => Math.hypot(q.p[0] - x, q.p[1] - yy) < Math.max(12, q.rad)).pop() }; };
  cv.addEventListener("contextmenu", (e) => e.preventDefault());
  cv.addEventListener("pointerdown", (e) => { cv.focus({ preventScroll: true }); cv.setPointerCapture(e.pointerId); ptr.set(e.pointerId, [e.clientX, e.clientY]); anim++; moved = ptr.size > 1 || e.button ? 99 : 0; tip.hidden = true; pinch = null; cv.classList.add("on"); });
  const up = (e) => { ptr.delete(e.pointerId); pinch = null; if (!ptr.size) cv.classList.remove("on"); }; cv.addEventListener("pointerup", (e) => { const h = moved < 5 && ptr.size === 1 && at(e).h; up(e); if (h && h.it.pid) location.href = "/project/" + encodeURIComponent(h.it.pid); }); cv.addEventListener("pointercancel", up);
  cv.addEventListener("pointermove", (e) => {
    const b = cv.getBoundingClientRect(), o = ptr.get(e.pointerId);
    if (!o) { const { x, yy, h } = at(e); tip.hidden = !h; cv.style.cursor = h ? "pointer" : ""; if (h) { tip.textContent = `${h.it.id}: ${h.it.name}`; tip.style.left = Math.min(x + 14, W - 280) + "px"; tip.style.top = yy + 16 + "px"; } return; }
    const dx = e.clientX - o[0], dy = e.clientY - o[1]; moved += Math.abs(dx) + Math.abs(dy); ptr.set(e.pointerId, [e.clientX, e.clientY]);
    if (ptr.size === 2) { const [p, q] = [...ptr.values()], d = Math.hypot(p[0] - q[0], p[1] - q[1]), a = Math.atan2(q[1] - p[1], q[0] - p[0]) / rad; if (pinch) { zoomAt(d / pinch.d, (p[0] + q[0]) / 2 - b.left, (p[1] + q[1]) / 2 - b.top); let da = a - pinch.a; if (da > 180) da -= 360; if (da < -180) da += 360; turn(da, 0); } pinch = { d, a }; return; }
    if ((mode === "turn") !== (e.shiftKey || (e.buttons & 2) > 0)) turn(-dx * 0.35, dy * 0.3); else { cam.px += dx; cam.py += dy; redraw(); }
  });
  cv.addEventListener("pointerleave", () => { tip.hidden = true; });
  // the wheel zooms only once the floor is in use, so the page still scrolls past it
  cv.addEventListener("wheel", (e) => { if (!e.ctrlKey && document.activeElement !== cv) return; e.preventDefault(); const b = cv.getBoundingClientRect(); zoomAt(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015)), e.clientX - b.left, e.clientY - b.top); }, { passive: false });
  cv.addEventListener("keydown", (e) => {
    const k = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (k) { if (e.shiftKey) turn(k[0] * 6, -k[1] * 5); else { cam.px -= k[0] * 40; cam.py -= k[1] * 40; redraw(); } } else if (e.key === "+" || e.key === "=") zoomAt(1.2); else if (e.key === "-") zoomAt(1 / 1.2); else if (e.key === "0") view("corner"); else if (e.key === "Escape") return cv.blur(); else return;
    e.preventDefault();
  });
  root.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; e.stopPropagation(); const d = b.dataset;
    if (d.mode) { mode = d.mode; root.querySelectorAll("[data-mode]").forEach((q) => q.setAttribute("aria-pressed", q === b)); cv.dataset.m = mode; }
    if (d.view) view(d.view); if (d.zoom) zoomAt(+d.zoom);
    if ("full" in d) document.fullscreenElement ? document.exitFullscreen() : root.classList.contains("full") ? fill(false) : root.requestFullscreen().catch(() => fill(true)); });
  function fill(on) { root.classList.toggle("full", on); size(); }   // the browser said no to full screen: fill the page
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && root.classList.contains("full")) fill(false); });
  function size() { const b = cv.getBoundingClientRect(); if (!b.width) return; W = b.width; H = b.height; const d = devicePixelRatio || 1; cv.width = W * d; cv.height = H * d; Object.assign(cam, fit()); draw(); }
  new ResizeObserver(() => { if (!root.hidden) size(); }).observe(cv);
  new IntersectionObserver((e) => { seen = e[0].isIntersecting; }).observe(cv);
  let t0 = performance.now(), ticking = false;
  function animate() { if (!moving || still || ticking) return; ticking = true; t0 = performance.now(); (function f(t) { if (!moving) { ticking = false; return; } const dt = t - t0; if (dt > 33) { t0 = t; if (seen && !root.hidden && !document.hidden) { tick += Math.min(dt, 100) * 0.0125; draw(); } } requestAnimationFrame(f); })(t0); }
  animate();
  // the scene again after a change of the ledger: same camera, unless a lab came or went
  document.addEventListener("cp:ledger", async () => {
    try {
      const res = await fetch("/frag/floor3d", { credentials: "same-origin" }); if (!res.ok) return;
      const text = await res.text(); if (text === last) return;
      const n = rows.length; build(JSON.parse(text)); last = text;
      if (!root.hidden) { if (rows.length !== n) size(); else redraw(); } animate();
    } catch { /* the next change tries again */ }
  });
  // the switch between the flat belts and the 3D floor
  const mark = () => document.querySelectorAll("button[data-floor]").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.floor === "3d") === !root.hidden)));
  function show(k) { const d3 = k === "3d"; root.hidden = !d3; document.documentElement.classList.toggle("is3d", d3); mark(); try { localStorage.setItem("floor", k); } catch {} if (d3) size(); }
  document.addEventListener("click", (e) => { const b = e.target.closest("button[data-floor]"); if (b) show(b.dataset.floor); });
  document.addEventListener("cp:swapped", mark);   // app.js replaced the buttons
  let start = location.hash === "#3d" ? "3d" : null; try { start ??= localStorage.getItem("floor"); } catch {} show(start === "3d" ? "3d" : "flat");
  window.__floor = { cam, view };
})();
