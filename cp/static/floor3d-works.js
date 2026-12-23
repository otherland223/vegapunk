// The factory floor in 3D: own small orthographic renderer on a canvas, no library. The scene comes as JSON with the page
// and again on every change of the ledger. The camera stays where you put it.
// This look is a steel works. Hammers, presses, flywheels, gears, the transfer car and the belts move only while something
// runs. Slow steam and the furnace glow are only there for the hall. Amber and ice are states, the fire is deep red.
(() => {
  const root = document.getElementById("floor3d"); if (!root) return;
  let last = document.getElementById("floor3d-data").textContent;
  const cv = root.querySelector("canvas"), tip = root.querySelector(".tip3"); let g = cv.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const COL = { you: "#F0B65C", run: "#8CCFE3", pause: "#64727F", stop: "#39434D", done: "#E8ECEF" };
  const INK = { you: "#20262D", run: "#20262D", pause: "#E8ECEF", stop: "#C3CBD3", done: "#20262D" };
  const rad = Math.PI / 180, L = 1000, PITCH = 68, BW = 42, BH = 16;
  // layout: one steel deck per lab type, one belt per lab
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
  let r = R(), T = 0;   // T: seconds of hall time, stands still when the reader asked for less motion
  // the hall: the strip for the big machines is always on the far side, so nothing tall ever stands in front of a belt
  const WALL = 122, STRIP = 116, near = () => (r.c >= 0 ? 1 : -1);
  const room = () => ({ x0: -78, x1: 1322, y0: r.c >= 0 ? -STRIP : -44, y1: depth + (r.c >= 0 ? 44 : STRIP) });
  const P = (x, yy, z = 0) => { const dx = x - mid[0], dy = yy - mid[1]; return [W / 2 + cam.px + (dx * r.c - dy * r.s) * cam.zoom, H / 2 + cam.py + ((dx * r.s + dy * r.c) * r.sp - z * r.cp) * cam.zoom]; };
  function fit() {   // the zoom and offset that show the whole floor with room for the labels
    const z = cam.zoom; cam.zoom = 1; cam.px = cam.py = 0; r = R();
    const o = room(), q = [[o.x0, o.y0], [o.x1, o.y0], [o.x0, o.y1], [o.x1, o.y1]].flatMap(([a, b]) => [P(a, b, -14), P(a, b, W < 600 ? 80 : 138)]), xs = q.map((v) => v[0]), ys = q.map((v) => v[1]);
    const m = W < 600 ? 14 : 150, out = { zoom: Math.min((W - m - (W < 600 ? 14 : 24)) / (Math.max(...xs) - Math.min(...xs)), (H - (W < 600 ? 40 : 26)) / (Math.max(...ys) - Math.min(...ys))) };
    out.px = (W / 2 - (Math.max(...xs) + Math.min(...xs)) / 2) * out.zoom + (W < 600 ? 0 : 50); out.py = (H / 2 - (Math.max(...ys) + Math.min(...ys)) / 2) * out.zoom; cam.zoom = z; return out;
  }

  // ---------- drawing tools ----------
  const shade = (hex, k) => "#" + [1, 3, 5].map((i) => Math.max(0, Math.min(255, Math.round(parseInt(hex.slice(i, i + 2), 16) * k))).toString(16).padStart(2, "0")).join("");
  function poly(pts, fill, stroke, w = 1) { g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = w; g.stroke(); } }
  function line(a, b, c, w) { g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.strokeStyle = c; g.lineWidth = w; g.stroke(); }
  function box(x0, y0, x1, y1, z0, z1, col, edge) {   // only the faces the camera sees
    const f = [[0, 1, r.c, x0, y1, x1, y1], [0, -1, -r.c, x0, y0, x1, y0], [1, 0, r.s, x1, y0, x1, y1], [-1, 0, -r.s, x0, y0, x0, y1]];
    for (const [nx, , v, a, b, c, d] of f) if (v > 0.001) poly([P(a, b, z0), P(c, d, z0), P(c, d, z1), P(a, b, z1)], shade(col, nx ? 0.5 : 0.72), edge && shade(edge, 0.7));
    poly([P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], col, edge);
  }
  // draw flat art on any plane of the hall in hall units: o is the origin, u and v are the two directions
  function plane(o, u, v, fn) {
    const a = P(o[0], o[1], o[2]), b = P(o[0] + u[0], o[1] + u[1], o[2] + u[2]), c = P(o[0] + v[0], o[1] + v[1], o[2] + v[2]);
    g.save(); g.transform(b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1], a[0], a[1]); fn(); g.restore();
  }
  const flat = (x, y, z, fn) => plane([x, y, z], [1, 0, 0], [0, 1, 0], fn), upright = (x, y, z, fn) => plane([x, y, z], [1, 0, 0], [0, 0, 1], fn);
  const rect = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(x, y, w, h); };
  const disc = (x, y, q, c) => { g.beginPath(); g.arc(x, y, q, 0, 7); g.fillStyle = c; g.fill(); };
  const ring = (x, y, q, c, w) => { g.beginPath(); g.arc(x, y, q, 0, 7); g.strokeStyle = c; g.lineWidth = w; g.stroke(); };
  const bar = (x0, y0, x1, y1, c, w) => { g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.strokeStyle = c; g.lineWidth = w; g.stroke(); };
  function drum(x, y, r0, r1, z0, z1, col, top) {   // a round body that stands on the floor
    const a = P(x, y, z0), b = P(x, y, z1), k = cam.zoom, q0 = r0 * k, q1 = r1 * k, m = Math.max(q0, q1), f = g.createLinearGradient(a[0] - m, 0, a[0] + m, 0);
    [[0, 0.42], [0.22, 0.8], [0.36, 1.2], [0.52, 0.86], [1, 0.34]].forEach(([s, v]) => f.addColorStop(s, shade(col, v)));
    g.beginPath(); g.ellipse(a[0], a[1], q0, q0 * r.sp, 0, 0, Math.PI); g.lineTo(b[0] - q1, b[1]); g.ellipse(b[0], b[1], q1, q1 * r.sp, 0, Math.PI, 0); g.closePath(); g.fillStyle = f; g.fill();
    g.beginPath(); g.ellipse(b[0], b[1], q1, q1 * r.sp, 0, 0, 7); g.fillStyle = top || shade(col, 1.12); g.fill(); g.strokeStyle = shade(col, 1.5); g.lineWidth = 1; g.stroke();
  }
  const dot = (p, q, c) => { g.beginPath(); g.arc(p[0], p[1], Math.max(0.6, q * cam.zoom), 0, 7); g.fillStyle = c; g.fill(); };
  function halo(p, size, rgb, a) { const q = size * cam.zoom, d = g.createRadialGradient(p[0], p[1], 0, p[0], p[1], q); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(0.4, `rgba(${rgb},${a * 0.36})`); d.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = d; g.fillRect(p[0] - q, p[1] - q, 2 * q, 2 * q); }
  function glow(x, yy, q, rgb, a, z = 5, squash = 1, blend = "source-over") {   // a round patch of light or shade that lies on the floor
    flat(x, yy, z, () => { g.globalCompositeOperation = blend; g.scale(1, squash); const d = g.createRadialGradient(0, 0, 0, 0, 0, q); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(0.45, `rgba(${rgb},${a * 0.5})`); d.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = d; g.beginPath(); g.arc(0, 0, q, 0, 7); g.fill(); });
  }
  const rnd = (n) => { const v = Math.sin(n * 127.1 + 11.7) * 43758.5453; return v - Math.floor(v); };   // the same "chance" on every frame
  const LAMP = "214,224,236", HOT = "226,62,24", hot = () => (moving ? 1 : 0.5) * (0.9 + 0.1 * Math.sin(T * 1.9) * Math.sin(T * 0.7 + 1));
  function bars(list, c, w) { g.beginPath(); for (const [a, b, d, e] of list) { g.moveTo(a, b); g.lineTo(d, e); } g.strokeStyle = c; g.lineWidth = w; g.stroke(); }   // many lines, one stroke
  function rivets(list, q, c) { g.beginPath(); for (const [x, y] of list) g.rect(x - q, y - q, 2 * q, 2 * q); g.fillStyle = c; g.fill(); }
  const every = (from, to, step, fn) => { const o = []; for (let x = from; x < to; x += step) o.push(fn(x)); return o; };
  const gears = {}; function gear(n, q, d = 2.4) {   // the outline of a gear with n teeth, made once
    return gears[n + "/" + q] ??= (() => { const p = new Path2D(), s = (2 * Math.PI) / n; for (let i = 0; i < n; i++) for (const [a, m] of [[-0.3, -1], [-0.17, 1], [0.17, 1], [0.3, -1]]) p[i || a > -0.3 ? "lineTo" : "moveTo"](Math.cos((i + a) * s) * (q + m * d), Math.sin((i + a) * s) * (q + m * d)); p.closePath(); return p; })();
  }
  function stroke(t) {   // a heavy blow: falls fast, rests, rises slowly. 0 is up, 1 is down
    const p = t - Math.floor(t); return p < 0.1 ? (p / 0.1) ** 2.4 : p < 0.26 ? 1 : p < 0.74 ? 1 - (1 - Math.cos(((p - 0.26) / 0.48) * Math.PI)) / 2 : 0;
  }
  const hit = (t) => { const p = t - Math.floor(t); return p < 0.09 || p > 0.34 ? 0 : 1 - (p - 0.09) / 0.25; };   // the flash right after the blow

  // ---------- the hall, what never moves (drawn once per camera position, then copied) ----------
  function wall(ax, ay, bx, by, long) {
    const len = Math.hypot(bx - ax, by - ay), n = Math.max(2, Math.round(len / 175)), bay = len / n;
    plane([ax, ay, 0], [(bx - ax) / len, (by - ay) / len, 0], [0, 0, 1], () => {
      const f = g.createLinearGradient(0, 0, 0, 104); f.addColorStop(0, "#1C2228"); f.addColorStop(0.45, "#2A323A"); f.addColorStop(1, "#343E48"); g.fillStyle = f; g.fillRect(0, -8, len, 112);
      bars(every(7, len, 14, (x) => [x, 4, x, 100]), "rgba(12,16,20,.34)", 1); bars(every(14, len, 14, (x) => [x, 4, x, 100]), "rgba(150,168,184,.07)", 1);   // corrugated sheet
      for (let i = 0; i < n; i++) {
        const x = i * bay, w0 = x + 26, w1 = x + bay - 26, sky = g.createLinearGradient(0, 64, 0, 96); sky.addColorStop(0, "#4D5D6B"); sky.addColorStop(1, "#7E90A0");
        rect(w0 - 3, 61, w1 - w0 + 6, 38, "#1A2026"); g.fillStyle = sky; g.fillRect(w0, 64, w1 - w0, 32);
        const cols = Math.round((w1 - w0) / 13), cw = (w1 - w0) / cols; for (let c = 0; c < cols; c++) for (let q = 0; q < 3; q++) if (rnd(i * 97 + c * 7 + q) > 0.62) rect(w0 + c * cw, 64 + q * 10.7, cw, 10.7, rnd(i + c * 3 + q) > 0.5 ? "rgba(20,27,34,.4)" : "rgba(214,226,236,.13)");
        bars([...every(1, cols, 1, (c) => [w0 + c * cw, 64, w0 + c * cw, 96]), [w0, 74.7, w1, 74.7], [w0, 85.3, w1, 85.3]], "#222A31", 1.3);
        bar(w0 - 3, 61, w1 + 3, 61, "#76848F", 1.2);
      }
      // work light falls down the wall from a lamp in every bay
      g.globalCompositeOperation = "lighter";
      for (let i = 0; i < n; i++) { const x = (i + 0.5) * bay, d = g.createLinearGradient(0, 102, 0, 0); d.addColorStop(0, `rgba(${LAMP},.3)`); d.addColorStop(0.5, `rgba(${LAMP},.1)`); d.addColorStop(1, `rgba(${LAMP},.02)`); g.fillStyle = d; g.beginPath(); g.moveTo(x - 6, 102); g.lineTo(x + 6, 102); g.lineTo(x + 62, 0); g.lineTo(x - 62, 0); g.fill(); }
      g.globalCompositeOperation = "source-over";
      // pipes with flanges and hand wheels
      for (const [z, w, c] of [[14, 7, "#56636F"], [27, 4.5, "#6B4038"], [36, 3, "#6E7C88"]]) {
        bar(0, z - 2, len, z - 2, "rgba(8,11,14,.5)", w + 3); bar(0, z, len, z, shade(c, 0.62), w); bar(0, z + w * 0.12, len, z + w * 0.12, c, w * 0.62); bar(0, z + w * 0.26, len, z + w * 0.26, shade(c, 1.6), w * 0.16);
        for (let x = 40; x < len; x += 88) rect(x - 1.6, z - w * 0.75, 3.2, w * 1.5, shade(c, 0.95));
      }
      for (let i = 0; i < n; i++) { const x = (i + 0.72) * bay; bar(x, 14, x, 24, "#8794A1", 2); ring(x, 27, 6.5, "#7E3A30", 2); bar(x - 6, 27, x + 6, 27, "#7E3A30", 1.3); bar(x, 21, x, 33, "#7E3A30", 1.3); }
      // riveted columns and the truss under the roof
      for (let i = 0; i <= n; i++) { const x = Math.min(len - 6, Math.max(6, i * bay)); rect(x - 9, -8, 18, 112, "#20272E"); rect(x - 7, -8, 14, 112, "#46525D"); rect(x - 7, -8, 2.4, 112, "#74828E"); rect(x + 3.6, -8, 3.4, 112, "#2E3740"); rivets(every(6, 102, 8, (z) => [x - 2.4, z]).concat(every(6, 102, 8, (z) => [x + 1.8, z])), 0.85, "#8E9BA7"); }
      const m = Math.round(len / 24), s = len / m; bars(every(0, m, 1, (i) => [i * s, 105, i * s, 120]), "#3D4852", 1.6); bars(every(0, m, 1, (i) => [i * s, i % 2 ? 120 : 105, (i + 1) * s, i % 2 ? 105 : 120]), "#4C5965", 2.4);
      for (const z of [104, 120]) { rect(0, z - 2.5, len, 5, "#4C5965"); rect(0, z + 1.4, len, 1.1, "#93A1AD"); rect(0, z - 2.5, len, 1.2, "#262E36"); }
      for (let i = 0; i < n; i++) { const x = (i + 0.5) * bay; rect(x - 9, 99, 18, 5, "#59666F"); rect(x - 7.5, 97.4, 15, 2.2, "#F3F7FA"); }
    });
    if (long) for (let i = 0; i < n; i++) halo(P(ax + (i + 0.5) * bay * Math.sign(bx - ax), ay, 98), 26, LAMP, 0.45 * r.cp);
  }
  function catwalk(y, d, x0, x1) {   // a grating walk along the far wall
    const e = y + d * 26, a = Math.min(y, e), b = Math.max(y, e);
    for (let x = x0 + 60; x < x1; x += 175) { line(P(x, y, 30), P(x, e, 46), "#39434D", 3 * cam.zoom); box(x - 2, a, x + 2, b, 44, 47, "#4C5965"); }
    box(x0, a, x1, b, 47, 50, "#333D46", "#74828E"); flat(x0, a, 50, () => { bars(every(5, x1 - x0, 5, (x) => [x, 1, x, 25]), "rgba(12,16,20,.6)", 1.6); bar(0, 13, x1 - x0, 13, "#4C5965", 1); });
    upright(x0, e, 50, () => { for (const z of [8, 16]) bar(0, z, x1 - x0, z, z > 9 ? "#A3B0BB" : "#6D7A86", 1.5); bars(every(0, x1 - x0, 35, (x) => [x, 0, x, 16]), "#8794A1", 1.6); });
  }
  const my = (v) => (r.c >= 0 ? v : depth - v), FX = 1226, FY = -52;   // my: the same place, counted from the far side
  const pit = () => (depth > 330 ? [[1222, 268, 62, 31], [1222, 368, 38, 19], [1262.2, 418.1, 26, 13]] : []);
  function base() {
    const o = room(), n = near(), fy = r.c >= 0 ? o.y0 : o.y1, fx = r.s >= 0 ? o.x0 : o.x1;
    box(o.x0, o.y0, o.x1, o.y1, -16, -1, "#2C343C", "#5F6D7A");
    // riveted floor plates, each one a little different
    flat(0, 0, -1, () => {
      const pw = 100, ph = 74, studs = []; for (let i = 0, x = o.x0; x < o.x1; x += pw, i++) for (let j = 0, y = o.y0; y < o.y1; y += ph, j++) { const w = Math.min(pw, o.x1 - x), h = Math.min(ph, o.y1 - y); rect(x, y, w, h, shade("#313A43", 0.88 + 0.22 * rnd(i * 17 + j * 5))); 
        if (cam.zoom > 0.55) for (const u of [7, w / 2, w - 7]) for (const v of [7, h - 7]) studs.push([x + u, y + v]); } const cols = every(o.x0, o.x1, pw, (x) => [x, o.y0, x, o.y1]), lines = every(o.y0, o.y1, ph, (y) => [o.x0, y, o.x1, y]); bars([...cols, ...lines], "#1C2228", 1.4); bars([...cols.map(([a, b, c, d]) => [a + 1.2, b, c + 1.2, d]), ...lines.map(([a, b, c, d]) => [a, b + 1.2, c, d + 1.2])], "rgba(150,166,180,.15)", 1); rivets(studs, 1.1, "#4C5863");
      // light: a cool pool under every lamp, dark at the edges
      const pool = (x, y, q, s, a, c = LAMP) => { g.save(); g.translate(x, y); g.scale(1, s); const d = g.createRadialGradient(0, 0, 0, 0, 0, q); d.addColorStop(0, `rgba(${c},${a})`); d.addColorStop(0.5, `rgba(${c},${a * 0.4})`); d.addColorStop(1, `rgba(${c},0)`); g.fillStyle = d; g.fillRect(-q, -q, 2 * q, 2 * q); g.restore(); };
      g.beginPath(); g.rect(o.x0, o.y0, o.x1 - o.x0, o.y1 - o.y0); g.clip(); g.globalCompositeOperation = "lighter"; for (let i = 0; i < 8; i++) pool(o.x0 + (i + 0.5) * 175, fy + n * 46, 120, 0.7, 0.2); pool(1226, my(360), 170, 1.2, 0.17); pool(FX, my(FY + 54), 215, 0.8, moving ? 0.62 : 0.3, HOT); g.globalCompositeOperation = "source-over";
    });
    // the aisles: grating with two rails for the transfer car
    for (const y of plats.slice(1).map((p) => p.y0 - 33)) flat(X0 - 30, y, -1, () => {
      const len = X1 - X0 + 70; rect(0, -23, len, 46, "#1B2127"); bars(every(4, len, 8, (x) => [x, -22, x, 22]), "#37414B", 1.7); for (const v of [-11, 0, 11]) bar(0, v, len, v, "#333D46", 1);
      for (const v of [-23, 23]) bar(0, v, len, v, "#66737F", 1.4); for (const v of [-9, 9]) { bar(0, v + 1.4, len, v + 1.4, "#0F1317", 3); bar(0, v, len, v, "#93A1AD", 1.8); }
    });
    wall(o.x0, fy, o.x1, fy, true); wall(fx, o.y0, fx, o.y1); catwalk(fy, n, o.x0, FX - 96); for (const x of VENTS) { drum(x, fy, 8, 8, 104, 134, "#4A555F"); drum(x, fy, 10, 10, 132, 138, "#66737F", "#14191D"); }
    // contact shade where the walls meet the floor
    flat(0, 0, -1, () => { const a = g.createLinearGradient(0, fy, 0, fy + n * 44); a.addColorStop(0, "rgba(8,11,14,.62)"); a.addColorStop(1, "rgba(8,11,14,0)"); g.fillStyle = a; g.fillRect(o.x0, Math.min(fy, fy + n * 44), o.x1 - o.x0, 44); const d = r.s >= 0 ? 1 : -1, b = g.createLinearGradient(fx, 0, fx + d * 40, 0); b.addColorStop(0, "rgba(8,11,14,.55)"); b.addColorStop(1, "rgba(8,11,14,0)"); g.fillStyle = b; g.fillRect(Math.min(fx, fx + d * 40), o.y0, 40, o.y1 - o.y0); });
    for (const p of [...plats].sort((a, b) => (a.y0 - b.y0) * n)) {   // the raised steel deck of one lab type
      for (const e of [30, 26, 22, 18, 14, 10, 7, 4, 2]) poly([P(X0 - e, p.y0 - e, -1), P(X1 + e, p.y0 - e, -1), P(X1 + e, p.y1 + e, -1), P(X0 - e, p.y1 + e, -1)], "rgba(8,11,14,.085)"); box(X0, p.y0, X1, p.y1, -1, 5, "#333D46", "#8492A0");
      flat(X0, p.y0, 5, () => { const w = X1 - X0, h = p.y1 - p.y0; g.beginPath(); g.rect(0, 0, w, h); g.clip();
        bars(every(80, w, 80, (x) => [x, 0, x, h]), "#262F37", 1.3); for (const v of [4.5, h - 4.5]) rivets(every(6, w, 16, (x) => [x, v]), 0.9, "#74828E");
        g.globalCompositeOperation = "lighter"; for (const x of LIGHTS) { g.save(); g.translate(x - X0, h / 2); g.scale(1, Math.min(1, (h * 0.8) / 200)); const d = g.createRadialGradient(0, 0, 0, 0, 0, 200); d.addColorStop(0, `rgba(${LAMP},.46)`); d.addColorStop(0.5, `rgba(${LAMP},.13)`); d.addColorStop(1, `rgba(${LAMP},0)`); g.fillStyle = d; g.fillRect(-200, -200, 400, 400); g.restore(); } });
    }
    // the pit of the big gears
    if (pit().length) { const a = Math.min(my(190), my(456)), b = Math.max(my(190), my(456)); box(1146, a, 1304, b, -1, 1, "#4A5662", "#8794A1"); flat(0, 0, 1, () => { rect(1152, a + 6, 146, b - a - 12, "#12171B"); for (let y = a + 12; y < b - 4; y += 16) for (const x of [1149, 1301]) disc(x, y, 1.1, "#A3B0BB"); }); }
    furnace(); for (const x of ENGINES) engineBed(x, fy + n * 64);
  }
  const LIGHTS = [130, 420, 710, 1000], ENGINES = [190, 640], VENTS = [360, 884];
  function furnace() {
    const y = my(FY), n = near(), wy = my(-STRIP); glow(FX, y, 112, "0,0,0", 0.65, -1); halo(P(FX, wy, 44), 104, HOT, (moving ? 0.6 : 0.26) * (0.35 + 0.65 * r.cp));
    // the gas pipe from the throat over to the wall
    const pipe = [P(FX, y, 140), P(FX - 58, y - n * 12, 140), P(FX - 84, wy + n * 14, 60), P(FX - 84, wy + n * 14, 0)]; for (const [w, c, d] of [[15, "#1C2228", 0], [12, "#4A555F", 0], [4, "#7C8A97", -2.4]]) { g.beginPath(); pipe.forEach((p, i) => g[i ? "lineTo" : "moveTo"](p[0] + d * cam.zoom, p[1] + d * cam.zoom)); g.lineJoin = "round"; g.strokeStyle = c; g.lineWidth = w * cam.zoom; g.stroke(); }
    drum(FX, y, 60, 60, -1, 9, "#3D4852"); drum(FX, y, 48, 52, 9, 48, "#3E3F44"); drum(FX, y, 54, 54, 46, 52, "#66737F"); drum(FX, y, 52, 32, 52, 98, "#434D57"); drum(FX, y, 44, 42, 70, 74, "#66737F"); drum(FX, y, 34, 34, 96, 102, "#66737F"); drum(FX, y, 27, 22, 102, 146, "#434D57"); drum(FX, y, 26, 26, 144, 150, "#66737F", "#1A0D0B");
    if (cam.zoom > 0.5) for (const z of [49, 99]) for (let i = 0; i < 28; i++) { const a = (i * Math.PI) / 14, c = Math.cos(a), d = Math.sin(a), q = z > 50 ? 34.2 : 54.2; if (c * r.s + d * r.c > 0.08) dot(P(FX + c * q, y + d * q, z), 1, "#A3B0BB"); }
  }
  function engineBed(x, y) { glow(x + 26, y, 110, "0,0,0", 0.55, -1, 0.42); box(x - 52, y - 15, x + 128, y + 15, -1, 7, "#424D58", "#7C8A97"); }

  // ---------- the hall, what moves ----------
  function engine(x, y, turn) {   // a flywheel engine: cylinder, rod, crank and one very big wheel
    const n = near(), q = 45, cz = 49, a = turn, crank = 17, px = x + Math.cos(a) * crank, pz = cz + Math.sin(a) * crank, cross = px + Math.sqrt(58 * 58 - (pz - cz) ** 2);
    const wheel = (yy, face) => upright(x, yy, cz, () => {
      ring(0, 0, q - 3.5, face ? "#7A4038" : "#33201E", 7); if (face) { ring(0, 0, q, "#B4877E", 1); ring(0, 0, q - 7, "#4A2622", 1.2); }
      for (let i = 0; i < 6; i++) { const b = a + (i * Math.PI) / 3; bar(Math.cos(b) * 6, Math.sin(b) * 6, Math.cos(b) * (q - 6), Math.sin(b) * (q - 6), face ? "#6D3932" : "#33201E", 4.2); if (face) bar(Math.cos(b) * 8, Math.sin(b) * 8 + 1, Math.cos(b) * (q - 8), Math.sin(b) * (q - 8) + 1, "#A06A60", 0.9); }
      disc(0, 0, 8, face ? "#8794A1" : "#2A1A18"); if (face) { disc(0, 0, 4, "#39434D"); disc(Math.cos(a) * (q - 3.5), Math.sin(a) * (q - 3.5), 1.6, "#D3DAE0"); } });
    for (let i = 0; i < 5; i++) wheel(y - n * (8 - i * 1.6), false); wheel(y, true);
    box(x + 84, y - 9, x + 124, y + 9, 7, 36, "#39434D", "#5F6D7A"); const e = r.s >= 0 ? 1 : -1;   // a lying cylinder, built from round slices toward the viewer
    upright(x, y, cz, () => { for (const [u, w, q, c] of [[80, 48, 14, "#93A1AD"], [80, 5, 17, "#C3CBD3"], [102.5, 3, 17, "#C3CBD3"], [123, 5, 17, "#C3CBD3"]]) { const d = g.createLinearGradient(0, q, 0, -q); d.addColorStop(0, c); d.addColorStop(0.5, shade(c, 0.6)); d.addColorStop(1, "#232B32"); g.fillStyle = d; g.fillRect(u, -q, w, 2 * q); } });
    for (let i = 0; i <= 20; i++) { const u = e > 0 ? 80 + i * 2.4 : 128 - i * 2.4, band = i < 2 || i > 18 || i === 10, q = band ? 17 : 14; plane([x + u, y, cz], [0, 1, 0], [0, 0, 1], () => { const d = g.createLinearGradient(0, q, 0, -q); d.addColorStop(0, band ? "#C3CBD3" : "#93A1AD"); d.addColorStop(0.45, band ? "#6D7A86" : "#54616D"); d.addColorStop(1, "#232B32"); g.beginPath(); g.arc(0, 0, q, 0, 7); g.fillStyle = d; g.fill(); if (i === 20) { ring(0, 0, 11, "#8794A1", 1.2); disc(0, 0, 4, "#39434D"); } }); }
    upright(0, y + n * 6, 0, () => { bar(cross, cz, x + 82, cz, "#D3DAE0", 3); bar(px, pz, cross, cz, "#8E9BA7", 5); bar(px, pz + 1, cross, cz + 1, "#D3DAE0", 1.4); disc(px, pz, 4, "#C3CBD3"); disc(cross, cz, 3.6, "#A3B0BB"); bar(x, cz, px, pz, "#6D7A86", 5); disc(x, cz, 5, "#A3B0BB"); });
  }
  function bigGears() {
    const g3 = pit(), n = near(); let a = tick * 0.012; g3.forEach(([x, v, q, teeth], i) => {
      if (i) { const [px, pv, , pt] = g3[i - 1], th = Math.atan2(my(v) - my(pv), x - px); a = th + Math.PI + Math.PI / teeth + ((th - a) * pt) / teeth; }
      const y = my(v), path = gear(teeth, q); for (let z = 1; z < 9; z += 1.6) flat(x, y, z, () => { g.rotate(a); g.fillStyle = "#28313A"; g.fill(path); });
      flat(x, y, 9, () => { const d = g.createLinearGradient(-q, -q * n, q, q * n); d.addColorStop(0, "#8593A0"); d.addColorStop(0.5, "#5B6874"); d.addColorStop(1, "#3F4A55"); g.save(); g.rotate(a); g.fillStyle = d; g.fill(path); g.strokeStyle = "#A9B6C1"; g.lineWidth = 0.9; g.stroke(path);
        const hole = q * 0.2, at = q * 0.56, c = q > 30 ? 6 : 4; for (let i = 0; i < c; i++) disc(Math.cos((i * 2 * Math.PI) / c) * at, Math.sin((i * 2 * Math.PI) / c) * at, hole, "#1A2026"); g.restore(); ring(0, 0, q * 0.84, "#46525E", 1.4); disc(0, 0, q * 0.24, "#7A4038"); disc(0, 0, q * 0.12, "#A3B0BB"); });
    });
  }
  function heat() {   // the furnace fire: deep red, never the amber of a crate
    const y = my(FY), h = hot();
    for (let i = 0; i < 12; i++) { const a = (i * Math.PI) / 6 + 0.26, c = Math.cos(a), s = Math.sin(a), v = c * r.s + s * r.c; if (v < 0.12) continue; const q = 50, d = 0.1, pt = (b, z) => P(FX + Math.cos(b) * q, y + Math.sin(b) * q, z); poly([pt(a - d, 16), pt(a + d, 16), pt(a + d, 38), pt(a - d, 38)], h > 0.6 ? "#E2421A" : "#8E2A15", "#2A1512", 1.6); poly([pt(a - d * 0.5, 17), pt(a + d * 0.5, 17), pt(a + d * 0.5, 27), pt(a - d * 0.5, 27)], h > 0.6 ? "#FF7A4A" : "#B23A1E"); halo(pt(a, 24), 30, HOT, 0.42 * h * v); }
    halo(P(FX, y, 150), 26, HOT, 0.6 * h);
    if (depth > 150) { const c = my(74), a = my(10), b = my(54); box(FX - 7, Math.min(a, b), FX + 7, Math.max(a, b), -1, 12, "#46525E", "#7C8A97"); poly([P(FX - 3.4, a, 12.2), P(FX + 3.4, a, 12.2), P(FX + 3.4, b, 12.2), P(FX - 3.4, b, 12.2)], h > 0.6 ? "#EE4E22" : "#7A2614"); glow(FX, c, 52, "0,0,0", 0.55, -1); drum(FX, c, 21, 26, -1, 30, "#4C5762", "#2A1512"); const t = P(FX, c, 29), k = cam.zoom; g.beginPath(); g.ellipse(t[0], t[1], 21 * k, 21 * k * r.sp, 0, 0, 7); g.fillStyle = h > 0.6 ? "#E2421A" : "#6E2413"; g.fill(); g.beginPath(); g.ellipse(t[0], t[1], 13 * k, 13 * k * r.sp, 0, 0, 7); g.fillStyle = h > 0.6 ? "#FA6A3C" : "#8E2A15"; g.fill(); halo(t, 64, HOT, 0.4 * h); }
  }
  function steam(x, y, z, size, a) { for (let i = 0; i < 6; i++) { const k = (T * 0.13 + i / 6) % 1, p = P(x + k * k * 26 * size, y, z + k * 34 * size); halo(p, (5 + k * 15) * size, "196,207,217", a * Math.sin(k * Math.PI) ** 0.8); } }
  function back() {
    const key = [W, H, devicePixelRatio, cam.yaw, cam.pitch, cam.zoom, cam.px, cam.py].join() + last; const dpr = devicePixelRatio || 1;
    if (key !== baseKey) { baseKey = key; if (sheet.width !== cv.width || sheet.height !== cv.height) { sheet.width = cv.width; sheet.height = cv.height; } const main = g; g = sheet.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); base(); g = main; }
    g.drawImage(sheet, 0, 0, W, H);
    const o = room(), n = near(), fy = r.c >= 0 ? o.y0 : o.y1; for (const x of VENTS) steam(x, fy, 140, 0.8, 0.13); steam(FX, my(FY), 152, 1.1, 0.16);
    ENGINES.forEach((x, i) => engine(x, fy + n * 64, -tick * 0.035 + i)); bigGears(); heat();
  }
  const sheet = document.createElement("canvas"); let baseKey = "";

  // ---------- one belt ----------
  function drive(w, on) {   // the wheel that pulls the belt
    const n = near(), y = w.y + n * (BW / 2 + 8), q = 15.5, a = on ? tick * 0.09 : 0.4, path = gear(18, q - 1, 1.1);
    glow(-4, w.y + n * 25, 30, "0,0,0", 0.45, 5, 0.6); box(-24, w.y - 13, -9, w.y + 13, 5, 26, "#4C5965", "#93A1AD"); const l = P(-16, w.y, 29); dot(l, 2.2, on ? "#8CCFE3" : "#59656F"); if (on) halo(l, 16, "140,207,227", 0.5);
    for (let i = 0; i < 4; i++) upright(4, y - n * (5 - i * 1.4), 22, () => { g.rotate(a); g.fillStyle = "#232B32"; g.fill(path); });
    upright(4, y, 22, () => { g.rotate(a); g.fillStyle = "#54616D"; g.fill(path); g.strokeStyle = "#93A1AD"; g.lineWidth = 0.8; g.stroke(path); disc(0, 0, 10, "#424D58"); for (let i = 0; i < 4; i++) bar(0, 0, Math.cos((i * Math.PI) / 2) * 10.5, Math.sin((i * Math.PI) / 2) * 10.5, "#7C8A97", 2.8); disc(0, 0, 3.4, "#C3CBD3"); });
  }
  function hammerBack(x, w, z, t, wheel) {   // the frame and the flywheel behind a crate that is worked on
    const f = -near(), y = w.y + f * 34; glow(x, y, 26, "0,0,0", 0.5); box(x - 11, y - 8, x + 11, y + 8, 5, 84, "#54616D", "#A3B0BB");
    if (wheel) for (let i = 0; i < 4; i++) upright(x - 24, y - f * (i * 1.6), 56, () => { const a = -t * 2 * Math.PI, face = i === 3; ring(0, 0, 14, face ? "#7A4038" : "#33201E", 5); for (let q = 0; q < 5; q++) bar(0, 0, Math.cos(a + q * 1.2566) * 13, Math.sin(a + q * 1.2566) * 13, face ? "#8A4C42" : "#33201E", 2.4); if (face) { ring(0, 0, 16.4, "#B4877E", 0.8); disc(0, 0, 3.6, "#C3CBD3"); } });
  }
  function hammerFront(x, w, z, t) {   // the arm and the ram over the crate
    const f = -near(), top = z + 28, h = top + 1.5 + 17 * (1 - stroke(t)), b = hit(t), y0 = Math.min(w.y - 8, w.y + f * 26), y1 = Math.max(w.y + 8, w.y + f * 26);
    if (b > 0) { glow(x, w.y, 34 + 22 * (1 - b), "226,240,247", 0.5 * b, top + 0.5, 0.8, "lighter"); for (let i = 0; i < 8; i++) { const a = rnd(i + Math.floor(t) * 9) * 6.28, d = 14 + 26 * (1 - b) * (0.5 + rnd(i * 3)); dot(P(x + Math.cos(a) * d, w.y + Math.sin(a) * d, top + 10 * Math.sin((1 - b) * Math.PI) * rnd(i + 5)), 0.9, `rgba(240,247,250,${b})`); } }
    g.globalAlpha = Math.max(0.12, Math.min(1, (74 - cam.pitch) / 22)); box(x - 11, w.y - 11, x + 11, w.y + 11, h, h + 6, "#A3B0BB", "#E8ECEF"); box(x - 4, w.y - 4, x + 4, w.y + 4, h + 6, top + 36, "#D3DAE0"); box(x - 10, y0, x + 10, y1, top + 30, top + 42, "#5F6D7A", "#B4C0CA"); g.globalAlpha = 1;
  }
  function gateAt(x, w, a, b, z, on, sign) {   // a stamping press: AI reviewers must accept here. With an amber lamp: you sign here
    const n = near(), far = n > 0 ? a - 7 : b + 1, close = n > 0 ? b + 1 : a - 7, t = T * 0.62 + x * 0.0137, s = on ? stroke(t) : 0, h = z + 2 + 17 * (1 - s), c = "#3B4650", e = "#6D7A86";
    const post = (y) => { box(x - 2, y - 1, x + 9, y + 7, 5, 9, "#333D46"); box(x, y, x + 7, y + 6, 9, 50, c, e); };
    post(far); box(x + 1, a + 3, x + 7, b - 3, h, h + 4, "#A3B0BB", "#D3DAE0"); for (const y of [w.y - 11, w.y + 9]) box(x + 3, y, x + 5, y + 2, h + 4, 48, "#D3DAE0"); if (on && hit(t)) glow(x + 4, w.y, 30, "226,240,247", 0.5 * hit(t), z + 1, 0.9, "lighter");
    post(close); box(x - 1, a - 8, x + 8, b + 8, 47, 55, "#414C56", "#7C8A97"); if (sign) poly([P(x - 1, n > 0 ? b + 8 : a - 8, 55.2), P(x + 8, n > 0 ? b + 8 : a - 8, 55.2), P(x + 8, n > 0 ? a - 8 : b + 8, 55.2), P(x - 1, n > 0 ? a - 8 : b + 8, 55.2)], "#A67C42", "#F0B65C");
    const l = P(x + 4, w.y, 59); dot(l, 2.4, on ? "#8CCFE3" : sign ? "#F0B65C" : "#3A444E"); if (on || sign) halo(l, 15, on ? "140,207,227" : "240,182,92", 0.5);
  }
  function beacon(x, y) {   // a warning light next to a crate that waits for the owner
    glow(x, y, 15, "0,0,0", 0.45); box(x - 6, y - 6, x + 6, y + 6, 5, 9, "#46525E"); box(x - 1.6, y - 1.6, x + 1.6, y + 1.6, 9, 62, "#A3B0BB"); const p = P(x, y, 67), k = 0.6 + 0.4 * Math.sin(T * 3); drum(x, y, 4.6, 4.6, 62, 72, "#F0B65C"); halo(p, 34, "240,182,92", 0.62 * k);
  }
  function belt(w) {
    const a = w.y - BW / 2, b = w.y + BW / 2, n = w.stages.length, sw = L / n, z = BH + 6, f = -near(), by = {}; w.items.forEach((i) => (by[i.stage] ??= []).push(i));
    const spot = (i) => { const l = by[i.stage], k = l.indexOf(i); return (i.stage + 0.5) * sw + (k - (l.length - 1) / 2) * Math.min(36, (sw - 34) / Math.max(1, l.length - 1 || 1)); };
    const busy = w.items.filter((i) => i.state === "run"), beat = (i) => T * 0.62 + spot(i) * 0.0137, runs = busy.map((i) => (i.stage + 0.5) * sw), live = (x) => runs.some((q) => Math.abs(x - q) < 90);
    for (const e of [9, 5, 2]) poly([P(-6 - e, a - e, 5), P(L + 6 + e, a - e, 5), P(L + 6 + e, b + e, 5), P(-6 - e, b + e, 5)], "rgba(8,11,14,.2)");
    for (const i of busy) hammerBack(spot(i), w, z, beat(i), !busy.some((q) => q !== i && q.stage === i.stage && spot(q) < spot(i))); for (const i of w.items) if (i.state === "you") beacon(spot(i) - 30, w.y + f * 32);
    // a plate girder with stiffeners carries the belt
    box(-6, a, L + 6, b, 5, z, "#4A5661", "#93A1AD"); const side = r.c >= 0 ? b : a; upright(0, side, 5, () => { rect(-6, 0, L + 12, 3, "#5B6874"); rect(-6, z - 8, L + 12, 3, "#66737F"); bars(RIBS, "#5B6874", 2.4); bars(RIBS.map(([x, p, q, s]) => [x + 2, p, q + 2, s]), "#262E36", 1.6); });
    const p0 = P(0, w.y, z), p1 = P(L, w.y, z), lit = g.createLinearGradient(p0[0], p0[1], p1[0] + 0.01, p1[1]); LIT.forEach((c, i) => lit.addColorStop(i / 20, c));
    poly([P(0, a + 3, z), P(L, a + 3, z), P(L, b - 3, z), P(0, b - 3, z)], lit);
    for (const q of runs) { const c = P(q, w.y, z), d0 = P(q - 90, w.y, z), d1 = P(q + 90, w.y, z), m = g.createLinearGradient(d0[0], d0[1], d1[0] + 0.01, d1[1]); m.addColorStop(0, "rgba(140,207,227,0)"); m.addColorStop(0.5, "rgba(140,207,227,.5)"); m.addColorStop(1, "rgba(140,207,227,0)"); const x0 = Math.max(0, q - 90), x1 = Math.min(L, q + 90); poly([P(x0, a + 3, z), P(x1, a + 3, z), P(x1, b - 3, z), P(x0, b - 3, z)], m); halo(c, 74, "140,207,227", 0.2); }
    flat(0, w.y, z, () => { const s = BW / 2 - 3; g.beginPath(); for (let x = 12; x < L; x += 12) { const xx = live(x) ? x + (tick % 12) - 6 : x; if (w.kind === "e") { if (Math.round(x / 12) % 2) for (const d of [-10, 0, 10]) { g.moveTo(xx - 3, d - 3); g.lineTo(xx + 3, d - 3); g.lineTo(xx + 3, d + 3); g.lineTo(xx - 3, d + 3); g.closePath(); } } else if (w.kind === "s") { g.moveTo(xx - 6, -s); g.lineTo(xx, 0); g.lineTo(xx - 6, s); } else { g.moveTo(xx, -s); g.lineTo(xx, s); } } if (w.kind === "e") { g.fillStyle = "#171D22"; g.fill(); } else { g.strokeStyle = "#1D242A"; g.lineWidth = 1.7; g.stroke(); } });
    for (const e of [a + 1.5, b - 1.5]) line(P(-6, e, z + 1), P(L + 6, e, z + 1), "#A9B6C1", 1.5);
    // presses and crates, far to near
    const things = []; w.stages.forEach((s, i) => { if (s.mark) things.push({ x: (i + 1) * sw - 6, gate: s.mark }); }); w.items.forEach((i) => things.push({ x: spot(i), item: i }));
    things.sort((p, q) => (p.x - q.x) * (r.s >= 0 ? 1 : -1));
    for (const t of things) if (t.gate) gateAt(t.x, w, a, b, z, live(t.x), t.gate === "sign"); else { const run = t.item.state === "run"; crate(t.x, w.y, 15, z, 28, t.item, w, run ? 42 : 0); if (run) hammerFront(t.x, w, z, beat(t.item)); }
    drive(w, w.busy || busy.length > 0);
    const pal = w.done.map((it, k) => ({ it, x: L + 44 + (k % 2) * 34, y: w.y + (k > 1 ? 1 : -1) * (w.done.length > 2 ? 15 : 0) }));
    if (pal.length) { glow(L + 61, w.y, 60, "0,0,0", 0.5, 5, 0.7); box(L + 22, w.y - 30, L + 100, w.y + 30, 6, 10, "#46525E", "#8794A1"); }
    pal.sort((p, q) => ((p.x - q.x) * r.s + (p.y - q.y) * r.c)).forEach((p) => crate(p.x, p.y, 12, 10, 20, { ...p.it, quiet: pal.length > 1 }, w));
    if (pal.length > 1) tags.push({ p: P(L + 61, w.y, 34), it: { id: w.reports + " finished", state: "done" }, rank: 3 });
  }
  let tags = []; const RIBS = every(20, L, 40, (x) => [x, 3, x, BH - 5 + 3]), LIT = every(0, 21, 1, (i) => shade("#3A444E", 0.74 + Math.min(1, LIGHTS.reduce((q, l) => q + Math.exp(-(((i * 50 - l) / 95) ** 2)), 0))));   // how bright a belt is under the lamps
  function cart(y, k) {   // the transfer car: carries a hot slab along the rails while something runs, else it is parked empty
    const path = still || !moving ? 0 : (T * 0.045 + k * 0.4) % 2, u = path > 1 ? 2 - path : path, e = u * u * (3 - 2 * u), x = 20 + e * (L + 40);
    glow(x, y, 34, "0,0,0", 0.6, 0, 0.6); box(x - 22, y - 12, x + 22, y + 12, 3, 9, "#54616D", "#A3B0BB"); for (const s of [-14, 14]) upright(x + s, y + near() * 12.2, 4, () => { disc(0, 0, 4, "#1A2026"); disc(0, 0, 1.6, "#A3B0BB"); });
    if (moving) { glow(x, y, 62, HOT, 0.4, 0, 0.6, "lighter"); box(x - 15, y - 7, x + 15, y + 7, 10, 18, "#E2421A", "#FF7A4A"); halo(P(x, y, 14), 34, HOT, 0.35); }
  }
  function crate(x, yy, h, z, up, it, w, over = 0) {   // over: how high the machine above it is, so that the label stands on top of it
    const c = COL[it.state], k = it.state === "stop" ? 1.7 : 1.2, n = near(), e = r.s >= 0 ? 1 : -1; if (it.state === "you") halo(P(x, yy, z), 62, "240,182,92", 0.3);
    flat(x, yy, z, () => { const d = g.createRadialGradient(0, 0, h * 0.7, 0, 0, h * 1.75); d.addColorStop(0, "rgba(6,9,12,.7)"); d.addColorStop(1, "rgba(6,9,12,0)"); g.fillStyle = d; g.fillRect(-h * 1.8, -Math.min(h * 1.8, 20), h * 3.6, Math.min(h * 3.6, 40)); });
    box(x - h, yy - h, x + h, yy + h, z, z + up, c, shade(c, k));
    // a steel container: ribs on the two sides you see, a lid with a frame
    upright(x, yy + n * h, z, () => { for (const u of [-0.5, 0, 0.5]) rect(u * h - 1.1, 3, 2.2, up - 6, shade(c, 0.58)); rect(-h, 0, 2 * h, 2.4, shade(c, 0.5)); rect(-h, up - 2.4, 2 * h, 2.4, shade(c, 0.9)); });
    plane([x + e * h, yy, z], [0, 1, 0], [0, 0, 1], () => { for (const u of [-0.5, 0, 0.5]) rect(u * h - 1.1, 3, 2.2, up - 6, shade(c, 0.4)); rect(-h, up - 2.4, 2 * h, 2.4, shade(c, 0.68)); });
    flat(x, yy, z + up, () => { g.strokeStyle = shade(c, 0.8); g.lineWidth = 1.4; g.strokeRect(-h + 3.5, -h + 3.5, 2 * h - 7, 2 * h - 7); });
    line(P(x - h, yy + n * h, z + up), P(x + h, yy + n * h, z + up), shade(c, k * 1.12), 1.4);
    hits.push({ p: P(x, yy, z + up / 2), rad: h * 1.5 * cam.zoom, it, w });
    if (!it.quiet) tags.push({ p: P(x, yy, z + up + over), it, rank: { you: 0, run: 1, pause: 2, done: 3, stop: 4 }[it.state] });
  }
  function text(s, x, yy, { col = "#D3DAE0", size = 13, bold = false, align = "left" } = {}) { g.font = `${bold ? 600 : 400} ${size}px system-ui, sans-serif`; g.textAlign = align; g.textBaseline = "middle"; g.lineWidth = 4; g.strokeStyle = "rgba(28,30,34,.85)"; g.lineJoin = "round"; g.strokeText(s, x, yy); g.fillStyle = col; g.fillText(s, x, yy); }
  function draw() {
    r = R(); const dpr = devicePixelRatio || 1; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); hits = []; tags = [];
    const order = (a, b) => (a - b) * (r.c >= 0 ? 1 : -1);
    back();
    const gaps = plats.slice(1).map((p, k) => ({ y: p.y0 - 33, cart: k }));
    for (const w of [...rows, ...gaps].sort((a, b) => order(a.y, b.y))) "cart" in w ? cart(w.y, w.cart) : belt(w);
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
    for (const p of plats) { const e = r.c >= 0 ? p.y1 : p.y0, n = p.stages.length; p.stages.concat({ name: p.end, at: L + 60 }).forEach((s, i) => { const q = P(s.at ?? ((i + 0.5) * L) / n, e, 4); g.font = "13px system-ui, sans-serif"; const w = g.measureText(s.name).width; if (free(q[0] - w / 2, q[1] + 5, w, 16)) { g.beginPath(); g.roundRect(q[0] - w / 2 - 5, q[1] + 4, w + 10, 18, 3); g.fillStyle = "rgba(24,29,35,.78)"; g.fill(); text(s.name, q[0], q[1] + 13, { align: "center" }); } }); }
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
