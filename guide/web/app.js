// 课程地图页：面板、卡片、查找与地址。地图本身在 map.js。
import { CourseMap, HUE, KMAX, riverPath } from './map.js';
const $ = s => document.querySelector(s), stage = $('#stage'), card = $('#card'), tip = $('#tip');
const h = (t, a, ...c) => { const [n, ...k] = t.split('.'), e = document.createElement(n || 'div'); if (k.length) e.className = k.join(' '); for (const x in a || {}) x.startsWith('on') ? e.addEventListener(x.slice(2), a[x]) : a[x] != null && e.setAttribute(x, a[x]); e.append(...c.flat(9).filter(x => x != null && x !== false)); return e; };
const GROUPS = [['基本概念', [1]], ['线性结构', [2, 3, 4, 5]], ['树和图', [6, 7]], ['查找与排序', [9, 10, 11]], ['存储与文件', [8, 12]]];
const TYPE = { concept: '概念', algorithm: '算法', structure: '结构', method: '方法', theorem: '性质与定理', application: '应用' }, REL = { prerequisite: '先修', uses: '用到', contrasts: '对比', is_a: '属于', applies_to: '应用于', implements: '实现', derives: '推出' };
const LEVEL = ['', '全景', '局部', '近景'];
let D, M, env = {}, chapter = null, boot = true;

function fail(e) { $('#fail').replaceChildren(h('div', null, h('h2', null, e.error || '地图没有载入'), h('ul', null, (e.problems || ['请确认课脉仍在运行，然后刷新页面。']).map(p => h('li', null, p))))); $('#fail').hidden = false; }

// ---------------------------------------------------------------- 布局
function layout() {
  if (!M && !D) return; const s = stage.getBoundingClientRect(), rem = parseFloat(getComputedStyle(document.documentElement).fontSize), open = !card.hidden, w = open ? card.offsetWidth : 0, m = M || this;
  stage.style.setProperty('--card', open ? '29rem' : '0rem');
  m.pad = { l: 0, r: w, t: 0, b: 0 }; m.homePad = { l: 20.6 * rem, r: w + (open ? 1 : 6) * rem };
  m.walls = [...document.querySelectorAll('[data-occlude]:not(.off):not([hidden])')].filter(e => e !== card).map(e => { const r = e.getBoundingClientRect(); return [r.left - s.left, r.top - s.top, r.right - s.left, r.bottom - s.top]; });
}
// 工具栏随卡片滑动，停稳后再量一次
$('#tools').addEventListener('transitionend', () => { layout(); M.dirty = true; M.wake(); });

function level(n) { for (const e of document.querySelectorAll('[data-at]')) e.classList.toggle('off', !e.dataset.at.includes(n)); $('#lv').textContent = LEVEL[n]; queueMicrotask(() => { if (M) { layout(); M.dirty = true; M.wake(); zoomHint(); } }); }

function crumb(f, t) {
  const sel = M?.sel && M.N.get(M.sel), P = [[D.course.replace(/（.*/, ''), () => M.goHome()]]; if (f) P.push([M.C.get(f).title, () => M.goChapter(f)]); if (t) P.push([M.T.get(t).title, () => M.goTopic(t)]);
  $('#crumb').replaceChildren(...(f ? P.flatMap(([n, go], i) => [i ? h('span', { 'aria-hidden': 'true' }, '›') : '', h('button', { onclick: go }, n)]) : [h('small', null, '现在'), h('em', null, '整门课程')]).filter(Boolean)); void sel;
  queueMicrotask(() => { if (M) { layout(); M.dirty = true; M.wake(); } });
}

