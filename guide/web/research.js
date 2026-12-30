// 研究页的外壳：读取数据、切换页面。地址形如 #/compare?x=实验&p=对&q=问题
import { $, h } from './dom.js';
import { serverIO } from './store.js';
import { compare, show, ready } from './research-compare.js';
import { review, adopt } from './research-work.js';
const VIEWS = [['ready', '准备情况', ready], ['review', '隐名评阅', review], ['compare', '方案对照', compare], ['show', '系统规划', show], ['adopt', '审阅成路线', adopt]];
const api = { get: u => serverIO.get('plan/' + u), post: (u, b) => serverIO.post('plan/' + u, b) };
const A = { api, D: null, names: null, state: null, q: {}, view: 'compare' };

A.go = (view, q = {}) => { const o = { x: A.q.x, p: A.q.p, ...q }; location.hash = `#/${view}?` + Object.entries(o).filter(([, v]) => v != null && v !== '').map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&'); };
A.say = (t, bad) => { const e = $('#toast'); e.textContent = t; e.className = bad ? 'bad' : ''; e.hidden = false; clearTimeout(A.timer); A.timer = setTimeout(() => e.hidden = true, bad ? 7000 : 3500); };
A.dlg = (t, ...c) => { const d = $('#dlg'); d.querySelector('h2').textContent = t; d.querySelector('.in').replaceChildren(...c.flat(3).filter(Boolean)); d.showModal(); };
A.node = i => A.names.nodes[i]?.name || i;
A.nd = i => h('a.nd', { href: `./#/map?n=${i}`, target: 'kemai-map', title: '在课程地图上看' }, A.node(i));
A.res = i => { const r = A.names.resources[i]; return r ? [r.title, h('small', null, r.pages ? `教材 P${r.pages[0]}${r.pages[1] > r.pages[0] ? '–' + r.pages[1] : ''}` : `视频 ${Math.floor(r.seconds / 60)}:${String(r.seconds % 60).padStart(2, '0')}`)] : [i]; };
A.day = t => { const d = new Date(t * 1000); return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日`; };
A.simulate = async upto => { const r = await api.post('simulate', { upto }); A.state = await api.get('state'); A.go(upto === 'run' ? 'review' : 'compare', { x: r.id, p: 1, q: null }); };
A.empty = () => h('div.empty', null, h('h1', null, '还没有可以查看的实验'), h('p', null, '正式实验尚未运行。可以先生成一套模拟数据，看看各个页面怎样工作。'), h('div.do', null, h('button.go', { id: 'mk', onclick: () => A.simulate('revealed').catch(oops) }, '生成一套完整的模拟数据'), h('button.plain', { id: 'mk2', onclick: () => A.simulate('run').catch(oops) }, '生成一套待评阅的')));
const oops = e => A.say(e?.error || '没有完成。请确认课脉仍在运行，再试一次。', true); A.oops = oops;

let turn = 0;
async function paint() {
  const me = ++turn, [v, s] = location.hash.replace(/^#\/?/, '').split('?'), q = Object.fromEntries(new URLSearchParams(s || '')), L = A.state.experiments;
  A.view = VIEWS.some(x => x[0] === v) ? v : 'compare'; if (!L.some(x => x.id === q.x)) q.x = (A.view === 'review' ? L.findLast(x => !x.revealed) : L.findLast(x => x.revealed))?.id || L.at(-1)?.id; A.q = q; const x = L.find(e => e.id === q.x);
  $('header nav').replaceChildren(...VIEWS.map(([k, n]) => h('button' + (k === A.view ? '.on' : ''), { 'data-go': k, 'aria-current': k === A.view ? 'page' : null, onclick: () => A.go(k) }, n)));
  $('#pick').hidden = !L.length || A.view === 'ready'; $('#exp').replaceChildren(...L.map(e => h('option', { value: e.id, selected: e.id === q.x ? '' : null }, `${e.id}${e.simulated ? '（模拟）' : ''}${e.revealed ? '' : ' · 待评阅'}`)));
  $('#sim').hidden = !x?.simulated || A.view === 'ready'; document.title = `${VIEWS.find(e => e[0] === A.view)[1]} · 课脉`; document.body.dataset.view = A.view;
  let n; try { n = A.view !== 'ready' && !x ? A.empty() : await VIEWS.find(e => e[0] === A.view)[2](A, x); } catch (e) { if (!e?.error) console.error(e); n = h('div.empty', null, h('h1', null, '没有载入'), h('ul', null, (e?.problems || [e?.error || '请确认课脉仍在运行，然后刷新页面。']).map(p => h('li', null, p)))); }
  if (me !== turn) return; $('#r').replaceChildren(n); $('#r').dataset.done = A.view;
}
A.paint = paint; A.reload = async () => { A.state = await api.get('state'); return paint(); };
export async function start() {
  $('#dlg .x').onclick = () => $('#dlg').close(); $('#dlg').addEventListener('click', e => { if (e.target === $('#dlg')) $('#dlg').close(); }); $('#exp').onchange = e => A.go(A.view, { x: e.target.value, p: null, run: null });
  try { [A.D, A.names, A.state] = await Promise.all([serverIO.get('map'), api.get('names'), api.get('state')]); } catch (e) { return $('#r').replaceChildren(h('div.empty', null, h('h1', null, '没有载入'), h('p', null, e?.error || '请确认课脉仍在运行，然后刷新页面。'))); }
  const rd = await api.get('ready'); A.need = rd.case.quote; A.crit = rd.criteria; A.D.N = new Map(A.D.nodes.map(n => [n.id, n])); A.C = new Map(A.D.chapters.map(c => [String(c.id), c.title])); addEventListener('hashchange', () => { $('#r').scrollTop = 0; paint(); });
  addEventListener('unhandledrejection', e => { if (e.reason?.error) { e.preventDefault(); oops(e.reason); } }); await paint();
}
