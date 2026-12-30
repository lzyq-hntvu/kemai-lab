// 课程地图引擎：固定坐标，连续缩放。底图随视图整体变换，文字与圆点保持屏幕大小。
const NS = 'http://www.w3.org/2000/svg';
export const KMAX = 18, UP = [2, 5.5], BACK = .9;      // 放大到 UP 进入下一级，缩小到 UP×BACK 才退回，避免在边界闪动
export const HUE = { 1: 'a', 2: 'b', 3: 'b', 4: 'b', 5: 'b', 6: 'c', 7: 'c', 8: 'e', 9: 'd', 10: 'd', 11: 'd', 12: 'e' };
const WEST = new Set([1, 2, 3, 4, 5, 8]);
const FLY = 520;
const S = (t, a = {}, ...c) => { const e = document.createElementNS(NS, t); for (const k in a) if (a[k] != null) e.setAttribute(k, a[k]); e.append(...c); return e; };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ringPath = R => R.map(r => 'M' + r.map(p => p.join(',')).join('L') + 'Z').join('');
const bbox = R => { let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const r of R) for (const [x, y] of r) { a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); } return [a, b, c, d]; };
const inside = (x, y, R) => { let o = false; for (const r of R) for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [a, b] = r[i], [c, d] = r[j]; if (b > y !== d > y && x < (c - a) * (y - b) / (d - b) + a) o = !o; } return o; };
const hit = (a, b, g = 0) => a[0] < b[2] + g && a[2] > b[0] - g && a[1] < b[3] + g && a[3] > b[1] - g;

export function riverPath(P) {
  const e = (a, b) => [a[0] + (a[0] - b[0]) * 3, a[1] + (a[1] - b[1]) * 3], n = P.length - 1;
  P = [e(P[0], P[1]), ...P, e(P[n], P[n - 1])];
  let d = 'M' + P[0];
  for (let i = 0; i < P.length - 1; i++) { const a = P[Math.max(0, i - 1)], b = P[i], c = P[i + 1], f = P[Math.min(P.length - 1, i + 2)]; d += `C${b[0] + (c[0] - a[0]) / 6},${b[1] + (c[1] - a[1]) / 6} ${c[0] - (f[0] - b[0]) / 6},${c[1] - (f[1] - b[1]) / 6} ${c}`; }
  return d;
}

