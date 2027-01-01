"""1.22.4: the Arena's 3D style (Overlays > Arena > Style). ENGINE: the characters as light polygon models (rounded by subdivision), their paint, ink lines and
every move, drawn by the graphics card on the computer that shows the overlay. The page fetches it from /overlay/arena3d.js only while this style is on, so the
classic style stays as light as before, and the server only ever sends this one small file. GAME: the part inside the overlay page (core/overlays.py, /*NLOOK*/).
The rules stay in core/arena.py. Without a graphics card, or when the drawing fails, the classic style draws instead, by itself."""

import hashlib

ENGINE = r"""
window.NL3D = function (KINDS) {
const NLC = { K: KINDS };
/* ---- 1. the modelling kit: polygon cages, panels cut into them, and Catmull-Clark subdivision with creases ---- */
const TAU = Math.PI * 2, clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const mul = (a, b) => { const o = new Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3]; return o };
const T = (x, y, z) => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1], S = (x, y = x, z = x) => [x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1], I = S(1);
const RX = a => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1] };
const RY = a => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1] };
const RZ = a => { const c = Math.cos(a), s = Math.sin(a); return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1] };
const mm = (...m) => m.reduce(mul), at = (m, v) => [0, 1, 2].map(i => m[i] * v[0] + m[4 + i] * v[1] + m[8 + i] * v[2] + m[12 + i]);
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const crs = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], len = a => Math.hypot(...a), nrm = a => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l] };
const lerp3 = (a, b, k) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
const EK = (a, b) => a < b ? a * 1048576 + b : b * 1048576 + a;
const fnorm = (V, f) => { let n = [0, 0, 0]; for (let i = 0; i < f.length; i++) { const a = V[f[i]], b = V[f[(i + 1) % f.length]]; n[0] += (a[1] - b[1]) * (a[2] + b[2]); n[1] += (a[2] - b[2]) * (a[0] + b[0]); n[2] += (a[0] - b[0]) * (a[1] + b[1]) } return n };   /* area-weighted */
const cen = (V, f) => { const c = [0, 0, 0]; f.forEach(i => { c[0] += V[i][0]; c[1] += V[i][1]; c[2] += V[i][2] }); return c.map(x => x / f.length) };

class Model {
  constructor() { this.parts = [] }
  /* any cage: rings of points joined with quads, closed at both ends */
  rings(bone, M, R, m, o = {}) {
    const V = [], F = [], n = R[0].length, E = new Map(), md = o.md || [];
    R.forEach(r => r.forEach(p => V.push(p)));
    const side = {}; for (let i = 0; i < R.length - 1; i++) for (let k = 0; k < n; k++) { const k2 = (k + 1) % n; side[i + '_' + k] = F.length; F.push({ i: [i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k], m: md[i] == null ? m : md[i] }) }
    F.push({ i: [...Array(n).keys()].reverse(), m: o.mb == null ? m : o.mb }); F.push({ i: [...Array(n).keys()].map(k => (R.length - 1) * n + k), m: o.mt == null ? m : o.mt });
    side.bot = F.length - 2; side.top = F.length - 1;
    /* panels: [ring, side, inset, depth, material]: an inset, then an extrude along the face */
    for (const [a, k, ins, dep, pm, wall] of o.p || []) { const id = side[k == null ? a : a + '_' + k], f = F[id]; const q = f.i.map(i => V[i]), N = nrm(fnorm(V, f.i)), c = cen(V, f.i); let r;
      if (q.length == 4) { const w = (len(sub(q[1], q[0])) + len(sub(q[2], q[3]))) / 2, h = (len(sub(q[3], q[0])) + len(sub(q[2], q[1]))) / 2, u = Math.min(.42, ins / w), v = Math.min(.42, ins / h), bi = (s, t) => lerp3(lerp3(q[0], q[1], s), lerp3(q[3], q[2], s), t); r = [bi(u, v), bi(1 - u, v), bi(1 - u, 1 - v), bi(u, 1 - v)] }
      else r = q.map(p => lerp3(p, c, clamp(ins / len(sub(p, c)), 0, .8)));
      const b = V.length, L = r.length; r.forEach(p => V.push(p)); r.forEach(p => V.push(add(p, N, dep)));
      for (let i = 0; i < L; i++) { const j = (i + 1) % L; F.push({ i: [f.i[i], f.i[j], b + j, b + i], m: f.m }, { i: [b + i, b + j, b + L + j, b + L + i], m: wall == null ? (dep < 0 ? 2 : pm) : wall }); E.set(EK(b + i, b + j), [2, 1]); E.set(EK(b + L + i, b + L + j), [1.6, 0]) }
      f.i = r.map((_, i) => b + L + i); f.m = pm }
    return this.finish(bone, M, V, F, E, o);
  }
  finish(bone, M, V, F, E, o) {
    let W = V.map(p => at(M, p)); if (dot(crs(M.slice(0, 3), M.slice(4, 7)), M.slice(8, 11)) < 0) F.forEach(f => f.i.reverse());
    /* creases: every edge that really bends keeps a tight bevel; ink where it bends a lot or the paint changes */
    const ad = new Map(); F.forEach((f, x) => f.i.forEach((a, i) => { const k = EK(a, f.i[(i + 1) % f.i.length]); (ad.get(k) || ad.set(k, []).get(k)).push(x) }));
    const th = Math.cos((o.th || 24) * Math.PI / 180), ik = Math.cos((o.ik || 62) * Math.PI / 180), N = F.map(f => nrm(fnorm(W, f.i)));
    ad.forEach((q, k) => { if (E.has(k) || q.length < 2) return; const d = dot(N[q[0]], N[q[1]]), pm = F[q[0]].m != F[q[1]].m; if (d < th || pm) E.set(k, [o.s == null ? 1.5 : o.s, pm || d < ik && !o.noink ? 1 : 0]) });
    let mx = 0; for (const k of [0, 1, 2]) { let a = 1e9, b = -1e9; for (const v of W) { a = Math.min(a, v[k]); b = Math.max(b, v[k]) } mx = Math.max(mx, b - a) } this.parts.push({ v: W, f: F, e: E, bone, sk: o.sk, big: mx > (o.lod || 7) ? 1 : 0 }); return this;
  }
  /* a chamfered box that changes size along y. ring = [y, half width, half depth, chamfer, x, z] */
  loft(bone, M, L, m, o) { return this.rings(bone, M, L.map(([y, w, d, c = .3, x = 0, z = 0]) => { const q = Math.min(w, d) * c * 1.6, a = w - Math.min(q, w * .8), b = d - Math.min(q, d * .8); return [[a, d], [w, b], [w, -b], [a, -d], [-a, -d], [-w, -b], [-w, b], [-a, d]].map(([X, Z]) => [X + x, y, Z + z]) }), m, o) }
  box(bone, M, w, h, d, m, o = {}) { const c = o.c == null ? .3 : o.c, k = o.k == null ? 1 : o.k; return this.loft(bone, M, [[-h / 2, w / 2, d / 2, c], [h / 2, w / 2 * k, d / 2 * (o.kz == null ? k : o.kz), c]], m, o) }
  /* round things. ring = [y, radius] */
  cyl(bone, M, L, m, o = {}) { const n = o.n || 10; return this.rings(bone, M, L.map(([y, r]) => [...Array(n).keys()].map(i => { const a = -(i + .5) / n * TAU; return [Math.sin(-a) * r, y, Math.cos(a) * r] })), m, { th: 46, ...o }) }
  /* a blade / horn / fin along a path in the xy plane. point = [x, y, half width, half thickness] */
  blade(bone, M, L, m, o = {}) { return this.rings(bone, M, L.map(([x, y, w, d], i) => { const a = L[Math.max(0, i - 1)], b = L[Math.min(L.length - 1, i + 1)], t = nrm([b[0] - a[0], b[1] - a[1], 0]), s = [t[1], -t[0]], e = o.e == null ? .45 : o.e; return [[w * e, d], [w, 0], [w * e, -d], [-w * e, -d], [-w, 0], [-w * e, d]].map(([u, z]) => [x + s[0] * u, y + s[1] * u, z]) }), m, { ik: 50, ...o }) }
}
/* one step of Catmull-Clark; s = how many more steps an edge stays sharp */
function subdivide(P) {
  const V = P.v, F = P.f, ed = new Map(), vf = V.map(() => []), ve = V.map(() => []);
  F.forEach((f, x) => f.i.forEach((a, i) => { const b = f.i[(i + 1) % f.i.length], k = EK(a, b); let e = ed.get(k); if (!e) { const t = P.e.get(k) || [0, 0]; e = { a, b, f: [], s: t[0], k: t[1] }; ed.set(k, e); ve[a].push(e); ve[b].push(e) } e.f.push(x); vf[a].push(x) }));
  const fp = F.map(f => cen(V, f.i)), O = [], E = new Map();
  V.forEach((p, v) => { const n = vf[v].length; let q = [0, 0, 0], r = [0, 0, 0]; vf[v].forEach(x => q = add(q, fp[x], 1 / n)); ve[v].forEach(e => r = add(r, lerp3(V[e.a], V[e.b], .5), 1 / ve[v].length));
    const sm = [0, 1, 2].map(i => (q[i] + 2 * r[i] + (n - 3) * p[i]) / n), sh = ve[v].filter(e => e.s > 0); let o = sm;
    if (sh.length >= 2) { const k = Math.min(1, sh.reduce((a, e) => a + e.s, 0) / sh.length); let c = p; if (sh.length == 2) { const [a, b] = sh.map(e => V[e.a == v ? e.b : e.a]); c = [0, 1, 2].map(i => (6 * p[i] + a[i] + b[i]) / 8) } o = lerp3(sm, c, k) } O.push(o) });
  const nf = O.length; fp.forEach(p => O.push(p));
  ed.forEach(e => { const m = lerp3(V[e.a], V[e.b], .5), sm = e.f.length < 2 ? m : lerp3(m, lerp3(fp[e.f[0]], fp[e.f[1]], .5), .5); e.p = O.length; O.push(lerp3(sm, m, clamp(e.s, 0, 1))); if (e.s > 0 || e.k) { const t = [Math.max(0, e.s - 1), e.k]; E.set(EK(e.a, e.p), t); E.set(EK(e.b, e.p), t) } });
  const G = []; F.forEach((f, x) => { const n = f.i.length; f.i.forEach((a, i) => G.push({ i: [a, ed.get(EK(a, f.i[(i + 1) % n])).p, nf + x, ed.get(EK(a, f.i[(i + n - 1) % n])).p], m: f.m })) });
  return { v: O, f: G, e: E, bone: P.bone, sk: P.sk, big: P.big };
}
/* parts -> shared points (16 bytes each), triangles and ink edges for the graphics card */
function bake(parts, flat) {
  const P16 = [], N8 = [], idx = [], ink = [], iN = [], iX = [], wire = []; let faces = 0, nv = 0, ni = 0; const q = v => Math.round(v * 128), b8 = v => Math.round(v * 127);
  for (const P of parts) {
    const V = P.v, BN = V.map(v => Math.round((P.sk ? P.sk(v) : P.bone) * 1024)), N = P.f.map(f => fnorm(V, f.i)), U = N.map(nrm), vf = V.map(() => []); P.f.forEach((f, x) => f.i.forEach(a => vf[a].push(x))); faces += P.f.length;
    const sn = V.map((_, a) => { let s = [0, 0, 0]; for (const x of vf[a]) s = add(s, U[x]); return nrm(s) }), seen = V.map(() => []);
    P.f.forEach((f, x) => { const c = f.i.map(a => { let s = U[x]; if (!flat) { s = [0, 0, 0]; for (const y of vf[a]) if (dot(U[x], U[y]) > .8) s = add(s, N[y]); s = nrm(s) } const e = seen[a]; for (const w of e) if (w[1] == f.m && dot(w[2], s) > .999) return w[0]; const v = V[a]; P16.push(q(v[0]), q(v[1]), q(v[2]), BN[a]); N8.push(b8(s[0]), b8(s[1]), b8(s[2]), f.m, b8(sn[a][0]), b8(sn[a][1]), b8(sn[a][2]), 0); e.push([nv, f.m, s]); return nv++ }); for (let i = 1; i < c.length - 1; i++) idx.push(c[0], c[i], c[i + 1]) });
    P.e.forEach((t, k) => { if (!t[1]) return; const b = k % 1048576, a = (k - b) / 1048576; if (!V[a] || !V[b]) return; for (const [u, w, s] of [[a, b, 1], [a, b, -1], [b, a, -1], [b, a, 1]]) { ink.push(q(V[u][0]), q(V[u][1]), q(V[u][2]), BN[u], q(V[w][0]), q(V[w][1]), q(V[w][2]), s) } iX.push(ni, ni + 1, ni + 2, ni + 1, ni + 3, ni + 2); ni += 4 });
    if (flat != null) { const z = new Set(); P.f.forEach(f => f.i.forEach((a, i) => { const b = f.i[(i + 1) % f.i.length], k = EK(a, b); if (z.has(k)) return; z.add(k); for (const u of [a, b]) wire.push(q(V[u][0] + sn[u][0] * .06), q(V[u][1] + sn[u][1] * .06), q(V[u][2] + sn[u][2] * .06), BN[u]) })) }
  }
  return { p: new Int16Array(P16), n: new Int8Array(N8), i: new Uint32Array(idx), ink: new Int16Array(ink), ii: new Uint32Array(iX), wire: new Int16Array(wire), faces, bytes: P16.length * 2 + N8.length + idx.length * 4 + ink.length * 2 + iX.length * 4 };
}
/* ---- 2. the look: hard-edged light, cast shadows, ink outlines ---- */
const GLS = window.NL3D_SIZE || 768, SM = 1024, cv3 = document.createElement('canvas'); cv3.width = cv3.height = GLS;
const gl = cv3.getContext('webgl2', { antialias: true, alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, failIfMajorPerformanceCaveat: true });
if (!gl) throw Error('no graphics card');
{ const x = gl.getExtension('WEBGL_debug_renderer_info'), n = String(x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : ''); if (/swiftshader|llvmpipe|basic render|software/i.test(n)) throw Error('no graphics card: ' + n) }
const prog = (v, f) => { const p = gl.createProgram(); for (const [t, s] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const h = gl.createShader(t); gl.shaderSource(h, '#version 300 es\nprecision highp float;\n' + s); gl.compileShader(h); if (!gl.getShaderParameter(h, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(h)); gl.attachShader(p, h) } ['p', 'n', 's', 'm'].forEach((a, i) => gl.bindAttribLocation(p, i, a)); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p)); const u = {}; for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) - 1; i >= 0; i--) { const x = gl.getActiveUniform(p, i).name; u[x.replace('[0]', '')] = gl.getUniformLocation(p, x) } return { p, u } };
const VH = 'uniform mat4 B[24],VP,LP;uniform float px;mat4 bm(float b){int i=int(b+.001);float f=b-float(i);return f<.004?B[i]:B[i]*(1.-f)+B[i+1]*f;}';
const NOISE = `float h3(vec3 p){p=fract(p*.3183+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float ns(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z);}`;
/* dissolving: a noise eats the picture away, its edge glows in the viewer's colour */
const DS = NOISE + 'uniform float dis;float gn(vec3 p){return ns(p*.09)*.72+ns(p*.26)*.28;}';
const pFill = prog(VH + `layout(location=0)in vec4 ap;layout(location=1)in vec4 an;layout(location=2)in vec4 aq;out vec3 N,W,O,Q;out vec4 LQ;flat out int K;void main(){vec3 p=ap.xyz/128.,n=an.xyz/127.,s=aq.xyz/127.;vec2 m=vec2(an.w,ap.w/1024.);mat4 b=bm(m.y);vec4 w=b*vec4(p,1.);W=w.xyz;O=p;Q=p;N=mat3(b)*n;K=int(m.x);LQ=LP*w;gl_Position=VP*w;}`,
`in vec3 N,W,O,Q;in vec4 LQ;flat in int K;out vec4 o;uniform vec3 pal[48],shd[48],acc,L,E,rimC;uniform float ty[48];uniform float glow,dmg,flash,mode,tone,seed;uniform highp sampler2DShadow sm;uniform vec4 tint;${DS}
float st(float e,float x){float w=max(fwidth(x)*.8,.004);return smoothstep(e-w,e+w,x);}
void main(){float gd=dis>0.?gn(O+seed)-dis*1.12+.06:1.;if(gd<0.)discard;vec3 n=normalize(N),v=normalize(E-W);int Y=int(ty[K]+.5);float d=dot(n,L)*.5+.5;
 if(mode>.5){vec3 g=mix(vec3(.30,.33,.42),vec3(.86,.88,.93),d);o=vec4(g,1.);return;}
 vec3 q=LQ.xyz/LQ.w*.5+.5;float s=0.;for(int i=0;i<9;i++)s+=texture(sm,vec3(q.xy+vec2(i%3-1,i/3-1)*.0014,q.z-.004-.006*(1.-max(0.,dot(n,L)))));s=smoothstep(.38,.62,s/9.);
 vec3 c=pal[K],k=shd[K];
 if(Y==3){o=vec4(mix(c,vec3(1.),flash),1.);return;}
 float z=0.,z2=0.,hr=0.;
 if(Y==4||Y==5){float f=ns(vec3(Q.x*.9,Q.y*.22,Q.z*.9));d+=(f-.5)*.13;vec2 h=vec2(atan(Q.x,Q.z)*11.,Q.y+Q.z*.12)*vec2(.36,.19);h.x+=.5*mod(floor(h.y),2.);vec2 j=floor(h);float e=h3(vec3(j,float(K)));vec2 u=fract(h)-.5;hr=step(.6,e)*(1.-st(.055,abs(u.x+u.y*.3+(e-.75)*1.2)))*(1.-st(.3+.1*e,abs(u.y)))*(1.-smoothstep(.05,.16,fwidth(h.y)));}
 if(Y==5){float e=Q.y*.42+abs(Q.x)*.16+sin(Q.x*.35)*.5;z=st(.72,sin(e*2.1))*st(.34,ns(vec3(Q.x*.12,Q.y*.3,Q.z*.12)))*st(-6.,-Q.z);}
 if(Y==6){vec2 h=vec2(atan(Q.x,Q.z)*13.,Q.y)*.56;vec2 i=floor(h),f=fract(h);float ck=mod(i.x+i.y,2.);z=ck*step(.08,f.x)*step(.08,f.y);z=max(z,step(abs(f.x-f.y),.13)*(1.-ck));}
 if(n.y>.8&&Y==6){vec2 h=Q.xz*.56;vec2 i=floor(h),f=fract(h);z=mod(i.x+i.y,2.)*step(.08,f.x)*step(.08,f.y);}
 if(Y==13){vec2 h=vec2(atan(Q.x,Q.z)*14.,Q.y)*.15;h.x+=.5*mod(floor(h.y),2.);vec2 u=(fract(h)-vec2(.5,.42))*vec2(1.,.9);u.x*=1.+max(0.,u.y)*2.6;float l=length(u);z=1.-st(.24,l);z2=1.-st(.11,l);}
 if(Y==14)z=step(.5,fract(atan(Q.x,Q.z)*4.6+Q.y*.3));
 if(Y==15)z=step(.52,fract(Q.y*.42));
 if(Y==7)z=step(.5,fract(Q.x*.105+.25));
 if(Y==8)z=st(.55,ns(Q*vec3(.13,.2,.13)+3.));
 if(Y==9){vec2 h=vec2(Q.z+Q.x*.2,Q.y)*vec2(.2,.28);h.x+=mod(floor(h.y),2.)*.5;vec2 f=fract(h)-vec2(.5,1.);z=st(.86,length(f*vec2(1.7,1.)))*.55;}
 if(Y==10)z=st(.6,ns(Q*vec3(.7,.7,.13)))*.7;
 if(Y>=5){c=mix(c,pal[K+1],z);k=mix(k,shd[K+1],z);if(z2>0.){c=mix(c,pal[K+2],z2);k=mix(k,shd[K+2],z2);}}
 float a=st(.55,d)*s,b=st(.27,d);
 vec3 r=mix(k*.62,k,b);r=mix(r,c,a);
 /* comic dots where the light turns into shadow */
 vec2 g=mat2(.8,-.6,.6,.8)*gl_FragCoord.xy/tone;float dd=length(fract(g)-.5);r=mix(r,mix(k,c,.27),(1.-a)*b*step(dd,clamp((d-.30)*1.35,0.,.36)));
 r=mix(r,min(c*1.16+.09,1.),a*st(.9,d));
 r=mix(r,k*.72,hr*.6);
 vec3 R=reflect(-v,n);
 if(Y==1){float y=R.y;r=mix(r,k*.55,st(-.25,y)*(1.-st(.02,y)));r=mix(r,mix(c,vec3(1.),.75),st(.42,y)*(1.-st(.62,y))*.95);}
 float sp=pow(max(0.,dot(n,normalize(L+v))),46.);if(Y<2||Y==11)r=mix(r,vec3(1.),st(.55,sp)*s*(Y==0?.28:.85));
 float f=1.-max(0.,dot(n,v)),rm=(1.-st(.86,n.y))*st(.7,f)*st(.1,dot(n,normalize(vec3(-L.x*1.4,.35,-.55))));r=mix(r,rimC,rm*.7);
 if(dmg>0.&&Y!=2){float z=ns(O*.17+seed)*.65+ns(O*.42+seed)*.35,t=st(1.-min(dmg,.52),z);vec3 oil=mix(vec3(.42,.015,.05),vec3(.80,.07,.10),st(.72,d)*st(.55,ns(O*.8)));r=mix(r,oil,t);}
 if(Y==2)r=mix(c*.16+.02,mix(c,vec3(1.),st(.965,dot(n,v))*.5+.1),glow);
 r=mix(r,tint.rgb*(.62+.5*dot(r,vec3(.3,.59,.11))),tint.a);if(dis>0.&&gd<.07)r=mix(vec3(1.),acc*.7+.3,smoothstep(.01,.05,gd));
 o=vec4(mix(r,vec3(1.),flash),1.);}`);
const pHull = prog(VH + `layout(location=0)in vec4 ap;layout(location=1)in vec4 an;layout(location=2)in vec4 aq;uniform vec2 vs;uniform float ty[48];out vec3 O;void main(){vec3 p=ap.xyz/128.,n=an.xyz/127.,s=aq.xyz/127.;vec2 m=vec2(an.w,ap.w/1024.);O=p;mat4 b=bm(m.y);vec4 c=VP*(b*vec4(p,1.));vec3 q=mat3(VP)*(mat3(b)*s);c.xy+=normalize(q.xy+1e-5)*px*(ty[int(m.x)]==3.||ty[int(m.x)]==12.?.3:1.)/vs*2.*c.w;c.z+=.0016*c.w;gl_Position=c;}`, `in vec3 O;out vec4 o;uniform vec3 ink;uniform float seed;${DS}void main(){if(dis>0.&&gn(O+seed)<dis*1.12-.06)discard;o=vec4(ink,1.);}`);
const pInk = prog(VH + `layout(location=0)in vec4 ap;layout(location=1)in vec4 an;layout(location=2)in vec4 aq;uniform vec2 vs;out vec3 O;void main(){vec3 p=ap.xyz/128.,n=an.xyz/128.;vec2 m=vec2(an.w,ap.w/1024.);O=p;mat4 b=bm(m.y);vec4 c=VP*(b*vec4(p,1.)),d=VP*(b*vec4(n,1.));vec2 t=(d.xy/d.w-c.xy/c.w)*vs*m.x*sign(1.);t=normalize(t+1e-6);vec2 e=vec2(-t.y,t.x);c.xy+=e*px/vs*c.w;c.z-=.0012*c.w;gl_Position=c;}`, `in vec3 O;out vec4 o;uniform vec3 ink;uniform float seed;${DS}void main(){if(dis>0.&&gn(O+seed)<dis*1.12-.06)discard;o=vec4(ink,1.);}`);
const pWire = prog(VH + `layout(location=0)in vec4 ap;layout(location=1)in vec4 an;layout(location=2)in vec4 aq;void main(){mat4 b=bm(ap.w/1024.);vec4 c=VP*(b*vec4(ap.xyz/128.,1.));c.z-=.0008*c.w;gl_Position=c;}`, `out vec4 o;uniform vec3 ink;void main(){o=vec4(ink,1.);}`);
const pDep = prog(VH + `layout(location=0)in vec4 ap;layout(location=1)in vec4 an;layout(location=2)in vec4 aq;void main(){gl_Position=LP*(bm(ap.w/1024.)*vec4(ap.xyz/128.,1.));}`, `void main(){}`);
const smT = gl.createTexture(), smF = gl.createFramebuffer(); gl.bindTexture(gl.TEXTURE_2D, smT); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, SM, SM);
for (const [k, v] of [[gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
gl.bindFramebuffer(gl.FRAMEBUFFER, smF); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, smT, 0); gl.drawBuffers([gl.NONE]); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
function vao(bufs, idx) { const a = gl.createVertexArray(), del = [a]; gl.bindVertexArray(a); for (const [d, st, L] of bufs) { const b = gl.createBuffer(); del.push(b); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, d, gl.STATIC_DRAW); for (const [i, t, o] of L) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 4, t, false, st, o) } } if (idx) { const n = bufs[0][0].length / 4, x = gl.createBuffer(); del.push(x); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, x); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, n < 65536 ? new Uint16Array(idx) : idx, gl.STATIC_DRAW); a.t = n < 65536 ? gl.UNSIGNED_SHORT : gl.UNSIGNED_INT } return { a, n: idx ? idx.length : bufs[0][0].length / 4, t: a.t, del } }
const upload = b => ({ tri: vao([[b.p, 8, [[0, gl.SHORT, 0]]], [b.n, 8, [[1, gl.BYTE, 0], [2, gl.BYTE, 4]]]], b.i), ink: b.ink.length ? vao([[b.ink, 16, [[0, gl.SHORT, 0], [1, gl.SHORT, 8]]]], b.ii) : null, wire: b.wire.length ? vao([[b.wire, 8, [[0, gl.SHORT, 0]]]]) : null, faces: b.faces, bytes: b.bytes });
const persp = (f, n, r) => { const t = 1 / Math.tan(f / 2); return [t, 0, 0, 0, 0, t, 0, 0, 0, 0, (r + n) / (n - r), -1, 0, 0, 2 * r * n / (n - r), 0] };
const lookAt = (e, c) => { const z = nrm(sub(e, c)), x = nrm(crs([0, 1, 0], z)), y = crs(z, x); return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, e), -dot(y, e), -dot(z, e), 1] };
const hex = c => [1, 3, 5].map(i => parseInt(c.substr(i, 2), 16) / 255);
const shade = c => { const l = c[0] * .3 + c[1] * .59 + c[2] * .11; const t = Math.max(0, Math.min(1, (l - .62) / .25)), a = [c[0] * .6 + l * .05, c[1] * .52 + l * .04, c[2] * .66 + l * .11 + .025], b = [c[0] * .74, c[1] * .735, c[2] * .84]; return a.map((x, i) => x + (b[i] - x) * t) };   /* shadows lean to violet, like painted cels */
/* the picture is a square of VIEW units, feet a little above its bottom edge */
const VIEW = 250, FEET = 30, DIST = 620;
/* draws one robot; size = pixels of the square. o: B bones, pal, acc, glow, dmg, flash, flip, mode (0 cel, 1 cage / clay with wires), wire */
function render(geo, o, size) {
  size = Math.min(GLS, Math.round(size)); const cy = VIEW / 2 - FEET, tilt = o.tilt == null ? .1 : o.tilt, eye = [0, cy + Math.sin(tilt) * DIST, Math.cos(tilt) * DIST], VP = mul(persp(2 * Math.atan(VIEW / 2 / DIST), DIST - 260, DIST + 260), lookAt(eye, [0, cy, 0]));
  const f = o.flip ? -1 : 1, L = nrm([.5 * f, .72, .62]), lv = lookAt(L.map((x, i) => x * 200 + [0, 64, 0][i]), [0, 64, 0]), R = 1 / 116, LP = mul([R, 0, 0, 0, 0, R, 0, 0, 0, 0, -1 / 190, 0, 0, 0, -1.05, 1], lv), L0 = [{ geo, B: o.B, pal: o.pal }, ...(o.more || [])].map(q => { const F = new Float32Array(24 * 16); q.B.forEach((m, i) => F.set(m, i * 16)); return { ...q, F } }), dis = o.dis || 0;
  const use = (p, px) => { gl.useProgram(p.p); const u = p.u; if (u.dis) gl.uniform1f(u.dis, dis); if (u.seed) gl.uniform1f(u.seed, o.seed || 0); if (u.VP) gl.uniformMatrix4fv(u.VP, false, VP); if (u.LP) gl.uniformMatrix4fv(u.LP, false, LP); if (u.px) gl.uniform1f(u.px, px); if (u.vs) gl.uniform2f(u.vs, size, size); return u }, bones = (u, q) => gl.uniformMatrix4fv(u.B, false, q.F), draw = (v, k) => { gl.bindVertexArray(v.a); v.t ? gl.drawElements(gl.TRIANGLES, v.n, v.t, 0) : gl.drawArrays(k || gl.TRIANGLES, 0, v.n) };
  gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK);
  if (!o.mode) { gl.bindFramebuffer(gl.FRAMEBUFFER, smF); gl.viewport(0, 0, SM, SM); gl.clear(gl.DEPTH_BUFFER_BIT); const u = use(pDep); for (const q of L0) { bones(u, q); draw(q.geo.tri) } gl.bindFramebuffer(gl.FRAMEBUFFER, null) }
  gl.viewport(0, 0, size, size); gl.enable(gl.SCISSOR_TEST); gl.scissor(0, 0, size + 4, size + 4); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.scissor(0, 0, size, size);
  let u = use(pFill); const a = hex(o.acc); gl.uniform3fv(u.acc, a); gl.uniform3fv(u.L, L); gl.uniform3fv(u.E, eye); gl.uniform3fv(u.rimC, a.map(x => x * .55 + .45)); gl.uniform4fv(u.tint, o.tint || [0, 0, 0, 0]);
  gl.uniform1f(u.glow, o.glow == null ? 1 : o.glow); gl.uniform1f(u.dmg, o.dmg || 0); gl.uniform1f(u.flash, o.flash || 0); gl.uniform1f(u.mode, o.mode ? 1 : 0); gl.uniform1f(u.tone, Math.max(3, size / 170)); gl.uniform1i(u.sm, 0); gl.bindTexture(gl.TEXTURE_2D, smT);
  for (const q of L0) { const P = q.pal.map(q => q[0][0] == '#' ? hex(q[0]) : a.map(x => q[0] == 'A' ? x : x * .62)); q.ty = q.pal.map(q => q[1]); gl.uniform1fv(u.ty, q.ty); gl.uniform3fv(u.pal, P.flat()); gl.uniform3fv(u.shd, P.map(shade).flat()); bones(u, q); draw(q.geo.tri) }
  if (o.mode) { u = use(pWire); bones(u, L0[0]); gl.uniform3f(u.ink, .10, .12, .2); draw(geo.wire, gl.LINES) }
  else { const w = size / VIEW * 1.3; gl.disable(gl.CULL_FACE); u = use(pInk, .5 * w); gl.uniform3f(u.ink, .05, .035, .085); for (const q of L0) if (q.geo.ink) { bones(u, q); draw(q.geo.ink) } gl.enable(gl.CULL_FACE); gl.cullFace(gl.FRONT); u = use(pHull, (o.line || .85) * w); gl.uniform3f(u.ink, .05, .035, .085); for (const q of L0) { gl.uniform1fv(u.ty, q.ty); bones(u, q); draw(q.geo.tri) } gl.cullFace(gl.BACK) }
  return { size, pr: project(o.tilt) };
}
/* a point of the pose -> the 2D canvas */
function project(tilt = .1) {
  const cy = VIEW / 2 - FEET, eye = [0, cy + Math.sin(tilt) * DIST, Math.cos(tilt) * DIST], VP = mul(persp(2 * Math.atan(VIEW / 2 / DIST), DIST - 260, DIST + 260), lookAt(eye, [0, cy, 0]));
  return p => { const q = [0, 1, 3].map(i => VP[i] * p[0] + VP[4 + i] * p[1] + VP[8 + i] * p[2] + VP[12 + i]); return [q[0] / q[2] * VIEW / 2, -(q[1] / q[2] * VIEW / 2 + VIEW / 2 - FEET)] };
}
/* onto a 2D canvas whose origin is the feet, in robot units */
function stamp(g, r, flip) { g.save(); if (flip) g.scale(-1, 1); g.drawImage(cv3, 0, GLS - r.size, r.size, r.size, -VIEW / 2, -(VIEW - FEET), VIEW, VIEW); g.restore() }
/* ---- 3. soft shapes on top of the polygon kit ---- */
const mixh = (a, b, k) => '#' + [1, 3, 5].map(i => Math.round(parseInt(a.substr(i, 2), 16) * (1 - k) + parseInt(b.substr(i, 2), 16) * k).toString(16).padStart(2, '0')).join('');
const dkn = (c, k) => mixh(c, '#0b0814', k), ltn = (c, k) => mixh(c, '#ffffff', k), smo = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t) };
const INK = '#0d0915', surf = (rx, ry, rz, x, y) => rz * Math.sqrt(Math.max(0, 1 - (x / rx) ** 2 - (y / ry) ** 2));
const SOFT = { th: 181, s: 0, noink: 1 };
class Toon extends Model {
  constructor() { super(); this.pal = []; this.glows = []; this.mm = new Map() }
  /* a paint: colour ('A' = the viewer's colour, 'a' = darker), kind (0 matte, 1 metal, 2 glow, 3 flat, 4 fur, 5 tiger, 6 checks, 7 stripes, 8 camo, 9 scales, 10 wood, 11 shiny), second colour */
  c(c, t = 0, c2, c3) { const k = c + t + c2 + c3; if (!this.mm.has(k)) { this.mm.set(k, this.pal.length); this.pal.push([c, t]); if (c2) this.pal.push([c2, 0]); if (c3) this.pal.push([c3, 0]) } return this.mm.get(k) }
  /* rows [y, rx, rz, x, z, wave] closed into a soft body; wave = cloth folds */
  soft(b, M, L, m, o = {}) { const n = o.n || 10, w = o.w || 7; return this.rings(b, M, L.map(([y, rx, rz, x = 0, z = 0, q = 0]) => [...Array(n).keys()].map(i => { const a = (i + .5) / n * TAU, k = 1 + q * Math.cos(a * w); return [Math.sin(a) * rx * k + x, y, Math.cos(a) * rz * k + z] })), m, { ...SOFT, ...o }) }
  ball(b, M, r, m, o) { const [x, y, z] = Array.isArray(r) ? r : [r, r, r]; return this.soft(b, M, [-72, -38, 0, 38, 72].map(d => { const a = d * Math.PI / 180, c = Math.cos(a) * 1.08; return [Math.sin(a) * y * 1.06, c * x, c * z] }), m, o) }
  /* a round tube along points [x, y, z, r]; fl flattens it sideways */
  tube(b, M, P, m, o = {}) {
    const n = o.n || 8, D = P.map((p, i) => nrm(sub(P[Math.min(P.length - 1, i + 1)], P[Math.max(0, i - 1)]))), L = P.length - 1; let u = nrm(crs(D[0], Math.abs(D[0][1]) > .9 ? [0, 0, -1] : [0, 1, 0])); const R = [];
    const put = (p, d, r) => { u = nrm(add(u, d, -dot(u, d))); const v = crs(d, u); R.push([...Array(n).keys()].map(i => { const a = (i + .5) / n * TAU, q = o.fl || 1; return add(add(p, u, Math.cos(a) * r * (o.fx || 1)), v, Math.sin(a) * r * q) })) };
    if (!o.cut) put(add(P[0], D[0], -P[0][3] * .62), D[0], P[0][3] * .6); P.forEach((p, i) => put(p, D[i], p[3])); if (!o.cut) put(add(P[L], D[L], P[L][3] * .62), D[L], P[L][3] * .6);
    return this.rings(b, M, R, m, { ...SOFT, ...o }) }
  line(b, M, P, r, m = this.c(INK, 3), o) { return this.tube(b, M, P.map((p, i) => [...p, r * (i && i < P.length - 1 ? 1 : .6)]), m, { n: 5, ...o }) }
  /* cloth open at the front: rows [y, rx, rz, x, z, wave, half opening], bottom to top */
  shell(b, M, L, m, o = {}) {
    const n = o.n || 14, t = o.t || 1.1, w = o.w || 9, V = [], F = [], E = new Map(), W = n + 1, H = L.length, mi = o.mi == null ? m : o.mi, md = o.md || [];
    for (const k of [0, 1]) L.forEach(([y, rx, rz, x = 0, z = 0, q = 0, a0 = o.a || .8], j) => { for (let i = 0; i <= n; i++) { const a = a0 + (TAU - 2 * a0) * i / n, f = 1 + q * Math.cos(a * w), u = k ? t : 0, zz = o.zig && j == 0 && i % 2 ? o.zig : 0; V.push([Math.sin(a) * (rx * f - u) + x, y + zz, Math.cos(a) * (rz * f - u) + z]) } });
    const wl = L.map(q => (q[6] == null ? o.a || .8 : q[6]) < .01), id = (k, j, i) => k * W * H + j * W + (wl[j] && i == n ? 0 : i);
    for (let j = 0; j < H - 1; j++) for (let i = 0; i < n; i++) { const c = md[j] == null ? m : md[j], e = o.edge != null && (i == 0 || i == n - 1) ? o.edge : c; F.push({ i: [id(0, j, i), id(0, j, i + 1), id(0, j + 1, i + 1), id(0, j + 1, i)], m: e }, { i: [id(1, j, i + 1), id(1, j, i), id(1, j + 1, i), id(1, j + 1, i + 1)], m: mi }) }
    for (let i = 0; i < n; i++) { F.push({ i: [id(1, 0, i), id(1, 0, i + 1), id(0, 0, i + 1), id(0, 0, i)], m: md[0] == null ? m : md[0] }, { i: [id(0, H - 1, i), id(0, H - 1, i + 1), id(1, H - 1, i + 1), id(1, H - 1, i)], m }); E.set(EK(id(0, 0, i), id(0, 0, i + 1)), [1.5, 1]) }
    for (let j = 0; j < H - 1; j++) { if (wl[j] && wl[j + 1]) continue; const e = o.edge != null ? o.edge : m; F.push({ i: [id(1, j, 0), id(0, j, 0), id(0, j + 1, 0), id(1, j + 1, 0)], m: e }, { i: [id(0, j, n), id(1, j, n), id(1, j + 1, n), id(0, j + 1, n)], m: e }) }
    return this.finish(b, M, V, F, E, { ...SOFT, ...o }) }
  /* a cone: claws, teeth, tufts, spikes */
  spike(b, M, a, e, r, m, o = {}) { const k = lerp3(a, e, .5); if (o.up) k[1] += o.up; return this.tube(b, M, [[...a, r], [...k, r * .62], [...e, .12]], m, { n: 6, cut: 1, ...o }) }
  eye(x, z, rx, ry, o = {}) {
    const s = x < 0 ? -1 : 1, M = mm(T(x, o.y || 0, z), RY(o.r == null ? s * .3 : o.r)), B = EYE, u = -s * rx * .1 + (o.px || 0), F = c => this.c(c, 3);
    this.ball(B, M, [rx + .9, ry + .9, 1.3], F(INK)); this.ball(B, mm(M, T(0, 0, .5)), [rx, ry, 1.7], F(o.white || '#f8f3e8'));
    this.ball(B, mm(M, T(u, -.1 * ry, 1.25)), o.slit ? [rx * .78, ry * .92, 1.3] : [rx * .62, ry * .68, 1.3], F(o.iris)); this.ball(B, mm(M, T(u, -.1 * ry, 2)), o.slit ? [rx * .2, ry * .74, .9] : [rx * .34, ry * .4, .9], F(INK)); this.ball(B, mm(M, T(u + rx * .24, ry * .28, 2.75)), [rx * .17, ry * .17, .5], F('#ffffff'));
    if (o.brow) this.tube(B, M, [[-s * rx * 1.15, ry * .78, 2.6, .5], [0, ry * 1.22, 2.7, 1.05], [s * rx * 1.05, ry * 1.55, 1, .5]], this.c(o.brow, 12), { n: 6 });
    if (o.lid) this.soft(B, mm(M, T(0, ry * (o.lh || .62), .7), RZ(s * (o.tilt == null ? .34 : o.tilt))), [[-ry * .3, rx + .9, 2.9], [-ry * .12, rx + 1, 2.9], [ry * .2, rx * .86, 2.2], [ry * .42, rx * .5, 1.2]], o.lid, { noink: 0, n: 10 });
  }
  arm(s, d, R, m, o = {}) { const b = s ? 6 : 3, A = d.ua, L = d.ua + d.fa, sk = v => { const y = -v[1]; return b + smo((y - A + 6) / 12) + smo((y - L + 3) / 5) }, P = [[0, 0, 0, R[0]], [0, -A * .5, 0, (R[0] + R[1]) / 2 + .2], [0, -A + 2, 0, R[1]], [0, -A - 3, 0, R[1]], [0, -L + 3, 0, R[2]]]; this.tube(b, I, P, m, { sk, ...o }); return { b, sk, W: mm(T(0, -L, 0)) } }
  leg(s, d, R, m, o = {}) { const b = s ? 12 : 9, A = d.th, L = A + d.sh, sk = v => b + smo((-v[1] - A + 5) / 10); this.tube(b, I, [[0, 2, 0, R[0]], [0, -A * .5, 0, (R[0] + R[1]) / 2], [0, -A + 2, 0, R[1]], [0, -A - 3, 0, R[1]], [0, -L + 1, 0, R[2]]], m, { sk, ...o }); return { b, sk } }
  /* one piece: a wall whose top edge runs up into five points and back down, hollow, with a velvet cap inside */
  crown(y, r, z = 0) { r *= 1.1; const g = this.c('#ffc53a', 11), dk = this.c('#d98a14', 11), lt = this.c('#fff0b8', 11), vl = this.c('#a3142c', 0), M = T(0, y - 1.5, z), n = 20, H = r * 1.42, L = r * .5;
    const ring = (q, f) => [...Array(n).keys()].map(i => { const a = i / n * TAU, h = [1, .36, 0, .36][i % 4]; return [Math.sin(a) * q(h), f(h), Math.cos(a) * q(h)] });
    this.rings(CRN, M, [ring(() => r, () => -2.4), ring(() => r * 1.03, () => 2.2), ring(h => r * (1.06 + h * .2), h => L + (H - L) * h), ring(h => r * (.94 + h * .2), h => L + (H - L) * h - .2), ring(() => r * .86, () => 1)], g, { md: [dk, g, lt, dk], mt: dk, th: 30, s: 1.6 });
    for (const [h, q] of [[-2.4, 1.02], [2.2, 1.05]]) this.tube(CRN, M, [...Array(17).keys()].map(i => { const a = i / 16 * TAU; return [Math.sin(a) * r * q, h, Math.cos(a) * r * q, .95] }), lt, { n: 6 });
    this.ball(CRN, mm(M, T(0, 1.6, 0)), [r * .84, r * .62, r * .84], vl);
    for (let i = 0; i < 5; i++) { const a = i / 5 * TAU, b = a + TAU / 10; this.ball(CRN, mm(M, T(Math.sin(a) * r * 1.2, H + .7, Math.cos(a) * r * 1.2)), 1.75, lt); this.ball(CRN, mm(M, T(Math.sin(a) * r * 1.06, .2, Math.cos(a) * r * 1.06), RY(a)), [2, 2, 1.3], this.c('#e2203f', 11)); this.ball(CRN, mm(M, T(Math.sin(b) * r * 1.06, -.1, Math.cos(b) * r * 1.06), RY(b)), [1.35, 1.35, 1], this.c('#2f86e6', 11)) } }
}
const PEL = 0, TOR = 1, HED = 2, JAW = 15, EL = 16, ER = 17, CH = 18, WPN = 21, EYE = 22, CRN = 23, NB = 24, FT = [11, 14];
const two = f => [f(-1, 0), f(1, 1)], body = v => smo((v[1] + 2) / 22), chain = l => v => CH + clamp((-v[1] - 2) / l * 2, 0, 2);
const paw = (G, h, r, m, k = 1) => { G.ball(h.b + 2, h.W, [r, r * 1.05, r * 1.1], m); if (k) for (const z of [-.42, .2]) G.line(h.b + 2, mm(h.W, T(0, 0, 0)), [[-r * .78, -r * .3, z * r], [-r * .62, -r * .86, z * r]], .32), G.line(h.b + 2, h.W, [[r * .78, -r * .3, z * r], [r * .62, -r * .86, z * r]], .32) };
const foot = (G, i, r, l, m, o = {}) => { const k = o.h || r; G.soft(FT[i], T(0, -G.ak, l * .18), [[0, r * .95, l * .92], [k * .35, r, l, 0, 0], [k, r * .82, l * .74, 0, -l * .12], [k * 1.5, r * .5, l * .4, 0, -l * .3]], m); if (!o.no) for (const x of [-.36, .36]) G.line(FT[i], T(0, -G.ak, l * .18), [[x * r, k * .95, l * .62], [x * r, k * .5, l * .96]], .35) };

/* ---- 4. the characters: same clothes, colours and weapons as the flat ones ---- */
const LOOK = {}, BUILD = {
  soldiers(G, L) {
    const d = { ky: 1.1, kx: 1.16, hs: 1.22, hip: 35, hx: 6.4, th: 13, sh: 14, ak: 7, sx: 13.6, sy: 25, ua: 13, fa: 12, head: [0, 31, 1], wide: 7.4, h0: [-8, 17, 21], lh: [9, 16, 19], eye: [0, 15.4, 0], ang: 26, stab: 1 }; G.ak = d.ak;
    const C = G.c(L.c, 8, dkn(L.c, .3)), V = G.c(L.v), H = G.c(L.h, 8, dkn(L.h, .28)), D = G.c(L.m), B = G.c('#24252c'), A = G.c('A'), g = G.c('#d9a441', 1), st = G.c('#cfd8e2', 1);
    G.soft(PEL, I, [[-7, 6, 6], [-3, 10.4, 8.4], [4, 10.6, 8.6], [14, 11.6, 9], [23, 11, 8], [28, 6, 5.4]], C, { sk: body });
    G.cyl(PEL, S(1, 1, .84), [[-.4, 11.6], [3.6, 11.6]], B, { n: 14 }); G.box(PEL, T(0, 1.6, 9.8), 5.4, 4.6, 1.8, g);
    G.loft(TOR, I, [[5, 11.4, 9.2, .4], [12, 12.6, 10.4, .4], [21, 11.8, 9.6, .4], [25.5, 8, 6.4, .4]], V, { sk: body }); two(s => { G.box(TOR, T(s * 5.8, 8.4, 10.6), 7, 6.6, 3.4, V, { k: 1.04 }); G.box(TOR, T(s * 5.8, 11, 12.4), 7.2, 1.8, 1, B); G.box(TOR, mm(T(s * 7, 22, 6), RX(-.5)), 4.4, 9, 2, B) });
    G.box(TOR, T(3.6, 18.4, 10.6), 7, 2.6, 1, A); for (const x of [-5.4, 5.4]) G.line(TOR, I, [[x, 25, 6], [x * .6, 20, 10.6], [0, 15.6, 11.6]], .5, st); G.box(TOR, mm(T(0, 14.4, 12), RZ(.2)), 3, 4.4, .8, st);
    G.loft(TOR, T(0, 14, -14.6), [[-12, 9.4, 4.6, .4], [-2, 10.4, 5.4, .4], [10, 9.6, 5, .4], [13, 6, 3.4, .4]], V); G.box(TOR, T(0, 9.6, -20), 13, 9, 2.6, B); two(s => G.box(TOR, T(s * 10.6, 10, -14.6), 2.6, 12, 6, V));
    G.tube(TOR, I, [[-8, 24, -17, 1.4], [-10, 42, -24, 1.1], [-12, 64, -33, .8]], B); G.blade(TOR, mm(T(-12, 59, -32), RY(-.72), RZ(1.5)), [[0, 0, 5.6, .6], [1.4, 9, 4.6, .6], [-.8, 17, 3, .5], [.6, 23, .3, .3]], A, { e: .9 });
    G.soft(TOR, I, [[24, 8.6, 8], [27, 10, 9], [31, 8.6, 8.2], [34, 6, 6]], C);
    two((s, i) => { const h = G.arm(i, d, [6.2, 5.6, 4.8], C); G.shell(h.b, mm(T(s * .8, 0, 0), RZ(s * .1)), [[-10, 7.8, 8.6], [-1, 8.2, 9], [4.6, 5, 5.6], [6.6, .6, .6]], V, { a: .002, n: 14 }); G.ball(h.b, T(s * 8.6, -4.4, 0), [1.6, 3.4, 3.8], A); paw(G, h, 4.8, B); G.cyl(h.b + 2, mm(h.W, T(0, 5, 0)), [[-1.6, 4.9], [1.6, 4.9]], B, { n: 10 });
      const l = G.leg(i, d, [7.4, 6.6, 5.8], C); G.loft(l.b + 1, T(0, -d.th - .6, 5), [[-4.6, 4, 1.4, .4], [3.6, 4.4, 1.8, .4]], B); G.box(l.b, T(s * 6.2, -5, 0), 2.4, 7.4, 7, V); foot(G, i, 6.2, 10.4, B, { no: 1, h: 7 }); G.loft(FT[i], T(0, -d.ak, 1.9), [[-.2, 6.1, 9.4, .5], [1.6, 6.1, 9.4, .5]], G.c('#15151b')); for (const y of [4.4, 7]) G.box(FT[i], mm(T(0, y - d.ak + 1, 7 - (y - 4) * .9), RX(-.7)), 5, 1, 2.4, G.c('#5a5c66')) });
    /* head */
    const sk = G.c(L.skin), W = G.c('#f1ebda'), hy = 14, z = (x, y, q = 0) => surf(14.4, 14.6, 14, x, y) + q; G.ball(HED, T(0, hy, 0), [14.4, 14.6, 14], D);
    if (L.f == 'eyes' || L.f == 'skull') { G.ball(HED, T(0, hy + 1.6, 2.6), [13.6, 6.6, 12.6], L.f == 'skull' ? G.c(INK) : sk); if (L.f == 'skull') { G.ball(HED, T(0, hy + 8, 3.4), [9.6, 5, 11], W); G.ball(HED, T(0, hy - 7.6, 4.2), [7.8, 4.8, 10.6], W); G.ball(HED, T(0, hy - 2.4, 5), [2.4, 3.4, 10.4], W); G.spike(HED, T(0, hy - 2.8, 15.4), [0, -1.2, 0], [0, 2, 0], 1.2, G.c(INK, 3)); for (let x = -4.8; x < 6; x += 2.4) G.line(HED, T(x, hy - 7, 0), [[0, 1.8, surf(7.8, 4.8, 10.6, x, 2) + 4.5], [0, -2.2, surf(7.8, 4.8, 10.6, x, 2) + 4.2]], .4); G.line(HED, T(0, hy - 7, 0), [[-6, 0, 11], [0, 0, 15], [6, 0, 11]], .4) } else for (const y of [-4, -7.4]) G.line(HED, T(0, hy + y, 0), [[-9, 1, 11], [0, -.6, 14.4 + y * .1], [9, 1, 11]], .35, G.c(dkn(L.m, .55), 3));
      two(s => G.eye(s * 5.2, 13.8, 3.4, 3.4, { iris: '#4a2f1c', lid: G.c(L.f == 'skull' ? '#d9d2c0' : dkn(L.skin, .25)), tilt: .28 })) }
    if (L.f == 'gas') { two(s => { const M = mm(T(s * 5.8, hy + 2, 12), RY(s * .42), RX(Math.PI / 2)); G.cyl(HED, M, [[-2, 5.4], [2.4, 5.4], [3, 4.4]], B, { n: 14 }); G.ball(HED, mm(M, T(0, 2.6, 0)), [4.1, 1.4, 4.1], G.c('#58d6c4', 11)); G.cyl(HED, mm(T(s * 7.4, hy - 7.4, 10.6), RY(s * .8), RX(Math.PI / 2)), [[-1, 3.6], [4, 3.6], [4.6, 2.8]], G.c('#4a4a44'), { n: 12 }) }); G.soft(HED, mm(T(0, hy - 5, 12), RX(Math.PI / 2)), [[-3, 5.6, 6], [2, 5, 5.2], [4.4, 3, 3]], G.c('#3a3936')) }
    if (L.f == 'visor') { G.ball(HED, T(0, hy + 2, 2.6), [13.4, 6.4, 13.2], G.c(INK)); G.ball(HED, T(0, hy + 2, 3.6), [13, 5.6, 13.5], G.c('#49b4ff', 11)); two(s => 0) }
    G.shell(HED, T(0, hy, 0), [[-5, 16.4, 16.4, 0, -.6, 0, 1.15], [1, 17, 17, 0, 0, 0, .95], [5, 17.2, 18, 0, .4, 0, .002], [14, 12.4, 12.6], [17.4, 6, 6], [18.4, .9, .9]], H, { a: .002, n: 18, t: .8 }); G.shell(HED, T(0, hy, 0), [[7.4, 16.9, 17.6, 0, .2], [11, 15, 15.8, 0, .2]], A, { a: .002, n: 18, t: 1 });
    G.box(HED, mm(T(0, hy + 12, 16), RX(-.5)), 6, 5.6, 4, B); G.cyl(HED, mm(T(0, hy + 17, 17), RX(Math.PI / 2)), [[-3, 2.8], [5, 2.8], [6, 3.3]], B, { n: 10 }); G.ball(HED, T(0, hy + 17, 23.4), [2.4, 2.4, 1], G.c('#9dffc0', 2));
    two(s => { const M = mm(T(s * 15.4, hy - 1, 0), RZ(-s * Math.PI / 2)); G.cyl(HED, M, [[-2, 6], [2.6, 6], [3.8, 4.6]], B, { n: 14 }); G.ball(HED, mm(M, T(0, 3.6, 0)), [2.2, 1, 2.2], A) }); G.crown(hy + 20, 9);
    G.cyl(WPN, RX(Math.PI / 2), [[-6, 1.8], [5, 1.7]], B, { n: 8 }); G.box(WPN, T(0, 0, 5.6), 2.4, 6, 1.6, st); G.blade(WPN, RY(-Math.PI / 2), [[6, 0, 2.6, .9], [16, .6, 3, .8], [24, 2.2, 2.4, .6], [31, 5.4, .1, .1]], st, { e: .3 }); return d
  },
  bears(G, L) {
    const d = { ky: 1.05, kx: 1.34, hs: [1, 1.24, 1.04], hip: 25, hx: 11, th: 9, sh: 8, ak: 8, sx: 20.6, sy: 34, sz: -2, ua: 18, fa: 15, head: [0, 37, 17], wide: 12, h0: [-25, 5, 14], lh: [23, 9, 22], eye: [0, 13.4, 0], ang: 0, lean: .12, claw: 1 }; G.ak = d.ak;
    const P = L.p, C = G.c(L.c, 4), W = P ? G.c('#efece4', 4) : C, b = G.c(L.b, 4), m = G.c(L.m, 4), K = G.c('#efe4c8'), A = G.c('A', 12), k = G.c('#17151c', 11), dc = G.c(dkn(L.c, .25), 4), hy = 11;
    G.soft(PEL, I, [[-14, 11, 12], [-9, 21, 20], [4, 25.4, 24.6, 0, 1], [18, 25, 25, 0, -1.6], [31, 23, 24, 0, -5], [42, 18, 19.6, 0, -4], [49, 9.6, 11, 0, 0]], P ? W : C, { sk: body, n: 14 });
    if (P) G.soft(PEL, I, [[23, 25, 25.2, 0, -3.4], [31, 23.9, 24.9, 0, -5], [42, 18.9, 20.5, 0, -4], [49, 10.4, 12, 0, 0]], C, { sk: body, n: 14 }); else G.ball(PEL, T(0, 9, 7), [18.6, 23, 20], b, { sk: body });
    for (const [y, z, l] of [[47, -12, 9], [40, -20, 11], [31, -25.6, 11], [21, -25, 11], [11, -23.4, 10], [1, -20.6, 9]]) for (const x of [-9, 0, 9]) G.spike(TOR, I, [x, y + (x ? 1 : 3), z + Math.abs(x) * .32 + 5], [x * 1.3, y - 3, z - l * .72 + Math.abs(x) * .45], 5.8, C);
    two((s, i) => { const h = G.arm(i, d, [11.4, 10.8, 8.8], C); G.ball(h.b + 2, h.W, [8.6, 8.6, 9.4], C); for (const [z, q] of [[-6, -.35], [-2, -.12], [2, .12], [6, .35]]) G.spike(h.b + 2, h.W, [z * .5, -5, z * .8], [z * .8 - s, -17, z * .8 + q * 12 + 3], 2.4, K, { noink: 1 }); for (let q = 0; q < 3; q++) G.spike(h.b + 1, I, [s * 3, -d.ua + 2 - q * 6, -5], [s * 6, -d.ua - 6 - q * 6, -14], 4.4, C);
      G.leg(i, d, [12, 11, 10], C); foot(G, i, 9.6, 13, C, { h: 8, no: 1 }); for (const x of [-5, 0, 5]) G.spike(FT[i], T(0, -d.ak, 0), [x, 3.4, 13], [x * 1.12, .8, 19.6], 2.2, K) });
    /* necklace: beads and teeth lying on the chest */
    for (let i = -6; i < 7; i++) { const a = i * .2, u = 6 - Math.abs(i), x = Math.sin(a) * 23, y = 37 - u * 2 + u * u * .05, z = Math.cos(a) * 21 + u * .3 - 1; if (i % 2) G.spike(TOR, I, [x, y, z], [x * 1.05, y - 10, z + 3], 2.5, K, { noink: 1 }); else G.ball(TOR, T(x, y, z + .6), 2.8, G.c('A', 11)) }
    const h = [18.4, 15.6, 16.4]; G.ball(HED, T(0, hy, 0), h, W); G.soft(HED, mm(T(0, hy - 5.4, 8), RX(Math.PI / 2)), [[-3, 12, 9], [5, 10, 7.8, 0, .4], [12, 8, 6.4, 0, .6], [16.6, 4.6, 4, 0, .4]], m); G.ball(HED, T(0, hy - 1.8, 22.8), [4.2, 3.1, 3.1], k); G.ball(HED, T(-1.2, hy - .4, 25.2), [1.1, .6, .5], G.c('#ffffff', 3)); G.ball(JAW, T(0, .4, 12), [7.4, 3, 9], m); G.ball(HED, T(0, hy - 11, 11), [6.6, 2.4, 8.4], G.c('#7c1f2c')); G.line(HED, T(0, hy, 0), [[-9.6, -6.6, 15.4], [-5, -10.6, 21], [0, -7.4, 24.4], [5, -10.6, 21], [9.6, -6.6, 15.4]], .5); two(s => { G.spike(HED, T(0, hy, 0), [s * 4.8, -10, 20.6], [s * 5, -13.8, 21], 1.3, K); for (const [x, y] of [[6, -5], [8, -7], [7.6, -4]]) G.ball(HED, T(s * x, hy + y, 21 - x * .62), .5, G.c(INK, 3)) });
    two((s, i) => { G.ball(i ? EL : ER, T(s * 13, hy + 12.4, -3), [6.6, 6.2, 3.8], P ? C : W); G.ball(i ? EL : ER, T(s * 13, hy + 12, -.4), [4, 3.8, 2.2], P ? G.c('#4a4048') : b); if (P) G.ball(HED, mm(T(s * 7.8, hy + 1.6, 11.4), RY(s * .5), RZ(s * .5)), [6, 6.6, 4], C); G.eye(s * 7, surf(...h, 7, 2) + (P ? 1 : -.4), 3.2, 3.1, { iris: L.e, lid: P ? C : dc, tilt: .42, brow: P ? '' : dkn(L.c, .62) });
      for (let q = 0; q < 3; q++) G.tube(HED, I, [[s * 15.6, hy - .4 - q * 4, 7.6, 1.1], [s * 18.4 - s * q * .5, hy - q * 4, 1.6, 1.3], [s * 17.6 - s * q * .6, hy - q * 4, -4, 1]], A, { n: 6 }); G.tube(HED, I, [[s * 4.6, hy + 14.6, 5.4, 1], [s * 4.9, hy + 11.8, 10.4, 1.2], [s * 4.7, hy + 8.4, 13.4, .9]], A, { n: 6 }); for (const y of [0, 5]) G.spike(HED, I, [s * 12.6, hy - 5 - y * .5, 0], [s * 23, hy - 11 - y, -4], 5, W, { up: -.6 }) });
    G.tube(HED, I, [[0, hy + 15.2, 5.4, 1], [0, hy + 12.4, 10.6, 1.2], [0, hy + 9, 13.8, .9]], A, { n: 6 }); if (L.n == 'Grizzly') G.tube(HED, I, [[-9.4, hy + 9.4, 11, .5], [-7.4, hy + 1.6, 16.4, .8], [-6, hy - 4, 18, .5]], G.c('#e59a8a', 12), { n: 5 }); G.crown(hy + 18, 9); return d
  },
  cats(G, L) {
    const d = { ky: 1.08, kx: 1.24, hs: 1.22, hip: 21, hx: 7, th: 8, sh: 7, ak: 6, sx: 10.4, sy: 25, ua: 12, fa: 11, head: [0, 28, 2], wide: 7.6, h0: [-9, 1, 22], two: 7, eye: [0, 18.4, 0], ang: 35 }; G.ak = d.ak;
    const tg = L.k == 'stripe', mk = L.k == 'mask', C = tg ? G.c(L.c, 5, L.s) : G.c(L.c, 4), ex = mk ? G.c(L.s, 4) : C, so = L.k == 'tux' ? G.c(L.b, 4) : ex, b = G.c(L.b, 4), A = G.c('A'), pk = G.c('#e99aa0'), hy = 19;
    G.soft(PEL, I, [[-10, 7, 7], [-6, 12.6, 12], [3, 14, 13.4, 0, .4], [14, 12.4, 11.6], [24, 9.6, 9], [30, 6, 6]], C, { sk: body }); G.ball(PEL, T(0, 7, 4.4), [8.6, 15.4, 10.4], b, { sk: body });
    G.tube(CH, I, [0, 9, 18, 27, 36, 46, 56, 63].map((y, i) => [0, -y, 0, 4.7 - i * .13]), tg ? G.c(L.c, 5, L.s) : ex, { sk: chain(54) }); if (L.k == 'tux') G.ball(20, T(0, -62, 0), [4.4, 7, 4.4], b);
    two((s, i) => { const h = G.arm(i, d, [5, 4.6, 4.2], C); paw(G, h, 5.2, so); G.leg(i, d, [7.2, 6.2, 5.4], C); foot(G, i, 6.4, 9, so, { h: 6 }) });
    G.cyl(TOR, mm(T(0, 26.6, 0), S(1, 1, .96)), [[-2.4, 10.8], [2, 10.2]], A, { n: 14 }); for (const a of [-1.2, -.6, .6, 1.2]) G.ball(TOR, T(Math.sin(a) * 10.8, 26.4, Math.cos(a) * 10.4), 1.1, G.c('#ffe39a', 1)); G.ball(TOR, T(0, 21.6, 11.8), [4, 4.4, 3.6], G.c('#f0b030', 1)); G.line(TOR, I, [[-3.4, 21.6, 14.2], [0, 21.4, 15.8], [3.4, 21.6, 14.2]], .4); G.ball(TOR, T(0, 19.6, 15), .9, G.c(INK, 3));
    const h = [21, 16.6, 17]; G.ball(HED, T(0, hy, 0), h, C); if (mk) G.ball(HED, T(0, hy - 2, 4.4), [14.6, 12.6, 13.6], ex); two(s => { G.ball(HED, T(s * 3.4, hy - 7.4, 15), [4.8, 3.9, 3.6], mk ? ex : b); G.ball(HED, T(s * 0, hy - 10.6, 13), [3.8, 3, 3.6], mk ? ex : b); for (const [y, l, q] of [[3, 0, .4], [-2, 1, 0], [-7, 0, -.5]]) G.spike(HED, I, [s * 14, hy - 4 + y, 1], [s * 25.4 + s * l, hy - 7 + y * 1.4, -2], 5, C, { up: -.6 }) }); if (L.k == 'tux') G.tube(HED, T(0, hy, 0), [[0, -4, 15.2, 4.6], [0, 3, 15.6, 2.6], [0, 9, 13.4, 1.4]], b);
    G.ball(HED, T(0, hy - 4.6, 18.4), [2.3, 1.7, 1.5], pk); G.line(HED, T(0, hy, 0), [[-5.6, -8.4, 17.6], [-3, -10.2, 18.8], [0, -7.6, 19.2], [3, -10.2, 18.8], [5.6, -8.4, 17.6]], .42, mk || L.k == 'plain' ? G.c('#0a0810', 3) : undefined); G.ball(JAW, T(0, 1.2, 13), [4, 2.4, 4], mk ? ex : b); G.ball(HED, T(0, hy - 10.6, 13.8), [3.6, 2, 3.2], G.c('#a02a3a')); two(s => G.spike(HED, T(0, hy, 0), [s * 3, -9.6, 18], [s * 3, -12.2, 18.2], .9, G.c('#fffaf0')));
    two((s, i) => { const e = i ? EL : ER; G.blade(e, mm(T(s * 12.6, hy + 12, -1), RY(s * .25), RZ(-s * .24)), [[0, -4, 9.4, 3.4], [0, 4, 8, 3], [s * .6, 13, 4.4, 2], [s * 1.4, 21, .3, .3]], C, { ...SOFT, e: .5 }); G.blade(e, mm(T(s * 12.6, hy + 12, 1.7), RY(s * .25), RZ(-s * .24)), [[0, -3, 6.4, 1.8], [0, 4, 5.4, 1.6], [s * .6, 11, 2.8, 1], [s * 1.1, 16.4, .2, .2]], G.c(mixh('#e99aa0', L.c, L.k == 'stripe' ? 0 : .3)), { ...SOFT, e: .5 });
      G.eye(s * 8.2, surf(...h, 8.2, 0) - .6, 5.2, 5.4, { iris: L.e, white: ltn(L.e, .25), slit: 1, lid: G.c(mk ? L.s : dkn(L.c, .22), 4), tilt: .24, lh: .6 }); for (const y of [0, 3]) G.line(HED, T(0, hy, 0), [[s * 7, -7 - y * .6, 17], [s * 15, -6.4 - y, 17], [s * 24, -5 - y * 1.6, 14]], .3, G.c('#f6f0e4', 3)) });
    if (tg) for (const x of [-4.4, 0, 4.4]) G.tube(HED, T(0, hy, 0), [[x * .8, 9, 14.4 - Math.abs(x) * .1, .8], [x, 12.6, 11.6, 1.2], [x * 1.1, 15.6, 6.6, .8]], G.c(L.s, 12), { n: 6 }); G.crown(hy + 19, 9);
    /* the frozen fish */
    const fb = G.c('#d5e9f0', 9, '#8fb7c8'), ft = G.c('#2f7394', 7, '#1f4e6b'), M = RX(Math.PI / 2); G.soft(WPN, M, [[-5, 1.8, 2], [2, 2.6, 4], [14, 4.2, 7.4], [26, 4.4, 8], [35, 3.6, 6.4], [42, 1.6, 2.4]], fb, { n: 10 }); G.soft(WPN, mm(M, T(0, 0, -2.6)), [[1, 2, 2.4], [14, 3.8, 5.4], [26, 4, 6], [36, 3, 4.4], [41, 1, 1.4]], ft, { n: 10 });
    G.blade(WPN, RY(-Math.PI / 2), [[-4, 0, 1.4, .9], [-9, 0, 5, .8], [-13, 0, 8.4, .5]], G.c('#2f7394'), { e: .5 }); G.blade(WPN, RY(-Math.PI / 2), [[14, 6, 3.6, .7], [13, 12, 1.4, .4]], G.c('#1f5573')); G.blade(WPN, RY(-Math.PI / 2), [[18, -6, 3, .7], [14, -11, 1.2, .4]], G.c('#1f5573')); two(s => { G.ball(WPN, T(s * 3.3, 1, 34), [1, 2.2, 2.2], G.c('#ffffff', 3)); G.ball(WPN, T(s * 4.1, 1, 34.2), [.6, 1.1, 1.1], G.c(INK, 3)); G.line(WPN, I, [[s * 4, 5, 29], [s * 4.8, 0, 28], [s * 3.6, -5, 29.4]], .4) }); return d
  },
  ducks(G, L) {
    const d = { ky: 1.16, kx: 1.2, hs: 1.16, hip: 24, hx: 6, th: 7, sh: 10, ak: 5, sx: 14.6, sy: 15, sz: -5, ua: 13, fa: 13, head: [0, 21, 15], wide: 6.4, h0: [-20, 3, 18], lh: [17, 4, 10], eye: [0, 19, 0], ang: 13, wing: 1 }; G.ak = d.ak;
    const C = G.c(L.c, 9, dkn(L.c, .32)), br = G.c(L.br, 9, dkn(L.br, .28)), H = G.c(L.h, 4), W = G.c(L.w), sp = G.c(L.sp), bl = G.c(L.bl, 11), f = G.c(L.f), A = G.c('A'), wt = G.c('#f3efe4');
    G.soft(PEL, RX(Math.PI / 2 - .16), [[-31, 3, 3, 0, -2], [-24, 10, 9, 0, -2], [-10, 16.6, 15.6, 0, -4], [6, 17, 16.4, 0, -6], [18, 12, 13, 0, -9], [25, 6, 7, 0, -12]], C, { n: 12 }); G.ball(PEL, T(0, 8, 12), [14.4, 15, 12.4], br);
    for (const [x, a, l] of [[-6, .45, 16], [0, .8, 20], [6, .45, 16]]) G.blade(PEL, mm(T(x, 5, -26), RY(Math.PI + x * .05), RX(Math.PI / 2 - a)), [[0, -2, 4.4, 1.6], [0, l * .5, 4.6, 1.4], [0, l, .2, .2]], W); G.tube(PEL, I, [[0, 9, -26, 1.6], [0, 17, -30, 1.6], [0, 24, -27, 1.4], [0, 23, -21, 1]], sp);
    G.soft(TOR, I, [[6, 11, 11, 0, 10], [14, 9, 9, 0, 12], [22, 6.4, 6.4, 0, 14], [31, 6.8, 6.8, 0, 15]], H, { sk: () => 1.4 });
    if (L.ring) G.cyl(TOR, mm(T(0, 19.4, 13.4), RX(.12)), [[-1.4, 8.8], [1.4, 8.4]], wt, { n: 12 });
    two(s => { G.blade(TOR, mm(T(s * 1.6, 15.6, 24), RY(-s * .3), RZ(-s * 1.57)), [[0, 0, 2, 1.8], [0, 6, 5, 2.4], [0, 10.6, 6.4, 2], [0, 11.4, 5, 1.4]], A, { e: .7 }) }); G.box(TOR, T(0, 15.6, 24.6), 4, 5, 4, G.c('a'));
    two((s, i) => { const h = G.arm(i, d, [9, 11.6, 7], W, { fx: .42 }); h.f = 1; G.tube(h.b, I, [[s * .6, -d.ua - 4.6, 0, 11], [s * .6, -d.ua - 10, 0, 9]], sp, { fx: .44, sk: h.sk, cut: 1, noink: 0 }); for (const [y, q] of [[-4.2, 11.4], [-10.6, 9.1]]) G.tube(h.b, I, [[s * .6, -d.ua + y + .8, 0, q], [s * .6, -d.ua + y - .8, 0, q - .2]], wt, { fx: .45, sk: h.sk, cut: 1 }); for (const z of [-3, 0, 3]) G.spike(h.b + 2, h.W, [0, 3, z], [0, -8 + Math.abs(z), z * 1.3], 4, W);
      G.leg(i, d, [2.8, 2.2, 2], f); G.loft(FT[i], T(0, -d.ak, 3), [[0, 7, 9, .9, 0, 1], [1.8, 6, 8, .9, 0, .6], [4, 2, 2.4, .6, 0, -5]], f); for (const x of [-3, 3]) G.line(FT[i], T(0, -d.ak, 3), [[x * .3, 3.4, -2], [x, 1.8, 8.6]], .35) });
    const hy = 16, h = [13.6, 13.4, 13.6]; G.ball(HED, T(0, hy, 0), h, H);
    G.soft(HED, mm(T(0, hy - 3, 10), RX(Math.PI / 2 - .06)), [[-2, 7, 5.6, 0, 0], [6, 6, 4, 0, .8], [16, 6.2, 2.2, 0, 1.6], [28, 4.4, 1.5, 0, 1]], bl); G.soft(JAW, mm(T(0, 0, 0), RX(Math.PI / 2)), [[0, 5.6, 2.2], [10, 5, 1.9], [22, 4, 1.2]], G.c(dkn(L.bl, .16))); G.ball(HED, T(0, hy - 5, 13), [4, 1.6, 7], G.c('#8d2030')); two(s => G.ball(HED, T(s * 2, hy + .2, 18), [.9, .6, 1.2], G.c(dkn(L.bl, .6))));
    for (const [a, l] of [[-.5, 9], [.1, 12], [.7, 8]]) G.spike(HED, T(0, hy, -1), [0, 11, -2], [0, 11 + l * Math.cos(a), -2 - l * Math.sin(a) - 3], 3, H);
    two(s => G.eye(s * 6.6, surf(...h, 6.6, 3) - .4, 4.6, 4.8, { iris: '#17151c', lid: G.c(dkn(L.h, .2), 4), tilt: .1, lh: .5 })); G.crown(hy + 16, 8.4);
    /* mallet */
    const wd = G.c('#9a6136', 10, '#6d3f1f'), rd = G.c('#a82a35'), g = G.c('#f0b030', 1); G.cyl(WPN, RX(Math.PI / 2), [[-8, 1.7], [38, 1.7]], wd, { n: 8 }); const M = T(0, 0, 40); G.cyl(WPN, M, [[-12, 8.4], [-9, 8.8], [9, 8.8], [12, 8.4]], rd, { n: 14 }); for (const y of [-12, 12]) G.cyl(WPN, mm(M, T(0, y, 0)), [[-2.4, 9.6], [2.4, 9.6]], g, { n: 14 }); two(s => { const N = mm(M, T(s * 8.6, 0, 0), RZ(-s * Math.PI / 2)); const e = G.c('#f6bb3e', 3); G.cyl(WPN, N, [[-.4, 5], [.7, 5]], e, { n: 14 }); G.cyl(WPN, N, [[.4, 3.7], [1, 3.7]], G.c('#8f1f2b', 3), { n: 14 }); G.box(WPN, mm(N, T(0, 1.1, 0)), 5, .8, 1.5, e); G.box(WPN, mm(N, T(0, 1.1, 0)), 1.5, .8, 5, e) }); return d
  },
  skeletons(G, L) {
    const d = { ky: 1.08, kx: 1.14, hs: 1.2, hip: 35, hx: 6, th: 14, sh: 15, ak: 6, sx: 12, sy: 25, ua: 14, fa: 13, head: [0, 30, 5], wide: 7.6, h0: [-7, 6, 21], two: 9, eye: [0, 19, 0], ang: 37 }; G.ak = d.ak;
    const B = G.c(L.c), A = G.c('A'), a = G.c('a'), g = G.c('#f0b030', 1), k = G.c(INK), e = G.c(L.e, 2);
    for (let y = 1; y < 28; y += 4.4) G.ball(TOR, T(0, y, -2), [3, 2.4, 3], B, { sk: body }); G.ball(PEL, T(0, -1, 0), [8.6, 4.6, 6], B); two(s => G.ball(PEL, T(s * 5.6, 1, 0), [4, 5.4, 4.6], B)); for (let i = 0; i < 4; i++) { const y = 22 - i * 4.4, r = 10.4 - Math.max(0, i - 1) * 1; G.tube(TOR, I, [[-1, y + 1, -4, 1.4], [-r * .8, y + .6, -3, 1.6], [-r, y - 1, 2, 1.7], [-r * .6, y - 2.4, 7.4, 1.7], [0, y - 2.8, 9, 1.7], [r * .6, y - 2.4, 7.4, 1.7], [r, y - 1, 2, 1.7], [r * .8, y + .6, -3, 1.6], [1, y + 1, -4, 1.4]], B, { n: 6 }) } G.tube(TOR, I, [[0, 23, 8.4, 1.8], [0, 11, 9.6, 1.4]], B); G.ball(TOR, T(0, 15, 1), [7.4, 9, 5.4], k);
    G.soft(TOR, I, [[26, 4, 4], [31, 3, 3]], B); G.blade(TOR, T(0, 17.6, 12), [[0, -5, .3, .3], [0, 0, 3.4, 1.6], [0, 5, .3, .3]], e, { e: .3 }); G.tube(TOR, I, [[-9, 26, 5, .7], [-5, 24, 10.4, .7], [0, 23, 12, .7], [5, 24, 10.4, .7], [9, 26, 5, .7]], g, { n: 5 }); G.ball(TOR, T(0, 25, 12), 2.8, g);
    /* cape, hood */
    G.shell(CH, T(0, 0, 0), [[-55, 25, 19, 0, 7, .1, 1.5], [-36, 21.6, 16, 0, 7, .08, 1.5], [-18, 18, 13.4, 0, 8, .05, 1.5], [-3, 15.4, 10.4, 0, 8, 0, 1.45], [3, 9, 6.4, 0, 7, 0, 1.5]], A, { n: 18, t: 1, zig: 8, mi: a, sk: chain(50) }); G.shell(TOR, I, [[18, 17, 13, 0, 0, .05, .75], [24, 14.6, 11.6, 0, 0, .03, .7], [30, 9, 8, 0, 1, 0, .6]], A, { mi: a, n: 16 });
    const hy = 18; G.shell(HED, T(0, hy, 0), [[-19, 9, 10, 0, -4, 0, 1.2], [-13, 14.6, 15, 0, -3.4, 0, 1.12], [-3, 18, 19, 0, -2.6, 0, 1.0], [7, 18, 19.6, 0, -1.4, 0, .84], [13, 15.6, 18.4, 0, -.6, 0, .5], [16.4, 12.4, 15.4, 0, -.6, 0, .002], [20.4, 7.4, 9.6, 0, -1.6, 0, .002], [22.4, .8, .9, 0, -3, 0, .002]], A, { mi: a, n: 18, t: 1.2, edge: a });
    const h = [14.6, 14, 14.4]; G.ball(HED, T(0, hy + 1, 1.6), h, B); G.soft(HED, T(0, hy - 9.4, 5.6), [[-4, 6.6, 7], [0, 8, 8.4], [4, 9.4, 9]], B); two(s => { G.ball(HED, T(s * 9, hy - 5, 8), [3.6, 2.8, 4.4], B); G.ball(HED, mm(T(s * 6.2, hy + .8, 13.2), RY(s * .36)), [5, 5.2, 2.6], k); G.ball(EYE, mm(T(s * 6.2, 0, 15.4), RY(s * .36)), [2.7, 2.8, 1.3], e); G.ball(EYE, mm(T(s * 6.2, 0, 16.6), RY(s * .36)), [1.1, 1.1, .6], G.c('#ffffff', 3)); G.soft(HED, mm(T(s * 6.4, hy + 5.8, 13.6), RY(s * .4), RZ(s * .36)), [[-1.6, 5.4, 2.4], [1.4, 5, 2]], B) });
    G.spike(HED, T(0, hy - 4.4, 15.4), [0, -1.4, 0], [0, 2.4, 0], 1.6, k); G.soft(JAW, T(0, -2, 5), [[-4.4, 4.4, 5.4, 0, .6], [-1, 6.8, 7.4], [1.6, 7, 7.4]], B); for (let i = -3; i < 4; i++) { const x = i * 1.95, z = surf(8, 9, 8.4, x, 0); G.box(HED, T(x, hy - 12.4, z + 5), 1.75, 3.2, 1.6, G.c('#fbf6e8'), { c: .3 }); G.box(JAW, T(x * .92, .4, z + 4.4), 1.7, 2.8, 1.5, G.c('#f0e8d2'), { c: .3 }) } G.ball(HED, T(0, hy - 12, 5), [6, 2, 6.6], k); G.line(HED, T(0, hy, 0), [[-9, 12, 9.4], [-7.4, 9.4, 12], [-9.4, 8, 11.4], [-8, 5.6, 13.4]], .36);
    two((s, i) => { const h = G.arm(i, d, [2.3, 2.2, 1.9], B); G.ball(h.b, T(0, 0, 0), 3.8, B); G.ball(h.b, T(0, -d.ua, 0), 3.4, B, { sk: h.sk }); G.shell(h.b, mm(T(s * .4, 1, 0), RZ(s * .2)), [[-6, 6.8, 7.6], [1, 6.4, 7.2], [5.4, 3, 3.6], [6.6, .6, .6]], a, { a: .002, n: 12 }); G.ball(h.b + 2, h.W, [4, 4.2, 4.4], B); for (const z of [-2.4, 0, 2.4]) G.tube(h.b + 2, h.W, [[-s * 2.4, -1, z, 1.2], [-s * 3.4, -4.4, z, 1.1]], B, { n: 6 });
      const l = G.leg(i, d, [2.6, 2.4, 2.3], B); G.ball(l.b, T(0, 1, 0), 4.2, B); G.ball(l.b, T(0, -d.th, .6), [3.9, 3.9, 4.2], B, { sk: l.sk }); G.ball(FT[i], T(0, 0, 0), 3.4, B); foot(G, i, 5.2, 8.6, B, { h: 4 }) }); G.glows.push([EYE, [-6.2, 0, 16], 9, L.e], [EYE, [6.2, 0, 16], 9, L.e], [WPN, [-9, 0, 32], 10, L.e]); G.crown(hy + 23, 9);
    const st = G.c('#5b6577'), wd = G.c('#7b4c2a', 10, '#4f2d15'); G.cyl(WPN, RX(Math.PI / 2), [[-12, 1.8], [28, 1.8]], wd, { n: 8 }); G.cyl(WPN, RX(Math.PI / 2), [[-14, 2.4], [-11, 2.4]], g, { n: 8 }); const M = T(0, 0, 32); G.loft(WPN, M, [[-17, 6.6, 7, .34], [-13, 8.6, 9.4, .34], [13, 8.6, 9.4, .34], [17, 6.6, 7, .34]], st, { p: [[1, 1, 2.6, -.9, G.c('#525a6a')], [1, 5, 2.6, -.9, G.c('#525a6a')]] }); for (const y of [-14, 14]) G.loft(WPN, mm(M, T(0, y, 0)), [[-.8, 8.8, 9.6, .34], [.8, 8.8, 9.6, .34]], g); two(s => G.ball(WPN, mm(M, T(s * 8, 0, 0)), [1.8, 3.2, 3.2], e)); return d
  },
  bags(G, L) {
    const d = { ky: 1.2, kx: 1.26, hs: 1, hip: 24, hx: 7, th: 9, sh: 9, ak: 6, sx: 20, sy: 22, sz: 3, pole: [1, -.5, .5], ua: 17, fa: 16, head: [0, 0, 0], wide: 8, h0: [-8, 11, 29], two: 8, eye: [0, 43, 0], ang: 47, one: 1 }; G.ak = d.ak;
    const sr = L.p == 'stripe', C = sr ? G.c('#f1ebde', 7, '#c8353f') : G.c(L.c), S_ = G.c(L.s), k = G.c('#121017', 3), A = G.c('A'), a = G.c('a'), D = G.c('#2b2b36'), J = G.c('#2f3a55'), wt = G.c('#ece6da'), z = 13.4;
    /* the paper bag: a boxy body with a torn hem */
    const n = 24, ring = (y, w, dd, f) => [...Array(n).keys()].map(i => { const t = (i + .5) / n * TAU, c = Math.sin(t), s = Math.cos(t), p = v => Math.sign(v) * Math.pow(Math.abs(v), .34); return [p(c) * w, y + (f ? (i % 2 ? 3.4 : -2) : 0), p(s) * dd] }); G.rings(HED, I, [ring(-1, 19.4, 13.4, 1), ring(8, 19.4, 13.4), ring(30, 19, 13.2), ring(52, 18.4, 12.8), ring(60, 18, 12.4)], C, { th: 60, ik: 60, mt: G.c(dkn(L.c, .18)), mb: k, s: 1 });
    G.line(HED, I, [[-14, 56.4, 13], [0, 56, 13.3], [14, 56.6, 13]], .35); two(s => { G.line(HED, I, [[s * 19.6, 54, 0], [s * 19.8, 30, 1], [s * 20, 4, 0]], .4); });
    /* face cut in the paper */
    const cut = (M, P, m, zz, t = .8) => { const V = [...P.map(p => [p[0], p[1], zz]), ...P.map(p => [p[0], p[1], zz + t])], N = P.length, F = [{ i: [...Array(N).keys()].reverse(), m }, { i: [...Array(N).keys()].map(i => N + i), m }]; for (let i = 0; i < N; i++) F.push({ i: [i, (i + 1) % N, N + (i + 1) % N, N + i], m }); G.finish(HED, M, V, F, new Map(), { s: 3, th: 20 }) };
    two(s => { const E = [[-5.8, -4.6], [5, -5.4], [5.8, 1], [-6, 5.6]]; const M = s < 0 ? T(-9.2, 43, 0) : mm(T(9.2, 43, 0), MIR); cut(M, E.map(p => [p[0] * 1.3, p[1] * 1.32]), G.c(L.s, 12), z - .6, .7); cut(M, E.map(p => [p[0] * 1.08, p[1] * 1.08]), k, z, .5); G.ball(EYE, T(s * 9, -.4, z + .6), [3.5, 3.7, 1.2], G.c(L.e, L.n == 'Blackout' ? 2 : 3)); G.ball(EYE, T(s * 9 + .7, -.6, z + 1.5), [1.3, 1.4, .8], G.c(INK, 3)) });
    const zig = (q, m, o) => G.rings(HED, I, [...Array(9).keys()].map(i => { const x = -12 + i * 3, y = 25.4 + (i - 4) ** 2 * .16 + (i % 2 ? 1.5 : -1.5), h = i == 0 || i == 8 ? .2 : 2.4, e = i == 0 ? -q * 1.3 : i == 8 ? q * 1.3 : 0; return [[x + e, y + h + q, z + o + .6], [x + e, y - h - q, z + o + .6], [x + e, y - h - q, z + o], [x + e, y + h + q, z + o]] }), m, { th: 20, s: 3, noink: 1 }); zig(1.5, G.c(L.s, 12), -.4); zig(0, k, .1);
    if (L.p == 'tape') G.box(HED, mm(T(-11, 12, z + .2), RZ(-.4)), 13, 4.4, .6, G.c('#e5d9b8')); if (L.p == 'x') { for (const r of [.78, -.78]) G.box(HED, mm(T(-11, 13, z + .2), RZ(r)), 9, 1.6, .6, G.c('#ff5d5d')) } if (L.p == 'smile') G.line(HED, I, [[-14, 15, z + .4], [-10, 11, z + .5], [-4, 11.4, z + .5], [0, 15, z + .4]], .7, G.c('#d2433f'));
    /* headphones */
    G.tube(HED, I, [...Array(11).keys()].map(i => { const t = (i / 10 - .5) * Math.PI; return [Math.sin(t) * 22.4, 44 + Math.cos(t) * 21, 0, 2.7] }), A, { n: 8 }); G.tube(HED, I, [...Array(7).keys()].map(i => { const t = (i / 6 - .5) * 1.5; return [Math.sin(t) * 21, 44 + Math.cos(t) * 19.4, 0, 2.6] }), D, { n: 8 }); two(s => { const M = mm(T(s * 21.4, 41, 0), RZ(-s * Math.PI / 2)); G.cyl(HED, M, [[-2.4, 7.4], [1, 9], [3.6, 9], [5, 7]], A, { n: 16, md: [D] }); G.cyl(HED, M, [[4.6, 4.6], [5.8, 4]], G.c('a', 12), { n: 14 }) });
    two((s, i) => { const h = G.arm(i, d, [4, 3.8, 3.6], D); G.cyl(HED, mm(T(s * 19.4, 22, 3), RZ(s * Math.PI / 2)), [[-1, 5.8], [.8, 6.8]], S_, { n: 9 }); G.ball(HED, T(s * 19.6, 22, 3), [1.6, 5, 5], k); G.ball(h.b + 2, h.W, [5.4, 5.6, 5.8], wt); for (const zz of [-1.8, 1.8]) for (const q of [-1, 1]) G.line(h.b + 2, h.W, [[q * 4.4, 1, zz], [q * 4.2, -3.4, zz]], .35);
      G.leg(i, d, [5.6, 5, 4.6], J); foot(G, i, 6.2, 10, A, { h: 6.4, no: 1 }); G.soft(FT[i], T(0, -d.ak, 1.8), [[-.2, 6.4, 9.8], [2.6, 6.4, 9.8]], wt, { noink: 0 }); G.ball(FT[i], T(0, -d.ak + 3.4, 9), [5, 2.8, 3.6], wt); for (const y of [0, 1]) G.box(FT[i], mm(T(0, -d.ak + 7.4 + y * 2, 5.4 - y * 2.4), RX(-.7)), 5.6, 1, 1.8, wt) }); G.crown(68, 10);
    const wd = G.c('#c07f3f', 10, '#8f5a26'), N = G.c('#c9d2dc', 1), M = RX(Math.PI / 2); G.soft(WPN, M, [[-10, 2.4, 2.4], [-7, 2, 2], [6, 2.2, 2.2], [20, 4.4, 4.4], [36, 6.2, 6.2], [44, 5.4, 5.4], [47, 2.4, 2.4]], wd); for (let i = 0; i < 4; i++) G.cyl(WPN, mm(M, T(0, -6 + i * 3.4, 0)), [[-1.4, 2.6], [1.4, 2.6]], D, { n: 8 }); for (const [y, t] of [[28, 0], [32, 1.6], [36, 3.1], [40, .8], [40, 4], [33, 4.6]]) { const q = [Math.cos(t), Math.sin(t)]; G.tube(WPN, I, [[q[0] * 4, q[1] * 4, y, .7], [q[0] * 11, q[1] * 11, y + 1, .6]], N, { n: 6 }); G.ball(WPN, T(q[0] * 11, q[1] * 11, y + 1), .95, N) } return d
  },
  rabbits(G, L) {
    const d = { ky: 1.05, kx: 1.18, hs: 1.18, hip: 20, hx: 8, th: 8, sh: 7, ak: 5, sx: 11, sy: 27, ua: 13, fa: 11, head: [0, 30, 2], wide: 7.6, h0: [-7, 9, 21], two: 8, eye: [0, 18, 0], ang: 36 }; G.ak = d.ak;
    const C = G.c(L.c, 4), b = G.c(L.b, 4), A = G.c('A'), a = G.c('a'), pk = G.c(L.i), g = G.c('#f0b030', 1), hy = 18, lp = L.lop, fd = L.fold;
    G.soft(PEL, I, [[-13, 8, 8], [-8, 15.4, 15], [2, 17.4, 16.4, 0, -.6], [13, 14.6, 13.6, 0, 0], [24, 10.6, 10], [32, 6, 6]], C, { sk: body, n: 12 }); G.ball(PEL, T(0, 5, 4.6), [11, 18, 13.2], b, { sk: body });
    for (const [x, y, z, r] of [[0, -4, -21, 8.6], [-4.6, 1, -22, 5.4], [4.6, 1, -22, 5.4], [0, -9, -23, 5.6], [-5, -7, -23, 4.8], [5, -7, -23, 4.8], [0, -2, -28, 5.4]]) G.ball(PEL, T(x, y, z), r, b);
    G.shell(PEL, I, [[-4, 18.6, 17.8, 0, -.4, 0, .62], [3, 18.8, 17.8, 0, -.5, 0, .5], [13, 16, 15, 0, 0, 0, .4], [23, 12.4, 11.8, 0, 0, 0, .5], [28.6, 10, 9.6, 0, 0, 0, .7]], A, { sk: body, n: 18, t: 1, mi: a, edge: a }); two(s => { G.tube(PEL, I, [[s * 9.4, 1, 15.6, .6], [s * 13, -.6, 13, .6], [s * 16, 1, 9, .6]], g, { n: 5 }); for (const y of [2, 9]) G.ball(PEL, T(s * 8.8, y, 16.6 - y * .1), 1.3, g) });
    two((s, i) => { const h = G.arm(i, d, [5.4, 5, 4.6], C); paw(G, h, 5.6, C); G.shell(h.b, T(0, 0, 0), [[-4, 7, 7], [1, 7, 7], [5, 3.4, 3.4], [6.4, .5, .5]], A, { a: .002, n: 12, sk: h.sk }); G.leg(i, d, [8.6, 7.4, 6.2], C); foot(G, i, 6.8, 13, C, { h: 5.6 }) });
    const h = [18.6, 16.4, 16.6]; G.ball(HED, T(0, hy, 0), h, C); if (L.n == 'Ash' || lp) G.tube(HED, T(0, hy, 0), [[0, 1, 16, 1.6], [0, 8, 14.6, 2.6], [0, 14, 9, 1.6]], b); two(s => { G.ball(HED, T(s * 4, hy - 7.6, 14.4), [5.4, 4.4, 4], b); for (const y of [0, -5]) G.spike(HED, I, [s * 12, hy - 5 + y, 1], [s * 23, hy - 10 + y * 1.4, -2], 5, C, { up: -.6 }); for (const [x, y] of [[4, -7], [6.4, -8.4], [6, -5.8]]) G.ball(HED, T(s * x, hy + y, 17.6 - x * .18 + (y > -6 ? -.2 : 0)), .55, G.c(INK, 3)); for (const y of [0, 3]) G.line(HED, T(0, hy, 0), [[s * 8, -7 - y * .6, 16], [s * 16, -6.6 - y, 15.6], [s * 24, -6 - y * 1.6, 13]], .3, G.c('#f3eee4', 3)) });
    G.ball(HED, T(0, hy - 4, 18), [2.8, 2, 1.7], G.c('#ea8f9a')); G.line(HED, T(0, hy, 0), [[-6.4, -10.4, 16], [-3, -11.6, 17.6], [0, -8, 18.6], [3, -11.6, 17.6], [6.4, -10.4, 16]], .42); G.ball(HED, T(0, hy - 11.4, 13), [4, 2.4, 3.4], G.c('#8d2030')); G.ball(JAW, T(0, .4, 12), [4.4, 2.2, 4], b); two(s => G.box(HED, T(s * 1.45, hy - 13, 17), 2.6, 5, 1.2, G.c('#fffdf6'), { c: .3 }));
    two((s, i) => { const e = i ? EL : ER, M = mm(T(s * 8, hy + 12, -1), RZ(-s * .13)); if (lp) { const q = mm(T(s * 13, hy + 11, -1), RZ(s * .16)); G.tube(e, q, [[0, 0, 0, 4], [s * 5, -1, 0, 5.4], [s * 7.4, -12, 0, 7], [s * 7.4, -26, 1, 6.6], [s * 6, -34, 2, 3.6]], C, { fl: .5, n: 10 }) } else if (fd && i == 0) { G.tube(e, M, [[0, 0, 0, 5], [0, 12, 0, 6.6], [0, 21, 0, 6.6], [0, 26, 4, 6.4], [0, 22, 9.4, 6], [0, 12, 11, 3.4]], C, { n: 10, fl: .42 }) } else { G.soft(e, M, [[-3, 5.4, 3], [8, 7.4, 3.6], [22, 7.8, 3.4], [34, 5.4, 2.4], [41, 1.8, 1.2]], C); G.soft(e, mm(M, T(0, 0, 2)), [[1, 3, 1.6], [10, 4.4, 2.2], [22, 4.8, 2.2], [32, 3, 1.4], [36, .8, .6]], pk) }
      G.eye(s * 7.4, surf(...h, 7.4, 0) - .4, 4.6, 4.8, { iris: L.e, lid: G.c(dkn(L.c, .2), 4), tilt: .42, lh: .7, brow: dkn(L.c, L.c == '#2c2a35' ? .7 : .55) }) }); G.crown(hy + 18, 9);
    /* the giant carrot */
    const M = RX(Math.PI / 2), o = G.c('#f07a1e', 11), lf = G.c('#4c9a3e'); G.soft(WPN, M, [[-9, 1.6, 1.6], [0, 4.4, 4.4], [13, 8.4, 8.4], [29, 11.8, 11.8], [40, 11.6, 11.6], [47, 6, 6]], o); for (const [y, r] of [[-3, 3.6], [1, 4.8]]) G.cyl(WPN, mm(M, T(0, y, 0), RZ(.16)), [[-1.7, r], [1.7, r + .6]], G.c('#eee4cf'), { n: 10 }); for (const [y, t, r] of [[12, 0, 7], [18, 2.6, 8.2], [23, .7, 9], [28, 3.7, 9.5], [32, 1.6, 9.5], [30, 5.3, 9.5], [20, 4.7, 8.6]]) G.line(WPN, I, [-.3, 0, .3].map(q => [Math.cos(t + q) * r * 1.2, Math.sin(t + q) * r * 1.2, y + q * 1.6]), .45, G.c('#a84a0c', 3)); for (const [r, q, l] of [[0, 0, 19], [.75, 0, 17], [-.75, 0, 17], [.4, 1.5, 17], [-.5, 1.4, 16]]) G.blade(WPN, mm(T(0, 0, 44), RZ(q), RY(r), M), [[0, 0, 1.8, 1.2], [0, l * .5, 6.6, 1.7], [0, l * .85, 5, 1.2], [0, l * 1.2, .2, .2]], lf, { e: .2 }); return d
  },
  polars(G, L) {
    const d = { ky: 1.06, kx: 1.36, hs: [1.1, 1.44, 1.14], hip: 28, hx: 10, th: 11, sh: 10, ak: 7, sx: 18.6, sy: 32, ua: 16, fa: 14, head: [0, 34, 9], wide: 9.6, h0: [-23, 8, 21], lh: [-23, 7, 15], eye: [0, 18.4, 0], ang: -88, lean: .07, ws: 1 }; G.ak = d.ak;
    const F = G.c('#eceae4', 4), b = G.c(L.b), cl = L.c && G.c(L.c), t = L.t && G.c(L.t), gt = G.c(L.gold ? L.t : '#d9a63e', 1), K = G.c('#8f8a88'), A = G.c('A', 11), k = G.c('#17151c', 11), hy = 17, nq = L.hat == 'nq', sh = L.hat == 'sh', bk = v => smo((v[1] + 2) / 26), dn = (y, z = 0) => z + [[-22, 21.6], [-8, 22], [6, 21.6], [20, 19.4], [32, 16]].reduce((a, q, i, L) => i && y >= L[i - 1][0] ? L[i - 1][1] + (q[1] - L[i - 1][1]) * clamp((y - L[i - 1][0]) / (q[0] - L[i - 1][0]), 0, 1) : a, 21.6);
    G.soft(PEL, I, [[-22, 23, 20.4, 0, 1, .035], [-10, 23, 21, 0, 1.2, .025], [6, 22.6, 20.8, 0, 1, .012], [20, 21, 19.4, 0, 0], [32, 18, 16], [40, 11.6, 11, 0, 2], [44, 6, 6, 0, 3]], b, { sk: bk, n: 22, w: 8, mb: G.c(dkn(L.b, .5)) });
    const sm = G.c(dkn(L.b, .32), 12); if (!nq) for (const x of [-9, 9]) G.line(PEL, I, [[x, 14, dn(14) - 2], [x * 1.08, 0, dn(0) - 1.6], [x * 1.15, -18, dn(-18) - 2]], .45, sm, { sk: bk });
    if (L.neck == 'collar' || L.neck == 'one') { G.line(TOR, I, [[0, 36, 14], [0, 28, 17.6], [0, 16, 20]], .5, sm); for (const y of [19, 25, 31]) G.ball(TOR, T(1.8, y, dn(y) + .2), 1, G.c('#d7c9a6')) }
    if (L.neck == 'long' || L.dag) { const q = G.c(L.dag ? L.p : '#b8894a'); G.line(TOR, I, [[0, 36, 14], [0, 28, 17.6], [0, 18, 19.6]], .5, sm); G.tube(TOR, I, [[-7, 35, 14, .8], [0, 27, 18.4, .9], [7, 35, 14, .8]], q, { n: 6 }); G.tube(TOR, I, [[0, 27, 18.6, .7], [0, 19, 20.6, .7]], q, { n: 6 }); G.soft(TOR, T(0, 15, 21), [[-5, 2.6, 1.8], [2.4, 1.4, 1.2], [4, .8, .8]], q) }
    if (L.dag) { const o = G.c('#7a4a2a'), w = G.c('#cfd6df', 1); G.shell(PEL, I, [[4, 23.8, 22, 0, 1], [9, 23.4, 21.8, 0, 1]], o, { a: .002, n: 20, t: .8, sk: bk }); G.shell(PEL, I, [[5.9, 24.2, 22.4, 0, 1], [7.1, 24.2, 22.4, 0, 1]], w, { a: .002, n: 20, t: .8, sk: bk }); G.loft(PEL, T(0, 13, 24), [[-4, 2, 1.4, .3], [2, 1.7, 1.3, .3], [4, 3.4, 1.6, .3], [6, 3.4, 1.6, .3]], G.c('#8a5a2a')); G.tube(PEL, I, [[0, 9, 24, 3], [0, 0, 24.4, 3], [2, -6, 24.4, 2.8], [7, -8, 24, 2.2], [11, -5, 23, 1.3]], w, { n: 8 }); G.cyl(PEL, T(0, 6.6, 24), [[-1, 3.6], [1, 3.6]], G.c('#e0aa3e', 1)) }
    if (nq) { const e = G.c(L.em, 12); for (let i = 0; i < 5; i++) { const y = -11 + i * 7.4; G.blade(PEL, T(0, y, dn(y) + .7), [[0, -3.5, .2, .4], [0, 0, 3, .9], [0, 3.5, .2, .4]], e, { e: .2, sk: bk }); two(s => G.ball(PEL, T(s * 6.4, y, dn(y) - .4), .95, e, { sk: bk })) } for (let i = -4; i < 5; i++) { const a = i * .2; G.ball(PEL, T(Math.sin(a) * 23, -18.6, Math.cos(a) * 21.4 + 1), 1.1, e) } }
    if (cl) { G.shell(PEL, I, [[-23, 30, 27, 0, -4, .05, .66], [-19.4, 29.6, 26.6, 0, -4, .05, .64], [-4, 28, 26, 0, -3, .035, .56], [12, 26, 24.4, 0, -1.6, .02, .5], [26, 23, 21, 0, 0, 0, .46], [36, 18, 15.4, 0, 0, 0, .5], [41, 12.2, 11, 0, 1, 0, .66]], cl, { sk: bk, n: 26, w: 8, t: 1.3, mi: G.c(L.l), edge: t, md: [t] });
      if (L.scarf) two(s => { G.tube(PEL, I, [...Array(15).keys()].map(i => { const y = -21 + i * 4, u = clamp((y + 23) / 59, 0, 1), a = .66 - u * .18; return [s * Math.sin(a) * (30 - u * 11), y, Math.cos(a) * (26.4 - u * 10) - 3.4 + u * 3.6, i % 2 ? 4.7 : 3.7] }), G.c('#6b4324', 4), { sk: bk, n: 8 }) }) }
    two((s, i) => { const m = cl || b, h = G.arm(i, d, [9.6, 9.4, 9.8], m); G.tube(h.b, I, [[0, -23.6, 0, 11], [0, -27.8, 0, 11.2]], cl ? t : G.c(dkn(L.b, .16)), { sk: h.sk, cut: 1, noink: 0 }); if (L.gold) G.tube(h.b, I, [[0, -11.4, 0, 10.3], [0, -12.8, 0, 10.3]], t, { sk: h.sk, cut: 1 }); G.ball(h.b + 2, mm(h.W, T(0, -2, 0)), [6.8, 7, 7.4], F); for (const z of [-4, 0, 4]) G.spike(h.b + 2, h.W, [0, -6, z], [-s * .6, -14.6, z * 1.2 + 2], 1.8, K, { noink: 1 }); G.leg(i, d, [8.6, 8, 7.4], F); foot(G, i, 8.8, 12, F, { h: 7, no: 1 }); for (const x of [-4.4, 0, 4.4]) G.spike(FT[i], T(0, -d.ak, 0), [x, 2.6, 12], [x * 1.1, .8, 17.4], 1.8, K) });
    const by = -d.ua - d.fa; if (nq) { const M = T(-5, by - 17, 2); G.loft(5, M, [[-6.4, 3, 8.4, .3], [4.6, 2.6, 6.8, .3]], G.c('A'), { p: [[0, 5, 1.2, .5, G.c('a')]] }); G.loft(5, mm(M, T(0, 3.4, 0)), [[-2.4, 3.4, 7.6, .3], [1.6, 3, 7, .3]], G.c('a')); G.ball(5, mm(M, T(-3.4, 1, 0)), 1.4, G.c('#f0c050', 1)); G.tube(5, M, [[0, 4, -4.6, .9], [0, 11, -3, .9], [0, 11, 3, .9], [0, 4, 4.6, .9]], G.c('a'), { n: 6 }) } else { for (let i = 0; i < 11; i++) { const q = i / 11 * TAU; G.ball(5, T(-9, by - 6 + Math.cos(q) * 5.6, Math.sin(q) * 4.4), 1.5, A) } G.soft(5, T(-9, by - 14.6, 0), [[-5, 2, 1.6], [2, .8, .8]], A) }
    /* head */
    const h = [15.6, 13.6, 15.4]; G.ball(HED, T(0, hy, 0), h, F);
    if (nq) { const v = L.p ? G.c(L.v, 13, L.p, L.p2) : G.c(L.v), tr = G.c(L.t, 12); G.soft(HED, T(0, hy, 0), [[-23, 13.6, 18.6, 0, 3, .055], [-14, 14, 19.6, 0, 3.4, .035], [-5, 14.4, 20, 0, 3, .012], [-1.6, 14.8, 18.4, 0, 1.6]], v, { n: 20, w: 7 }); G.tube(HED, T(0, hy, 0), [...Array(9).keys()].map(i => { const q = (i / 8 - .5) * 2.3; return [Math.sin(q) * 14.6, -1.2 - Math.abs(q) * .3 + Math.cos(q * 1.4) * .5, Math.cos(q) * 18.6 + 1.6, .75] }), tr, { n: 6 }); if (!L.p) G.line(HED, T(0, hy - 22.6, 3), [...Array(9).keys()].map(i => { const q = (i / 8 - .5) * 2.2; return [Math.sin(q) * 13.7, 0, Math.cos(q) * 18.7] }), .6, tr);
      const op = [.6, .72, .84, .8, .002]; G.shell(HED, T(0, hy, 0), [[-28, 21.4, 19, 0, -3, .05, .84], [-14, 19.8, 19, 0, -2, .03, .8], [-2, 18.6, 19, 0, -1, 0, .8], [3.6, 18.3, 19.3, 0, -.4, 0, .62], [7.4, 17.4, 18.8, 0, -.4, 0, .002], [12.4, 14, 15.4, 0, -.6, 0, .002], [16.6, 7.6, 8.4, 0, -1, 0, .002], [18, .9, .9, 0, -1, 0, .002]], v, { n: 24, a: .002, t: 1.1 });
      G.tube(HED, T(0, hy, 0), [[-28, .84, 21.4, 19, -3], [-14, .8, 19.8, 19, -2], [-2, .8, 18.6, 19, -1], [3.6, .66, 18.2, 19.4, -.3], [6.2, .3, 17.9, 19.5, 0], [6.8, 0, 17.9, 19.6, 0], [6.2, -.3, 17.9, 19.5, 0], [3.6, -.66, 18.2, 19.4, -.3], [-2, -.8, 18.6, 19, -1], [-14, -.8, 19.8, 19, -2], [-28, -.84, 21.4, 19, -3]].map(([y, a, rx, rz, z]) => [Math.sin(a) * rx, y, Math.cos(a) * rz + z, .75]), tr, { n: 6 });
      if (L.coin) for (let i = -4; i < 5; i++) { const a = i * .17; G.ball(HED, T(Math.sin(a) * 18.6, hy + 8.6 - Math.abs(i) * .35, Math.cos(a) * 20), [1.4, 1.4, 1], G.c('#efae2e', 11)) }
      if (L.bt) { const m = G.c(L.bt, 11), zz = x => surf(15.2, 1, 20.4, x, 0) + 2.4; G.rings(HED, T(0, hy, 0), [[-12, -1.2, -7.4], [-8, -2.6, -8.6], [-4, -2.4, -8], [-1.6, -.4, -10], [0, 0, -11.6], [1.6, -.4, -10], [4, -2.4, -8], [8, -2.6, -8.6], [12, -1.2, -7.4]].map(([x, a, b], i) => { const z = zz(x) + (i > 2 && i < 6 ? 1 : 0), e = i == 4 ? 1.4 : 0; return [[x, a, z + e], [x, b, z + e], [x, b, z - 1.4], [x, a, z - 1.4]] }), m, { th: 30, s: 1.4 }); G.box(HED, T(0, hy + 2.4, 21), 2.6, 7.4, 1.6, m, { k: .8 }); G.tube(HED, T(0, hy, 0), [-1, -.5, 0, .5, 1].map(q => [Math.sin(q * .72) * 16, 5.6 - q * q * .9, Math.cos(q * .72) * 19.4 + .8, 1.2]), m, { n: 6 }) } }
    else { G.soft(HED, mm(T(0, hy - 3.6, 8), RX(Math.PI / 2)), [[-4, 12, 9.6], [6, 9.6, 7.8, 0, .5], [14, 7.4, 6.2, 0, .5], [19, 4.2, 3.8, 0, .3]], G.c('#f1efe9')); G.ball(HED, T(0, hy, 26.4), [4, 2.9, 3], k); G.ball(HED, T(-1.4, hy + 1.3, 28.6), [1, .55, .5], G.c('#ffffff', 3)); G.line(HED, T(0, hy, 0), [[-9.4, -4.6, 15.6], [-4.8, -8.4, 22], [0, -5.8, 26.2], [4.8, -8.4, 22], [9.4, -4.6, 15.6]], .46); G.ball(JAW, T(0, 3.4, 13), [6.6, 3, 9], F); G.ball(HED, T(0, hy - 9.6, 12), [5.6, 2.2, 8], G.c('#7c1f2c')); two(s => { G.spike(HED, T(0, hy, 0), [s * 4.4, -8, 21.6], [s * 4.5, -10.8, 22], 1.1, G.c('#fffaf0')); for (const [x, y] of [[6, -3.4], [8, -5.4], [7.6, -2.4]]) G.ball(HED, T(s * x, hy + y, 24 - x * .8), .5, G.c(INK, 3)) }) }
    two(s => G.eye(s * 6.4, surf(...h, 6.4, 1) + (nq ? 1.6 : .7), 3.1, 2.7, { iris: L.e || (L.hat == 'tu' || L.up || L.scarf ? '#4f9ad0' : '#c98a2c'), lid: G.c('#bdb9b0'), tilt: .34, brow: '#55525a' }));
    if (sh) { const w = L.p ? G.c('#f4f0e8', 6, L.p) : G.c('#f6f4ee'), he = L.p ? G.c('#f4f0e8', 15, L.p) : G.c('#f6f4ee', 15, '#d9d4c8'), lo = L.cobra ? [[-16, 24, 18, 0, -9, .06, 1.35], [-13, 23, 18, 0, -8, .06, 1.3], [-6, 20.6, 18, 0, -4, .04, 1.15]] : L.up ? [[-20, 20, 18.6, 0, -1, .06, .8], [-17.4, 19.8, 18.6, 0, -1, .06, .8], [-8, 19, 18.6, 0, -1, .03, .9]] : [[-31, 21.4, 20.4, 0, 0, .08, .5], [-27.4, 21.2, 20.2, 0, 0, .08, .5], [-14, 19.6, 19, 0, -.6, .05, .66]];
      G.shell(HED, T(0, hy, 0), [...lo, [-2, 18.4, 18.4, 0, -1, .02, .84], [5, 17.2, 17.6, 0, 0, 0, .72], [7.4, 16.8, 17.4, 0, .2, 0, .002], [12.4, 12.8, 13.6, 0, 0, 0, .002], [16, 5.4, 6, 0, 0, 0, .002], [17, .9, .9, 0, 0, 0, .002]], w, { n: 26, a: .002, t: 1.2, w: 8, md: [he] });
      const ag = G.c('#17161c', 14, '#3a3844'); for (const [y, r] of [[7.8, 17.6], [11, 15.6]]) G.tube(HED, mm(T(0, hy + y, 0), RX(.1)), [...Array(17).keys()].map(i => { const q = i / 16 * TAU; return [Math.sin(q) * r, 0, Math.cos(q) * r * 1.03, 2] }), ag, { n: 8 }); if (L.cobra) G.tube(HED, T(0, hy, 0), [[-8, 8, -15, 1], [-13, -2, -19, 1], [-15, -13, -22, 1.4]], G.c('#1a1920'), { n: 6 });
      if (L.up) G.tube(HED, T(0, hy, 0), [[-17, -14, 6, 4], [-19.6, -4, 2, 5], [-18.6, 8, 0, 5.4], [-12, 16, 2, 5.4], [-1, 18.6, 4, 5], [9, 15.4, 5, 3.6]], w, { n: 10 });
      if (L.scarf) G.tube(TOR, I, [...Array(13).keys()].map(i => { const q = i / 12 * TAU + 2.6; return [Math.sin(q) * 17, 33 + Math.cos(q) * -2.4, Math.cos(q) * 15.4 + 5, 5] }), w, { n: 10 }) }
    if (L.hat == 'tu') { const w = L.p ? G.c(L.w, 13, L.p, L.p2) : G.c(L.w), w2 = L.p ? w : G.c(dkn(L.w, .08)); G.ball(HED, T(0, hy + 8.4, -1), [17.4, 10, 17.4], w); for (let i = 0; i < 4; i++) { const r = 18 - i * 2.5, q0 = i * 1.4; G.tube(HED, mm(T(0, hy + 6 + i * 3.4, -.8), RX(.1), RZ(i % 2 ? .12 : -.12)), [...Array(17).keys()].map(j => { const q = j / 16 * TAU + q0; return [Math.sin(q) * r, 0, Math.cos(q) * r, 3.5] }), i % 2 ? w2 : w, { n: 8 }) } G.ball(HED, T(0, hy + 18, -1), [8, 3.6, 8], w2); if (L.tail) G.shell(HED, T(0, hy, 0), [[-25, 17, 15, 0, -5, .08, 1.7], [-10, 18.4, 17, 0, -3, .05, 1.5], [6, 17, 17, 0, -1, 0, 1.4]], w, { n: 14, zig: 4, w: 9 }); two((s, i) => { if (!L.tail) G.ball(i ? EL : ER, T(s * 15.6, hy + 1, -2), [4, 4, 3], F); for (const y of [0, 6]) G.spike(HED, I, [s * 11, hy - 4 - y * .6, 0], [s * 20, hy - 9 - y, -4], 5, F, { up: -.6 }) }) }
    G.crown(hy + (L.hat == 'tu' ? 23 : 19.6), 8.4); const wd = G.c('#7a4a2a', 10, '#54301a'); G.cyl(WPN, RX(Math.PI / 2), [[-6, 1.9], [30, 1.6]], wd, { n: 8 }); G.cyl(WPN, RX(Math.PI / 2), [[29, 2.4], [34.4, 2.4]], G.c('#cfd6df', 1), { n: 8 }); G.ball(WPN, T(0, 0, -7.4), 3.4, G.c('#d9dde4', 1)); return d
  }
};
const MIR = S(-1, 1, 1), chs = new Map();
const DIR = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1], [1, 1, 1], [-1, 1, 1], [1, 1, -1], [-1, 1, -1], [1, -1, 1], [-1, -1, 1], [1, -1, -1], [-1, -1, -1]];
const extremes = ps => { const o = []; for (const p of ps) { if (p.bone == CRN) continue; const s = new Set(); for (const d of DIR) { let b = -1e9, w = null; for (const v of p.v) { const q = dot(v, d); if (q > b) { b = q; w = v } } s.add(w) } for (const v of s) o.push([Math.round(p.sk ? p.sk(v) : p.bone), v]) } return o };
const cook = (G, lv, wire) => { let p = G.parts; for (let i = 0; i < lv; i++) p = p.map(q => q.big || i < lv - 1 || wire ? subdivide(q) : q); return upload(bake(p, wire ? !lv : undefined)) };
function chr(kind, look, lv = 1, wire) { const id = kind + look + '/' + lv + (wire ? 'w' : ''); if (chs.has(id)) return chs.get(id); const L = LOOK[kind][look], G = new Toon(), d = BUILD[kind](G, L), r = { d, pal: G.pal, geo: cook(G, lv, wire), kind, glows: G.glows, ext: extremes(G.parts) }; chs.set(id, r); return r }
/* !protect: what each one puts on */
const ARMOR = {
  soldiers(G) { const m = G.c('#8d97a6', 1), v = G.c('#5f7f96', 11), k = G.c('#24262e'); G.soft(HED, T(0, 14, 1.4), [[-14, 8, 11, 0, 5], [-9, 14, 17.4], [0, 16.6, 19], [6, 16, 18.6], [9.6, 14, 17, 0, 0]], v, { n: 14, noink: 0 }); G.tube(HED, T(0, 24, 1), [...Array(9).keys()].map(i => { const q = (i / 8 - .5) * 2.8; return [Math.sin(q) * 17, 0, Math.cos(q) * 18, 1.5] }), k, { n: 6 }); G.loft(TOR, T(0, 0, 1), [[3, 11, 12, .4], [13, 13.4, 13.4, .4], [23, 11, 11, .4]], m); two((s, i) => { const b = i ? 6 : 3; G.shell(b, mm(T(s * 1.6, 1, 0), RZ(s * .14)), [[-10, 9, 10], [-2, 9.6, 10.4], [5, 6.4, 7], [7.4, .7, .7]], m, { a: .002, n: 14 }) }) },
  bears(G) { const w = G.c('#a06a3a', 10, '#7a4d28'), l = G.c('#4a3226'), g = G.c('#c9a35a', 1), sk = body; for (let i = -4; i < 5; i++) { const a = i * .27, h = 15 + (i % 2 ? 2 : 0); G.loft(PEL, mm(T(Math.sin(a) * 25.6, 16, Math.cos(a) * 26 - 1), RY(a)), [[-h, 3.6, 1.4, .2], [h, 3.6, 1.4, .2]], w, { sk }) } for (const y of [6, 25]) { G.tube(PEL, I, [...Array(17).keys()].map(i => { const q = i / 16 * TAU; return [Math.sin(q) * 27.6, y, Math.cos(q) * 28 - 1, 2] }), l, { n: 6, sk }); two(s => G.ball(PEL, T(s * 9, y, 27.6), 1.5, g, { sk })) } },
  cats(G) { const m = G.c('#c3cad2', 1), b = G.c('#2f7fd0'), f = G.c('#f4f7fa', 12); G.cyl(HED, T(0, 30, 0), [[-8, 14.6], [-6, 14.6], [6, 14.6], [8, 15.2]], b, { n: 18, md: [m, b, m], mt: G.c('#8d97a2', 1) }); G.tube(HED, T(0, 30, 0), [...Array(17).keys()].map(i => { const q = i / 16 * TAU; return [Math.sin(q) * 14.6, 8, Math.cos(q) * 14.6, 1.2] }), m, { n: 6 }); G.soft(HED, mm(T(0, 30, 14.8), RZ(1.571)), [[-6, .3, .6], [-1, 3.2, .9], [4, 1, .7], [6.4, 3, .6]], f, { n: 8 }); G.cyl(HED, mm(T(-13, 41, -9), RZ(.9), RX(-.3)), [[-.8, 11], [.8, 11]], m, { n: 16 }) },
  ducks(G) { const w = G.c('#f4f0e8', 11), rd = G.c('#d8343f', 11), n = 16; for (let i = 0; i < n; i++) { const P = [0, .34, .67, 1].map(q => { const a = (i + q) / n * TAU; return [Math.sin(a) * 25, 3, Math.cos(a) * 27 - 3, 8.4] }); G.tube(PEL, I, P, i % 4 < 2 ? rd : w, { n: 10, cut: 1 }) } },
  skeletons(G) { const m = G.c('#a8b0ba', 1), k = G.c('#6d757f', 1); G.soft(HED, mm(T(0, 25, 1), RZ(-.12)), [[-2, 20.8, 21.2], [0, 20.4, 20.8], [8, 18.6, 19], [18, 16.4, 16.8], [19.4, 15, 15.4]], m, { n: 18, noink: 0, th: 40 }); for (const y of [0, 15]) G.tube(HED, mm(T(0, 25, 1), RZ(-.12)), [...Array(17).keys()].map(i => { const q = i / 16 * TAU, r = y ? 17.4 : 20.8; return [Math.sin(q) * r, y, Math.cos(q) * r * 1.02, 1.3] }), k, { n: 6 }) },
  bags(G) { const b = G.c('#bcd9ee', 11), t = G.c('#d9a35a'); G.loft(TOR, T(0, 6, 0), [[-12, 20.6, 17.2, .22], [10, 20.6, 17.2, .22]], b); for (let y = 0; y < 3; y++) for (let i = -2; i < 3; i++) { G.ball(TOR, T(i * 7.4 + (y % 2 ? 1.6 : -1.6), 0 + y * 6.6, 17.2), [2.7, 2.7, 1.7], b); if (Math.abs(i) < 2) two(s => G.ball(TOR, T(s * 20.6, y * 6.6, i * 8), [1.7, 2.7, 2.7], b)) } G.loft(TOR, T(0, 15.4, 0), [[-1.7, 21, 17.6, .22], [1.7, 21, 17.6, .22]], t) },
  rabbits(G) { const c = ['#7cc35a', '#5fa844', '#93d56c'].map(x => G.c(x)), v = G.c('#d6f0b8', 12), sk = body; G.soft(PEL, T(0, 8, 0), [[-15, 13, 12], [-8, 19.6, 19], [4, 21, 20.4], [13, 18, 17.4], [16, 14, 13.6]], c[1], { sk, n: 14 }); for (const [a, y, n, q] of [[3.14, 9, 0, 1], [1.75, 8, 2, 1], [-1.75, 8, 2, 1], [.62, 9, 0, 1], [-.62, 9, 0, 1], [0, 7, 2, 1.12]]) { const M = mm(RY(a), T(0, y, 19.6), RX(-.06), S(q)); G.soft(PEL, M, [[-15, 2, 1.6], [-9, 9, 3], [0, 12.4, 3.6], [8, 10.6, 3.4], [13, 5.4, 3], [15.4, 1, 1.6, 0, 1.4]], c[n], { sk, n: 10, noink: 0 }); G.line(PEL, mm(M, T(0, 0, 3.4)), [[0, -13, -1.4], [0, 0, .4], [0, 12, -.6]], .6, v, { sk }); two(s => { for (const y of [-7, 0, 6]) G.line(PEL, mm(M, T(0, 0, 3.2)), [[0, y, .3], [s * (7.6 - Math.abs(y) * .4), y + 5, -1]], .36, v, { sk }) }) } },
  polars(G) { const g = G.c('#dca63c', 1), w = G.c('#6b4423', 10, '#523219'), M = mm(T(-4, 7, 27), RX(Math.PI / 2 - .05), RY(-.1)); G.cyl(TOR, M, [[-1.4, 18.6], [1.4, 18.6]], g, { n: 20 }); G.soft(TOR, M, [[0, 16, 16], [2.6, 14.6, 14.6], [4.4, 8, 8]], w, { n: 20 }); G.ball(TOR, mm(M, T(0, 4.6, 0)), [5.4, 3.4, 5.4], g); for (let i = 0; i < 10; i++) { const q = i / 10 * TAU; G.ball(TOR, mm(M, T(Math.sin(q) * 16.6, 2, Math.cos(q) * 16.6)), 1.3, G.c('#fff0c0', 11)) } } };
function armor(kind) { const id = 'arm/' + kind; if (chs.has(id)) return chs.get(id); const G = new Toon(); ARMOR[kind](G); const r = { pal: G.pal, geo: cook(G, 1) }; chs.set(id, r); return r }
/* its bones while it pops on: grows past its size, then settles */
const armorB = (B, k) => { const o = B.slice(), s = S(Math.max(.001, k)); for (const [b, y] of [[PEL, 14], [TOR, 14], [HED, 18], [3, 0], [6, 0]]) o[b] = mm(B[b], T(0, y, 0), s, T(0, -y, 0)); return o };

/* light that spills from glowing eyes and gems, painted over the finished picture */
function halo(g, C, B, tilt) { if (!C.glows.length || !B[WPN]) return; const pr = project(tilt); for (const [b, p, r, c] of C.glows) { const [x, y] = pr(at(B[b], p)), q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, c + 'b0'); q.addColorStop(.4, c + '48'); q.addColorStop(1, c + '00'); g.fillStyle = q; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill() } }

/* ---- 5. bones, driven by the same numbers the app already sends to the flat characters ---- */
const ease = t => t < .5 ? 2 * t * t : 1 - 2 * (1 - t) * (1 - t);
const kf = (t, ks) => { if (t <= ks[0][0]) return ks[0][1]; for (let i = 1; i < ks.length; i++) if (t <= ks[i][0]) { const [a, u] = ks[i - 1], [b, v] = ks[i], e = ease((t - a) / (b - a)); return Array.isArray(u) ? u.map((x, j) => x + (v[j] - x) * e) : u + (v - u) * e } return ks[ks.length - 1][1] };
const inv = m => mul([m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, 0, 0, 0, 1], T(-m[12], -m[13], -m[14]));
/* two bones from r to t, bending towards p; -y runs along each bone */
Object.assign(LOOK, { soldiers: NLC.K.soldiers.looks, bears: NLC.K.bears.looks, cats: NLC.K.cats.looks, ducks: NLC.K.ducks.looks, skeletons: NLC.K.skeletons.looks, bags: NLC.K.bags.looks, rabbits: NLC.K.rabbits.looks, polars: NLC.K.polars.looks });
/* ---- 5. moving: one pose from a few numbers. P: t time, ph steps, w walking, a swing 0..1, h jerk, d dance weight (dm which, dk its clock), eat, up, win, sw sway spring, sq squash spring,
   sp {v,h,k} coming in, ko {v,t,s} going down ---- */
const eo3 = t => 1 - (1 - clamp(t, 0, 1)) ** 3, ei2 = t => clamp(t, 0, 1) ** 2, seg = (t, a, b) => clamp((t - a) / (b - a), 0, 1), back = t => { t = clamp(t, 0, 1) - 1; return 1 + 2.7 * t * t * t + 1.7 * t * t }, mix = (a, b, k) => a + (b - a) * k, rnd1 = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x) };
/* a throw that bounces: height at time t */
const hop = (t, H, D, n = 2, q = .3) => { let h = H, d = D, x = t; for (let i = 0; i <= n; i++) { if (x < d) return 4 * h * (x / d) * (1 - x / d); x -= d; h *= q; d *= Math.sqrt(q) } return 0 };
const GAIT = { soldiers: [.045, 1, 0], bears: [.1, 1.3, 0], cats: [.05, .9, 0], ducks: [.17, .8, 0], skeletons: [.08, 1.3, 0], bags: [.1, 1.8, 0], rabbits: [.03, 1, 1], polars: [.08, .9, 0] };
const rot = m => { const o = m.slice(); for (const c of [0, 4, 8]) { const l = Math.hypot(o[c], o[c + 1], o[c + 2]) || 1; o[c] /= l; o[c + 1] /= l; o[c + 2] /= l } o[12] = o[13] = o[14] = 0; return o };
/* the special moves: m turns and moves the whole body, hr / hl hands (body space), f feet, dn how far the hips drop, lean / tw / hd bends, lift height, gnd rests on the ground, wp the lost weapon */
function special(c, P) {
  const d = c.d, sy = d.sy, sx = d.sx, C = 44, X = { m: I, k: 1, lean: 0, tw: 0, hd: [0, 0, 0], dn: 0, sq: 0, lift: 0 }, about = (r, x = 0) => mm(T(x, C, 0), r, T(0, -C, 0)), wd = d.wide, ak = d.ak;
  const star = (k = 1, j = 0) => { X.hr = [-sx - 13 * k, sy + 10 * k + j, 3]; X.hl = [sx + 13 * k, sy + 10 * k - j, 3]; X.f = [[-wd - 7 * k, ak + 5 * k + j, 2], [wd + 7 * k, ak + 5 * k - j, 4]] };
  if (P.sp) {
    const { v, h, k } = P.sp, t = P.t, near = 0; X.hide = 1;
    if (k == null) { /* in the air */
      if (v == 'super') { const q = smo(1 - seg(h, 40, 200)); X.m = about(mm(RZ(mix(-2.5, -6.28, q)), RY(mix(.5, 0, q)))); X.hr = lerp3([-sx * .5, sy + 26, 8], [-sx - 10, sy + 2, 8], q); X.hl = lerp3([sx + 4, sy - 22, -10], [sx + 14, sy + 10, -8], q); X.lift = 46 * (1 - q); X.f = [[-wd * .6, ak + mix(2, 9, q), -6], [wd * .6, ak + mix(5, 3, q), 6]]; X.lean = mix(-.1, .3, q); X.sq = -.07 * (1 - q) }
      else if (v == 'cannon') { const q = smo(1 - seg(h, 20, 120)); X.m = about(RZ(q > 0 ? -TAU * (1 - q) * .8 : -t * 15)); X.lift = 24 * (1 - q); X.lean = .7 * (1 - q); X.hr = lerp3([-6, sy - 14, 22], [-sx - 12, sy + 16, 4], q); X.hl = lerp3([6, sy - 14, 22], [sx + 12, sy + 16, 4], q); X.f = [lerp3([-wd * .7, d.hip * .75, 14], [-wd - 3, ak + 3, 0], q), lerp3([wd * .7, d.hip * .75, 14], [wd + 3, ak + 3, 0], q)] }
      else if (v == 'cat') { const q = smo(1 - seg(h, 60, 230)); X.m = about(mm(RZ(mix(3.0 + Math.sin(t * 6) * .25, 0, q)), RY(mix(2.6, 0, q)))); X.lift = 40 * (1 - q); star(1, Math.sin(t * 22) * 6 * (1 - q)); X.f = X.f.map(f => [f[0], f[1] + 4, f[2]]); X.hd = [-.2, 0, 0] }
      else if (v == 'flap') { const f = Math.sin(t * 34); X.m = about(RZ(Math.sin(t * 5) * .16)); X.hr = [-sx - 16, sy + 6 + f * 17, 0]; X.hl = [sx + 16, sy + 6 + f * 17, 0]; X.f = [[-wd, ak + 6 + Math.sin(t * 20) * 4, Math.sin(t * 20) * 8], [wd, ak + 6 - Math.sin(t * 20) * 4, -Math.sin(t * 20) * 8]]; X.lift = f * 2; X.hd = [-.15, 0, 0] }
      else if (v == 'paper') { const s = Math.sin(t * 4.4); X.m = about(mm(RZ(s * .55), RY(Math.sin(t * 2.6) * .8)), s * 10); X.lift = Math.abs(s) * 8; X.hr = [-sx - 12, sy + 16 + s * 6, 6]; X.hl = [sx + 12, sy + 16 - s * 6, 6]; X.f = [[-wd - 2, ak + 3, -s * 8], [wd + 2, ak + 3, s * 8]] }
      else if (v == 'chute') { const s = Math.sin(t * 3.1); X.m = mm(T(0, 130, 0), RZ(s * .16), T(0, -130, 0)); X.hr = [-sx - 9, sy + d.ua + d.fa, 6]; X.hl = [sx + 9, sy + d.ua + d.fa, 6]; X.f = [[-wd, ak + 3 + s * 2, -2 + s * 5], [wd, ak + 4 - s * 2, 3 - s * 5]]; X.hd = [.2, 0, 0] }
      else if (v == 'ice') { X.m = about(RZ(Math.sin(t * 2) * .07)); star(.5); X.still = 1 } }
    else { /* touching down: k 0..1 */
      const q = back(seg(k, .42, 1)), z = 1 - q;
      if (v == 'super') { X.k = clamp(z * 1.6, 0, 1); X.dn = d.hip * .5 * z; X.lean = .62 * z; X.hr = [-9, sy - d.ua - d.fa + 2, 15]; X.hl = [sx + 16, sy + 12, -14]; X.f = [[-wd - 5, ak, -9], [wd + 4, ak, 13]]; X.hd = [.1 - .5 * seg(k, .25, .5) * z, 0, 0]; X.sq = .16 * (1 - seg(k, 0, .3)); X.hide = k < .6 }
      else if (v == 'ice') { X.k = k < .5 ? 1 : 1 - seg(k, .5, .75); star(.5); X.still = k < .5 ? 1 : 0; X.hide = k < .7; X.m = k > .5 ? about(RY(Math.sin(k * 90) * .28 * (1 - seg(k, .5, 1)))) : I; X.sq = k < .5 ? 0 : -.05 * (1 - k) }
      else { X.k = clamp(z * 1.4, 0, 1); X.dn = d.hip * .42 * z * seg(k, 0, .1); X.lean = .3 * z; X.hr = [-sx - 14, sy - 6 + 14 * z, 6]; X.hl = [sx + 14, sy - 6 + 14 * z, 6]; X.f = [[-wd - 4, ak, -3], [wd + 4, ak, 5]]; X.sq = .2 * Math.sin(seg(k, 0, .5) * Math.PI); X.hide = k < .55; if (c.kind == 'rabbits') X.lift = hop(Math.max(0, k - .42), 16, .5, 0) } }
    return X }
  if (P.up2) { /* climbing out of the ground */ const u = P.up2, s = Math.sin(P.t * 9); X.hr = [-sx - 4, sy + 24 + s * 5 * (1 - u), 12]; X.hl = [sx + 4, sy + 24 - s * 5 * (1 - u), 12]; X.k = 1 - smo(seg(u, .82, 1)); X.hd = [-.3 * (1 - u), s * .15, 0]; X.lean = .12 * s * (1 - u); X.hide = 1; return X }
  const { v, t: u, s: f } = P.ko, land = (T0, fl) => { const j = seg(u, T0, T0 + .16), kick = Math.sin(j * Math.PI) * 13 + (u > 1.25 && u < 1.75 && v == 0 ? Math.max(0, Math.sin(u * 34)) * 3 : 0); X.hr = [-sx - 12, sy + 8 - fl * 4, 7 + kick]; X.hl = [sx + 11, sy + 14, 5 + kick * .8]; X.f = [[-wd - 5, ak + 1, 5 + kick], [wd + 6, ak + 3, 2 + kick * .8]] };
  /* the weapon goes its own way: flies up, turns over, comes to rest beside the body */
  const lose = (x1, H, D, z1 = 16) => { X.wp = [x1, H, D, z1] };
  X.gnd = 1; X.dead = 1;
  if (v == 0) { /* knocked off the feet: a somersault, a slam, two bounces */ const q = seg(u, 0, .52), a = -f * (TAU + Math.PI / 2) * (q * .85 + .15 * smo(q)); X.m = mm(T(0, C, 0), RZ(a), RY(mix(0, f < 0 ? (c.kind == 'ducks' ? .85 : .5) : -.1, q)), T(0, -C, 0)); X.lift = u < .52 ? 74 * Math.sin(q * Math.PI) : hop(u - .52, 15, .24, 1); u < .52 ? star(1, Math.sin(u * 40) * 4) : land(.52, 1); X.sq = u < .52 ? 0 : -.12 * Math.sin(seg(u, .52, .68) * Math.PI); X.hd = [0, 0, u > .52 ? .25 : 0]; lose(-f * 62, 96, .8) }
  else if (v == 1) { /* spins on the spot, knees give in, face down */ const q = eo3(u / .72), kn = back(seg(u, .5, .78)), g = ei2(seg(u, 1, 1.24)); X.m = mm(T(0, 6, 0), RZ(-(Math.PI / 2) * g + .1 * Math.sin(seg(u, .78, 1) * Math.PI)), RY(TAU * 2 * q), T(0, -6, 0)); X.x = -26 * g; X.dn = d.hip * .5 * kn * (1 - g); X.lean = .22 * kn * (1 - g) + Math.sin(u * 13) * .12 * (1 - g); const e = 1 - seg(u, .3, .75); X.hr = lerp3([-sx - 5, sy - d.ua - d.fa + 4, 3], [-sx - 15, sy + 8, 3], e); X.hl = lerp3([sx + 5, sy - d.ua - d.fa + 4, 3], [sx + 15, sy + 8, 3], e); X.f = [[-wd - 3, ak, -8 * kn], [wd + 3, ak, 4 * kn]]; X.hd = [.3 * kn * (1 - g), 0, Math.sin(u * 12) * .3 * (1 - g)]; X.lift = u > 1.24 ? hop(u - 1.24, 7, .18, 1) : 0; if (g > .5) { X.hr = [-sx - 12, sy + 12, 4]; X.hl = [sx + 12, sy + 4, 4]; X.f = [[-wd - 3, ak, -4], [wd + 3, ak + 2, -3]] } lose(52, 84, .8, 10) }
  else if (v == 2) { /* sent flying: head over heels */ X.gnd = 0; X.lift = 40; X.m = mm(T(0, C, 0), RZ(-f * u * 13), RX(u * 7), T(0, -C, 0)); star(1.1, Math.sin(u * 30) * 5); lose(-f * 40, 60, .7) }
  else if (v == 'timber') { /* stiff as a plank */ const q = ei2(seg(u, .42, .98)), wb = Math.sin(seg(u, 0, .42) * TAU) * .07; X.m = mm(T(-f * -2, 0, 0), RZ(-f * (Math.PI / 2) * q + f * wb), T(f * 2, 0, 0)); X.x = -f * 52 * q; X.hr = [-sx - 2, sy - d.ua - d.fa + 3, 1]; X.hl = [sx + 2, sy - d.ua - d.fa + 3, 1]; X.f = [[-wd, ak, 0], [wd, ak, 0]]; X.lift = u > .98 ? hop(u - .98, 11, .2, 2) : 0; X.sq = u > .98 ? -.1 * Math.sin(seg(u, .98, 1.12) * Math.PI) : 0; if (u > 1) land(.98, .4); lose(f * 44, 40, .55, 22) }
  else if (v == 'soul') { /* drops like a rag; the ghost is drawn apart */ const g = ei2(seg(u, .06, .4)); X.m = mm(T(0, 6, 0), RZ(-f * (Math.PI / 2) * g), RY(f < 0 ? (c.kind == 'ducks' ? .85 : .4) * g : 0), T(0, -6, 0)); X.x = -f * 30 * g; X.dn = d.hip * .3 * Math.sin(g * Math.PI); land(.4, 1); X.lift = u > .4 ? hop(u - .4, 9, .2, 1) : 0; lose(f * 50, 50, .6) }
  else if (v == 'pop') { /* a paper bag blown up until it bursts */ const q = seg(u, 0, .6), z = u > .6 ? 1 : 0; if (!z) { const g = 1 + .42 * ei2(q); X.m = mm(T(0, 24 * ei2(q), 0), RZ(Math.sin(u * 60) * .07 * q), S(g, g * 1.02, g)); star(.8, Math.sin(u * 44) * 3); X.gnd = 0 } else { const y = u - .6, fl = Math.max(0, 1 - y / .7); X.m = mm(RZ(Math.sin(y * 9) * .3 * fl), S(1.24, .15, 1.24)); X.lift = 44 * fl * fl + Math.abs(Math.sin(y * 9)) * 7 * fl; star(.8) } X.hide = z; if (!z) X.k = seg(u, 0, .12) }
  else if (v == 'ice') { /* frozen solid, then it shatters */ X.still = 1; X.gnd = 0; X.k = seg(u, 0, .1); star(.45); X.m = u > 1.05 ? T(Math.sin(u * 95) * 1.5, 0, 0) : I }
  else if (v == 'bones') { X.bones = u; X.hide = 0; X.gnd = 0; X.k = seg(u, 0, .12); star(.5, Math.sin(u * 60) * 3) }
  if (c.kind == 'rabbits' && X.gnd && v != 1) X.x = (X.x || 0) - f * 16 * seg(u, .2, .5); X.flat = v == 0 && u > .52 || v == 1 && u > 1.2 || v == 'timber' && u > .98 || v == 'soul' && u > .4; return X }

function ik2(r, t, A, C, p, s) { A *= s; C *= s; let v = sub(t, r), D = len(v); const u = nrm(v), l = clamp(D, Math.abs(A - C) + 1, (A + C) * .995), ca = clamp((A * A + l * l - C * C) / (2 * A * l), -1, 1), q = nrm(add(p, u, -dot(p, u))), e = add(add(r, u, ca * A), q, Math.sqrt(1 - ca * ca) * A), h = add(r, u, l), X = nrm(crs(q, u)); const F = (o, a, b) => { const y = nrm(sub(a, b)), z = crs(X, y); return [...X, 0, ...y, 0, ...z, 0, ...o, 1] }; return [F(r, r, e), F(e, e, h), h].map((m, i) => i < 2 ? mul(m, S(s)) : m) }

function pose(c, P, yaw = .72) {
  const d = c.d, X = P.ko || P.sp || P.up2 ? special(c, P) : null, k1 = X ? X.k : 0, k0 = 1 - k1, live = X && X.still ? 0 : 1, G0 = GAIT[c.kind];
  const a = P.a || 0, w = (P.w || 0) * k0, h = (P.h || 0) * (X && X.dead ? 0 : 1), D = (P.d || 0) * k0, dm = P.dm || 0, sd = P.sd || 0, t = live ? P.t : 0, ph = P.ph || 0, dz = P.dk != null ? P.dk * 10 : t * 8, br = Math.sin(t * 2.4 + sd) * live, sy = d.sy, B = [], sw = (P.sw || 0), sq = (P.sq || 0) + (X ? X.sq : 0), win = (P.win || 0) * k0 * (a ? 0 : 1), up = P.up || 0;
  /* wind up, strike, overshoot, settle */
  const K = (z, u, s, f) => kf(a, [[0, z], [.36, u], [.48, s], [.57, f + (f - z) * .12], [.7, f], [1, z]]);
  const s1 = Math.sin(ph), c1 = Math.cos(ph), jump = G0[2], hp = jump ? Math.max(0, Math.sin(ph * 2)) * w : 0, step1 = Math.abs(c1), look = Math.sin(t * .7 + sd * 3) * Math.sin(t * .43 + sd) * .3 * live * (1 - w) * (a ? 0 : 1);
  const dJ = D * (dm == 0 ? Math.abs(Math.sin(dz)) * 7 - 1 : dm == 1 ? Math.abs(Math.sin(dz)) * 2 - 1.5 : Math.abs(Math.sin(dz)) * 4), dS = D * (dm == 1 ? Math.sin(dz) : 0), dR = D * (dm == 0 ? Math.sin(dz) * .1 : dm == 1 ? -Math.sin(dz) * .12 : 0), spin = dm == 2 && D ? TAU * (P.dk || t) / 1.05 * 1 : 0;
  const lean = (d.lean || 0) * k0 + (X ? X.lean : 0) + K(.03, -.26, .42, .3) - h * .46 + w * .1 + (dm == 0 ? Math.sin(dz) * .1 * D : 0) - win * .12 - up * .2 + sw * .12, tw = (X ? X.tw : 0) + K(.06, -.62, .62, .5) * k0 + h * .3 + s1 * w * .2 + dS * .35 - win * .25;
  const sq1 = sq + (a ? kf(a, [[0, 0], [.3, .07], [.42, -.09], [.5, .05], [.7, 0], [1, 0]]) : 0) + w * (.5 - step1) * .035 - hp * .05 + h * .05;
  const k = d.ky * 1.07, kx = d.kx * 1.07, base = mm(RY(yaw + (D && dm == 2 ? spin * 1 : 0) + (D ? -yaw * .55 * D : 0)), S(kx * (1 + sq1 * .55), k * (1 - sq1), kx * (1 + sq1 * .55))), Xm = X && X.m != I ? (k1 >= 1 ? X.m : X.m) : null, root = Xm ? mm(Xm, base) : base, R3 = Xm ? rot(Xm) : I;
  const bob = br * .6 - 1.4 + K(0, -2.4, -3, -2) + dJ + win * Math.abs(Math.sin(t * 9)) * 6 - w * G0[1] * (1.5 - step1 * 2.6) + hp * 9 - (X ? X.dn : 0) - up * 1.5;
  B[PEL] = mm(root, T(dS * 5 + s1 * w * G0[0] * 14, d.hip + bob, K(0, -4, 8, 6) - h * 5), RY(tw * .4), RX(lean * .35), RZ(dR + s1 * w * G0[0] * 1.2)); B[TOR] = mm(B[PEL], RY(tw * .6), RX(lean * .65), RZ(-s1 * w * G0[0] * .8 - dR * .6));
  const nod = X ? X.hd : [0, 0, 0]; B[HED] = d.one ? B[TOR] : mm(B[TOR], T(...d.head), S(...[].concat(d.hs)), RY(-tw * .75 - .16 + look + nod[1]), RX(-lean * .75 + br * .025 - h * .34 + Math.sin(ph * 2 + .6) * w * .05 - sw * .1 + nod[0] - win * .2 - up * .3), RZ(D * Math.sin(dz + .6) * .18 - s1 * w * G0[0] * .5 + nod[2]));
  const ko = X && X.dead, bl = ko || (P.eat > .9 && P.chew) || (live && (t + sd * 1.7) % 3.9 < .13) || h > .4 ? .12 : win > .3 ? .55 : 1; B[EYE] = mm(B[HED], T(...d.eye), S(1, bl, 1)); const op = clamp(K(0, .6, 1, .7) + h * .9 + D * (.4 + Math.sin(dz) * .4) + win * .9 + up + (ko ? .8 : 0) + (P.sp && P.sp.k == null ? .8 : 0) + (P.eat ? (P.chew ? .3 + .3 * Math.sin(t * 28) : P.eat) : 0), 0, 1), jy = { bears: 1.4, cats: 6.6, ducks: 10.6, skeletons: 3, rabbits: 4.4, polars: 3 }[c.kind] || 0; B[JAW] = mm(B[HED], T(0, jy, 0), RX(op * .34));
  /* ears and tails trail behind the body */
  const vy = P.vy || 0, wb = (Math.sin(t * 5.2 + sd) * .03 * (1 + w * 2)) * live + K(0, .22, -.42, -.15) + h * .35 + sw * .5 - vy * .5 + Math.sin(ph * 2 + 1) * w * .07 + hp * .12; for (const [b, s] of [[EL, 1], [ER, -1]]) B[b] = mm(B[HED], T(0, 20, 0), RX(-wb), RZ(s * (wb * .3 + (b == EL && live ? Math.max(0, Math.sin(t * 1.1 + sd) - .97) * 6 * Math.sin(t * 40) : 0))), T(0, -20, 0)); B[CRN] = mm(B[HED], P.champ ? mm(T(0, vy * 6 + Math.abs(sw) * 2, 0), RZ(sw * .1)) : S(.0001));
  /* hands reach for points; the weapon has its own angle */
  const W = v => at(B[TOR], v), h0 = d.h0, ws = d.ws || -1; let hr = d.claw ? kf(a, [[0, h0], [.36, [-28, sy + 30, 0]], [.42, [-22, sy + 26, 22]], [.48, [-4, sy - 6, 38]], [.57, [6, sy - 20, 30]], [.7, [5, sy - 18, 29]], [1, h0]]) : d.stab ? kf(a, [[0, h0], [.36, [-21, sy - 5, -8]], [.48, [-2, sy - 2, 31]], [.6, [-3, sy - 4, 28]], [.7, [-3, sy - 4, 27]], [1, h0]]) : kf(a, [[0, h0], [.36, [-21, sy + 17, -7]], [.42, [-13, sy + 18, 14]], [.48, [-3, sy - 6, 30]], [.57, [2, sy - 14, 25]], [.7, [0, sy - 12, 25]], [1, h0]]);
  let an = d.stab ? K(d.ang, 40, -6, 0) : kf(a, [[0, d.ang], [.36, d.ang < 0 ? 132 : 162], [.42, 108], [.48, -18], [.57, -46], [.7, -38], [1, d.ang]]), wy = kf(a, [[0, d.two ? .75 : .5], [.36, .1], [.48, .25], [.57, .5], [1, d.two ? .75 : .5]]);
  hr = add(hr, [-h * 9, h * 13 + br * .5, -h * 7]); const cy1 = -c1 * w * 4; hr = add(hr, [0, Math.abs(s1) * w * 1.5, cy1]);
  if (win) { hr = lerp3(hr, [-d.sx - 9, sy + 25 + Math.sin(t * 9) * 3, 5], win); an = mix(an, d.claw ? an : 84, win) }
  if (up) { hr = lerp3(hr, [-d.sx - 7, sy + 30, 6], up); an = mix(an, 88, up) }
  let hl = add(d.lh || [12, sy - 12, 14], [h * 11 + (a ? K(0, 3, 7, 5) : 0), h * 12 + br * .6, K(0, 9, -17, -14) + c1 * w * 7 * (jump ? .3 : 1)]);
  if (D) { const e = d.sx, q = Math.sin(dz), ar = dm == 1 ? [[-e * .2 + q * (e + 13), sy - 17, q > 0 ? 15 : -7], [e * .2 + q * (e + 13), sy - 17, q > 0 ? -7 : 15]] : dm == 2 ? [[-e - 15, sy + 9 + q * 3, 3], [e + 15, sy + 9 - q * 3, 3]] : [[-e - 13 - q * 3, sy + 20 + Math.cos(dz) * 7, -1], [e + 13 - q * 3, sy + 20 + Math.cos(dz + 2) * 7, 3]]; hr = lerp3(hr, ar[ws < 0 ? 0 : 1], D); if (ws > 0) hr = [-hr[0], hr[1], hr[2]]; hl = lerp3(hl, ar[ws < 0 ? 1 : 0], D); if (ws > 0) hl = [-hl[0], hl[1], hl[2]] }
  if (P.gear) { const q = P.gear, e = Math.sin(t * 24) * 5; hr = lerp3(hr, [-9, sy - 6 + e, 24], q); hl = lerp3(hl, [9, sy - 6 - e, 24], q) }
  if (w && d.ang < 0) an = d.ang + Math.sin(ph) * 16 * w;
  const J = (s, p, pole) => { const j = [s * d.sx, sy, d.sz || 0], q = ik2(W(j), p, d.ua, d.fa, sub(W(add(j, pole)), W(j)), k), b = s < 0 ? 3 : 6, lo = mm(q[1], T(0, d.ua, 0)); B[b] = q[0]; B[b + 1] = lo; B[b + 2] = lo; return q[2] };
  hr = [-ws * hr[0], hr[1], hr[2]]; if (ws > 0) hl = [-hl[0], hl[1], hl[2]].map((v, i) => i ? v : d.lh ? d.lh[0] + (D || P.gear ? v - d.lh[0] : 0) : v);
  if (X && X.hr) { const R = ws < 0 ? [X.hr, X.hl] : [X.hl, X.hr]; hr = lerp3(hr, R[0], k1); hl = lerp3(hl, R[1], k1) }
  let pr = W(hr), pl = W(hl); if (P.eat) { const mo = at(B[JAW], [ws * 3, 0, 20]); if (ws < 0) pr = lerp3(pr, mo, P.eat); else pl = lerp3(pl, at(B[JAW], [-3, 0, 20]), P.eat) }
  const p = J(ws, pr, d.wing ? [.5 * ws, -.4, -.8] : d.pole ? [d.pole[0] * ws, d.pole[1], d.pole[2]] : [.75 * ws, -.55, -.5]); B.hand = P.eat && ws > 0 ? null : p;
  const hide = d.claw || P.nw || P.eat > .02 || X && X.hide && k1 > .3; B[WPN] = X && X.wp ? null : mm(T(...p), R3, RY(yaw * (1 - D * .5) + spin + tw * .6 + wy), RX(-an * Math.PI / 180), S(k * (hide ? .0001 : P.wk == null ? 1 : P.wk)));
  if (d.two && !D && !P.gear && !P.eat && !P.nw && h < .3 && !win && k1 < .05) pl = lerp3(at(B[WPN], [0, 0, d.two]), pl, up); const pl2 = J(-ws, pl, d.wing ? [-.5 * ws, -.4, -.8] : [-.75 * ws, -.55, -.4]); if (!B.hand) B.hand = pl2;
  /* tail or cape: three links, each later than the one before */
  if (c.kind == 'cats') { const q = Math.sin(t * 2 + sd) * .16 * live, l = Math.sin(t * 2 + sd - .9) * .2 * live; let m = mm(B[PEL], T(0, -5, -11), RX(1.75 + q * .3 + w * .1 + sw * .5 - (D ? .3 : 0)), RZ(q + s1 * w * .12 + dS * .4)); B[18] = m; m = mm(m, T(0, -22, 0), RX(1.25 + q + sw * .7), RZ(l), T(0, 22, 0)); B[19] = m; B[20] = mm(m, T(0, -46, 0), RX(-1.1 + l * 1.5 + K(0, -.5, .8, .4) - sw * .8), RZ(l * 1.4 + s1 * w * .2), T(0, 46, 0)) }
  else { const q = Math.sin(t * 2 + sd) * .04 * live + w * (.2 + Math.sin(ph * 2) * .05) + K(0, -.12, .6, .35) + D * .22 + sw * .5 + (P.sp && P.sp.k == null ? .9 : 0) + win * .2; let m = mm(B[TOR], T(0, sy + 1, -4), RX(.05 - (ko ? 0 : lean) + q)); B[18] = m; m = mm(m, T(0, -18, 0), RX(q * .7 + sw * .3), RZ(Math.sin(t * 2.6 + sd) * .05 * live + s1 * w * .05), T(0, 18, 0)); B[19] = m; B[20] = mm(m, T(0, -36, 0), RX(q * .7 + Math.sin(t * 3 + sd) * .05 * live + sw * .4), T(0, 36, 0)) }
  for (const s of [0, 1]) { const x = s ? 1 : -1, f = jump ? ph * 2 + (s ? .35 : 0) : ph + (s ? 0 : Math.PI), u = Math.max(0, jump ? Math.sin(f) : -Math.sin(f)) * w, st = jump ? -Math.cos(f) * 7 : Math.cos(f) * 11, dl = D * (dm == 1 ? 0 : Math.max(0, Math.sin(dz + (s ? 0 : Math.PI))) * 7);
    let F = [x * (d.wide + D * 2), d.ak + u * (jump ? 11 : 8) + dl + win * Math.abs(Math.sin(t * 9)) * 5, (s ? 3 : -4) * (1 - w) + st * w + (s ? K(0, -3, 13, 11) : K(0, -2, -5, -4)) - h * (s ? -5 : 3)]; if (X && X.f) F = lerp3(F, X.f[s], k1);
    const ft = at(root, F), q = ik2(at(B[PEL], [x * d.hx, -1, 0]), ft, d.th, d.sh, sub(at(root, [x * .3, 0, 1]), at(root, [0, 0, 0])), k), b = s ? 12 : 9, toe = u * .75 - w * Math.max(0, Math.cos(f)) * .28 * (jump ? 0 : 1) + (P.sp && P.sp.k == null ? .7 : 0) * k1; B[b] = q[0]; B[b + 1] = mm(q[1], T(0, d.th, 0)); B[b + 2] = mm(T(...q[2]), R3, RY(yaw * (1 - D * .55) + spin + x * .2 * (1 - w)), RX(toe), S(k * 1.04, k, k * 1.04)) }
  if (X) finishX(c, X, B, P, yaw, k); return B;
}
/* the end of a special move: put the body on the ground, let the weapon fly, take a skeleton apart */
function low(c, B, wpn, flat) { let y = 1e9; for (const [b, p] of c.ext) if ((b == WPN) == !!wpn && b < 24) { const m = B[b]; if (!m || b >= CH && b < WPN || b == CRN || b == EL || b == ER || !wpn && (c.d.wing || flat) && b > 2 && b < 9 || flat && b == TOR && c.kind == 'soldiers') continue;   /* a lying body rests on itself, not on a hand or its antenna */  y = Math.min(y, m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) } return y }
function finishX(c, X, B, P, yaw, k) {
  if (!B[WPN]) { const [x1, H, D, z1] = X.wp, u = P.ko.t, q = Math.min(1, u / D), h0 = at(B[TOR], [0, c.d.sy - 14, 20]), sp = Math.sign(x1) || 1; const lay = mm(RY(1.9 + (x1 > 0 ? 0 : 2.6)), RZ(.35)); const p0 = P.ko.h0 || [h0[0], 58, 12]; B[WPN] = mm(T(mix(p0[0], x1 * .82, q), 0, mix(p0[2], z1, q)), q < 1 ? RZ(-sp * (1 - q) * 11) : I, lay, S(c.d.claw || c.d.wpnKeep ? .0001 : k)); if (!c.d.claw) B[WPN][13] = -low(c, B, 1) + (q < 1 ? mix(p0[1], 0, q) + H * 4 * q * (1 - q) * .55 : hop(u - D, 9, .2, 1)) }
  let dy = X.lift; if (X.gnd) { let y = low(c, B); if (X.flat) { const u = P.ko.t, v = P.ko.v; y = mix(y, low(c, B, 0, 1), smo(seg(u, v == 1 ? 1.2 : v == 0 ? .52 : v == 'soul' ? .4 : .98, v == 1 ? 1.32 : v == 0 ? .64 : v == 'soul' ? .5 : 1.08))) } dy = Math.max(X.lift - y, X.lift > 1 ? -1e9 : -y); if (P.ko && P.ko.v == 1 && P.ko.t < 1) dy = Math.max(0, -y) } const dx = X.x || 0;
  if (dy || dx) for (let i = 0; i < 24; i++) if (i != WPN || !X.wp) { B[i] = B[i].slice(); B[i][13] += dy; B[i][12] += dx }
  if (X.flat && c.kind == 'cats') { const f = P.ko.v == 1 ? 1 : P.ko.s, m0 = at(B[PEL], [0, -5, -8]); let m = mm(T(m0[0], 5, m0[2] - 6), RZ(-f * 1.45), S(k)); B[18] = m; m = mm(m, T(0, -22, 0), RZ(-f * .12), T(0, 22, 0)); B[19] = m; B[20] = mm(m, T(0, -46, 0), RZ(f * .5), T(0, 46, 0)) }
  if (X.bones != null) { const u = X.bones, sd = P.sd || 0; let n = 0; for (const [ids, piv, x1, r, ry, dl, H] of [[[9, 10, 11], 10, -30, 5, 1.45, .1, 16], [[12, 13, 14], 13, 26, 5, -1.5, .05, 14], [[0, 1, 18, 19, 20], 1, -4, 15, .55, .14, 8], [[3, 4, 5], 4, -46, 5, 1.8, .02, 34], [[6, 7, 8], 7, 44, 5, -1.7, .06, 38], [[2, 15, 16, 17, 22, 23], 2, 8, 24, -.22, .2, 46], [[21], 21, 58, 7, 1.3, 0, 40]]) { const t = Math.max(0, u - dl), m = B[piv], c0 = n == 5 ? at(m, [0, 17, 0]) : [m[12], m[13], m[14]], D = .5 + H * .004, q = Math.min(1, t / D), y = mix(c0[1], r, q) + H * 4 * q * (1 - q) + (q == 1 ? hop(t - D, n == 5 ? 17 : 6, .26, 2) : 0), a = ry * smo(q) + (q < 1 ? Math.sin(q * Math.PI) * (n % 2 ? 2 : -2) : 0) + (n == 5 && q == 1 ? Math.exp(-(t - D) * 4) * Math.sin((t - D) * 16) * .3 : 0), M = mm(T(mix(c0[0], x1 * (n == 2 || n == 5 ? 1 : .8 + rnd1(sd + n) * .35), q), y, c0[2] + q * (n == 5 ? 14 : 4)), RZ(a), T(-c0[0], -c0[1], -c0[2])); for (const i of ids) B[i] = mm(M, B[i]); if (q == 1) { let lo = 1e9; for (const [b, p] of c.ext) if (ids.includes(b) && b != 18 && b != 19 && b != 20) { const m = B[b]; lo = Math.min(lo, m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) } const up = hop(t - D, n == 5 ? 17 : 6, .26, 2) + (n == 5 ? 13 : n == 2 ? 2 : 0), e = smo(seg(t, D, D + .12)); for (const i of ids) { B[i] = B[i].slice(); B[i][13] += (up - lo) * e } } n++ } }
}
/* the arc of the swing, taken from where the weapon really was a moment ago */
const TIP = { soldiers: [4, 27], bears: [0, 0], cats: [10, 44], ducks: [28, 50], skeletons: [24, 44], bags: [14, 52], rabbits: [8, 46], polars: [8, 34] };
function trail(g, c, P, yaw, col) {
  if (!(P.a > .37 && P.a < .66)) return; const pr = project(), L = [], n = 20, claw = c.d.claw, [z0, z1] = TIP[c.kind]; for (let i = 0; i < n; i++) { const a = P.a - i * .0062; if (a < .372) break; const B = pose(c, { ...P, a, h: 0 }, yaw); L.push(claw ? [-6, 0, 6].map(z => pr(at(B[5], [z * .7, -c.d.fa - 17, z]))) : [pr(at(B[WPN], [0, 0, z0])), pr(at(B[WPN], [0, 0, z1]))]) } if (L.length < 3) return;
  const fade = 1 - seg(P.a, .5, .66), m = (p, r, f) => [p[0] + (r[0] - p[0]) * f, p[1] + (r[1] - p[1]) * f], N = L.length - 1; g.save();
  /* one smooth crescent: thick at the weapon, a point at its tail */
  const moon = (A, Z, cl, o) => { const H = L.map(A), T = L.map(Z), G = g.createLinearGradient(...T[0], ...T[N]); G.addColorStop(0, cl); G.addColorStop(1, cl + '00'); g.globalAlpha = o * fade; g.fillStyle = G; g.beginPath(); g.moveTo(...T[0]); for (let i = 1; i < N; i++) g.quadraticCurveTo(...T[i], ...m(T[i], T[i + 1], .5)); g.lineTo(...T[N]); for (let i = N; i > 0; i--) g.quadraticCurveTo(...H[i], ...m(H[i], H[i - 1], .5)); g.lineTo(...H[0]); g.fill() };
  if (claw) for (const j of [0, 1, 2]) { const w = (l, i, s) => { const p = l[j], q = 1 - i / N; return [p[0] + s * 2.4 * q, p[1] + s * 1.6 * q] }; moon((l, i) => w(l, i, -1.5), (l, i) => w(l, i, 1.5), col, .9); moon((l, i) => w(l, i, -.6), (l, i) => w(l, i, .6), '#ffffff', 1) }
  else { moon((l, i) => m(l[0], l[1], i / N), l => l[1], col, .55); moon((l, i) => m(l[0], l[1], .72 + .28 * i / N), l => l[1], '#ffffff', .85) }
  g.restore() }

/* ---- 6. what the overlay asks for ---- */
const tops = {}, api = {
  lost: null,
  /* one fighter onto a small 2D picture whose origin is its feet; k = pixels per unit. Gives back where its hand is */
  shot(g, kind, P, k) { const c = chr(kind, P.look, 1), y = P.yaw == null ? .72 : P.yaw, B = pose(c, P, y), more = P.arm > 0 ? [Object.assign({}, armor(kind), { B: armorB(B, P.arm) })] : [], r = render(c.geo, { B, pal: c.pal, acc: P.col, more, dmg: P.dmg, flash: P.flash, dis: P.dis > 0 ? Math.min(1, P.dis) : 0, tint: P.tint, glow: P.glow, seed: (P.sd || 0) * 3 }, Math.max(VIEW * k * 1.5, 380));
    g.imageSmoothingQuality = 'high'; stamp(g, r); if (!P.ko && !P.dis && !P.tint) halo(g, c, B); trail(g, c, P, y, P.col); return B.hand ? project()(B.hand) : null },
  /* how tall it stands */
  top(kind, look) { const id = kind + look; if (tops[id] == null) { const c = chr(kind, look, 1), B = pose(c, { t: 0 }); let y = 0; for (const [b, p] of c.ext) if (b != WPN && b < CH + 5 && !(b >= CH && b < WPN)) { const m = B[b]; y = Math.max(y, m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) } tops[id] = y } return tops[id] },
  /* builds one more look ahead of time; false when all are there. Other characters' models are let go */
  warm(kind) { for (const [id, c] of chs) if (!id.startsWith(kind) && id != 'arm/' + kind) { for (const v of [c.geo.tri, c.geo.ink, c.geo.wire]) if (v) { gl.deleteVertexArray(v.del[0]); v.del.slice(1).forEach(b => gl.deleteBuffer(b)) } chs.delete(id) }
    if (!chs.has('arm/' + kind)) { armor(kind); return true } for (let i = 0; i < LOOK[kind].length; i++) if (!chs.has(kind + i + '/1')) { chr(kind, i, 1); return true } return false },
  free() { api.lost = null; const x = gl.getExtension('WEBGL_lose_context'); if (x) x.loseContext() } };
cv3.addEventListener('webglcontextlost', e => { e.preventDefault(); if (api.lost) api.lost() });
return api };
"""

