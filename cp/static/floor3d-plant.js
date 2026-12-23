// The factory floor in 3D, look "modular plant": a tidy miniature of machine modules on a plinth. Own small orthographic
// renderer on a canvas, no library. The scene comes as JSON with the page and again on every change of the ledger. The
// camera stays where you put it. Machines, rollers and carts move only while something runs; only the roof fans always turn.
(() => {
  const root = document.getElementById("floor3d"); if (!root) return;
  let last = document.getElementById("floor3d-data").textContent;
  const cv = root.querySelector("canvas"), tip = root.querySelector(".tip3"), main = cv.getContext("2d"), base = document.createElement("canvas"), under = base.getContext("2d"); let g = main;
  const still = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const COL = { you: "#F0B65C", run: "#8CCFE3", pause: "#64727F", stop: "#39434D", done: "#E8ECEF" };
  const INK = { you: "#20262D", run: "#20262D", pause: "#E8ECEF", stop: "#C3CBD3", done: "#20262D" };
  const rad = Math.PI / 180, L = 1000, PITCH = 84, BW = 38, BH = 11, TOP = BH + 4;
  // layout: one platform per lab type, one belt per lab; machines on the far side of a belt, the store at its end
  const X0 = -64, X1 = 1122, LANE = 1150, GAP = 70; let plats, rows, depth, mid, moving, version = 0;
  function build(data) {
    let y = 0; plats = []; rows = []; version++;
    for (const t of data) {
      const y0 = y; y += 46;
      for (const l of t.labs) { rows.push({ ...l, kind: t.kind, stages: t.stages, y: y + BW / 2, n: rows.length }); y += PITCH; }
      y += 18 - (PITCH - BW); plats.push({ name: t.name, kind: t.kind, stages: t.stages, end: t.end, y0, y1: y }); y += GAP;
    }
    depth = Math.max(60, y - GAP); mid = [(X0 + LANE) / 2, depth / 2]; moving = rows.some((w) => w.busy || w.items.some((i) => i.state === "run"));
  }
  build(JSON.parse(last));
  const PRE = { corner: [-27, 34], front: [0, 42], top: [0, 88] };
  const cam = { yaw: -27, pitch: 34, zoom: 1, px: 0, py: 0 }; let W = 0, H = 0, mode = "move", hits = [], tick = 0, seen = true;
  const R = () => { const a = cam.yaw * rad, p = cam.pitch * rad; return { c: Math.cos(a), s: Math.sin(a), sp: Math.sin(p), cp: Math.cos(p) }; };
  let r = R(), T = 0;   // T: seconds of room time, stands still when the reader asked for less motion
  const room = () => ({ x0: -96, x1: LANE + 34, x2: 1318, y0: -84, y1: depth + 52, y2: 70 });   // an L: the control room stands on its own wing
  const P = (x, yy, z = 0) => { const dx = x - mid[0], dy = yy - mid[1]; return [W / 2 + cam.px + (dx * r.c - dy * r.s) * cam.zoom, H / 2 + cam.py + ((dx * r.s + dy * r.c) * r.sp - z * r.cp) * cam.zoom]; };
  function fit() {   // the zoom and offset that show the whole floor with room for the labels
    const z = cam.zoom; cam.zoom = 1; cam.px = cam.py = 0; r = R();
    const o = room(), q = [[o.x0, o.y0], [o.x2, o.y0], [o.x2, o.y2], [o.x0, o.y1], [o.x1, o.y1]].flatMap(([a, b]) => [P(a, b, -24), P(a, b, 34)]), xs = q.map((v) => v[0]), ys = q.map((v) => v[1]);
    const m = W < 600 ? 14 : 130, out = { zoom: Math.min((W - m - (W < 600 ? 14 : 24)) / (Math.max(...xs) - Math.min(...xs)), (H - (W < 600 ? 40 : 30)) / (Math.max(...ys) - Math.min(...ys))) };
    out.px = (W / 2 - (Math.max(...xs) + Math.min(...xs)) / 2) * out.zoom + (W < 600 ? 0 : 44); out.py = (H / 2 - (Math.max(...ys) + Math.min(...ys)) / 2) * out.zoom; cam.zoom = z; return out;
  }

  // ---------- drawing ----------
  const memo = new Map();
  const shade = (hex, k) => { const key = hex + k; let v = memo.get(key); if (!v) { if (memo.size > 4000) memo.clear(); memo.set(key, v = "#" + [1, 3, 5].map((i) => Math.max(0, Math.min(255, Math.round(parseInt(hex.slice(i, i + 2), 16) * k))).toString(16).padStart(2, "0")).join("")); } return v; };
  function path(pts) { g.beginPath(); g.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) g.lineTo(pts[i][0], pts[i][1]); g.closePath(); }
  function poly(pts, fill, stroke, w = 1) { path(pts); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = w; g.stroke(); } }
  function line(a, b, c, w) { g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.strokeStyle = c; g.lineWidth = w; g.stroke(); }
  const alpha = (a, f) => { g.globalAlpha = a; f(); g.globalAlpha = 1; };
  // the light comes from the far left above, so tops and left sides are bright and shadows fall to the near right
  const lit = (nx, ny, nz) => 0.5 + 0.5 * Math.max(0, nx * -0.5 + ny * -0.34 + nz * 0.8) + 0.12 * Math.max(0, ny);
  const faces = (nx, ny, nz) => (nx * r.s + ny * r.c) * r.cp + nz * r.sp > 0.001;
  const LXN = lit(-1, 0, 0), LXP = lit(1, 0, 0), LYN = lit(0, -1, 0), LYP = lit(0, 1, 0);
  let plain = false; function side(p, q, u, v, c) {   // one upright face, darker towards the floor
    if (plain) return poly([p, q, u, v], c); const ex = q[0] - p[0], ey = q[1] - p[1], ux = v[0] - p[0], uy = v[1] - p[1], k = (ux * ex + uy * ey) / (ex * ex + ey * ey || 1), nx = ux - k * ex, ny = uy - k * ey;
    if (nx * nx + ny * ny < 60) return poly([p, q, u, v], c);
    const d = g.createLinearGradient(p[0], p[1], p[0] + nx, p[1] + ny); d.addColorStop(0, shade(c, 0.72)); d.addColorStop(0.6, c); d.addColorStop(1, shade(c, 1.08)); poly([p, q, u, v], d);
  }
  function box(x0, y0, x1, y1, z0, z1, col, rim = 1.32) {   // only the faces the camera sees; the upper edges catch the light
    const yy = r.c > 0 ? y1 : y0, xx = r.s > 0 ? x1 : x0, xo = r.s > 0 ? x0 : x1, yo = r.c > 0 ? y0 : y1;
    const A = P(xo, yy, z1), B = P(xx, yy, z1), C = P(xx, yo, z1), D = P(xo, yo, z1), h = (z1 - z0) * r.cp * cam.zoom, dn = (p) => [p[0], p[1] + h];
    if (h > 0.3) { if (Math.abs(r.c) > 0.002) side(dn(A), dn(B), B, A, shade(col, (r.c > 0 ? LYP : LYN) + (plain ? 0.1 : 0))); if (Math.abs(r.s) > 0.002) side(dn(B), dn(C), C, B, shade(col, (r.s > 0 ? LXP : LXN) + (plain ? 0.1 : 0))); }
    poly([A, B, C, D], col); if (!rim) return;
    g.beginPath(); g.moveTo(A[0], A[1]); g.lineTo(B[0], B[1]); g.lineTo(C[0], C[1]); g.strokeStyle = shade(col, rim); g.lineWidth = Math.max(0.7, cam.zoom); g.stroke();
  }
  function shadow(x0, y0, x1, y1, h, z = 4, a = 0.3) {   // where a box keeps the light from the floor
    const d = h * 0.62, e = h * 0.42; alpha(a, () => { poly([P(x0, y0, z), P(x1, y0, z), P(x1 + d, y0 + e, z), P(x1 + d, y1 + e, z), P(x0 + d, y1 + e, z), P(x0, y1, z)], "#0C1116"); });
    alpha(a * 0.5, () => poly([P(x0 - 3, y0 - 3, z), P(x1 + 3, y0 - 3, z), P(x1 + 3, y1 + 3, z), P(x0 - 3, y1 + 3, z)], "#0C1116"));
  }
  function tank(x, y, q, z0, z1, col, dome = 0) {   // an upright cylinder
    const k = cam.zoom, a = P(x, y, z0), b = P(x, y, z1), rx = q * k, ry = q * r.sp * k, d = g.createLinearGradient(a[0] - rx, 0, a[0] + rx, 0);
    d.addColorStop(0, shade(col, 0.82)); d.addColorStop(0.28, shade(col, 1.12)); d.addColorStop(0.62, shade(col, 0.72)); d.addColorStop(1, shade(col, 0.46));
    g.beginPath(); g.ellipse(a[0], a[1], rx, ry, 0, 0, Math.PI); g.lineTo(b[0] - rx, b[1]); g.ellipse(b[0], b[1], rx, ry, 0, Math.PI, 0, true); g.closePath(); g.fillStyle = d; g.fill();
    g.beginPath(); g.ellipse(b[0], b[1], rx, ry, 0, 0, 7); g.fillStyle = col; g.fill();
    if (dome) { const t = P(x, y, z1 + dome); g.beginPath(); g.moveTo(b[0] - rx, b[1]); g.bezierCurveTo(b[0] - rx, b[1] - (b[1] - t[1]) * 1.35 - ry * 0.7, b[0] + rx, b[1] - (b[1] - t[1]) * 1.35 - ry * 0.7, b[0] + rx, b[1]); g.ellipse(b[0], b[1], rx, ry, 0, 0, Math.PI); g.closePath(); g.fillStyle = d; g.fill(); }
    g.beginPath(); g.ellipse(b[0], b[1], rx, ry, 0, 0.25, Math.PI); g.strokeStyle = shade(col, 1.35); g.lineWidth = Math.max(0.7, k * 0.9); g.stroke();
  }
  function drum(x0, x1, y, z, q, col, turn = 0, dark = null, n = 14) {   // a cylinder that lies along the belt
    for (let i = 0; i < n; i++) { const a = (i / n) * 2 * Math.PI + turn, b = ((i + 1) / n) * 2 * Math.PI + turn, m = (a + b) / 2; if (!faces(0, Math.sin(m), Math.cos(m))) continue;
      const c = shade(dark && i % (n / 2) < 2 ? dark : col, Math.round(lit(0, Math.sin(m), Math.cos(m)) * 25) / 25), ya = y + Math.sin(a) * q, za = z + Math.cos(a) * q, yb = y + Math.sin(b) * q, zb = z + Math.cos(b) * q; poly([P(x0, ya, za), P(x1, ya, za), P(x1, yb, zb), P(x0, yb, zb)], c, c, 0.6); }
    const e = r.s > 0 ? x1 : x0, ring = (s) => Array.from({ length: 16 }, (_, i) => P(e, y + Math.sin(i * Math.PI / 8) * q * s, z + Math.cos(i * Math.PI / 8) * q * s)); poly(ring(1), shade(col, r.s > 0 ? LXP : LXN), shade(col, 1.25), Math.max(0.7, cam.zoom)); poly(ring(0.4), shade(col, 0.45));
  }
  function funnel(x, y, a, b, z0, z1, col) {   // narrow below, wide and open above
    const c4 = (q, z) => [P(x - q, y - q, z), P(x + q, y - q, z), P(x + q, y + q, z), P(x - q, y + q, z)], lo = c4(a, z0), hi = c4(b, z1), t = Math.hypot(b - a, z1 - z0), nz = -(b - a) / t, nh = (z1 - z0) / t, N = [[0, -1], [1, 0], [0, 1], [-1, 0]];
    N.forEach(([nx, ny], i) => { const j = (i + 1) % 4; if (faces(nx * nh, ny * nh, nz)) side(lo[i], lo[j], hi[j], hi[i], shade(col, lit(nx, ny, 0))); });
    poly(hi, "#20282F", shade(col, 1.3), Math.max(1, 1.6 * cam.zoom)); const inn = c4(a + (b - a) * 0.35, z1 - 6); N.forEach(([nx, ny], i) => { const j = (i + 1) % 4; if (faces(-nx, -ny, 0.01) && r.sp < 0.98) poly([inn[i], inn[j], hi[j], hi[i]], shade(col, 0.42)); });
  }
  function pipe(pts, w, col) { const q = pts.map((p) => P(...p)); g.lineJoin = g.lineCap = "round"; for (const [c, k, dy] of [[shade(col, 0.45), 1.35, 0.12], [col, 1, 0], [shade(col, 1.4), 0.26, -0.2]]) { g.beginPath(); q.forEach((p, i) => { const y = p[1] + dy * w * cam.zoom; i ? g.lineTo(p[0], y) : g.moveTo(p[0], y); }); g.strokeStyle = c; g.lineWidth = Math.max(0.6, w * k * cam.zoom); g.stroke(); } g.lineCap = "butt"; g.lineJoin = "miter"; }
  const dot = (p, q, c) => { g.beginPath(); g.arc(p[0], p[1], Math.max(0.6, q * cam.zoom), 0, 7); g.fillStyle = c; g.fill(); };
  function halo(p, q, rgb, a) { q *= cam.zoom; const d = g.createRadialGradient(p[0], p[1], 0, p[0], p[1], q); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = d; g.fillRect(p[0] - q, p[1] - q, 2 * q, 2 * q); }
  function glow(x, yy, q, rgb, a, z = 4, flat = 1, how = "source-over") {   // a round patch of light or shade that lies on the floor
    const p = P(x, yy, z), k = cam.zoom, d8 = devicePixelRatio || 1; g.save(); g.globalCompositeOperation = how;
    g.setTransform(d8 * r.c * k, d8 * r.s * r.sp * k, d8 * -r.s * k * flat, d8 * r.c * r.sp * k * flat, d8 * p[0], d8 * p[1]);
    const d = g.createRadialGradient(0, 0, 0, 0, 0, q); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(0.45, `rgba(${rgb},${a * 0.5})`); d.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = d; g.beginPath(); g.arc(0, 0, q, 0, 7); g.fill(); g.restore();
  }
  function fan(x, y, z, q, turn) {   // seen from above, in a dark ring
    const p = P(x, y, z), k = cam.zoom * q; g.beginPath(); g.ellipse(p[0], p[1], k, k * r.sp, 0, 0, 7); g.fillStyle = "#1B2229"; g.fill(); g.strokeStyle = "#9AA8B4"; g.lineWidth = Math.max(0.7, cam.zoom * 0.9); g.stroke();
    for (let i = 0; i < 4; i++) { const a = turn + i * Math.PI / 2; poly([p, P(x + Math.cos(a) * q * 0.86, y + Math.sin(a) * q * 0.86, z), P(x + Math.cos(a + 0.62) * q * 0.86, y + Math.sin(a + 0.62) * q * 0.86, z)], "#71808D"); } dot(p, q * 0.18, "#B6C1CB");
  }

  // ---------- machines ----------
  const STEEL = "#96A3AF", PALE = "#B1BCC6", DARK = "#46535F", DEEP = "#2B353F", SKIN = { r: "#627F96", e: "#5D8887", s: "#747BA2" };
  const KIND = [[/new|check|verif|tests$/i, "booth"], [/small test runs|main study runs/i, "cell"], [/test done|analys/i, "drum"], [/data access|main study ready/i, "cabinet"], [/data/i, "tanks"], [/design|plan/i, "table"], [/claim|build/i, "press"], [/writ/i, "rolls"], [/review|release/i, "pack"], [/question|requirement/i, "desk"]];
  const kindOf = (s) => (KIND.find((k) => k[0].test(s.name)) || [0, "cabinet"])[1];
  let low = 1;   // machines between the viewer and the belt duck, so that crates stay in view from every side
  // one machine: x is the middle of its stage, a the far edge of the belt; on = work goes on here, ask = it waits for the owner
  function module(kind, x, a, skin, on, ask, n) {
    const y0 = a - 33, y1 = a - 6, ym = (y0 + y1) / 2, Z = (z) => 4 + (z - 4) * low, h = 32, t = on ? T : 0, B = (x0, ya, x1, yb, z0, z1, c, rim) => box(x + x0, ya, x + x1, yb, Z(z0), Z(z1), c, rim);
    const near = r.c >= 0 ? y1 : y0, front = (u0, u1, z0, z1, c, st) => poly([P(x + u0, near, Z(z0)), P(x + u1, near, Z(z0)), P(x + u1, near, Z(z1)), P(x + u0, near, Z(z1))], c, st);
    const byX = (l) => l.sort((p, q) => (p[0] - q[0]) * (r.s >= 0 ? 1 : -1)).forEach((p) => p[1]()), byY = (l) => l.sort((p, q) => (p[0] - q[0]) * (r.c >= 0 ? 1 : -1)).forEach((p) => p[1]());
    B(-33, y0, 33, y1, 4, 9, DARK);
    if (kind === "desk") { B(-28, y0 + 2, 28, y1 - 8, 9, 24, STEEL); B(-28, y0 + 2, 28, y0 + 7, 20, 41, skin); if (r.c > 0) poly([P(x - 24, y0 + 7.2, Z(27)), P(x + 24, y0 + 7.2, Z(27)), P(x + 24, y0 + 7.2, Z(37)), P(x - 24, y0 + 7.2, Z(37))], on ? "#4F7F90" : "#26313A"); }
    else if (kind === "booth") {   // a glass cell with a scanning frame inside
      B(-27, y0 + 1, 27, y1 - 1, 9, 14, skin); const s = on ? Math.sin(t * 2.2) * 17 : 0, gl = "rgba(184,212,228,.2)", ed = "#A9B7C3", e = Math.max(0.7, 1.1 * cam.zoom), q = (x0, a0, x1, a1) => poly([P(x + x0, a0, Z(14)), P(x + x1, a1, Z(14)), P(x + x1, a1, Z(38)), P(x + x0, a0, Z(38))], gl, ed, e), u = y0 + 3, v = y1 - 3;
      r.c >= 0 ? q(-25, u, 25, u) : q(-25, v, 25, v); r.s >= 0 ? q(-25, u, -25, v) : q(25, u, 25, v);
      const m = on ? COL.run : "#74838F"; B(s - 2, u + 2, s + 2, u + 5, 14, 33, m); B(s - 2, u + 2, s + 2, v - 2, 31, 34, m); B(s - 2, v - 5, s + 2, v - 2, 14, 31, m);
      r.s >= 0 ? q(25, u, 25, v) : q(-25, u, -25, v); r.c >= 0 ? q(-25, v, 25, v) : q(-25, u, 25, u); poly([P(x - 25, u, Z(38)), P(x + 25, u, Z(38)), P(x + 25, v, Z(38)), P(x - 25, v, Z(38))], "rgba(200,224,238,.16)", "#C3CED8", e);
    } else if (kind === "cell") {
      B(-30, y0 + 1, 30, y1 - 1, 9, h, skin); const f = (u, z) => fan(x + u, ym, z, 10.5, on ? t * 5 + u : 0.4); B(-28, y0 + 2, 28, y1 - 2, h, h + 4, STEEL); byX([[-14, () => f(-14, Z(h + 4.3))], [14, () => f(14, Z(h + 4.3))]]);
    } else if (kind === "drum") {
      byX([[-26, () => B(-30, y0 + 1, -22, y1 - 1, 9, 27, STEEL)], [0, () => drum(x - 21, x + 21, ym, Z(26), 13 * low, PALE, -t * 1.6, skin)], [26, () => B(22, y0 + 1, 30, y1 - 1, 9, 27, STEEL)]]);
    } else if (kind === "cabinet") {
      byX([-20, 0, 20].map((u) => [u, () => { const z = u ? 36 : 42; B(u - 9, y0 + 2, u + 9, y1 - 2, 9, z, u ? STEEL : skin); for (let i = 0; i < 4; i++) { const q = 14 + i * 5.4; line(P(x + u - 6, near + (r.c >= 0 ? -2 : 2), Z(q)), P(x + u + 6, near + (r.c >= 0 ? -2 : 2), Z(q)), on && (Math.floor(t * 4) + i + u) % 3 === 0 ? "#8CCFE3" : DEEP, Math.max(0.7, 1.5 * cam.zoom)); } }]));
    } else if (kind === "tanks") {
      byX([-19, 5].map((u, i) => [u, () => { tank(x + u, ym, 11.5, Z(9), Z(i ? 24 : 27), i ? skin : PALE, 3 * low); }]).concat([[25, () => { B(19, y0 + 5, 31, y1 - 4, 9, 22, STEEL); fan(x + 25, ym, Z(22.4), 5, on ? t * 6 : 0.3); }]]));
    } else if (kind === "table") {
      B(-30, y0 + 1, 30, y1 - 1, 9, 21, STEEL); poly([P(x - 27, y0 + 4, Z(21)), P(x + 27, y0 + 4, Z(21)), P(x + 27, y1 - 4, Z(21)), P(x - 27, y1 - 4, Z(21))], "#33404B", "#5F6E7B"); const u = on ? Math.sin(t * 1.3) * 18 : 12, v = ym + (on ? Math.sin(t * 3.1) * 7 : 0);
      byY([[y0, () => B(u - 3, y0 + 1, u + 3, y0 + 4, 21, 36, skin)], [ym, () => B(u - 3, y0 + 1, u + 3, y1 - 1, 32, 37, skin)], [y1, () => B(u - 3, y1 - 4, u + 3, y1 - 1, 21, 32, skin)]]); line(P(x + u, v, Z(32)), P(x + u, v, Z(23)), "#C3CBD3", 1.6 * cam.zoom); if (on) halo(P(x + u, v, Z(22)), 12, "190,232,245", 0.8);
    } else if (kind === "press") {
      const s = on ? Math.pow(Math.abs(Math.sin(t * 1.5)), 0.6) * 10 : 8; B(-24, y0 + 2, 24, y1 - 2, 9, 16, DARK); byX([[-26, () => B(-31, y0 + 2, -21, y1 - 2, 9, 36, skin)], [0, () => { B(-16, y0 + 5, 16, y1 - 5, 17 + s, 24 + s, PALE); B(-5, ym - 4, 5, ym + 4, 24 + s, 36, DARK); }], [26, () => B(21, y0 + 2, 31, y1 - 2, 9, 36, skin)]]); B(-31, ym - 6, 31, ym + 6, 36, 41, skin); byX([-9, 9].map((u) => [u, () => tank(x + u, ym, 4.5, Z(41), Z(48), PALE)]));
    } else if (kind === "rolls") {
      byX([[-27, () => B(-31, y0 + 1, -25, y1 - 1, 9, 36, skin)], [0, () => byY([[y0, () => drum(x - 24, x + 24, y0 + 8, Z(28), 7 * low, PALE, -t * 3, DARK, 10)], [y1, () => { poly([P(x - 19, y0 + 9, Z(34.5)), P(x + 19, y0 + 9, Z(34.5)), P(x + 19, y1 - 8, Z(24)), P(x - 19, y1 - 8, Z(24))], "#B9C4CD"); drum(x - 24, x + 24, y1 - 8, Z(17), 7 * low, STEEL, t * 3, DARK, 10); }]])], [27, () => B(25, y0 + 1, 31, y1 - 1, 9, 36, skin)]]);
    } else {   // pack: a hooded station with flat boards next to it
      byX([[-10, () => { B(-30, y0 + 1, 10, y1 - 1, 9, 38, skin); front(-24, 4, 13, 30, "#222B33"); if (on) { const s = 13 + (t * 9) % 15; front(-24, 4, s, s + 1.6, "#8CCFE3"); } B(-27, y0 + 4, 7, y1 - 4, 38, 42, STEEL); }], [22, () => { for (let i = 0; i < 4; i++) B(14, y0 + 4 + (i % 2), 31, y1 - 4 + (i % 2), 9 + i * 3.6, 12 + i * 3.6, i % 2 ? PALE : STEEL); }]]);
    }
    const c = on ? COL.run : ask ? COL.you : "#5E6D7A"; 
    if (on || ask) { const q = P(x + 30, y0 + 3, Z(h + 20)); line(P(x + 30, y0 + 3, Z(9)), q, "#7C8A97", 1.6 * cam.zoom); halo(q, 17, on ? "140,207,227" : "240,182,92", 0.6); dot(q, 2.8, c); }
  }
  function strip(w, sw, st) {   // the machines of one belt, with the tray and the pipe that join them
    const a = w.y - BW / 2, order = w.stages.map((s, i) => i).sort((p, q) => (p - q) * (r.s >= 0 ? 1 : -1)), Z = (z) => 4 + (z - 4) * low;
    const tray = () => { box(-30, a - 39, L + 10, a - 35, 4, 8, "#3E4A55"); pipe([[-26, a - 37, Z(18)], [L + 4, a - 37, Z(18)]], 4, "#6F7F8D"); for (let i = 0; i < w.stages.length; i++) pipe([[(i + 0.5) * sw + 22, a - 37, Z(18)], [(i + 0.5) * sw + 22, a - 30, Z(18)]], 3, "#6F7F8D"); };
    if (r.c >= 0) tray();
    for (const i of order) { const x = (i + 0.5) * sw; module(kindOf(w.stages[i]), x, a, SKIN[w.kind] || SKIN.r, st[i] === "run", st[i] === "you", i); }
    if (r.c < 0) tray();
  }
  function intake(w) {   // the hopper at the head of a belt; it turns over while the lab looks for a new idea
    const y = w.y, on = w.busy; box(-50, y - 22, -4, y + 22, 4, 15, DARK); box(-46, y - 18, -6, y + 18, 15, 25, STEEL); funnel(-26, y, 9, 19, 25, 46, SKIN[w.kind] || SKIN.r);
    if (on) { const p = P(-26, y, 44); halo(p, 26, "140,207,227", 0.6); for (let i = 0; i < 3; i++) { const a = T * 1.8 + i * 2.09; box(-26 + Math.cos(a) * 8 - 3, y + Math.sin(a) * 8 - 3, -26 + Math.cos(a) * 8 + 3, y + Math.sin(a) * 8 + 3, 41, 47, "#8CCFE3"); } }
    const f = r.c >= 0 ? y + 22.1 : y - 22.1; poly([P(-46, f, 8), P(-8, f, 8), P(-8, f, 10.5), P(-46, f, 10.5)], on ? COL.run : "#5E6D7A");
  }
  function tunnel(w) {   // the closed end of a belt: whatever leaves it is done
    const y = w.y, skin = SKIN[w.kind] || SKIN.r; box(L + 4, y - 24, L + 40, y + 24, 4, 42, STEEL); box(L + 9, y - 19, L + 35, y + 19, 42, 46, skin);
    if (r.s < 0) { const f = L + 3.9; poly([P(f, y - 17, TOP), P(f, y + 17, TOP), P(f, y + 17, 39), P(f, y - 17, 39)], "#1D252C", "#A3AFBA", Math.max(0.7, cam.zoom)); for (const d of [-8.5, 0, 8.5]) line(P(f, y + d, TOP + 3), P(f, y + d, 39), "#4A5864", Math.max(0.6, cam.zoom)); }
    const f = r.c >= 0 ? y + 24.1 : y - 24.1; poly([P(L + 10, f, 24), P(L + 34, f, 24), P(L + 34, f, 35), P(L + 10, f, 35)], shade(skin, 0.7)); box(L + 40, y - 13, L + 54, y + 13, 8, 18, DARK);
  }
  function store(w) {   // one bay of the high rack: the finished crates of this belt
    const xa = L + 56, xb = L + 104, ya = w.y - 55, yb = w.y + 25, ym = (ya + yb) / 2, c = "#8493A1", zs = [12, 43], deep = (x, y) => x * r.s + y * r.c, parts = [];
    const post = (x, y) => box(x, y, x + 3, y + 3, 4, 72, c), P4 = [[xa, ya], [xa, yb - 3], [xb - 3, ya], [xb - 3, yb - 3]].sort((p, q) => deep(...p) - deep(...q));
    post(...P4[0]); post(...P4[1]);
    const item = (k) => w.done[k], slots = [[-19, 1], [19, 1], [-19, 0], [19, 0]].map(([d, l], k) => ({ x: (xa + xb) / 2, y: ym + d, l, it: item(k) }));
    for (const l of [0, 1]) { for (const x of r.s >= 0 ? [xa + 9, xb - 13] : [xb - 13, xa + 9]) box(x, ya + 1, x + 4, yb - 1, zs[l] - 3, zs[l], "#6A7986"); for (const y of r.c >= 0 ? [ya, yb - 3] : [yb - 3, ya]) box(xa, y, xb, y + 3, zs[l] - 4, zs[l], "#7B8A97"); slots.filter((s) => s.l === l).sort((p, q) => deep(p.x, p.y) - deep(q.x, q.y)).forEach((s) => { if (s.it) crate(s.x, s.y, 13, zs[l], 21, { ...s.it, quiet: w.done.length > 1 }, w); }); }
    post(...P4[2]); for (const [x0, y0, x1, y1] of [[xa, ya, xa + 3, yb], [xb - 3, ya, xb, yb], [xa, ya, xb, ya + 3], [xa, yb - 3, xb, yb]]) box(x0, y0, x1, y1, 69, 72, c); post(...P4[3]);
    if (w.done.length > 1) tags.push({ p: P((xa + xb) / 2, ym, 74), it: { id: w.reports + " finished", state: "done" }, rank: 3 });
  }
  function belt(w) {
    const a = w.y - BW / 2, b = w.y + BW / 2, n = w.stages.length, sw = L / n, st = {}; w.items.forEach((i) => { if (i.state === "run" || (i.state === "you" && st[i.stage] !== "run")) st[i.stage] = i.state; });
    if (r.s < 0) { store(w); tunnel(w); } else intake(w);
    if (r.c >= 0) strip(w, sw, st);
    for (let x = 30; x < L; x += 104) box(x, a + 3, x + 8, b - 3, 4, 7, DARK);
    box(0, a, L, b, 7, BH + 2, "#6D7B88", 0); poly([P(0, a + 3, TOP), P(L, a + 3, TOP), P(L, b - 3, TOP), P(0, b - 3, TOP)], "#333E49");
    const lit2 = Object.keys(st).map((i) => ({ x: (+i + 0.5) * sw, run: st[i] === "run" })), live = (x) => lit2.some((q) => q.run && Math.abs(x - q.x) < 52);
    for (const q of lit2) { const c = P(q.x - 62, w.y, TOP), e = P(q.x + 62, w.y, TOP), d = g.createLinearGradient(c[0], c[1], e[0], e[1]), rgb = q.run ? "104,176,198" : "196,150,78"; d.addColorStop(0, `rgba(${rgb},0)`); d.addColorStop(0.5, `rgba(${rgb},.62)`); d.addColorStop(1, `rgba(${rgb},0)`); poly([P(q.x - 62, a + 3, TOP), P(q.x + 62, a + 3, TOP), P(q.x + 62, b - 3, TOP), P(q.x - 62, b - 3, TOP)], d); }
    g.beginPath(); for (let x = 14; x < L; x += 14) { const xx = live(x) ? x + (tick % 14) - 7 : x, p = P(xx, a + 3, TOP), q = P(xx, b - 3, TOP); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); } g.strokeStyle = "rgba(24,31,38,.62)"; g.lineWidth = Math.max(0.6, cam.zoom * 1.1); g.stroke();
    for (const e of r.c >= 0 ? [a, b - 3] : [b - 3, a]) box(0, e, L, e + 3, BH + 2, TOP + 2, "#8593A0", 1.3);
    if (r.c > 0) for (const q of lit2) { poly([P(q.x - 40, b + 0.1, 8.4), P(q.x + 40, b + 0.1, 8.4), P(q.x + 40, b + 0.1, 11), P(q.x - 40, b + 0.1, 11)], q.run ? COL.run : COL.you); }   // the state of the stage as a lit line
    // gates and crates, far to near
    const things = []; w.stages.forEach((s, i) => { if (s.mark) things.push({ x: (i + 1) * sw - 3, gate: s.mark }); });
    const by = {}; w.items.forEach((i) => (by[i.stage] ??= []).push(i));
    for (const [s, list] of Object.entries(by)) list.forEach((i, k) => things.push({ x: (+s + 0.5) * sw + (k - (list.length - 1) / 2) * Math.min(36, (sw - 34) / Math.max(1, list.length - 1 || 1)), item: i }));
    things.sort((p, q) => (p.x - q.x) * (r.s >= 0 ? 1 : -1));
    for (const t of things) t.gate ? gate(t, w, a, b, live(t.x)) : crate(t.x, w.y, 14, TOP, 27, t.item, w);
    if (r.c < 0) strip(w, sw, st);
    if (r.s < 0) intake(w); else { tunnel(w); store(w); }
  }
  function gate(t, w, a, b, on) {   // a slim arm over the belt: here reviewers must accept, or (amber) the owner signs
    const x = t.x, c = t.gate === "sign" ? COL.you : "#8593A0", post = () => box(x, a - 4, x + 3.4, a - 0.5, 4, 43, "#74828F"), arm = () => box(x, a - 4, x + 3.4, b + 1, 43, 46.5, c);
    if (r.c >= 0) { post(); arm(); } else { arm(); post(); }
    if (on) { alpha(0.2, () => poly([P(x + 2, a + 2, TOP), P(x + 2, b - 2, TOP), P(x + 2, b - 2, 43), P(x + 2, a + 2, 43)], COL.run)); }
  }
  let tags = [];
  function crate(x, yy, h, z, up, it, w) {
    const c = COL[it.state], rim = { stop: 2.6, pause: 1.6 }[it.state] || 1.12, k = h * 0.3; alpha(0.45, () => poly([P(x - h - 1, yy - h - 1, z + 0.2), P(x + h + 9, yy - h + 2, z + 0.2), P(x + h + 9, yy + h + 3, z + 0.2), P(x - h - 1, yy + h + 3, z + 0.2)], "#0C1116"));
    if (it.state === "run" || it.state === "you") halo(P(x, yy, z + up / 2), 42, it.state === "run" ? "140,207,227" : "240,182,92", 0.26);
    plain = true; box(x - h, yy - h, x + h, yy + h, z, z + up, c, rim); plain = false;
    const t = shade(c, it.state === "stop" ? 1.45 : 0.8), y1 = r.c >= 0 ? yy + h : yy - h, x1 = r.s >= 0 ? x + h : x - h, e = Math.max(0.7, 1.1 * cam.zoom); line(P(x - h, y1, z + up * 0.68), P(x + h, y1, z + up * 0.68), shade(t, 0.78), e); line(P(x1, yy - h, z + up * 0.68), P(x1, yy + h, z + up * 0.68), shade(t, 0.86), e); poly([P(x - k, yy - h, z + up), P(x + k, yy - h, z + up), P(x + k, yy + h, z + up), P(x - k, yy + h, z + up)], shade(c, it.state === "stop" ? 1.22 : 0.91));
    const p = P(x, yy, z + up); hits.push({ p: P(x, yy, z + up / 2), rad: h * 1.5 * cam.zoom, it, w });
    if (it.state === "run" && !it.quiet) { const s = (still ? 0 : Math.sin(T * 1.9 + x)) * (h - 1); line(P(x + s, yy - h, z + up + 0.3), P(x + s, yy + h, z + up + 0.3), "#E4F7FC", 1.6 * cam.zoom); line(P(x + s, y1, z), P(x + s, y1, z + up), "#BFE9F5", 1.6 * cam.zoom); }
    if (!it.quiet) tags.push({ p, it, rank: { you: 0, run: 1, pause: 2, done: 3, stop: 4 }[it.state] });
  }

  // ---------- the site ----------
  const lanes = () => plats.map((p, k) => ({ y: p.y0 - 21, k })).slice(1).concat([{ y: depth + 26, k: plats.length }]);
  function ground() {   // the plinth with its marked routes, the platforms and the light on them: drawn once for each camera
    const o = room(), F = "#303B45", flat = (x0, y0, x1, y1, z, c, st, w) => poly([P(x0, y0, z), P(x1, y0, z), P(x1, y1, z), P(x0, y1, z)], c, st, w);
    const wing = [[o.x0, o.y0, o.x1, o.y1], [o.x1, o.y0, o.x2, o.y2]]; if (r.s < 0) wing.reverse();
    for (const [a, b, c, d] of wing) box(a + 7, b + 7, c - 7, d - 7, -26, -9, "#1B2229", 0); for (const [a, b, c, d] of wing) box(a, b, c, d, -10, 0, "#5A6976", 0);
    const L6 = (q) => [[o.x0 + q, o.y0 + q], [o.x2 - q, o.y0 + q], [o.x2 - q, o.y2 - q], [o.x1 - q, o.y2 - q], [o.x1 - q, o.y1 - q], [o.x0 + q, o.y1 - q]].map((v) => P(...v)); poly(L6(0), "#5A6976", "#8D9CA9", Math.max(0.8, 1.3 * cam.zoom)); poly(L6(5), F);
    g.beginPath(); for (let x = o.x0 + 64; x < o.x2; x += 64) { const p = P(x, o.y0 + 5), q = P(x, (x < o.x1 - 5 ? o.y1 : o.y2) - 5); g.moveTo(...p); g.lineTo(...q); } for (let y = o.y0 + 64; y < o.y1; y += 64) { const p = P(o.x0 + 5, y), q = P((y < o.y2 - 5 ? o.x2 : o.x1) - 5, y); g.moveTo(...p); g.lineTo(...q); } g.strokeStyle = "#2C3640"; g.lineWidth = Math.max(0.6, cam.zoom); g.stroke();
    const ls = lanes(), H2 = 15, ya = 40, yb = depth + 26, C = "#8E9DAA", lw = Math.max(0.8, 1.6 * cam.zoom);
    flat(LANE - H2, ya, LANE + H2, yb + H2, 0.1, "#3D4A56"); for (const l of ls) flat(30, l.y - H2, LANE, l.y + H2, 0.1, "#3D4A56");
    const seg = (x0, y0, x1, y1) => line(P(x0, y0, 0.2), P(x1, y1, 0.2), C, lw); seg(LANE + H2, ya, LANE + H2, yb + H2); seg(LANE - H2, ya, LANE + H2, ya);
    let y = ya; for (const l of ls) { seg(LANE - H2, y, LANE - H2, l.y - H2); y = l.y + H2; seg(30, l.y - H2, LANE - H2, l.y - H2); seg(30, l.y + H2, l.y === yb ? LANE + H2 : LANE - H2, l.y + H2); flat(34, l.y - 10, 76, l.y + 10, 0.2, "#46545F", C, lw); }
    g.setLineDash([9 * cam.zoom, 9 * cam.zoom]); line(P(LANE, ya), P(LANE, yb), "#5C6B78", lw); for (const l of ls) line(P(80, l.y), P(LANE, l.y), "#5C6B78", lw); g.setLineDash([]);
    for (const p of plats) { shadow(X0, p.y0, X1, p.y1, 7, 0, 0.34); box(X0, p.y0, X1, p.y1, 0, 4, "#3F4C58", 1.6); for (let x = 0; x <= L; x += L / p.stages.length) line(P(x, p.y0, 4), P(x, p.y1, 4), "#3C4955", Math.max(0.6, cam.zoom)); }
    // cool light from above in even pools, less towards the edges
    for (const p of plats) for (const x of [130, 500, 870]) glow(x, (p.y0 + p.y1) / 2, 240, "168,200,222", 0.36, 4, Math.min(1, 0.5 + (p.y1 - p.y0) / 700), "source-atop"); glow(1160, depth * 0.6, 190, "168,200,222", 0.24, 0, 1.3, "source-atop");
    for (const w of rows) { const a = w.y - BW / 2, sw = L / w.stages.length; w.stages.forEach((s, i) => shadow((i + 0.5) * sw - 33, a - 33, (i + 0.5) * sw + 33, a - 6, 32)); shadow(0, a, L, a + BW, 13, 4, 0.34); shadow(-50, w.y - 22, -4, w.y + 22, 36); shadow(L + 4, w.y - 24, L + 40, w.y + 24, 48); alpha(0.32, () => flat(L + 58, w.y - 52, L + 118, w.y + 27, 4.1, "#0C1116")); }
    glow(1240, -8, 90, "0,0,0", 0.3, 0, 1, "source-atop"); glow(520, -48, 640, "0,0,0", 0.3, 0, 0.07);
    glow((o.x0 + o.x1) / 2, (o.y0 + o.y1) / 2 + 40, 900, "0,0,0", 0.5, -40, (o.y1 - o.y0) / 1150, "destination-over");   // last, so that light stays on the slab
  }
  function utilities() {   // tanks, coolers and the main pipes along the far edge
    const y = -52, Z = (z) => z * low, tk = [-46, -4, 38].map((x, i) => [x, () => { tank(x, y, 17, 0, Z(i === 1 ? 50 : 42), i === 1 ? "#5B7488" : PALE, 7 * low); }]);
    const cool = [170, 262, 354].map((x) => [x, () => { box(x - 38, y - 17, x + 38, y + 17, 0, Z(26), STEEL); for (const d of r.s >= 0 ? [-18, 18] : [18, -18]) fan(x + d, y, Z(26.4), 13, T * 1.4 + d); for (let i = 0; i < 4; i++) { const f = r.c >= 0 ? y + 17.1 : y - 17.1; line(P(x - 32, f, Z(6 + i * 4.4)), P(x + 32, f, Z(6 + i * 4.4)), "#4A5763", Math.max(0.6, 1.2 * cam.zoom)); } }]);
    const sub = Array.from({ length: 7 }, (_, i) => 920 + i * 27).map((x, i) => [x, () => { box(x - 13, y - 14, x + 13, y + 12, 0, Z(38), i % 3 === 1 ? "#5B7488" : "#7A8895"); const f = r.c >= 0 ? y + 12.1 : y - 14.1; line(P(x - 7, f, Z(30)), P(x + 7, f, Z(30)), "#35414C", Math.max(0.6, 1.6 * cam.zoom)); line(P(x + 8, f, Z(14)), P(x + 8, f, Z(22)), "#B6C1CB", Math.max(0.6, 1.2 * cam.zoom)); }]);
    const rack = [430, 530, 630, 730, 830].map((x) => [x, () => { box(x - 2, y - 10, x + 2, y - 6, 0, Z(34), "#6D7B88"); box(x - 2, y + 6, x + 2, y + 10, 0, Z(34), "#6D7B88"); box(x - 2, y - 12, x + 2, y + 12, Z(34), Z(37), "#8895A2"); }]);
    tk.concat(cool, sub, rack).sort((p, q) => (p[0] - q[0]) * (r.s >= 0 ? 1 : -1)).forEach((p) => p[1]());
    for (const [d, c] of (r.c >= 0 ? [-7, 0, 7] : [7, 0, -7]).map((d) => [d, d ? "#7B8A97" : "#5F7D90"])) pipe([[392, y + d, Z(20)], [408, y + d, Z(20)], [414, y + d, Z(40)], [888, y + d, Z(40)], [894, y + d, Z(22)], [906, y + d, Z(22)]], 4.6, c);
  }
  function control() {   // the glass control room in the far corner; its wall screen shows the real belts as lines and dots
    const x0 = 1184, x1 = 1298, y0 = -66, y1 = 52, h = 50 * (0.5 + low / 2), rail = "#A3AFBA", e = Math.max(0.8, 1.2 * cam.zoom);
    box(x0 - 4, y0 - 4, x1 + 4, y1 + 4, 0, 5, "#56646F"); poly([P(x0, y0, 5), P(x1, y0, 5), P(x1, y1, 5), P(x0, y1, 5)], "#5F7180"); glow(1241, -8, 78, "214,232,242", 0.5, 5, 1, "lighter");
    const pane = (a, b) => { const q = [P(...a, 5), P(...b, 5), P(...b, h), P(...a, h)]; poly(q, "rgba(168,200,218,.17)", "rgba(200,220,232,.6)", e); for (const u of [1 / 3, 2 / 3]) { const m = [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u]; line(P(...m, 5), P(...m, h), "rgba(190,210,223,.42)", e); } const s = (u, z) => P(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, z); poly([s(0.1, 5), s(0.2, 5), s(0.3, h), s(0.2, h)], "rgba(225,240,248,.12)"); };
    const W4 = [[[x0, y0], [x1, y0], -r.c], [[x0, y1], [x1, y1], r.c], [[x0, y0], [x0, y1], -r.s], [[x1, y0], [x1, y1], r.s]]; W4.filter((q) => q[2] <= 0).forEach((q) => pane(q[0], q[1]));
    if (r.c > 0) { const at = (u, v) => P(x0 + 10 + u * 94, y0 + 3, h - 7 - v * (h - 21)); poly([at(0, 0), at(1, 0), at(1, 1), at(0, 1)], "#1E272F", "#7F8E9B", e); rows.forEach((w, i) => { const v = (i + 0.8) / (rows.length + 0.6); line(at(0.06, v), at(0.94, v), "#4A5864", e * 0.8); w.items.forEach((q) => dot(at(0.06 + 0.88 * (q.stage + 0.5) / w.stages.length, v), 1.9, q.state === "stop" ? "#64727F" : COL[q.state])); }); }
    const desk = [[x0 + 22, y0 + 38, x1 - 22, y0 + 52], [x0 + 22, y0 + 74, x1 - 22, y0 + 88]]; for (const d of r.c >= 0 ? desk : desk.reverse()) { box(...d, 5, 17, "#8895A2"); for (const x of [d[0] + 8, d[0] + 29, d[0] + 50]) box(x, d[1] + 2, x + 14, d[1] + 4, 17, 26, "#35414C"); }
    W4.filter((q) => q[2] > 0).forEach((q) => pane(q[0], q[1])); for (const [a, b, c, d] of [[x0 - 1, y0 - 1, x1 + 1, y0 + 2], [x0 - 1, y1 - 2, x1 + 1, y1 + 1], [x0 - 1, y0, x0 + 2, y1], [x1 - 2, y0, x1 + 1, y1]]) box(a, b, c, d, h, h + 3, rail);
  }
  function carts() {   // each drives its lane to the store and back while something runs, else it stands on its pad
    return !plats.length ? [] : lanes().map((l, k) => {
      const up = l.k < plats.length ? plats[l.k - 1] : plats[plats.length - 1], d1 = LANE - 55, d2 = Math.max(30, l.y - (up.y0 + up.y1) / 2 - 10), len = d1 + d2, cyc = 2 * len / 62 + 8, t = still || !moving ? 0 : (T + k * 17) % cyc, half = len / 62;
      const s = t < half ? t / half : t < half + 4 ? 1 : t < 2 * half + 4 ? 1 - (t - half - 4) / half : 0, e = (s * s * (3 - 2 * s) * 0.3 + s * 0.7) * len, x = 55 + Math.min(d1, e), y = l.y - Math.max(0, e - d1), cross = e > d1;
      return { y, cross: x > 1124, draw: () => cart(x, y, cross, t < half + 2) }; });
  }
  function cart(x, y, turned, full) {
    const a = turned ? 11 : 20, b = turned ? 20 : 11; shadow(x - a, y - b, x + a, y + b, 12, 0.2, 0.36); box(x - a, y - b, x + a, y + b, 2, 10, "#A9B5C0"); box(x - a + 2, y - b + 2, x + a - 2, y + b - 2, 10, 12, DARK, 0); if (full && moving) box(x - a + 5, y - b + 3, x + a - 5, y + b - 3, 12, 23, "#5B7488");
    const f = r.c >= 0 ? y + b : y - b; line(P(x - a + 2, f, 5), P(x + a - 2, f, 5), moving ? "#D5E0E8" : "#5E6D7A", Math.max(0.7, 1.4 * cam.zoom));
  }

  function text(s, x, yy, { col = "#D3DAE0", size = 13, bold = false, align = "left" } = {}) { g.font = `${bold ? 600 : 400} ${size}px system-ui, sans-serif`; g.textAlign = align; g.textBaseline = "middle"; g.lineWidth = 4; g.strokeStyle = "rgba(28,34,41,.88)"; g.lineJoin = "round"; g.strokeText(s, x, yy); g.lineJoin = "miter"; g.fillStyle = col; g.fillText(s, x, yy); }
  let drawn = "";
  function draw() {
    r = R(); const dpr = devicePixelRatio || 1, k = Math.max(0, Math.min(1, (r.c + 0.2) / 0.4)); low = 0.42 + 0.58 * k * k * (3 - 2 * k); hits = []; tags = [];
    const key = [cam.yaw, cam.pitch, cam.zoom, cam.px, cam.py, cv.width, cv.height, version].join();
    if (key !== drawn) { drawn = key; if (base.width !== cv.width || base.height !== cv.height) { base.width = cv.width; base.height = cv.height; } g = under; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); ground(); g = main; }
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, cv.width, cv.height); g.drawImage(base, 0, 0); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    for (const w of rows) w.items.forEach((i) => { if (i.state === "run" || i.state === "you") glow((i.stage + 0.5) * L / w.stages.length, w.y, 96, i.state === "run" ? "110,190,214" : "226,166,80", 0.3, 4, 0.62, "lighter"); });
    const order = (a, b) => (a - b) * (r.c >= 0 ? 1 : -1), cs = carts(), side2 = () => { control(); cs.filter((c) => c.cross).sort((a, b) => order(a.y, b.y)).forEach((c) => c.draw()); };
    if (r.c >= 0) utilities(); if (r.s < 0) side2();   // the lane and the control room lie beyond the belts, or in front of them
    for (const w of [...rows, ...cs.filter((c) => !c.cross)].sort((a, b) => order(a.y, b.y))) w.draw ? w.draw() : belt(w);
    if (r.s >= 0) side2(); if (r.c < 0) utilities();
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
    for (const p of plats) { const e = r.c >= 0 ? p.y1 : p.y0, n = p.stages.length; p.stages.concat({ name: p.end, at: L + 60 }).forEach((s, i) => { const q = P(s.at ?? ((i + 0.5) * L) / n, e, 4); g.font = "13px system-ui, sans-serif"; const w = g.measureText(s.name).width; const d = [5, 19, -7].find((v) => free(q[0] - w / 2, q[1] + v, w, 16)); if (d !== undefined && (d === 5 || !small)) text(s.name, q[0], q[1] + d + 8, { align: "center" }); }); }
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
