// 界面外壳：地图上的面板与卡片、查找、地址，以及各页面之间的切换。页面内容在 pages.js。地图本身在 map.js。
import { CourseMap, HUE, KMAX, riverPath } from './map.js';
import { $, h } from './dom.js';
import { Store, serverIO } from './store.js';
import { pages } from './pages.js';
const stage = $('#stage'), card = $('#card'), tip = $('#tip'), side = $('#side'), page = $('#page'), bar = $('#guide'), menu = $('#menu');
const GROUPS = [['基本概念', [1]], ['线性结构', [2, 3, 4, 5]], ['树和图', [6, 7]], ['查找与排序', [9, 10, 11]], ['存储与文件', [8, 12]]];
const TYPE = { concept: '概念', algorithm: '算法', structure: '结构', method: '方法', theorem: '性质与定理', application: '应用' }, REL = { prerequisite: '先修', uses: '用到', contrasts: '对比', is_a: '属于', applies_to: '应用于', implements: '实现', derives: '推出' };
const LEVEL = ['', '全景', '局部', '近景'];
let D, M, G, X, store, env = {}, chapter = null, boot = true;
// 正在看什么。正在学什么、学到哪一步，只由 store 里的记录决定，两者互不影响。
const S = { view: 'home', stage: null, list: false, why: false, task: null, step: null, side: null };
const onMap = () => S.view === 'map' || S.view === 'route' && !S.list;

function fail(e) { $('#fail').replaceChildren(h('div', null, h('h2', null, e.error || '地图没有载入'), h('ul', null, (e.problems || ['请确认课脉仍在运行，然后刷新页面。']).map(p => h('li', null, p))))); $('#fail').hidden = false; }

// ---------------------------------------------------------------- 布局
function layout() {
  if (!M && !D) return; const s = stage.getBoundingClientRect(), rem = parseFloat(getComputedStyle(document.documentElement).fontSize), open = !card.hidden, w = open ? card.offsetWidth : 0, l = side.hidden ? 0 : side.offsetWidth, m = M || this;
  stage.style.setProperty('--card', open ? '29rem' : '0rem'); stage.style.setProperty('--left', l + 'px'); stage.classList.toggle('has-card', open);
  m.pad = { l, r: w, t: 0, b: 0 }; m.homePad = { l: l ? l + rem : 20.6 * rem, r: w + (open ? 1 : 6) * rem };
  m.walls = [...document.querySelectorAll('[data-occlude]:not(.off):not([hidden])')].filter(e => e !== card && e.offsetWidth).map(e => { const r = e.getBoundingClientRect(); return [r.left - s.left, r.top - s.top, r.right - s.left, r.bottom - s.top]; });
}
// 工具栏随卡片滑动，停稳后再量一次
$('#tools').addEventListener('transitionend', () => { layout(); M.dirty = true; M.wake(); });

function level(n) { for (const e of document.querySelectorAll('[data-at]')) e.classList.toggle('off', !e.dataset.at.includes(n)); $('#lv').textContent = LEVEL[n]; queueMicrotask(() => { if (M) { layout(); M.dirty = true; M.wake(); zoomHint(); } }); }

