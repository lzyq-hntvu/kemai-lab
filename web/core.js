// 基础：DOM 构造、接口调用、追踪抽屉、通用组件与图表
export function h(sel, a, ...kids) {
  const [t, ...cls] = sel.split('.'), e = document.createElement(t || 'div');
  if (cls.length) e.className = cls.join(' ');
  if (a === null || typeof a !== 'object' || a.nodeType || Array.isArray(a)) { kids.unshift(a); a = {}; }
  for (const [k, v] of Object.entries(a)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v;
    else if (k in e && !['list', 'form', 'type'].includes(k)) e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  add(e, kids);
  return e;
}
export function add(e, kids) { for (const c of [kids].flat(9)) if (c != null && c !== false) e.append(c.nodeType ? c : String(c)); return e; }
export const put = (e, ...k) => { e.replaceChildren(); return add(e, k); };
const NS = 'http://www.w3.org/2000/svg';
export function s(t, a = {}, ...k) { const e = document.createElementNS(NS, t); for (const [n, v] of Object.entries(a)) n.startsWith('on') ? e.addEventListener(n.slice(2), v) : v != null && e.setAttribute(n, v); for (const c of k.flat(9)) e.append(c.nodeType ? c : String(c)); return e; }

// ---------- 接口与机制追踪 ----------
export const store = { traces: [], onTrace() {}, get cur() { return sessionStorage.cur || ''; }, set cur(v) { sessionStorage.cur = v; } };
export async function api(name, args = {}, quiet) {
  let r, j;
  try { r = await fetch('/api/' + name, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(args) }); j = await r.json(); }
  catch { toast('连接不上本地服务，请确认 python run.py 仍在运行', 1); throw new Error('offline'); }
  if (!r.ok) { toast(j.error || '操作失败', 1); throw new Error(j.error); }
  if (j.trace && !quiet) { store.traces.unshift({ ...j.trace, ms: j._ms }); store.traces.length = Math.min(store.traces.length, 30); store.onTrace(); }
  return j;
}
let tt;
export function toast(m, bad) { document.querySelector('.toast')?.remove(); const e = h('div.toast' + (bad ? '.e' : ''), { role: 'status' }, m); document.body.append(e); clearTimeout(tt); tt = setTimeout(() => e.remove(), bad ? 6000 : 2600); }
export async function busy(btn, f) { const o = btn.textContent; btn.disabled = true; btn.textContent = '运行中…'; try { return await f(); } catch (e) { if (!e.message) throw e; console.warn(e.message); } finally { btn.disabled = false; btn.textContent = o; } }

