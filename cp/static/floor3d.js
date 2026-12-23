// The factory floor in 3D: own small orthographic renderer on a canvas, no library. The scene comes as JSON with the page
// and again on every change of the ledger. The camera stays where you put it.
// What moves with purpose (belts, arms, scanners, the cart) moves only while something runs. Lamps, steam, dust, the
// clock and the cat are only there to make the room a nice place.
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
    depth = Math.max(60, y - 66); mid = [(X0 + X1) / 2, depth / 2]; moving = rows.some((w) => w.busy || w.items.some((i) => i.state === "run"));
  }
  build(JSON.parse(last));
  const PRE = { corner: [-27, 34], front: [0, 42], top: [0, 88] };
  const cam = { yaw: -27, pitch: 34, zoom: 1, px: 0, py: 0 }; let W = 0, H = 0, mode = "move", hits = [], tick = 0, seen = true;
  const R = () => { const a = cam.yaw * rad, p = cam.pitch * rad; return { c: Math.cos(a), s: Math.sin(a), sp: Math.sin(p), cp: Math.cos(p) }; };
  let r = R(), T = 0;   // T: seconds of room time, stands still when the reader asked for less motion
  // the room around the platforms: a wooden floor, two walls on the far sides, a corner to sit in
  const room = () => ({ x0: -70, x1: 1330, y0: -74, y1: depth + 70 });
  const P = (x, yy, z = 0) => { const dx = x - mid[0], dy = yy - mid[1]; return [W / 2 + cam.px + (dx * r.c - dy * r.s) * cam.zoom, H / 2 + cam.py + ((dx * r.s + dy * r.c) * r.sp - z * r.cp) * cam.zoom]; };
  function fit() {   // the zoom and offset that show the whole floor with room for the labels
    const z = cam.zoom; cam.zoom = 1; cam.px = cam.py = 0; r = R();
    const o = room(), q = [[o.x0, o.y0], [o.x1, o.y0], [o.x0, o.y1], [o.x1, o.y1]].flatMap(([a, b]) => [P(a, b), P(a, b, W < 600 ? 70 : 100)]), xs = q.map((v) => v[0]), ys = q.map((v) => v[1]);
    const m = W < 600 ? 14 : 150, out = { zoom: Math.min((W - m - (W < 600 ? 14 : 24)) / (Math.max(...xs) - Math.min(...xs)), (H - (W < 600 ? 40 : 34)) / (Math.max(...ys) - Math.min(...ys))) };
    out.px = (W / 2 - (Math.max(...xs) + Math.min(...xs)) / 2) * out.zoom + (W < 600 ? 0 : 50); out.py = (H / 2 - (Math.max(...ys) + Math.min(...ys)) / 2) * out.zoom - 4; cam.zoom = z; return out;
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
    const far = r.c >= 0 ? -1 : 1, busy = w.items.filter((i) => i.state === "run"), asks = w.items.filter((i) => i.state === "you");
    const spot = (i) => { const l = w.items.filter((q) => q.stage === i.stage), k = l.indexOf(i); return (i.stage + 0.5) * sw + (k - (l.length - 1) / 2) * Math.min(36, (sw - 34) / Math.max(1, l.length - 1 || 1)); };
    glow(L / 2, w.y, L * 0.62, "0,0,0", 0.16, 4, 0.12);
    for (const i of busy) robot(spot(i) - 34, w.y + far * 31, "work", spot(i), w.y, z + 28);
    for (const i of asks) robot(spot(i) - 34, w.y + far * 31, "ask");
    if (w.busy) robot(20, w.y + far * 31, "read"); else if (!busy.length && !asks.length) robot(20, w.y + far * 31, "sleep");
    for (let x = 14; x < L; x += 162) box(x, a + 3, x + 7, b - 3, 4, 8, "#39434D");
    box(-9, a - 2, 0, b + 2, 8, z + 3, "#5F6D7A", "#8794A1"); box(L, a - 2, L + 9, b + 2, 8, z + 3, "#5F6D7A", "#8794A1");
    box(0, a, L, b, 8, z, "#4A5763", "#75828F");
    const runs = w.items.filter((i) => i.state === "run").map((i) => (i.stage + 0.5) * sw), live = (x) => runs.some((q) => Math.abs(x - q) < 90);
    for (const q of runs) poly([P(Math.max(0, q - 90), a, z), P(Math.min(L, q + 90), a, z), P(Math.min(L, q + 90), b, z), P(Math.max(0, q - 90), b, z)], "#4C7482");
    for (let x = 20; x < L; x += 20) {
      const xx = live(x) ? x + (tick % 20) - 10 : x;
      if (w.kind === "r") line(P(xx, a, z), P(xx, b, z), "#2A333C", 1.4);
      else if (w.kind === "e") for (const d of [-11, 0, 11]) poly([P(xx - 3, w.y + d - 3, z), P(xx + 3, w.y + d - 3, z), P(xx + 3, w.y + d + 3, z), P(xx - 3, w.y + d + 3, z)], "#20262D");
      else line(P(xx, x % 40 ? a : w.y, z), P(xx, x % 40 ? w.y : b, z), "#2A333C", 1.4);
    }
    for (const e of [a, b]) line(P(0, e, z + 2), P(L, e, z + 2), "#8E9BA7", 1.6);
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
        const on = live(t.x), lamp = P(t.x + 2, w.y, 54); dot(lamp, 2.6, on ? "#8CCFE3" : t.gate === "sign" ? "#F0B65C" : "#5F6D7A"); if (on) halo(lamp, 16, "140,207,227", 0.45);
        if (on) { const h = z + 4 + (Math.sin(T * 2.4 + t.x) + 1) * 11; g.globalAlpha = 0.22; poly([P(t.x + 2, a, z), P(t.x + 2, b, z), P(t.x + 2, b, 47), P(t.x + 2, a, 47)], "#8CCFE3"); g.globalAlpha = 0.9; line(P(t.x + 2, a, h), P(t.x + 2, b, h), "#C9EEF8", 1.4); g.globalAlpha = 1; }
      } else crate(t.x, w.y, 15, z, 28, t.item, w);
    }
    const pal = w.done.map((it, k) => ({ it, x: L + 44 + (k % 2) * 34, y: w.y + (k > 1 ? 1 : -1) * (w.done.length > 2 ? 15 : 0) }));
    if (pal.length) box(L + 22, w.y - 30, L + 100, w.y + 30, 4, 8, "#39434D", "#5A6672");
    pal.sort((p, q) => ((p.x - q.x) * r.s + (p.y - q.y) * r.c)).forEach((p) => crate(p.x, p.y, 12, 9, 20, { ...p.it, quiet: pal.length > 1 }, w));
    if (pal.length > 1) tags.push({ p: P(L + 61, w.y, 34), it: { id: w.reports + " finished", state: "done" }, rank: 3 });
  }
  let tags = [];

  // ---------- light ----------
  const dot = (p, rad, c) => { g.beginPath(); g.arc(p[0], p[1], Math.max(0.6, rad * cam.zoom), 0, 7); g.fillStyle = c; g.fill(); };
  function halo(p, rad, rgb, a) { const q = rad * cam.zoom, d = g.createRadialGradient(p[0], p[1], 0, p[0], p[1], q); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = d; g.fillRect(p[0] - q, p[1] - q, 2 * q, 2 * q); }
  function glow(x, yy, rad, rgb, a, z = 5, flat = 1, mode = "source-over") {   // a round patch of light or shade that lies on the floor
    const p = P(x, yy, z), k = cam.zoom, dpr = devicePixelRatio || 1; g.save(); g.globalCompositeOperation = mode;
    g.setTransform(dpr * r.c * k, dpr * r.s * r.sp * k, dpr * -r.s * k * flat, dpr * r.c * r.sp * k * flat, dpr * p[0], dpr * p[1]);
    const d = g.createRadialGradient(0, 0, 0, 0, 0, rad); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(0.45, `rgba(${rgb},${a * 0.5})`); d.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = d; g.beginPath(); g.arc(0, 0, rad, 0, 7); g.fill(); g.restore();
  }
  const rnd = (n) => { const v = Math.sin(n * 127.1 + 11.7) * 43758.5453; return v - Math.floor(v); };   // the same "chance" on every frame
  const mix = (p, q, k) => "#" + [1, 3, 5].map((i) => Math.round(parseInt(p.slice(i, i + 2), 16) * (1 - k) + parseInt(q.slice(i, i + 2), 16) * k).toString(16).padStart(2, "0")).join("");
  const lamps = () => plats.flatMap((p) => [150, 500, 850].map((x, i) => ({ x, y: (p.y0 + p.y1) / 2, busy: rows.some((w) => w.y > p.y0 && w.y < p.y1 && (w.busy || w.items.some((q) => q.state === "run"))), n: i + p.y0 })));

  // ---------- the room ----------
  function wall(ax, ay, bx, by, h) {   // a point of the wall: u along it from 0 to 1, z up
    const at = (u, z) => P(ax + (bx - ax) * u, ay + (by - ay) * u, z), len = Math.hypot(bx - ax, by - ay);
    poly([at(0, -8), at(1, -8), at(1, h), at(0, h)], "#3A3836");
    for (let z = 10; z < h; z += 14) line(at(0, z), at(1, z), "#322F2E", 1);
    for (let z = -4, k = 0; z < h; z += 14, k++) for (let x = (k % 2) * 18; x < len; x += 36) line(at(x / len, z), at(x / len, Math.min(h, z + 14)), "#322F2E", 1);
    poly([at(0, -8), at(1, -8), at(1, 4), at(0, 4)], "#54443A"); poly([at(0, h), at(1, h), at(1, h + 5), at(0, h + 5)], "#6A5546");
    return { at, len, h };
  }
  function sky() {   // what is outside the windows, by the clock on the wall
    const h = new Date().getHours(); return h >= 8 && h < 16 ? ["#7FA6BE", "#C6D6DC"] : (h >= 16 && h < 19) || (h >= 6 && h < 8) ? ["#41506F", "#D99A6C"] : ["#18223A", "#3B4A6B"];
  }
  function win(w, u, wide, n) {
    const [s0, s1] = sky(), d = wide / w.len / 2, z0 = 34, z1 = 88, a = w.at(u - d, z0), b = w.at(u + d, z0), c = w.at(u + d, z1), e = w.at(u - d, z1), f = g.createLinearGradient(0, e[1], 0, a[1]); f.addColorStop(0, s0); f.addColorStop(1, s1);
    poly([a, b, c, e], f, "#7A6352", 3 * Math.min(1.4, cam.zoom));
    if (s0 === "#18223A") { for (let i = 0; i < 7; i++) { const q = w.at(u - d * 0.85 + rnd(n + i) * d * 1.7, z0 + 14 + rnd(n + i + 40) * 36); g.globalAlpha = 0.45 + 0.4 * Math.sin(T * 1.3 + i * 2); dot(q, 0.9, "#E8ECEF"); } g.globalAlpha = 1; if (n === 1 || n === 10) dot(w.at(u + d * 0.4, 74), 5, "#F3E7C9"); }
    line(w.at(u, z0), w.at(u, z1), "#7A6352", 2); line(w.at(u - d, 61), w.at(u + d, 61), "#7A6352", 2);
    poly([w.at(u - d - 0.004, z0 - 5), w.at(u + d + 0.004, z0 - 5), w.at(u + d + 0.004, z0), w.at(u - d - 0.004, z0)], "#8A705D");
  }
  function lights(w, n) {   // a string of small warm bulbs
    const N = Math.round(w.len / 34), at = (i) => w.at(i / N, w.h - 6 - 9 * Math.abs(Math.sin((i / N) * n * Math.PI)));
    for (let i = 0; i < N; i++) line(at(i), at(i + 1), "#23262A", 1);
    for (let i = 1; i < N; i++) { const p = at(i), k = 0.75 + 0.25 * Math.sin(T * 1.1 + i * 1.9); halo(p, 11, "255,196,120", 0.34 * k); dot(p, 1.7, "#FFE0AE"); }
  }
  function clock(w, u) {
    const c = w.at(u, 66), k = 13, now = new Date(), pt = (a, l) => w.at(u + (Math.sin(a) * l) / w.len, 66 + Math.cos(a) * l), ring = []; for (let i = 0; i < 24; i++) ring.push(pt(i * Math.PI / 12, k));
    poly(ring, "#E9DFCF", "#7A6352", 2); const m = (now.getMinutes() + now.getSeconds() / 60) / 60 * 2 * Math.PI, h = (now.getHours() % 12 + now.getMinutes() / 60) / 12 * 2 * Math.PI; line(c, pt(h, 6.5), "#20262D", 2); line(c, pt(m, 10), "#20262D", 1.3);
  }
  function plant(x, y, s = 1) {
    glow(x, y, 20 * s, "0,0,0", 0.3); box(x - 7 * s, y - 7 * s, x + 7 * s, y + 7 * s, 0, 13 * s, "#A0654A");
    for (let i = 0; i < 9; i++) { const a = i * 0.7 + 0.3, sway = Math.sin(T * 0.8 + i + x) * 1.6, l = (13 + 8 * rnd(i + x)) * s, h = (26 + 20 * rnd(i + x + 5)) * s; const p = P(x, y, 13 * s), q = P(x + Math.cos(a) * l + sway, y + Math.sin(a) * l, h), m = P(x + Math.cos(a) * l * 0.35, y + Math.sin(a) * l * 0.35, h * 0.95); g.beginPath(); g.moveTo(p[0], p[1]); g.quadraticCurveTo(m[0], m[1], q[0], q[1]); g.strokeStyle = i % 2 ? "#5E8C6A" : "#4B7559"; g.lineWidth = 3.4 * s * cam.zoom; g.lineCap = "round"; g.stroke(); g.lineCap = "butt"; }
  }
  function shelf(x0, y0, x1, y1) {   // books and jars, against a wall
    glow((x0 + x1) / 2, (y0 + y1) / 2, 50, "0,0,0", 0.25); box(x0, y0, x1, y1, 0, 74, "#5B4738", "#7A6352"); const X = x1 - x0 > y1 - y0, n = X ? x1 - x0 : y1 - y0;
    const side = X ? (r.c >= 0 ? y1 : y0) : (r.s >= 0 ? x1 : x0), at = (u, z) => (X ? P(x0 + u, side, z) : P(side, y0 + u, z)), C = ["#8C5A4A", "#5E7F8C", "#B08D57", "#6E7F5E", "#8A8F98", "#7B5E7B"];
    for (const z of [6, 29, 52]) { poly([at(4, z), at(n - 4, z), at(n - 4, z + 19), at(4, z + 19)], "#2E2622"); for (let u = 6, i = 0; u < n - 10; i++) { const b = 4 + rnd(i + z) * 4, h = 10 + rnd(i * 3 + z) * 7; if (rnd(i + z * 7) > 0.16) poly([at(u, z), at(u + b, z), at(u + b, z + h), at(u, z + h)], C[Math.floor(rnd(i * 5 + z) * 6)]); u += b + 0.8; } }
  }
  function steam(x, y, z) { for (let i = 0; i < 4; i++) { const k = (T * 0.28 + i / 4) % 1, p = P(x + Math.sin(T + i * 2 + k * 4) * 3, y, z + k * 26); g.globalAlpha = 0.26 * Math.sin(k * Math.PI); dot(p, 2 + k * 4, "#E8ECEF"); } g.globalAlpha = 1; }
  function chair(x, y) { glow(x, y, 46, "0,0,0", 0.3); box(x - 22, y - 22, x + 22, y + 22, 0, 15, "#7D4F43", "#93604F"); const parts = [[x - 22, y - 22, x + 22, y - 13, 38], [x + 13, y - 13, x + 22, y + 22, 24], [x - 22, y - 13, x - 13, y + 22, 24]]; parts.sort((p, q) => ((p[0] + p[2] - q[0] - q[2]) * r.s + (p[1] + p[3] - q[1] - q[3]) * r.c)).forEach((p) => box(p[0], p[1], p[2], p[3], 15, p[4], "#8A584A", "#A56C5B")); box(x - 9, y - 8, x + 9, y + 4, 15, 22, "#C9A66B"); }
  function cat(x, y) {   // asleep on the rug, breathing
    const b = 1 + 0.05 * Math.sin(T * 1.7), k = cam.zoom, c = P(x, y, 5), h = P(x + 11, y + 3, 7); glow(x, y, 22, "0,0,0", 0.35); g.fillStyle = "#C98F5A"; g.beginPath(); g.ellipse(c[0], c[1], 14 * k, 8 * k * b, 0, 0, 7); g.fill();
    g.strokeStyle = "#B47C4A"; g.lineWidth = 4 * k; g.lineCap = "round"; g.beginPath(); g.arc(c[0], c[1] + 1 * k, 13 * k, 0.5, 2.5 + 0.18 * Math.sin(T * 0.9)); g.stroke(); g.lineCap = "butt";
    g.fillStyle = "#D7A06C"; g.beginPath(); g.arc(h[0], h[1], 6 * k, 0, 7); g.fill(); for (const s of [-1, 1]) { g.beginPath(); g.moveTo(h[0] + s * 5.4 * k, h[1] - 2 * k); g.lineTo(h[0] + s * 4.4 * k, h[1] - 9 * k); g.lineTo(h[0] + s * 1 * k, h[1] - 5 * k); g.fill(); line([h[0] + s * 3.4 * k, h[1]], [h[0] + s * 1.3 * k, h[1] + 0.6 * k], "#5B3F28", 1); }
  }
  function nook() {   // the corner to sit in, next to the finished work
    const x = 1236, y = Math.min(depth - 40, Math.max(150, depth * 0.42)), o = room();
    glow(x, y, 118, "0,0,0", 0.2); glow(x, y, 86, "138,78,66", 0.95, 1); const ring = (q, c, w) => { const a = []; for (let i = 0; i < 40; i++) a.push(P(x + Math.cos(i * Math.PI / 20) * q, y + Math.sin(i * Math.PI / 20) * q, 1)); poly(a, null, c, w); }; ring(82, "#C08A66", 2); ring(68, "#A66A55", 2); ring(40, "#C08A66", 1.5);
    const things = [[x + 26, y - 40, () => chair(x + 26, y - 40)], [x - 30, y + 26, () => cat(x - 30, y + 26)], [x - 26, y - 40, () => { box(x - 37, y - 51, x - 15, y - 29, 0, 17, "#6A5546", "#8A705D"); box(x - 30, y - 44, x - 24, y - 38, 17, 23, "#E8ECEF"); steam(x - 27, y - 41, 24); }],
      [x + 66, y - 62, () => { line(P(x + 66, y - 62), P(x + 66, y - 62, 74), "#8A705D", 2.4); const a = P(x + 54, y - 62, 72), b = P(x + 78, y - 62, 72), c = P(x + 72, y - 62, 90), d = P(x + 60, y - 62, 90); halo(P(x + 66, y - 62, 76), 70, "255,190,110", 0.34); poly([a, b, c, d], "#FFD9A0"); }],
      [x + 62, y + 66, () => plant(x + 62, y + 66, 1.2)], [o.x1 - 22, y + 150, () => y + 190 < o.y1 && shelf(o.x1 - 26, y + 104, o.x1 - 8, y + 190)]];
    things.sort((p, q) => (p[0] - q[0]) * r.s + (p[1] - q[1]) * r.c).forEach((t) => t[2]());
  }
  function back() {   // everything that no belt can hide: floor, walls, platforms
    const o = room(), S = 26; poly([P(o.x0, o.y0, -8), P(o.x1, o.y0, -8), P(o.x1, o.y1, -8), P(o.x0, o.y1, -8)], "#3B322D");
    box(o.x0, o.y0, o.x1, o.y1, -18, -1, "#40362F", "#5B4A3E");
    for (let y = o.y0, i = 0; y < o.y1; y += S, i++) for (let x = o.x0 - rnd(i) * 160, j = 0; x < o.x1; x += 190, j++) { const a = Math.max(o.x0, x), b = Math.min(o.x1, x + 190), e = Math.min(o.y1, y + S); if (b > a) poly([P(a, y, -1), P(b, y, -1), P(b, e, -1), P(a, e, -1)], mix("#40362F", "#54463B", rnd(i * 31 + j)), "#352C27", 0.8); }
    const fy = r.c >= 0 ? o.y0 : o.y1, fx = r.s >= 0 ? o.x0 : o.x1, one = wall(o.x0, fy, o.x1, fy, 112), two = wall(fx, o.y0, fx, o.y1, 112);
    for (let i = 0; i < 6; i++) if (i !== 3) win(one, 0.09 + i * 0.165, 92, i); clock(one, 0.585);
    const m = Math.max(1, Math.floor(two.len / 230)); for (let i = 0; i < m; i++) win(two, (i + 0.5) / m, 84, i + 10);
    lights(one, 6); lights(two, m + 1);
    const inw = r.c >= 0 ? 1 : -1, sy = (d) => fy + inw * d, s2 = (x) => shelf(x, Math.min(sy(6), sy(22)), x + 84, Math.max(sy(6), sy(22)));
    [130, 640].forEach(s2); [40, 330, 560, 830, 1080].forEach((x, i) => plant(x, sy(24), 0.9 + 0.3 * rnd(i)));
    for (const p of [...plats].sort((a, b) => (a.y0 - b.y0) * inw)) { glow(500, (p.y0 + p.y1) / 2, 760, "0,0,0", 0.22, 0, (p.y1 - p.y0) / 1100); box(X0, p.y0, X1, p.y1, -1, 4, "#333D47", "#64717E"); for (let x = X0 + 40; x < X1; x += 40) line(P(x, p.y0, 4), P(x, p.y1, 4), "#2E3740", 1); }
  }
  function robot(x, y, job, tx, ty, tz) {   // the agent of a belt: at work, asking for you, reading for a new idea, or asleep
    const bob = job === "work" ? Math.sin(T * 5 + x) * 1.2 : 0, z = 4, c = job === "sleep" ? "#7C8894" : "#C3CBD3", e = job === "work" || job === "read" ? "#8CCFE3" : job === "ask" ? "#F0B65C" : "#4A5561";
    glow(x, y, 15, "0,0,0", 0.4); box(x - 9, y - 6, x - 2.5, y + 6, z, z + 6, "#39434D"); box(x + 2.5, y - 6, x + 9, y + 6, z, z + 6, "#39434D");
    const h = job === "sleep" ? 24 : 34; box(x - 11, y - 7.5, x + 11, y + 7.5, z + 6, z + h + bob, c, shade(c, 1.15)); const top = z + h + bob + 1.5; box(x - 9, y - 7, x + 9, y + 7, top, top + 15, shade(c, 1.08), shade(c, 1.2));
    const fy = r.c >= 0 ? y + 7.1 : y - 7.1; for (const s of [-4, 4]) job === "sleep" ? line(P(x + s - 1.6, fy, top + 7), P(x + s + 1.6, fy, top + 7), "#20262D", 1.4) : dot(P(x + s, fy, top + 8), 2.3, "#20262D");
    line(P(x, y, top + 15), P(x, y, top + 22), "#8794A1", 1.4); const an = P(x, y, top + 23); if (job !== "sleep") halo(an, 12, job === "ask" ? "240,182,92" : "140,207,227", 0.35 + 0.25 * Math.sin(T * 3)); dot(an, 2.8, e);
    if (job === "work") { const k = Math.sin(T * 3.2 + x), hx = tx + 7 * k, elbow = P((x + hx) / 2 + 5, (y + ty) / 2, tz + 20), hand = P(hx, ty, tz + 4 + 5 * Math.abs(k)); line(P(x + 11, y, z + 27 + bob), elbow, "#E8ECEF", 3 * cam.zoom); line(elbow, hand, "#C3CBD3", 2.4 * cam.zoom); dot(elbow, 2.4, "#8794A1"); dot(hand, 2.8, "#8CCFE3"); if (Math.abs(k) < 0.35) { halo(hand, 16, "200,238,248", 0.7); for (let i = 0; i < 4; i++) dot(P(hx + (rnd(i + Math.floor(T * 9)) - 0.5) * 20, ty, tz + rnd(i + 9 + Math.floor(T * 9)) * 14), 0.9, "#DDF4FA"); } }
    if (job === "read") { const k = Math.sin(T * 1.4) * 1.5; poly([P(x - 12, fy, z + 18 + k), P(x + 12, fy, z + 18 + k), P(x + 14, fy + (r.c >= 0 ? 6 : -6), z + 29 + k), P(x - 14, fy + (r.c >= 0 ? 6 : -6), z + 29 + k)], "#F4EFE4", "#B9AE9C"); }
    if (job === "ask") { const k = Math.sin(T * 4) * 5; line(P(x + 11, y, z + 26), P(x + 17 + k * 0.5, y, z + 54), "#E8ECEF", 3 * cam.zoom); dot(P(x + 17 + k * 0.5, y, z + 55), 3.4, "#F0B65C"); }
    if (job === "sleep") for (let i = 0; i < 2; i++) { const k = (T * 0.22 + i / 2) % 1, p = P(x + 8 + k * 9, y, top + 16 + k * 24); g.globalAlpha = 0.75 * Math.sin(k * Math.PI); g.font = `600 ${(7 + k * 5) * Math.max(0.8, cam.zoom)}px system-ui, sans-serif`; g.fillStyle = "#C3CBD3"; g.textAlign = "center"; g.fillText("z", p[0], p[1]); } g.globalAlpha = 1;
  }
  function cart(y, k) {   // carries a box along the aisle while something runs, else it is parked
    const path = still || !moving ? 0 : (T * 0.045 + k * 0.4) % 2, u = path > 1 ? 2 - path : path, e = u * u * (3 - 2 * u), x = 20 + e * (L + 40);
    glow(x, y, 24, "0,0,0", 0.4); box(x - 15, y - 8, x + 15, y + 8, 2, 9, "#6A7682", "#8E9BA7"); if (moving) box(x - 8, y - 6, x + 6, y + 6, 9, 20, "#A98660", "#C29D74"); for (const s of [-10, 10]) dot(P(x + s, r.c >= 0 ? y + 8 : y - 8, 2), 2.6, "#20262D");
    const l = P(x + (path > 1 ? -15 : 15), y, 7); dot(l, 1.8, moving ? "#8CCFE3" : "#4A5561"); if (moving) halo(l, 18, "140,207,227", 0.35);
  }
  function pendants() {   // the lamps, and the warm light they throw on everything below
    for (const l of lamps()) glow(l.x, l.y, 250, "255,186,110", l.busy ? 0.34 : 0.2, 14, 0.62, "soft-light");
    for (const l of lamps()) glow(l.x, l.y, 175, "255,190,120", l.busy ? 0.13 : 0.07, 14, 0.62, "lighter");
    if (cam.pitch < 70) for (const l of lamps()) { const sw = Math.sin(T * 0.6 + l.n) * 1.5, z = 128, c = P(l.x + sw, l.y, z), d = P(l.x, l.y, z + 60), f = g.createLinearGradient(0, d[1], 0, c[1]); f.addColorStop(0, "rgba(138,112,93,0)"); f.addColorStop(1, "rgba(138,112,93,1)"); line(d, c, f, 1.4);
      halo(c, 44, "255,196,120", l.busy ? 0.4 : 0.26); poly([P(l.x + sw - 13, l.y, z - 8), P(l.x + sw + 13, l.y, z - 8), P(l.x + sw + 5, l.y, z + 4), P(l.x + sw - 5, l.y, z + 4)], "#5F4C3E", "#8A705D"); dot(P(l.x + sw, l.y, z - 9), 4, "#FFE6BC"); }
    for (let i = 0; i < 26; i++) { const x = (rnd(i) * 1200 + T * (3 + 4 * rnd(i + 3))) % 1200, p = P(x, rnd(i + 50) * depth, 40 + 60 * rnd(i + 90) + Math.sin(T * 0.5 + i) * 8); g.globalAlpha = 0.14 + 0.2 * Math.max(0, Math.sin(T * 0.7 + i * 1.7)); dot(p, 1.1, "#FFE0AE"); } g.globalAlpha = 1;
  }
  function crate(x, yy, h, z, up, it, w) {
    const c = COL[it.state]; g.globalAlpha = 0.35; poly([P(x - h - 3, yy - h - 3, z), P(x + h + 6, yy - h - 3, z), P(x + h + 6, yy + h + 5, z), P(x - h - 3, yy + h + 5, z)], "#11151A"); g.globalAlpha = 1;
    box(x - h, yy - h, x + h, yy + h, z, z + up, c, it.state === "stop" ? "#8A96A1" : shade(c, 1.12));
    line(P(x - h, yy, z + up), P(x + h, yy, z + up), shade(c, 0.78), 1.5);
    const p = P(x, yy, z + up); hits.push({ p: P(x, yy, z + up / 2), rad: h * 1.5 * cam.zoom, it, w });
    if (!it.quiet) tags.push({ p, it, rank: { you: 0, run: 1, pause: 2, done: 3, stop: 4 }[it.state] });
  }
  function text(s, x, yy, { col = "#D3DAE0", size = 13, bold = false, align = "left" } = {}) { g.font = `${bold ? 600 : 400} ${size}px system-ui, sans-serif`; g.textAlign = align; g.textBaseline = "middle"; g.lineWidth = 4; g.strokeStyle = "rgba(28,30,34,.85)"; g.lineJoin = "round"; g.strokeText(s, x, yy); g.fillStyle = col; g.fillText(s, x, yy); }
  function draw() {
    r = R(); const dpr = devicePixelRatio || 1; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); hits = []; tags = [];
    const order = (a, b) => (a - b) * (r.c >= 0 ? 1 : -1);
    back(); if (r.s < 0) nook();   // the corner lies beyond the platforms, or in front of them
    const gaps = plats.slice(1).map((p, k) => ({ y: p.y0 - 33, cart: k }));
    for (const w of [...rows, ...gaps].sort((a, b) => order(a.y, b.y))) "cart" in w ? cart(w.y, w.cart) : belt(w);
    if (r.s >= 0) nook();
    pendants();
    // labels always face the viewer; a label that would cover another one is left out
    const used = [], free = (x, yy, w, h) => { const b = [x, yy, x + w, yy + h]; if (used.some((u) => b[0] < u[2] + 3 && b[2] > u[0] - 3 && b[1] < u[3] + 2 && b[3] > u[1] - 2)) return false; used.push(b); return true; };
    for (const t of tags.sort((a, b) => a.rank - b.rank)) {
      const s = t.it.id + (t.it.count ? "  " + t.it.count : "") + (t.it.state === "you" ? "  !" : ""); g.font = "600 13px system-ui, sans-serif";
      const w = g.measureText(s).width + 14, x = t.p[0] - w / 2, yy = t.p[1] - 30; if (!free(x, yy, w, 21)) continue;
      line([t.p[0], yy + 21], t.p, COL[t.it.state === "stop" ? "pause" : t.it.state], 1.2);
      g.beginPath(); g.roundRect(x, yy, w, 21, 4); g.fillStyle = COL[t.it.state]; g.fill(); if (t.it.state === "stop") { g.strokeStyle = "#8A96A1"; g.lineWidth = 1; g.stroke(); }
      g.fillStyle = INK[t.it.state]; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(s, x + 7, yy + 11);
    }
    const flip = P(0, 0)[0] > P(L, 0)[0], small = W < 600;
    for (const w of rows) {
      const q = P(flip ? L + 120 : X0, w.y, 4), n = small ? w.short : w.name; g.font = "600 14px system-ui, sans-serif"; const tw = g.measureText(n).width, x = small ? Math.max(4, q[0]) : q[0] - tw - 12;
      if (free(x, q[1] - 9, tw, 18)) text(n, x, q[1], { col: "#E8ECEF", size: 14, bold: true });
    }
    for (const p of plats) {
      const q = P(flip ? X1 : X0, r.c >= 0 ? p.y0 : p.y1, 4); g.font = "600 14px system-ui, sans-serif"; const w = g.measureText(p.name).width + 18, x = Math.max(4, Math.min(W - w - 4, q[0] - (small ? 0 : w / 2))), yy = [30, 24, 36, 18, 44, 12].map((o) => q[1] - o).find((v) => free(x, v, w, 24));
      if (yy !== undefined) { g.beginPath(); g.roundRect(x, yy, w, 24, 3); g.fillStyle = "#C3CBD3"; g.fill(); g.fillStyle = "#20262D"; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(p.name, x + 9, yy + 12.5); }
    }
    for (const p of plats) { const e = r.c >= 0 ? p.y1 : p.y0, n = p.stages.length; p.stages.concat({ name: p.end, at: L + 60 }).forEach((s, i) => { const q = P(s.at ?? ((i + 0.5) * L) / n, e, 4); g.font = "13px system-ui, sans-serif"; const w = g.measureText(s.name).width; if (free(q[0] - w / 2, q[1] + 5, w, 16)) text(s.name, q[0], q[1] + 13, { align: "center" }); }); }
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
  function animate() {   // thirty frames a second while something runs, fifteen for the room alone, none when nobody looks
    if (still || ticking) return; ticking = true; t0 = performance.now();
    (function f(t) { const dt = t - t0; if (dt > (moving ? 33 : 66)) { t0 = t; if (seen && !root.hidden && !document.hidden) { const d = Math.min(dt, 100); T += d / 1000; if (moving) tick += d * 0.0125; draw(); } } requestAnimationFrame(f); })(t0);
  }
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
  window.__floor = { cam, view, draw };
})();