function crumb(f, t) {
  const P = [[D.course.replace(/（.*/, ''), () => M.goHome()]]; if (f) P.push([M.C.get(f).title, () => M.goChapter(f)]); if (t) P.push([M.T.get(t).title, () => M.goTopic(t)]);
  $('#crumb').replaceChildren(...(f ? P.flatMap(([n, go], i) => [i ? h('span', { 'aria-hidden': 'true' }, '›') : '', h('button', { onclick: go }, n)]) : [h('small', null, '现在'), h('em', null, '整门课程')]).filter(Boolean));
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
const spot = q => { const v = M.v; if (!M.isHome()) q.push(`at=${v.x.toFixed(1)},${v.y.toFixed(1)},${v.k.toFixed(3)}`); };
function hash() {
  const q = [], u = (p, q) => `#/${p}${q.length ? '?' + q.join('&') : ''}`;
  if (S.view === 'home') return '#/';
  if (S.view === 'task') return u('task/' + S.task, q);
  if (S.view === 'learn') { if (S.step) q.push('step=' + S.step); if (S.side) q.push('side=' + S.side); return u('learn/' + S.task, q); }
  spot(q); if (S.view === 'route') { q.push('s=' + S.stage); if (S.why) q.push('why=1'); if (S.list) q.push('v=list'); }
  if (!card.hidden) { if (chapter) q.push('c=' + chapter); else if (M.sel) q.push('n=' + M.sel); } return u(S.view, q);
}
const save = push => { const u = hash(); if (u !== location.hash) history[push ? 'pushState' : 'replaceState'](null, '', u); };
async function restore(first) {
  const [p, s] = location.hash.replace(/^#\/?/, '').split('?'), [view, arg] = p.split('/'), q = new URLSearchParams(s || ''), n = q.get('n'), c = +q.get('c'), at = (q.get('at') || '').split(',').map(Number);
  let to = ['map', 'route', 'task', 'learn'].includes(view) ? view : 'home'; if (!G) to = 'map';
  if (to === 'task' || to === 'learn') { if (!X.stageOf(arg)) to = 'route'; else if (to === 'learn' && (!X.T.get(arg).open || store.task(arg).status === 'new')) to = 'task'; }
  if (G && !['home', 'map'].includes(to) && !store.has('route')) await store.add('route');
  Object.assign(S, { view: to, list: q.get('v') === 'list', why: !!q.get('why'), task: arg || null, step: q.get('step'), side: M.N.has(q.get('side')) ? q.get('side') : null });
  if (to === 'route') S.stage = X.stage(q.get('s')) ? q.get('s') : X.now()?.s.stage_id || X.R.start_stage || X.R.stages[0].stage_id; else if (to === 'task' || to === 'learn') S.stage = X.stageOf(arg).stage_id;
  paint();
  if (to === 'map' || to === 'route') { if (M.N.has(n)) openNode(n, true); else if (M.C.has(c)) openChapter(c, true); else shut(true); }
  else if (first || to === 'home') shut(true);
  if (!first && (to === 'task' || to === 'learn')) return;
  const v = at.length === 3 && at.every(Number.isFinite) && at[2] ? { x: at[0], y: at[1], k: at[2] } : M.whole();
  if (first) { M.stop(); M.interest = [M.gx((M.W - M.pad.r) / 2, v), M.gy(M.H / 2, v)]; M.set(v); } else M.fly(v);
}

// ---------------------------------------------------------------- 页面切换
let shown = '';
/** 按 S 与学习记录重画当前页面。不移动地图。 */
function paint() {
  const { view } = S, full = view === 'task' || view === 'learn' || view === 'route' && S.list, left = view === 'home' || view === 'route', key = [view, S.list, S.why, S.task, S.step].join();
  document.body.dataset.view = full ? 'page' : view; const keep = key === shown, top = [side.scrollTop, page.scrollTop]; shown = key;
  // 盖在地图上的整页打开时，左侧面板的宽度仍保留，地图位置因此不变
  const was = side.hidden; side.hidden = !(left || full); side.className = view === 'home' ? 'home' : ''; page.hidden = !full; $('#cover').hidden = view !== 'home'; $('#map').inert = !onMap();
  if (view === 'home') side.replaceChildren(...X.home().flat().filter(Boolean)); else if (view === 'route' && !S.list) side.replaceChildren(...X.panel().flat().filter(Boolean)); else if (full) side.replaceChildren();
  if (full) { const n = view === 'route' ? X.list() : view === 'task' ? X.task() : X.learnPage(); if (page.firstChild !== n) page.replaceChildren(n); } else page.replaceChildren();
  [side.scrollTop, page.scrollTop] = keep ? top : [0, 0];
  if (G) {
    M.setRoute(X.way()); const g = onMap() && !S.why && X.guidebar(); bar.hidden = !g; bar.className = 'panel' + (view === 'route' ? ' short' : ''); bar.replaceChildren(...(g || []));
    $('#ways').hidden = !store.has('route'); for (const e of document.querySelectorAll('.onway')) e.hidden = !store.has('route');
  }
  for (const b of document.querySelectorAll('header nav button')) { const on = b.dataset.go === (view === 'task' ? 'route' : view); b.classList.toggle('on', on); on ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current'); }
  $('#logo').disabled = view === 'home' || !G;
  document.title = `${{ home: '首页', map: '课程地图', route: '我的路线', task: X?.T.get(S.task)?.title, learn: X?.T.get(S.task)?.title }[view]} · 课脉`;
  if (was !== side.hidden || view === 'home' || keep === false) M.relayout(); else { layout(); M.dirty = true; M.wake(); }
}
const pickStage = () => M.select(X.stage(S.stage).anchor_node);
function hideCard() { if (!card.hidden) { card.hidden = true; M.relayout(); } chapter = null; M.strong = null; }
/** 切换页面。o 里除了页面状态，还可以说明地图要不要动：home 回全景，fly 去看这一段，keep 保留卡片。 */
function go(view, o = {}) {
  const swap = view === 'route' && S.view === 'route' && 'list' in o; S.view = view; for (const k of ['stage', 'list', 'why', 'task', 'step', 'side']) if (k in o) S[k] = o[k];
  if (view === 'route') { if (!('list' in o) && !swap) S.list = false; S.stage ||= X.now()?.s.stage_id || X.R.start_stage || X.R.stages[0].stage_id; }
  if (view === 'map' && !o.keep) { S.list = S.why = false; hideCard(); M.select(null); } if (view === 'home') { hideCard(); M.select(null); }
  if (view === 'route' && !o.keep && !swap) { hideCard(); pickStage(); } if (view === 'learn') { hideCard(); M.select(X.T.get(S.task).anchor_node); }
  paint(); if (o.reveal) M.setRoute(X.way(), true);
  if (o.home || view === 'home') M.goHome(); else if (o.fly) M.goStage(S.stage); else if (o.to) M.fly(o.to); if (o.node) { openNode(o.node, true); M.goNode(o.node); } save(true);
}
const app = {
  S, go, paint, get D() { return D; }, get G() { return G; }, get env() { return env; }, get store() { return store; }, jump: id => jump(id),
  /** 点左侧某一段：地图移过去。 */
  stage(id) { S.stage = id; hideCard(); pickStage(); paint(); M.goStage(id); save(true); },
  look(id) { S.stage = id; },
  /** 点地图上的旗标：地图不动，旗标被挡住时才移进来。 */
  flag(id) { S.stage = id; const n = X.stage(id).anchor_node; if (S.view === 'map') openNode(n, true); else { S.why = false; hideCard(); pickStage(); } paint(); M.reveal(n); save(true); },
  locate() { const w = X.now(), n = w.task.anchor_node; S.stage = w.s.stage_id; if (S.view === 'map') openNode(n, true); else { hideCard(); M.select(n); } paint(); M.goNode(n); save(true); },
  remember() { if (S.view !== 'learn') sessionStorage.setItem('kemai-at', JSON.stringify(M.v)); },
  back(id) { let v = null; try { v = JSON.parse(sessionStorage.getItem('kemai-at')); } catch { /* 没有记下位置时，去看这一段 */ } go('route', { stage: id, why: false, list: false, ...(v ? { to: v } : { fly: true }) }); },
  async fresh() { await store.fresh(); await sync(); X.reset(); menu.hidden = true; sessionStorage.removeItem('kemai-at'); S.stage = null; S.list = S.why = false; go('home'); say('新的一场开始了，以前的记录还在。'); },
  /** 换回示范路线。只在用户点了按钮时发生。 */
  async demo() { await serverIO.post('plan/select', { route: null }); location.hash = '#/'; location.reload(); },
  book: id => book(D.nodes.find(n => n.id === id).src[0], id),
  /** 学习时在旁边翻开的教材。 */
  reader(id, close) { const n = M.N.get(id), s = n.src[0]; return [h('div.rhead', null, h('h2', null, `教材 P${s.pg}`), h('button.plain', { id: 'close-read', onclick: close }, '看完了，合上')), h('h3', null, n.name), h('p', null, n.def), env.pages ? sheet(s) : absent(s)]; },
};

// ---------------------------------------------------------------- 卡片
const show = (...c) => { const was = card.hidden; card.replaceChildren(h('button.x', { 'aria-label': '关闭', onclick: () => shut() }, '×'), ...c.filter(Boolean)); card.hidden = false; card.scrollTop = 0; if (was) M.relayout(); else layout(); };
function shut(quiet) { if (!card.hidden) { card.hidden = true; M.relayout(); } chapter = null; M.strong = null; if (S.view === 'route') pickStage(); else M.select(null); if (!quiet) save(true); }
const cite = s => h('button', { onclick: () => book(s), title: '看教材原页' }, `教材 P${s.pg}，${s.sec} 节`);
const where = s => env.pages ? cite(s) : `教材 P${s.pg}，${s.sec} 节`;
const absent = s => h('p.note', null, `这台电脑上没有教材原页。可以翻看《${D.book}》第 ${s.pg} 页（${s.sec} 节）。`);
function sheet(s) { const g = h('div.pg'), i = h('img', { src: `${env.pages}${s.pdf}.png`, alt: `教材第 ${s.pg} 页` }); i.onerror = () => g.replaceChildren(absent(s)); i.onload = () => g.querySelector('i')?.scrollIntoView({ block: 'nearest' }); g.append(i, ...s.box.map(b => h('i', { style: `left:${b[0] * 100}%;top:${b[1] * 100}%;width:${(b[2] - b[0]) * 100}%;height:${(b[3] - b[1]) * 100}%` }))); return g; }
function book(s, id) { const d = $('#book'); d.querySelector('h2').textContent = `《${D.book}》P${s.pg}`; d.querySelector('.in').replaceChildren(...(env.pages ? [sheet(s)] : [id && h('p', null, M.N.get(id).def), absent(s)].filter(Boolean))); d.showModal(); }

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
    X?.inRoute(id), X?.resources(id), h('div.do', null, h('button.btn.go', { onclick: () => { M.goNode(id); } }, '在地图上看关系'), env.pages && s && h('button.btn', { onclick: () => book(s) }, `看教材 P${s.pg}`)),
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
  const paint = () => { U.hidden = !q.value.trim(); q.setAttribute('aria-expanded', !U.hidden); U.replaceChildren(...(L.length ? L.map((n, j) => h('li', { role: 'option', 'aria-selected': j === i, onpointerdown: e => { e.preventDefault(); pick(n); } }, n.name, h('small', null, M.C.get(n.ch).title))) : [h('li.none', null, '没有找到，换个说法试试')])); };
  const pick = n => { if (!n) return; q.value = ''; U.hidden = true; q.blur(); if (onMap()) jump(n.id); else go('map', { node: n.id }); };
  q.addEventListener('input', () => { const t = norm(q.value); i = 0; L = !t ? [] : D.nodes.map(n => { const a = norm(n.name), s = a === t ? 0 : a.startsWith(t) ? 1 : a.includes(t) ? 2 : n.alias.some(x => norm(x).includes(t)) || norm(n.en || '').includes(t) ? 3 : 9; return [s + (n.core ? 0 : .5) + a.length / 100, n, s]; }).filter(x => x[2] < 9).sort((a, b) => a[0] - b[0]).slice(0, 9).map(x => x[1]); paint(); });
  q.addEventListener('keydown', e => { if (e.isComposing) return; if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); i = (i + (e.key === 'ArrowDown' ? 1 : -1) + L.length) % (L.length || 1); paint(); } else if (e.key === 'Enter') pick(L[i]); else if (e.key === 'Escape') { q.value = ''; paint(); q.blur(); } });
  q.addEventListener('blur', () => setTimeout(() => { U.hidden = true; }, 120)); q.addEventListener('focus', paint);
}