// ---------------------------------------------------------------- 小地图
let frame, me;
function mini() {
  const ring = R => R.map(r => 'M' + r.map(p => p.join(',')).join('L') + 'Z').join(''), b = $('#mini');
  b.innerHTML = `<svg viewBox="-20 -8 1140 616" preserveAspectRatio="xMidYMid meet"><path d="${ring(D.land)}" fill="#fff"/>${D.chapters.map(c => `<path class="area h-${HUE[c.id]}" d="${ring(c.poly)}"/>`).join('')}<path class="river" d="${riverPath(D.river)}"/><rect class="fr" rx="3"/><circle class="me" r="17"/></svg>`;
  frame = b.querySelector('.fr'); me = b.querySelector('.me');
  const go = e => { const m = b.firstChild.getScreenCTM().inverse(), p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m); return p; };
  b.addEventListener('pointerdown', e => { b.setPointerCapture(e.pointerId); const p = go(e); M.fly(M.at(p.x, p.y, M.v.k)); });
  b.addEventListener('pointermove', e => { if (b.hasPointerCapture(e.pointerId) && e.buttons) { const p = go(e); M.stop(); M.held = null; M.interest = [p.x, p.y]; M.set(M.at(p.x, p.y, M.v.k)); } });
}
function view(m) {
  const [l, t, r, b] = m.open(), x = m.gx(l), y = m.gy(t); for (const [k, v] of Object.entries({ x, y, width: m.gx(r) - x, height: m.gy(b) - y })) frame.setAttribute(k, v.toFixed(2));
  const n = m.sel && m.N.get(m.sel); me.style.display = n ? '' : 'none'; if (n) { me.setAttribute('cx', n.x); me.setAttribute('cy', n.y); }
}
function zoomHint() { $('#in').disabled = M.v.k > KMAX * .995; $('#out').disabled = $('#home').disabled = M.isHome(); }

// ---------------------------------------------------------------- 地址：记住位置与所选，后退可用
const hash = () => { const v = M.v, q = [`at=${v.x.toFixed(1)},${v.y.toFixed(1)},${v.k.toFixed(3)}`]; if (M.isHome()) q.length = 0; if (M.sel) q.push('n=' + M.sel); else if (chapter) q.push('c=' + chapter); return '#/map' + (q.length ? '?' + q.join('&') : ''); };
const save = push => { const u = hash(); if (u !== location.hash) history[push ? 'pushState' : 'replaceState'](null, '', u); };
function restore(first) {
  const q = new URLSearchParams(location.hash.split('?')[1] || ''), n = q.get('n'), c = +q.get('c'), at = (q.get('at') || '').split(',').map(Number);
  if (M.N.has(n)) openNode(n, true); else if (M.C.has(c)) openChapter(c, true); else shut(true);
  const v = at.length === 3 && at.every(Number.isFinite) ? { x: at[0], y: at[1], k: at[2] } : M.whole(); if (first) { M.interest = [M.gx((M.W - M.pad.r) / 2, v), M.gy(M.H / 2, v)]; M.set(v); if (!at[2]) M.set(M.whole()); } else M.fly(v);
}

// ---------------------------------------------------------------- 卡片
const show = (...c) => { const was = card.hidden; card.replaceChildren(h('button.x', { 'aria-label': '关闭', onclick: () => shut() }, '×'), ...c.filter(Boolean)); card.hidden = false; card.scrollTop = 0; if (was) M.relayout(); else layout(); };
function shut(quiet) { if (!card.hidden) { card.hidden = true; M.relayout(); } chapter = null; M.strong = null; M.select(null); if (!quiet) save(true); }
const cite = s => h('button', { onclick: () => book(s), title: '看教材原页' }, `教材 P${s.pg}，${s.sec} 节`);
const where = s => env.pages ? cite(s) : `教材 P${s.pg}，${s.sec} 节`;
function book(s) { const d = $('#book'); d.querySelector('h2').textContent = `《${D.book}》P${s.pg}`; const g = d.querySelector('.pg'), i = h('img', { src: `${env.pages}${s.pdf}.png`, alt: `教材第 ${s.pg} 页` }); i.onerror = () => g.replaceChildren(h('p', null, '这一页暂时无法显示，请按页码翻看教材。')); i.onload = () => g.querySelector('i')?.scrollIntoView({ block: 'center' }); g.replaceChildren(i, ...s.box.map(b => h('i', { style: `left:${b[0] * 100}%;top:${b[1] * 100}%;width:${(b[2] - b[0]) * 100}%;height:${(b[3] - b[1]) * 100}%` }))); d.showModal(); }