VERSION = hashlib.sha1(ENGINE.encode("utf-8")).hexdigest()[:10]
GAME = (r"""
/* ---- 1.22.4: Arena > Style > 3D. The models live in core/arena_3d.py (fetched only when this style is on); here a fighter of the game becomes a pose, and everything around it:
   how it comes in, how it goes down, dust, ice, cracks. The rules and their timing are the same as in the classic style. No graphics card, or it stops answering: the classic style draws, by itself ---- */
var N3=null,N3S=0,N3F=[],N3W=0,N3TRY=0;
var N3KO={soldiers:'timber',bears:'timber',cats:'soul',ducks:'soul',rabbits:'soul',skeletons:'bones',bags:'pop',polars:'ice'};
var N3SP={soldiers:['chute','super','chute'],bears:['cannon','super','cannon'],cats:['cat','super','cat'],ducks:['flap','cannon','flap'],skeletons:['super','super','super'],bags:['paper','super','cannon'],rabbits:['cannon','super','cat'],polars:['ice','cannon','ice']};
function is3(){return CFG.style=='3d'&&N3S==2&&NL}
function n3Go(){try{N3=window.NL3D(NLC.K);N3S=2;N3.lost=function(){N3S=0;N3=null;if(++N3TRY>2)N3S=-1;else{N3S=1;setTimeout(n3Go,2500)}};ents.forEach(function(e){e.nt=-9})}catch(x){N3S=-1;console.log('3D style off:',x&&x.message||x)}}
function n3Want(then){if(CFG.style!='3d'||N3S){if(then)then();return}N3S=1;var s=document.createElement('script');s.src=PFX+'/overlay/arena3d.js?v=/*V3*/';s.onload=function(){n3Go();if(then)then()};s.onerror=function(){N3S=0;s.remove();if(then)then();else setTimeout(function(){n3Want()},4000)};document.head.appendChild(s)}
function n3U(e){return NS*e.s*U}
function n3Sp(e){return N3SP[CFG.kind][(e.fv||0)%3]}
function n3Pose(e){
  var sT=e.swT||SWING,left=e.shield-T,P={t:T,sd:e.ph,ph:e.p,w:e.dead?0:e.wa||0,look:nlLook(e),col:hexOf(e.color),champ:e.king&&!e.dead?1:0,sw:e.sw||0,sq:e.sq||0,vy:e.vyy||0,yaw:.72,arm:0,
    dmg:GORE()?(e.blood>0?Math.min(.5,.14+.06*e.blood):0):BLD()&&e.wins>0?.16:0};
  if(e.tn>0)P.yaw=.72*Math.abs(Math.cos((1-e.tn/TURN)*Math.PI));   /* turning is a real turn, past the viewer */
  if(e.dead){P.ko={v:e.k3==null?0:e.k3,t:e.dt,s:e.fd===e.dir?1:-1};if(e.dv===3){P.ko=null;P.dis=1-e.a}else{P.dis=e.k3=='ice'?0:Math.max(0,(e.dt-2.35)/.75);P.glow=Math.max(0,1-e.dt*1.4);if(e.k3=='ice')P.tint=[.62,.86,1,.55*Math.min(1,e.dt/.25)];if(e.k3!='ice'&&e.k3!='pop'&&(BLD()||GORE()))P.dmg=Math.max(P.dmg,.3)}return P}
  if(e.swing>0)P.a=Math.min(.999,Math.max(.001,(sT-e.swing)/sT));
  if(e.hurt>0){P.h=Math.min(1,(HURT-e.hurt)/.07);P.hs=e.fd===e.dir?-1:1}
  if(e.flash>0)P.flash=.8;
  if(left>0){if(e.dress>0){var q=DRESS-e.dress;P.gear=Math.min(1,q/.2,e.dress/.2);P.arm=q<.5?0:EOB(Math.min(1,(q-.5)/.32))}else P.arm=left>2||Math.sin(T*18)>0?1:0}
  if(e.fall>0){P.w=0;P.sp={v:n3Sp(e),h:e.fall/n3U(e),k:null};if(P.sp.v=='ice')P.tint=[.62,.86,1,.4];return P}
  if(e.rz&&e.land>0){P.w=0;P.nw=1;P.up2=Math.max(.001,Math.min(1,(RISE-e.land-.35)/1.5));return P}
  if(e.land>0){P.w=0;P.sp={v:n3Sp(e),h:0,k:1-e.land/LAND};if(P.sp.v=='ice'&&P.sp.k<.5)P.tint=[.62,.86,1,.4];return P}
  if(e.dn>0){var dk=DANCE-e.dn;P.d=Math.min(1,dk/.22,e.dn/.22);P.dm=e.dm;P.dk=dk;P.w=0;P.nw=1}
  else if(e.et>=0){P.eat=e.et<.4?EO(e.et/.4):e.et<1?1:1-EO(Math.min(1,(e.et-1)/.5));P.chew=e.et>.72&&e.et<1.35;P.nw=1}
  else if(e.ult>0)P.up=Math.min(1,(1.5-e.ult)/.25,e.ult/.2);
  else if(e.wt>0&&T-e.wt<.95&&!(e.swing>0)&&!P.gear)P.win=Math.sin(Math.min(1,(T-e.wt)/.95)*Math.PI);
  if(e.wpn>0&&!P.nw)P.wk=Math.max(.001,EOB(1-e.wpn/.32));
  return P}
function n3Shot(e,k){
  var w=Math.ceil(NLW*k),h=Math.ceil(NLH*k),c=e.nc;
  if(!c||c.width<w||c.height<h){c=e.nc=document.createElement('canvas');c.width=Math.ceil(w*1.12);c.height=Math.ceil(h*1.12);e.ng=c.getContext('2d')}
  var g=e.ng,P=n3Pose(e);g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,c.width,c.height);g.setTransform(k,0,0,k,-NLX*k,-NLY*k);
  e.hp=N3.shot(g,CFG.kind,P,k);e.nk=k;e.nw=w;e.nh=h;e.nt=T;e.nkind=CFG.kind;e.n3=1;
  if(e.dead&&e.k3=='soul'&&e.dt>.4&&e.dt<2.6){var gk=k*.8,gc=e.gc;if(!gc){gc=e.gc=document.createElement('canvas');e.gg=gc.getContext('2d')}var gw=Math.ceil(NLW*gk),gh=Math.ceil(NLH*gk);if(gc.width!=gw||gc.height!=gh){gc.width=gw;gc.height=gh}   /* the ghost: the same fighter, pale, waving goodbye */
    e.gg.setTransform(1,0,0,1,0,0);e.gg.clearRect(0,0,gw,gh);e.gg.setTransform(gk,0,0,gk,-NLX*gk,-NLY*gk);N3.shot(e.gg,CFG.kind,{t:T,sd:e.ph,w:0,look:P.look,col:P.col,yaw:.3,d:1,dm:0,dk:T*.45,nw:1,tint:[.86,.95,1,.8]},gk)}}
/* who gets a fresh picture this frame: whoever is in the middle of something, 60 a second; the others 30 */
function n3Plan(list){N3W-=1;if(N3W<=0&&!N3.warm(CFG.kind))N3W=1e9;else if(N3W<=0)N3W=6;var wait=[],left=16;
  list.forEach(function(e){var k=NS*e.s*U*DPR,hot=e.swing>0||e.hurt>0||e.flash>0||e.land>0||e.fall>0||e.tn>0||e.dead&&e.dt<1.7||e.dn>0,ag=T-e.nt;
    if(!e.nc||!e.n3||e.nkind!=CFG.kind||hot&&ag>.014||Math.abs(e.nk/k-1)>.06){n3Shot(e,k);left--}else if(ag>.031&&!(e.dead&&e.dt<2.3&&e.dv!==3&&e.k3!='soul'))wait.push(e)});
  wait.sort(function(a,b){return a.nt-b.nt}).slice(0,Math.max(4,left)).forEach(function(e){n3Shot(e,NS*e.s*U*DPR)})}
function n3Img(e,c,k){ctx.drawImage(c,0,0,Math.ceil(NLW*k),Math.ceil(NLH*k),NLX,NLY,Math.ceil(NLW*k)/k,Math.ceil(NLH*k)/k)}
function n3Draw(e,u,ld){
  var z=e.s*u*NS,q,sp;ctx.scale(e.s*u*e.dir,e.s*u);
  if(!e.dead&&e.fall<=0&&!(e.rz&&e.land>0)&&e.bf){var dn=e.dn;e.dn=0;fun(e,0,0);e.dn=dn}
  ctx.scale(NS,NS);
  if(e.dead){if(e.dv===3)ctx.globalAlpha=1;
    if(e.dv===2&&e.k3==2){q=Math.max(.12,1-e.dt*.72);ctx.translate(0,e.ky/z);ctx.translate(0,-60);ctx.scale(q,q);ctx.translate(0,60+40)}}
  else if(e.rz&&e.land>0){q=(RISE-e.land-.35)/1.5;q=q<0?0:q<.18?.3*EO(q/.18):q<.4?.3:.3+.7*EO(Math.min(1,(q-.4)/.55));ctx.beginPath();ctx.rect(-150,-420,300,424);ctx.clip();ctx.translate(Math.sin(T*46)*(1-q)*1.4,(1-q)*172)}
  sp=!e.dead&&(e.fall>0||e.land>0&&!e.rz)?n3Sp(e):'';
  if(sp=='chute')n3Chute(e,z);
  if(e.nc&&e.n3)n3Img(e,e.nc,e.nk);
  if(sp=='ice'&&(e.fall>0||e.land>LAND*.5))n3Ice(1,e.fall>0?0:1-e.land/LAND);
  if(e.dead&&e.k3=='ice'&&e.dt<1.5)n3Ice(Math.min(1,e.dt/.3),Math.max(0,(e.dt-.95)/.55));
  if(e.gc&&e.dead&&e.dt>.42&&e.dt<2.6){q=(e.dt-.42)/2.18;ctx.save();ctx.translate(Math.sin(e.dt*3.4)*9,-20-q*120);ctx.globalAlpha=Math.min(1,q*7,(1-q)*2.2)*.84;var gk=e.nk*.8;n3Img(e,e.gc,gk);ctx.globalAlpha*=1.25;ctx.translate(4,-(N3.top(CFG.kind,nlLook(e))+12));ctx.lineWidth=6.5;ctx.strokeStyle='#7a4d08';ctx.beginPath();ctx.ellipse(0,0,21,6.4,0,0,7);ctx.stroke();ctx.lineWidth=3.6;ctx.strokeStyle='#ffd84d';ctx.stroke();ctx.restore()}
  if(e.et>=0&&e.et<.72&&!e.dead&&e.hp){ctx.save();ctx.scale(1/NS,1/NS);pizza(e,0,(e.hp[0]+4)*NS,(e.hp[1]-3)*NS);ctx.restore()}}
/* a parachute in the viewer's colour: pops open, then folds away on the ground */
function n3Chute(e,z){var h=e.fall/z,o=e.fall>0?EOB(Math.max(0,Math.min(1,(330-h)/46))):1,k=e.fall>0?0:1-e.land/LAND;if(o<=0||k>=1)return;var c=hexOf(e.color),s=e.fall>0?Math.sin(T*3.1):0,R=74,y0=-232,i;ctx.save();
  if(k>0){ctx.globalAlpha=1-k*k;ctx.translate(-30*k,k*150);ctx.scale(1+k*.3,1-k*.8)}else{ctx.translate(0,-130);ctx.rotate(-s*.16);ctx.translate(0,130)}
  ctx.strokeStyle='#1c1626';ctx.lineWidth=1.3;if(!k)[-R,-R*.5,0,R*.5,R].forEach(function(x){ctx.beginPath();ctx.moveTo(x*o,y0+6);ctx.lineTo(x<0?-20:20,-126);ctx.stroke()});
  ctx.translate(0,y0);ctx.scale(Math.max(.05,o),.35+.65*o);
  for(i=0;i<5;i++){var a=-R+i*R*.4,b=a+R*.4;ctx.beginPath();ctx.moveTo(a,4);ctx.quadraticCurveTo(a*1.02,-46,0,-60);ctx.quadraticCurveTo(b*1.02,-46,b,4);ctx.quadraticCurveTo((a+b)/2,-7,a,4);ctx.closePath();ctx.fillStyle=i%2?'#f6f1e6':c;ctx.fill();ctx.fillStyle='rgba(30,12,50,'+[.34,.2,.06,0,.1][i]+')';ctx.fill();ctx.lineWidth=2.4;ctx.strokeStyle='#120c1a';ctx.lineJoin='round';ctx.stroke()}
  ctx.fillStyle='rgba(255,255,255,.4)';ctx.beginPath();ctx.ellipse(27,-37,13,4.5,.5,0,7);ctx.fill();ctx.restore()}
/* a block of ice around the fighter: g how far it has grown, c how far it has cracked */
function n3Ice(g,c){var H=N3.top(CFG.kind,0)+14,W0=58;ctx.save();ctx.beginPath();ctx.rect(-90,8-(H+20)*g,180,(H+20)*g+4);ctx.clip();if(c>0)ctx.translate(Math.sin(T*90)*1.6*c,0);
  var p=[[-W0,2],[-W0-4,-H*.4],[-W0+5,-H*.86],[-W0+22,-H],[W0-24,-H-3],[W0-3,-H*.84],[W0+4,-H*.36],[W0-2,3]],f=function(a){ctx.beginPath();a.forEach(function(q){ctx.lineTo(q[0],q[1])});ctx.closePath()};
  f(p);var l=ctx.createLinearGradient(-W0,0,W0,-H);l.addColorStop(0,'rgba(70,140,220,.62)');l.addColorStop(.55,'rgba(150,214,255,.42)');l.addColorStop(1,'rgba(235,250,255,.62)');ctx.fillStyle=l;ctx.fill();
  f([[W0-24,-H-3],[W0-3,-H*.84],[W0+4,-H*.36],[W0-2,3],[W0-18,2],[W0-15,-H*.4],[W0-20,-H*.8]]);ctx.fillStyle='rgba(60,120,205,.4)';ctx.fill();
  ctx.fillStyle='rgba(255,255,255,.75)';f([[-W0+10,-H*.8],[-W0+20,-H*.9],[-W0+16,-H*.42],[-W0+8,-H*.32]]);ctx.fill();f([[-W0+24,-H*.88],[-W0+28,-H*.9],[-W0+25,-H*.55],[-W0+22,-H*.52]]);ctx.fill();
  f(p);ctx.strokeStyle='#142a4a';ctx.lineWidth=3;ctx.lineJoin='round';ctx.stroke();
  if(c>0){ctx.strokeStyle='#ffffff';ctx.lineWidth=2.6;[[[0,-H*.55],[-16,-H*.68],[-30,-H*.64],[-44,-H*.8]],[[0,-H*.55],[14,-H*.4],[30,-H*.44],[48,-H*.3]],[[0,-H*.55],[-8,-H*.36],[-24,-H*.26],[-28,-4]],[[0,-H*.55],[12,-H*.7],[8,-H*.86],[20,-H]]].forEach(function(L){ctx.beginPath();ctx.moveTo(L[0][0],L[0][1]);for(var i=1;i<4;i++){var t=Math.max(0,Math.min(1,c*3-i+1));ctx.lineTo(L[i-1][0]+(L[i][0]-L[i-1][0])*t,L[i-1][1]+(L[i][1]-L[i-1][1])*t)}ctx.stroke()})}
  ctx.restore()}
/* ---- bits around them, inked like the characters ---- */
function n3Add(o){if(N3F.length<260)N3F.push(Object.assign({t:0,life:.6,vx:0,vy:0,g:0,r:rnd(0,6),vr:0},o))}
function n3Slam(x,s,big,c){var u=U*s,i;SHK=Math.max(SHK,(big?8:4)*U);n3Add({k:'wave',x:x,y:G+1,life:.42,sz:(big?92:60)*u,c:c||'#ffffff'});if(big)n3Add({k:'crack',x:x,y:G+2,life:1.5,sz:46*u,sd:Math.random()*99});
  for(i=0;i<(big?12:7);i++){var d=i%2?1:-1;n3Add({k:'puff',x:x+d*rnd(4,24)*u,y:G-rnd(1,6)*u,vx:d*rnd(40,big?190:120)*u,vy:-rnd(8,60)*u,life:rnd(.35,.7),sz:rnd(5,big?13:9)*u})}if(big)for(i=0;i<7;i++)n3Add({k:'rock',x:x+rnd(-20,20)*u,y:G-3,vx:rnd(-150,150)*u,vy:-rnd(120,320)*u,g:900*U,life:.7,sz:rnd(2,4.6)*u,vr:rnd(-12,12)})}
function n3Shards(x,s){var u=U*s;SHK=Math.max(SHK,7*U);FL=Math.max(FL,.12);for(var i=0;i<26;i++)n3Add({k:'ice',x:x+rnd(-30,30)*u,y:G-rnd(4,92)*u,vx:rnd(-240,240)*u,vy:-rnd(60,360)*u,g:950*U,life:rnd(.6,1.1),sz:rnd(4,13)*u,vr:rnd(-10,10),n:3+Math.floor(Math.random()*3)});n3Add({k:'wave',x:x,y:G+1,life:.4,sz:80*u,c:'#bfe9ff'})}
function n3Tick(e,dt){
  if(!(dt>0))return;var z=n3U(e),vx=e.x0==null?0:Math.max(-420,Math.min(420,(e.x-e.x0)/dt/U)),dv=vx-(e.vx0||0);e.x0=e.x;e.vx0=vx;
  e.swv=(e.swv||0)+Math.max(-7,Math.min(7,dv*.07*e.dir));e.swv+=(-(e.sw||0)*130-e.swv*8)*dt;e.sw=Math.max(-.7,Math.min(.7,(e.sw||0)+e.swv*dt));   /* ears, tails and capes swing after the body */
  e.sqv=(e.sqv||0)+(-(e.sq||0)*330-(e.sqv||0)*15)*dt;e.sq=Math.max(-.22,Math.min(.26,(e.sq||0)+e.sqv*dt));
  var v=e.fall>0?1:e.jmp>0?Math.cos(Math.PI*(1-e.jmp/JUMP)):0;e.vyy=(e.vyy||0)+(v-(e.vyy||0))*Math.min(1,dt*12);
  if(e.hurt>0&&!e.hu3){e.hu3=1;e.sqv-=2.6}else if(!(e.hurt>0))e.hu3=0;
  if(e.fall>0){var sp=n3Sp(e);e.air=1;if(sp=='chute'){if(e.fall<330*z)e.vy=Math.min(e.vy,Math.max(210*U,e.vy-2600*U*dt))}else if(sp=='paper')e.vy=Math.min(e.vy,300*U);
    if(sp!='paper'&&sp!='flap'&&sp!='chute'&&Math.random()<dt*46)n3Add({k:sp=='ice'?'snow':'line',x:e.x+rnd(-26,26)*z,y:G-e.fall-rnd(60,150)*z,vy:-60*U,life:rnd(.16,.3),sz:rnd(26,60)*z,c:sp=='super'?hexOf(e.color):'#ffffff'});return}
  if(e.air&&e.land>0){e.air=0;var s2=n3Sp(e),big=s2=='super'||CFG.kind=='bears'||s2=='ice';e.sqv+=s2=='super'||s2=='ice'?1:3.4;n3Slam(e.x,e.s,big,s2=='super'?hexOf(e.color):'');e.ic=s2=='ice'?1:0}
  if(e.jmp>0)e.jm=1;else if(e.jm){e.jm=0;e.sqv+=3.2;n3Slam(e.x,e.s,0)}
  if(e.ic&&e.land<=LAND*.5){e.ic=0;n3Shards(e.x,e.s);e.sqv-=2.4}
  if(!e.dead||e.dv===3)return;
  var t1=e.dt,t0=t1-dt,at=function(x){return t0<x&&t1>=x},k=e.k3,bl=BLD()||GORE(),side=e.fd,pool=function(x){if(bl&&!e.pool){e.pool=1;nlGush(x,G-8*U,side,8);nlStain(x,Math.min(H-3,G+3*U),30*e.s*U,.9)}};
  if(k===0){if(t1<.52)e.x+=side*70*U*dt;if(at(.52)){n3Slam(e.x,e.s,1);pool(e.x+side*10*z)}if(at(.76))n3Slam(e.x,e.s*.7,0)}
  else if(k===1){if(at(.05))n3Add({k:'spin',x:e.x,y:G-70*z,life:.7,sz:46*z,c:hexOf(e.color)});if(at(.7))n3Slam(e.x,e.s*.7,0);if(at(1.24)){n3Slam(e.x,e.s,1);pool(e.x+e.dir*14*z)}}
  else if(k===2){if(t1<1.05&&Math.random()<dt*40)n3Add({k:'puff',x:e.x+rnd(-5,5)*U,y:G+e.ky-50*z,life:.5,sz:(1-t1*.7)*13*z});if(at(1.08)){n3Add({k:'glint',x:e.x,y:G+e.ky-58*z,life:.5,sz:30*z,c:'#ffffff'});e.a=0}}
  else if(k=='timber'){if(at(.42)&&Math.random()<.5)floats.push({x:e.x,y:Math.min(G-120*z,NAMEY-14*U),t:'TIMBER!',c:'#ffcf6b',life:1,sz:.8});if(at(.98)){SHK=Math.max(SHK,(CFG.kind=='bears'?13:9)*U);[-34,0,34].forEach(function(o){n3Slam(e.x+o*z,e.s,!o)});pool(e.x+side*30*z)}}
  else if(k=='soul'){if(at(.4)){n3Slam(e.x,e.s*.9,0);pool(e.x+side*10*z)}}
  else if(k=='bones'){[.52,.6,.68,.86].forEach(function(q,i){if(at(q))n3Slam(e.x+(i-1.5)*26*z,e.s*.6,0)});if(at(.03))burst(e.x,G-60*z,'#f1ead9',10,'#cfc8b8')}
  else if(k=='pop'){if(at(.6)){SHK=Math.max(SHK,9*U);FL=Math.max(FL,.1);n3Add({k:'boom',x:e.x,y:G-70*z,life:.3,sz:78*z,c:'#ffe9a8'});for(var i=0;i<24;i++)n3Add({k:'bit',x:e.x+rnd(-20,20)*z,y:G-rnd(30,110)*z,vx:rnd(-260,260)*z,vy:-rnd(60,330)*z,g:330*U,life:rnd(.8,1.6),sz:rnd(4,10)*z,vr:rnd(-9,9),c:pick(KX().c)});floats.push({x:e.x,y:Math.min(G-120*z,NAMEY-14*U),t:'POP!',c:'#ffe9a8',life:1,sz:1.1})}}
  else if(k=='ice'){if(t1<.5&&Math.random()<dt*60)n3Add({k:'snow',x:e.x+rnd(-46,46)*z,y:G-rnd(0,130)*z,vy:-30*U,life:rnd(.3,.6),sz:16*z});if(at(1.5)){n3Shards(e.x,e.s);n3Shards(e.x,e.s*.8);e.a=0}}
  e.a=e.a<=0?0:t1<3.12?1:0}
function n3Step(dt){ents.forEach(function(e){n3Tick(e,dt)});ents=ents.filter(function(e){return e.a>0});
  N3F.forEach(function(f){f.t+=dt;f.vy+=f.g*dt;f.x+=f.vx*dt;f.y+=f.vy*dt;f.r+=f.vr*dt;if(f.k=='puff'){f.vx*=Math.pow(.05,dt);f.vy*=Math.pow(.2,dt)}else if(f.k=='bit')f.vx+=Math.sin(f.t*9+f.r)*200*U*dt;if((f.k=='ice'||f.k=='rock')&&f.y>G&&f.vy>0){f.vy*=-.35;f.vx*=.6;f.y=G}});N3F=N3F.filter(function(f){return f.t<f.life})}
function n3Fx(under){N3F.forEach(function(f){if((f.k=='wave'||f.k=='crack')!=under)return;var p=f.t/f.life,q,i;ctx.save();ctx.translate(f.x,f.y);ctx.lineJoin=ctx.lineCap='round';
  if(f.k=='wave'){q=f.sz*(.25+.75*EO(p));ctx.globalAlpha=1-p;[[7,'rgba(18,12,26,.55)'],[4,f.c]].forEach(function(l){ctx.lineWidth=l[0]*U*(1-p*.8);ctx.strokeStyle=l[1];ctx.beginPath();ctx.ellipse(0,0,q,q*.2,0,0,7);ctx.stroke()})}
  else if(f.k=='crack'){ctx.globalAlpha=Math.min(1,(1-p)*2);ctx.strokeStyle='rgba(16,10,22,.85)';for(i=0;i<7;i++){var a=i/7*6.283+f.sd,l=f.sz*(.6+.4*Math.abs(Math.sin(f.sd+i*3)))*Math.min(1,f.t/.07);ctx.lineWidth=(i%2?1.6:2.4)*U;ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(Math.cos(a)*l*.5,Math.sin(a)*l*.1+2*U*(i%2?1:-1)*.5);ctx.lineTo(Math.cos(a+.16)*l,Math.sin(a+.16)*l*.2);ctx.stroke()}}
  else if(f.k=='puff'){q=f.sz*(p<.2?p/.2:1-(p-.2)/.8);ctx.fillStyle='#120c1a';ctx.beginPath();ctx.arc(0,0,q+1.3*U,0,7);ctx.fill();ctx.fillStyle='#cfc6bd';ctx.beginPath();ctx.arc(0,0,q,0,7);ctx.fill();ctx.fillStyle='#fffaf0';ctx.beginPath();ctx.arc(q*.16,-q*.2,q*.7,0,7);ctx.fill()}
  else if(f.k=='line'){ctx.globalAlpha=(1-p)*.85;ctx.strokeStyle=f.c;ctx.lineWidth=2.4*U;ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(0,-f.sz);ctx.stroke()}
  else if(f.k=='snow'){ctx.globalAlpha=1-p;ctx.strokeStyle='#e8f7ff';ctx.lineWidth=1.8*U;ctx.rotate(f.r);for(i=0;i<3;i++){ctx.rotate(1.047);ctx.beginPath();ctx.moveTo(-5*U,0);ctx.lineTo(5*U,0);ctx.stroke()}}
  else if(f.k=='glint'){q=f.sz*Math.sin(Math.min(1,p*1.1)*Math.PI);ctx.rotate(p*1.2);ctx.fillStyle=f.c;ctx.shadowColor='#ffe27a';ctx.shadowBlur=12;ctx.beginPath();for(i=0;i<8;i++){var b=i*Math.PI/4,r=i%2?q*.13:q;ctx.lineTo(Math.cos(b)*r,Math.sin(b)*r)}ctx.closePath();ctx.fill()}
  else if(f.k=='boom'){q=f.sz*(.4+.6*EO(p));ctx.globalAlpha=1-p*p;ctx.beginPath();for(i=0;i<22;i++){var a2=i/22*6.283,r2=i%2?q*.62:q;ctx.lineTo(Math.cos(a2)*r2,Math.sin(a2)*r2)}ctx.closePath();ctx.fillStyle=f.c;ctx.fill();ctx.lineWidth=3*U;ctx.strokeStyle='#120c1a';ctx.stroke()}
  else if(f.k=='spin'){ctx.globalAlpha=1-p;ctx.strokeStyle=f.c;for(i=0;i<3;i++){ctx.lineWidth=(4-i)*U;ctx.beginPath();ctx.ellipse(0,(i-1)*26*U,f.sz,f.sz*.26,0,f.t*22+i*2,f.t*22+i*2+2.4);ctx.stroke()}}
  else{ctx.globalAlpha=Math.min(1,(1-p)*3);ctx.rotate(f.r);q=f.sz;ctx.beginPath();if(f.k=='bit'){ctx.scale(1,Math.cos(f.t*8+f.r)*.8+.25);ctx.rect(-q,-q*.6,q*2,q*1.2);ctx.fillStyle=f.c}else{var n=f.n||5;for(i=0;i<n;i++)ctx.lineTo(Math.cos(i/n*6.283)*q*(i%2?.62:1),Math.sin(i/n*6.283)*q*(i%2?.8:1));ctx.closePath();ctx.fillStyle=f.k=='ice'?(f.n%2?'#bfe9ff':'#eefaff'):'#6d625c'}ctx.fill();ctx.lineWidth=1.6*U;ctx.strokeStyle=f.k=='ice'?'#142a4a':'#120c1a';ctx.stroke()}
  ctx.restore()})}
/* which way this one goes down: one of the three everyone has, or the character's own */
function n3Down(e){if(!is3()||!e.n3)return;var r=Math.random();e.k3=r<.45?N3KO[CFG.kind]:r<.65?0:r<.83?1:2;e.dv=e.k3===2?2:e.k3===1?1:0;e.kvx=e.fd*rnd(230,330)*U;e.kvy=-1250*U;e.sqv=0;if(e.k3===2)SHK=Math.max(SHK,9*U)}
""").replace("/*V3*/", VERSION)