// ---------- 组件 ----------
const KT = { 复现: ['r', '原系统行为复现：有实测证据'], 推断: ['i', '推断性实现：基于现有证据的可能实现'], 创新: ['n', '自主创新实现：本项目新增'] };
export const kind = k => h('span.k.' + KT[k][0], { title: KT[k][1] }, k);
export const st = (t, c = '') => h('span.st' + (c ? '.' + c : ''), { good: '✓ ', warn: '! ', crit: '× ' }[c] || '', t);
export const G = t => ['', '知识图谱', '问题图谱', '能力图谱'][t];
export const head = (t, d, ...k) => h('div.hd', h('div.row.sb', h('h1', t), h('div.row', k)), d && h('p', d));
export const btn = (t, f, c = '') => h('button.b' + (c ? '.' + c : ''), { type: 'button', onclick: e => { const r = f(e); if (r?.then) busy(e.currentTarget, () => r); } }, t);
export const lk = (t, f) => h('button.t', { type: 'button', onclick: f }, t);
export function seg(opts, val, on) {
  const e = h('div.seg', { role: 'group' }), draw = v => put(e, opts.map(([k, t]) => h('button', { type: 'button', 'aria-pressed': String(k === v), onclick() { draw(k); on(k); } }, t)));
  draw(val); return e;
}
export function tabs(defs, first) {
  const bar = h('div.tabs', { role: 'tablist' }), body = h('div.stack.l'), cache = {};
  const go = async k => {
    put(bar, defs.map(([i, t]) => h('button', { type: 'button', role: 'tab', 'aria-selected': String(i === k), onclick: () => go(i) }, t)));
    if (!cache[k]) { cache[k] = h('div.stack.l'); put(body, cache[k]); await defs.find(d => d[0] === k)[2](cache[k]); } else put(body, cache[k]);
  };
  go(first || defs[0][0]); return h('div.stack.l', bar, body);
}
const dark = () => document.documentElement.dataset.t === 'dark';
const heat = v => v == null ? '' : `background:var(--s${v >= 99.95 ? 4 : v >= 75 ? 3 : v >= 40 ? 2 : v > 0 ? 1 : 0});color:${dark() ? (v >= 75 ? '#10161d' : 'var(--ink)') : v >= 99.95 ? '#fff' : 'var(--ink)'}`;
export function table(cols, rows, o = {}) {
  const num = cols.map((_, i) => rows.length > 0 && rows.every(r => r[i] == null || typeof r[i] === 'number') && rows.some(r => typeof r[i] === 'number'));
  const cap = o.max || 400;
  return h('div.tw' + (o.scroll ? '.sc' : ''), h('table', h('thead', h('tr', cols.map((c, i) => h('th' + (num[i] && !o.heat ? '.n' : ''), { style: o.heat && i > 1 ? 'white-space:normal;text-align:center;max-width:9em' : '' }, c)))),
    h('tbody', rows.slice(0, cap).map((r, ri) => h('tr' + (o.on ? '.cl' : ''), { onclick: o.on && (() => o.on(ri)), tabIndex: o.on ? 0 : -1, onkeydown: o.on && (e => e.key === 'Enter' && o.on(ri)) },
      r.map((v, i) => o.heat && (typeof v === 'number' || v == null) ? h('td.ht', { style: heat(v) }, v == null ? '不适用' : v) : h('td' + (num[i] ? '.n' : ''), v == null ? '' : typeof v === 'number' ? v.toLocaleString() : v))))),
    rows.length > cap && h('caption', { style: 'caption-side:bottom;text-align:left;color:var(--ink2);padding-top:6px' }, `仅显示前 ${cap} 行，共 ${rows.length} 行`)));
}
export function picker(type, on, ph = '搜索知识点', val = '') {
  const ul = h('ul', { hidden: true }), inp = h('input', { type: 'search', placeholder: ph, value: val, autocomplete: 'off', 'aria-label': ph });
  let t, L = [], k = 0;
  const show = () => { ul.hidden = !L.length; put(ul, L.map((r, i) => h('li' + (i === k ? '.on' : ''), { onmousedown: e => { e.preventDefault(); sel(r); } }, r.name, h('span', r.par || '')))); };
  const sel = r => { inp.value = r.name; L = []; show(); on(r); };
  const go = async () => { L = (await api('search', { q: inp.value, type }, 1)).rows; k = 0; show(); };
  inp.oninput = () => { clearTimeout(t); t = setTimeout(go, 130); }; inp.onfocus = () => { inp.select(); go(); }; inp.onblur = () => { L = []; show(); };
  inp.onkeydown = e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); k = Math.max(0, Math.min(L.length - 1, k + (e.key === 'ArrowDown' ? 1 : -1))); show(); } if (e.key === 'Enter' && L[k]) { e.preventDefault(); sel(L[k]); } };
  const e = h('div.pick.grow', inp, ul); e.set = n => { inp.value = n; }; return e;
}
export async function current() {   // 当前关注的知识点（跨页面共用）
  const f = async n => (await api('search', { q: n, type: 1 }, 1)).rows.find(r => r.name === n);
  if (store.cur) { const r = await f(store.cur); if (r) return r; }
  return await f('深度优先搜索') || (await api('search', { q: '', type: 1 }, 1)).rows[0];
}
export const nq = (o) => { // 题目
  const { q, on, del } = o;
  const ans = h('div.stack', { hidden: true }, h('blockquote', h('strong', '答案　'), q.answer || '（无）'), q.analysis && h('p.mut.sm', q.analysis));
  return h('div.q', h('div.row.sm.mut', h('span', q.type), h('span', '难度 ' + q.difficulty), h('span', q.origin)), h('div', q.stem),
    q.options.length > 0 && h('ol', { type: 'A', style: 'margin:0;padding-left:1.7em' }, q.options.map(x => h('li', x))),
    h('div.chips', q.labels.map(l => h('span.chip' + (l.is_free ? '' : '.t' + l.type) + (l.live || l.is_free ? '' : '.off'), { title: l.is_free ? '其他标签' : G(l.type), style: 'cursor:default' }, l.name, !l.live && !l.is_free && '（孤儿）'))),
    h('div.row', lk('看答案', () => { ans.hidden = !ans.hidden; }), on, del), ans);
};
export const DOTS = ['--s0', '--s1', '--s2', '--s3', '--s4'];
export function dotmap(nodes, val, on, cur) {   // 946 个知识点的点阵：每章一块，每模块一行
  const kids = {}; nodes.forEach(n => (kids[n.par] ??= []).push(n));
  const all = n => [n, ...(kids[n.id] || []).flatMap(all)];
  const dot = n => { const [c, t] = val(n); return h('b' + (n.id === cur ? '.cur' : ''), { style: `background:var(${c})`, 'data-id': n.id, onclick: () => on(n), ...tipOn(() => [h('strong', n.name), h('div.mut', t)]) }); };
  return h('div.dm', (kids['0'] || []).map(c => h('section', h('h3', { title: c.name }, c.name), h('div.m', dot(c)), (kids[c.id] || []).map(m => h('div.m', all(m).map(dot))))));
}
// ---------- 提示 ----------
let tip;
export const tipOn = f => ({
  onmousemove(e) { if (!tip) { tip = h('div.tip'); document.body.append(tip); } put(tip, f()); const w = tip.offsetWidth, H = tip.offsetHeight; tip.style.left = Math.min(innerWidth - w - 8, e.clientX + 13) + 'px'; tip.style.top = (e.clientY + H + 22 > innerHeight ? e.clientY - H - 10 : e.clientY + 15) + 'px'; },
  onmouseleave() { tip?.remove(); tip = null; } });