// ---------------------------------------------------------------- 标签
let source = serverIO;
/** 重新读取已发布的标签。有变化时返回 true。学习进度不受影响。 */
async function sync() { const g = await source.get('guide'), was = JSON.stringify([G.tags, G.resources]); if (JSON.stringify([g.tags, g.resources]) === was) return false; G.tags = g.tags; G.resources = g.resources; X.sync(); return true; }
/** 从教师端切回来时自动更新，不打断正在播放的视频。 */
async function returned() { if (document.hidden || boot || !G) return; try { if (await sync()) { paint(); if (!card.hidden && M.sel) openNode(M.sel, true); say('教师更新了资源标签。'); } } catch { /* 服务暂时不可用时保留现有内容 */ } }

// ---------------------------------------------------------------- 启动
const tipAt = (t, x, y) => { tip.hidden = !t; if (t) { tip.textContent = t; tip.style.left = x + 'px'; tip.style.top = y + 'px'; } };
let bridging = false, saying = 0;
function say(text, list) { const n = $('#note'); clearTimeout(saying); n.replaceChildren(h('p', null, text), ...(list ? [h('details', null, h('summary', null, '哪里有问题'), h('ul', null, list.map(x => h('li', null, x))))] : []), h('button.x', { 'aria-label': '关闭', onclick: () => { n.hidden = true; } }, '×')); n.hidden = false; if (!list) saying = setTimeout(() => { n.hidden = true; }, 4000); }
// 保存失败时说清楚，不让人以为已经记下
addEventListener('unhandledrejection', e => { if (boot) return; e.preventDefault(); paint(); say(e.reason?.error ? `没有保存：${e.reason.error}` : '没有保存。请确认课脉仍在运行，再试一次。'); });
export async function start(io = serverIO) {
  source = io; document.addEventListener('visibilitychange', returned); addEventListener('focus', returned);
  try { [D, env] = await Promise.all([io.get('map'), io.get('env')]); } catch (e) { return fail(e.problems ? e : {}); }
  let lost = null; try { G = await io.get('guide'); store = new Store(io, G, () => paint()); await store.load(); } catch (e) { G = null; lost = e; }
  $('#course').textContent = D.course.replace(/^(.*?)（(.*)）$/, '$1（$2）'); $('#groups').replaceChildren(...GROUPS.map(([t, C]) => h('li.h-' + HUE[C[0]], null, h('i'), t, h('small', null, C.length === 1 ? `第 ${C[0]} 章` : `${C.length} 章`))));
  mini(); if (G?.route.simulated) { const b = $('#course'); b.after(h('span.simtag', null, '模拟数据')); }
  if (G) X = pages(app); else { S.view = 'map'; document.body.dataset.view = 'map'; for (const e of document.querySelectorAll('[data-go]:not([data-go=map]), #who')) e.hidden = true; }
  side.hidden = !G || location.hash.startsWith('#/map'); if (/^(#\/?)?$/.test(location.hash)) side.className = 'home';
  M = new CourseMap($('#map'), D, { layout, level, view, focus: crumb, rest: () => { if (!boot && onMap()) { save(); } if (!boot) zoomHint(); }, node: id => id === M.sel && !card.hidden ? null : openNode(id), jump, chapter: chapterGo, topic: id => M.goTopic(id), flag: id => app.flag(id), back: () => app.locate(), blank: () => { if (!card.hidden) shut(); },
    tip: n => { if (n) { bridging = false; tipAt(n.name, M.sx(n.x), M.sy(n.y)); } else if (!bridging) tipAt(null); },
    bridge: (b, p) => { if (b) { bridging = true; tipAt(`${M.C.get(b.l.a).title} 与 ${M.C.get(b.l.b).title}：先修关系 ${b.l.edges.length} 条`, ...p); } else if (bridging) { bridging = false; tipAt(null); } } });
  window.kemaiMap = M; crumb(M.focus, M.topic); await restore(true); finder(); boot = false; zoomHint();
  if (lost) say('学习路线没有载入，课程地图照常可用。', lost.problems || ['请确认课脉仍在运行，然后刷新页面。']); else if (G.notes.length) say(`新的路线没有通过检查，仍在使用第 ${G.route.version} 版。`, G.notes);
  if (G) window.kemai = { S, store, now: X.now };
  $('#in').onclick = () => M.zoomBy(1.6); $('#out').onclick = () => M.zoomBy(1 / 1.6); $('#home').onclick = () => M.goHome();
  $('#cover').onclick = () => go('map', { home: true }); $('#logo').onclick = () => G && go('home');
  if (G) for (const b of document.querySelectorAll('header nav button')) b.onclick = async () => { const w = X.now(); if (b.dataset.go === S.view) return; if (b.dataset.go === 'map') return go('map', { to: M.v }); if (b.dataset.go === 'route' || !store.has('route') || !w) return X.openRoute(); w.started ? X.learn(w.id) : go('task', { task: w.id, stage: w.s.stage_id }); };
  $('#who').onclick = () => { menu.hidden = !menu.hidden; if (!menu.hidden) menu.replaceChildren(...X.menu().flat().filter(Boolean)); }; addEventListener('pointerdown', e => { if (!menu.hidden && !e.target.closest('#menu,#who')) menu.hidden = true; });
  addEventListener('popstate', () => restore()); addEventListener('keydown', e => { if (e.key === 'Escape' && !menu.hidden) menu.hidden = true; else if (e.key === 'Escape' && !card.hidden && onMap() && !$('#book').open && document.activeElement !== $('#q')) shut(); if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement?.tagName)) { e.preventDefault(); $('#q').focus(); } });
  const d = $('#book'); d.querySelector('.x').onclick = () => d.close(); d.addEventListener('click', e => { if (e.target === d) d.close(); });
  requestAnimationFrame(() => requestAnimationFrame(() => performance.mark('map-ready')));
}
