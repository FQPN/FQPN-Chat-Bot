"""1.22.2: the Arena's redrawn characters (soldiers, bears, cats, rubber ducks, skeletons, paper bags, rabbits, polar bears) and the blood that builds
up with every knockout. JavaScript for the overlay page: core/overlays.py puts it in at its /*NLOOK*/ mark. The rules stay in
core/arena.py and the fighting in core/overlays.py; if this drawing ever fails, the overlay goes back to the older one by itself."""

JS = r"""
var NLC=(function(){
/* Arena characters, redrawn. Every character is a list of shapes in its own space (feet at y=0, facing right),
   posed from a few numbers, then lit the same way: shadow low-left, light top-right, a thin rim in the viewer's colour. */
const OUT = '#0a0a0f';
const D2R = Math.PI / 180;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const mixm = new Map();
const mixc = (a, b, k) => { const id = a + b + k; let v = mixm.get(id); if (!v) { if (mixm.size > 4000) mixm.clear(); v = mixr(a, b, k); mixm.set(id, v) } return v };
const mixr = (a, b, k) => { const f = h => [1, 3, 5].map(i => parseInt(h.substr(i, 2), 16)), x = f(a), y = f(b); return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * k).toString(16).padStart(2, '0')).join('') };
const dk = (c, k) => mixc(c, '#08080f', k), lt = (c, k) => mixc(c, '#ffffff', k);
const ell = (x, y, rx, ry = rx) => `M${x - rx} ${y}A${rx} ${ry} 0 1 1 ${x + rx} ${y}A${rx} ${ry} 0 1 1 ${x - rx} ${y}Z`;
const box = (x, y, w, h, r = 2) => `M${x + r} ${y}h${w - 2 * r}q${r} 0 ${r} ${r}v${h - 2 * r}q0 ${r} ${-r} ${r}h${-(w - 2 * r)}q${-r} 0 ${-r} ${-r}v${-(h - 2 * r)}q0 ${-r} ${r} ${-r}Z`;
const cache = new Map();
const P2 = d => { if (typeof d !== 'string') return d; let p = cache.get(d); if (!p) { if (cache.size > 3000) cache.clear(); p = new Path2D(d); cache.set(d, p) } return p };
const ease = t => t < .5 ? 2 * t * t : 1 - 2 * (1 - t) * (1 - t);
const kf = (t, ks) => { if (t <= ks[0][0]) return ks[0][1]; for (let i = 1; i < ks.length; i++) if (t <= ks[i][0]) { const [a, u] = ks[i - 1], [b, v] = ks[i]; return u + (v - u) * ease((t - a) / (b - a)) } return ks[ks.length - 1][1] };

/* a bent limb with a real profile (full at the top, narrow at the joint, full again), that knows where it starts, its creases and its fur */
function limb(ax, ay, bx, by, bend, w0, w1, wm, kind) {
  const mx = (ax + bx) / 2, my = (ay + by) / 2, L = Math.hypot(bx - ax, by - ay) || 1, nx = -(by - ay) / L, ny = (bx - ax) / L;
  const cx = mx + nx * bend * 2, cy = my + ny * bend * 2, l = [], r = [], N = 18, C = [];
  for (let i = 0; i <= N; i++) {
    const t = i / N, u = 1 - t, x = u * u * ax + 2 * u * t * cx + t * t * bx, y = u * u * ay + 2 * u * t * cy + t * t * by;
    const an = Math.atan2(2 * u * (cy - ay) + 2 * t * (by - cy), 2 * u * (cx - ax) + 2 * t * (bx - cx));
    let w = wm ? (t < .5 ? w0 + (wm - w0) * ease(t * 2) : wm + (w1 - wm) * ease(t * 2 - 1)) : w0 + (w1 - w0) * t;
    w *= kind == 'bone' ? .74 + .62 * Math.pow(Math.abs(2 * t - 1), 5) : 1 + .055 * Math.sin(t * Math.PI * 2 - .3) - .05 * Math.exp(-Math.pow((t - .52) * 9, 2));
    w /= 2; C.push([x, y, an, w]); l.push([x - Math.sin(an) * w, y + Math.cos(an) * w]); r.push([x + Math.sin(an) * w, y - Math.cos(an) * w]);
  }
  const p = new Path2D(), a0 = C[0][2], a1 = C[N][2]; p.moveTo(...l[0]); l.forEach(q => p.lineTo(...q)); p.arc(bx, by, C[N][3], a1 + Math.PI / 2, a1 - Math.PI / 2, true);
  r.reverse().forEach(q => p.lineTo(...q)); p.arc(ax, ay, C[0][3], a0 - Math.PI / 2, a0 - 3 * Math.PI / 2, true); p.closePath();
  p.C = C; p.root = [ax, ay, w0]; p.my = (ay + by) / 2; p.dir = [Math.cos(a1), Math.sin(a1)];
  const f = p.fold = new Path2D(), sd = bend >= 0 ? 1 : -1;            /* creases on the inside of the bend */
  for (const [i, k] of [[7, .5], [9, .95], [11, .6]]) { const [x, y, a, w] = C[i], q = sd * w; f.moveTo(x - Math.sin(a) * q, y + Math.cos(a) * q); f.quadraticCurveTo(x - Math.sin(a) * q * .4 + Math.cos(a) * 1.6, y + Math.cos(a) * q * .4 + Math.sin(a) * 1.6, x - Math.sin(a) * q * (1 - 1.5 * k) + Math.cos(a) * .6, y + Math.cos(a) * q * (1 - 1.5 * k) + Math.sin(a) * .6) }
  const h = p.fur = new Path2D(); for (let i = 3; i < N; i++) for (const k of [-.62, -.1, .46]) { const [x, y, a, w] = C[i], o = w * (k + ((i * 37) % 11 - 5) * .045), X = x - Math.sin(a) * o, Y = y + Math.cos(a) * o, b = a + ((i * 13) % 7 - 3) * .1, n = 2.3 + (i * 7) % 3 * .6; h.moveTo(X, Y); h.lineTo(X + Math.cos(b) * n, Y + Math.sin(b) * n) }
  return p;
}
/* short hairs over an area, always the same ones */
const furs = new Map();
function fur(n, x0, y0, x1, y1, len, sd, deg = 105) {
  const k = [n, x0, y0, x1, y1, len, sd, deg].join(); let d = furs.get(k); if (d) return d; d = ''; let q = sd * 7919 + 1; const R = () => (q = (q * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < n; i++) { const x = x0 + R() * (x1 - x0), y = y0 + R() * (y1 - y0), a = (deg + (R() - .5) * 46) * D2R, l = len * (.6 + R() * .7); d += `M${x.toFixed(1)} ${y.toFixed(1)}q${(Math.cos(a) * l * .5 + .5).toFixed(1)} ${(Math.sin(a) * l * .5).toFixed(1)} ${(Math.cos(a) * l).toFixed(1)} ${(Math.sin(a) * l).toFixed(1)}` }
  furs.set(k, d); return d;
}
/* a tube along any curve (tails) */
function tube(f, w0, w1) {
  const l = [], r = [], N = 30; let an = 0; const h = new Path2D();
  for (let i = 0; i <= N; i++) { const t = i / N, p = f(t), q = f(Math.min(1, t + .01)), o = f(Math.max(0, t - .01)); an = Math.atan2(q[1] - o[1], q[0] - o[0]); const w = (w0 + (w1 - w0) * t) / 2 * (1 + .1 * Math.sin(t * 3.1)); l.push([p[0] - Math.sin(an) * w, p[1] + Math.cos(an) * w]); r.push([p[0] + Math.sin(an) * w, p[1] - Math.cos(an) * w]); for (const k of [-.5, .1, .55]) if (i > 3 && i < N) { const X = p[0] - Math.sin(an) * w * k, Y = p[1] + Math.cos(an) * w * k; h.moveTo(X, Y); h.lineTo(X + Math.cos(an + .2) * 2.4, Y + Math.sin(an + .2) * 2.4) } }
  const p = new Path2D(), e = f(1); l.forEach((q, i) => i ? p.lineTo(...q) : p.moveTo(...q)); p.arc(e[0], e[1], w1 / 2, an + Math.PI / 2, an - Math.PI / 2, true); r.reverse().forEach(q => p.lineTo(...q)); p.closePath(); p.fur = h; return p;
}
const mid = (ax, ay, bx, by, bend) => { const L = Math.hypot(bx - ax, by - ay) || 1; return [(ax + bx) / 2 - (by - ay) / L * bend, (ay + by) / 2 + (bx - ax) / L * bend] };
/* a piece of cloth in the wind */
function cloth(x, y, len, deg, w0, w1, amp, t, k = 1) {
  const a = deg * D2R, c = Math.cos(a), s = Math.sin(a), l = [], r = [], N = 12;
  for (let i = 0; i <= N; i++) {
    const u = i / N, o = Math.sin(u * 5 * k - t * 5) * amp * u, w = (w0 + (w1 - w0) * u) / 2 * (1 + .18 * Math.sin(u * 7 - t * 5 + 1)), d = u * len;
    l.push([x + c * d - s * (o - w), y + s * d + c * (o - w)]); r.push([x + c * d - s * (o + w), y + s * d + c * (o + w)]);
  }
  const p = new Path2D(); l.forEach((q, i) => i ? p.lineTo(...q) : p.moveTo(...q));
  const e = l[N], f = r[N]; p.lineTo((e[0] + f[0]) / 2 - c * len * .16, (e[1] + f[1]) / 2 - s * len * .16); r.reverse().forEach(q => p.lineTo(...q)); p.closePath(); return p;
}

/* ---- blood. A stain is [x, y, size, kills before it shows, shape, drip length]; it grows in as the kills go up ---- */
const splats = new Map();
function splat(sd, drip, lo) {
  const id = sd + '/' + drip + (lo ? 'l' : ''); let e = splats.get(id); if (e) return e; let q = sd * 7717 + 13; const R = () => (q = (q * 16807) % 2147483647) / 2147483647; R(); R();
  const p = new Path2D(), n = lo ? 8 : 13, P = []; for (let i = 0; i < n; i++) { const a = i / n * 6.283 + (R() - .5) * .25, d = lo ? .78 + R() * .42 : i % 2 ? .62 + R() * .2 : .84 + R() * R() * .75; P.push([Math.cos(a) * d, Math.sin(a) * d]) }
  const M = i => [(P[i % n][0] + P[(i + 1) % n][0]) / 2, (P[i % n][1] + P[(i + 1) % n][1]) / 2]; p.moveTo(...M(0)); for (let i = 1; i <= n; i++) p.quadraticCurveTo(...P[i % n], ...M(i)); p.closePath();
  for (let i = 0; i < (lo ? 2 : 6); i++) { const a = R() * 6.283, d = 1.25 + R() * .95, z = .07 + R() * .15; p.moveTo(Math.cos(a) * d + z, Math.sin(a) * d); p.ellipse(Math.cos(a) * d, Math.sin(a) * d, z * 1.3, z, a, 0, 6.3) }
  const runs = new Path2D(); if (drip) for (const [x, z] of [[-.5 + R() * .7, 1.5], [.1 + R() * .5, .55], [-.62, R() < .4 ? .3 : 0]]) { if (!z) continue; const l = drip * z * (.55 + R() * .75), w = .055 + R() * .075; runs.moveTo(x - w * 1.9, .2); runs.quadraticCurveTo(x - w, .7, x - w, .8 + l); runs.arc(x, .85 + l, w * 1.45, Math.PI * .85, Math.PI * .15, true); runs.quadraticCurveTo(x + w, .7, x + w * 1.9, .2); runs.closePath() }
  const gl = new Path2D(); gl.ellipse(-.28, -.36, .3, .11, -.6, 0, 6.3); gl.moveTo(.36, -.1); gl.ellipse(.3, -.1, .07, .05, 0, 0, 6.3);
  e = { p, runs, gl }; splats.set(id, e); return e;
}
/* spreads n stains over a box; from = kills before the first, over = how many kills until all of them show */
const gores = new Map();
function gore(x, y, w, h, n, sd, r0, r1, from = 0, over = 6, drip = 1.2) {
  const id = [x, y, w, h, n, sd, r0, r1, from, over, drip].join(); let L = gores.get(id); if (L) return L; if (gores.size > 900) gores.clear(); L = []; let q = sd * 9241 + 5; const R = () => (q = (q * 16807) % 2147483647) / 2147483647; R(); R();
  for (let i = 0; i < n; i++) { let b = null, bd = -1; for (let j = 0; j < 9; j++) { const c = [x + R() * w, y + R() * h], d = Math.min(99, ...L.map(o => Math.hypot(o[0] - c[0], o[1] - c[1]) - o[2] * .4)); if (d > bd) { bd = d; b = c } } const th = from + i * over / n; L.push([b[0], b[1], r0 + (r1 - r0) * (R() * .5 + .5 * i / n), th, sd * 3 + i, drip]) }
  gores.set(id, L); return L;
}
const lum = c => { const f = [1, 3, 5].map(i => parseInt(c.substr(i, 2), 16)); return [f[0] * .3 + f[1] * .59 + f[2] * .11, f[0] - Math.max(f[1], f[2])] };
class Rig {
  constructor(b = 0, lo = false) { this.lo = lo; this.m = new DOMMatrix(); this.st = []; this.L = []; this.b = b; this.D = [] }
  drop(x, y, th, ph) { if (this.b > th) this.D.push([...this.at(x, y), ph, clamp(this.b - th, 0, 1)]) }
  push(x, y, r = 0, sx = 1, sy = sx) { this.st.push(this.m); this.m = this.m.translate(x, y).rotate(r).scale(sx, sy); return this }
  pop() { this.m = this.st.pop(); return this }
  w(d) { const p = new Path2D(); p.addPath(P2(d), this.m); return p }
  /* what is drawn in between is the head / the weapon: the head goes in front of everything, only the weapon goes in front of the head */
  head() { this.H = [this.L.length, 1e9]; return this }
  headEnd() { this.H[1] = this.L.length; return this }
  arms() { this.W = [this.L.length, 1e9]; return this }
  armsEnd() { this.W[1] = this.L.length; return this }
  order() {
    const L = this.L, H = this.H, W = this.W; if (!H) return [L, []];
    const isH = i => i >= H[0] && i < H[1], isW = i => W && i >= W[0] && i < W[1], a = [], h = [], w = [], b = [];
    L.forEach((s, i) => (isH(i) ? h : isW(i) ? w : W && i >= W[1] ? b : a).push(s));
    this.cl = b.length ? h.filter(s => !s.glow && !s.line && !s.o.no && (s.o.sh || 4) >= 3) : [];   /* the hand that holds the weapon is drawn after it, but never over the head */
    return [[...a, ...h, ...w], b] }
  /* o: sh = shadow size, rim, hi, dim (far side), ln = inner line colour, in = [[path, colour, alpha, strokeWidth]] drawn inside the shape
     seam = how far a limb melts into the body it grows from; root = the same for any shape, [x, y, from, to]; rw = that, already in the character's space
     body = later shapes with ao drop a soft contact shadow on it; mat = steel | gold | silk; fold, fur = use the shape's own creases / hairs */
  add(d, c, o = {}) {
    const s = { p: this.w(d), c, o, ox: this.m.e, oy: this.m.f, in: (o.in || []).map(q => [this.w(q[0]), q[1], q[2] == null ? 1 : q[2], q[3]]) };
    if (d.hem) { s.in.unshift([this.w(d.folds), dk(c, .4), .4, 1.3]); s.in.push([this.w(d.hem), lt(c, .42), .8, .7]) }
    if (d.fold && o.fold) s.in.push([this.w(d.fold), dk(c, .5), .75, 1.05]);
    if (d.fur && o.fur) s.in.push([this.w(d.fur), dk(c, .42), .5, .6]);
    if (o.seam && d.root) { const [x, y] = this.at(d.root[0], d.root[1]); s.rt = [x, y, o.seam * .22, o.seam] } else if (o.root) { const [x, y] = this.at(o.root[0], o.root[1]); s.rt = [x, y, o.root[2], o.root[3]] } else if (o.rw) s.rt = o.rw;
    if (s.rt) s.my = d.my ? this.at(d.root[0], d.my)[1] : s.rt[1] + 6;
    if (s.rt && s.rt.length < 6) { const w = o.seam && d.root ? d.root[2] : s.rt[3] * 1.25; s.rt = [...s.rt.slice(0, 4), w * .56, w * 1.2] }
    if (o.bl != null && this.b > 0) {
      let B = o.bl; if (typeof B == 'number') { const C = d.C, w = i => C[i][3]; B = [[C[16][0], C[16][1], w(16) * 1.15, o.bl, 5, 0], [C[13][0], C[13][1], w(13) * .85, o.bl + .7, 8, .8], [C[9][0], C[9][1], w(9) * .8, o.bl + 1.8, 11, 1], [C[17][0], C[17][1], w(17) * 1.5, o.bl + 2.6, 14, .5], [C[11][0], C[11][1], w(11) * 1.1, o.bl + 3.4, 17, .8]] }
      for (const [x, y, z, th, sd, dr] of B) if (this.b > th) { const k = Math.sqrt(clamp(this.b - th, 0, 1)), e = splat(sd, dr, this.lo), m = this.m.translate(x, y).scale(z * (.3 + .7 * k) * (1 + .075 * Math.max(0, this.b - th - 1))), W = p => { const n = new Path2D(); n.addPath(p, m); return n }; if (this.lo) { if (!s.bl) s.bl = [[new Path2D(), 0, 0, 1]]; s.bl[0][0].addPath(e.p, m); if (dr) { s.bl[0][1] = s.bl[0][1] || new Path2D(); s.bl[0][1].addPath(e.runs, m) } } else (s.bl = s.bl || []).push([W(e.p), dr ? W(e.runs) : 0, z > 2.4 ? W(e.gl) : 0, k]) }
    }
    if (o.ao) s.on = this.body; this.L.push(s); if (o.body) this.body = s.p; return this;
  }
  line(d, c, w, o = {}) { this.L.push({ line: 1, p: this.w(d), c, w, o }); return this }
  glow(x, y, r, c, a = 1) { const q = this.m.transformPoint({ x, y }); this.L.push({ glow: 1, x: q.x, y: q.y, r, c, a }); return this }
  at(x, y) { const q = this.m.transformPoint({ x, y }); return [q.x, q.y] }
  draw(g, rim, flash = 0) {
    const tm = g.getTransform(), small = Math.hypot(tm.a, tm.b) < 1.2;   /* tiny on screen: hairs and the finest shading can't be seen, so skip them */
    g.lineJoin = g.lineCap = 'round'; g.strokeStyle = OUT;
    for (const s of this.L) if (!s.glow && !s.o.no) { g.lineWidth = s.line ? s.w + 3.6 : 3.6; g.stroke(s.p) }
    const all = g.createLinearGradient(26, -122, -14, 4); all.addColorStop(0, 'rgba(255,238,205,.2)'); all.addColorStop(.42, 'rgba(255,240,220,0)'); all.addColorStop(1, 'rgba(14,8,48,.3)');
    const sh = (p, x, y) => { const q = new Path2D(); q.rect(-300, -300, 600, 600); q.addPath(p, new DOMMatrix([1, 0, 0, 1, x, y])); return q }, big = [-300, -300, 600, 600];
    const [front, held] = this.order(); let cut = 0;
    for (const s of [...front, ...held]) {
      if (!cut && s === held[0]) { cut = 1; g.save(); for (const q of this.cl) { const o = new Path2D(); o.rect(...big); o.addPath(q.p); g.clip(o, 'evenodd') } }
      if (s.glow) { g.save(); g.globalCompositeOperation = 'lighter'; g.globalAlpha = s.a; const r = g.createRadialGradient(s.x, s.y, 0, s.x, s.y, s.r); r.addColorStop(0, s.c); r.addColorStop(.3, s.c + '66'); r.addColorStop(1, s.c + '00'); g.fillStyle = r; g.beginPath(); g.arc(s.x, s.y, s.r, 0, 7); g.fill(); g.restore(); continue }
      if (s.line) { g.globalAlpha = s.o.a == null ? 1 : s.o.a; g.strokeStyle = s.c; g.lineWidth = s.w; g.stroke(s.p); g.globalAlpha = 1; continue }
      const o = s.o, rt = s.rt;
      /* any colour, melting away towards the root of a limb */
      const C = (c, a = 1, far = 0) => { const q = [1, 3, 5].map(i => parseInt(c.substr(i, 2), 16)).join(); if (!rt) return a == 1 ? c : `rgba(${q},${a})`; const r = g.createRadialGradient(rt[0], rt[1], far ? rt[4] : rt[2], rt[0], rt[1], far ? rt[5] : rt[3]); r.addColorStop(0, `rgba(${q},0)`); r.addColorStop(.5, `rgba(${q},${a * .5})`); r.addColorStop(1, `rgba(${q},${a})`); return r };
      if (s.on && !small) { g.save(); g.clip(s.on); g.translate(-1.6, 2.4); for (const [w, a] of [[11, .07], [7, .09], [3.6, .12]]) { g.strokeStyle = C('#07051a', a, 1); g.lineWidth = w; g.stroke(s.p) } g.restore() }
      g.save(); g.clip(s.p); g.fillStyle = C(s.c); g.fill(s.p);
      for (const [p, c, a, w] of s.in) if (w) { if (small && w < .71) continue; g.strokeStyle = C(c, a); g.lineWidth = w; g.stroke(p) } else { g.fillStyle = C(c, a); g.fill(p) }
      if (s.bl) { const [u, red] = lum(s.c), A = red > 70 && u < 110 ? ['#36020a', '#6d0711'] : u < 75 ? ['#6a0812', '#c9182a'] : ['#5e0610', '#a90f1e'];
        if (!small) { g.strokeStyle = C(A[0], .85); g.lineWidth = 1.1; for (const [p, d] of s.bl) { g.stroke(p); if (d) g.stroke(d) } }
        g.fillStyle = C(A[1], .96); for (const [p, d] of s.bl) { g.fill(p); if (d) g.fill(d) } }
      if (o.mat) {
        const m = g.createLinearGradient(s.ox - 17, s.oy + 12, s.ox + 17, s.oy - 12), M = o.mat == 'gold' ? [[0, '120,56,0', .5], [.24, '120,56,0', .1], [.35, '255,240,160', .75], [.44, '255,220,110', .1], [.58, '130,62,0', .32], [.72, '130,62,0', 0], [.81, '255,250,214', .9], [.89, '255,230,140', .1], [1, '120,56,0', .3]]
          : o.mat == 'steel' ? [[0, '14,18,44', .5], [.24, '14,18,44', .1], [.35, '226,240,255', .5], [.43, '255,255,255', .05], [.57, '14,18,44', .3], [.71, '14,18,44', 0], [.81, '255,255,255', .7], [.89, '255,255,255', .05], [1, '14,18,44', .26]]
            : [[0, '20,4,40', .2], [.3, '255,255,255', 0], [.42, '255,255,255', .24], [.54, '255,255,255', 0], [.7, '20,4,40', .1], [.84, '255,255,255', .2], [1, '255,255,255', 0]];
        for (const [t, c, a] of M) m.addColorStop(t, `rgba(${c},${a})`); g.fillStyle = m; g.fillRect(...big) }
      if (o.sh !== 0) { const k = o.sh || 4; for (const [x, a] of small ? TINY : k >= 5 ? SOFT : SHORT) { g.fillStyle = C(o.warm || '#0a0826', a, 1); g.fill(sh(s.p, k * x, -k * x * .9), 'evenodd') } }
      if (!o.flat) { if (rt) { const v = (s.my + 122) / 126; g.fillStyle = v > .5 ? C('#080828', clamp((v - .42) * .5, 0, .3)) : C('#fff0d6', .06) } else g.fillStyle = all; g.fillRect(...big) }
      if (o.dim) { g.fillStyle = C('#080818', o.dim); g.fillRect(...big) }
      if (o.hi !== 0) { const h = o.hi || .26; g.fillStyle = C('#fff4de', h * .45, 1); g.fill(sh(s.p, -2.6, 3), 'evenodd'); g.fillStyle = C('#fffaf0', h, 1); g.fill(sh(s.p, -.9, 1.2), 'evenodd') }
      if (o.rim) { g.fillStyle = C(rim, .28, 1); g.fill(sh(s.p, 3.4, .8), 'evenodd'); g.fillStyle = C(rim, .85, 1); g.fill(sh(s.p, 1.2, .4), 'evenodd') }
      if (s.bl && !small) { g.fillStyle = C('#ffc2b8', .62); for (const q of s.bl) if (q[2]) g.fill(q[2]) }
      if (flash) { g.fillStyle = `rgba(255,255,255,${flash})`; g.fillRect(...big) }
      g.restore();
      if (!o.nl) { g.strokeStyle = C(o.ln || dk(s.c, .74), o.ln ? 1 : .92, 1); g.lineWidth = o.lw || .95; g.stroke(s.p) }
    }
    if (cut) g.restore();
  }
}
const TINY = [[1.7, .16], [.7, .22]], SOFT = [2.7, 2.35, 2.02, 1.7, 1.4, 1.12, .86, .6, .36].map(x => [x, .05]), SHORT = [[2.4, .07], [1.75, .085], [1.2, .095], [.72, .1], [.34, .1]];
function pin(R, x, y, r = 2.6) { R.add(ell(x, y, r + 1.1), '#efae2e', { sh: 1, hi: .8, mat: 'gold' }).add(ell(x, y, r * .55), '#fff1c4', { sh: 0, no: 1, nl: 1, hi: 0 }) }
function eye(R, x, y, rx, ry, o = {}) {
  const lid = o.blink ? 1.1 : (o.lid == null ? .3 : o.lid), sl = o.sl || 0, ly = y - ry + 2 * ry * lid, px = x + (o.px == null ? rx * .22 : o.px), py = y + (o.py || 0) + ry * .1;
  const inn = [[o.slit ? ell(px, py, rx * .74, ry * .9) : ell(px, py, rx * .62, ry * .7), o.iris || '#3b2a1c']];
  inn.push([o.slit ? ell(px, py, rx * .2, ry * .72) : ell(px, py, rx * .34, ry * .4), '#07070b'], [ell(px + rx * .22, py - ry * .3, rx * .19, ry * .19), '#fff']);
  inn.push([`M${x - rx - 3} ${y - ry - 4}H${x + rx + 3}V${ly + sl}L${x - rx - 3} ${ly - sl}Z`, o.lc || '#222']);
  inn.push([`M${x - rx - 3} ${ly - sl}L${x + rx + 3} ${ly + sl}`, '#0a0a0f', 1, 1.6]);
  R.add(ell(x, y, rx, ry), o.white || '#f6f1e4', { in: inn, sh: 0, flat: 1, hi: 0, ln: '#0a0a0f', lw: 1.3, no: 1 });
}
/* what every pose shares */
function base(P, A = 13) {
  const D = P.d && P.eat == null && !P.up, a = P.a, br = Math.sin(P.t * 2.4 + (P.sd || 0)), dz = D ? P.t * 8 : 0, B = {};
  B.br = br; B.blink = P.ko || (P.t + (P.sd || 0) * 1.7) % 3.9 < .13;
  B.lean = kf(a, [[0, 0], [.34, -13], [.48, 17], [.66, 14], [1, 0]]) - (P.h || 0) * 20 + (D ? Math.sin(dz) * 10 : 0) + P.w * 4;
  B.y = (D ? -Math.abs(Math.sin(dz)) * 7 : br * .7) - P.w * Math.abs(Math.sin(P.ph)) * 2.6 + kf(a, [[0, 0], [.34, 2], [.48, 1.5], [1, 0]]);
  B.step = kf(a, [[0, 0], [.34, -2], [.48, 9], [.68, 8], [1, 0]]);
  B.foot = (n, x0) => { const f = P.ph + (n ? 0 : Math.PI), w = P.w, dl = D ? Math.max(0, Math.sin(dz + (n ? 0 : Math.PI))) * 6 : 0; return [x0 * (1 - w * .75) + Math.cos(f) * A * w + (n ? 0 : B.step), -Math.max(0, -Math.sin(f)) * 7 * w - dl, Math.max(0, -Math.sin(f)) * 18 * w] };
  B.hand = (x, y) => P.up ? [(x > 0 ? 32 : -25) + Math.sin(P.t * 13 + (x > 0 ? 0 : 2)) * 5, -108 + Math.cos(P.t * 11 + x) * 6] : P.eat != null ? (x > 0 ? [24, -44] : [16 + (P.mo[0] - 16) * P.eat, -45 + (P.mo[1] + 45) * P.eat]) : P.d ? [x > 0 ? 38 + Math.sin(dz) * 5 : -33 + Math.sin(dz) * 5, (x > 0 ? -76 : -80) + Math.cos(dz + (x > 0 ? 0 : 2)) * 11] : [x, y];
  return B;
}
function crown(R, x, y, r, k = 1) {
  R.push(x, y, r, k).add('M-15 0L-18 -17L-8 -9L0 -22L8 -9L18 -17L15 0C6 3 -6 3 -15 0Z', '#f2b232', { sh: 2.6, mat: 'gold', in: [['M-16 -4C-6 -1 6 -1 16 -4L16 3L-16 3Z', '#c9851c']], hi: .6 });
  R.add(ell(0, -8, 3, 3.6), '#e23b56', { sh: 1, hi: .7 }).add(ell(-18, -18, 2.3), '#ffe08a', { sh: 1 }).add(ell(0, -23, 2.6), '#ffe08a', { sh: 1 }).add(ell(18, -18, 2.3), '#ffe08a', { sh: 1 }).pop();
}

/* ---------------------------------------------------------------- SOLDIER */
const SOL = [
  { n: 'Operator', c: '#5d6a45', v: '#3a4030', h: '#59653f', m: '#23262a', f: 'eyes', skin: '#d99c6c' },
  { n: 'Ghost', c: '#3b3f4a', v: '#22252d', h: '#343843', m: '#17181d', f: 'skull', skin: '#e0a577' },
  { n: 'Hazmat', c: '#a98d5c', v: '#5f4c2f', h: '#a48a5a', m: '#2b2a28', f: 'gas', skin: '#a56b43' },
  { n: 'Specter', c: '#3c5472', v: '#1e2b3e', h: '#38506e', m: '#141a24', f: 'visor', skin: '#c68a5c' }];
function soldier(R, P) {
  const L = SOL[P.look % 4], B = base(P), a = P.a, col = P.col, A = P.arm;
  const camo = [['M-20 -30C-10 -42 4 -34 2 -26C-4 -18 -18 -20 -20 -30Z', dk(L.c, .35), .7], ['M2 -52C12 -56 20 -48 16 -42C8 -40 2 -44 2 -52Z', dk(L.c, .35), .7], ['M-16 -66C-8 -72 0 -66 -4 -58C-12 -56 -18 -60 -16 -66Z', lt(L.c, .22), .6]];
  const leg = (n, hx) => {
    const [fx, fy, fr] = B.foot(n, n ? -11 : 12), hy = -37 + B.y, q = mid(hx, hy, fx, fy - 9, -3.4);
    const boot = () => {
    R.push(fx, fy - 8, fr).add('M-7 -5C-3 -7 3 -7 5.5 -5C6 -1 9 0 13 1.4C16.4 3 15.8 8 15.8 8L-7.4 8C-8 3 -8 -1 -7 -5Z', '#26232a', { sh: 2.6, dim: n ? 0 : .3, rim: n, hi: .34, bl: gore(-5, -5, 18, 9, 4, 21 + n, 2, 3.6, 1, 4, 0), in: [['M-10 5H20V10H-10Z', '#0d0d12'], ['M0 -4L6 -2M1 -1L8 1', '#5b5662', 1, 1.2]] }).pop(); };
    R.add(limb(hx, hy - 3, fx - 1, fy - 9.6, -3.4, 16, 11, 12.4), L.c, { sh: 3.4, dim: n ? 0 : .34, rim: n, seam: n ? 9 : 0, ao: n, fold: 1, bl: [[hx - 3, -25, 5, 3, 153, 1], [hx + 3, -14, 4.4, 2, 154, 1], [fx - 3, fy - 13, 4.6, 1.6, 155, .6], [hx + 3, -31, 4.6, 4, 156, 1.2], [hx - 5, -17, 4.8, 5, 157, 1]], in: [[ell(hx - 3, -28, 5, 4), dk(L.c, .35), .7], [ell(hx + 4, -18, 4, 3), lt(L.c, .2), .5], [`M${hx - 9} -15H${hx + 12}`, dk(L.c, .5), .0, 1]] });
    boot();
    R.push(q[0] + 2.4, q[1] + 1, -8).add('M-4.6 -5C-1 -7 4 -6 4.6 -3L4 4C1 6 -3 6 -4.6 4Z', dk(L.v, .15), { sh: 2, dim: n ? 0 : .3, hi: .4, bl: gore(-3, -4, 6, 8, 3, 158, 2, 3.6, 2.4, 3) }).pop();
  };
  leg(0, 5);
  R.push(0, -36 + B.y, B.lean).push(0, 36);
  R.add(cloth(-24, -108, 19 + P.w * 3, 180 - P.w * 6, 11, 5, 2.4, P.t * 1.2 + (P.sd || 0), .8), col, { sh: 1.6, hi: .4 });
  R.line('M-22 -74C-25 -90 -26 -104 -23 -116', '#30323a', 1.8);
  R.add(box(-28, -72, 17, 33, 5), dk(L.v, .1), { sh: 4, rim: 1, bl: gore(-26, -68, 13, 26, 5, 152, 3, 5.6, 2, 4), in: [[box(-27, -56, 10, 13, 3), lt(L.v, .12)], ['M-28 -60H-10', '#0c0c12', .7, 1.3]] });
  const fh = P.d ? B.hand(8, -46) : [kf(a, [[0, 23], [.34, 27], [.48, 8], [.68, 9], [1, 23]]), kf(a, [[0, -55], [.34, -62], [.48, -56], [1, -55]])];
  R.add(limb(10, -65, fh[0], fh[1], 6, 11, 8), L.c, { sh: 3, dim: .34 }).add(ell(fh[0] + 1, fh[1] - .5, 5.6, 5.2), '#24242b', { sh: 2, dim: .25 });
  R.add('M-13 -36C-17 -50 -18 -62 -13 -70C-4 -75 9 -75 14 -69C18 -60 17 -48 14 -36C6 -32 -6 -32 -13 -36Z', L.c, { sh: 5, rim: 0, body: 1, bl: gore(-12, -68, 26, 30, 6, 31, 3, 5, 1), in: [...camo, ['M-14 -50L-9 -46M-13 -54L-9 -51', dk(L.c, .5), .7, 1]] });
  R.add('M-14 -41C-6 -37 8 -37 15 -41L15 -34C6 -30 -6 -30 -14 -34Z', '#1a1a20', { sh: 1.6, in: [[box(3, -40, 7, 6, 1), '#d2a84e'], [box(4.6, -38.6, 3.8, 3.2, .6), '#5b4316'], ['M-15 -39.6H18', '#4a4752', .9, .7]] });
  R.add('M-11 -44L-13 -66C-5 -71 9 -71 14.5 -66L16 -44C7 -40 -3 -40 -11 -44Z', L.v, { sh: 4.6, hi: .36, body: 1, bl: gore(-9, -66, 22, 14, 7, 33, 2.4, 5.4), in: [['M-12 -62H17M-12 -58.6H17', lt(L.v, .2), .8, 1], ['M-10.6 -65C-4 -69 8 -69 13.4 -65M-9.4 -45.4L-11.4 -64', lt(L.v, .34), .7, .6], [box(4, -66, 9, 5, 1), col], ['M5 -63.5H12', dk(col, .5), .8, .8]] });
  for (const x of [-9, -1.6, 6]) R.add(`M${x} -55L${x + 6.6} -55L${x + 6.8} -43.5Q${x + 3.4} -42 ${x} -43.5Z`, lt(L.v, .1), { sh: 2, ao: 1, hi: .4, bl: gore(x, -55, 7, 10, 2, 37 + Math.round(x), 2, 3.6, 2, 3), in: [[`M${x - 1} -56H${x + 8}V-51.5H${x - 1}Z`, dk(L.v, .22)], [`M${x + .8} -45H${x + 6}`, lt(L.v, .4), .6, .6], [ell(x + 3.4, -52.6, .9), '#c9a350']] });
  if (A) R.add('M-13 -42L-15 -67C-5 -74 10 -74 17 -67L18.5 -42C8 -36 -4 -36 -13 -42Z', '#6a7282', { sh: 5.4, hi: .7, bl: gore(-12, -68, 28, 26, 9, 34, 2.6, 6.4), mat: 'steel', in: [['M-16 -57C-4 -52 8 -52 20 -57', '#262a33', 1, 1.6], ['M2 -76V-34', '#7d8594', .8, 1.2], [ell(-9, -63, 1.4), '#c5ccd8'], [ell(13, -63, 1.4), '#c5ccd8'], [ell(-8, -45, 1.4), '#c5ccd8'], [ell(14, -45, 1.4), '#c5ccd8']] });
  /* head */
  R.head();
  R.push(2, -92 + B.br * .5, -B.lean * .45 + (P.h || 0) * -14);
  R.add('M-17 0C-18 -14 -9 -20 2 -20C14 -20 20 -12 20.5 -1C21 9 15 18 6 18.6C-6 19 -16 12 -17 0Z', L.m, { sh: 5, bl: gore(-8, 4, 24, 13, 5, 41, 2, 4, 1), in: [['M2 14C8 12 14 12 18 8M3 10C9 9 15 8 19 5', '#000', .35, 1.2]] });
  if (L.f == 'eyes' || L.f == 'skull') {
    const sk = L.f == 'skull';
    if (sk) R.add('M-1 -6C8 -9 17 -8 20.4 -5C21 6 17 15 9 17.6C2 18 -2 10 -1 -6Z', '#e9e3d3', { sh: 3, no: 1, bl: gore(1, 3, 16, 12, 6, 44, 1.4, 3.6), in: [['M13 4L15.6 9.6L10.8 9.2Z', '#15151a'], ['M0 12C8 13.4 14 12.6 19 10', '#15151a', 1, 1.4], ['M4 10V16M8 10.4V16.4M12 10.6V16M15.6 10V14', '#15151a', 1, 1.2], ['M-2 -7H22V4C15 5.5 6 5.5 -1 4Z', '#15151a']] });
    else R.add('M-.5 -5C7 -7.6 16 -7.6 20.2 -5.6L20.6 3.4C14 5.6 6 5.6 -.5 3.8Z', L.skin, { sh: 2, no: 1, ln: '#0a0a0f', bl: gore(1, -4, 18, 7, 5, 43, 1.2, 2.6, 0, 6, .8) });
    eye(R, 7, -.6, 4.3, 4, { lid: .32, sl: 1.8, lc: sk ? '#15151a' : dk(L.skin, .5), iris: sk ? '#8fb6d8' : '#4a3222', blink: B.blink });
    eye(R, 16.6, -.8, 3.4, 3.8, { lid: .32, sl: -1.6, lc: sk ? '#15151a' : dk(L.skin, .5), iris: sk ? '#8fb6d8' : '#4a3222', blink: B.blink, px: .3 });
  } else if (L.f == 'gas') {
    R.add('M-2 -7C8 -10 18 -9 21.6 -4C24 6 20 16 10 19C1 19 -4 8 -2 -7Z', '#393a38', { sh: 4, hi: .36, bl: gore(0, -6, 18, 21, 6, 45, 1.6, 4) });
    for (const [x, r] of [[7, 6], [17.4, 4.6]]) R.add(ell(x, -1, r, r + .4), '#16323a', { sh: 0, flat: 1, no: 1, lw: 2, ln: '#121214', in: [[ell(x + 1, 2, r, r), '#3f8d92', .75], [`M${x - 3} 3L${x + 2} -7`, '#d5fbf7', .7, 1.7]] });
    R.push(16, 12, 24).add('M-6 -6H4Q7 -6 7 0T4 6H-6Q-8 0 -6 -6Z', '#565a55', { sh: 2.4, hi: .5, in: [['M-2 -7V7M2 -7V7', '#1c1d1c', .8, 1.2]] }).pop();
  } else {
    R.add('M-2 -8C8 -12 19 -10 22 -4C23 6 18 16 9 18C1 17 -4 6 -2 -8Z', '#0d1320', { sh: 0, hi: .5, bl: gore(1, 2, 17, 12, 6, 46, 1.6, 4), in: [['M-4 9C8 14 18 10 24 2V22H-4Z', '#1d2b44', .9], ['M2 -1.4L21 -2.6', col, 1, 4.6], ['M4 -1.6L20 -2.6', '#ffffff', .85, 1.4], ['M2 -9L-3 14', '#8fb2e8', .25, 4]] });
    R.glow(13, -2, 17, col, .55);
  }
  R.add('M-20 -2C-22 -21 -10 -29 3 -29C18 -29 24.4 -18 23.6 -7.6C17 -10.6 6 -11 -1 -8.4L-3.4 2C-8 5.6 -16 5.2 -19 2Z', L.h, { sh: 5.4, rim: 1, hi: .5, bl: gore(-14, -26, 34, 20, 7, 47, 2.2, 5.4, .4), in: [['M-19 -1C-14 3 -8 3 -4 0M-1 -10C6 -12.6 16 -12 23 -9', lt(L.h, .4), .6, .7], ['M-16 -24C-8 -32 4 -26 0 -19C-8 -14 -16 -16 -16 -24Z', dk(L.h, .35), .7], ['M8 -30C16 -28 20 -20 14 -17C8 -18 4 -24 8 -30Z', lt(L.h, .2), .55], ['M-22 -12.4C-10 -16.6 12 -17.6 26 -13.4', col, 1, 5], ['M-22 -10.6C-10 -14.8 12 -15.8 26 -11.6M-22 -14.2C-10 -18.4 12 -19.4 26 -15.2', dk(col, .4), .7, .6]] });
  R.add(box(16.5, -25, 8, 8.6, 2), '#23252c', { sh: 2, hi: .4 }).add(box(18.6, -31.4, 13, 7, 3), '#2d3038', { sh: 2, hi: .4, in: [[ell(30.4, -27.9, 2.4, 3), '#74ffb0']] });
  R.add(ell(-8, 3, 7.4, 8), '#26282f', { sh: 3, rim: 0, hi: .45, in: [[ell(-7.6, 3, 4.2, 4.8), '#3b3e48'], [ell(-7.6, 3, 1.7, 2), col]] });
  if (A) R.add('M-3 -14C8 -18 22 -16 27 -8C29 4 26 16 17 23C7 23 -2 15 -4 3Z', '#9fc3dc', { sh: 0, hi: .8, flat: 1, no: 1, in: [['M-6 -20H32V26H-6Z', '#1c2c3b', .62], ['M4 -15L-2 14M10 -17L3 19', '#e8f7ff', .4, 2.6], ['M-5 -13C8 -18 22 -16 28 -8', '#454c59', 1, 5]] });
  if (P.champ) crown(R, 1, -29, -5, 1.05);
  R.pop(); R.headEnd();
  R.add('M-13 -66C-16 -73 -14 -79 -9 -80C-2 -75 9 -75 15 -79.6C18.6 -77 18.6 -71 16 -66C8 -62.6 -5 -62.6 -13 -66Z', dk(L.v, .12), { sh: 2.6, hi: .5, ao: 1, bl: gore(-8, -76, 22, 9, 5, 151, 2.4, 4.4, 2.4, 3.6), in: [['M-11 -80.6C-3 -75 10 -75 17 -80', col, 1, 3.6], ['M-12 -74C-3 -69.6 9 -69.6 17 -73.6', lt(L.v, .3), .7, .8]] });
  if (!A) { const u = Math.sin(P.t * 2.4 + (P.sd || 0)) * 5 + P.w * 8; R.line('M1 -66L6 -57L11.6 -66', '#aeb7c4', .9, { no: 1 }).push(6, -57.4, u).add(box(-2.8, 0, 5, 8, 2.2), '#c9d1dc', { sh: 1, hi: .8, mat: 'steel', in: [['M-1.4 3H1.2M-1.4 5H1.2', '#59616e', .9, .7]] }).pop() }
  R.pop().pop();
  leg(1, -5);
  R.push(0, -36 + B.y, B.lean).push(0, 36);
  const hx = kf(a, [[0, 13], [.34, -20], [.48, 40], [.64, 37], [1, 13]]), hy = kf(a, [[0, -47], [.34, -60], [.48, -63], [.64, -61], [1, -47]]), h = P.d ? B.hand(-6, -48) : [hx, hy + B.br * .6];
  if (!P.d) { R.arms(); R.push(h[0], h[1], kf(a, [[0, -24], [.34, 14], [.48, -2], [.66, 0], [1, -24]])).add(box(-9, -2.6, 13, 5.4, 2), '#1c1b21', { sh: 1.4 }).add('M4 -3.4L22 -4.2C28 -3.4 32 -.4 35 3C26 4.2 14 4 4 3.4Z', '#c3cedb', { sh: 1.8, hi: .9, mat: 'steel', bl: gore(9, -2.6, 24, 5, 8, 49, 2.4, 4.4, 0, 3.4, 0), in: [['M2 1.2C14 1.6 26 1.6 36 3.2V8H2Z', '#f7fbff'], ['M10 -5V-2M13 -5V-2M16 -5V-2', '#59616e', 1, 1.2], ['M0 0', '#000', 0]] }).add(box(2, -5, 3.4, 10, 1.4), '#d2a84e', { sh: 1, mat: 'gold' }); R.drop(30, 3, 0, .1); R.drop(17, 3, 2, .55); R.pop(); R.armsEnd() }
  R.add(limb(-9, -64, h[0], h[1], P.d ? -5 : 8, 14.5, 9.6, 11.4), L.c, { sh: 3.6, rim: 1, seam: 7, ao: 1, fold: 1, bl: .5, in: [[ell(-6, -58, 5, 3.4), dk(L.c, .35), .7]] });
  R.push(-10, -65, 8 + (h[1] + 47) * -.4).add('M-7.4 -6C-3 -11 6 -9.6 8 -2L6.4 7C1 9.6 -5 9 -8.4 6Z', A ? '#707989' : lt(L.v, .08), { sh: 3, rim: 1, ao: 1, mat: A ? 'steel' : 0, hi: A ? .6 : .34, bl: gore(-6, -6, 13, 12, 4, 159, 2, 4.4, 2, 4), in: A ? [] : [[box(-3.5, -3, 7, 6, 1), col]] }).pop();
  { const u = Math.atan2(h[1] + 56, h[0] + 9) / D2R; R.push(h[0], h[1], u).add(box(-9, -5.4, 5, 10.8, 2), dk(L.v, .1), { sh: 1.8, hi: .4, in: [['M-6.4 -7V7', lt(L.v, .3), .6, .7]] }).pop() }
  R.push(h[0], h[1]).add('M-5 -5.4C0 -7.4 6 -5.6 6.4 -.6C6.6 4.6 2 6.6 -2.6 5.8C-6.6 5 -7.4 -3 -5 -5.4Z', '#24242b', { sh: 2, hi: .4, bl: gore(-4, -4, 9, 8, 3, 51, 2, 3.6, 0, 3, 0), in: [['M0 -4V3M3.4 -4V2.4', '#4b4b57', 1, 1.1]] }).pop();
  R.pop().pop();
}

/* ---------------------------------------------------------------- BEAR */
const BEA = [
  { n: 'Grizzly', c: '#7a4a2a', b: '#a8713f', m: '#c99a63', e: '#e3a73c' },
  { n: 'Polar', c: '#dfe3e6', b: '#f4f3ec', m: '#f7f3e8', e: '#5fb6e6' },
  { n: 'Panda', c: '#24242c', b: '#efece4', m: '#f6f2e8', e: '#8fd36a', p: 1 },
  { n: 'Black bear', c: '#2c2a33', b: '#4a4048', m: '#b98a5c', e: '#e06a3a' }];
function bear(R, P) {
  const L = BEA[P.look % 4], B = base(P, 12), a = P.a, col = P.col, hc = L.p ? '#efece4' : L.c, bc = L.p ? '#efece4' : L.c, fr = dk(bc, .38), claw = '#efe4c8';
  const leg = (n, hx) => {
    const [fx, fy, r] = B.foot(n, n ? -17 : 15);
    R.add(limb(hx, -33 + B.y, fx - 1, fy - 8, -2, 31, 19, 24), L.c, { sh: 5, dim: n ? 0 : .36, rim: n, seam: n ? 21 : 0, fur: 1, bl: 2.6, in: [['M-24 -20L-22 -14M-16 -16L-15 -10M10 -18L12 -12', dk(L.c, .4), .6, 1.2]] });
    const fw = [...R.at(fx - 3, fy - 15), 3, 12];
    R.push(fx, fy - 6, r * .8);
    for (const x of [8, 13, 17]) R.add(`M${x} 1C${x + 4} 1 ${x + 6} 4 ${x + 6} 6.4L${x} 6Z`, claw, { sh: 1.2, dim: n ? 0 : .3, hi: .8 });
    R.add('M-11 -5C-6 -10 8 -9 14 -4C18 -1 18 6 15 6L-10 6C-13 4 -13 -2 -11 -5Z', L.c, { sh: 3.4, dim: n ? 0 : .36, rim: n, rw: fw, bl: gore(-7, -5, 21, 9, 5, 61 + n, 2.4, 4.6, 1, 4, 0), in: [['M6 1V7M11 1V7', dk(L.c, .5), .8, 1.1], [fur(16, -9, -6, 12, 3, 2.6, 3, 40), dk(L.c, .42), .5, .6]] }).pop();
  };
  const paw = (x, y, r, dim, sx, sy) => {
    const q0 = Math.hypot(sx - x, sy - y) || 1, pw = [...R.at(x + (sx - x) / q0 * 12, y + (sy - y) / q0 * 12), 4, 14];
    R.push(x, y, r);
    for (const [px, py, q] of [[-7, 6, 14], [-1.6, 8.6, 4], [4, 8.4, -6], [9, 5.4, -20]]) R.push(px, py, q).add('M-2.6 -2C-2 5 0 9.6 3.4 12.6C4.4 7 3.6 1 2.8 -2Z', R.b ? mixc(claw, '#b3101f', Math.round(clamp(R.b * .3, 0, .95) * 20) / 20) : claw, { sh: 1.4, dim, hi: .6 }).pop();
    if (!dim) { R.drop(-4, 18, 0, .2); R.drop(7, 17, 1, .7) }
    R.add('M-12 -6C-9 -13 8 -13 12 -5C14 3 9 11 0 11C-9 11 -15 3 -12 -6Z', L.c, { sh: 4, dim, rim: !dim, rw: pw, bl: gore(-9, -6, 19, 15, 8, 63, 3, 6, 0, 4, 0), in: [[fur(18, -10, -8, 10, 6, 2.6, 5, 90), dk(L.c, .42), .5, .6], ['M-4 5V12M1.6 6V13M7 5V12', dk(L.c, .5), .8, 1.3]] }).pop();
  };
  leg(0, 10);
  R.push(-4, -22 + B.y, B.lean * .8).push(4, 22);
  const f = P.d ? B.hand(20, -50) : [kf(a, [[0, 35], [.34, 30], [.48, 20], [1, 35]]), kf(a, [[0, -36], [.34, -44], [.48, -34], [1, -36]]) + B.br];
  R.add(limb(18, -66, f[0], f[1], -5, 24, 17, 20), L.c, { sh: 4, dim: .36, fur: 1, bl: 1 }); paw(f[0], f[1], P.d ? 170 : -12, .3, 26, -54);
  R.add('M-31 -40C-34 -41 -36 -41 -38 -40C-37 -44 -37 -46 -36 -49C-38 -50 -40 -50 -41 -50C-39 -54 -38 -57 -36 -60C-37 -62 -39 -63 -40 -64C-37 -66 -34 -68 -31 -70C-31 -73 -32 -75 -33 -77C-29 -77 -26 -78 -23 -79C-22 -82 -21 -84 -20 -86C-16 -85 -12 -86 -8 -88L4 -80L-10 -40Z', dk(bc, .18), { sh: 3, rim: 1 });
  R.add('M-29 -16C-38 -38 -37 -70 -17 -82C0 -91 23 -85 29 -68C35 -48 33 -26 25 -14C10 -5 -14 -6 -29 -16Z', bc, { sh: 8, body: 1, bl: gore(-24, -76, 50, 56, 13, 65, 3.4, 8.4), in: [[fur(120, -34, -84, 30, -10, 4.4, 11), dk(bc, .36), .5, .65], [fur(70, -30, -86, 28, -20, 4, 23), lt(bc, .4), .32, .6], ['M-2 -14C-8 -34 -4 -58 12 -64C28 -64 36 -44 32 -20C22 -6 4 -6 -2 -14Z', L.b, .5], ['M1 -14C-4 -33 0 -55 13 -60C26 -60 34 -42 30 -20C22 -9 6 -9 1 -14Z', L.b, .7], [fur(46, -2, -60, 30, -14, 4, 31), dk(L.b, .3), .45, .65], ...(L.p ? [['M-40 -88H40V-58C24 -52 8 -53 1 -42C-6 -30 -26 -24 -40 -30Z', '#24242c']] : [])] });
  if (P.arm) {
    for (const [i, x] of [-22, -10.4, 1.2, 12.8].entries()) R.add(`M${x} ${-68 + i % 2 * 2}L${x + 11} ${-69 + i % 3}L${x + 11.4} ${-20 + i % 2 * 3}L${x + .4} ${-19 - i % 2 * 2}Z`, ['#a5713f', '#b8834b', '#9a6636', '#ad7844'][i], { sh: 3, hi: .5, ao: 1, bl: gore(x, -66, 11, 44, 3, 66 + i, 3, 5.6, i % 2 * .5), in: [[`M${x + 3} -66C${x + 5} -50 ${x + 2} -38 ${x + 4} -20M${x + 8} -66C${x + 6} -48 ${x + 9} -36 ${x + 7} -20`, '#6b421e', .7, 1], [ell(x + 5.6, -44 + i * 5, 1.8, 2.8), '#6b421e', .8]] });
    for (const y of [-60, -32]) R.add(`M-26 ${y}C-8 ${y + 5} 12 ${y + 5} 27 ${y}L27 ${y + 6}C12 ${y + 11} -8 ${y + 11} -26 ${y + 6}Z`, '#5b4a37', { sh: 1.6, hi: .4, in: [[ell(-15, y + 6, 1.5), '#d8c79c'], [ell(8, y + 7, 1.5), '#d8c79c'], [ell(20, y + 5, 1.5), '#d8c79c']] });
  }
  /* a hunter's necklace: fangs and beads in the viewer's colour */
  { const N = [[1.6, -60.6], [8, -54.8], [15.6, -52.8], [23, -55.4], [28.6, -61]], u = Math.sin(P.t * 2.4 + (P.sd || 0)) * 3 + P.w * 5;
    R.line('M-2 -76C-1 -58 7 -52.8 15.6 -52.8C24 -52.8 31 -58 31.6 -76', '#4a2f1c', 1.7);
    for (const [i, [x, y]] of N.entries()) R.push(x, y, (15.6 - x) * .9 + u).add('M-3 0C-2.6 5 -1 9 .6 12.4C2.6 9 3.4 5 3 0C1 -1.6 -1 -1.6 -3 0Z', '#f1e6cb', { sh: 1.4, hi: .7, ao: 1, bl: i % 2 ? [[0, 6, 2.6, 2.4, 162 + i, 0]] : [] }).pop();
    for (const [x, y] of [[-1, -65.4], [4.4, -57.2], [11.8, -53], [19.4, -53.4], [26.2, -57.8], [30.6, -65]]) R.add(ell(x, y, 3.3), col, { sh: 1.2, hi: .8 }) }
  /* head */
  const open = clamp(kf(a, [[0, 0], [.2, 1], [.7, 1], [1, 0]]) + (P.h ? .7 : 0), 0, 1);
  R.head();
  R.push(15, -88 + B.br * .7, -B.lean * .5 - (P.h || 0) * 10);
  const ear = L.p ? '#24242c' : L.c;
  R.add(ell(15, -21, 7.4), ear, { sh: 3, dim: .2, in: [[ell(15.6, -19.6, 3.8), dk(L.m, .45)]] }).add(ell(-13, -20, 8.6), ear, { sh: 3, rim: 1, in: [[ell(-12, -18.4, 4.6), dk(L.m, .45)]] });
  R.add('M-20 2L-25 5L-21 8L-24 13L-17 13L-17 18L-9 16C-4 19 6 19 12 17L22 12C25 4 24 -10 18 -17C10 -24 -6 -25 -14 -18C-20 -12 -22 -6 -20 2Z', hc, { sh: 6, rim: 1, root: [-14, 20, 2, 13], ao: 1, bl: gore(-16, -18, 34, 30, 8, 71, 2.4, 5.6, .5), in: [[fur(54, -22, -18, 20, 17, 3.6, 41, 120), dk(hc, .36), .5, .62], [fur(26, -18, -20, 18, 8, 3.4, 43, 120), lt(hc, .4), .35, .6], ...(L.p ? [[ell(5, -2, 7.6, 7), '#24242c'], [ell(18.6, -3, 5, 6), '#24242c']] : []), ['M-17 -2L-5 1M-17.6 4L-5.6 6.4M-16 10L-5 11.6', col, .95, 3.2], ['M3 -21L5.6 -13M9.6 -21L10.6 -13.4M16 -19L15 -12.6', col, .95, 3]] });
  if (open > .05) R.add(`M7 9C12 13 22 13 27 8C27 ${12 + open * 9} 20 ${16 + open * 10} 14 ${15 + open * 9}C9 ${14 + open * 6} 7 12 7 9Z`, dk(L.m, .12), { sh: 2, in: [[`M8 8H28V${12 + open * 5}C22 ${15 + open * 7} 13 ${15 + open * 6} 9 10Z`, '#4a0f18'], [ell(18, 14 + open * 7, 6, 4), '#d4566a'], [`M12 ${16 + open * 6}L13.6 ${10 + open * 5}L15.6 ${16 + open * 6}ZM22 ${15 + open * 6}L23.4 ${9 + open * 5}L25 ${15 + open * 6}Z`, '#fff6e0']] });
  R.add('M4 3C7 -5 20 -8 28 -4C33 0 32 9 25 12C16 15 4 13 4 3Z', L.m, { sh: 3.6, hi: .5, bl: gore(7, 1, 20, 10, 7, 73, 2, 4.4, 0, 5, .8), in: [[fur(20, 5, -4, 26, 10, 2, 51, 150), dk(L.m, .3), .5, .5], ['M12 12C18 11 23 8 25 2', dk(L.m, .55), .9, 1.4], [ell(11, 7, .9), dk(L.m, .5)], [ell(14, 9, .9), dk(L.m, .5)], [ell(9, 10, .9), dk(L.m, .5)]] });
  R.add('M21 -5C24 -8 31 -7 32 -3C32 1 28 3.4 25.6 2.4C22 1 20 -2 21 -5Z', '#17141a', { sh: 1.4, hi: .9 });
  R.add(`M11.6 11.8L13.4 ${15.8 + open}L15.4 12Z`, '#fff6e0', { sh: 1, no: 1 }).add(`M22.4 11.4L24 ${15.2 + open}L25.8 10.8Z`, '#fff6e0', { sh: 1, no: 1 });
  eye(R, 6, -4.4, 4, 3.7, { lid: .36, sl: 2.2, lc: L.p ? '#24242c' : dk(L.c, .3), iris: L.e, blink: B.blink });
  eye(R, 18.6, -6, 3.2, 3.4, { lid: .36, sl: -2, lc: L.p ? '#24242c' : dk(L.c, .3), iris: L.e, blink: B.blink, px: .3 });
  R.add('M-1 -11.6L11 -7.4L10.4 -4.8C6 -6.6 2 -8 -1.6 -8.4Z', L.p ? '#17171d' : dk(L.c, .5), { sh: 0, no: 1, nl: 1 }).add('M15 -8.2L21.6 -11L21.6 -8.6L15.6 -5.6Z', L.p ? '#17171d' : dk(L.c, .5), { sh: 0, no: 1, nl: 1 });
  if (P.look % 2 == 0) R.line('M1 -13L8 4', '#e8a59a', 1.5, { no: 1, a: .85 });
  if (P.champ) crown(R, 1, -21, -6, 1.12);
  R.pop(); R.headEnd().pop().pop();
  leg(1, -14);
  R.push(-4, -22 + B.y, B.lean * .8).push(4, 22);
  const h = P.d ? B.hand(-20, -50) : [kf(a, [[0, -10], [.34, -16], [.41, 14], [.45, 52], [.48, 50], [.66, 43], [1, -10]]), kf(a, [[0, -27], [.34, -112], [.41, -122], [.45, -92], [.5, -50], [.66, -42], [1, -27]]) + B.br];
  R.add(limb(-14, -63, h[0], h[1], P.d ? -8 : kf(a, [[0, 9], [.34, -9], [.5, 5], [1, 9]]), 33, 18.5, 25), L.c, { sh: 6, rim: 1, seam: 25, ao: 1, fur: 1, bl: .3 });
  if (a > 0 && !P.d) R.arms();
  paw(h[0], h[1], P.d ? 175 : kf(a, [[0, 6], [.34, 150], [.48, -50], [.66, -30], [1, 6]]), 0, -18, -50);
  R.pop().pop();
}

/* ---------------------------------------------------------------- CAT */
const CAT = [
  { n: 'Ginger', c: '#d97a2e', s: '#9c4a16', b: '#f7e3c4', e: '#8fd14a', k: 'stripe' },
  { n: 'Shadow', c: '#26252e', s: '#3d3b4a', b: '#35333f', e: '#ffc83d', k: 'plain' },
  { n: 'Siamese', c: '#e4d3b8', s: '#4b382f', b: '#f3e8d6', e: '#58b4f0', k: 'mask' },
  { n: 'Tuxedo', c: '#2a2c36', s: '#1b1c24', b: '#f1eee8', e: '#5fd9b0', k: 'tux' }];
/* soft things: bend a drawing sideways, more and more towards its tip. ax 1 = it lies along x, 0 = it stands along y; j = how far the tip goes, len = where the tip is */
const bends = new Map();
const bendAt = (v, j, len) => j * (v / len) * Math.abs(v / len);
function bend(d, ax, j, len) {
  j = Math.round(j * 2) / 2; if (!j) return d; const id = ax + '|' + j + '|' + len + '|' + d; let o = bends.get(id); if (o) return o;
  o = d.replace(/([MLC])([^A-Za-z]+)/g, (m, c, n) => { const v = n.match(/-?(?:\d+\.?\d*|\.\d+)/g).map(Number); for (let i = 0; i < v.length; i += 2) if (ax) v[i + 1] += bendAt(v[i], j, len); else v[i] += bendAt(v[i + 1], j, len); return c + v.map(q => +q.toFixed(2)).join(' ') });
  if (bends.size > 1500) bends.clear(); bends.set(id, o); return o }
/* how much it swings now: a slow sway, a bounce while walking, then thrown back, whipped forward and shaking after a hit */
const wob = (P, lag = 0) => { const t = P.t - lag, q = t * 1.1 + (P.sd || 0), a = clamp(P.a - lag * .35, 0, 1); return Math.sin(t * 5.2 + (P.sd || 0)) * (.22 + .5 * Math.pow(Math.max(0, Math.sin(q)), 6)) + P.w * Math.sin(P.ph * 2 - lag * 9) * .6 + (P.d ? Math.sin(t * 16) * .5 : 0) + (P.h || 0) * .8 + (a > 0 ? kf(a, [[0, 0], [.34, .7], [.42, -1], [.5, -.9], [.54, 0], [1, 0]]) + (a > .5 ? Math.sin((a - .5) * 46) * Math.exp(-(a - .5) * 6) * 1.1 : 0) : 0) };
function fish(R, j = 0) {
  R.push(0, 0, -j * 2.2);
  R.add('M2 -4C-4 -9 -11 -12 -15 -11C-12 -6 -12 6 -15 11C-11 12 -4 9 2 4Z', '#4f7f9c', { sh: 2, hi: .6, in: [['M-14 -8L0 -1M-14 8L0 1M-13 -4L0 0M-13 4L0 0', '#23485f', .8, 1]] });
  R.pop(); const b = d => bend(d, 1, j, 62);
  R.add(b('M20 -7.6L27 -14L36 -8.6Z'), '#4f7f9c', { sh: 1.4 }).add(b('M24 7L29 12.6L33 7.6Z'), '#4f7f9c', { sh: 1.4 });
  R.add(b('M0 -3.6C12 -8.6 30 -10.6 44 -8C54 -6 60 -2.6 63 1C58 6 50 8.4 40 8.6C26 9 12 6.6 0 3.6Z'), '#2f6d90', { sh: 0, hi: .9, mat: 'silk', in: [[b('M-2 0C16 -2 40 -2.6 66 0V14H-2Z'), '#dfeaf0'], [b('M-2 5C16 7 40 7.6 66 3V14H-2Z'), '#9fb6c8', .7], [b('M12 3q2 -1.6 4 0M18 4q2 -1.6 4 0M24 3q2 -1.6 4 0M30 4q2 -1.6 4 0M36 3q2 -1.6 4 0M15 1.6q2 -1.6 4 0M27 1.6q2 -1.6 4 0M33 1.4q2 -1.6 4 0'), '#8aa6ba', .8, .6], [b('M-2 -.4C16 -2.4 40 -3 52 -1'), '#8fd0dd', .9, 2.2], [b('M10 -8L13 -2M16 -9L19 -2.4M22 -10L25 -2.6M28 -10.4L31 -3M34 -10L37 -3M40 -10L43 -3'), '#1d3d52', .9, 1.8], [b('M46 -8C49 -3 49 3 46 8'), '#58798a', 1, 1.3]], bl: gore(20, -7, 40, 14, 10, 81, 2.8, 5.4, 0, 4, 0).map(q => [q[0], q[1] + bendAt(q[0], j, 62), ...q.slice(2)]) });
  R.push(0, bendAt(53, j, 62));
  R.add(ell(53, -1.8, 2.5), '#f6f2de', { sh: 0, no: 1, in: [[ell(53.4, -1.6, 1.3), '#0b0b10']] });
  R.pop();
}
function cat(R, P) {
  const L = CAT[P.look % 4], B = base(P, 12), a = P.a, col = P.col, ex = L.k == 'mask' ? L.s : L.c, sock = L.k == 'tux' ? L.b : ex;
  const leg = (n, hx) => {
    const [fx, fy, r] = B.foot(n, n ? -9 : 11);
    const fw = [...R.at(fx - 2, fy - 11), 1.5, 7];
    R.add(limb(hx, -30 + B.y, fx - .6, fy - 6, -3, 21, 8.8, 14), L.c, { sh: 3.4, dim: n ? 0 : .34, rim: n, seam: n ? 15 : 0, fur: 1, bl: 2.4, in: L.k == 'stripe' ? [['M-18 -22L-6 -20M-16 -15L-6 -14M4 -20L18 -21', L.s, .8, 2.2]] : L.k == 'mask' ? [['M-30 -14H30V0H-30Z', L.s]] : [] });
    R.push(fx, fy - 4.4, r).add('M-7 -4C-3 -7.4 5 -7 9.6 -3C12.6 -.6 12 4.4 9.6 4.4H-6.4C-9 3 -9 -2 -7 -4Z', sock, { sh: 2.4, dim: n ? 0 : .34, rim: n, rw: fw, bl: gore(-5, -4, 15, 7, 4, 82 + n, 1.8, 3.4, 1, 4, 0), in: [['M4 0V5M7.6 0V5', dk(sock, .5), .7, 1.1]] }).pop();
  };
  leg(0, 6);
  R.push(0, -22 + B.y, B.lean).push(0, 22);
  /* tail */
  { const s = Math.sin(P.t * 2 + (P.sd || 0)) * 4, w = Math.sin(P.t * 2 - 1) * 5, q = [[-9, -19], [-30, -15], [-46, -34 + s], [-34, -50 + s], [-25 + w, -62 + s], [-31 + w, -76 + s], [-40 + w, -76 + s]];
    const bz = (a, b, c, d, t) => { const u = 1 - t; return u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d };
    const p = tube(t => t < .5 ? [0, 1].map(i => bz(q[0][i], q[1][i], q[2][i], q[3][i], t * 2)) : [0, 1].map(i => bz(q[3][i], q[4][i], q[5][i], q[6][i], t * 2 - 1)), 9.4, 6.6);
    const c = L.k == 'mask' ? L.s : L.c, tl = L.k == 'stripe' ? [['M-50 -42L-28 -38M-46 -53L-24 -50M-44 -64L-20 -62M-36 -10L-30 -28M-24 -8L-20 -28', L.s, .9, 3]] : L.k == 'tux' ? [['M-60 -90H0V-64H-60Z', L.b]] : [];
    R.add(p, c, { sh: 2.6, rim: 1, fur: 1, in: tl }) }
  const f = P.d ? B.hand(12, -40) : [kf(a, [[0, 24], [.34, -25], [.42, 8], [.48, 34], [.66, 33], [1, 24]]), kf(a, [[0, -35], [.34, -55], [.42, -48], [.48, -44], [.66, -34], [1, -35]])];
  const fr = kf(a, [[0, -43], [.34, -146], [.5, 22], [.68, 30], [1, -43]]);
  R.add(limb(11, -52, f[0], f[1], 4, 10.4, 8), L.c, { sh: 2.6, dim: .32, in: L.k == 'mask' ? [['M16 -60H60V0H16Z', L.s]] : [] });
  R.add('M-14 -16C-21 -34 -16 -54 -6 -61C8 -65 17 -54 18.4 -38C19 -26 17 -16 10 -12C2 -8 -8 -10 -14 -16Z', L.c, { sh: 6, rim: 1, body: 1, bl: gore(-1, -50, 17, 34, 7, 85, 2.4, 5).concat(gore(-13, -34, 12, 16, 4, 86, 2.6, 5, 1.5, 4)), in: [[fur(64, -18, -60, 18, -12, 3.4, 61), dk(L.c, .4), .5, .55], [fur(34, -16, -60, 16, -20, 3.2, 63), lt(L.c, .4), .3, .55], ['M3 -13C-3 -28 0 -50 8 -60C18 -58 24 -40 20 -20C15 -8 7 -8 3 -13Z', L.b], ...(L.k == 'stripe' ? [['M-22 -50C-14 -50 -8 -46 -4 -42M-22 -40C-14 -40 -9 -36 -5 -32M-21 -30C-14 -30 -9 -27 -5 -23M-18 -20L-7 -17', L.s, .9, 3.2]] : []), [fur(30, 3, -54, 18, -16, 3.6, 67, 95), dk(L.b, .28), .5, .6]] });
  /* head */
  R.head();
  R.push(4, -81 + B.br * .6, -B.lean * .45 - (P.h || 0) * 10);
  const tw = Math.sin(P.t * 1.3 + (P.sd || 0)) > .93 ? -7 : 0;
  R.push(16, -16).add('M-8 -2C-4 -12 2 -20 8.6 -23C11 -14 11.4 -4 9 6Z', ex, { sh: 3, dim: .16, in: [['M-2 -2C1 -9 4 -14 7 -17C8.6 -10 8.6 -4 7.6 3Z', L.k == 'plain' ? '#5b3b4c' : '#d98a86']] }).pop();
  R.push(-12, -14, tw).add('M-9.6 7C-13 -6 -13 -16 -10 -24C-2 -21 6 -13 10 -5Z', ex, { sh: 3, rim: 1, in: [['M-6.6 3C-9 -5 -9.4 -12 -7.8 -18C-2 -15 3 -10 6 -4Z', L.k == 'plain' ? '#5b3b4c' : '#d98a86']] }).pop();
  R.add('M-22 3L-28 8L-21.6 10L-24 16L-15 15C-10 19 -3 20 4 20C14 20 21 17 24 10C28 2 27 -9 20 -15C12 -21 -10 -21 -17 -15C-22 -10 -24 -4 -22 3Z', L.c, { sh: 6, rim: 1, bl: gore(-18, -15, 42, 32, 9, 87, 2, 5, .3), in: [[fur(48, -22, -18, 26, 17, 3, 71, 110), dk(L.c, .4), .5, .55], [fur(24, -20, -20, 22, 4, 3, 73, 110), lt(L.c, .4), .32, .55], ...(L.k == 'stripe' ? [['M1 -22L2.6 -11M7 -22L7.6 -12M13 -21L12.6 -12', L.s, .95, 2.8], ['M-24 -5L-14 -3M-24 2L-15 2.6M-20 8L-13 7', L.s, .95, 2.6]] : []), ...(L.k == 'mask' ? [['M-4 -9C6 -16 22 -14 28 -6V16C18 22 2 20 -4 8Z', L.s, .9]] : []), ...(L.k == 'tux' ? [['M11 -9C13 -4 13 0 17 2C24 6 26 14 20 22H-1C-3 12 3 6 9 2C11 -1 10 -6 11 -9Z', L.b]] : [])] });
  if (L.k != 'mask') R.add('M3 9C5 3.6 11 3 14.4 4.4C18 3 23 4 24 8C24.6 14 19 17 14 17C8 17.4 2 15 3 9Z', L.k == 'plain' ? '#35333f' : L.b, { sh: 2, no: 1, nl: 1, hi: 0, bl: gore(4, 5, 18, 10, 5, 88, 1.4, 3, 0, 5, .8) });
  eye(R, 3.6, -1.6, 6.2, 6.2, { lid: .33, sl: 2.2, lc: L.k == 'mask' ? L.s : dk(L.c, .28), iris: L.e, white: lt(L.e, .35), slit: 1, blink: B.blink });
  eye(R, 19.4, -2.2, 4.6, 5.8, { lid: .33, sl: -2, lc: L.k == 'mask' ? L.s : dk(L.c, .28), iris: L.e, white: lt(L.e, .35), slit: 1, blink: B.blink, px: .5 });
  R.add('M11.6 5.6C13 4.4 16 4.4 17.4 5.4C16.8 8 15 8.8 14.4 8.8C13.4 8.6 12 7.6 11.6 5.6Z', L.k == 'plain' ? '#8f5e6e' : '#c65f63', { sh: 0, hi: .6, no: 1 });
  if (a > .15 && a < .72) R.add('M8 11C12 10 17 10 20 10.6C19.6 16 16 18.6 13.4 18.6C10.4 18.4 8.4 15 8 11Z', '#4a0f18', { sh: 0, hi: 0, no: 1, in: [[ell(14, 17.6, 4, 2.6), '#d4566a'], ['M9.6 10L11 14L12.6 10ZM16.4 10L17.8 13.6L19 10Z', '#fff']] });
  else R.line('M14.5 8.8V11C12 14 8 13.6 6 11.4M14.5 11C16.6 13.6 20 12.8 21.4 9.6', L.k == 'tux' || L.k == 'stripe' ? '#3a2018' : '#0b0b10', 1.4, { no: 1 }).add('M17.4 12.4L18.4 16L19.8 11.8Z', '#fff', { sh: 0, no: 1, lw: .8 });
  R.line('M2 9.6L-10 7.6M2 12L-9 13M23 8.6L33 5.6M23 11L33 11.6', '#f3eee4', .8, { no: 1, a: .75 });
  if (P.arm) { R.push(0, -17, -7).add('M-20 -19V-1C-12 6 12 6 20 -1V-19Z', '#2f6fae', { sh: 5, hi: .5, bl: gore(-18, -15, 36, 16, 7, 89, 2, 4.4, .4), in: [['M-22 -3C-12 4 12 4 22 -3V8H-22Z', '#b9c2cc'], ['M-22 -20C-12 -13 12 -13 22 -20V-15C12 -8 -12 -8 -22 -15Z', '#b9c2cc'], ['M-6 -7C0 -13 8 -12 12 -7C8 -2 0 -1 -6 -7ZM-6 -7L-12 -11V-3Z', '#f2f5f7']] }).add(ell(0, -19, 20, 6), '#d6dde4', { sh: 1.6, hi: .8, in: [[ell(0, -18.6, 16.6, 4.4), '#8b96a2'], [ell(0, -18, 15, 3.6), '#c6ced6']] }).push(-17, -21, -28).add(ell(-3, -11, 11.6, 12), '#cfd6dd', { sh: 3, hi: .8, in: [[ell(-3, -11, 8.4, 8.8), '#aab4be', 1, 1.6], [ell(-3, -13, 3, 4), '#7f8a95', 1, 1.8]] }).pop().pop() }
  if (P.champ) crown(R, 2, P.arm ? -42 : -17, -6, 1.08);
  R.pop(); R.headEnd();
  R.push(0, -2).add('M-13.4 -61C-6 -54.4 12 -54.4 19 -61.4C20 -59 19.8 -56.6 18.8 -54.6C12 -47 -6 -47 -13 -54C-14 -56 -14.2 -59 -13.4 -61Z', col, { bl: gore(-8, -58, 24, 7, 4, 160, 2.2, 4, 2.4, 3.6), sh: 2, hi: .6, ao: 1, in: [['M-13 -59.4C-5 -52.8 12 -52.8 19.4 -59.6M-13 -55.6C-5 -48.8 12 -48.8 19 -55.8', dk(col, .45), .7, .8]] });
  R.add(ell(-8, -54.4, 1.5) + ell(-1.6, -52, 1.5) + ell(17, -55.2, 1.4), '#f4d27a', { sh: 0, nl: 1, no: 1, hi: .6 });
  R.push(8.6, -51, Math.sin(P.t * 3 + (P.sd || 0)) * 9 + P.w * 10).add('M-5.6 5C-5.6 -.6 -3 -2.6 0 -2.6C3 -2.6 5.6 -.6 5.6 5C5.6 9 3 11 0 11C-3 11 -5.6 9 -5.6 5Z', '#efae2e', { sh: 2, hi: .9, mat: 'gold', ao: 1, bl: [[-1, 4, 2.6, 3.6, 165, 0]], in: [['M-6 3.4H6', '#8a5a12', .8, 1], [ell(0, 6.6, 1.3) + 'M-.6 6.6H.6V12H-.6Z', '#3a2208']] }).pop().pop();
  R.pop().pop();
  leg(1, -7);
  R.push(0, -22 + B.y, B.lean).push(0, 22);
  if (!P.d) { R.arms(); R.push(f[0], f[1], fr).push(-3, 0, 0, .92); fish(R, wob(P) * 7); R.drop(60, 4, 0, .3); R.drop(42, 8, 2, .8); R.add('M-3 -4.6C2 -6 8 -6 12 -6V6C8 6 2 6 -3 4.6Z', '#efe5cf', { sh: 2, in: [['M0 -7L5 7M5 -7L10 7M10 -7L15 7', '#8c6b45', .9, 1.4]] }).pop().pop(); R.armsEnd() }
  R.add(ell(f[0], f[1], 5.8, 5.4), sock, { sh: 2, dim: .15, root: [f[0] - 5, f[1] - 4, .5, 3.4], bl: [[f[0], f[1], 3.6, .2, 91, 0]] });
  const h = P.d ? B.hand(-8, -40) : [f[0] - Math.cos(fr * D2R) * 8 - 1, f[1] - Math.sin(fr * D2R) * 8];
  R.add(limb(-6, -48, h[0], h[1], P.d ? -5 : 6, 15, 8.8, 11), L.c, { sh: 3, rim: 1, seam: 0, ao: 1, fur: 1, bl: .5, in: L.k == 'stripe' ? [['M-14 -44L4 -42M-8 -36L12 -40', L.s, .9, 2.6]] : L.k == 'mask' ? [[`M4 -110H70V0H4Z`, L.s]] : [] });
  { const q = Math.hypot(h[0] + 8, h[1] + 42) || 1; R.hw = [...R.at(h[0] - (h[0] + 8) / q * 6, h[1] - (h[1] + 42) / q * 7), 1, 4.4] }
  R.push(h[0], h[1]).add('M-6 -4C-3 -7.4 5 -6.6 6.6 -1C7 4.6 2 7 -2.4 6.2C-7 5 -8 -1 -6 -4Z', sock, { sh: 2, hi: .4, rw: R.hw, bl: gore(-4, -4, 9, 8, 3, 92, 2, 3.6, 0, 3, 0), in: [['M1 -1V5M4 -1V4', dk(sock, .5), .7, 1.1]] }).pop();
  R.pop().pop();
}

/* ---------------------------------------------------------------- DUCK */
const DUK = [
  { n: 'Mallard', c: '#8f8f98', br: '#6b3d27', h: '#1e6b4a', ring: 1, w: '#6d6258', sp: '#3b62c9', bl: '#e6b62c', f: '#e8762a' },
  { n: 'Pekin', c: '#f1eee6', br: '#f7f4ec', h: '#f4f1e9', w: '#dedad0', sp: '#cfcabd', bl: '#ef8a2c', f: '#ef8a2c' },
  { n: 'Raven', c: '#2b2b36', br: '#33333f', h: '#24242d', w: '#1d1d26', sp: '#5a3fa0', bl: '#d8424d', f: '#d8424d' },
  { n: 'Golden', c: '#e2a92f', br: '#efc353', h: '#e9b43c', w: '#c0851f', sp: '#8f5b14', bl: '#e2652b', f: '#e2652b' }];
function mallet(R) {
  R.add(box(-12, -2.6, 46, 5.2, 2.4), '#7a4d2b', { sh: 1.8, hi: .5, in: [['M-12 0H6', '#2a1c14', 1, 6], ['M-9 -4L-5 4M-4 -4L0 4M1 -4L5 4', '#a98a63', .9, 1.2]] });
  R.add('M27 -17C32 -19 44 -19 49 -17V17C44 19 32 19 27 17Z', '#9c2f33', { sh: 4.4, hi: .55, in: [['M33 -18C34 -6 32 6 33 18M38 -19C37 -6 39 6 38 19M44 -19C45 -4 43 6 44 19', '#5e171c', .6, .7], [ell(38, 0, 5.4), '#efb544'], [ell(38, 0, 3.6), '#8a2429'], ['M38 -2.6V2.6M35.4 0H40.6', '#f0c86a', 1, 1],['M26 -10H51M26 10H51', '#7a2522', .9, 1.4], ['M30 -20V20', '#d86a5c', .4, 2.4]], bl: gore(27, -16, 21, 32, 9, 101, 3.4, 6.6, 0, 4, 0) });
  for (const y of [-19, 13]) R.add(box(25, y, 26, 6.6, 2.6), '#efae2e', { sh: 1.4, hi: .8, mat: 'gold', bl: gore(26, y, 24, 6, 5, 103 + (y > 0), 2.2, 4, .2, 4, 0) });
}
/* rows of little feathers */
const feath = (x0, y0, x1, y1, w, h) => { let d = ''; for (let y = y0, k = 0; y < y1; y += h, k++) for (let x = x0 + (k % 2) * w / 2; x < x1; x += w) d += `M${x} ${y}q${w * .1} ${h * .85} ${w / 2} ${h * .9}q${w * .4} ${-h * .05} ${w / 2} ${-h * .9}`; return d };
const SCALE = feath(-32, -46, 4, -14, 7, 5), SCALE2 = feath(4, -52, 30, -14, 5.4, 4.4);
function duck(R, P) {
  const L = DUK[P.look % 4], B = base(P, 10), a = P.a, col = P.col;
  const leg = (n, hx) => {
    const [fx, fy, r] = B.foot(n, n ? -6 : 10);
    R.add(limb(hx, -22 + B.y, fx, fy - 4, 2.4, 6.6, 4.8), L.f, { sh: 1.6, dim: n ? 0 : .3, bl: 2.6, in: [[`M${fx - 4} -6h8M${fx - 4} -8.6h8M${fx - 4} -11.2h8`, dk(L.f, .4), .6, .7]] });
    R.push(fx, fy - 3, r).add('M-4 -2.6C0 -4.6 5 -3.6 9 -1.4L17 1.4L13.6 3L-5 3C-6.6 1 -6 -1.4 -4 -2.6Z', L.f, { sh: 1.8, dim: n ? 0 : .3, hi: .5, bl: gore(-3, -3, 16, 5, 4, 105 + n, 1.6, 3, 1, 4, 0), in: [['M3 -2L11 2.4M0 0L6 3', dk(L.f, .4), .7, 1.1]] }).pop();
  };
  leg(0, 7); leg(1, -3);
  R.push(0, -20 + B.y, B.lean).push(0, 20);
  const f = P.d ? B.hand(16, 0) : [kf(a, [[0, 22], [.34, -14], [.42, 12], [.48, 36], [.66, 36], [1, 22]]), kf(a, [[0, -29], [.34, -66], [.42, -54], [.48, -46], [.66, -38], [1, -29]])], fr = kf(a, [[0, -14], [.34, -150], [.5, 20], [.68, 26], [1, -14]]);
  R.add('M-22 -44L-41 -57L-36 -47L-44 -46L-34 -39L-39 -35L-24 -30Z', L.w, { sh: 3, rim: 1 }).line('M-30 -50C-38 -58 -36 -66 -29 -64', L.sp, 3.2);
  R.add('M-32 -40C-29 -26 -24 -18 -12 -14C6 -9 24 -14 27.6 -32C29.6 -45 21 -55 9 -55C-3 -55 -10 -48 -20 -47C-26 -46 -30 -46 -32 -40Z', L.c, { sh: 7, rim: 1, body: 1, bl: gore(-22, -48, 46, 32, 12, 107, 2.4, 6), in: [[SCALE, dk(L.c, .34), .42, .7], ['M4 -58C-2 -44 0 -28 14 -16L36 -14V-60Z', L.br], [SCALE2, dk(L.br, .36), .6, .7]] });
  /* neck + head */
  const nx = 14 + B.lean * .1, ny = -81 + B.br * .7;
  R.add(limb(11, -46, nx, ny + 6, -3, 23, 17), L.h, { sh: 4, rim: 1, fur: 1, bl: gore(2, -78, 20, 20, 5, 108, 2.2, 4.4, .8) });
  if (L.ring) R.add('M1.6 -66C7 -62 17 -62 22.6 -66L22.4 -61C16 -57.6 7 -57.6 1.6 -61Z', '#f4f1e8', { sh: 1.4, no: 1 });
  R.head();
  R.push(nx, ny, -B.lean * .55 - (P.h || 0) * 14);
  const op = clamp(kf(a, [[0, 0], [.24, 1], [.7, 1], [1, 0]]) + (P.h || 0), 0, 1);
  R.add('M-7 -14L-15 -21L-6 -20L-9 -27L0 -21L3 -14Z', L.h, { sh: 2, rim: 1 });
  R.push(9, 5, op * 24).add('M0 -2C8 -1 16 0 23 -1C22 4.6 14 6.6 7 5.6C3 5 0 3 0 -2Z', dk(L.bl, .24), { sh: 1.4, in: op > .1 ? [['M4 -2C10 0 16 0 20 -1V1C14 3 8 3 4 1Z', '#d4566a']] : [] }).pop();
  R.add('M-17 0C-18 -12 -9 -18.6 1 -18.6C11 -18.6 17 -11 17 -2C17 8 10 14 0 14C-10 14 -16.4 9 -17 0Z', L.h, { sh: 5.4, rim: 1, root: [-2, 16, 2, 10], bl: gore(-13, -15, 27, 26, 8, 109, 1.8, 4.6, .3), in: [...(L.ring ? [['M-14 -8C-6 -20 8 -18 12 -11C2 -13 -6 -8 -13 2Z', '#4fd39a', .45], ['M-12 -6C-6 -14 2 -15 8 -13C0 -12 -6 -7 -11 0Z', '#7a7bf0', .4]] : []), [fur(44, -15, -16, 15, 13, 2.4, 81, 100), dk(L.h, .4), .5, .55], [fur(20, -13, -17, 14, 2, 2.4, 83, 100), lt(L.h, .4), .35, .5]] });
  R.push(9, 2, -op * 9).add('M-1 -4C5 -8.6 11 -5 17 -3C24 -1 31 -1.6 33.4 1.4C33 5.4 24 7 16 6.4C8 6 0 6.4 -2 2.4C-2.6 0 -2 -3 -1 -4Z', L.bl, { sh: 2.6, hi: .7, bl: gore(6, -3, 25, 8, 6, 110, 1.6, 3.4, 0, 5, .6), in: [['M0 4C10 3 22 4.4 33 2.4', dk(L.bl, .45), .8, 1.3], [ell(10.4, -2, 1.5, .9), dk(L.bl, .6)]] }).pop();
  eye(R, 1, -4.6, 5.4, 5.4, { lid: .44, sl: 1.6, lc: dk(L.h, .22), iris: '#0d0d12', blink: B.blink, px: 1.8 });
  eye(R, 13, -6.4, 3.4, 4.8, { lid: .44, sl: -1.4, lc: dk(L.h, .22), iris: '#0d0d12', blink: B.blink, px: .8 });
  if (P.champ) crown(R, 0, -17, -6, .98);
  R.pop(); R.headEnd();
  R.add('M-2.4 -59C5 -54 18 -54 25.4 -59.4L25.6 -54.6C18 -49 5 -49 -2.6 -54Z', dk(col, .22), { sh: 1.8, hi: .5, ao: 1 });
  R.push(18, -52.6, -4 + Math.sin(P.t * 2.4 + (P.sd || 0)) * 2 + P.w * 4);
  for (const m of [-1, 1]) R.add(`M0 -2.6C${m * 4} -6 ${m * 9} -8.6 ${m * 13} -8C${m * 14.8} -3 ${m * 14.8} 3 ${m * 13} 8C${m * 9} 8.6 ${m * 4} 6 0 2.6Z`, col, { sh: 2.4, hi: .6, ao: 1, mat: 'silk', bl: [[m * 8, 1, 3, 2.6, 161 + m, .4]], in: [[`M${m * 3} -1.4L${m * 10} -4.4M${m * 3} 1.4L${m * 10} 4.4`, dk(col, .5), .8, 1.1]] });
  R.add(box(-3.4, -4, 6.8, 8, 2.6), lt(col, .12), { sh: 1.4, hi: .7, in: [['M-1 -4V4M1.4 -4V4', dk(col, .45), .6, .7]] }).pop();
  if (P.arm) { const c = []; for (let i = 0; i < 4; i++) { const x = -30 + i * 19; c.push([`M${x} -46L${x + 9} -46L${x + 11} -10L${x + 1} -10Z`, '#d6343f']) } R.add('M-37 -28C-37 -40 -14 -43 0 -42C18 -42 36 -39 36 -29C36 -17 16 -13 0 -13C-17 -13 -37 -17 -37 -28Z', '#f4f1ea', { sh: 5, hi: .8, rim: 0, bl: gore(-32, -40, 64, 24, 11, 111, 2.4, 5.4), in: c }) }
  R.pop().pop();
  R.push(0, -20 + B.y, B.lean).push(0, 20);
  if (!P.d) { R.arms(); R.push(f[0], f[1], fr, .86); mallet(R); R.drop(47, 17, 0, .3); R.drop(32, 18, 2, .75); R.pop(); R.armsEnd() }
  /* the wing is the arm */
  { const t = P.d ? B.hand(-1, 0) : f, dx = t[0] + 7, dy = t[1] + 42, an = Math.atan2(dy, dx) / D2R, k = clamp(Math.hypot(dx, dy) / 32, .82, 1.45);
    R.push(-7, -42, an).push(0, 0, 0, k, 1);
    R.add('M-8 -7C-2 -12 12 -11 22 -6.4C28 -4 34 -2 35 1C34 4 30 4.6 28 4.4C28 8 23 9.4 20 8.6C18 12 12 12.4 9 11C2 13 -8 10 -10 3C-11 -2 -10 -5 -8 -7Z', L.w, { sh: 4, rim: 1, hi: .42, ao: 1, root: [-6, -1, .5, 7], bl: gore(2, -7, 30, 15, 8, 112, 2.2, 4.8, .2, 5, 0), in: [['M12 8.6C18 6 26 2 33 1M10 5C18 3 26 0 31 -2M13 -2C19 -3 25 -4 30 -4', dk(L.w, .4), .7, .7], ['M16 -8L26 -4L24 8L12 9Z', L.sp], ['M15 -9L11 11M27 -5L23 10', '#f4f1e8', L.ring ? .95 : .3, 1.6], ['M-4 -3C2 -6 8 -5 11 -3M-5 3C1 0 7 1 10 3', dk(L.w, .35), .8, 1.2]] }).pop().pop() }
  R.pop().pop();
}

/* ---------------------------------------------------------------- SKELETON */
const SKE = [
  { n: 'Reaper', c: '#e6dcc3', e: '#54d8ff' }, { n: 'Ember', c: '#d3bfa0', e: '#ff8a2e' }, { n: 'Frost', c: '#dfe9ee', e: '#b48cff' }, { n: 'Plague', c: '#cfd1ab', e: '#8dff5a' }];
function skeleton(R, P) {
  const L = SKE[P.look % 4], B = base(P, 13), a = P.a, col = P.col, bone = L.c, dc = dk(col, .5), cr = dk(bone, .5);
  const bn = (x1, y1, x2, y2, b, w, dim, sm, bf = 2.4) => R.add(limb(x1, y1, x2, y2, b, w + 2.2, w + 1.8, 0, 'bone'), bone, { sh: 1.7, dim, hi: .55, seam: sm || 0, bl: sm ? bf : null });
  const leg = (n, hx) => {
    const [fx, fy, r] = B.foot(n, n ? -10 : 12), hy = -36 + B.y, d = n ? 0 : .36, k = mid(hx, hy, fx, fy - 6, -4.6);
    bn(hx, hy, k[0], k[1], 0, 5.4, d); bn(k[0], k[1], fx, fy - 6, 0, 5, d, 6);
    const fw = [...R.at(fx, fy - 8), 1, 5];
    R.push(fx, fy - 4, r).add('M-6 -2C-4 -5 2 -5 6 -2.6L13 .4C14.6 2 14 4 13 4H-5C-7.4 3 -7.4 0 -6 -2Z', bone, { sh: 2, rw: fw, dim: d, hi: .5, bl: gore(-5, -4, 17, 7, 4, 121 + n, 1.6, 3.2, 1, 4, 0), in: [['M5 0L4 5M9 1L8.4 5', cr, .9, 1.2]] }).pop();
  };
  const sw = Math.sin(P.t * 2 + (P.sd || 0)) * 2.4 + P.w * 9 + B.lean * .3;
  R.push(0, -36 + B.y, B.lean).push(0, 36);
  R.add(`M-13 -74C-24 -56 -26 -38 ${-31 - sw} -12L${-25 - sw} -17L${-23 - sw} -5L${-17 - sw} -14L${-12 - sw * .8} -3L${-7 - sw * .6} -13L${-1 - sw * .5} -5L${3 - sw * .3} -15L${9 - sw * .2} -9L12 -40L12 -72Z`, dc, { sh: 6, rim: 1, mat: 'silk', bl: gore(-26, -60, 36, 50, 8, 123, 3, 6.4, 1.4), in: [[`M${-32 - sw} -20L${-25 - sw} -24L${-22 - sw} -14L${-17 - sw} -21L${-12 - sw * .8} -11L${-7 - sw * .6} -20L${-1 - sw * .5} -12L${3 - sw * .3} -22L${10 - sw * .2} -16`, '#efb544', .9, 1], [`M-17 -60C-22 -44 -23 -30 -27 -16M1 -62C-2 -44 -3 -30 -5 -14`, lt(col, .1), .35, 1.2], ['M-14 -66C-20 -46 -20 -30 -24 -10M-6 -66C-9 -44 -10 -30 -12 -8M4 -60C2 -44 2 -30 1 -10', dk(col, .74), .8, 2]] });
  R.pop().pop();
  leg(0, 5);
  R.push(0, -36 + B.y, B.lean).push(0, 36);
  const f = P.d ? B.hand(12, -50) : [kf(a, [[0, 21], [.34, -27], [.42, 8], [.48, 36], [.66, 35], [1, 21]]), kf(a, [[0, -48], [.34, -63], [.42, -58], [.48, -54], [.66, -42], [1, -48]])], fr = kf(a, [[0, -47], [.34, -142], [.5, 22], [.68, 30], [1, -47]]);
  { const e = mid(11, -66, f[0], f[1], 5); bn(11, -66, e[0], e[1], 0, 4.8, .32); bn(e[0], e[1], f[0], f[1], 0, 4.6, .32, 5, .6) }
  /* spine, hips, ribs */
  R.add('M-3 -58H4L4 -36H-3Z', bone, { sh: 1.6, in: [['M-5 -54H6M-5 -49H6M-5 -44H6M-5 -39H6', cr, 1, 1.8]] });
  R.add('M-11 -42C-13 -35 -7 -31 -3 -33C-1 -30 3 -30 5 -33C10 -31 14 -36 12 -42C7 -44 4 -40 1 -39.6C-3 -40 -7 -44 -11 -42Z', bone, { sh: 2.6, hi: .5, bl: gore(-9, -42, 20, 9, 4, 124, 2, 3.6, 1), in: [[ell(-6, -37, 2.2, 1.8), '#17141c'], [ell(7, -37, 2.2, 1.8), '#17141c']] });
  R.add('M-13 -70C-16 -62 -14 -52 -8 -49C0 -46 10 -47 14 -52C18 -58 17 -66 14 -71C6 -75 -6 -75 -13 -70Z', '#15121b', { sh: 0, hi: 0, flat: 1, bl: gore(-11, -70, 24, 20, 9, 125, 1.8, 4.4, 0, 6, 1.6), in: [['M-16 -67C-6 -62 8 -62 18 -67', bone, 1, 4], ['M-16 -60.6C-6 -55.6 8 -55.6 18 -60.6', bone, 1, 3.8], ['M-14 -54.6C-5 -50 8 -50 16 -54.6', bone, 1, 3.6], ['M2 -74V-52', bone, 1, 5.4], ['M-16 -65.4C-6 -60.4 8 -60.4 18 -65.4M-16 -59C-6 -54 8 -54 18 -59', cr, .8, 1]] });
  R.glow(3, -61, 15, L.e, .28);
  R.pop().pop(); leg(1, -5); R.push(0, -36 + B.y, B.lean).push(0, 36);
  /* head in its hood */
  const op = clamp(kf(a, [[0, 0], [.24, 1], [.7, 1], [1, 0]]) + (P.h || 0) + (P.d ? Math.abs(Math.sin(P.t * 8)) * .6 : 0), 0, 1);
  R.head();
  R.push(3, -91 + B.br * .6, -B.lean * .45 - (P.h || 0) * 14);
  R.add('M-14 18C-27 8 -27 -17 -14 -27C-6 -34 9 -33 17 -28C22 -24 24 -18 23.4 -12C12 -22 -4 -20 -8 -4C-9 6 -4 14 4 19C-2 23 -9 22 -14 18Z', dk(col, .3), { sh: 6, rim: 1, hi: .45, mat: 'silk', bl: gore(-22, -28, 38, 46, 7, 128, 2.4, 5, 1.4), in: [['M4 17C-2 12 -6 5 -5.6 -4C-2 -18 12 -21 22.6 -11', '#efb544', 1, 1.1], ['M-18 -12C-22 0 -18 10 -12 17M-10 -26C-17 -18 -17 -6 -14 4', dk(col, .62), .8, 1.7]] });
  R.push(4, 9, op * 16).add('M-3 -1C3 3 12 3 16 -1L15.6 6C12 11 3 11 -1 7Z', bone, { sh: 2, hi: .4, bl: gore(-1, 0, 16, 8, 4, 127, 1.6, 3, .5, 5, .5), in: [['M1 2V6M4.4 3V7M8 3V7M11.6 2.6V6.4', cr, 1, 1.2]] }).pop();
  R.add('M-12 -4C-13 -17 -4 -22.6 6 -22.6C17 -22.6 23.4 -15 22.4 -4C22 1 19.6 3 19.6 6L19 11C13 13.4 5 13.4 .6 11.4L-.4 6C-7 6 -11.6 2 -12 -4Z', bone, { sh: 5.4, hi: .55, bl: gore(-9, -20, 29, 29, 9, 126, 1.6, 4.2, .2), in: [['M2 7.4V13M5.6 8V14M9.4 8.2V14M13 8V14M16.4 7.4V13', cr, 1, 1.3], ['M-1 7C6 8.6 14 8.6 20 7', cr, .8, 1.1], ['M-6 -14L-2 -11L-4 -7L0 -5', cr, .8, 1.2], ['M12.4 .6L14.8 5.4L10.6 5Z', '#15121b'], [ell(4.4, -4.6, 6, 5.8), '#120f18'], [ell(17.4, -5, 4.2, 5.4), '#120f18'], ['M-3 -12L11 -7.4L11 -10.4L-2 -15ZM13.6 -7.8L23 -11.4V-15L13 -10.6Z', cr, .55]] });
  if (!B.blink) { R.add(ell(5.6, -4, 2.3, 2.5), L.e, { sh: 0, flat: 1, hi: 0, no: 1, nl: 1 }).add(ell(17.8, -4.4, 1.8, 2.3), L.e, { sh: 0, flat: 1, hi: 0, no: 1, nl: 1 }).add(ell(5.8, -4.2, 1, 1.1), '#fff', { sh: 0, hi: 0, no: 1, nl: 1 }).add(ell(17.8, -4.6, .8, 1), '#fff', { sh: 0, hi: 0, no: 1, nl: 1 }).glow(5.6, -4, 12, L.e, .85).glow(17.8, -4.4, 10, L.e, .8) }
  if (P.arm) R.push(4, -13, -9).add('M-21 7L-15.6 -21C-6 -25 8 -25 17 -21L23 7C12 13 -9 13 -21 7Z', '#8c95a1', { sh: 6, hi: .7, bl: gore(-17, -22, 34, 28, 8, 129, 2, 5, .2), rim: 1, mat: 'steel', in: [['M-20 -1C-8 5 11 5 23 -1M-18 -10C-7 -5 9 -5 20 -10', '#5b636e', .9, 1.4], ['M-24 5C-9 12 12 12 26 5', '#c8d0d9', 1, 3], ['M8 -26L4 12', '#dfe6ee', .5, 4], ['M-10 -14C-6 -10 -9 -4 -13 -3Z', '#8a5a34', .7]] }).add('M-15.6 -21C-10 -27 12 -27 17 -21C8 -17.6 -7 -17.6 -15.6 -21Z', '#6c7580', { sh: 1.4 }).pop();
  if (P.champ) crown(R, 1, P.arm ? -35 : -28, -6, 1.02);
  R.pop(); R.headEnd();
  R.add('M-18 -66C-18 -74 -13 -79 -5 -78C-1 -77 0 -74.6 -1.6 -72C-5 -66 -9 -60 -13 -56C-17 -58 -18.4 -62 -18 -66Z', dk(col, .1), { sh: 3, hi: .45, rim: 1, mat: 'silk', bl: gore(-14, -74, 12, 14, 4, 163, 2.2, 4, 2.4, 3.6), in: [['M-1 -75C-4 -67 -8 -61 -12 -56', '#efb544', 1, 1.5], ['M-9 -76C-13 -71 -14 -65 -14 -60', dk(col, .6), .7, 1.2]] });
  R.add('M10 -77C16 -77 19 -73 18.6 -67C18 -63 16.6 -60 15 -58C13 -62 10.6 -67 9 -72Z', dk(col, .26), { sh: 2, hi: .4, mat: 'silk', in: [['M9.6 -76C11 -69 13 -63 15 -58', '#efb544', 1, 1.3]] });
  R.line('M-5 -69C-1 -62 7 -62 11.4 -69', '#8a5a12', 2.2).line('M-5 -69C-1 -62 7 -62 11.4 -69', '#f6cf6a', 1.1, { no: 1 }); pin(R, -5, -69.4, 2.3); pin(R, 11.6, -69.4, 1.9);
  R.add('M3 -65.4L6.4 -61L3 -55.6L-.4 -61Z', L.e, { sh: 1, hi: .9 }).glow(3, -61, 8, L.e, .6);
  if (!P.d) {
    R.arms(); R.push(f[0], f[1], fr).add(box(-20, -2.4, 62, 4.8, 2.2), '#5a3b28', { sh: 1.8, hi: .5, in: [['M-14 -4L-10 4M-8 -4L-4 4M-2 -4L2 4M4 -4L8 4', '#b7925f', .9, 1.4]] });
    R.add('M31 -19L49 -19L52 -13L50 13L46 19L33 19L30 12L29 -12Z', '#6f7683', { sh: 5, hi: .7, mat: 'steel', bl: gore(31, -17, 19, 34, 10, 130, 3, 6, 0, 4, 0), in: [['M33 -16L46 -16L48.6 -12L47 11L44 16L34 16L32.6 11L31.6 -11Z', '#efb544', .9, .9], ['M40 -20V20', '#4b515d', .7, 1.4], [ell(40, 0, 5, 5.4), '#3b404a'], [ell(40, 0, 2.6), L.e], ['M33 -14L37 -10M46 9L49 13M34 12L37 8', '#a4acb9', .9, 1.3]] }).glow(40, 0, 11, L.e, .7); R.drop(48, 17, 0, .3); R.drop(35, 19, 2, .8); R.pop(); R.armsEnd();
  }
  R.add(ell(f[0], f[1], 4.8, 4.6), bone, { sh: 1.8, dim: .16 });
  const h = P.d ? B.hand(-8, -50) : [f[0] - Math.cos(fr * D2R) * 13, f[1] - Math.sin(fr * D2R) * 13], e = mid(-10, -66, h[0], h[1], P.d ? -5 : 7);
  bn(-10, -66, e[0], e[1], 0, 5.4, 0); bn(e[0], e[1], h[0], h[1], 0, 5, 0, 6, .3); R.hw = [...R.at(h[0] - (h[0] - e[0]) * .25, h[1] - (h[1] - e[1]) * .25), 1, 6];
  R.push(-10, -68, 10).add('M-9 5C-11 -5 -4 -10 3 -8C9 -6 10 1 8 6C2 3 -4 3 -9 5Z', '#5f6673', { sh: 2.6, hi: .7, rim: 1, ao: 0, mat: 'steel', in: [['M-9 3.4C-4 1.6 2 1.6 8 4.4', '#efb544', 1, 1.1], ['M-8 -1C-2 -4 4 -4 9 0', '#363b45', .9, 1.3]] }).pop();
  R.push(h[0], h[1]).add('M-5 -4C-1 -6.4 5 -5 5.6 -.4C5.6 4 1 6 -3 5C-6.4 4 -7 -2 -5 -4Z', bone, { sh: 1.8, rw: R.hw, hi: .5, bl: gore(-4, -4, 9, 8, 3, 132, 1.8, 3.2, 0, 3, 0), in: [['M-1 -4V3M2.6 -4V3', cr, 1, 1.2]] }).pop();
  R.pop().pop();
}

/* ---------------------------------------------------------------- PAPER BAG */
const BAG = [
  { n: 'Kraft', c: '#bd8d58', s: '#8d6238', p: 'tape', e: '#fff3cf' }, { n: 'Blackout', c: '#33323b', s: '#212028', p: 'x', e: '#ff5d5d' }, { n: 'Takeout', c: '#e4dccb', s: '#b5ab96', p: 'smile', e: '#ffd24a' }, { n: 'Popcorn', c: '#e9e1d2', s: '#b7aa98', p: 'stripe', e: '#8fe3ff' }];
function bag(R, P) {
  const L = BAG[P.look % 4], B = base(P, 12), a = P.a, col = P.col, cr = dk(L.c, .34);
  const leg = (n, hx) => {
    const [fx, fy, r] = B.foot(n, n ? -10 : 13), d = n ? 0 : .34;
    R.add(limb(hx, -33 + B.y, fx - 1, fy - 10.4, -2.4, 13.4, 11.6, 11.8), '#39435c', { sh: 3, dim: d, rim: n, fold: 1, bl: 2.4, in: [[`M${fx - 12} ${fy - 9.4}H${fx + 12}V${fy + 2}H${fx - 12}Z`, '#61709a'], [`M${fx - 12} ${fy - 8.6}H${fx + 12}`, '#c98f3d', .9, .6]] });
    R.push(fx, fy - 7, r).add('M-7 -6C-3 -8 3 -8 5 -6C6 -2 9 -1 13 .4C16.4 2 15.6 7 15.6 7L-7.4 7C-8.4 2 -8 -3 -7 -6Z', col, { sh: 2.6, dim: d, rim: 0, hi: .5, bl: gore(-5, -5, 19, 10, 5, 141 + n, 2, 3.8, 1, 4, 0), in: [['M-10 3.4H20V9H-10Z', '#f3efe6'], ['M9 -2C12 -1 16 1 17 6H8Z', '#f3efe6'], ['M1 -5L6 -3.4M1.4 -2L8 -.4', '#fff', .95, 1.4]] }).pop();
  };
  leg(0, 7); leg(1, -6);
  R.push(0, -28 + B.y, B.lean).push(0, 28);
  const sk = kf(a, [[0, 0], [.34, -4], [.48, 6], [1, 0]]), f = P.d ? B.hand(16, -48) : [kf(a, [[0, 28], [.34, -15], [.42, 18], [.48, 42], [.66, 40], [1, 28]]), kf(a, [[0, -40], [.18, -36], [.34, -50], [.42, -36], [.48, -52], [.66, -47], [1, -40]])];
  R.add(limb(20, -56, f[0], f[1], 5, 8, 6.8), '#2a2a33', { sh: 2, dim: .25 });
  /* side, front, top */
  R.add(`M-14 -26L-19 -24L-22 -28L-26 -25L${-30 + sk * .3} -30L${-31 + sk} -92L${-20 + sk} -99Z`, L.s, { sh: 5, rim: 1, bl: gore(-29, -88, 9, 56, 4, 143, 2.6, 5, 1.5), in: [[`M-24 -28L${-25 + sk} -96`, dk(L.s, .4), .9, 1.5], ['M-30 -60L-24 -52L-20 -58', lt(L.s, .2), .6, 1.2]] });
  const pr = { tape: [['M-20 -46L-4 -38L-6 -33L-22 -41Z', '#e5d9b8', .9]], x: [['M-13 -44L-5 -36M-5 -44L-13 -36', '#ff5d5d', .85, 2.4]], smile: [['M-8 -42C0 -33 12 -33 18 -42', '#cf3b35', .95, 2.6]], stripe: [-15, -3, 9, 21].map(x => [`M${x} -20L${x - 1 + sk} -104H${x + 5 + sk}L${x + 6} -20Z`, '#c8353d', .95]) }[L.p];
  R.add(`M-17 -28L${-20 + sk} -97L${25 + sk} -99L28 -30L24 -26L19 -30L14 -25L9 -30L4 -25L-1 -29.6L-6 -24.6L-11 -29Z`, L.c, { sh: 7, hi: .5, body: 1, bl: gore(-14, -92, 38, 60, 14, 145, 2.8, 7.4), in: [...pr, [fur(70, -18, -96, 26, -30, 3, 91, 8), cr, .3, .5], ['M-18 -60L-2 -56L12 -62L26 -57M-19 -78L-8 -74M8 -34L14 -46L10 -54', lt(L.c, .5), .3, .8], ['M-16 -86L-9 -78L-14 -70M-6 -30L0 -40L-4 -48M24 -88L19 -82L24 -74M20 -30L16 -42L22 -50', cr, .5, 1.2], ['M-15 -85L-8 -77M-5 -31L1 -41M23 -87L18 -81', lt(L.c, .4), .6, 1], [`M-22 -92H30`, cr, .35, 1.2]] });
  R.add(`M${-31 + sk} -92L${-20 + sk} -97.6L${25 + sk} -99.4L${15 + sk} -105L${-19 + sk} -104Z`, lt(L.c, .16), { sh: 1.6, hi: .6, in: [[`M${-24 + sk} -98L${20 + sk} -102`, cr, .6, 1.2]] });
  if (P.arm) { const c = []; for (let r = 0; r < 4; r++) for (let i = 0; i < 9; i++) { const x = -31 + i * 7.6 + (r % 2) * 3.8, y = -53 + r * 7.2; c.push([ell(x, y, 3.2), '#ffffff', .34], [ell(x + .9, y - 1, 1.1), '#ffffff', .95]) } R.add('M-34 -58C-14 -53 12 -54 31 -59L33 -29C14 -23 -14 -23 -33 -28Z', '#8fb0c6', { sh: 4, hi: .8, bl: gore(-28, -55, 58, 24, 9, 146, 2.4, 5.4), in: [...c, ['M-36 -44H36V-37H-36Z', '#d9b878', .95], [box(6, -47, 24, 13, 1.5), '#c93636'], ['M9 -42.6H27M9 -38.4H22', '#fff', 1, 2]] }) }
  /* cut-out face */
  R.push(sk * .7, 0);
  const g = B.blink ? .12 : 1, eo = { sh: 0, flat: 1, hi: 0, no: 1, ln: dk(L.c, .5), lw: 1.5 };
  R.add('M-6 -80L8 -74.6L6.6 -64L-1 -61.6L-7 -67Z', '#0e0c13', eo).add('M14.4 -75L24.4 -80.6L25 -68L20 -62L13.6 -65Z', '#0e0c13', eo);
  R.push(1, -69.6, 0, 1, g).add(ell(1.4, 0, 3.4, 3.8), L.e, { sh: 0, flat: 1, hi: 0, no: 1, nl: 1 }).add(ell(2.6, .2, 1.3, 1.7), '#0e0c13', { sh: 0, flat: 1, hi: 0, no: 1, nl: 1 }).pop();
  R.push(19, -69.8, 0, 1, g).add(ell(1, 0, 2.9, 3.6), L.e, { sh: 0, flat: 1, hi: 0, no: 1, nl: 1 }).add(ell(2, .2, 1.1, 1.6), '#0e0c13', { sh: 0, flat: 1, hi: 0, no: 1, nl: 1 }).pop();
  if (g == 1) R.glow(2, -69.6, 11, L.e, .45).glow(20, -69.8, 10, L.e, .42);
  const op = clamp(kf(a, [[0, 0], [.24, 1], [.7, 1], [1, 0]]) + (P.h || 0), 0, 1) * 5;
  R.add(`M-4 -56L1 -${53 + 0}L5 -56.6L9 -53L14 -57L18 -53.6L23 -58L21 ${-50 + op}L16.6 ${-47.4 + op}L13 ${-50 + op}L9 ${-46.6 + op}L5 ${-49.6 + op}L1 ${-47.6 + op}Z`, '#0e0c13', eo);
  R.pop();
  /* headphones in the viewer's colour */
  R.push(sk, 0).add('M22.6 -86C25 -87.4 30 -86 30.6 -80C31 -73 29 -68.4 25.6 -68C23.6 -72 22.8 -80 22.6 -86Z', dk(col, .3), { sh: 1.6, hi: .5 });
  R.add('M-29.6 -82C-31 -100 -20 -110.6 -2 -111.4C16 -112 28 -103 29.6 -85L25.4 -84C23.6 -98 14 -105.6 -2 -105.2C-17 -104.8 -25.4 -97 -24.4 -82Z', col, { sh: 2, hi: .7, rim: 1, bl: gore(-22, -108, 40, 6, 4, 164, 2, 3.6, 2.4, 3), in: [['M-14 -106C-6 -109 8 -109 16 -105', '#1d1c24', .9, 2.6]] });
  R.add('M-30 -86C-26 -89.6 -20 -88 -18.6 -82C-17.4 -75 -18.6 -68 -22 -65.6C-26.4 -64 -31 -67 -32 -74C-32.6 -79 -32 -83.6 -30 -86Z', '#1f1e26', { sh: 2, hi: .4, ao: 1 });
  R.add(ell(-27.4, -76.4, 6.6, 9.2), col, { sh: 2.6, hi: .7, rim: 1, bl: [[-28, -76, 4, 2.6, 166, .5]], in: [[ell(-27.6, -76.4, 3.8, 5.8), dk(col, .4), .9, 1.1], [ell(-27.6, -76.4, 1.6, 2.4), lt(col, .5), .9]] }).pop();
  if (P.champ) crown(R, -2 + sk, -106, -4, 1.12);
  R.pop().pop();
  R.push(0, -28 + B.y, B.lean).push(0, 28);
  const h = P.d ? B.hand(-14, -46) : [kf(a, [[0, 17], [.34, -27], [.42, 8], [.48, 37], [.66, 36], [1, 17]]), kf(a, [[0, -36], [.18, -33], [.34, -46], [.42, -33], [.48, -48], [.66, -43], [1, -36]]) + B.br * .5], br = kf(a, [[0, -52], [.34, -152], [.5, 8], [.68, 14], [1, -52]]);
  if (!P.d) { R.push(h[0], h[1], br);
    for (const [x, y, q] of [[42, -5, -100], [50, -6, -80], [46, 5, 95], [54, 5, 75]]) R.push(x, y, q).add('M0 -1.3L9 -.6L9 .6L0 1.3Z', '#c6ced8', { sh: .6, hi: .8 }).pop();
    R.add('M-12 -2.6C6 -3 22 -5 36 -6.6C50 -8 60 -7 61 0C60 7 50 8 36 6.6C22 5 6 3 -12 2.6Z', '#b97a3c', { sh: 2.6, hi: .8, mat: 'silk', in: [['M-14 -8H12V8H-14Z', '#23222a'], ['M-9 -4L-5 4M-3 -4L1 4M3 -4L7 4M8 -5L12 5', '#6b6977', .9, 1.2], ['M18 -1C32 -2 46 -3 60 -1M24 2C36 2 46 3 58 3', '#8a5a2c', .6, 1.1]], bl: gore(30, -5, 30, 10, 10, 147, 2.8, 5.2, 0, 4, 0) }).add(ell(-12, 0, 2.8, 4), '#23222a', { sh: 1 }); R.drop(57, 6, 0, .3); R.drop(44, 7, 2, .8); R.pop() }
  R.add('M-21 -60L-17 -64.4L-13 -62.4L-9 -64L-8 -58L-6 -54.6L-9.6 -51L-13 -49.4L-16.4 -51.4L-20.6 -50.4L-20 -55Z', '#0e0c13', { sh: 0, flat: 1, hi: 0, no: 1, ln: lt(L.c, .3), lw: 1.3 });
  R.add(limb(-13.4, -56.6, h[0], h[1], P.d ? -6 : 8, 9, 8, 8.4), '#2a2a33', { sh: 2.4, rim: 1, seam: 7, ao: 1, fold: 1, bl: .6 });
  for (const q of [f, h]) R.push(q[0], q[1]).add('M-6 -5C-1 -8 6 -6 6.8 -.4C7 5 2 7.4 -3 6.4C-7.6 5.4 -8 -3 -6 -5Z', '#eee9dd', { sh: 2.2, hi: .6, ao: 0, bl: gore(-4, -4, 9, 9, 4, 148, 2, 3.8, 0, 4, 0), in: [['M0 -4V3M3.6 -4V2.6', '#8f8a7e', .9, 1.2]] }).pop();
  R.pop().pop();
}

/* ---------------------------------------------------------------- RABBIT */
const RAB = [
  { n: 'Snow', c: '#e6e3df', b: '#fbf8f2', i: '#e79fa4', e: '#c8405c' },
  { n: 'Cocoa', c: '#8d5d3b', b: '#ecd6b4', i: '#d58f80', e: '#7a4420', fold: 1 },
  { n: 'Ash', c: '#7d828e', b: '#e6e7e9', i: '#dc9ea0', e: '#4f9bd8' },
  { n: 'Midnight', c: '#2c2a35', b: '#514c5c', i: '#94607a', e: '#ffb43a', lop: 1 }];
function carrot(R) {
  for (const [q, l, c] of [[-34, 25, '#3f8a35'], [30, 24, '#3f8a35'], [-14, 31, '#5aa845'], [12, 29, '#4c9a3d']]) R.push(56, 0, q).add(`M-2 -2C${l * .3} -8 ${l * .5} -4 ${l * .62} -7C${l * .75} -5 ${l * .9} -3 ${l} 0C${l * .9} 3 ${l * .75} 5 ${l * .62} 7C${l * .5} 4 ${l * .3} 8 -2 2Z`, c, { sh: 1.6, hi: .5, in: [[`M0 0H${l - 3}M${l * .35} 0L${l * .5} -5M${l * .35} 0L${l * .5} 5M${l * .6} 0L${l * .74} -4M${l * .6} 0L${l * .74} 4`, dk(c, .4), .8, .8]] }).pop();
  R.add('M-10 -2.6C8 -6 28 -12.6 47 -13.4C57 -13.6 61 -7 61 0C61 7 57 13.6 47 13.4C28 12.6 8 6 -10 2.6Z', '#ee7d22', { sh: 4, hi: .85, mat: 'silk', in: [['M16 -9C18 -7 18 -4 17 -2M27 -12C30 -9 30 -5 28 -2M40 -14C43 -10 43 -7 41 -4M22 9C20 6 20 4 21 2M34 12C31 9 31 6 33 3M49 13C46 10 46 8 48 5M54 -12C56 -9 56 -7 55 -5', '#a84a0c', .8, 1.2], ['M12 -4C26 -9 40 -10 54 -9', '#ffc07a', .6, 1.8]], bl: gore(32, -11, 28, 22, 9, 201, 3, 6, 0, 4, 0) });
  R.add('M-11 -4C-3 -4.8 5 -5.4 12 -6.6V6.6C5 5.4 -3 4.8 -11 4Z', '#efe5cf', { sh: 2, in: [['M-8 -6L-3 6M-3 -6L2 6M2 -7L7 7M7 -7L12 7', '#8c6b45', .9, 1.3]] });
}
function rabbit(R, P) {
  const L = RAB[P.look % 4], B = base(P, 14), a = P.a, col = P.col, bob = Math.sin(P.t * 2.2 + (P.sd || 0)) * 2.5 - P.w * Math.sin(P.ph * 2) * 7 + B.lean * .7;
  const hop = -P.w * Math.abs(Math.sin(P.ph)) * 5;
  const leg = (n, hx) => {
    const [fx, fy, r] = B.foot(n, n ? -10 : 11), fw = [...R.at(fx - 4, fy - 12), 2, 9];
    R.add(limb(hx, -25 + B.y + hop, fx - 4, fy - 6, -4, 28, 10, 18), L.c, { sh: 4, dim: n ? 0 : .34, rim: n, seam: n && !P.arm ? 17 : 0, fur: 1, bl: 2.4 });
    R.push(fx - 1, fy - 4.6, r * 1.1).add('M-9 -3C-6 -8 4 -8 12 -5.4C20 -3.4 23 0 21.6 3.4C21 4.8 19 4.8 17 4.8H-7C-11 4 -11 0 -9 -3Z', L.c, { sh: 2.8, dim: n ? 0 : .34, rim: n, rw: fw, bl: gore(-6, -5, 25, 8, 5, 203 + n, 2, 3.8, 1, 4, 0), in: [['M12 -1C14 0 14 3 13 5M17 0C18.6 1 18.6 3 18 5', dk(L.c, .5), .8, 1.1], [fur(18, -8, -6, 18, 2, 2.4, 9, 30), dk(L.c, .4), .45, .55], ['M-8 4.8C0 2.6 12 2.8 22 4V8H-8Z', L.b, .8]] }).pop();
  };
  leg(0, 7);
  R.push(0, -22 + B.y + hop, B.lean).push(0, 22);
  /* the cotton tail */
  { let d = ''; for (let i = 0; i < 11; i++) { const q = i / 11 * 6.283, x = -21 + Math.cos(q) * 7.6, y = -21 + Math.sin(q) * 7.2; d += ell(x, y, 4.2) } R.add(d + ell(-21, -21, 9), L.b, { sh: 2.6, rim: 0, nl: 1, in: [[fur(30, -31, -30, -12, -12, 3.4, 15, 200), dk(L.b, .26), .6, .7]] }) }
  const f = P.d ? B.hand(12, -40) : [kf(a, [[0, 24], [.34, -26], [.42, 8], [.48, 35], [.66, 34], [1, 24]]), kf(a, [[0, -36], [.34, -55], [.42, -49], [.48, -46], [.66, -36], [1, -36]])];
  const fr = kf(a, [[0, -52], [.34, -130], [.5, 18], [.68, 26], [1, -52]]);
  R.add(limb(11, -52, f[0], f[1], 4, 11, 8.4), L.c, { sh: 2.6, dim: .32 });
  R.add('M-17 -15C-25 -32 -19 -53 -7 -61C7 -66 17 -56 20 -40C22 -27 19 -15 11 -11C1 -7 -11 -9 -17 -15Z', L.c, { sh: 6, rim: 1, body: 1, bl: gore(-2, -50, 19, 34, 7, 205, 2.4, 5).concat(gore(-16, -36, 13, 18, 4, 206, 2.6, 5, 1.5, 4)), in: [[fur(70, -22, -60, 20, -11, 3.6, 61), dk(L.c, .4), .5, .55], [fur(36, -20, -60, 16, -20, 3.2, 63), lt(L.c, .4), .3, .55], ['M2 -12C-5 -28 -1 -50 8 -60C19 -58 26 -40 22 -20C16 -7 7 -7 2 -12Z', L.b], [fur(34, 2, -54, 20, -14, 3.8, 67, 95), dk(L.b, .28), .5, .6]] });
  R.pop().pop(); leg(1, -8); R.push(0, -22 + B.y + hop, B.lean).push(0, 22);
  /* the waistcoat */
  R.add('M14 -61C19 -56 21.4 -48 21.6 -40C22.4 -33 22 -27 20.6 -22.6L14.4 -20C16 -32 15 -46 11 -58Z', dk(col, .3), { sh: 2, hi: .3, in: [['M11 -58C15 -46 16 -32 14.4 -20', lt(col, .3), .7, 1]] });
  R.add('M-9 -62C-20 -53 -25.4 -36 -20 -20C-13 -17 -3 -17 4.6 -19.6L8 -24C6 -34 5 -46 8 -57C3 -62 -4 -64 -9 -62Z', col, { sh: 5, rim: 1, hi: .4, ao: 1, body: 1, bl: gore(-16, -54, 22, 32, 7, 160, 2.4, 5, .8), in: [['M8 -57C5 -46 6 -34 8 -24L4.6 -19.6C-3 -17 -13 -17 -20 -20', lt(col, .35), .8, 1.6], ['M-14 -29L-4 -27.6', dk(col, .5), .8, 1.6], ['M-1 -62C-3 -54 0 -48 5.6 -45', dk(col, .5), .8, 1.3]] });
  R.add(ell(3.6, -39, 1.5) + ell(3.8, -31.6, 1.5) + ell(4.6, -24.6, 1.5), '#efae2e', { sh: .6, hi: .8, mat: 'gold', no: 1 });
  if (!P.arm) R.line('M4 -31.6C1 -25 -4 -23 -8 -27', '#f6cf6a', 1, { no: 1 });
  if (P.arm) for (const [x, y, q, k, c] of [[-9, -40, -20, 1, '#4f8f3c'], [15, -40, 16, .95, '#5a9c44'], [-5, -26, -10, .86, '#69ad50'], [13, -25, 12, .84, '#74b85a'], [4, -36, 0, 1.08, '#86c868']])
    R.push(x, y, q, k).add('M0 -16C6 -19 9 -15 12 -13C16 -10 14 -6 16 -2C17 3 13 6 12 10C9 15 4 15 0 18C-4 15 -9 15 -12 10C-13 6 -17 3 -16 -2C-14 -6 -16 -10 -12 -13C-9 -15 -6 -19 0 -16Z', c, { sh: 3.4, hi: .6, ao: 1, bl: gore(-11, -12, 22, 24, 3, 210 + Math.round(x), 2.4, 5, .4), in: [['M0 17C.6 6 .4 -4 0 -14M0 8C-5 4 -9 3 -12 3M0 8C5 4 9 3 12 3M0 0C-4 -4 -8 -6 -11 -6M0 0C4 -4 8 -6 11 -6', '#dff2c6', .85, 1.3]] }).pop();
  /* head */
  R.head();
  R.push(4, -80 + B.br * .6, -B.lean * .45 - (P.h || 0) * 10);
  const ear = (x, y, r, dim, fold, sg) => {
    const j = wob(P, dim ? .09 : 0) * 8, b = d => bend(d, 0, j, 47);
    R.push(x, y, r + bob * sg);
    if (fold) {
      R.add(b('M-6.4 5C-10 -8 -9.6 -18 -7 -25L9 -23C10 -14 9 -6 7 5Z'), L.c, { sh: 3, dim, rim: !dim, in: [[b('M-3 3C-5.6 -8 -5 -16 -3.6 -24H5C6 -14 5.4 -6 4 3Z'), L.i]] });
      R.push(1 + bendAt(-23, j, 47), -23, 118 + bob * 1.6 + j * 1.6).add(bend('M-8 4C-11 -8 -8 -20 1 -26C9 -19 10 -6 8 5C3 8 -4 8 -8 4Z', 0, j * .7, 26), dk(L.c, .08), { sh: 3, dim, rim: !dim, in: [[fur(12, -8, -20, 7, 4, 3, 19, 90), dk(L.c, .42), .5, .55]] }).pop();
    } else R.add(b('M-6.4 6C-12.4 -10 -12 -32 -3 -47C-1 -49.6 2 -49.6 4 -47C11 -34 12 -11 7.4 6Z'), L.c, { sh: 3.4, dim, rim: !dim, in: [[b('M-3.4 3C-7.4 -11 -7 -29 .4 -41C6.4 -30 7.4 -11 4.4 3Z'), L.i], [b('M.4 -38C-.6 -24 0 -12 .6 0'), dk(L.i, .3), .5, 1], [b('M-9 -30L-6.6 -24M-9.6 -20L-7 -14M9 -24L7 -18'), dk(L.c, .4), .6, .7]] });
    R.pop() };
  /* ears that hang: they grow out of the top of the head, roll over and drop beside the cheek */
  const lop = (x, y, m, k, dim) => { const j = wob(P, dim ? .09 : 0) * 7 * -m, b = d => bend(d, 0, j, 38); R.push(x, y, -bob * m * 1.3).push(0, 0, 0, m * k, k).add(b('M4 -3C10 -10.6 21 -9.6 26 1C30.6 12 32 27 27 37.6C24 43 17.6 42.6 14.6 36C11 28 12.6 18 9.6 11C7.6 6.6 3 5 0 3.6C-1.6 1 .6 -1.6 4 -3Z'), L.c, { sh: 3.6, dim, rim: !dim, ao: !dim, root: dim ? 0 : [m * 1, 2, 2, 8], bl: dim ? null : gore(16, 8, 10, 26, 4, 209, 2.2, 4.4, 1), in: [[fur(26, 3, -7, 28, 36, 3.6, 19, 75), dk(L.c, .45), .5, .6], [b('M14.4 12C17 18 15.6 27 18.4 34C20 37.6 23 37 24 33C26 25 24 14 20.4 8C17.6 5 13 7.6 14.4 12Z'), L.i, dim ? .8 : .95], [b('M19 12C21.6 19 21 27 21.4 33'), dk(L.i, .35), .5, 1]] }).pop().pop() };
  if (L.lop) lop(13, -14, 1, .8, .2); else ear(11, -14, 13, .18, 0, -.8);
  if (!L.lop) ear(-6, -15, -13, 0, L.fold, -1);
  R.add('M-20 1L-26 7L-19.6 9L-22 15L-13 14.6C-8 19 -2 20 5 20C15 20.4 24 17 26.4 9C28.4 0 26 -10 19 -15.6C11 -21 -8 -21 -15.6 -14.6C-20.6 -9.6 -22 -5 -20 1Z', L.c, { sh: 6, rim: 1, bl: gore(-17, -15, 42, 32, 9, 207, 2, 5, .3), in: [[fur(50, -22, -18, 26, 17, 3, 71, 110), dk(L.c, .4), .5, .55], [fur(26, -20, -20, 22, 4, 3, 73, 110), lt(L.c, .4), .32, .55], ['M10 -22C8 -12 11 -6 15 -2C23 0 30 6 24 14C18 22 2 23 -3 16C-6 9 2 4 8 0C8 -8 6 -14 5 -22Z', L.b, .9]] });
  if (L.lop) lop(-5, -14, -1, 1, 0);
  /* cheeks, nose, teeth */
  const op = clamp(kf(a, [[0, 0], [.2, 1], [.7, 1], [1, 0]]) + (P.h || 0) * .8, 0, 1);
  if (op > .05) R.add(`M8 11C12 13 18 13 21.6 10.6C22 ${14 + op * 5} 18 ${17 + op * 5} 14.6 ${17 + op * 5}C11 ${17 + op * 5} 8 ${14 + op * 4} 8 11Z`, '#4a0f18', { sh: 0, hi: 0, no: 1, in: [[ell(15, 17 + op * 4, 4, 3), '#d4566a']] });
  R.add('M12.4 11H15.6V17.4Q14 18.4 12.4 17.4ZM15.8 11H18.8V17Q17.4 18 15.8 17.2Z', '#fffaf0', { sh: 1, no: 1, hi: .4, ln: '#6b5b50', lw: .8 });
  R.add('M14.6 5.4C10 3 4 5 3.4 9.4C3.4 13.6 9 15 14.6 11.6C19 14.6 24.6 13 24.6 8.8C24 5 18.4 3.4 14.6 5.4Z', L.b, { sh: 2.2, no: 1, hi: .5, bl: gore(5, 5, 18, 8, 5, 208, 1.4, 3, 0, 5, .8), in: [['M14.6 6V12', dk(L.b, .5), .8, 1], [ell(8, 9, .7) + ell(10.6, 10.6, .7) + ell(20, 9.8, .7) + ell(22, 8, .7), dk(L.b, .5)]] });
  R.add('M11 1.8C13 .4 17 .4 18.6 1.8C18 4.8 15.8 6.2 14.8 6.2C13.4 6 11.4 4.6 11 1.8Z', L.lop ? '#b46a80' : '#e06f7f', { sh: .8, hi: .8, no: 1 });
  eye(R, 3.4, -4, 5.4, 6, { lid: .28, sl: 2.4, lc: dk(L.c, .24), iris: L.e, blink: B.blink });
  eye(R, 20, -4.6, 4, 5.6, { lid: .28, sl: -2.2, lc: dk(L.c, .24), iris: L.e, blink: B.blink, px: .5 });
  R.add('M-3.4 -11.6L9 -8L8.4 -5.4C4 -7 0 -8.4 -4 -8.6ZM15.6 -8.6L23.6 -12L23.6 -9.2L16.2 -6Z', dk(L.c, .55), { sh: 0, no: 1, nl: 1, hi: 0 });
  R.line('M4 10L-10 7M4 12.6L-9 14M24 9L34 6M24 11.6L34 13', '#f3eee4', .8, { no: 1, a: .7 });
  if (P.champ) crown(R, 3, -17, -4, .92);
  R.pop(); R.headEnd();
  if (!P.d) { R.arms(); R.push(f[0], f[1], fr); carrot(R); R.drop(58, 6, 0, .3); R.drop(42, 13, 2, .8); R.pop(); R.armsEnd() }
  R.add(ell(f[0], f[1], 6, 5.6), L.c, { sh: 2, dim: .15, bl: [[f[0], f[1], 3.6, .2, 91, 0]] });
  const h = P.d ? B.hand(-8, -40) : [f[0] - Math.cos(fr * D2R) * 9, f[1] - Math.sin(fr * D2R) * 9];
  R.add(limb(-7, -48, h[0], h[1], P.d ? -5 : 6, 15.6, 9.2, 11.6), L.c, { sh: 3, rim: 1, seam: 0, ao: 1, fur: 1, bl: .5 });
  { const q = Math.hypot(h[0] + 8, h[1] + 42) || 1; R.hw = [...R.at(h[0] - (h[0] + 8) / q * 6, h[1] - (h[1] + 42) / q * 7), 1, 4.4] }
  R.push(h[0], h[1]).add('M-6 -4C-3 -7.4 5 -6.6 6.6 -1C7 4.6 2 7 -2.4 6.2C-7 5 -8 -1 -6 -4Z', L.c, { sh: 2, hi: .4, rw: R.hw, bl: gore(-4, -4, 9, 8, 3, 92, 2, 3.6, 0, 3, 0), in: [['M1 -1V5M4 -1V4', dk(L.c, .5), .7, 1.1]] }).pop();
  R.pop().pop();
}

/* ---------------------------------------------------------------- POLAR BEAR in a farwa */
const PWH = '#eceae4';
/* each look is a Gulf dress. b = the thobe, c/t/l = the cloak, its trim and its lining (none: the thobe alone), hat: sh = ghutra or shemagh with an agal, tu = wrapped, nq = headscarf and niqab (1.22.4: the women's looks: em = the dress's embroidery, bt = a gold or dark battoulah over the veil) */
const FAR = [
  { n: 'Saudi', b: '#f3f1ec', c: '#4d301b', t: '#e0aa3e', l: '#2c1a0e', gold: 1, hat: 'sh', p: '#c0202e', neck: 'collar' },
  { n: 'Kuwait', b: '#f3f1ec', c: '#b8935c', t: '#d9a63e', l: '#7a5c34', gold: 1, hat: 'sh', neck: 'one' },
  { n: 'UAE', b: '#e2cda4', hat: 'tu', w: '#f4f1ea', tail: 1, neck: 'long' },
  { n: 'Qatar', b: '#f6f5f1', c: '#1f2026', t: '#e0aa3e', l: '#111116', gold: 1, hat: 'sh', cobra: 1, neck: 'collar' },
  { n: 'Bahrain', b: '#b9cbdc', hat: 'sh', p: '#c0202e', up: 1, neck: 'one' },
  { n: 'Oman', b: '#b8a6d6', hat: 'tu', w: '#f1e7d3', p: '#6d3a8a', p2: '#d08a2e', neck: 'short', dag: 1 },
  { n: 'Winter farwa', b: '#f3f1ec', c: '#7b4a22', t: '#a8693a', l: '#4a2410', hat: 'sh', p: '#1d1d24', scarf: 1, neck: 'one' },
  { n: 'Saudi abaya', b: '#1b1b22', c: '#17171d', t: '#d9a441', l: '#0f0f14', gold: 1, hat: 'nq', v: '#1c1c23', em: '#d9a441', e: '#8a5a2a' },
  { n: 'Kuwait abaya', b: '#0f6b4f', c: '#191a20', t: '#c9ced8', l: '#0f0f14', gold: 1, hat: 'nq', v: '#20212a', em: '#e6d28a', e: '#5f8f4a' },
  { n: 'UAE abaya', b: '#1f7f93', c: '#17171d', t: '#d9a441', l: '#0f0f14', gold: 1, hat: 'nq', v: '#1c1c23', em: '#f0d48a', bt: '#d99a2b', e: '#8a5a2a' },
  { n: 'Qatar abaya', b: '#7a1738', c: '#1b181d', t: '#b03a5c', l: '#120d10', gold: 1, hat: 'nq', v: '#211c22', em: '#e9c9d2', bt: '#3a2a52', e: '#6b4a2a' },
  { n: 'Bahrain abaya', b: '#c0202e', c: '#17171d', t: '#e0aa3e', l: '#0f0f14', gold: 1, hat: 'nq', v: '#1c1c23', em: '#f2c14e', coin: 1, e: '#4f8fb0' },
  { n: 'Oman abaya', b: '#6d3a8a', c: '#1c1826', t: '#e8892e', l: '#120f1a', gold: 1, hat: 'nq', v: '#e2742a', p: '#6d1f5a', p2: '#ffd27a', em: '#ffd27a', bt: '#2b2150', e: '#7a5a2a' }];
const pats = new Map();
/* the woven net of a shemagh, bent with the cloth: small hooked checks joined by threads */
function hound(x0, y0, x1, y1, s) {
  const id = 'h' + [x0, y0, x1, y1, s]; let d = pats.get(id); if (d) return d; d = '';
  const w = (x, y) => { const k = clamp((-6 - y) / 14, 0, 1); return `${(x + Math.sin(x * .42 + y * .05) * .9 * (1 - k)).toFixed(1)} ${(y + (x + 2) * (x + 2) * .011 * k + Math.sin(x * .3) * .8 * (1 - k)).toFixed(1)}` };
  for (let j = 0, y = y0; y < y1; y += s, j++) for (let x = x0 + (j % 2) * s; x < x1; x += s * 2) { const a = s * .5; d += `M${w(x - a, y - a * .6)}L${w(x + a * .7, y - a)}L${w(x + a, y + a * .5)}L${w(x + s, y + s * .92)}L${w(x + a * .45, y + a * .8)}L${w(x - a * .8, y + a)}Z` }
  pats.set(id, d); return d }
/* the paisleys of a printed turban: k 0 = the drop, 1 = its heart, 2 = the sprigs between them */
function drops(x0, y0, x1, y1, s, k) {
  const id = 'd' + [x0, y0, x1, y1, s, k]; let d = pats.get(id); if (d) return d; d = ''; const q = s * .078;
  for (let j = 0, y = y0; y < y1; y += s * .92, j++) for (let i = 0, x = x0 + (j % 2) * s * .5; x < x1; x += s, i++) { const m = (i + j) % 2 ? -1 : 1, z = q * (k == 1 ? .46 : 1), p = (u, v) => `${(x + u * m * z).toFixed(1)} ${(y + v * z + (k == 1 ? q * .9 : 0)).toFixed(1)}`;
    d += k == 2 ? ell(x + s * .5, y - q, q * .6) + ell(x + s * .5 + q * 1.4, y + q * .9, q * .45) + ell(x + s * .5 - q * 1.4, y + q * .9, q * .45) : `M${p(0, 4)}C${p(-4, 4)} ${p(-4.4, -.4)} ${p(-1.8, -2)}C${p(.6, -3.4)} ${p(.4, -5)} ${p(2.8, -5)}C${p(1.8, -3.6)} ${p(4, -2)} ${p(3.6, .8)}C${p(3.4, 3)} ${p(2, 4)} ${p(0, 4)}Z` }
  pats.set(id, d); return d }
/* the loose threads along a hem: pts = the hem's corners */
function fringe(pts, len) { let d = ''; for (let i = 1; i < pts.length; i++) { const [a, b] = pts[i - 1], [c, e] = pts[i], n = Math.max(2, Math.round(Math.hypot(c - a, e - b) / 2.5)); for (let k = 0; k < n; k++) { const t = (k + .5) / n, x = a + (c - a) * t, y = b + (e - b) * t; d += `M${(x - 1).toFixed(1)} ${(y - 1.6).toFixed(1)}L${(x + 1).toFixed(1)} ${(y - 1.6).toFixed(1)}L${(x + .9).toFixed(1)} ${(y + len * (k % 2 ? .82 : 1)).toFixed(1)}L${(x - .5).toFixed(1)} ${(y + len * (k % 2 ? .82 : 1)).toFixed(1)}Z` } } return d }
/* the agal: two rope rings, one on the other */
const AGT = (() => { let d = '', l = ''; for (const y of [-14, -19]) for (let i = 1; i < 17; i++) { const t = i / 17, u = 1 - t, x = -29 * u * u * u - 48 * u * u * t + 36 * u * t * t + 25.2 * t * t * t, v = (y + 3.4) * u * u * u + 3 * (y - 6.6) * u * u * t + 3 * (y - 7.6) * u * t * t + y * t * t * t, m = `M${(x - 1.5).toFixed(1)} ${(v + 2.3).toFixed(1)}L${(x + 1.3).toFixed(1)} ${(v - 2.3).toFixed(1)}`; if (i % 2) l += m; d += m } return [d, l] })();
function agal(R) {
  for (const y of [-14, -19]) R.add(`M-29.2 ${y + 6}C-16 ${y - 4} 12 ${y - 5} 25.2 ${y + 2.6}C27 ${y + 1.4} 26.8 ${y - 1.8} 25 ${y - 2.6}C12 ${y - 10.2} -16 ${y - 9.2} -29 ${y + 1}C-31 ${y + 2.4} -31 ${y + 5.2} -29.2 ${y + 6}Z`, '#15151b', { sh: 1.6, hi: .12, ao: 1, in: [[AGT[0], '#000', .8, 1.3], [AGT[1], '#3c3c4a', .6, .7], [`M-27 ${y + 1.4}C-14 ${y - 7.6} 11 ${y - 8.6} 24 ${y - 1.4}`, '#8f8fa6', .6, .8]] });
}
function cane(R) {
  R.add('M-8 -2.4C10 -2.8 34 -2.4 52 -1.8V1.8C34 2.4 10 2.8 -8 2.4Z', '#6d4020', { sh: 1.6, hi: .8, mat: 'silk', in: [['M6 -4V4M20 -4V4M34 -4V4', '#3a1f0c', .8, 1.5]], bl: gore(28, -3, 24, 6, 7, 221, 2.2, 4, 0, 4, 0) });
  R.add(box(48, -2.8, 6, 5.6, 1.6), '#cfd5dc', { sh: 1, hi: .8, mat: 'steel' }).add(box(-10, -3.4, 6, 6.8, 1.4), '#efae2e', { sh: 1, hi: .8, mat: 'gold' }).add(ell(-13, 0, 5.6, 5.2), '#cfd5dc', { sh: 2, hi: .9, mat: 'steel' });
}
/* the curved dagger on its belt */
function dagger(R, gold) {
  const m = gold ? '#efae2e' : '#d5dae2', k = gold ? 'gold' : 'steel';
  R.add('M-37 -45C-12 -37 16 -37 36 -46L36.4 -38C16 -29 -12 -29 -37 -37Z', gold ? '#7a1f26' : '#8a5a2a', { sh: 2.4, hi: .5, ao: 1, bl: gore(-20, -42, 48, 10, 4, 231, 2.4, 4.4, 1.6, 4), in: [['M-37 -43C-12 -35 16 -35 36 -44M-37 -39C-12 -31 16 -31 36 -40', m, 1, 1.4], [[-28, -18, -8, 26].map(x => ell(x, -37.4, 1.6)).join(''), m]] });
  R.push(4, -40).push(0, 0, 8, .78).push(-10, 41);
  R.add('M4 -41L16 -42C16 -33 17 -26 22 -23C26 -21 29 -24 29 -28L34 -26C34 -15 24 -11 15 -15C7 -19 4 -30 4 -41Z', m, { sh: 2.6, hi: .9, mat: k, ao: 1, bl: gore(6, -38, 20, 22, 4, 257, 2, 4, 1), in: [['M4 -36L16 -37M5 -31L17 -32M8 -23L18 -27', dk(m, .55), .9, 1.2], [ell(10, -34, 1.3) + ell(12, -27, 1.3) + ell(21, -18, 1.4), dk(m, .5)]] });
  R.add('M6 -42L5 -49C1 -51 1 -56 4 -57L15 -58C18 -57 18 -52 14.6 -50L14.4 -42.6Z', '#6b3d1c', { sh: 1.8, hi: .8, ao: 1, in: [['M6 -45L15 -46M3 -53.6L16 -54.6', m, 1, 1.3]] });
  R.pop().pop().pop();
}
/* 1.22.4: the headscarf and the niqab: the veil hangs from the bridge of the nose, the scarf goes over it and frames the eyes */
function niqab(R, L, sw, open, tw) {
  const v = L.v, dkk = L.p ? .42 : .7, X = -31 - sw, br = Math.sin(tw * 1.7) * .5 + open * 2.6, pr = L.p ? [[drops(-44, -44, 40, 54, 10.5, 0), L.p, .85], [drops(-44, -44, 40, 54, 10.5, 1), L.p2, .95]] : [], sd = (d, w = 2.4) => [d, '#0b0b1a', dkk, w], hl = (d, w = 1) => [d, lt(v, .5), .5, w];
  R.add('M8 -32C27 -27 38.4 -12 37 5C36.4 12 34.6 17 31 20L27 4C31.6 -2 30.6 -9.6 22 -15Z', v, { sh: 3, hi: .4, ao: 1, in: [...pr, ['M23 -14.6C30.6 -9.6 32.4 -3 29.4 2.6', L.t, .95, 1.6]] });
  R.add(`M-10 -2.4C-2 1.4 6 1.6 11.6 -1.4C14 -3.2 18 -2.8 21 -1.4C25 0 28 -.6 30.4 -2C${35 + br} 2 ${36 + br} 8 ${33 + br * .7} 13C${34 + sw * .3} 22 ${31 + sw * .6} 31 ${25 + sw * .8} 37C13 43.6 -4 43 -13 37C-15 24 -14 10 -10 -2.4Z`, lt(v, .05), { sh: 6, rim: 1, hi: .5, ao: 1, bl: gore(-4, 4, 34, 28, 8, 249, 2.4, 5.2, 1), in: [...pr, sd(`M6 8C5 18 3 28 2 41M20 14C20 24 18 32 16 40M29 13C29 22 27 30 24 37`), hl(`M9 7C8.6 18 7 28 6 40M31 9C31 14 30.4 18 30 22`), [`M-9 -.6C-2 3 6 3.2 12 .2C14.6 -1.4 18 -1 21 .4C25 1.8 28 1.2 31 -.2`, L.t, .95, 1.3], [`M${25 + sw * .8} 34.6C13 41 -4 40.4 -13 34.6`, L.t, .9, 1.5]] });
  R.add(`M27.6 -11.6C26 -24 15 -34.4 1 -35C-17 -35.6 -29.6 -22 -30.4 -5C-31 10 ${X - 3} 26 ${X} 40C-24 46 -14 47 -5 44C-4 34 -10 22 -11.6 10C-12 2 -10.4 -5 -6 -8.6C2 -13.4 16 -14.6 27.6 -11.6Z`, v, { sh: 6, rim: 1, hi: .55, bl: gore(-28, -26, 40, 60, 7, 267, 2.6, 5.4, 1), in: [...pr, sd('M-22 -10C-27 6 -23 24 -27 43M-15 -10C-20 6 -14 24 -16 45M-20 -23C-10 -31 6 -33 20 -23'), hl('M-24 -14C-28 4 -26 22 -29 40M-12 -31C-2 -35 10 -33 18 -27M-17 -12C-20 4 -15 22 -17 40', 1.1), ['M28 -13.2C16 -16.2 2 -15 -6.6 -10C-11.6 -6 -13.6 2 -13 10C-11.6 22 -5.6 34 -6.6 44', L.t, .95, 1.4]] });
  if (L.coin) { let d = '', q = ''; for (let i = 0; i < 7; i++) { const t = i / 6, x = -4 + t * 29, y = -14.6 - Math.sin(t * 2.6) * 2.6 + t * 1.4; d += ell(x, y, 1.9); q += ell(x, y, .8) } R.add(d, '#efae2e', { sh: .9, hi: .9, mat: 'gold', in: [[q, '#8a5a12', .8, .7]] }) }
  /* the battoulah: a stiff brow, a ridge down the nose and two wings under the eyes */
  if (L.bt) { const g = L.bt == '#d99a2b', o = { sh: 1.8, hi: .8, ao: 1, mat: g ? 'gold' : 'silk' }, ed = g ? '#fff0b8' : L.t;
    R.add(`M-6 .4C0 3 6 2.6 9.6 -.6L10.8 -10L15 -10.4L16 -1.6C20 1.4 26 1 30.6 -2.4C33 2 32.6 8 30 11.6C25 11.4 20 12.4 15.6 17C10 12.6 2 11.6 -4.4 10.6C-6.4 7 -7 3.4 -6 .4Z`, L.bt, { ...o, bl: gore(-2, 2, 30, 10, 4, 269, 1.8, 3.6, .5), in: [['M13 -9L14.6 15', dk(L.bt, .45), .8, 1.5], ['M12 -9L13.4 13', lt(L.bt, .5), .8, .8], ['M-5 1.6C0 4.2 7 3.8 10.4 .2M16.4 -.6C20 2.6 26 2.4 31 -1', ed, .9, .9], ['M-4 9.4C2 10.4 10 11.4 15.6 15.4C20 11 25 10.2 30 10.2', ed, .8, .9]] });
    R.add('M-7.4 -8.4C2 -14 16 -15.4 27.6 -12.4L28 -9.4C17 -12 4 -10.8 -6.4 -5.4Z', L.bt, { ...o, in: [['M-6 -7.4C4 -12.4 16 -13.6 27.4 -11', ed, .9, .9]] }) }
}
function polar(R, P) {
  const L = FAR[P.look % FAR.length], B = base(P, 11), a = P.a, col = P.col, sw = Math.sin(P.t * 1.7 + (P.sd || 0)) * 1.6 + P.w * Math.sin(P.ph) * 4, claw = '#4a4038', kick = P.w * 5 + Math.max(0, B.lean) * .35;
  const wool = c => [fur(90, -48, -84, 44, -6, 3.2, 27), dk(c, .4), .32, .6];
  const paw = (x, y, r, dim) => { R.push(x, y, r); for (const [px, py, q] of [[-5.6, 6, 12], [-.6, 8, 2], [4.6, 7, -10]]) R.push(px, py, q).add('M-2 -2C-1.6 3 -.4 6 1.6 7.6C3 4 2.6 0 2 -2Z', claw, { sh: 1, dim, hi: .7 }).pop();
    R.add('M-9.6 -6C-7 -11 7 -11 9.8 -4C11 3 7 9 0 9C-7.4 9 -12 3 -9.6 -6Z', PWH, { sh: 3.4, dim, rim: !dim, bl: gore(-7, -5, 15, 12, 7, 223, 2.4, 4.8, 0, 4, 0), in: [[fur(14, -8, -8, 8, 5, 2.6, 5, 90), dk(PWH, .42), .5, .6], ['M-3 4V10M2.4 4.4V10', dk(PWH, .5), .8, 1.2]] }).pop() };
  const leg = (n, hx) => { const [fx, fy, r] = B.foot(n, n ? -13 : 13);
    R.add(limb(hx, -28 + B.y, fx - 1, fy - 8, -2, 24, 17, 20), PWH, { sh: 4, dim: n ? .05 : .36, fur: 1, bl: 2.6 });
    R.push(fx, fy - 6, r * .8); for (const x of [8, 12.6, 16.6]) R.add(`M${x} 1.4C${x + 3} 1.4 ${x + 5} 4 ${x + 5} 6.4L${x} 6Z`, claw, { sh: 1, dim: n ? 0 : .3, hi: .7 });
    R.add('M-11 -5C-6 -10 8 -9 14 -4C18 -1 18 6 15 6L-10 6C-13 4 -13 -2 -11 -5Z', PWH, { sh: 3.4, dim: n ? 0 : .36, rim: n, bl: gore(-7, -5, 21, 9, 5, 225 + n, 2.4, 4.6, 1, 4, 0), in: [['M6 1V7M11 1V7', dk(PWH, .5), .8, 1.1], [fur(16, -9, -6, 12, 3, 2.6, 3, 40), dk(PWH, .42), .5, .6]] }).pop() };
  /* the back of the coat: you see its fur lining */
  R.push(-2, -22 + B.y, B.lean * .7).push(2, 22);
  if (L.c) R.add(`M-24 -80C-40 -62 -46 -34 ${-49 - sw - kick} -7C${-30 - sw} -2 ${12 + sw} -2 ${37 + sw * .5} -8C38 -34 34 -62 24 -80Z`, L.l, { sh: 5, rim: 1, bl: gore(-40, -50, 70, 40, 6, 227, 3, 6, 2, 4), in: [[fur(120, -50, -78, 40, -4, 5, 29, 100), lt(L.l, .28), .5, .9], [fur(70, -50, -78, 40, -4, 5, 33, 80), dk(L.l, .5), .7, 1]] });
  R.pop().pop();
  leg(0, 8); leg(1, -10);
  R.push(-2, -22 + B.y, B.lean * .7).push(2, 22);
  /* far arm with the cane */
  const f = P.d ? B.hand(20, -50) : [kf(a, [[0, 40], [.34, 47], [.48, 52], [.66, 50], [1, 40]]), kf(a, [[0, -47], [.34, -98], [.48, -62], [.66, -54], [1, -47]]) + B.br * .4], fr = kf(a, [[0, 86], [.34, -108], [.5, 4], [.68, 14], [1, 86]]) - P.w * Math.sin(P.ph) * 14;
  if (!P.d) { R.arms(); R.push(f[0], f[1] - 1, fr); cane(R); R.drop(50, 3, 0, .3); R.pop(); R.armsEnd() }
  const sl = (x, y, X, Y, bend, w0, w1, dim) => { const q = limb(x, y, X, Y, bend, w0, w1), C = q.C, at = (i, z = 1) => { const [u, v, n, w] = C[i]; return [u - Math.sin(n) * w * z, v + Math.cos(n) * w * z, u + Math.sin(n) * w * z, v - Math.cos(n) * w * z] }, band = i => { const m = at(i, 1.2); return `M${m[0]} ${m[1]}L${m[2]} ${m[3]}` };
    const cl = L.c || L.b, tr = L.c ? L.t : dk(cl, .22);
    R.add(q, cl, { sh: 5, dim, rim: !dim, ao: 1, fold: 1, bl: gore(Math.min(x, X) - 6, Math.min(y, Y) + 4, 16, Math.abs(Y - y) + 6, 5, dim ? 253 : 254, 2.4, 4.8, .8), in: [...(L.gold || !L.c ? [] : [[q.fur, dk(cl, .42), .5, .6]]), ...(L.c ? [[band(8), tr, 1, 3.4], [band(10), tr, 1, 1.4]] : [[band(15), tr, .9, 1.2]]), ...(L.gold ? [[band(8), '#fff0b8', .8, .9]] : [])] });
const e = C[17]; R.push(e[0], e[1], e[2] / D2R).add(`M-3 ${-e[3] - 1.4}Q0 ${-e[3] - 3} 4 ${-e[3] - 1}Q7 0 4 ${e[3] + 1}Q0 ${e[3] + 3} -3 ${e[3] + 1.4}Q0 0 -3 ${-e[3] - 1.4}Z`, !L.c ? lt(cl, .22) : L.gold ? L.t : lt(L.l, .16), { sh: 2, dim, hi: .5, mat: L.gold ? 'gold' : 0, in: L.gold || !L.c ? [] : [[fur(26, -5, -14, 7, 14, 3.4, 43, 20), lt(L.l, .45), .6, .9]] }).pop(); return e };
  const far = [f[0] - (f[0] - 18) * .16, f[1] - (f[1] + 64) * .16];
  paw(f[0], f[1], P.d ? 170 : -10, .16); sl(17, -64, far[0], far[1], -5, 25, 21, .3);
  /* the thobe */
  const T = L.b, td = dk(T, .3), tp = L.c ? `M-22 -78C-32 -56 -32 -30 ${-27 - sw * .6} -10C-10 -5 14 -5 ${30 + sw * .6} -10C36 -32 35 -60 22 -80C8 -88 -10 -87 -22 -78Z` : `M-24 -80C-38 -60 -39 -32 ${-39 - sw - kick * .7} -8C-14 -2 14 -2 ${35 + sw * .6} -8C38 -32 36 -60 22 -80C8 -88 -10 -87 -24 -80Z`;
  R.add(tp, T, { sh: 8, body: 1, rim: !L.c, warm: '#28305a', bl: gore(-14, -76, 42, 60, 10, 229, 2.8, 6.4), in: [...(L.em ? [] : [['M12 -84C15 -66 15 -56 14 -46', td, .9, 1.2]]), [`M-10 -40C-13 -28 -14 -18 -15 -6M4 -40C3 -26 3 -16 2 -5M20 -42C22 -28 23 -18 23 -6`, dk(T, .42), .55, 1.7], ...(L.c ? [] : [[`M-22 -56C-28 -40 -29 -22 ${-30 - sw} -8M-14 -66C-6 -60 4 -60 10 -64`, dk(T, .42), .45, 1.7]]), [L.c ? 'M-30 -13C-10 -8 14 -8 34 -13' : 'M-44 -12C-14 -5 14 -5 42 -12', td, .7, .9]] });
  if (L.neck == 'collar') R.add('M2 -79C8 -72 18 -71 25 -77L25 -70C18 -64 9 -64 3 -70Z', lt(T, .35), { sh: 1.4, ao: 1, in: [['M14 -73V-64', td, .9, 1.1]] }).add(ell(14.6, -61, 1.4) + ell(14.8, -54, 1.4) + ell(14.6, -47, 1.4), '#8f94a6', { sh: 0, no: 1, nl: 1 });
  else if (L.neck == 'one') R.add('M3 -78C9 -72 18 -72 25 -77L25 -72C18 -67 9 -67 3 -73Z', lt(T, .3), { sh: 1.2, ao: 1 }).add(ell(14.6, -66, 1.6), '#8f94a6', { sh: 0, no: 1, nl: 1 });
  else if (L.neck) { const lg = L.neck == 'long', x = lg ? 15 : 19, y = lg ? -45 : -60, w = sw * (lg ? 1.3 : .6), tc = lg ? '#b98d4a' : '#6a3f8f';
    if (!lg) R.add('M4 -77C10 -68 20 -68 26 -76L27 -71C20 -62 9 -62 3 -72Z', tc, { sh: 1, no: 1, nl: 1, in: [['M4 -74C10 -65 20 -65 27 -73', '#e8c26a', 1, 1]] });
    R.line(`M${x} -72C${x + .6} ${(y - 72) / 2} ${x + w * .4} ${y - 4} ${x + w} ${y}`, tc, lg ? 2.2 : 1.8).add(ell(x + w, y, 2.6), lt(tc, .25), { sh: .8, ao: 1 }).add(`M${x + w - 2} ${y + 2}L${x + w * 1.4 - 3.4} ${y + 12}L${x + w * 1.4 + 3.4} ${y + 12}L${x + w + 2} ${y + 2}Z`, tc, { sh: 1, ao: 1, in: [[`M${x + w} ${y + 3}L${x + w * 1.4} ${y + 12}`, dk(tc, .5), .8, .8]] }) }
  if (L.em) { let d = '', q = ''; for (let i = 0; i < 5; i++) { const y = -41 + i * 6, x = 7 + sw * i * .06; d += `M${x} ${y - 3.2}L${x + 3} ${y}L${x} ${y + 3.2}L${x - 3} ${y}Z`; q += ell(x - 6.6, y + 3, .9) + ell(x + 6.6, y + 3, .9) } for (let i = 0; i < 9; i++) d += ell(-20 + i * 6.2, -13.4 + Math.sin(i / 8 * 3.14) * 3.4, 1.5);
    R.add(d, L.em, { sh: .5, hi: .4, no: 1, nl: 1 }).add(q, L.em, { sh: 0, no: 1, nl: 1 }) }
  if (L.dag) dagger(R);
  /* the coat's fronts, its fur edge and its woven bands */
  /* the fur lining, turned out along both edges */
  if (L.c && !L.gold) { const X = -15 - sw * .7 - kick * .4, wv = (x0, y0, x1, y1, z) => { let q = ''; for (let i = 1; i <= 11; i++) { const t = i / 11, x = x0 + (x1 - x0) * t, y = y0 + (y1 - y0) * t; q += `Q${x + z * 2.6} ${y - 4} ${x} ${y}` } return q };
    R.add(`M-6 -82L4 -80${wv(4, -80, X + 15, -5, 1)}L${X - 3} -3C-14 -28 -12 -54 -6 -82Z`, lt(L.l, .1), { sh: 3, hi: .4, ao: 1, bl: gore(-8, -70, 9, 60, 4, 255, 2, 4, 1.5), in: [[fur(60, -14, -82, 10, -4, 4.6, 35, 60), lt(L.l, .4), .6, .9], [fur(40, -14, -82, 10, -4, 4.6, 37, 100), dk(L.l, .45), .7, .9]] });
    R.add(`M22 -82L14 -80${wv(14, -80, 17 + sw * .5, -6, -1)}L${27 + sw * .5} -4C29 -32 28 -60 22 -82Z`, lt(L.l, .06), { sh: 3, hi: .3, dim: .08, ao: 1, in: [[fur(50, 10, -82, 30, -4, 4.6, 39, 120), lt(L.l, .38), .55, .9]] }) }
  if (L.c) {
  const back = `M-25 -82C-41 -64 -46 -36 ${-48 - sw - kick} -8C${-38 - sw} -4 ${-24 - sw} -3 ${-15 - sw * .7 - kick * .4} -4C-12 -28 -9 -54 -2 -82C-10 -88 -19 -88 -25 -82Z`, bE = `M-2 -84C-9 -54 -12 -28 ${-15 - sw * .7 - kick * .4} -3`;
  R.add(back, L.c, { sh: 7, rim: 1, hi: .3, ao: 1, bl: gore(-40, -74, 30, 62, 8, 235, 3, 6.6, 1), in: [...(L.gold ? [[`M-30 -66C-37 -46 -40 -26 ${-41 - sw - kick} -6M-20 -60C-26 -40 -28 -24 ${-28 - sw} -6`, dk(L.c, .5), .5, 2]] : [wool(L.c)]), [bE, L.t, 1, L.em ? 5 : L.gold ? 8 : 11], [bE, dk(L.t, .4), .7, L.em ? 2.6 : L.gold ? 4 : 7], [bE, L.t, 1, L.em ? 1.2 : L.gold ? 2 : 4.6], ...(L.gold ? [] : [[`M-26 -80C-33 -56 -36 -34 ${-37 - sw - kick} -4`, L.t, .95, 3]]), [`M${-52 - sw - kick} -13C${-38 - sw} -9 ${-24 - sw} -8 ${-10 - sw} -9`, L.t, 1, 5], ...(L.gold ? [] : [[`M-34 -40L${-20 - sw} -9`, L.t, .85, 2.6]]), ...(L.gold ? [[bE, '#fff0b8', .85, 1.3], [`M${-52 - sw - kick} -13C${-38 - sw} -9 ${-24 - sw} -8 ${-10 - sw} -9`, '#fff0b8', .8, 1]] : [[bE, lt(L.t, .4), .5, .8]])] });
  const fE = `M17 -84C27 -62 27 -32 ${25 + sw * .5} -4`;
  R.add(`M17 -83C26 -62 27 -32 ${25 + sw * .5} -4C${30 + sw * .5} -4 ${36 + sw * .5} -6 ${39 + sw * .6} -9C41 -34 37 -64 25 -82Z`, L.c, { sh: 4, hi: .3, dim: .08, ao: 1, bl: gore(26, -70, 10, 56, 4, 237, 2.6, 5, 1), in: [...(L.gold ? [] : [wool(L.c)]), [fE, L.t, 1, L.em ? 4.4 : 7], [fE, dk(L.t, .4), .6, L.em ? 2.4 : 4], [`M20 -11C28 -9 34 -10 44 -14`, L.t, 1, 4.6], ...(L.gold ? [[fE, '#fff0b8', .85, 1.2]] : [])] });
  }
  if (P.arm) { const s = []; for (let i = 0; i < 12; i++) { const q = i / 12 * 6.283; s.push([ell(8 + Math.cos(q) * 18.6, -47 + Math.sin(q) * 20, 1.5), '#fff0b8']) }
    R.add(ell(8, -47, 24, 25.6), '#8a4f26', { sh: 6, hi: .6, ao: 1, bl: gore(-10, -66, 36, 38, 9, 233, 2.8, 6), in: [['M-14 -70V-24M-4 -74V-20M6 -74V-20M16 -74V-20M26 -70V-24', '#4b260f', .7, 1.3], [ell(8, -47, 11.6, 12.4), '#b98a3a', 1, 1.6], [ell(8, -47, 22, 23.4), '#efae2e', 1, 6.4], ...s] }).add(ell(8, -47, 7, 7.4), '#efae2e', { sh: 2.4, hi: .9, mat: 'gold', in: [[ell(8, -47, 3.6, 3.8), '#8a5a12', .7, 1]] }) }
  /* head */
  R.head();
  R.push(13, -90 + B.br * .7, -B.lean * .45 - (P.h || 0) * 10);
  const open = clamp(kf(a, [[0, 0], [.2, 1], [.7, 1], [1, 0]]) + (P.h ? .7 : 0), 0, 1), tw = P.t + (P.sd || 0);
  const ck = (d, a) => L.p ? [[d, L.p, a]] : [], gw = L.p ? '#f1eee7' : '#fbfaf6';
  const bd = d => L.p ? [[d, L.p, 1, 4.6], [d, gw, 1, 2.7], [d, L.p, 1, 1]] : [[d, '#c9ccd8', .9, 3.2], [d, '#fff', 1, 1.8]];
  if (L.hat == 'sh') {
    const X = -38 - sw, Y = 45;
    if (!L.cobra) R.add(fringe([[X + 1, Y], [-24, 49], [-8, 47.6], [6, 39]], 5), L.p ? mixc(gw, L.p, .35) : gw, { sh: .4, hi: 0, no: 1, nl: 1 });
    R.add(`M4 -26C-20 -30 -32 -12 -34 6C-36 24 ${X - 1} 34 ${X} ${Y}C-26 50 -6 50 7 38L8 6Z`, dk(gw, .1), { sh: 5, rim: 1, bl: gore(-32, 0, 34, 40, 5, 241, 2.6, 5, 1.5), in: [...ck(hound(-44, -30, 12, 54, 3.1), .85), [`M-20 -20C-27 0 -26 20 -29 46M-10 0C-15 16 -13 30 -17 48M0 10C-2 24 0 34 -4 46`, '#0b0b1a', L.p ? .4 : .26, 2.4], ...bd(`M${X - 4} 40.5C-26 46 -8 45 9 33`)] });
  }
  if (L.tail) { R.add(cloth(-22, -12, 44 + P.w * 5, 112 + sw * 2 + P.w * 24, 11, 20, 3, tw, .7), dk(L.w, .06), { sh: 3, rim: 1, bl: gore(-44, 0, 26, 26, 4, 243, 2.4, 4.6, 1.5), in: [['M-24 -8C-30 8 -34 20 -44 34M-18 -6C-24 10 -28 24 -36 38', '#0b0b1a', .22, 1.8]] }) }
  R.add('M-20 2C-22 4 -24 5 -26 5.6C-24 7 -23 8 -22 8.6C-23 11 -25 13 -27 14.4C-23 15 -20 15 -18 14.6C-18 17 -19 19 -21 21C-15 21 -11 19.6 -8 17.6C-4 19 6 19 12 17L22 12C25 4 24 -10 18 -17C10 -24 -6 -25 -14 -18C-20 -12 -22 -6 -20 2Z', PWH, { sh: 6, rim: 1, ao: 1, bl: gore(-16, -10, 34, 24, 8, 245, 2.4, 5.6, .5), in: [[fur(54, -22, -18, 20, 17, 3.6, 41, 120), dk(PWH, .36), .5, .62]] });
  if (L.hat == 'nq') R.add('M9 -9C16 -10 26 -8 30 -4L30 2L8 2Z', PWH, { sh: 1.6, no: 1, nl: 1 });
  else {
  if (open > .05) R.add(`M7 9C12 13 22 13 27 8C27 ${12 + open * 9} 20 ${16 + open * 10} 14 ${15 + open * 9}C9 ${14 + open * 6} 7 12 7 9Z`, '#d8d2c6', { sh: 2, in: [[`M8 8H28V${12 + open * 5}C22 ${15 + open * 7} 13 ${15 + open * 6} 9 10Z`, '#4a0f18'], [ell(18, 14 + open * 7, 6, 4), '#d4566a'], [`M12 ${16 + open * 6}L13.6 ${10 + open * 5}L15.6 ${16 + open * 6}ZM22 ${15 + open * 6}L23.4 ${9 + open * 5}L25 ${15 + open * 6}Z`, '#fff6e0']] });
  R.add('M4 3C7 -5 20 -8 28 -4C33 0 32 9 25 12C16 15 4 13 4 3Z', '#f8f4ea', { sh: 3.6, hi: .5, bl: gore(7, 1, 20, 10, 5, 247, 1.6, 3.4, 0, 5, .8), in: [[fur(20, 5, -4, 26, 10, 2, 51, 150), '#b4ada0', .6, .5], ['M11 11C18 11.6 23 8 25 2', '#6b6058', .9, 1.4], [ell(11, 7, .9) + ell(14, 9, .9) + ell(9, 10, .9), '#8a8178']] });
  R.add('M21 -5C24 -8 31 -7 32 -3C32 1 28 3.4 25.6 2.4C22 1 20 -2 21 -5Z', '#17141a', { sh: 1.4, hi: .9 });
  R.add(`M11.6 11.8L13.2 ${15 + open}L15 12Z`, '#fff6e0', { sh: 1, no: 1 });
  }
  eye(R, 6, -4.6, 4, 3.8, { lid: .32, sl: 1.8, lc: '#bdb8ae', iris: L.e || (L.gold ? '#a8742a' : '#3f8fc4'), blink: B.blink });
  eye(R, 18.6, -6.2, 3.2, 3.5, { lid: .32, sl: -1.6, lc: '#bdb8ae', iris: L.e || (L.gold ? '#a8742a' : '#3f8fc4'), blink: B.blink, px: .3 });
  R.add('M-1 -11.4L11 -8L10.4 -5.6C6 -7.4 2 -8.6 -1.6 -8.8ZM15 -8.8L21.6 -11.4L21.6 -9L15.6 -6.4Z', '#77706a', { sh: 0, no: 1, nl: 1, hi: 0 });
  if (L.hat == 'nq') R.add('M.6 -7.4C3 -10.4 8 -10.6 10.8 -7.4C8 -8.8 4 -8.6 .6 -7.4L-2.6 -9.6L-.4 -6.6ZM14.6 -8.4C17 -11.4 21 -11.4 23 -8.8L25.6 -10.6L23.6 -7.4C21 -9.6 17.6 -9.8 14.6 -8.4Z', '#1a1418', { sh: 0, no: 1, nl: 1, hi: 0 });
  if (L.hat == 'sh') {
    const top = 'C26 -24 15 -34.4 1 -35C-17 -35.6 -29.6 -22 -30.4 -5', X = -33 - sw, white = !L.p,
      face = L.cobra ? `M26 -13.4${top}C-34 4 ${-45 - sw} 16 ${-48 - sw} 31C-38 35 -26 27 -19 13C-15 3 -9 -8 -2 -11.6C7 -15 17 -15.6 26 -13.4Z`
        : L.up ? `M25.4 -10${top}C-31 6 ${X} 16 ${X + 1} 27C-24 31 -15 25 -13 16C-12 8 -10 2 -6 -4C-1 -11 12 -13.6 25.4 -10Z`
          : `M25.4 -10${top}C-31 10 ${X - 2} 26 ${X} 39C-24 45 -10 47 4 44C6 36 -3 24 -6.6 12C-8 6 -8 0 -5.4 -4C-1 -11 12 -13.6 25.4 -10Z`,
      edge = L.cobra ? `M27 -12.4C17 -14.4 7 -14 -1 -10.6C-8 -7 -14 4 -18 14C-24 27 -36 34 -50 30.4` : L.up ? 'M26.4 -9C12 -12.4 -1 -9.6 -5 -3C-9 4 -11 10 -12 17' : 'M26.4 -9C12 -12.4 -1 -9.6 -5 -3C-8 4 -6 12 -3 20C0 28 6 36 4 45',
      fold = L.cobra ? 'M-25 -10C-29 4 -35 16 -43 28M-17 -11C-21 2 -26 13 -34 25M-9 -12C-14 -4 -17 4 -21 13' : L.up ? 'M-24 -8C-26 4 -26 14 -28 26M-15 -9C-19 2 -19 12 -21 25' : 'M-24 -8C-27 8 -25 24 -28 42M-16 -9C-21 6 -16 24 -19 44M-9 -4C-13 10 -8 26 -10 45';
    if (!L.cobra && !L.up) R.add(fringe([[X + 1, 40], [-22, 44.6], [-8, 46], [4, 44]], 5), white ? '#f3f1ea' : mixc(gw, L.p, .35), { sh: .4, hi: 0, no: 1, nl: 1 });
    R.add(face, gw, { sh: 6, rim: 1, hi: .5, bl: gore(-28, -26, 40, L.up || L.cobra ? 40 : 60, 9, 249, 2.6, 5.4, 1), in: [...ck(hound(-52, -40, 30, 50, 3.1), .92), [fold, '#0b0b1a', white ? .24 : .42, 2.6], [fold, '#fff', white ? .9 : .3, .9], ['M-22 -24C-12 -32 6 -34 20 -24M-14 -31C-4 -35 8 -34 16 -29', '#0b0b1a', white ? .2 : .34, 1.5], ...(L.cobra || L.up ? [] : bd(`M${X - 4} 35.4C-24 41 -10 42.6 8 39.6`)), ...bd(edge)] });
    agal(R);
    /* Bahrain: the end thrown up over the head */
    if (L.up) { const d = 'M-34 8C-43 -10 -38 -31 -21 -38.6C-6 -45 12 -42 20 -33C22 -28 18 -24 13 -25C3 -29 -9 -25 -15 -16C-19 -9 -18 0 -22 8C-25 13 -32 13 -34 8Z';
      R.add(d, gw, { sh: 4, rim: 1, ao: 1, hi: .5, bl: gore(-30, -34, 36, 26, 5, 261, 2.4, 4.6, 1.5), in: [...ck(hound(-48, -50, 26, 18, 3.1), .92), ['M-29 4C-36 -12 -30 -28 -15 -34C-6 -37 6 -36 14 -31M-25 4C-29 -10 -24 -22 -12 -28', '#0b0b1a', .4, 2.2], ['M-30 0C-34 -13 -28 -25 -14 -31', '#fff', .35, .9], ...bd('M14 -25C4 -29 -9 -25 -15 -16C-19 -9 -18 0 -23 10')] }) }
    /* Qatar: two long cords down the back */
    if (L.cobra) for (const [x, n] of [[-30, 0], [-26, 6]]) { const Q = x - 9 - sw * 1.5 - n * .3, Y = 44 - n; R.line(`M${x} -10C${x - 9} 4 ${Q + 1} 22 ${Q} ${Y}`, '#191920', 2.4).line(`M${x - .4} -9C${x - 9.4} 4 ${Q + .6} 22 ${Q - .4} ${Y}`, '#6b6b7a', .7, { no: 1, a: .8 }).add(`M${Q - 1.8} ${Y}L${Q - 4} ${Y + 11}L${Q + 4} ${Y + 11}L${Q + 1.8} ${Y}Z`, '#1c1c24', { sh: 1, in: [[`M${Q - 1.6} ${Y + 3}L${Q - 2.4} ${Y + 11}M${Q + .4} ${Y + 3}V${Y + 11}`, '#565664', .9, .8]] }).add(ell(Q, Y, 2.8), col, { sh: 1 }) }
    /* winter: the shemagh goes round the neck too */
    if (L.scarf) R.add('M-29 16C-16 24 6 26 22 15C27 17 28 24 25 28C10 38 -14 37 -31 28C-34 24 -33 18 -29 16Z', gw, { sh: 4.4, rim: 1, hi: .5, ao: 1, bl: gore(-20, 18, 40, 12, 4, 265, 2.2, 4.4, 1), in: [...ck(hound(-38, 10, 32, 42, 3.1), .92), ['M-30 21C-14 29 8 30 25 20M-26 26C-12 33 8 34 24 25', '#0b0b1a', .45, 2.2], ['M-28 19.6C-14 27 8 28 24 18', '#fff', .35, .9]] });
  } else if (L.hat == 'nq') niqab(R, L, sw, open, tw);
  else {
    /* a wrapped turban: the dome, then each turn of the cloth over the one before */
    const pr = L.p ? [[drops(-34, -46, 34, 6, 9.4, 0), L.p, .95], [drops(-34, -46, 34, 6, 9.4, 1), lt(L.p2, .35), 1], [drops(-34, -46, 34, 6, 9.4, 2), L.p2, 1]] : [],
      sel = d => L.p ? [[d, L.p, 1, 4.4], [d, L.p2, 1, 2.2], [d, L.w, 1, .8]] : [[d, '#c5c4c0', .55, 2.6], [d, '#fff', 1, 1.2]], cr = (d, a = .3) => [d, '#0b0b1a', L.p ? a : a * .8, 1.4];
    R.add('M-21 -18C-24 -36 -9 -45.4 4 -45C18 -44.4 26 -33 23.6 -19C10 -28 -8 -27 -21 -18Z', dk(L.w, .05), { sh: 4, rim: 1, hi: .5, in: [...pr, cr('M-14 -34C-6 -41 10 -42 18 -34M-17 -28C-6 -36 12 -36 21 -28')] });
    R.add('M-28 -10C-34 -23 -24 -36 -8 -38C9 -40 24 -35 28 -24C28.6 -20 26 -17.6 23 -18.6C12 -27 -5 -28 -14 -21C-19 -17 -23 -9 -28 -10Z', L.w, { sh: 3.4, rim: 1, ao: 1, hi: .5, in: [...pr, cr('M-27 -18C-22 -30 -4 -35 12 -32C18 -31 23 -28 27 -24'), ...sel('M-29 -9C-23 -10 -19 -18 -14 -21C-5 -28 12 -27 24 -17.6')] });
    R.add('M-27 -25C-24 -34 -14 -37 -7 -35C8 -31 21 -23 28.4 -13.6C30 -9 27 -5.4 23 -7C13 -16 -3 -22.6 -17 -23C-22 -23 -26 -22 -27 -25Z', lt(L.w, .06), { sh: 3, rim: 1, ao: 1, hi: .5, in: [...pr, cr('M-22 -29C-8 -31 14 -23 26 -11M-18 -33C-4 -32 14 -25 27 -14'), ...sel('M-26 -23.6C-3 -23.4 13 -16.6 24 -6')] });
    R.add('M-27.4 -3.4C-33.6 -11 -30 -21 -19 -24C-5 -27.4 10 -25 19 -18C22 -15 21 -11.6 17.6 -11.4C8 -16.4 -4 -15.4 -12.6 -9C-17.6 -5 -23 -.6 -27.4 -3.4Z', lt(L.w, .12), { sh: 3.2, rim: 1, ao: 1, hi: .6, bl: gore(-22, -22, 40, 14, 7, 251, 2.2, 5, .8), in: [...pr, cr('M-28 -11C-18 -20 2 -22 18 -15M-25 -18C-12 -24 6 -23 17 -18'), ...sel('M-28.6 -2.4C-22 -1.4 -18 -5 -12.6 -9C-4 -15.4 8 -16.4 19 -10.4')] });
  }
  if (P.champ) crown(R, 0, L.hat == 'sh' ? L.up ? -39 : -32 : L.hat == 'nq' ? -33 : -41, -4, 1.02);
  R.pop(); R.headEnd();
  /* near arm */
  const h = P.d ? B.hand(-20, -50) : [kf(a, [[0, -19], [.34, 2], [.48, -34], [.66, -32], [1, -19]]) + P.w * Math.sin(P.ph) * 9, kf(a, [[0, -25], [.34, -40], [.48, -34], [.66, -32], [1, -25]]) + B.br], hh = [h[0] - (h[0] + 19) * .12, h[1] - (h[1] + 67) * .12];
  paw(h[0], h[1], P.d ? 175 : 6, 0); sl(-19, -67, hh[0], hh[1], P.d ? -5 : 3, 25, 21, 0);
  if (L.em && !P.ko && !P.d) { const bx = h[0] + 4, by = h[1] + 6, z = sw * .5;
    R.line(`M${bx - 5} ${by + 9}C${bx - 5} ${by - 6} ${bx + 7} ${by - 6} ${bx + 7} ${by + 9}`, dk(col, .35), 1.8).add(`M${bx - 8 + z} ${by + 8}L${bx + 10 + z} ${by + 8}C${bx + 12 + z} ${by + 13} ${bx + 12.6 + z} ${by + 18} ${bx + 11 + z} ${by + 21}L${bx - 9 + z} ${by + 21}C${bx - 10.6 + z} ${by + 18} ${bx - 10 + z} ${by + 13} ${bx - 8 + z} ${by + 8}Z`, col, { sh: 2.4, hi: .8, ao: 1, in: [[`M${bx - 9 + z} ${by + 13}C${bx - 3 + z} ${by + 16.4} ${bx + 5 + z} ${by + 16.4} ${bx + 11 + z} ${by + 13}`, dk(col, .5), .7, 1.1]] }).add(ell(bx + 1 + z, by + 15.4, 1.7), '#efae2e', { sh: .6, hi: .9 }) }
  else if (!P.ko && !P.d) { const n = 10, bx = h[0] + 9, by = h[1] + 1, ls = sw * .9; let d = ''; for (let i = 0; i < n; i++) { const q = i / n * 6.283; d += ell(bx + Math.sin(q) * 4.4 + ls * (1 - Math.cos(q)) * .4, by + 7 - Math.cos(q) * 7, 1.9) }
    R.add(d, col, { sh: .8, hi: .9 }).add(`M${bx + ls - 1} ${by + 15}L${bx + ls * 1.3 - 2.4} ${by + 21}L${bx + ls * 1.3 + 2.4} ${by + 21}L${bx + ls + 1} ${by + 15}Z`, lt(col, .25), { sh: .8 }) }
  R.pop().pop();
}

const KINDS = {
  soldiers: { n: 'Soldiers', w: 'Combat knife', a: 'Steel plates', f: soldier, looks: SOL, tr: 'slash', hit: 'SLASH!' },
  bears: { n: 'Bears', w: 'Claws', a: 'Wooden vest', f: bear, looks: BEA, tr: 'claw', hit: 'MAUL!' },
  cats: { n: 'Cats', w: 'Frozen fish', a: 'Tuna can', f: cat, looks: CAT, tr: 'arc', hit: 'SLAP!' },
  ducks: { n: 'Ducks', w: 'Mallet', a: 'Swim ring', f: duck, looks: DUK, tr: 'arc', hit: 'SMASH!' },
  skeletons: { n: 'Skeletons', w: 'War hammer', a: 'Bucket', f: skeleton, looks: SKE, tr: 'arc', hit: 'CRACK!' },
  bags: { n: 'Paper bags', w: 'Nail bat', a: 'Bubble wrap', f: bag, looks: BAG, tr: 'arc', hit: 'BONK!' },
  rabbits: { n: 'Rabbits', w: 'Giant carrot', a: 'Cabbage leaves', f: rabbit, looks: RAB, tr: 'arc', hit: 'CRUNCH!' },
  polars: { n: 'Polar bears', w: 'Cane', a: 'Round shield', f: polar, looks: FAR, tr: 'arc', hit: 'WHACK!' }
};
const NEU = { t: 0, ph: 0, w: 0, a: 0, h: 0, d: 0, arm: 0, look: 0, champ: 0, col: '#4db8ff', sd: 0 };
/* draws one character standing at 0,0 */
function drawChar(g, kind, P, shadow = true) {
  P = Object.assign({}, NEU, P); const K = KINDS[kind], tm = g.getTransform(), R = new Rig(P.blood || 0, Math.hypot(tm.a, tm.b) < 1.2);
  if (shadow) { const r = g.createRadialGradient(0, 0, 2, 0, 0, 42); r.addColorStop(0, 'rgba(0,0,0,.62)'); r.addColorStop(1, 'rgba(0,0,0,0)'); g.save(); g.scale(1, .2); g.fillStyle = r; g.beginPath(); g.arc(0, 0, 42, 0, 7); g.fill(); g.restore() }
  K.f(R, P); R.draw(g, lt(P.col, .15), P.flash || 0);
  /* drops falling from the weapon */
  if (!P.a && !P.d && !P.ko) for (const [x, y, ph, k] of R.D) { const u = (P.t * .62 + ph + (P.sd || 0) * .37) % 1; if (y > -4) continue; g.fillStyle = '#b01020'; if (u < .45) { const z = u / .45 * 2 * k; g.beginPath(); g.ellipse(x, y + z, z * .75, z * 1.25, 0, 0, 7); g.fill() } else if (u < .85) { const v = (u - .45) / .4, Y = y + (-y) * v * v; g.beginPath(); g.moveTo(x, Y - 5 * v - 2.6); g.quadraticCurveTo(x + 2.4, Y + .6, x, Y + 1.6); g.quadraticCurveTo(x - 2.4, Y + .6, x, Y - 5 * v - 2.6); g.fill() } else { const v = (u - .85) / .15; g.globalAlpha = 1 - v; g.beginPath(); g.ellipse(x, 0, 2 + 5 * v, .8 + v, 0, 0, 7); g.fill(); g.globalAlpha = 1 } }
  /* the swing's trail */
  if (P.a > .37 && P.a < .64) {
    const k = clamp((P.a - .37) / .11, 0, 1), o = 1 - clamp((P.a - .46) / .18, 0, 1); g.save(); g.globalCompositeOperation = 'lighter'; g.lineCap = 'round';
    const blade = (cx, cy, r, w, a0, a1, c, al) => { const N = 18; g.globalAlpha = al * o; g.fillStyle = c; g.beginPath(); for (let i = 0; i <= N; i++) { const t = a0 + (a1 - a0) * i / N; g.lineTo(cx + Math.cos(t) * r, cy + Math.sin(t) * r) } for (let i = N; i >= 0; i--) { const t = a0 + (a1 - a0) * i / N, q = r - w * i / N; g.lineTo(cx + Math.cos(t) * q, cy + Math.sin(t) * q) } g.fill() };
    if (K.tr == 'claw') for (let i = 0; i < 4; i++) blade(-6, -62, 74 - i * 9, 5, -1.9, -1.9 + 2.5 * k, i % 2 ? '#fff' : P.col, .8);
    else if (K.tr == 'slash') { g.globalAlpha = o * .9; for (const [y, w, c] of [[-60, 9, P.col], [-60, 4, '#fff']]) { g.fillStyle = c; g.beginPath(); g.moveTo(4, y - w * .2); g.lineTo(4 + 84 * k, y + 4); g.lineTo(16, y + w); g.fill() } }
    else { blade(8, -48, 86, 30, -2.5, -2.5 + 3 * k, P.col, .5); blade(8, -48, 86, 13, -2.3, -2.3 + 2.8 * k, '#fff', .75) }
    g.restore();
  }
}
return {draw:drawChar,K:KINDS}})();
/* ---- the app side of the new look: turns a fighter of the Arena into a pose, keeps each one as its own small picture (refreshed in turns,
   so a full Arena stays light), and the blood that builds up with every knockout (Arena > Bloodier with every knockout) ---- */
var NL=true,NS=.7,NLX=-110,NLY=-184,NLW=240,NLH=220,NLF=[],NLP=[];
var NLM={soldiers:[20,-80],bears:[34,-80],cats:[24,-70],ducks:[34,-70],skeletons:[20,-79],bags:[14,-47],rabbits:[24,-72],polars:[34,-84]},NLHH={soldiers:87,bears:83,cats:84,ducks:78,skeletons:87,bags:77,rabbits:102,polars:98};
function GORE(){return NL&&!!CFG.bloody&&(CFG.kind=='bags'||CFG.kind=='skeletons'||CFG.blood!==false)}
function nlLook(e){return (e.nl==null?e.seed||0:e.nl)%NLC.K[CFG.kind].looks.length}   /* polar bears have thirteen looks, the others four */
function nlUp(){return CFG.kind=='cats'||CFG.kind=='ducks'||CFG.kind=='rabbits'}   /* these come down on their feet */
function nlPose(e){
  var sT=e.swT||SWING,left=e.shield-T,P={t:T,sd:e.ph,ph:e.p,w:e.dead?0:e.wa||0,look:nlLook(e),col:hexOf(e.color),champ:e.king&&!e.dead?1:0,blood:GORE()?e.blood||0:BLD()&&e.wins>0?1:0};
  if(e.dead){P.ko=1;P.h=.5;P.arm=0;return P}
  if(e.swing>0)P.a=Math.min(.999,Math.max(.001,(sT-e.swing)/sT));
  if(e.hurt>0)P.h=Math.min(1,(HURT-e.hurt)/.09);
  if(e.flash>0)P.flash=.75;
  if(left>0){if(e.dress>0){P.arm=e.dress<.62?1:0;if(e.dress>.62){P.d=1;P.up=1}else if(e.dress>.47)P.flash=.6}else P.arm=left>2||Math.sin(T*18)>0?1:0}
  if(e.fall>0){P.w=0;if(CFG.kind=='cats'){P.w=.7;P.ph=T*16}else{P.d=1;P.up=1}}
  else if(e.rz&&e.land>0){P.d=1;P.up=1;P.w=0}
  else if(e.dn>0){P.d=1;P.w=0}
  else if(e.et>=0){P.d=1;P.eat=e.et<.4?EO(e.et/.4):e.et<1?1:1-EO(Math.min(1,(e.et-1)/.5));P.mo=NLM[CFG.kind]||NLM.soldiers}
  else if(e.ult>0){P.d=1;P.up=1}
  return P}
function nlShot(e,k){   /* k = pixels per character unit */
  var w=Math.ceil(NLW*k),h=Math.ceil(NLH*k),c=e.nc;
  if(!c||c.width<w||c.height<h){c=e.nc=document.createElement('canvas');c.width=Math.ceil(w*1.12);c.height=Math.ceil(h*1.12);e.ng=c.getContext('2d')}
  var g=e.ng;g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,c.width,c.height);g.setTransform(k,0,0,k,-NLX*k,-NLY*k);e.n3=0;
  NLC.draw(g,CFG.kind,nlPose(e),false);e.nk=k;e.nw=w;e.nh=h;e.nt=T;e.nkind=CFG.kind}
/* who gets a fresh picture this frame: anyone in the middle of a hit, then whoever has waited longest */
function nlPlan(list){if(!NL)return;n3Want();if(is3()){try{n3Plan(list);return}catch(x){N3S=-1;console.log('3D style off:',x)}}var left=5,wait=[];
  try{list.forEach(function(e){var k=NS*e.s*U*DPR;if(!e.nc||e.n3||e.nkind!=CFG.kind||(e.swing>0||e.hurt>0||e.flash>0)&&T-e.nt>.014||Math.abs(e.nk/k-1)>.06){nlShot(e,k);left--}else if(!(e.dead&&e.nko)&&T-e.nt>.031)wait.push(e);if(e.dead)e.nko=1});
    wait.sort(function(a,b){return a.nt-b.nt}).slice(0,Math.max(2,left)).forEach(function(e){nlShot(e,NS*e.s*U*DPR)})}
  catch(x){NL=false;console.log('new look off:',x)}}
function nlDraw(e,u,tq,ld){var a,q;if(is3()&&e.n3){n3Draw(e,u,ld);return}
  ctx.scale(e.s*u*e.dir*tq,e.s*u);
  if(!e.dead&&e.fall<=0&&!(e.rz&&e.land>0))fun(e,0,0);
  if(e.dead){if(e.dv===2){ctx.translate(0,e.ky/(e.s*u)-42);ctx.rotate(ld*e.dt*9);ctx.translate(0,42)}
    else if(e.dv!==3){q=Math.min(1,e.dt/.4);var q1=Math.min(1,e.dt/.55);a=e.dv===1?(q1<.3?.25*(q1/.3):.25-1.75*Math.pow((q1-.3)/.7,2)):1.5*q*q;ctx.translate(0,-(CFG.kind=='bears'||CFG.kind=='polars'?28:21)*Math.abs(Math.sin(a)));ctx.rotate(ld*a)}}
  else if(e.fall>0){if(nlUp())a=Math.sin(T*7)*.12;else a=e.fv===0?-1.35+Math.sin(T*5)*.12:e.fv===1?T*8:Math.sin(T*9)*.18;ctx.translate(0,-42);ctx.rotate(a);ctx.translate(0,42)}
  else if(e.rz&&e.land>0){q=EO(Math.max(0,Math.min(1,((RISE-e.land)-.6)/1)));ctx.beginPath();ctx.rect(-150,-300,300,301);ctx.clip();ctx.translate(Math.sin(T*40)*(1-q)*.8,(1-q)*98)}
  else if(e.land>0){q=e.land/LAND;if(e.fv===2||nlUp())ctx.scale(1+.18*Math.sin(q*Math.PI),1-.22*Math.sin(q*Math.PI));
    else{var h=q>.45?1:q/.45;a=(e.fv===0?-1.5:1.5)*h*h;ctx.translate(0,-18*Math.abs(Math.sin(a)));ctx.rotate(a)}}
  if(e.nc)ctx.drawImage(e.nc,0,0,e.nw,e.nh,NLX*NS,NLY*NS,NLW*NS*e.nw/(NLW*e.nk),NLH*NS*e.nh/(NLH*e.nk));
  if(e.et>=0&&e.et<.72&&!e.dead){var m=NLM[CFG.kind]||NLM.soldiers,k=e.et<.4?EO(e.et/.4):1;pizza(e,0,(16+(m[0]-16)*k+6)*NS,(-45+(m[1]+45)*k-6)*NS)}}
/* the blood on the ground and in the air */
function nlStain(x,y,r,a){NLF.push({x:x,y:y,r:r,a:a,g:0,l:12,b:r>20*U*NS?[-.95,-.5,.45,.9,.1].map(function(q){return [q+rnd(-.15,.15),rnd(-.1,.12),rnd(.28,.55)]}):[]});if(NLF.length>80)NLF.splice(0,NLF.length-80)}
function nlGush(x,y,d,n){if(!GORE())return;n=Math.min(n,Math.max(0,220-NLP.length));for(var i=0;i<n;i++){var a=rnd(-1.25,.45),s=rnd(50,270)*U;NLP.push({x:x+rnd(-5,5)*U,y:y+rnd(-8,8)*U,vx:Math.cos(a)*s*(d||1)+rnd(-40,40)*U,vy:Math.sin(a)*s-40*U,r:(Math.random()<.22?rnd(2.2,3.6):rnd(.8,2))*U,c:pick(['#a80f1d','#c4152a','#86101c']),gy:Math.min(H-1,G+rnd(-1,8)*U)})}}
function nlStep(dt){if(is3())n3Step(dt);
  ents.forEach(function(e){var to=Math.min(6,e.wins);if(e.blood==null||e.blood>to)e.blood=0;if(e.blood<to)e.blood=Math.min(to,e.blood+dt*2.6);
    if(!GORE())return;
    if(e.dead&&is3())return;if(e.dead){if(e.dv<2&&e.dt>.5&&!e.pool){e.pool=1;nlGush(e.x,G-10*U,e.fd,8);nlStain(e.x+e.fd*14*e.s*U,Math.min(H-3,G+3*U),30*e.s*U,.9)}return}
    if(e.blood>2&&e.wa>.6&&e.fall<=0&&Math.abs(e.x-(e.trail||-999))>18*U){e.trail=e.x;e.odd=!e.odd;nlStain(e.x-e.dir*5*U,G+(e.odd?1:4)*U,rnd(2.8,4.2)*U*Math.min(1.4,e.blood/4+.3),.6)}});
  NLP.forEach(function(p){p.vy+=720*U*dt;p.x+=p.vx*dt;p.y+=p.vy*dt;if(p.y>p.gy&&p.vy>0){p.off=1;if(Math.random()<.5)nlStain(p.x,p.gy,p.r*rnd(1,1.9),.8)}});NLP=NLP.filter(function(p){return !p.off});
  NLF.forEach(function(f){f.l-=dt;f.g=Math.min(1,f.g+dt*(f.b.length?1.1:9))});NLF=NLF.filter(function(f){return f.l>0})}
function nlUnder(){if(N3F.length)n3Fx(true);if(!NLF.length)return;ctx.save();var o=function(f,q,z,dy){ctx.beginPath();ctx.ellipse(f.x,f.y-dy,q*z,q*.24*z,0,0,7);f.b.forEach(function(b){ctx.moveTo(f.x+b[0]*q+b[2]*q*z,f.y+b[1]*q-dy);ctx.ellipse(f.x+b[0]*q,f.y+b[1]*q-dy,b[2]*q*z,b[2]*q*.24*z,0,0,7)});ctx.fill()};
  NLF.forEach(function(f){var q=f.r*Math.sqrt(f.g);ctx.globalAlpha=f.a*Math.min(1,f.l/3);ctx.fillStyle=f.b.length?'#5c0711':'#7c0b17';o(f,q,1,0);if(f.b.length){ctx.fillStyle='#980f1d';o(f,q,.82,q*.02);ctx.globalAlpha*=.4;ctx.fillStyle='#ff9c94';ctx.beginPath();ctx.ellipse(f.x-q*.35,f.y-q*.08,q*.22,q*.025,0,0,7);ctx.fill()}});ctx.restore()}
function nlOver(){if(N3F.length)n3Fx(false);NLP.forEach(function(p){var v=Math.hypot(p.vx,p.vy)||1,L=Math.min(3.2,1+v/(150*U));ctx.save();ctx.translate(p.x,p.y);ctx.rotate(Math.atan2(p.vy,p.vx));ctx.fillStyle=p.c;ctx.beginPath();ctx.ellipse(0,0,p.r*L*.8,p.r*.8,0,0,7);ctx.fill();ctx.restore()})}
/* Arena > Characters: the four looks, then armor, a hit, three knockouts and the champion */
function nlLineup(){DPR=Math.min(3,window.devicePixelRatio||1);W=innerWidth||400;H=innerHeight||200;cv.width=Math.round(W*DPR);cv.height=Math.round(H*DPR);ctx.setTransform(DPR,0,0,DPR,0,0);ctx.clearRect(0,0,W,H);T=4.2;U=1;
  var rows=[[{},{},{},{}],[{arm:1},{a:.5},{w:3},{w:6,s:1.16,k:1}]],gx=76,gy=112,k=Math.min(W/(gx*4+14),H/(gy*2+34)),n=0;
  rows.forEach(function(r,ri){r.forEach(function(q,i){var e=mk({c:COLORS[(n*3)%COLORS.length],s:q.s||1,w:q.w||0,armor:q.arm});n++;e.nl=ri&&NLC.K[CFG.kind].looks.length>4?i+7:i;e.wa=0;e.blood=q.w||0;e.king=q.k;
    if(q.a){e.swT=1;e.swing=1-q.a}ctx.save();ctx.translate(W/2+(i-1.5)*gx*k-3*k,H/2+(ri?gy+10:0)*k-6*k);soft(0,2*k,30*e.s*k,7*e.s*k,.5);if(is3())n3Shot(e,NS*e.s*k*DPR);else nlShot(e,NS*e.s*k*DPR);nlDraw(e,k,1,1);ctx.restore()})})}
"""