// 名称较长时折成两行：只在词与词之间断开，尽量靠近“的、与、和”
const SEG = globalThis.Intl?.Segmenter && new Intl.Segmenter('zh', { granularity: 'word' });
const cx = document.createElement('canvas').getContext('2d'), FONT = '"Microsoft YaHei","PingFang SC","Noto Sans CJK SC","Noto Sans SC",sans-serif';
const TW = new Map();
export const width = (t, px, w) => { const k = w + px + t; if (!TW.has(k)) { cx.font = `${w} ${px}px ${FONT}`; TW.set(k, cx.measureText(t).width); } return TW.get(k); };
export function wrap(t, px, w, max) {
  const all = width(t, px, w);
  if (all <= max || t.length < 6) return [t];
  let best = null; const cut = SEG && new Set([...SEG.segment(t)].map(s => s.index));
  for (let i = 2; i < t.length - 1; i++) {
    if (/[A-Za-z0-9*().,]/.test(t[i - 1]) && /[A-Za-z0-9*().,]/.test(t[i]) || /[，、。）)的与和及]/.test(t[i]) && !/[与和及]/.test(t[i]) || /[（(]/.test(t[i - 1])) continue;
    const a = width(t.slice(0, i), px, w), s = Math.max(a, all - a) - (/[的、，]/.test(t[i - 1]) || /[与和（(]/.test(t[i]) ? px * 1.3 : 0) + (!cut || cut.has(i) ? 0 : px * 4);
    if (!best || s < best[0]) best = [s, i];
  }
  return best ? [t.slice(0, best[1]), t.slice(best[1])] : [t];
}

export class CourseMap {
  constructor(box, D, on) {
    Object.assign(this, { box, D, on, v: { x: 550, y: 300, k: 1 }, level: 1, focus: null, sel: null, hover: null, labels: new Map(), live: new Set(), pad: { l: 0, t: 0, r: 0, b: 0 }, walls: [], samples: {} });
    this.N = new Map(D.nodes.map(n => [n.id, Object.freeze(n)])); this.C = new Map(D.chapters.map(c => [c.id, c])); this.T = new Map(D.topics.map(t => [t.id, t]));
    this.near = new Map(D.nodes.map(n => [n.id, []]));
    for (const e of D.edges) { this.near.get(e.from).push(e); this.near.get(e.to).push(e); }
    this.land = bbox(D.land); this.still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.draw(); this.homePad = { l: 0, r: 0 }; this.bind(); on.layout.call(this); this.resize();
  }

  // ---------------------------------------------------------------- 底图
  draw() {
    const D = this.D, g = this.base = S('g', { class: 'base' });
    g.append(S('path', { d: ringPath(D.land), class: 'shore' }), S('path', { d: ringPath(D.land), class: 'land' }));
    this.parts = {};
    for (const c of D.chapters) {
      const p = this.parts[c.id] = S('g', { class: 'ch h-' + HUE[c.id], 'data-ch': c.id }); p.append(S('path', { d: ringPath(c.poly), class: 'area' }));
      for (const t of D.topics) if (t.ch === c.id) p.append(S('path', { d: ringPath(t.poly), class: 'topic', 'data-topic': t.id }));
      g.append(p); c.box = bbox(c.poly); this.samples[c.id] = [];
      for (let x = c.box[0]; x < c.box[2]; x += 11) for (let y = c.box[1]; y < c.box[3]; y += 11) if (inside(x, y, c.poly)) this.samples[c.id].push([x, y]);
    }
    for (const t of D.topics) { t.box = bbox(t.poly); this.samples[t.id] = []; for (let x = t.box[0]; x < t.box[2]; x += 5) for (let y = t.box[1]; y < t.box[3]; y += 5) if (inside(x, y, t.poly)) this.samples[t.id].push([x, y]); }
    const r = riverPath(D.river); g.append(S('path', { d: r, class: 'river' }), S('path', { d: r, class: 'river in' }));
    const B = S('g', { class: 'bridges' });
    this.bridges = D.links.filter(l => l.bridge).map(l => {
      const [x, y, dx, dy] = l.bridge, n = l.edges.length, w = 4 + Math.sqrt(n) * 1.7, L = 17, d = `M${x - dx * L},${y - dy * L}L${x + dx * L},${y + dy * L}`;
      B.append(S('path', { d, class: 'b1', 'stroke-width': w + 2.2 }), S('path', { d, class: 'b2', 'stroke-width': w }), S('path', { d, class: 'b3' }));
      return { l, x, y, dx, dy, w, L };
    });
    g.append(B);
    // 圆点用长度近于零的圆头线段画，线宽不随缩放变化，711 个点只需几十个元素
    const P = S('g', { class: 'dots' });
    for (const c of D.chapters) {
      const q = S('g', { class: 'ch h-' + HUE[c.id], 'data-ch': c.id }); this.parts['d' + c.id] = q;
      for (const core of [false, true]) { const d = D.nodes.filter(n => n.ch === c.id && n.core === core).map(n => `M${n.x},${n.y}h.001`).join(''); if (d) q.append(S('path', { d, class: 'ring' + (core ? ' core' : '') }), S('path', { d, class: 'dot' + (core ? ' core' : '') })); }
      P.append(q);
    }
    this.wayB = S('path', { class: 'way case' }); this.wayA = S('path', { class: 'way' }); this.wayO = S('path', { class: 'way opt' }); g.append(P, this.wayB, this.wayA, this.wayO);
    this.flags = S('g', { class: 'flags' }); this.rel = S('g', { class: 'rel' }); this.mark = S('g', { class: 'mark' }); this.lab = S('g', { class: 'labels' });
    this.svg = S('svg', { tabindex: 0, role: 'application', 'aria-label': '课程地图。方向键移动，加减号缩放，0 回全景' }, g, this.rel, this.mark, this.flags, this.lab);
    this.box.append(this.svg);
  }

  // ---------------------------------------------------------------- 我的路线
  /** R 为 null 时不显示。R = { stages: [{ id, no, node, nodes, tag, title, opt }], view, here, hereTag, done:Set, part:Map }。reveal 为真时路线从起点画到终点。 */
  setRoute(R, reveal) {
    const was = this.route; this.route = R; this.box.classList.toggle('on-way', !!R); if (!R) { for (const p of [this.wayA, this.wayB, this.wayO]) p.setAttribute('d', ''); this.flags.replaceChildren(); this.gone(); this.dirty = true; this.wake(); return; }
    if (!was || was.stages !== R.stages) this.legs = this.bend(R.stages.map(s => this.N.get(s.node)));
    this.gone(); this.paint(1);
    if (reveal && !this.still) { const t0 = performance.now(), f = t => { if (!this.route) return; const p = clamp((t - t0) / 900, 0, 1); this.paint(1 - (1 - p) ** 2); if (p < 1) requestAnimationFrame(f); }; this.paint(0); requestAnimationFrame(f); }
    this.dirty = true; this.wake();
  }
  /** 路线不经过的章，章名变灰。 */
  gone() { const C = this.route && new Set(this.route.stages.flatMap(s => s.nodes).map(i => this.N.get(i).ch)); for (const c of this.D.chapters) for (const k of ['c' + c.id, 's' + c.id]) this.labels.get(k)?.el.classList.toggle('skip', !!C && !C.has(c.id)); this.on_ = C; }
  /** 每段连线自动选一个弯度：避开其他旗标，不出陆地，少相交，相邻两段在旗标处分得开。 */
  bend(P) {
    const o3 = (p, q, r) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]), cross = (a, b, c, d) => o3(a, b, c) * o3(a, b, d) < 0 && o3(c, d, a) * o3(c, d, b) < 0;
    const all = P.slice(1).map((b, i) => { const a = P[i]; return [.16, -.16, .28, -.28, .42, -.42, .58, -.58, .75, -.75].map(s => {
      const mx = (a.x + b.x) / 2 + (b.y - a.y) * s, my = (a.y + b.y) / 2 - (b.x - a.x) * s, L = []; for (let j = 0; j <= 48; j++) { const u = j / 48, w = 1 - u; L.push([w * w * a.x + 2 * u * w * mx + u * u * b.x, w * w * a.y + 2 * u * w * my + u * u * b.y]); }
      let c = Math.abs(s) * 40; P.forEach((q, j) => { if (j !== i && j !== i + 1) c += Math.max(0, 55 - Math.min(...L.map(p => Math.hypot(p[0] - q.x, p[1] - q.y)))) * 3; }); for (const p of L) if (!inside(...p, this.D.land)) c += 6; return { L, c }; }); });
    const split = (A, B) => { const a = [A[38][0] - A[48][0], A[38][1] - A[48][1]], b = [B[10][0] - B[0][0], B[10][1] - B[0][1]], g = Math.acos(clamp((a[0] * b[0] + a[1] * b[1]) / Math.hypot(...a) / Math.hypot(...b), -1, 1)) * 57.3; return Math.max(0, 45 - g) * 2; };
    const memo = new Map(), pair = (i, x, k, y) => { const key = ((i * 10 + x) * 1000) + k * 10 + y; let c = memo.get(key); if (c === undefined) { const A = all[i][x].L, B = all[k][y].L; c = k === i + 1 ? split(A, B) : 0; for (let m = 0; m < 48; m += 3) for (let n = 0; n < 48; n += 3) if (cross(A[m], A[m + 3], B[n], B[n + 3])) c += 150; memo.set(key, c); } return c; };
    // 逐段试各种弯度，已超过当前最好的组合就不再往下试
    let best = Infinity, win = []; const now = [], go = (i, c) => { if (c >= best) return; if (i === all.length) { best = c; win = [...now]; return; } for (const [d, x] of all[i].map((o, x) => [now.reduce((s, y, k) => s + pair(k, y, i, x), o.c), x]).sort((a, b) => a[0] - b[0])) { now[i] = x; go(i + 1, c + d); now.length = i; } };
    go(0, 0); return win.map((x, i) => all[i][x].L);
  }
  paint(f) {
    const R = this.route, n = this.legs.length, q = f * n, d = [], o = []; this.legs.forEach((L, i) => { const m = Math.round(clamp(q - i, 0, 1) * 48); if (m) (R.stages[i].opt ? o : d).push('M' + L.slice(0, m + 1).map(p => p.map(v => v.toFixed(2)).join(',')).join('L')); });
    this.wayA.setAttribute('d', d.join('')); this.wayO.setAttribute('d', o.join('')); this.wayB.setAttribute('d', [...o, ...d].join('')); this.shown = q; this.dirty = true; this.wake();
  }
  /** 旗标与它旁边的一句话。旗标先占位，其他文字都要让开。 */
  flagsAt(put, hard, show) {
    const R = this.route, z = this.rem / 16, W = this.W, H = this.H; if (!R) return; const F = R.stages.map((s, i) => { const n = this.N.get(s.node); return { s, i, n, x: this.sx(n.x), y: this.sy(n.y), big: s.id === R.view || s.id === R.here }; });
    while (this.flags.childNodes.length < F.length) this.flags.append(S('g', { class: 'flag', role: 'button', tabindex: 0 })); while (this.flags.childNodes.length > F.length) this.flags.lastChild.remove();
    const [l, t, r, b] = this.open();
    for (const f of F) {
      const e = this.flags.childNodes[f.i], sig = [f.s.id, f.s.no, f.s.opt, f.big, f.s.id === R.here, f.s.id === R.view, R.done.has(f.s.id), R.part.get(f.s.id), this.sel === f.s.node, z].join(); f.R = (f.big ? 25 : 20) * z;
      if (e.sig !== sig) {
        e.sig = sig; e.dataset.key = 'f' + f.s.id; const p = R.part.get(f.s.id), q = R.done.has(f.s.id), C = 2 * Math.PI * (f.R + 5 * z); e.setAttribute('class', `flag${f.s.opt ? ' opt' : ''}${f.s.id === R.here ? ' here' : ''}${f.s.id === R.view ? ' view' : ''}${q ? ' done' : ''}`); e.setAttribute('aria-label', `第 ${f.s.no} 段 ${f.s.title}`);
        e.replaceChildren(...[f.s.id === R.here && S('circle', { r: f.R + 7 * z, class: 'glow' }), S('circle', { r: f.R + 2 * z, cy: 2.5 * z, class: 'sh' }), S('circle', { r: f.R + 3 * z, class: 'rim' + (this.sel === f.s.node ? ' at' : '') }), S('circle', { r: f.R, class: 'disc', 'stroke-width': 3 * z }), Object.assign(S('text', { y: f.R * .36, 'font-size': f.R * 1.02, 'text-anchor': 'middle' }), { textContent: f.s.no }),
          p > 0 && S('circle', { r: f.R + 5 * z, class: 'part', 'stroke-width': 4.5 * z, 'stroke-dasharray': `${C * p} ${C}`, transform: 'rotate(-90)' }), p > 0 && S('g', { transform: `translate(${f.R * .85},${-f.R * .85}) scale(${z})`, class: 'tick' }, S('circle', { r: 10 }), S('path', { d: 'M-4.5,.5L-1.5,3.8L4.8,-3.4' }))].filter(Boolean));
      }
      const on = f.x > l - 40 && f.x < r + 40 && f.y > t - 40 && f.y < b + 40 && f.i <= this.shown + .02; e.style.display = on ? '' : 'none'; if (on) { e.setAttribute('transform', `translate(${f.x.toFixed(1)},${f.y.toFixed(1)})`); const G = f.R + 8 * z; put.push([f.x - G, f.y - G, f.x + G, f.y + G]); f.on = true; }
    }
    for (const L of this.legs) for (let j = 4; j < 46; j += this.level === 1 ? 4 : 1) { const x = this.sx(L[j][0]), y = this.sy(L[j][1]); if (x > 0 && x < W && y > 0 && y < H) this.track.push([x - 5, y - 5, x + 5, y + 5]); }
    // 旗标旁的话：当前段、正在查看的段，以及全景时的首尾说明
    for (const f of F.filter(f => f.on).sort((a, c) => c.big - a.big)) {
      const here = f.s.id === R.here, view = f.s.id === R.view, text = here ? R.hereTag : view ? f.s.title : this.level === 1 ? f.s.tag : null; if (!text) continue;
      const c = here ? 'now' : view ? 'look' : f.s.opt ? 'side' : 'goal', key = 'g' + f.s.id; let L = this.labels.get(key); if (L && (L.o.text !== text || L.o.cls !== c)) { L.el.remove(); this.labels.delete(key); this.live.delete(key); this.ghost?.delete(L); L = null; } L ??= this.make(key, 'tag', { text, cls: c });
      const [w, h] = [L.h[0], L.h[1]], g = f.R + 11 * z, T = [[g + w, 0], [0, -g - h], [-g - w, 0], [0, g + h], [g + w, -h - 8 * z], [g + w, h + 8 * z], [-g - w, -h - 8 * z], [-g - w, h + 8 * z]], old = L.spot != null && this.live.has(key) ? [L.spot] : [];
      if (this.sel === f.s.node && this.level > 1) T.splice(0, 1, [0, -g - h]);
      for (const i of [...old, 0, 1, 2, 3, 4, 5, 6, 7]) { const x = f.x + T[i][0], y = f.y + T[i][1], q = [x - w, y - h, x + w, y + h]; if (hard.some(m => hit(q, m)) || put.some(m => hit(q, m, 2))) continue; put.push(q); L.spot = i; show(L, x, y); break; }
    }
    // 当前段不在视野里：在边上指出方向
    const f = F.find(f => f.s.id === R.here); if (f && this.level > 1 && (f.x < l || f.x > r || f.y < t || f.y > b)) {
      const cx = (l + r) / 2, cy = (t + b) / 2, A = Math.atan2(f.y - cy, f.x - cx), arrow = '→↘↓↙←↖↑↗'[(Math.round(A / (Math.PI / 4)) + 8) % 8], text = `${arrow} 我在第 ${f.s.no} 段`, key = 'h' + f.s.id; let L = this.labels.get(key); if (L && L.o.text !== text) { L.el.remove(); this.labels.delete(key); this.live.delete(key); L = null; } L ??= this.make(key, 'tag', { text, cls: 'back' });
      const [w, h] = L.h, m = 14 * z, k = Math.min(Math.abs((r - l - 2 * w - 2 * m) / 2 / (Math.cos(A) || 1e-9)), Math.abs((b - t - 2 * h - 2 * m) / 2 / (Math.sin(A) || 1e-9))), px = cx + Math.cos(A) * k, py = cy + Math.sin(A) * k;
      for (let i = 0; i < 25; i++) { const s = (i % 2 ? -1 : 1) * Math.ceil(i / 2) * 30 * z; let ok = false; for (const [ux, uy] of [[1, 0], [0, 1]]) { const x = clamp(px + ux * s, l + w + m, r - w - m), y = clamp(py + uy * s, t + h + m, b - h - m), q = [x - w, y - h, x + w, y + h]; if (hard.some(m => hit(q, m)) || put.some(m => hit(q, m, 3))) continue; put.push(q); show(L, x, y); ok = true; break; } if (ok) break; }
    }
  }
  /** 看见这一段的全部知识点。 */
  goStage(id) { const s = this.route.stages.find(s => s.id === id), P = [...new Set([s.node, ...s.nodes])].map(i => this.N.get(i)), a = this.N.get(s.node), B = [Math.min(...P.map(p => p.x)), Math.min(...P.map(p => p.y)), Math.max(...P.map(p => p.x)), Math.max(...P.map(p => p.y))], v = this.fit([B[0] - 14, B[1] - 14, B[2] + 14, B[3] + 14], 60 * this.rem / 16, 2.3, 4.6); this.held = s.node; this.fly(v.k > 2.3 ? v : this.at(a.x, a.y, 2.6)); }

  // ---------------------------------------------------------------- 视图
  sx(x) { return (x - this.v.x) * this.v.k + this.W / 2; }
  sy(y) { return (y - this.v.y) * this.v.k + this.H / 2; }
  gx(x, v = this.v) { return (x - this.W / 2) / v.k + v.x; }
  gy(y, v = this.v) { return (y - this.H / 2) / v.k + v.y; }
  /** 没有被面板挡住的区域（屏幕坐标）。 */
  open() { const p = this.pad; return [p.l, p.t, this.W - p.r, this.H - p.b]; }
  /** 把地图上的一块范围放进可见区域。 */
  fit([a, b, c, d], gap = 24, lo = 0, hi = KMAX) {
    const [l, t, r, m] = this.open(), k = clamp(Math.min((r - l - 2 * gap) / (c - a), (m - t - 2 * gap) / (d - b)), lo, hi);
    return { k, x: (a + c) / 2 - ((l + r) / 2 - this.W / 2) / k, y: (b + d) / 2 - ((t + m) / 2 - this.H / 2) / k };
  }
  at(x, y, k) { return this.fit([x, y, x, y], 0, k, k); }
  whole() { const p = this.pad, h = this.homePad; this.pad = { ...p, l: Math.max(p.l, h.l), r: Math.max(p.r, h.r) }; const v = this.fit(this.land, 14); this.pad = p; return v; }
  resize() {
    const r = this.box.getBoundingClientRect(), home = this.W && this.isHome();
    this.W = r.width; this.H = r.height; this.rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
    this.svg.setAttribute('viewBox', `0 0 ${this.W} ${this.H}`);
    this.on.layout(); this.min = this.whole().k;
    if (home) this.set(this.whole()); else this.set(this.v);
    for (const L of this.labels.values()) L.el.remove(); this.labels.clear(); this.live.clear(); this.dirty = true; this.tick();
  }
  isHome() { return this.v.k < (this.min || 1) * 1.02; }
  /** 面板开合后调用：可见区域变了，但地图位置不变；原本在全景时才重新铺满。 */
  relayout() { const home = this.isHome(); this.on.layout(); this.min = this.whole().k; if (home) this.fly(this.whole()); this.dirty = true; this.wake(); }
  limit(v) {
    const h = this.whole(), k = clamp(v.k, this.min, KMAX), s = Math.pow(Math.max(0, 1 - this.min / k), .4), [a, b, c, d] = this.land;
    const X = ((c - a) / 2 + 90) * s, Y = ((d - b) / 2 + 90) * s;
    return { k, x: clamp(v.x, h.x - X, h.x + X), y: clamp(v.y, h.y - Y, h.y + Y) };
  }
  set(v) { this.v = this.limit(v); this.dirty = true; this.wake(); }

  /** 平滑飞行：先拉远再拉近（van Wijk 与 Nuij 的方法），总时长固定。 */
  fly(to, done) {
    to = this.limit(to); this.stop(); const a = { ...this.v }, w0 = this.W / a.k, w1 = this.W / to.k, dx = to.x - a.x, dy = to.y - a.y, u1 = Math.hypot(dx, dy), rho = 1.25, r2 = rho * rho;
    if (this.still) { this.set(to); done?.(); return; }
    let at;
    if (u1 < 1e-6 * w0) at = s => ({ x: to.x, y: to.y, k: a.k * Math.pow(to.k / a.k, s) });
    else {
      const b = i => { const w = i ? w1 : w0, q = (w1 * w1 - w0 * w0 + (i ? -1 : 1) * r2 * r2 * u1 * u1) / (2 * w * r2 * u1); return Math.log(Math.sqrt(q * q + 1) - q); }, R0 = b(0), L = (b(1) - R0) / rho;
      at = s => { const z = rho * s * L + R0, u = w0 / r2 * (Math.cosh(R0) * Math.tanh(z) - Math.sinh(R0)); return { x: a.x + u / u1 * dx, y: a.y + u / u1 * dy, k: this.W / (w0 * Math.cosh(R0) / Math.cosh(z)) }; };
    }
    this.goal = to; this.interest = [this.gx((this.pad.l + this.W - this.pad.r) / 2, to), this.gy((this.pad.t + this.H - this.pad.b) / 2, to)];
    const t0 = performance.now();
    this.anim = t => { const p = clamp((t - t0) / FLY, 0, 1), e = p < .5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2; this.v = p < 1 ? at(e) : to; if (p === 1) { this.anim = this.goal = null; done?.(); } return true; };
    this.wake();
  }
  stop() { this.anim = this.goal = null; this.zt = null; this.vel = null; }
  /** 以屏幕上一点为锚连续缩放，锚点下的位置保持不动。 */
  zoomAt(x, y, f) {
    if (this.anim) this.stop(); this.vel = null;
    const k0 = this.zt?.k ?? this.v.k; this.zt = { k: clamp(k0 * f, this.min, KMAX), x, y, gx: this.gx(x), gy: this.gy(y) };
    this.held = null; this.interest = [this.zt.gx, this.zt.gy]; this.wake();
  }
  zoomBy(f) { const [l, t, r, b] = this.open(); let x = (l + r) / 2, y = (t + b) / 2; const n = this.sel && this.N.get(this.sel); if (n) { const a = this.sx(n.x), c = this.sy(n.y); if (a > l && a < r && c > t && c < b) { x = a; y = c; } } this.zoomAt(x, y, f); }

  step(t) {
    const dt = Math.min(34, t - (this.last || t - 16)); // 偶尔掉帧时宁可慢一点，也不跳一大步
    this.last = t; let go = false;
    if (this.anim) go = this.anim(t) || go;
    if (this.zt) {
      const z = this.zt, q = Math.log(z.k / this.v.k), k = Math.abs(q) < .002 ? z.k : this.v.k * Math.exp(q * (1 - Math.exp(-dt / 85)));
      this.v = this.limit({ k, x: z.gx - (z.x - this.W / 2) / k, y: z.gy - (z.y - this.H / 2) / k }); if (k === z.k) this.zt = null; go = true;
    }
    if (this.vel) { const d = Math.exp(-dt / 190), w = this.vel; this.v = this.limit({ k: this.v.k, x: this.v.x - w[0] * dt / this.v.k, y: this.v.y - w[1] * dt / this.v.k }); w[0] *= d; w[1] *= d; if (Math.hypot(...w) < .02) this.vel = null; go = true; }
    return go;
  }
  wake() { if (!this.raf) { this.last = 0; this.raf = requestAnimationFrame(this.loop ??= t => { this.raf = 0; const go = this.step(t); if (go || this.dirty) { this.dirty = false; this.tick(); } if (go || this.dirty || this.anim || this.zt || this.vel) this.raf = requestAnimationFrame(this.loop); else this.on.rest(); }); } }
  get moving() { return !!(this.anim || this.zt || this.vel || this.dragging); }

  // ---------------------------------------------------------------- 每帧
  tick() {
    const { k, x, y } = this.v, tk = this.goal?.k;
    let L = this.level; while (L < 3 && k >= UP[L - 1]) L++; while (L > 1 && k < UP[L - 2] * BACK) L--;
    if (L !== this.level || !this.box.dataset.level) { this.level = L; this.box.dataset.level = L; this.on.level(L); }
    this.base.setAttribute('transform', `translate(${this.W / 2 - x * k},${this.H / 2 - y * k}) scale(${k})`);
    const r = this.r = (k < 3 ? 2.6 + (k - 1) * 1.5 : 5.6 + Math.min(3, (k - 3) * .8)) * this.rem / 16;
    this.base.style.setProperty('--r', r * 2 + 'px'); this.base.style.setProperty('--rn', r * 1.44 + 'px');
    this.refocus(); this.place(); this.on.view(this);
  }
  /** 正在看哪一章：以最近一次关注的位置为准，不只看视野中心，否则用滚轮对准一章放大时会判成邻章。 */
  refocus() {
    const [l, t, r, b] = this.open(), w = (r - l) * .22, h = (b - t) * .2;
    this.interest ??= [550, 300]; const n = this.held && this.N.get(this.held), X = n && this.sx(n.x), Y = n && this.sy(n.y);
    // 刚点选的知识点只要还看得见，就算正在看它；卡片挤占视野时不会误判成邻章
    if (n && X > l && X < r && Y > t && Y < b) this.interest = [n.x, n.y];
    else if (!this.anim) this.interest = [clamp(this.interest[0], this.gx(l + w), this.gx(r - w)), clamp(this.interest[1], this.gy(t + h), this.gy(b - h))];
    const [x, y] = this.interest; let f = null, m = null;
    if (this.level > 1) {
      const nearest = (A) => A.find(a => inside(x, y, a.poly)) || A.reduce((p, a) => { const d = Math.min(...a.poly.flat().map(q => Math.hypot(q[0] - x, q[1] - y))); return !p || d < p[1] ? [a, d] : p; }, null)[0];
      f = nearest(this.D.chapters).id; if (this.level === 3) m = nearest(this.D.topics.filter(q => q.ch === f)).id;
    }
    if (f !== this.focus || m !== this.topic) {
      this.focus = f; this.topic = m;
      for (const c of this.D.chapters) for (const g of [this.parts[c.id], this.parts['d' + c.id]]) g.classList.toggle('faint', !!f && c.id !== f);
      this.on.focus(f, m);
    }
  }

  // ---------------------------------------------------------------- 文字
  make(key, kind, o) {
    const z = this.rem / 16, el = S('g', { class: `lb ${kind} ${o.cls || ''}`, 'data-key': key, role: 'button', tabindex: -1, 'aria-label': o.say || o.text }), L = { key, kind, el, o };
    const text = (t, x, y, px, cls, anchor = 'middle') => { const e = S('text', { x, y, 'font-size': px, class: cls, 'text-anchor': anchor }); e.textContent = t; return e; };
    if (kind === 'chap') {
      const f = 20 * z, w = width(o.text, f, 700), R = 17 * z, W = w + R * 2 + 24 * z, H = 42 * z, q = -W / 2 + R + 4 * z;
      el.append(S('rect', { x: -W / 2, y: -H / 2 + 2, width: W, height: H, rx: H / 2, class: 'sh' }), S('rect', { x: -W / 2, y: -H / 2, width: W, height: H, rx: H / 2, class: 'pill' }), S('circle', { cx: q, cy: 0, r: R, class: 'no' }), text(o.no, q, f * .33, 17 * z, 'n'), text(o.text, q + R + 7 * z, f * .36, f, 't', 'start'));
      el.append(text(`${o.n} 个知识点`, 0, H / 2 + 19 * z, 16 * z, 'c halo')); L.h = [W / 2 + 2, H / 2 + 1, W / 2 + 2, H / 2 + 25 * z];
    } else if (kind === 'topic') {
      const f = 18 * z, T = wrap(o.text, f, 600, 9.2 * f), W = Math.max(...T.map(t => width(t, f, 600))) + 22 * z, H = T.length * f * 1.28 + 12 * z;
      el.append(S('rect', { x: -W / 2, y: -H / 2 + 2, width: W, height: H, rx: 7 * z, class: 'sh' }), S('rect', { x: -W / 2, y: -H / 2, width: W, height: H, rx: 7 * z, class: 'pill' }), ...T.map((t, i) => text(t, 0, (i - (T.length - 1) / 2) * f * 1.28 + f * .36, f, 't'))); L.h = [W / 2 + 1, H / 2 + 1, W / 2 + 1, H / 2 + 2];
    } else if (kind === 'tag') {
      const f = (o.cls === 'side' ? 17 : 18.5) * z, W = width(o.text, f, 700) + 26 * z, H = 40 * z; el.append(S('rect', { x: -W / 2, y: -H / 2 + 2, width: W, height: H, rx: 8 * z, class: 'sh' }), S('rect', { x: -W / 2, y: -H / 2, width: W, height: H, rx: 8 * z, class: 'pill' }), text(o.text, 0, f * .36, f, 't')); L.h = [W / 2 + 1, H / 2 + 1, W / 2 + 1, H / 2 + 2];
    } else if (kind === 'sign') {
      const f = 18 * z, s = `${o.no}  ${o.text}`, W = width(s, f, 600) + 8 * z; el.append(text(s, 0, f * .36, f, 't halo')); L.h = [W / 2, f * .7, W / 2, f * .7];
    } else if (kind === 'exit') {
      const f = 18 * z, g = 16 * z, W = Math.max(width(o.text, f, 700), width(o.top, g, 400)) + 24 * z, H = 58 * z;
      el.append(S('rect', { x: -W / 2, y: -H / 2 + 2, width: W, height: H, rx: 8 * z, class: 'sh' }), S('rect', { x: -W / 2, y: -H / 2, width: W, height: H, rx: 8 * z, class: 'pill' }), text(o.top, -W / 2 + 12 * z, -7 * z, g, 'c', 'start'), text(o.text, -W / 2 + 12 * z, 17 * z, f, 't', 'start')); L.h = [W / 2 + 1, H / 2 + 1, W / 2 + 1, H / 2 + 2];
    } else {
      const big = o.cls === 'sel', f = (big ? 22 : o.cls === 'kin' ? 20 : o.cls === 'core' ? 17.5 : 16) * z, wt = big || o.cls === 'kin' ? 700 : o.cls === 'core' ? 500 : 400, T = big ? [o.text] : wrap(o.text, f, wt, 8.2 * f), W = Math.max(...T.map(t => width(t, f, wt))) + (big ? 26 * z : 4), H = T.length * f * 1.24 + (big ? 14 * z : 2);
      L.w = W; L.hh = H; L.lines = [];
      if (big) el.append(S('rect', { x: 0, y: -H / 2 + 2, width: W, height: H, rx: 7 * z, class: 'sh' }), S('rect', { x: 0, y: -H / 2, width: W, height: H, rx: 7 * z, class: 'pill' }));
      for (const [i, t] of T.entries()) { const e = text(t, big ? 13 * z : 0, (i - (T.length - 1) / 2) * f * 1.24 + f * .36, f, 't' + (big ? '' : ' halo'), 'start'); L.lines.push(e); el.append(e); }
    }
    if (/^[cs]\d/.test(key) && this.on_ && !this.on_.has(+key.slice(1))) el.classList.add('skip');
    this.lab.append(el); this.labels.set(key, L); return L;
  }
  label(key, kind, o) { return this.labels.get(key) || this.make(key, kind, o); }
  walls_() { const g = 6; return [...this.walls.map(w => [w[0] - g, w[1] - g, w[2] + g, w[3] + g]), [-1e4, -1e4, 1e5, 6], [-1e4, this.H - 6, 1e5, 1e5], [-1e4, -1e4, 6, 1e5], [this.W - this.pad.r - 6, -1e4, 1e5, 1e5]]; }

  place() {
    const { k } = this.v, lv = this.level, z = this.rem / 16, hard = this.walls_(), put = [], dots = [], want = new Map(), n0 = this.sel && this.N.get(this.sel), W = this.W, H = this.H;
    const free = b => !hard.some(w => hit(b, w)) && !put.some(p => hit(b, p, 3 * z));
    const show = (L, x, y, side) => { L.x = x; L.y = y; if (side !== L.side && L.lines) { const a = side === 'l' ? 'end' : side === 'r' ? 'start' : 'middle'; for (const e of L.lines) { e.setAttribute('text-anchor', a); e.setAttribute('x', a === 'middle' ? 0 : a === 'end' ? -2 : 2); } } L.side = side; want.set(L.key, L); };
    // 居中的牌子：先试原位，再在自己的区域内挪开
    const badge = (L, x, y, shifts) => { const s = this.live.has(L.key) && L.off ? [L.off, ...shifts] : shifts; for (const o of s) { const a = x + o[0] * L.h[0] * 2, b = y + o[1] * (L.h[1] + L.h[3]), q = [a - L.h[0], b - L.h[1], a + L.h[2], b + L.h[3]]; if (free(q)) { put.push(q); L.off = o; L.b = q; show(L, a, b); return true; } } return false; };
    const NUDGE = [[0, 0], [0, -.35], [0, .35], [-.25, 0], [.25, 0], [0, -.7], [0, .7], [-.3, -.5], [.3, -.5], [-.3, .5], [.3, .5], [-.5, 0], [.5, 0], [0, -1.05], [0, 1.05], [-.5, -.6], [.5, -.6], [-.5, .6], [.5, .6]];

    const kin = new Map(); this.links = [];
    if (lv === 3 && n0) for (const e of this.near.get(n0.id)) { const o = e.from === n0.id ? e.to : e.from; (kin.get(o) || kin.set(o, []).get(o)).push(e); }

    this.track = []; this.flagsAt(put, hard, show); const flag = this.route?.stages.find(s => s.node === this.sel);
    // 选中的知识点：各级都在，是放大缩小时的锚点
    if (n0) { const x = this.sx(n0.x), y = this.sy(n0.y); if (x > -20 && x < W + 20 && y > -20 && y < H + 20) { const R = 15 * z; if (!flag) put.push([x - R, y - R, x + R, y + R]); if (lv > 1) this.pointAt(n0, 'sel', put, hard, [], show, true); } }

    if (lv === 1) for (const c of [...this.D.chapters].sort((a, b) => b.n - a.n)) badge(this.label('c' + c.id, 'chap', { text: c.title, no: c.id, n: c.n, cls: 'h-' + HUE[c.id], say: `第 ${c.id} 章 ${c.title}，${c.n} 个知识点` }), this.sx(c.at[0]), this.sy(c.at[1]), NUDGE);
    if (lv === 2) for (const t of this.D.topics) if (t.ch === this.focus) { const L = this.label('t' + t.id, 'topic', { text: t.title, cls: 'h-' + HUE[t.ch], say: `主题 ${t.title}，${t.n} 个知识点` }), p = this.spot(t, L.h[0] * .7, L.h[1] + 8); if (p) badge(L, this.sx(p[0]), this.sy(p[1]), NUDGE); }

    if (lv === 3) {
      for (const n of this.D.nodes) { if (n.ch !== this.focus && !kin.has(n.id)) continue; const x = this.sx(n.x), y = this.sy(n.y), R = this.r * (n.core ? 1 : .72) + 1; if (x > -300 && x < W + 300 && y > -60 && y < H + 60) dots.push([x - R, y - R, x + R, y + R, n]); }
      if (n0) this.curves(n0, kin, hard, put, show);
      const T = dots.map(d => d[4]).filter(n => n !== n0), way = this.on_way = new Set(this.route?.stages.find(s => s.id === this.route.view)?.nodes), rank = n => (kin.has(n.id) ? 0 : way.has(n.id) ? 5 : n.core ? 10 : 20) - (this.live.has('p' + n.id) ? 4 : 0);
      T.sort((a, b) => rank(a) - rank(b));
      for (const n of T) this.pointAt(n, kin.has(n.id) ? 'kin' : n.core ? 'core' : 'norm', put, hard, dots, show);
    }
    if (lv > 1) for (const c of this.D.chapters) if (c.id !== this.focus) this.signpost(c, badge);
    this.halo(n0);
    if (this.hover && this.hover !== this.sel && !want.has('p' + this.hover)) this.on.tip(this.N.get(this.hover)); else this.on.tip(null);

    for (const L of this.live) if (!want.has(L)) { const q = this.labels.get(L); q.el.classList.remove('on'); q.el.setAttribute('tabindex', -1); q.gone = performance.now(); this.live.delete(L); (this.ghost ??= new Set()).add(q); }
    for (const [key, L] of want) { if (!this.live.has(key)) { this.live.add(key); this.ghost?.delete(L); L.el.style.display = ''; requestAnimationFrame(() => this.live.has(key) && L.el.classList.add('on')); L.el.setAttribute('tabindex', 0); } L.el.setAttribute('transform', `translate(${L.x.toFixed(1)},${L.y.toFixed(1)})`); }
    if (this.ghost?.size) { for (const q of this.ghost) if (performance.now() - q.gone > 200) { q.el.style.display = 'none'; this.ghost.delete(q); } if (this.ghost.size && !this.sweep) this.sweep = setTimeout(() => { this.sweep = 0; this.dirty = true; this.wake(); }, 230); }
  }
  /** 知识点名称：依次试右、下、左、上，尽量不压住别的圆点；放不下就不显示，悬停可见。 */
  pointAt(n, cls, put, hard, dots, show, must) {
    const key = 'p' + n.id, x = this.sx(n.x), y = this.sy(n.y), z = this.rem / 16; let L = this.labels.get(key);
    if (L && L.o.cls !== cls) { L.el.remove(); this.labels.delete(key); this.live.delete(key); this.ghost?.delete(L); L = null; }
    L ??= this.make(key, 'pt', { text: n.name, cls });
    const w = L.w, h = L.hh, g = this.route?.stages.some(s => s.node === n.id) ? 37 * z : cls === 'sel' ? 24 * z : this.on_way?.has(n.id) ? this.r + 9 * z : this.r * (n.core ? 1 : .72) + 6 * z, P = { r: [x + g, y - h / 2], b: [x - w / 2, y + g - 1], l: [x - g - w, y - h / 2], t: [x - w / 2, y - g - h + 1] };
    if (cls === 'sel') { delete P.b; delete P.t; }
    let best = null;
    for (const s of [...(L.side && this.live.has(key) ? [L.side] : []), 'r', 'b', 'l', 't']) {
      if (!P[s]) continue; const [a, b] = P[s], q = [a, b, a + w, b + h];
      if (hard.some(m => hit(q, m)) || put.some(m => hit(q, m, 3 * z))) continue;
      const c = dots.reduce((v, d) => v + (d[4] !== n && hit(q, d) ? 1 : 0), 0) + [...(this.wires || []), ...(this.track || [])].reduce((v, d) => v + (hit(q, d) ? .5 : 0), 0); if (!best || c < best[0] - (s === L.side ? 0 : .01)) best = [c, s, q]; if (!c) break;
    }
    if (!best && must) best = [0, 'r', [P.r[0], P.r[1], P.r[0] + w, P.r[1] + h]];
    if (!best || best[0] > 1.6 && cls !== 'kin' && !must) return;
    put.push(best[2]); L.b = best[2]; const [, s, q] = best;
    if (cls === 'sel') show(L, q[0], y); else show(L, s === 'r' ? q[0] : s === 'l' ? q[2] : x, (q[1] + q[3]) / 2, s);
  }
  /** 其他章只留一个章名作路标，放在它露出来的那部分中间。 */
  signpost(c, badge) {
    const p = this.spot(c, 50, 30); if (p) badge(this.label('s' + c.id, 'sign', { text: c.title, no: c.id, cls: 'h-' + HUE[c.id], say: `去第 ${c.id} 章 ${c.title}` }), this.sx(p[0]), this.sy(p[1]), [[0, 0], [0, -1], [0, 1], [0, -2], [0, 2], [-.6, 0], [.6, 0]]);
  }
  /** 名称放在区域中心；中心在视野外时，放在露出部分的中间，并尽量不跳动。 */
  spot(o, mx, my) {
    const [l, t, r, b] = this.open(), see = p => { const x = this.sx(p[0]), y = this.sy(p[1]); return x > l + mx && x < r - mx && y > t + my && y < b - my; };
    if (see(o.at)) { o.post = null; return o.at; } if (o.post && see(o.post)) return o.post;
    const V = this.samples[o.id].filter(see); if (!V.length) return o.post = null;
    const x = V.reduce((a, q) => a + q[0], 0) / V.length, y = V.reduce((a, q) => a + q[1], 0) / V.length; return o.post = V.reduce((a, q) => Math.hypot(q[0] - x, q[1] - y) < Math.hypot(a[0] - x, a[1] - y) ? q : a);
  }
  /** 当前知识点的关系。另一端在视野外时，在边上立路标，写明是哪一章。 */
  curves(n0, kin, hard, put, show) {
    const x = this.sx(n0.x), y = this.sy(n0.y), [l, t, r, b] = this.open(), z = this.rem / 16, out = []; this.wires = [];
    for (const [id, E] of kin) {
      const n = this.N.get(id), X = this.sx(n.x), Y = this.sy(n.y);
      E.forEach((e, i) => { const s = (i % 2 ? -.13 : .13) * (1 + (i >> 1)) * (e.from === n0.id ? 1 : -1), mx = (x + X) / 2 + (Y - y) * s, my = (y + Y) / 2 - (X - x) * s, at = u => [(1 - u) ** 2 * x + 2 * u * (1 - u) * mx + u * u * X, (1 - u) ** 2 * y + 2 * u * (1 - u) * my + u * u * Y];
        this.links.push({ e, d: `M${x.toFixed(1)},${y.toFixed(1)}Q${mx.toFixed(1)},${my.toFixed(1)} ${X.toFixed(1)},${Y.toFixed(1)}`, at, out: e.from === n0.id });
        let m = 1; for (let u = .04; u <= 1; u += .04) { const [a, c] = at(u); if (a < l + 12 || a > r - 12 || c < t + 12 || c > b - 12) { m = u; break; } if (u > .12 && u < .94) this.wires.push([a - 3, c - 3, a + 3, c + 3]); }
        this.links.at(-1).end = m; if (!i && m < 1) out.push({ n, e, p: at(Math.max(0, m - .04)) }); });
    }
    const order = { prerequisite: 0, uses: 1, contrasts: 2 }, R = [l + 8, t + 8, r - 8, b - 8]; out.sort((a, c) => (order[a.e.type] ?? 3) - (order[c.e.type] ?? 3));
    let left = 0; const near = [...kin.keys()].map(i => this.N.get(i)).map(n => [this.sx(n.x) - 14 * z, this.sy(n.y) - 14 * z, this.sx(n.x) + 14 * z, this.sy(n.y) + 14 * z]); this.kin = kin;
    for (const o of out) {
      const c = this.C.get(o.n.ch), far = o.n.ch !== n0.ch, A = Math.atan2(this.sy(o.n.y) - y, this.sx(o.n.x) - x), arrow = '→↘↓↙←↖↑↗'[(Math.round(A / (Math.PI / 4)) + 8) % 8], cross = far && WEST.has(o.n.ch) !== WEST.has(n0.ch);
      const L = this.label('x' + o.n.id, 'exit', { text: o.n.name, top: '' + (cross ? '过河：' : '') + (far ? c.title : '本章'), cls: 'h-' + HUE[o.n.ch], say: `${o.n.name}，在${c.title}，视野外` });
      const a0 = L.el.querySelector('.c'); if (L.arrow !== arrow) { a0.textContent = `${arrow} ${L.o.top}`; L.arrow = arrow; if (!L.grown) { L.grown = 1; const w = Math.max(L.h[0] * 2 - 2, width(`${arrow} ${L.o.top}`, 16 * z, 400) + 24 * z); if (w > L.h[0] * 2 - 2) { for (const q of L.el.querySelectorAll('rect')) { q.setAttribute('x', -w / 2); q.setAttribute('width', w); } for (const q of L.el.querySelectorAll('text')) q.setAttribute('x', -w / 2 + 12 * z); L.h[0] = L.h[2] = w / 2 + 1; } } }
      const px = clamp(o.p[0], R[0] + L.h[0], R[2] - L.h[2]), py = clamp(o.p[1], R[1] + L.h[1], R[3] - L.h[3]); let ok = false;
      for (let i = 0; i < 19 && !ok; i++) for (const [ux, uy] of [[0, 1], [1, 0]]) { const s = (i % 2 ? -1 : 1) * Math.ceil(i / 2) * 32 * z, a = clamp(px + ux * s, R[0] + L.h[0], R[2] - L.h[2]), d = clamp(py + uy * s, R[1] + L.h[1], R[3] - L.h[3]), q = [a - L.h[0], d - L.h[1], a + L.h[2], d + L.h[3]]; if (hard.some(m => hit(q, m)) || near.some(m => hit(q, m)) || put.some(m => hit(q, m, 5 * z))) continue; put.push(q); L.b = q; show(L, a, d); ok = true; break; }
      if (!ok) left++;
    }
    this.left = left;
  }
  halo(n0) {
    const A = this.links; while (this.rel.childNodes.length > A.length) this.rel.lastChild.remove(); while (this.rel.childNodes.length < A.length) this.rel.append(S('g', {}, S('path', { class: 'case' }), S('path'), S('path', { class: 'chev' })));
    A.forEach((a, i) => { const [p, q, c] = this.rel.childNodes[i].childNodes; p.setAttribute('d', a.d); q.setAttribute('d', a.d); q.setAttribute('class', 'r-' + a.e.type); this.rel.childNodes[i].setAttribute('class', this.strong && this.strong !== a.e.id ? 'dim' : ''); this.rel.childNodes[i].setAttribute('data-id', a.e.id);
      if (a.e.type === 'prerequisite') { const u = Math.min(.6, a.end * .62), [x, y] = a.at(u), [X, Y] = a.at(u + .02), g = Math.atan2(Y - y, X - x) * 180 / Math.PI + (a.out ? 0 : 180); c.setAttribute('d', 'M-4,-6.5L4,0L-4,6.5'); c.setAttribute('transform', `translate(${x.toFixed(1)},${y.toFixed(1)}) rotate(${g.toFixed(1)}) scale(${this.rem / 16})`); c.style.display = ''; } else c.style.display = 'none'; });
    const M = [], z = this.rem / 16; if (this.hover && this.hover !== this.sel) { const n = this.N.get(this.hover); M.push(['hov', n]); } if (n0) { if (this.level === 3) for (const id of this.kin?.keys() || []) M.push(['kn', this.N.get(id)]); if (!this.route?.stages.some(s => s.node === n0.id)) M.push(['pin', n0]); }
    if (this.route && this.level > 1) { const s = this.route.stages.find(s => s.id === this.route.view); for (const i of s?.nodes || []) if (i !== s.node) M.unshift(['rn', this.N.get(i)]); }
    this.mark.replaceChildren(...M.map(([c, n]) => S('g', { class: c + ' h-' + HUE[n.ch], transform: `translate(${this.sx(n.x).toFixed(1)},${this.sy(n.y).toFixed(1)}) scale(${z})` }, ...(c === 'pin' ? [S('circle', { r: 17, class: 'sh', cy: 2 }), S('circle', { r: 16, class: 'w' }), S('circle', { r: 11.5, class: 'c' })] : c === 'rn' ? [S('circle', { r: this.r / z + 5.5, class: 'o2' }), S('circle', { r: this.r / z + 5.5, class: 'o' })] : c === 'kn' ? [S('circle', { r: this.r / z + 1.5, class: 'o' })] : [S('circle', { r: this.r / z + 5, class: 'o' })]))));
  }

  // ---------------------------------------------------------------- 操作
  pick(x, y) {
    if (this.level === 1) return null; let best = null;
    for (const n of this.D.nodes) { const d = Math.hypot(this.sx(n.x) - x, this.sy(n.y) - y) + (n.ch === this.focus ? 0 : 4); if (d < 17 * this.rem / 16 && (!best || d < best[0])) best = [d, n]; }
    return best?.[1];
  }
  chapterAt(x, y) { const a = this.gx(x), b = this.gy(y); return this.D.chapters.find(c => inside(a, b, c.poly)); }
  bridgeAt(x, y) { if (this.level === 3) return; const a = this.gx(x), b = this.gy(y); return this.bridges.find(q => { const u = (a - q.x) * q.dx + (b - q.y) * q.dy, v = (a - q.x) * -q.dy + (b - q.y) * q.dx; return Math.abs(u) < q.L + q.w / 2 && Math.abs(v) < q.w / 2 + 3 / this.v.k; }); }
  goChapter(id) { this.held = null; this.fly(this.fit(this.C.get(id).box, 34, UP[0] * 1.1, UP[1] * .95)); }
  goTopic(id) { this.held = null; this.fly(this.fit(this.T.get(id).box, 26, UP[1] * 1.08, 9.5)); }
  goNode(id) { this.held = id; const n = this.N.get(id); this.fly(this.at(n.x, n.y, clamp(this.v.k, 7.2, 10))); }
  goHome() { this.fly(this.whole()); }
  /** 点选后只在圆点会被卡片挡住或不在视野里时才移动。 */
  reveal(id) { const n = this.N.get(id), x = this.sx(n.x), y = this.sy(n.y), [l, t, r, b] = this.open(), m = 110 * this.rem / 16; const dx = x < l + m ? x - l - m : x > r - m ? x - r + m : 0, dy = y < t + m ? y - t - m : y > b - m ? y - b + m : 0; if (dx || dy) this.fly({ k: this.v.k, x: this.v.x + dx / this.v.k, y: this.v.y + dy / this.v.k }); }
  select(id) { this.sel = this.held = id; this.wires = []; this.dirty = true; this.wake(); }
  act(key, x, y) {
    const t = key?.[0], id = key?.slice(1);
    if (t === 'c' || t === 's') return this.on.chapter(+id); if (t === 't') return this.on.topic(id); if (t === 'p') return this.on.node(id); if (t === 'x') return this.on.jump(id); if (t === 'f' || t === 'g') return this.on.flag(id); if (t === 'h') return this.on.back();
    const n = this.pick(x, y); if (n) return this.on.node(n.id);
    if (this.level === 1) { const c = this.chapterAt(x, y); if (c) this.on.chapter(c.id); } else this.on.blank();
  }
  bind() {
    const el = this.svg, P = new Map(); let d = null, pinch = null; const xy = e => { const r = this.box.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    el.addEventListener('wheel', e => { e.preventDefault(); let w = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1); w = clamp(w, -160, 160); this.zoomAt(...xy(e), Math.exp(-w * (e.ctrlKey ? .01 : .0021))); }, { passive: false });
    el.addEventListener('pointerdown', e => {
      if (e.button) return; const p = xy(e); P.set(e.pointerId, p); el.focus({ preventScroll: true }); this.moved = !!(this.anim || this.vel); this.busy = !!this.anim; if (!this.anim) this.stop();
      if (P.size === 2) { const [a, b] = [...P.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); d = null; } else d = { p, q: p, key: e.target.closest?.('.lb,.flag')?.dataset.key, hist: [[e.timeStamp, ...p]], on: false };
    });
    addEventListener('pointermove', e => {
      const p = xy(e);
      if (P.has(e.pointerId)) {
        P.set(e.pointerId, p);
        if (P.size === 2 && pinch) { const [a, b] = [...P.values()], n = Math.hypot(a[0] - b[0], a[1] - b[1]), x = (a[0] + b[0]) / 2, y = (a[1] + b[1]) / 2, k = clamp(this.v.k * n / pinch, this.min, KMAX), g = [this.gx(x), this.gy(y)]; pinch = n; this.held = null; this.interest = g; this.set({ k, x: g[0] - (x - this.W / 2) / k, y: g[1] - (y - this.H / 2) / k }); return; }
        if (d) { if (!d.on && Math.hypot(p[0] - d.p[0], p[1] - d.p[1]) > 4) { d.on = this.dragging = true; this.held = null; this.stop(); this.box.classList.add('drag'); this.setHover(null); } if (d.on) { this.set({ k: this.v.k, x: this.v.x - (p[0] - d.q[0]) / this.v.k, y: this.v.y - (p[1] - d.q[1]) / this.v.k }); d.q = p; d.hist.push([e.timeStamp, ...p]); while (d.hist.length > 2 && e.timeStamp - d.hist[0][0] > 90) d.hist.shift(); } }
      } else if (e.target.closest?.('#map') && e.pointerType !== 'touch' && !this.moving) { const key = e.target.closest('.lb,.flag')?.dataset.key; this.mouse = p; this.setHover(key?.[0] === 'p' ? key.slice(1) : key ? null : this.pick(...p)?.id ?? null, key); this.on.bridge(key || this.hover ? null : this.bridgeAt(...p), p); const c = this.level === 1 && !key && this.chapterAt(...p); this.box.classList.toggle('can', !!(this.hover || key || c)); this.warm(this.level === 1 ? key ? key[0] === 'c' ? +key.slice(1) : null : c?.id : null); } else if (!e.target.closest?.('#map')) this.setHover(null);
    });
    const up = e => {
      if (!P.delete(e.pointerId)) return; if (P.size) { pinch = null; const [q] = P.values(); d = { p: q, q, hist: [[e.timeStamp, ...q]], on: true }; return; }
      const o = d; d = null; pinch = null; this.box.classList.remove('drag'); this.dragging = false; if (!o || e.type === 'pointercancel') return;
      if (o.on) { const a = o.hist[0], b = o.hist.at(-1), dt = b[0] - a[0]; if (dt > 10 && e.timeStamp - b[0] < 60 && !this.still) { const w = [(b[1] - a[1]) / dt, (b[2] - a[2]) / dt]; if (Math.hypot(...w) > .15) { this.vel = w; } } this.wake(); return; }
      if (this.busy) return; this.act(o.key, ...o.p);
    };
    addEventListener('pointerup', up); addEventListener('pointercancel', up);
    el.addEventListener('dblclick', e => { e.preventDefault(); if (this.anim || e.target.closest('.lb,.flag') || this.level === 1) return; this.zoomAt(...xy(e), 1.9); });
    el.addEventListener('keydown', e => {
      const s = 110 / this.v.k, m = { ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, -s], ArrowDown: [0, s] }[e.key];
      if (m) { const b = this.goal || this.v; this.fly({ k: b.k, x: b.x + m[0], y: b.y + m[1] }); } else if (e.key === '+' || e.key === '=') this.zoomBy(1.5); else if (e.key === '-') this.zoomBy(1 / 1.5); else if (e.key === '0') this.goHome();
      else if ((e.key === 'Enter' || e.key === ' ') && e.target.closest('.lb,.flag')) this.act(e.target.closest('.lb,.flag').dataset.key); else return; e.preventDefault();
    });
    new ResizeObserver(() => { const r = this.box.getBoundingClientRect(); if (r.width !== this.W || r.height !== this.H) this.resize(); }).observe(this.box);
  }
  setHover(id) { if (id !== this.hover) { this.hover = id; this.dirty = true; this.wake(); } }
  warm(id) { if (id !== this.warmed) { this.parts[this.warmed]?.classList.remove('warm'); this.warmed = id; this.parts[id]?.classList.add('warm'); } }
}
