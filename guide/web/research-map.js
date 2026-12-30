// 把一份规划画在课程地图上。两幅图用同一取景范围，位置可以直接对照。
import { HUE, riverPath } from './map.js';
const NS = 'http://www.w3.org/2000/svg', S = (t, a = {}, ...c) => { const e = document.createElementNS(NS, t); for (const k in a) if (a[k] != null) e.setAttribute(k, a[k]); e.append(...c); return e; };
const inside = (x, y, R) => { let o = false; for (const r of R) for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [a, b] = r[i], [c, d] = r[j]; if (b > y !== d > y && x < (c - a) * (y - b) / (d - b) + a) o = !o; } return o; };
const ring = R => R.map(r => 'M' + r.map(p => p.join(',')).join('L') + 'Z').join('');

/** 各阶段在地图上的位置：取该段知识点中离它们中心最近的一个。 */
export const spots = (D, out) => { const N = D.N; return out.stages.map(s => { const P = s.node_ids.map(i => N.get(i)), x = P.reduce((a, p) => a + p.x, 0) / P.length, y = P.reduce((a, p) => a + p.y, 0) / P.length; const by = {}; for (const p of P) (by[p.ch] ||= []).push(p); const main = Object.values(by).sort((a, b) => b.length - a.length)[0], cx = main.reduce((a, p) => a + p.x, 0) / main.length, cy = main.reduce((a, p) => a + p.y, 0) / main.length; const n = main.reduce((a, p) => Math.hypot(p.x - cx, p.y - cy) < Math.hypot(a.x - cx, a.y - cy) ? p : a); return { x: n.x, y: n.y, id: n.id }; }); };
/** 包住若干份规划的取景框，按 ratio（宽比高）补齐。 */
export function frame(D, outs, ratio) {
  const P = outs.flatMap(o => spots(D, o)); let a = Math.min(...P.map(p => p.x)) - 95, b = Math.min(...P.map(p => p.y)) - 75, c = Math.max(...P.map(p => p.x)) + 95, d = Math.max(...P.map(p => p.y)) + 75, w = c - a, h = d - b;
  if (w / h < ratio) { const k = h * ratio - w; a -= k / 2; w += k; } else { const k = w / ratio - h; b -= k / 2; h += k; } return [a, b, w, h];
}
/** px 是图在屏幕上的宽度：据此定字号，窄屏上也看得清。 */
export function routeMap(D, out, side, box, on, px = 760) {
  const z = box[2] / Math.min(px, 900), R = 19 * z, T = spots(D, out), M = T.map(p => ({ ...p }));
  // 编号互相推开，另用细线指回原处
  for (let i = 0; i < 300; i++) for (let a = 0; a < M.length; a++) for (let b = a + 1; b < M.length; b++) { const p = M[a], q = M[b], d = Math.hypot(p.x - q.x, p.y - q.y) || .01, k = (R * 2.7 - d) / 2; if (k > 0) { const ux = d < .1 ? Math.cos(a + b) : (p.x - q.x) / d, uy = d < .1 ? Math.sin(a + b) : (p.y - q.y) / d; p.x += ux * k * .5; p.y += uy * k * .5; q.x -= ux * k * .5; q.y -= uy * k * .5; } }
  for (const p of M) { p.x = Math.max(box[0] + R * 1.5, Math.min(box[0] + box[2] - R * 1.5, p.x)); p.y = Math.max(box[1] + R * 1.5, Math.min(box[1] + box[3] - R * 1.5, p.y)); }
  let d = 'M' + [M[0].x, M[0].y]; for (let i = 0; i < M.length - 1; i++) { const a = M[Math.max(0, i - 1)], b = M[i], c = M[i + 1], f = M[Math.min(M.length - 1, i + 2)]; d += `C${b.x + (c.x - a.x) / 7},${b.y + (c.y - a.y) / 7} ${c.x - (f.x - b.x) / 7},${c.y - (f.y - b.y) / 7} ${c.x},${c.y}`; }
  const svg = S('svg', { viewBox: box.join(' '), class: 'rmap s' + side, role: 'img', 'aria-label': `方案 ${side} 的 ${out.stages.length} 个阶段在课程地图上的位置` });
  svg.append(S('path', { d: ring(D.land), class: 'land' }), ...D.chapters.map(c => S('path', { d: ring(c.poly), class: `area h-${HUE[c.id]}` })), S('path', { d: riverPath(D.river), class: 'river' }));
  const free = c => [0, 34, -34, 62, -62].flatMap(y => [0, 45, -45].map(x => [c.at[0] + x * z * 1.6, c.at[1] + y * z * 1.6])).filter((p, i) => !i || inside(p[0], p[1], c.poly)).map((p, i) => [...p, Math.min(R * 1.9, ...M.map(m => Math.hypot(Math.max(0, Math.abs(m.x - p[0]) - c.title.length * 8.5 * z), m.y - p[1]))) - i * z * 1.2]).reduce((a, b) => b[2] > a[2] + 1 ? b : a);
  for (const c of D.chapters) { const [x, y] = free(c), t = S('text', { x, y, class: 'cn h-' + HUE[c.id], 'font-size': 17 * z, 'stroke-width': 4 * z }); t.textContent = c.title; svg.append(t); }
  svg.append(S('path', { d, class: 'line case', 'stroke-width': 9 * z }), S('path', { d, class: 'line', 'stroke-width': 4.6 * z, 'stroke-dasharray': side === 'B' ? `${11 * z} ${8 * z}` : null }));
  M.forEach((p, i) => {
    const st = i + 1 === out.start_stage, g = S('g', { class: 'mk' + (st ? ' st' : ''), 'data-k': i + 1, tabindex: 0, role: 'button', 'aria-label': `第 ${i + 1} 段 ${out.stages[i].title}` });
    if (Math.hypot(p.x - T[i].x, p.y - T[i].y) > R * .8) g.append(S('path', { d: `M${T[i].x},${T[i].y}L${p.x},${p.y}`, class: 'lead', 'stroke-width': 1.6 * z }), S('circle', { cx: T[i].x, cy: T[i].y, r: 4 * z, class: 'tip' }));
    if (st) g.append(shape(side, p, R * 1.42, 'halo', z)); g.append(shape(side, p, R, 'dk', z)); const t = S('text', { x: p.x, y: p.y, dy: '.35em', 'font-size': 21 * z }); t.textContent = i + 1; g.append(t); if (on) { g.addEventListener('click', () => on(i + 1)); g.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); on(i + 1); } }); } svg.append(g);
  });
  return svg;
}
/** A 用圆，B 用方，不只靠颜色区分。 */
const shape = (side, p, r, c, z) => side === 'B' ? S('rect', { x: p.x - r * .92, y: p.y - r * .92, width: r * 1.84, height: r * 1.84, rx: r * .34, class: c, 'stroke-width': 3 * z }) : S('circle', { cx: p.x, cy: p.y, r, class: c, 'stroke-width': 3 * z });
const short = (s, w) => { const n = Math.floor(w / 20); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
/** 两份规划的阶段连线：共同的知识点越多，线越粗；交叉表示先后不同。 */
export function weave(a, b, on, W = 1000) {
  const H = Math.max(a.stages.length, b.stages.length) * 58 + 8, C = Math.round(W * .39), y = i => 33 + i * 58, svg = S('svg', { viewBox: `0 0 ${W} ${H}`, class: 'weave', role: 'img', 'aria-label': '两份规划的阶段对应关系' });
  const F = o => { const P = new Map(); o.stages.forEach((s, i) => s.node_ids.forEach(n => P.has(n) || P.set(n, i))); return P; }, PA = F(a), PB = F(b), L = new Map(); for (const [n, i] of PA) if (PB.has(n)) { const k = i + '-' + PB.get(n); L.has(k) || L.set(k, { i, j: PB.get(n), n: [] }); L.get(k).n.push(n); }
  for (const l of [...L.values()].sort((p, q) => q.n.length - p.n.length)) { const g = S('g', { class: 'lk', tabindex: 0, role: 'button', 'aria-label': `方案 A 第 ${l.i + 1} 段与方案 B 第 ${l.j + 1} 段有 ${l.n.length} 个共同知识点` }), d = `M${C},${y(l.i)}C${W / 2 - 20},${y(l.i)} ${W / 2 + 20},${y(l.j)} ${W - C},${y(l.j)}`; g.append(S('path', { d, 'stroke-width': 24, class: 'hit' }), S('path', { d, 'stroke-width': 2 + l.n.length * 2, class: 'st' })); g.addEventListener('click', () => on(l, g)); g.addEventListener('keydown', e => e.key === 'Enter' && on(l, g)); svg.append(g); }
  [[a, 'A', 0], [b, 'B', W - C]].forEach(([o, s, x]) => o.stages.forEach((q, i) => { const r = S('g', { class: 'bx s' + s + (i + 1 === o.start_stage ? ' st' : '') }), P = s === 'A' ? PA : PB, Q = s === 'A' ? PB : PA, own = [...P].filter(([n, k]) => k === i && !Q.has(n)).length; r.append(S('rect', { x: x + 1, y: y(i) - 24, width: C - 2, height: 48, rx: 9 }), shape(s, { x: x + 28, y: y(i) }, 15, 'dk', .6)); const n = S('text', { x: x + 28, y: y(i), dy: '.35em', class: 'no' }), t = S('text', { x: x + 54, y: y(i), dy: '.35em' }), u = S('text', { x: x + C - 12, y: y(i), dy: '.35em', class: 'own' }); n.textContent = i + 1; t.textContent = short(q.title, C - 66 - (own ? 62 : 0)); u.textContent = own ? `独有 ${own}` : ''; r.append(n, t, u); svg.append(r); }));
  return svg;
}