const checked = e => e.by === 'agreed' ? '盲审与原判断一致' + (e.was ? `，类型由“${REL[e.was]}”改为“${REL[e.type]}”` : '') : e.was ? `盲审有异议，仲裁后由“${REL[e.was]}”改为“${REL[e.type]}”` : '盲审有异议，仲裁后维持原判断';
function item(e, id) {
  const n = M.N.get(id), a = M.N.get(e.from), b = M.N.get(e.to), box = h('div.it', { 'data-edge': e.id, onmouseenter: () => { M.strong = e.id; M.dirty = true; M.wake(); }, onmouseleave: () => { M.strong = null; M.dirty = true; M.wake(); } });
  const ex = h('button.ex', { 'aria-expanded': 'false', onclick: () => { const o = box.classList.toggle('open'); ex.setAttribute('aria-expanded', o); ex.textContent = o ? '收起' : '来源'; if (!o) return box.lastChild.remove(); box.append(h('dl', null, Object.entries({ 编号: e.id, 关系: `${a.name} —${REL[e.type]}→ ${b.name}` + (e.direct ? '' : '（间接，可由其他先修关系推出）'), 理由: e.reason, 出处: e.src[0] ? where(e.src[0]) : '模型推断，教材中没有直接原文', 审核: checked(e), ...(e.by === 'arbitrated' && e.note && e.note !== e.reason ? { 仲裁意见: e.note } : {}), 教师核对: '尚未核对' }).flatMap(([k, v]) => [h('dt', null, k), h('dd', null, v)]))); } }, '来源');
  box.append(h('div', null, h('button.nm', { onclick: () => jump(id) }, n.name), n.ch !== M.N.get(M.sel).ch && h('small', null, M.C.get(n.ch).title), !e.direct && h('small', null, '间接'), ex)); return box;
}
function group(title, note, L, id) { if (!L.length) return null; L.sort((a, b) => b.direct - a.direct); const X = L.map(e => item(e, id(e))), g = h('section.grp', null, h('h3', null, title, note && h('small', null, note)), X.slice(0, 6)); if (X.length > 6) { const m = h('button.more', { onclick: () => m.replaceWith(...X.slice(6)) }, `还有 ${X.length - 6} 条`); g.append(m); } return g; }

