// The factory floor in 3D, look "line": a modern automated production hall. Own small orthographic renderer on a canvas,
// no library. The scene comes as JSON with the page and again on every change of the ledger. The camera stays where you put it.
// Belts, robot arms, scanners, the crane and the carts move only while something runs. Only the wall fans turn always.
(() => {
  const root = document.getElementById("floor3d"); if (!root) return;
  let last = document.getElementById("floor3d-data").textContent;
  const cv = root.querySelector("canvas"), main = cv.getContext("2d"), tip = root.querySelector(".tip3"); let g = main, fine = 1;   // fine: canvas pixels for one pixel of the page
  const still = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const COL = { you: "#F0B65C", run: "#8CCFE3", pause: "#64727F", stop: "#39434D", done: "#E8ECEF" };
  const INK = { you: "#20262D", run: "#20262D", pause: "#E8ECEF", stop: "#C3CBD3", done: "#20262D" };
  const rad = Math.PI / 180, L = 1000, PITCH = 68, BW = 42, BZ = 22, CH = 26;   // BZ: height of the belt, CH: height of a crate
  // layout: one zone per lab type, one belt per lab
  const X0 = -30, X1 = L + 130; let plats, rows, depth, mid, moving, version = 0;
  function build(data) {
    let y = 0; plats = []; rows = []; version++;
    for (const t of data) {
      const y0 = y; y += 42;
      for (const l of t.labs) { rows.push({ ...l, kind: t.kind, stages: t.stages, y: y + BW / 2 }); y += PITCH; }
      plats.push({ name: t.name, kind: t.kind, stages: t.stages, end: t.end, y0, y1: y }); y += 66;
    }
    depth = Math.max(60, y - 66); mid = [(X0 + X1) / 2, depth / 2]; moving = rows.some((w) => w.busy || w.items.some((i) => i.state === "run"));
    for (const w of rows) {   // where each crate stands
      const sw = L / w.stages.length, by = {}; w.items.forEach((i) => (by[i.stage] ??= []).push(i)); w.at = [];
      for (const [st, list] of Object.entries(by)) list.forEach((it, k) => w.at.push({ it, x: (+st + 0.5) * sw + (k - (list.length - 1) / 2) * Math.min(36, (sw - 34) / Math.max(1, list.length - 1)) }));
    }
    rows.forEach(staff);
  }
  // Which robot arms a belt has, and where they stand: beside a crate that runs or asks, else parked. In the corner view an arm
  // must not stand in front of a crate of a belt behind it, so every place gets a price and the cheapest one wins.
  function staff(w) {
    const c = Math.cos(27 * rad), s = -Math.sin(27 * rad), sp = Math.sin(34 * rad), cp = Math.cos(34 * rad), q = (x, y, z) => [x * c - y * s, (x * s + y * c) * sp - z * cp]; w.arms = [];
    const price = (x) => { const [ax, ay] = q(x, w.y - 31, 0); let n = 0;
      for (const v of rows) for (const t of v.at) { const [bx, by] = q(t.x, v.y, BZ + CH / 2); if (v.y < w.y && by < ay + 10 && by > ay - 78) n += Math.max(0, 34 - Math.abs(bx - ax)); }
      for (const a of w.arms) n += Math.max(0, 44 - Math.abs(a.x - x)) * 3; return n + (x < 14 || x > L - 14 ? 999 : 0); };
    const best = (xs) => xs.map((x) => [price(x), x]).sort((a, b) => a[0] - b[0])[0];
    for (const t of w.at) if (t.it.state === "run" || t.it.state === "you") for (const side of t.it.state === "run" ? [-1, 1] : [-1]) {
      const [n, x] = best((side < 0 ? [-34, -40, -28, 34, 40] : [34, 40, 28]).map((d) => t.x + d)); if (side < 0 || n < 8) w.arms.push({ x, job: t.it.state, to: t.x });
    }
    if (w.busy) w.arms.push({ x: best([20, 34, 48])[1], job: "feed", to: 34 });
    for (let i = 0; i < (w.kind === "r" ? 1 : 2); i++) { const [n, x] = best(Array.from({ length: 24 }, (_, k) => 24 + k * 41).filter((v) => w.arms.every((a) => Math.abs(a.x - v) > 190))) || [99]; if (n < 3) w.arms.push({ x, job: "park", to: x + 30 }); }
  }
  build(JSON.parse(last));
  const PRE = { corner: [-27, 34], front: [0, 42], top: [0, 88] };
  const cam = { yaw: -27, pitch: 34, zoom: 1, px: 0, py: 0 }; let W = 0, H = 0, mode = "move", hits = [], tick = 0, seen = true;
  const R = () => { const a = cam.yaw * rad, p = cam.pitch * rad; return { c: Math.cos(a), s: Math.sin(a), sp: Math.sin(p), cp: Math.cos(p) }; };
  let r = R(), T = 0, J = moving ? 16 : 0;   // T: seconds of room time. J: seconds of work, stands still when nothing runs
  const WALL = 112, room = () => ({ x0: -64, x1: 1206, y0: -112, y1: depth + 66 });
  const P = (x, yy, z = 0) => { const dx = x - mid[0], dy = yy - mid[1]; return [W / 2 + cam.px + (dx * r.c - dy * r.s) * cam.zoom, H / 2 + cam.py + ((dx * r.s + dy * r.c) * r.sp - z * r.cp) * cam.zoom]; };
  function fit() {   // the zoom and offset that show the whole floor with room for the labels
    const z = cam.zoom; cam.zoom = 1; cam.px = cam.py = 0; r = R();
    const o = room(), q = [[o.x0, o.y0], [o.x1, o.y0], [o.x0, o.y1], [o.x1, o.y1]].flatMap(([a, b]) => [P(a, b, -10), P(a, b, (a === o.x0) === (r.s >= 0) || (b === o.y0) === (r.c >= 0) ? WALL + 6 : 0)]), xs = q.map((v) => v[0]), ys = q.map((v) => v[1]);
    const m = W < 600 ? 14 : 150, out = { zoom: Math.min((W - m - (W < 600 ? 14 : 24)) / (Math.max(...xs) - Math.min(...xs)), (H - (W < 600 ? 40 : 28)) / (Math.max(...ys) - Math.min(...ys))) };
    out.px = (W / 2 - (Math.max(...xs) + Math.min(...xs)) / 2) * out.zoom + (W < 600 ? 0 : 50); out.py = (H / 2 - (Math.max(...ys) + Math.min(...ys)) / 2) * out.zoom; cam.zoom = z; return out;
  }

  // ---------- drawing tools ----------
  const memo = new Map(), keep = (k, f) => { let v = memo.get(k); if (v === undefined) memo.set(k, v = f()); return v; };
  const shade = (hex, k) => keep(hex + k, () => "#" + [1, 3, 5].map((i) => Math.max(0, Math.min(255, Math.round(parseInt(hex.slice(i, i + 2), 16) * k))).toString(16).padStart(2, "0")).join(""));
  function poly(pts, fill, stroke, w = 1) { g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = w; g.stroke(); } }
  function lines(list, c, w) { g.beginPath(); for (const [a, b] of list) { g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); } g.strokeStyle = c; g.lineWidth = w; g.stroke(); }
  const line = (a, b, c, w) => lines([[a, b]], c, w);
  const flat = (x0, y0, x1, y1, z, fill, stroke, w) => poly([P(x0, y0, z), P(x1, y0, z), P(x1, y1, z), P(x0, y1, z)], fill, stroke, w);
  const px = (v) => Math.max(0.6, v * cam.zoom);   // a width that grows with the zoom
  function box(x0, y0, x1, y1, z0, z1, col, edge) {   // only the faces the camera sees; edge: the light on the upper edges
    const f = [[0, r.c, x0, y1, x1, y1], [0, -r.c, x0, y0, x1, y0], [1, r.s, x1, y0, x1, y1], [1, -r.s, x0, y0, x0, y1]], up = [];
    for (const [nx, v, a, b, c, d] of f) if (v > 0.001) { const p = P(a, b, z1), q = P(c, d, z1); poly([P(a, b, z0), P(c, d, z0), q, p], shade(col, nx ? 0.56 : 0.74)); up.push([p, q]); }
    flat(x0, y0, x1, y1, z1, col); if (edge) lines(up, edge, 1);
  }
  function cyl(x, y, q, z0, z1, col) {
    const a = P(x, y, z0), b = P(x, y, z1), k = q * cam.zoom; g.fillStyle = shade(col, 0.66); g.beginPath(); g.ellipse(a[0], a[1], k, k * r.sp, 0, 0, Math.PI); g.lineTo(b[0] - k, b[1]); g.lineTo(b[0] + k, b[1]); g.fill();
    g.fillStyle = col; g.beginPath(); g.ellipse(b[0], b[1], k, k * r.sp, 0, 0, 7); g.fill();
  }
  const dot = (p, q, c) => { g.beginPath(); g.arc(p[0], p[1], Math.max(0.6, q * cam.zoom), 0, 7); g.fillStyle = c; g.fill(); };
  function halo(p, q, rgb, a) { q *= cam.zoom; const d = g.createRadialGradient(p[0], p[1], 0, p[0], p[1], q); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = d; g.fillRect(p[0] - q, p[1] - q, 2 * q, 2 * q); }
  function glow(x, yy, q, rgb, a, z = 0, squash = 1) {   // a round patch of light or shade that lies on the floor
    const p = P(x, yy, z), k = cam.zoom, dpr = fine; g.save();
    g.setTransform(dpr * r.c * k, dpr * r.s * r.sp * k, dpr * -r.s * k * squash, dpr * r.c * r.sp * k * squash, dpr * p[0], dpr * p[1]);
    const d = g.createRadialGradient(0, 0, 0, 0, 0, q); d.addColorStop(0, `rgba(${rgb},${a})`); d.addColorStop(0.45, `rgba(${rgb},${a * 0.5})`); d.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = d; g.beginPath(); g.arc(0, 0, q, 0, 7); g.fill(); g.restore();
  }
  function shadow(x0, y0, x1, y1, a, n = 4, s = 3) { g.fillStyle = `rgba(12,16,20,${a / n})`; for (let i = 0; i < n; i++) { const e = i * s; g.beginPath(); [P(x0 - e, y0 - e), P(x1 + e, y0 - e), P(x1 + e, y1 + e), P(x0 - e, y1 + e)].forEach((p, k) => k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.fill(); } }
  const ease = (k) => { k = Math.max(0, Math.min(1, k)); return k * k * (3 - 2 * k); };
  const ICE = "140,207,227", AMB = "240,182,92", DAY = "222,232,242";
  const clear = (p, near, far, list = hits) => { let d = 1e9; for (const h of list) d = Math.min(d, Math.hypot(h.p[0] - p[0], h.p[1] - p[1])); return ease((d / cam.zoom - near) / (far - near)); };   // 0: right over a crate, 1: well away

  // ---------- the hall: everything that stands still, painted once for each camera position ----------
  const LAMP = 176, lamps = () => plats.flatMap((p) => [110, 420, 730, 1040].flatMap((x) => (p.y1 - p.y0 > 240 ? [0.25, 0.75] : [0.5]).map((k) => ({ x, y: p.y0 + (p.y1 - p.y0) * k }))));
  function wall(ax, ay, bx, by, long) {
    const len = Math.hypot(bx - ax, by - ay), at = (d, z) => P(ax + (bx - ax) * d / len, ay + (by - ay) * d / len, z), face = (a, b, z0, z1, f, s) => poly([at(a, z0), at(b, z0), at(b, z1), at(a, z1)], f, s);
    const m = at(len / 2, 0), t = at(len / 2, WALL), f = g.createLinearGradient(0, t[1], 0, Math.max(m[1], t[1] + 1)); f.addColorStop(0, "#28303A"); f.addColorStop(1, "#3D4853"); face(0, len, 0, WALL, long ? f : "#2C353E");
    const n = Math.max(2, Math.round(len / 210)), w = len / n, joints = []; for (let d = 0; d < len; d += w / 5) joints.push([at(d, 9), at(d, 82)]); lines(joints, "rgba(18,23,28,.45)", 1);
    face(0, len, 0, 9, "#262D35"); line(at(0, 9), at(len, 9), "#55626E", 1);
    for (let i = 0; i < n; i++) { face(i * w + 12, (i + 1) * w - 12, 86, 102, long ? "#5A6B7A" : "#485764"); line(at(i * w + 12, 86), at((i + 1) * w - 12, 86), "#8696A4", 1); lines([1, 2, 3].map((k) => [at(i * w + 12 + k * (w - 24) / 4, 86), at(i * w + 12 + k * (w - 24) / 4, 102)]), "#343E48", 1); }
    for (let i = 0; i <= n; i++) { const d = Math.max(4, Math.min(len - 4, i * w)); face(d - 4, d + 4, 0, WALL, "#4B5763"); line(at(d - 4, 0), at(d - 4, WALL), "#74828F", 1); }
    face(0, len, WALL, WALL + 4, "#5C6975"); line(at(0, WALL + 4), at(len, WALL + 4), "#93A1AE", 1);
    return { at, len, n, w, face };
  }
  const far = () => { const o = room(); return { fy: r.c >= 0 ? o.y0 : o.y1, fx: r.s >= 0 ? o.x0 : o.x1, iy: r.c >= 0 ? 1 : -1 }; };
  const RA = -88, RB = () => depth + 44;   // the two floor rails of the crane
  function hall() {
    const o = room(), { fy, fx, iy } = far(), c = [[o.x0, o.y0], [o.x1, o.y0], [o.x1, o.y1], [o.x0, o.y1]].map(([a, b]) => P(a, b)), ys = c.map((p) => p[1]);
    box(o.x0, o.y0, o.x1, o.y1, -10, 0, "#39424B");
    const f = g.createLinearGradient(0, Math.min(...ys), 0, Math.max(...ys)); f.addColorStop(0, "#2C343D"); f.addColorStop(1, "#222930"); poly(c, f);
    g.save(); g.beginPath(); c.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.clip();   // from here on the paint stays on the floor
    const joint = []; for (let x = o.x0 + 127; x < o.x1; x += 127) joint.push([P(x, o.y0), P(x, o.y1)]); for (let y = o.y0 + 127; y < o.y1; y += 127) joint.push([P(o.x0, y), P(o.x1, y)]); lines(joint, "rgba(24,30,36,.5)", 1);
    { g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 0.9; g.drawImage(air, 0, 0, cv.width, cv.height); g.restore(); }   // the pools of light
    // the polish: the lamps and the walls mirrored in the concrete
    if (cam.pitch < 75) for (const l of lamps()) { const p = P(l.x, l.y, -LAMP); g.save(); g.translate(p[0], p[1]); g.scale(1, 1.9); g.translate(-p[0], -p[1]); halo(p, 20, DAY, 0.2); g.restore(); }
    for (const [ax, ay, bx, by] of [[o.x0, fy, o.x1, fy], [fx, o.y0, fx, o.y1]]) { const a = P(ax, ay), b = P(bx, by), a2 = P(ax, ay, -WALL), b2 = P(bx, by, -WALL), nx = a[1] - b[1], ny = b[0] - a[0], q = Math.hypot(nx, ny) || 1, s = ny >= 0 ? 1 : -1, h = 46 * cam.zoom; const d = g.createLinearGradient(a[0], a[1], a[0] + s * nx / q * h, a[1] + s * ny / q * h); d.addColorStop(0, "rgba(14,18,22,.5)"); d.addColorStop(1, "rgba(14,18,22,0)"); poly([a, b, b2, a2], d); }
    for (const p of plats) {   // the zone of a lab type: a sealed floor with a painted edge
      flat(X0, p.y0, X1, p.y1, 0, "rgba(120,138,156,.10)"); flat(X0, p.y0, X1, p.y1, 0, null, "rgba(214,222,230,.62)", px(1.7));
      const n = p.stages.length, e = []; for (let i = 0; i <= n; i++) for (const [y, d] of [[p.y0, 9], [p.y1, -9]]) e.push([P(i * L / n, y), P(i * L / n, y + d)]); lines(e, "rgba(214,222,230,.5)", px(1.3));
    }
    for (const p of plats.slice(1)) { const y = p.y0 - 33, d = []; for (let x = 0; x < 1110; x += 26) d.push([P(x, y), P(x + 13, y)]); lines(d, "rgba(214,222,230,.3)", px(1.2)); }   // the way of the carts
    for (const y of [RA, RB()]) { flat(o.x0 + 8, y - 4, o.x1 - 8, y + 4, 0, "#272F37"); line(P(o.x0 + 8, y), P(o.x1 - 8, y), "#93A1AE", px(1.6)); }
    for (const w of rows) { shadow(-6, w.y - 20, L + 6, w.y + 22, 0.42, 4, 4); if (w.done.length) lines([[L + 22, -30, 1, 1], [L + 102, -30, -1, 1], [L + 22, 30, 1, -1], [L + 102, 30, -1, -1]].flatMap(([x, y, a, b]) => [[P(x, w.y + y), P(x + 12 * a, w.y + y)], [P(x, w.y + y), P(x, w.y + y + 12 * b)]]), "rgba(214,222,230,.6)", px(1.5)); }
    g.restore();
    const two = wall(fx, o.y0, fx, o.y1, false), one = wall(o.x0, fy, o.x1, fy, true);
    // a roller door in the short wall
    const dm = (Math.round(two.n / 2) - 0.5) * two.w; two.face(dm - 46, dm + 46, 0, 78, "#4A5661", "#7D8B98"); const sl = []; for (let z = 8; z < 78; z += 8) sl.push([two.at(dm - 46, z), two.at(dm + 46, z)]); lines(sl, "#38424C", 1);
    // switch cabinets and the air duct along the long wall
    for (const i of [1, 4]) for (let k = 0; k < 3; k++) { const x = o.x0 + (i + 0.27) * one.w + k * 27, y = [fy + iy * 2, fy + iy * 13]; shadow(x, Math.min(...y), x + 26, Math.max(...y), 0.3, 3, 3); box(x, Math.min(...y), x + 26, Math.max(...y), 0, 46, "#66747F", "#9AA8B4"); const s = fy + iy * 13; line(P(x + 21, s, 20), P(x + 21, s, 28), "#2A323A", px(1.4)); lines([34, 37, 40].map((z) => [P(x + 5, s, z), P(x + 15, s, z)]), "#3A444E", 1); }
  }
  function fans() {
    const o = room(), { fy, iy } = far(), n = Math.max(2, Math.round((o.x1 - o.x0) / 210)), w = (o.x1 - o.x0) / n;
    for (const i of [0, 2, 3, 5]) { const x = o.x0 + (i + 0.5) * w, y = fy + iy, z = 58, pt = (a, l) => P(x + Math.sin(a) * l, y, z + Math.cos(a) * l), ring = (l) => Array.from({ length: 20 }, (_, k) => pt(k * Math.PI / 10, l)); poly(ring(18), "#4B5763", "#7D8B98"); poly(ring(15), "#1D242B"); for (let k = 0; k < 5; k++) { const a = T * 0.9 + i + k * Math.PI * 0.4; poly([pt(a, 2), pt(a - 0.2, 14), pt(a + 0.42, 14)], "#46525D"); } poly(ring(3.4), "#7D8B98"); }
  }
  let bg, air, bgKey = "";
  function backdrop() {   // the hall comes from memory as long as the camera and the labs stay the same
    const dpr = devicePixelRatio || 1, k = [cam.yaw, cam.pitch, cam.zoom, cam.px, cam.py, W, H, dpr, version].join();
    if (k !== bgKey) { bgKey = k; const paint = (c, f, q) => { c ??= document.createElement("canvas"); const w = Math.ceil(cv.width * q), h = Math.ceil(cv.height * q); if (c.width !== w || c.height !== h) { c.width = w; c.height = h; } g = c.getContext("2d"); fine = dpr * q; g.setTransform(fine, 0, 0, fine, 0, 0); g.clearRect(0, 0, W, H); f(); g = main; fine = dpr; return c; };
      air = paint(air, () => { const o = room(); g.beginPath(); [[o.x0, o.y0], [o.x1, o.y0], [o.x1, o.y1], [o.x0, o.y1]].forEach(([a, b], i) => g[i ? "lineTo" : "moveTo"](...P(a, b))); g.save(); g.clip(); for (const l of lamps()) { glow(l.x, l.y, 190, DAY, 0.4, 8); glow(l.x, l.y, 85, DAY, 0.16, 8); } g.restore(); }, 0.2); bg = paint(bg, hall, 1); }
    g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(bg, 0, 0); g.restore(); fine = dpr;
  }

  // ---------- machines ----------
  function limb(p, q, a, b, col) {   // one link of an arm: a casting, thicker at one end
    a = Math.max(0.9, a * cam.zoom); b = Math.max(0.8, b * cam.zoom); const dx = q[0] - p[0], dy = q[1] - p[1], d = Math.hypot(dx, dy) || 1, nx = -dy / d, ny = dx / d, t = Math.atan2(ny, nx);
    const path = (e) => { g.beginPath(); g.arc(p[0], p[1], a + e, t, t + Math.PI); g.arc(q[0], q[1], b + e, t + Math.PI, t + 2 * Math.PI); g.closePath(); }; path(0.9); g.fillStyle = "#1F262D"; g.fill(); path(0); g.fillStyle = col; g.fill();
    const s = ny > 0 ? -1 : 1; line([p[0] + s * nx * a * 0.45, p[1] + s * ny * a * 0.45], [q[0] + s * nx * b * 0.45, q[1] + s * ny * b * 0.45], shade(col, 1.24), Math.max(0.7, b * 0.5));
  }
  const L1 = 34, L2 = 32, SH = 25;
  function arm(x, y, job, to, ty, n) {   // six axes: turntable, shoulder, elbow, forearm, wrist, tool. The tool goes to a point, the joints follow.
    let tx = to, tz = BZ + CH + 12, hit = 0;
    if (job === "run" || job === "feed") {   // from point to point over the crate, with a short stop at each one
      const S = [[-8, -6], [8, 5], [-8, 5], [8, -6]], c = J / 1.5 + n * 0.5, i = Math.floor(c), k = ease((c - i) / 0.55), a = S[(i + n) % 4], b = S[(i + n + 1) % 4], base = job === "run" ? BZ + CH : BZ;
      tx += a[0] + (b[0] - a[0]) * k; ty += a[1] + (b[1] - a[1]) * k; tz = base + 2 + 11 * Math.sin(k * Math.PI); hit = c - i > 0.55 ? Math.sin((c - i - 0.55) / 0.45 * Math.PI) : 0;
    } else if (job === "you") { tx = x + (to - x) * 0.55; ty = y + (ty - y) * 0.45; tz = BZ + CH + 14; } else { tx = x + 24; ty = y; tz = 30; }
    const wz = tz + 10, a = Math.atan2(ty - y, tx - x), d = Math.hypot(tx - x, ty - y), D = Math.max(12, Math.min(L1 + L2 - 1, Math.hypot(d, wz - SH))), e = Math.atan2(wz - SH, d), up = e + Math.acos((L1 * L1 + D * D - L2 * L2) / (2 * L1 * D));
    const ca = Math.cos(a), sa = Math.sin(a), o = 3.4, on = (h, z, s = 0) => P(x + ca * h - sa * s, y + sa * h + ca * s, z), eh = L1 * Math.cos(up), ez = SH + L1 * Math.sin(up), wh = D * Math.cos(e), wzz = SH + D * Math.sin(e), bk = 7 / L2;
    const C = job === "park" ? "#7F8C98" : "#A3B0BB", K = "#333D46", led = job === "you" ? "#F0B65C" : job === "park" ? "#4A5561" : "#8CCFE3";
    shadow(x - 8, y - 8, x + 8, y + 8, 0.4, 3, 2.5); box(x - 9, y - 9, x + 9, y + 9, 0, 3, "#4B5763", "#7D8B98"); box(x - 6.5, y - 6.5, x + 6.5, y + 6.5, 3, 13, "#5F6D79", "#8A98A5"); cyl(x, y, 7, 13, 17, K); cyl(x, y, 6.4, 17, 21, C);
    const side = (ca * r.c - sa * r.s) >= 0 ? 1 : -1, s0 = on(0, SH, side * o), e0 = on(eh, ez, side * o), e1 = on(eh, ez), w1 = on(wh, wzz), tail = on(eh - (wh - eh) * bk, ez - (wzz - ez) * bk);
    limb(on(0, 19), on(0, SH), 5.6, 5, C); limb(s0, e0, 4.6, 3.5, C); dot(s0, 3, K); dot(s0, 1.5, "#8A98A5");
    limb(tail, e1, 3.6, 4, K); limb(e1, w1, 3.7, 2.3, C); dot(e0, 2.9, K); dot(e0, 1.4, "#8A98A5");
    const f = on(wh, wzz - 5), t = on(wh, wzz - 10); limb(w1, f, 2.4, 2, K); line(f, t, "#C3CBD3", px(1.7)); dot(on(eh * 0.5, SH + (ez - SH) * 0.5, side * o), 1.2, led); if (job !== "park") dot(f, 1.3, led);
    if (hit > 0) { halo(t, 13, "190,234,246", 0.75 * hit); dot(t, 1.4, "#E6F8FC"); }
  }
  function stack(x, y, on) {   // the signal light at the end of a belt, low enough not to cover the finished crates behind it
    line(P(x, y, 0), P(x, y, 22), "#7D8B98", px(1.8)); const S = [["run", "#8CCFE3", ICE], ["you", "#F0B65C", AMB]];
    S.forEach(([k, , rgb], i) => on[k] && halo(P(x, y, 25 + i * 6), 17, rgb, 0.4)); S.forEach(([k, c], i) => cyl(x, y, 2.9, 22 + i * 6, 27.4 + i * 6, on[k] ? c : "#46525D")); cyl(x, y, 2.9, 34, 35.5, "#2A323A");
  }
  function gate(x, w, sign, on, ask) {   // a scanner tunnel over the belt; the wider one with two rings is the place where the owner signs
    if (on || ask || sign) tall.push({ p: P(x, w.y, 40) }); const a = w.y - BW / 2 - 6, b = w.y + BW / 2 + 6, h = sign ? 11 : 4, top = sign ? 58 : 55, C = sign ? "#7D8B98" : "#667480", E = sign ? "#B4C0CA" : "#8E9CA8", [f0, f1, n0, n1] = r.c >= 0 ? [a, a + 3, b - 3, b] : [b - 3, b, a, a + 3], lamp = on ? "#8CCFE3" : ask ? "#F0B65C" : "#46525D";
    box(x - h, f0, x + h, f1, 0, 52, C); g.globalAlpha = 0.5; flat(x - h, a + 4, x + h, b - 4, BZ + 0.5, "#141A1F"); g.globalAlpha = 1;
    if (on) { const y = w.y + Math.sin(J * 2.2 + x) * 17; g.globalAlpha = 0.2; poly([P(x, a + 4, BZ), P(x, b - 4, BZ), P(x, b - 4, 50), P(x, a + 4, 50)], "#8CCFE3"); g.globalAlpha = 0.95; line(P(x, y, BZ), P(x, y, 50), "#C9EEF8", px(1.2)); line(P(x, a + 4, BZ + 0.6), P(x, b - 4, BZ + 0.6), "#C9EEF8", px(1.4)); g.globalAlpha = 1; }
    box(x - h, n0, x + h, n1, 0, 52, C, E); box(x - h, a, x + h, b, 51, top, C, E); if (sign) flat(x - h + 2.5, a + 3, x + h - 2.5, b - 3, top, "#56636E");
    const s = r.c >= 0 ? b : a; for (const d of sign ? [-4, 4] : [0]) { line(P(x + d, s, 12), P(x + d, s, 47), lamp, px(1.5)); line(P(x + d, a + 6, top), P(x + d, b - 6, top), lamp, px(1.5)); } if (on || ask) halo(P(x, w.y, 58), 24, on ? ICE : AMB, 0.3);
  }
  function belt(w) {
    const a = w.y - BW / 2, b = w.y + BW / 2, sw = L / w.stages.length, z = BZ, back = r.c >= 0 ? -1 : 1, near = back < 0 ? b : a, runs = w.at.filter((t) => t.it.state === "run").map((t) => t.x); if (w.busy) runs.push(30);
    const live = (x) => runs.some((q) => Math.abs(x - q) < 90), any = (s) => w.items.some((i) => i.state === s);
    stack(L + 18, w.y + back * 17, { run: runs.length > 0, you: any("you") });
    w.arms.forEach((m, i) => arm(m.x, w.y + back * 31, m.job, m.to, w.y, i));
    // the frame: feet, two side profiles, the running surface between them
    for (const y of [w.y + back * 17, w.y - back * 17]) { const p = []; for (let x = 22; x < L; x += 119.5) p.push([P(x, y, 0), P(x, y, 14)]); lines(p, y === w.y + back * 17 ? "#3A444E" : "#7D8B98", px(3.2)); }
    { const p = []; for (let x = 22; x < L; x += 119.5) p.push([P(x, a + 4, 5), P(x, b - 4, 5)]); lines(p, "#56636E", px(1.6)); }
    box(-8, a, L + 8, b, 13, z, "#8593A0"); flat(-4, a + 3.5, L + 4, b - 3.5, z, "#2C353D");
    line(P(-8, near, 17.5), P(L + 8, near, 17.5), "#46525D", px(1.4)); line(P(-8, near, z), P(L + 8, near, z), "#C6D0D9", 1);
    for (const q of runs) { const u = Math.max(-4, q - 90), v = Math.min(L + 4, q + 90); flat(u, a + 3.5, v, b - 3.5, z, "#41636F"); line(P(u, near, 17.5), P(v, near, 17.5), "#8CCFE3", px(1.6)); }
    const xx = (x) => (live(x) ? x + (tick % 20) - 10 : x), p = [], q = [];
    for (let x = 10; x < L; x += w.kind === "r" ? 10 : 20) {
      const u = xx(x); if (w.kind === "r") { p.push([P(u, a + 4, z), P(u, b - 4, z)]); q.push([P(u + 3, a + 4, z), P(u + 3, b - 4, z)]); }
      else if (w.kind === "e") for (const d of [-11, 0, 11]) p.push([P(u - 2.5, w.y + d, z), P(u + 2.5, w.y + d, z)]);
      else p.push([P(u, x % 40 ? a + 4 : w.y, z), P(u, x % 40 ? w.y : b - 4, z)]);
    }
    if (w.kind === "r") { lines(p, "rgba(150,166,180,.42)", px(3.4)); lines(q, "rgba(14,18,22,.55)", px(1.6)); } else if (w.kind === "e") lines(p, "#66747F", px(4)); else { p.push([P(0, w.y, z), P(L, w.y, z)]); lines(p, "#5D6A76", px(1.3)); }
    // gates and crates, far to near
    const things = w.at.map((t) => ({ x: t.x, it: t.it })); w.stages.forEach((s, i) => { if (s.mark) things.push({ x: (i + 1) * sw - 3, sign: s.mark === "sign", ask: w.items.some((t) => t.state === "you" && t.stage === i), gate: 1 }); });
    things.sort((m, n) => (m.x - n.x) * (r.s >= 0 ? 1 : -1)).forEach((t) => t.gate ? gate(t.x, w, t.sign, live(t.x), t.ask) : crate(t.x, w.y, 15, z, CH, t.it, w));
    const pal = w.done.map((it, k) => ({ it, x: L + 45 + (k % 2) * 34, y: w.y + (k > 1 ? 1 : -1) * (w.done.length > 2 ? 14 : 0) }));
    if (pal.length) { const n = pal.length > 1 ? 97 : 62; shadow(L + 27, w.y - 27, L + n, w.y + 27, 0.35, 3, 3); for (const y of [-24, -2, 20]) box(L + 28, w.y + y, L + n, w.y + y + 5, 0, 4, "#46525D"); box(L + 27, w.y - 27, L + n, w.y + 27, 4, 6, "#66747F", "#93A1AE"); }
    pal.sort((m, n) => (m.x - n.x) * r.s + (m.y - n.y) * r.c).forEach((m) => crate(m.x, m.y, 12, 6, 20, { ...m.it, quiet: pal.length > 1 }, w));
    if (pal.length > 1) tags.push({ p: P(L + 61, w.y, 30), it: { id: w.reports + " finished", state: "done" }, rank: 3 });
  }
  let tags = [], tall = [];   // tall: gates that no lamp should cover
  function crate(x, yy, h, z, up, it, w) {
    const c = COL[it.state], lit = { run: ICE, you: AMB }[it.state], E = it.state === "stop" ? "#8A96A1" : shade(c, 1.2), D = shade(c, it.state === "stop" ? 0.75 : 0.8), top = z + up;
    g.globalAlpha = 0.4; flat(x - h - 2, yy - h - 2, x + h + 4, yy + h + 4, z, "#0F1418"); g.globalAlpha = 1; if (lit) halo(P(x, yy, z + up / 2), 46, lit, 0.3);
    box(x - h, yy - h, x + h, yy + h, z, top, c, E);
    // lid seam, inset panel and the light on the edge between the two faces
    const sy = r.c >= 0 ? yy + h : yy - h, sx = r.s >= 0 ? x + h : x - h; g.globalAlpha = 0.5; lines([[P(x - h, sy, top - 5), P(x + h, sy, top - 5)], ...(Math.abs(r.s) > 0.02 ? [[P(sx, yy - h, top - 5), P(sx, yy + h, top - 5)]] : [])], shade(c, 0.4), 1); g.globalAlpha = 1;
    flat(x - h + 4, yy - h + 4, x + h - 4, yy + h - 4, top, null, D, 1.2); line(P(x - h + 4, yy, top), P(x + h - 4, yy, top), D, 1.2); if (Math.abs(r.s) > 0.02) line(P(sx, sy, z), P(sx, sy, top), E, 1);
    hits.push({ p: P(x, yy, z + up / 2), rad: h * 1.5 * cam.zoom, it, w }); if (!it.quiet) tags.push({ p: P(x, yy, top), it, rank: { you: 0, run: 1, pause: 2, done: 3, stop: 4 }[it.state] });
  }
  function cart(y, k) {   // a flat driverless carrier on its marked way while something runs, else it is parked
    const path = moving ? (J * 0.05 + k * 0.45) % 2 : 0, u = path > 1 ? 2 - path : path, x = 20 + ease(u) * (L + 50);
    shadow(x - 20, y - 11, x + 20, y + 11, 0.45, 4, 2.5); box(x - 20, y - 11, x + 20, y + 11, 2, 9, "#6E7C88", "#B4C0CA"); flat(x - 16, y - 8, x + 16, y + 8, 9, "#3A444E");
    const s = r.c >= 0 ? y + 11 : y - 11, c = moving ? "#8CCFE3" : "#46525D"; line(P(x - 18, s, 4), P(x + 18, s, 4), c, px(1.4)); cyl(x + 11, y, 3, 9, 11.5, "#8A98A5"); if (moving) glow(x, y, 34, ICE, 0.16);
  }
  // the crane: two legs on floor rails, a lattice bridge high over all belts, the load in the free aisle behind them
  function crane() {
    const c = (J % 64) / 64, go = c < 0.5 ? ease((c - 0.05) / 0.4) : 1 - ease((c - 0.55) / 0.4), low = Math.min(ease((c < 0.5 ? c : c - 0.5) / 0.05), ease((0.5 - (c < 0.5 ? c : c - 0.5)) / 0.05));
    return { x: 1120 - 1010 * go, z: 42 * low, y: -45 };
  }
  const CZ = 116;
  function leg(k, y) {
    for (const s of [-1, 1]) { const p = [P(k.x + s * 24, y, 7), P(k.x + s * 9, y, CZ)]; lines([p], "#1F262D", px(6.4)); lines([p], "#8593A0", px(4.8)); lines([p], "#B4C0CA", px(1.2)); }
    line(P(k.x - 18, y, 48), P(k.x + 18, y, 48), "#7D8B98", px(2.6)); box(k.x - 32, y - 5, k.x + 32, y + 5, 2, 10, "#73818D", "#B4C0CA"); dot(P(k.x + 28, r.c >= 0 ? y + 5 : y - 5, 6), 1.5, moving ? "#8CCFE3" : "#46525D");
  }
  function load(k) {
    glow(k.x, k.y, 70, DAY, 0.16); glow(k.x, k.y, 58, "10,14,18", 0.75 - k.z * 0.006, 0, 0.62);
    const z = k.z, t = z + 32, s = r.c >= 0 ? k.y + 19 : k.y - 19, u = r.s >= 0 ? k.x + 40 : k.x - 40, e = []; box(k.x - 40, k.y - 19, k.x + 40, k.y + 19, z, t, "#7A8894", "#D3DAE0");
    for (let x = -34; x < 38; x += 6.8) e.push([P(k.x + x, s, z + 3.5), P(k.x + x, s, t - 3.5)]); if (Math.abs(r.s) > 0.02) for (let y = -13; y < 16; y += 6.5) e.push([P(u, k.y + y, z + 3.5), P(u, k.y + y, t - 3.5)]); lines(e, "#3A444E", px(1.5));
    for (const d of [-26, 26]) flat(k.x + d - 3, k.y - 19, k.x + d + 3, k.y + 19, t, "#5F6D79");
    box(k.x - 30, k.y - 3, k.x + 30, k.y + 3, t + 4, t + 8, "#8593A0", "#D3DAE0"); lines([-26, 26].map((d) => [P(k.x + d, k.y, t), P(k.x + d, k.y, t + 5)]), "#A3B0BB", px(2)); lines([-26, 26].map((d) => [P(k.x + d, k.y, t + 8), P(k.x + d * 0.3, k.y, CZ + 13)]), "#C3CBD3", px(1));
  }
  function bridge(k) {
    const y0 = RA - 6, y1 = RB() + 6, n = Math.round((y1 - y0) / 26), w = (y1 - y0) / n;
    const near = Array.from({ length: n }, (_, i) => 0.16 + 0.74 * clear(P(k.x, y0 + (i + 0.5) * w, CZ + 6), 20, 52));   // see-through where it passes over a crate
    for (const x of r.s >= 0 ? [k.x - 9, k.x + 9] : [k.x + 9, k.x - 9]) for (let i = 0; i < n; i++) { const u = y0 + i * w, v = u + w; g.globalAlpha = near[i]; line(P(x, u, i % 2 ? CZ : CZ + 13), P(x, v, i % 2 ? CZ + 13 : CZ), "#74828F", px(1.1)); line(P(x, u, CZ), P(x, v, CZ), "#8593A0", px(2.4)); line(P(x, u, CZ + 13), P(x, v, CZ + 13), "#C6D0D9", px(1.8)); }
    g.globalAlpha = 1;
    box(k.x - 13, k.y - 13, k.x + 13, k.y + 13, CZ + 13, CZ + 22, "#66747F", "#B4C0CA");
  }
  function highbays(hook) {   // the lamps under the roof; one that would cover a crate or the load of the crane fades away
    if (cam.pitch > 70) return;
    for (const l of lamps()) { const c = P(l.x, l.y, LAMP), a = clear(c, 22, 60) * clear(c, 26, 60, tall) * ease((Math.hypot(c[0] - hook[0], c[1] - hook[1]) / cam.zoom - 40) / 50); if (a < 0.03) continue; g.globalAlpha = a; const d = P(l.x, l.y, LAMP + 46), f = g.createLinearGradient(0, d[1], 0, c[1]); f.addColorStop(0, "rgba(125,139,152,0)"); f.addColorStop(1, "rgba(125,139,152,.8)"); line(d, c, f, 1);
      halo(c, 40, DAY, 0.3); cyl(l.x, l.y, 9, LAMP, LAMP + 5, "#56636E"); const k = cam.zoom; g.fillStyle = "#F2F7FB"; g.beginPath(); g.ellipse(c[0], c[1] + k, 8 * k, Math.max(1, 8 * k * r.sp * 0.6), 0, 0, 7); g.fill(); } g.globalAlpha = 1;
  }

  // ---------- labels, camera and controls ----------
  function text(s, x, yy, { col = "#D3DAE0", size = 13, bold = false, align = "left" } = {}) { g.font = `${bold ? 600 : 400} ${size}px system-ui, sans-serif`; g.textAlign = align; g.textBaseline = "middle"; g.lineWidth = 4; g.strokeStyle = "rgba(28,30,34,.85)"; g.lineJoin = "round"; g.strokeText(s, x, yy); g.fillStyle = col; g.fillText(s, x, yy); }
  function draw() {
    r = R(); const dpr = devicePixelRatio || 1; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); hits = []; tags = []; tall = [];
    const order = (a, b) => (a - b) * (r.c >= 0 ? 1 : -1);
    backdrop(); fans(); const k = crane(), front = r.c < 0, gaps = plats.slice(1).map((p, i) => ({ y: p.y0 - 33, cart: i }));
    if (front) leg(k, RB()); else { leg(k, RA); load(k); }
    for (const w of [...rows, ...gaps].sort((a, b) => order(a.y, b.y))) "cart" in w ? cart(w.y, w.cart) : belt(w);
    if (front) load(k);
    const ny = front ? RA : RB(); g.globalAlpha = 0.2 + 0.8 * Math.min(...[10, 40, 75, 105].map((z) => clear(P(k.x, ny, z), 24, 60))); leg(k, ny); g.globalAlpha = 1; bridge(k);
    highbays(P(k.x, k.y, k.z + 20));
    // labels always face the viewer; a label that would cover another one is left out
    const used = [], free = (x, yy, w, h) => { const b = [x, yy, x + w, yy + h]; if (used.some((u) => b[0] < u[2] + 3 && b[2] > u[0] - 3 && b[1] < u[3] + 2 && b[3] > u[1] - 2)) return false; used.push(b); return true; };
    for (const t of tags.sort((a, b) => a.rank - b.rank)) {
      const s = t.it.id + (t.it.count ? "  " + t.it.count : "") + (t.it.state === "you" ? "  !" : ""); g.font = "600 13px system-ui, sans-serif";
      const w = g.measureText(s).width + 14, x = t.p[0] - w / 2, yy = t.p[1] - 30 - (t.it.state === "run" ? Math.min(40, 22 * cam.zoom) : 0); if (!free(x, yy, w, 21)) continue;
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
  function animate() {   // thirty frames a second while something runs, fifteen for the fans alone, none when nobody looks
    if (still || ticking) return; ticking = true; t0 = performance.now();
    (function f(t) { const dt = t - t0; if (dt > (moving ? 33 : 66)) { t0 = t; if (seen && !root.hidden && !document.hidden) { const d = Math.min(dt, 100); T += d / 1000; if (moving) { tick += d * 0.0125; J += d / 1000; } draw(); } } requestAnimationFrame(f); })(t0);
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
