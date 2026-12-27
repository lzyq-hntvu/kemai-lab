import { h, put, store, kind, clearTip } from './core.js';
import * as p1 from './p1.js';
import * as p2 from './p2.js';
import * as p3 from './p3.js';
const V = { home: p1.home, audit: p1.audit, gen: p1.gen, graphs: p1.graphs, bridge: p2.bridge, tags: p2.tags, impact: p2.impact, run: p3.run, ablate: p3.ablate, lab: p3.lab, open: p3.open };
const NAV = [['', [['home', '导览']]], ['建设', [['gen', '教材到图谱'], ['graphs', '三图谱联动']]], ['转换', [['bridge', '转换工坊'], ['tags', '标签与资源'], ['impact', '更新影响']]], ['使用', [['run', '教学运行'], ['ablate', '消融台']]], ['研究', [['lab', '实验台'], ['audit', '证据复核'], ['open', '待验证清单']]]];
const R = document.documentElement, app = document.getElementById('app'), nav = h('nav', { 'aria-label': '主导航' }), main = h('main'), side = h('aside.tr', { 'aria-label': '机制追踪' });
const wide = matchMedia('(min-width:1241px)');
let tr = localStorage.tr == null ? wide.matches : localStorage.tr === '1' && wide.matches;
R.dataset.t = localStorage.theme || (matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light');
const logo = () => { const e = h('span', { style: 'display:contents' }); e.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M3 6c6 0 6 6 18 6" stroke="var(--c1)"/><path d="M3 12h18" stroke="var(--c2)"/><path d="M3 18c6 0 6-6 18-6" stroke="var(--c3)"/></svg>'; return e; };
const drawNav = k => put(nav, h('a.brand', { href: '#/' }, logo(), '课脉实验台'), NAV.map(([g, L]) => [g && h('div.g', g), L.map(([i, t]) => h('a.i' + (i === k ? '.on' : ''), { href: '#/' + (i === 'home' ? '' : i), 'aria-current': i === k ? 'page' : null }, t))]),
  h('div.ft', h('label.f', h('input', { type: 'checkbox', checked: tr, onchange: e => { tr = e.target.checked; localStorage.tr = tr ? 1 : 0; drawTrace(); } }), '机制追踪'), h('label.f', h('input', { type: 'checkbox', checked: R.dataset.t === 'dark', onchange: e => { R.dataset.t = localStorage.theme = e.target.checked ? 'dark' : 'light'; route(); } }), '深色界面')));
function drawTrace() {
  app.classList.toggle('tr', tr); if (!tr) return side.remove(); if (!side.isConnected) app.append(side);
  put(side, h('div.row.sb', h('h2', '机制追踪'), h('button.t', { onclick: () => { store.traces = []; drawTrace(); } }, '清空')), store.traces.length ? store.traces.map(t => h('div.tc', h('h3', t.title), h('ol', t.steps.map(s => h('li', kind(s.kind), h('div', s.text, s.ev && h('div.ev', '依据：' + s.ev))))))) : h('p.empty.sm', '操作后，这里会列出系统读了什么、怎样判断、依据是什么。'));
}
store.onTrace = drawTrace;
let seq = 0;
async function route() {
  clearTip(); const [k0, arg] = location.hash.replace(/^#\//, '').split('?'), k = V[k0] ? k0 : 'home', n = ++seq, page = h('div.stack.l'); page.style.gap = '18px';
  nav.classList.remove('open'); drawNav(k); put(main, page); scrollTo(0, 0); document.title = NAV.flatMap(g => g[1]).find(x => x[0] === k)[1] + ' · 课脉实验台';
  try { await V[k](page, arg); } catch (e) { if (n === seq && !page.children.length) put(page, h('p.empty', '页面加载失败：' + e.message)); console.error(e); }
}
addEventListener('hashchange', route);
app.append(h('button.b.menu', { type: 'button', onclick: () => nav.classList.toggle('open') }, '菜单'), nav, main); drawTrace(); route();