function openNode(id, quiet) {
  const n = M.N.get(id), E = M.near.get(id), out = t => E.filter(e => e.type === t && e.from === id), inn = t => E.filter(e => e.type === t && e.to === id), F = e => e.from, T = e => e.to; chapter = null; M.strong = null; M.sel = id;
  const kin = out('is_a').map(e => [M.N.get(e.to), M.near.get(e.to).filter(x => x.type === 'is_a' && x.to === e.to && x.from !== id).map(x => M.N.get(x.from))]).filter(x => x[1].length);
  const s = n.src[0];
  show(h('p.k', null, `${TYPE[n.type] || '知识点'} · 第 ${n.ch} 章 ${s?.sec || ''}`), h('h2', null, n.name), h('p.def', null, n.def), h('p.from', null, n.basis === 'textbook' ? '定义依据：' : '定义由模型概括，相关位置：', s ? where(s) : '无'),
    h('div.do', null, h('button.btn.go', { onclick: () => { M.goNode(id); } }, '在地图上看关系'), env.pages && s && h('button.btn', { onclick: () => book(s) }, `看教材 P${s.pg}`)),
    group('先会', '学它之前', inn('prerequisite'), F), group('学完接着', '学它之后', out('prerequisite'), T), group('属于', '', out('is_a'), T),
    kin.length && h('section.grp', null, h('h3', null, '同类'), kin.map(([p, L]) => h('div.kin', null, h('div.it', null, h('div', null, h('small', null, `同属“${p.name}”`))), L.slice(0, 8).map(x => h('div.it', null, h('div', null, h('button.nm', { onclick: () => jump(x.id) }, x.name))))))),
    group('包含', '', inn('is_a'), F), group('对比', '', [...out('contrasts'), ...inn('contrasts')], e => e.from === id ? e.to : e.from),
    group('用到', '', out('uses'), T), group('被用于', '', inn('uses'), F), group('应用于', '用来解决', out('applies_to'), T), group('可用的方法', '', inn('applies_to'), F), group('实现了', '', out('implements'), T), group('实现方式', '', inn('implements'), F), group('可推出', '', out('derives'), T), group('由此推出', '', inn('derives'), F),
    !E.length && h('p.hint', null, '图谱中暂无与它相连的关系。'), h('p.hint', null, `关系由模型从教材整理并经过盲审，尚未经教师核对。数据版本 ${D.version.graph}`));
  M.select(id); if (!quiet) { M.reveal(id); save(true); }
}
function openChapter(id, quiet) {
  const c = M.C.get(id); M.sel = null; M.strong = null; chapter = id; const L = D.links.filter(l => l.a === id || l.b === id).sort((a, b) => b.edges.length - a.edges.length), W = new Map(D.edges.map(e => [e.id, e]));
  show(h('p.k', null, `第 ${id} 章 · 教材 P${c.pg} 起 · ${c.n} 个知识点`), h('h2', null, c.title), h('section.grp', null, h('h3', null, '主题'), D.topics.filter(t => t.ch === id).map(t => h('button.row', { onclick: () => M.goTopic(t.id) }, t.title, h('small', null, `${t.n} 个`)))),
    h('section.grp', null, h('h3', null, '联系较多的章', h('small', null, '先修关系不少于 4 条')), L.length ? L.map(l => { const o = M.C.get(l.a === id ? l.b : l.a), box = h('div'); let U = null; box.append(h('button.row.link.h-' + HUE[o.id], { 'data-to': o.id, 'aria-expanded': 'false', onclick: e => { e.currentTarget.setAttribute('aria-expanded', !U); if (U) { U.remove(); U = null; return; } box.append(U = h('ul.pairs', null, h('li', null, h('button', { onclick: () => chapterGo(o.id) }, `去“${o.title}”`)), l.edges.map(i => W.get(i)).map(e => h('li', null, h('button', { onclick: () => jump(e.from) }, M.N.get(e.from).name), ' → ', h('button', { onclick: () => jump(e.to) }, M.N.get(e.to).name))))); } }, h('span.no', null, o.id), o.title, h('small', null, `${l.edges.length} 条${l.bridge ? '' : ' · 不相邻'}`))); return box; }) : h('p.from', null, '没有达到 4 条的章。')),
    h('p.hint', null, '地图上只有相邻的两章之间画桥。不相邻的章也可能联系很多，都列在这里。箭头表示先学什么、后学什么。'));
  M.select(null); if (!quiet) save(true);
}
const chapterGo = id => { openChapter(id, true); M.goChapter(id); save(true); };
const jump = id => { openNode(id, true); M.goNode(id); save(true); };