export const clearTip = () => { tip?.remove(); tip = null; };

// ---------- 图表 ----------
const PAL = ['--c1', '--c2', '--c3', '--c4', '--c5'];
const nice = m => { const p = 10 ** Math.floor(Math.log10(m || 1)); return [1, 1.5, 2, 3, 4, 5, 6, 8, 10].map(x => x * p).find(x => x >= m - 1e-9) || m; };
const fmt = v => v == null ? '无' : Math.abs(v) >= 1000 ? Math.round(v).toLocaleString() : String(+(+v).toFixed(2));
const short = t => t.replace(/（.*$/, '');
const tw = t => [...String(t)].reduce((a, c) => a + (c.charCodeAt(0) > 255 ? 12 : 6.6), 0);
export function chart(c) {
  const box = h('div.stack', h('h3', c.title + (c.unit ? `（${c.unit}）` : '')));
  if (c.series.length > 1) box.append(h('div.lg', c.series.map((x, i) => h('span', h('i', { style: `background:var(${PAL[i]})` }), x.name))));
  const host = h('div', { style: 'min-width:0' }); box.append(host);
  const all = c.series.flatMap(x => x.values).filter(v => v != null), lo = Math.min(0, ...all), W0 = () => Math.max(320, host.clientWidth || 640);
  const draw = () => {
    const W = W0(), n = c.x.length, k = c.series.length; let g;
    const mx = c.unit === '%' && lo === 0 ? (Math.max(...all) > 60 ? 100 : nice(Math.max(...all))) : nice(Math.max(...all)), mn = lo < 0 ? -nice(-lo) : (c.ymin || 0);
    const tick = [0, .25, .5, .75, 1].map(t => mn + t * (mx - mn));
    const tipf = (i, j) => tipOn(() => [h('strong', c.x[i]), (j == null ? c.series.map((_, q) => q) : [j]).map(q => h('div', h('span', { style: `display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px;background:var(${PAL[q]})` }), k > 1 ? c.series[q].name + '：' : '', fmt(c.series[q].values[i]), c.unit === '%' ? '%' : c.unit ? ' ' + c.unit : ''))]);
    if (c.type === 'bar' && (c.horizontal || c.x.some(t => tw(t) > (W - 60) / n))) {
      const L = Math.min(W * .4, Math.max(...c.x.map(tw)) + 12), bh = k > 1 ? 11 : 15, gh = k * (bh + 2) + 13, H = n * gh + 26, R = 52, X = v => L + (v - mn) / (mx - mn) * (W - L - R);
      g = s('svg', { width: W, height: H, role: 'img', 'aria-label': c.title }, tick.map(t => [s('line', { x1: X(t), x2: X(t), y1: 0, y2: H - 22, stroke: 'var(--grid)' }), s('text', { x: X(t), y: H - 6, 'text-anchor': 'middle' }, fmt(t))]),
        c.x.map((t, i) => { let q = t; while (tw(q) > L - 10) q = q.slice(0, -2) + '…'; return [s('text', { x: L - 8, y: i * gh + (gh - 13) / 2 + 9, 'text-anchor': 'end' }, q, s('title', {}, t)), c.series.map((x, j) => { const v = x.values[i]; if (v == null) return []; const a = X(Math.min(0, v)), w = Math.max(1.5, X(Math.max(0, v)) - a), y = i * gh + 5 + j * (bh + 2); return [s('path', { d: v >= 0 ? `M${a} ${y}h${Math.max(0, w - 3)}q3 0 3 3v${bh - 6}q0 3 -3 3h${-Math.max(0, w - 3)}z` : `M${a + w} ${y}h${-Math.max(0, w - 3)}q-3 0 -3 3v${bh - 6}q0 3 3 3h${Math.max(0, w - 3)}z`, fill: `var(${PAL[j]})` }), s('text', { class: 'v', x: v >= 0 ? a + w + 5 : a - 5, y: y + bh - 1.5, 'text-anchor': v >= 0 ? 'start' : 'end', style: k > 1 ? 'font-size:11px' : '' }, fmt(v)), s('rect', { x: L, y: y - 1, width: W - L, height: bh + 2, fill: 'transparent', ...tipf(i, j) })]; })]; }));
    } else if (c.type === 'bar') {
      const L = 42, H = 236, B = 26, T = 16, gw = (W - L) / n, bw = Math.min(k > 1 ? 24 : 38, (gw - 14) / k - 2), Y = v => T + (mx - v) / (mx - mn) * (H - B - T);
      g = s('svg', { width: W, height: H, role: 'img', 'aria-label': c.title }, tick.map(t => [s('line', { x1: L, x2: W, y1: Y(t), y2: Y(t), stroke: 'var(--grid)' }), s('text', { x: L - 7, y: Y(t) + 4, 'text-anchor': 'end' }, fmt(t))]),
        c.x.map((t, i) => { const x0 = L + gw * i + (gw - k * (bw + 2)) / 2; return [s('text', { x: L + gw * (i + .5), y: H - 7, 'text-anchor': 'middle' }, t), c.series.map((x, j) => { const v = x.values[i]; if (v == null) return []; const a = Y(Math.max(0, v)), b = Y(Math.min(0, v)), q = Math.min(3, (b - a) / 2), X = x0 + j * (bw + 2); return [s('path', { d: v >= 0 ? `M${X} ${b}V${a + q}q0 ${-q} ${q} ${-q}h${bw - 2 * q}q${q} 0 ${q} ${q}V${b}z` : `M${X} ${a}V${b - q}q0 ${q} ${q} ${q}h${bw - 2 * q}q${q} 0 ${q} ${-q}V${a}z`, fill: `var(${PAL[j]})` }), bw > 21 && s('text', { class: 'v', x: X + bw / 2, y: v >= 0 ? a - 5 : b + 13, 'text-anchor': 'middle', style: 'font-size:11px' }, fmt(v))].filter(Boolean); }), s('rect', { x: L + gw * i, y: T, width: gw, height: H - B - T, fill: 'transparent', ...tipf(i) })]; }),
        s('line', { x1: L, x2: W, y1: Y(Math.max(0, mn)), y2: Y(Math.max(0, mn)), stroke: 'var(--axis)' }));
    } else {
      const L = 46, H = 262, B = c.xlabel ? 44 : 26, T = 14, R = k <= 4 ? Math.min(150, Math.max(...c.series.map(x => tw(short(x.name)))) + 14) : 14, X = i => L + (n < 2 ? 0 : i / (n - 1) * (W - L - R)), Y = v => T + (mx - v) / (mx - mn) * (H - B - T), every = Math.ceil(n / Math.max(2, (W - L - R) / 46));
      const ends = c.series.map((x, j) => ({ j, y: Y(x.values.at(-1)) })).sort((a, b) => a.y - b.y); ends.forEach((e, i) => { if (i && e.y - ends[i - 1].y < 14) e.y = ends[i - 1].y + 14; });
      const cr = s('line', { y1: T, y2: H - B, stroke: 'var(--axis)', visibility: 'hidden' });
      g = s('svg', { width: W, height: H, role: 'img', 'aria-label': c.title }, tick.map(t => [s('line', { x1: L, x2: W - R, y1: Y(t), y2: Y(t), stroke: 'var(--grid)' }), s('text', { x: L - 7, y: Y(t) + 4, 'text-anchor': 'end' }, fmt(t))]),
        c.x.map((t, i) => i % every ? [] : s('text', { x: X(i), y: H - B + 17, 'text-anchor': 'middle' }, t)), c.xlabel ? s('text', { x: L + (W - L - R) / 2, y: H - 5, 'text-anchor': 'middle' }, c.xlabel) : [], cr,
        c.series.map((x, j) => [s('path', { d: x.values.map((v, i) => (i ? 'L' : 'M') + X(i) + ' ' + Y(v)).join(''), fill: 'none', stroke: `var(${PAL[j]})`, 'stroke-width': 2, 'stroke-linejoin': 'round' }), n < 12 ? x.values.map((v, i) => s('circle', { cx: X(i), cy: Y(v), r: 4, fill: `var(${PAL[j]})`, stroke: 'var(--sf)', 'stroke-width': 2 })) : []]),
        k > 1 && k <= 4 ? ends.map(e => s('text', { x: W - R + 9, y: e.y + 4 }, short(c.series[e.j].name))) : [],
        c.x.map((_, i) => { const t = tipf(i); return s('rect', { x: X(i) - (W - L - R) / Math.max(1, n - 1) / 2, y: T, width: (W - L - R) / Math.max(1, n - 1), height: H - B - T, fill: 'transparent', onmousemove(e) { t.onmousemove(e); cr.setAttribute('x1', X(i)); cr.setAttribute('x2', X(i)); cr.setAttribute('visibility', 'visible'); }, onmouseleave() { t.onmouseleave(); cr.setAttribute('visibility', 'hidden'); } }); }));
    }
    put(host, g);
  };
  let w = 0; new ResizeObserver(() => { const n = host.clientWidth; if (n && Math.abs(n - w) > 3) { w = n; draw(); } }).observe(host);
  return box;
}
export function save(name, data, type = 'text/csv') { const u = URL.createObjectURL(data instanceof Blob ? data : new Blob([data], { type })); h('a', { href: u, download: name }).click(); setTimeout(() => URL.revokeObjectURL(u), 2000); }
export const csv = (cols, rows) => '\ufeff' + [cols, ...rows].map(r => r.map(v => { v = v == null ? '' : String(v); if (/^[=+@]/.test(v)) v = "'" + v; return /[",\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v; }).join(',')).join('\n');