// ---------------------------------------------------------------- 查找
function finder() {
  const q = $('#q'), U = $('#hits'); let L = [], i = 0; const norm = s => s.toLowerCase().replace(/[\s\-（）()]/g, '');
  const paint = () => { U.hidden = !q.value.trim(); q.setAttribute('aria-expanded', !U.hidden); U.replaceChildren(...(L.length ? L.map((n, j) => h('li', { role: 'option', 'aria-selected': j === i, onpointerdown: e => { e.preventDefault(); go(n); } }, n.name, h('small', null, M.C.get(n.ch).title))) : [h('li.none', null, '没有找到，换个说法试试')])); };
  const go = n => { if (!n) return; q.value = ''; U.hidden = true; q.blur(); jump(n.id); };
  q.addEventListener('input', () => { const t = norm(q.value); i = 0; L = !t ? [] : D.nodes.map(n => { const a = norm(n.name), s = a === t ? 0 : a.startsWith(t) ? 1 : a.includes(t) ? 2 : n.alias.some(x => norm(x).includes(t)) || norm(n.en || '').includes(t) ? 3 : 9; return [s + (n.core ? 0 : .5) + a.length / 100, n, s]; }).filter(x => x[2] < 9).sort((a, b) => a[0] - b[0]).slice(0, 9).map(x => x[1]); paint(); });
  q.addEventListener('keydown', e => { if (e.isComposing) return; if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); i = (i + (e.key === 'ArrowDown' ? 1 : -1) + L.length) % (L.length || 1); paint(); } else if (e.key === 'Enter') go(L[i]); else if (e.key === 'Escape') { q.value = ''; paint(); q.blur(); } });
  q.addEventListener('blur', () => setTimeout(() => { U.hidden = true; }, 120)); q.addEventListener('focus', paint);
}

// ---------------------------------------------------------------- 启动
const tipAt = (t, x, y) => { tip.hidden = !t; if (t) { tip.textContent = t; tip.style.left = x + 'px'; tip.style.top = y + 'px'; } };
let bridging = false;
async function start() {
  const get = async u => { const r = await fetch(u), j = await r.json(); if (!r.ok) throw j; return j; };
  try { [D, env] = await Promise.all([get('api/map'), get('api/env')]); } catch (e) { return fail(e.problems ? e : {}); }
  $('#course').textContent = D.course.replace(/^(.*?)（(.*)）$/, '$1（$2）'); $('#groups').replaceChildren(...GROUPS.map(([t, C]) => h('li.h-' + HUE[C[0]], null, h('i'), t, h('small', null, C.length === 1 ? `第 ${C[0]} 章` : `${C.length} 章`))));
  mini();
  M = new CourseMap($('#map'), D, { layout, level, view, focus: crumb, rest: () => { if (!boot) { save(); zoomHint(); } }, node: id => id === M.sel ? null : openNode(id), jump, chapter: chapterGo, topic: id => M.goTopic(id), blank: () => { if (!card.hidden) shut(); },
    tip: n => { if (n) { bridging = false; tipAt(n.name, M.sx(n.x), M.sy(n.y)); } else if (!bridging) tipAt(null); },
    bridge: (b, p) => { if (b) { bridging = true; tipAt(`${M.C.get(b.l.a).title} 与 ${M.C.get(b.l.b).title}：先修关系 ${b.l.edges.length} 条`, ...p); } else if (bridging) { bridging = false; tipAt(null); } } });
  crumb(M.focus, M.topic); restore(true); finder(); boot = false; zoomHint(); window.kemaiMap = M;
  $('#in').onclick = () => M.zoomBy(1.6); $('#out').onclick = () => M.zoomBy(1 / 1.6); $('#home').onclick = () => M.goHome();
  addEventListener('popstate', () => restore()); addEventListener('keydown', e => { if (e.key === 'Escape' && !card.hidden && !$('#book').open && document.activeElement !== $('#q')) shut(); if (e.key === '/' && document.activeElement !== $('#q')) { e.preventDefault(); $('#q').focus(); } });
  const d = $('#book'); d.querySelector('.x').onclick = () => d.close(); d.addEventListener('click', e => { if (e.target === d) d.close(); });
  requestAnimationFrame(() => requestAnimationFrame(() => performance.mark('map-ready')));
}
start();
