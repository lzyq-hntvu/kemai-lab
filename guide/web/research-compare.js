// 方案对照、系统规划展示、准备情况。只陈述程序算得的事实与教师的评阅，不替人下结论。
import { h, ic } from './dom.js';
import { frame, routeMap, weave } from './research-map.js';
const NAME = { A: '大模型独立规划', B: '大模型＋课程知识图谱' }, REL = { prerequisite: '先修', uses: '用到', contrasts: '对比' };
/** 对照页正文的宽度（像素）。 */
const room = () => { const f = parseFloat(getComputedStyle(document.documentElement).fontSize), one = innerWidth <= 1100; return Math.min(104 * f, innerWidth - (one ? 0 : 19.5 * f)) - 4.4 * f - 16; };
export const badge = (s, big) => h(`span.bd.s${s}` + (big ? '.lg' : ''), null, s);
export const no = (s, k) => h(`span.no.s${s}`, null, k);
const Q = [['routes', '各规划了怎样的路径？'], ['start', '为什么从那里开始？'], ['diff', '具体差在哪里？'], ['graph', '图谱带来了什么？'], ['left', '还有什么没解决？'], ['judge', '教师怎样评？'], ['check', '能不能核对？']];
const JUDGE = { A: 'A 较好', B: 'B 较好', '=': '相当', '?': '证据不足' };
const LIMITS = ['只有学习者 H 一个案例，属于探索性比较。', '图谱本身由大模型从同一本教材中整理，方案 B 多得到的是显式的关系，不是新的学科知识。', '模型可能见过这本教材，目录也带有章次。方案 A 并非没有结构信息。', '图谱关系尚未经教师审定。方案 B 表现不好，可能是图谱有误，不一定是方法无效。'];

export async function compare(A, x) {
  const r = await A.api.get('report?x=' + x.id); if (r.locked) return locked(A, r);
  if (!r.valid.length) return h('div.empty', null, h('h1', null, '证据不足'), h('p', null, '没有一对两份都通过校验，无法对照。原始记录仍在“核对”中保存。'));
  const k = r.valid.includes(+A.q.p) ? +A.q.p : r.valid[0], q = Q.some(e => e[0] === A.q.q) ? A.q.q : 'routes', a = r.runs['A' + k].output, b = r.runs['B' + k].output, c = r.compare[k], X = { A, r, k, a, b, c };
  return h('div.cw', null, h('aside', null, h('ol.qs', null, Q.map(([id, t], i) => h('li', null, h('button' + (id === q ? '.on' : ''), { 'data-q': id, 'aria-current': id === q ? 'true' : null, onclick: () => A.go('compare', { p: k, q: id }) }, h('i', null, i + 1), t)))),
    h('div.scope', null, h('p', null, '同一位学习者，同一份目录和资源。'), h('p', null, '方案 B 只多了课程关系。'))),
    h('section', null, h('div.pairs3', { role: 'tablist', 'aria-label': '第几对' }, r.pairs.map(p => h('button', { role: 'tab', 'aria-selected': String(p.pair === k), disabled: r.valid.includes(p.pair) ? null : '', title: r.valid.includes(p.pair) ? null : '这一对不完整，记为证据不足', onclick: () => A.go('compare', { p: p.pair, q }) }, `第 ${p.pair} 对`))), { routes, start, diff, graph, left, judge, check }[q](X)));
}
const locked = (A, r) => { const n = Object.values(r.status.runs), d = n.filter(s => s !== 'todo').length; return h('div.empty', null, h('h1', null, '评阅封存之后才能打开'), h('p', null, '为了不影响评阅，方案与结果的对应关系现在不显示。'), h('ol.gate', null, gate(d === n.length, `六次运行：完成 ${d} 次`), gate(r.ready, `教师封存：${r.sealed.length} 对，共需 ${r.valid.length} 对`), gate(false, '统一揭示')), r.status.paused && h('p.warn', null, r.status.paused), h('div.do', null, h('button.go', { onclick: () => A.go('review') }, r.ready ? '去揭示' : '去评阅'))); };
const gate = (ok, t, sub) => h('li' + (ok ? '.ok' : ''), null, h('i', null, ok ? ic('ok') : ''), h('div', null, t, sub && h('small', null, sub)));
const head = s => h('h2.hd', null, badge(s, true), h('span', null, `方案 ${s}`, h('small', null, NAME[s])));

// ---------------------------------------------------------------- 1 两条路线
function routes({ A, r, k, a, b }) {
  const box = frame(A.D, [a, b], 1.95), O = { A: a, B: b }, col = {}, more = h('div.detail', { hidden: '' }); let cur = null;
  const pick = (s, i) => { const same = cur === s + i; cur = same ? null : s + i; const st = O[s].stages[i - 1], set = new Set(same ? [] : st.node_ids);
    for (const t of 'AB') { for (const e of col[t].querySelectorAll('[data-k]')) { const S = O[t].stages[e.dataset.k - 1], me = t === s && +e.dataset.k === i; e.classList.toggle('me', !same && me); e.classList.toggle('kin', !same && !me && t !== s && S.node_ids.some(n => set.has(n))); } col[t].classList.toggle('some', !same); }
    more.hidden = same; if (!same) more.replaceChildren(...detail(A, r, s + k, i, st, O[s === 'A' ? 'B' : 'A'], s === 'A' ? 'B' : 'A')); if (!same) more.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); };
  for (const s of 'AB') { const o = O[s]; col[s] = h('div.col', null, head(s), h('div.mapbox', null, routeMap(A.D, o, s, box, i => pick(s, i), innerWidth <= 1100 ? room() : room() / 2 - 16)), h('ol.sl', null, o.stages.map((t, i) => h('li', { 'data-k': i + 1 }, h('button', { onclick: () => pick(s, i + 1) }, no(s, i + 1), h('b', null, t.title), i + 1 === o.start_stage && h('em', null, '建议今天从这里开始')))))); }
  return h('div.rp', null, h('h1', null, '同一位学习者，两种方案各规划了怎样的路径？'), h('p.sum', null, `方案 A 分 ${a.stages.length} 段，从“${a.stages[a.start_stage - 1].title}”开始；方案 B 分 ${b.stages.length} 段，从“${b.stages[b.start_stage - 1].title}”开始。点一段看细节，另一边会标出涉及相同知识点的阶段。`), h('div.two2', null, col.A, col.B), more);
}
function detail(A, r, run, i, st, other, os) {
  const P = new Map(); other.stages.forEach((s, j) => s.node_ids.forEach(n => P.has(n) || P.set(n, j + 1))); const R = (r.remarks || []).filter(e => e.run === run && e.stage === i), inp = h('input', { type: 'text', maxlength: 300, placeholder: '发现事实错误时写在这里，原文不会改动', 'aria-label': '教师标注' });
  return [h('h3', null, no(run[0], i), st.title), h('dl', null, h('dt', null, '安排理由'), h('dd', null, st.reason), h('dt', null, '为什么排在这里'), h('dd', null, st.order_basis.map(b => h('p', null, b.claim))), h('dt', null, '代表任务'), h('dd', null, st.task), h('dt', null, '完成标志'), h('dd', null, st.done_sign),
    h('dt', null, '知识点'), h('dd.nds', null, st.node_ids.map(n => h('span', null, A.nd(n), h('small', null, P.has(n) ? `方案 ${os} 第 ${P.get(n)} 段` : `方案 ${os} 没有`)))), h('dt', null, '资源'), h('dd', null, st.resource_ids.length ? st.resource_ids.map(e => h('p', null, A.res(e))) : '没有选资源'),
    h('dt', null, '教师标注'), h('dd', null, R.map(e => h('p.rk', null, e.text)), r.summary_only ? (R.length ? null : '无') : h('div.inl', null, inp, h('button.plain', { onclick: async () => { if (!inp.value.trim()) return; await A.api.post('remark', { x: r.id, run, stage: i, text: inp.value }); A.say('已标注'); A.paint(); } }, '加上标注'))))].flat();
}

// ---------------------------------------------------------------- 2 起点
function start({ A, a, b, c }) {
  const card = (s, o, p) => { const t = o.stages[o.start_stage - 1], P = p.stages.flatMap((q, j) => q.node_ids.filter(n => t.node_ids.includes(n)).map(() => j + 1)), W = [...new Set(P)], z = s === 'A' ? 'B' : 'A';
    return h('div.stc.s' + s, null, head(s), h('p.ttl', null, no(s, o.start_stage), t.title), h('p.why', null, t.reason), t.order_basis.map(e => h('p.cl', null, e.claim)), h('div.nds', null, t.node_ids.map(A.nd)), h('p.mut', null, o.start_stage > 1 ? `它排在第 ${o.start_stage} 段，不是整条路线的第 1 段。` : '它也是整条路线的第 1 段。', h('br'), W.length ? `这些内容在方案 ${z} 里排在第 ${W.join('、')} 段。` : `方案 ${z} 没有安排这些内容。`)); };
  return h('div.rp', null, h('h1', null, '为什么选这样的起点？'), h('blockquote.need', null, h('span', null, 'H'), h('p', null, A.need)), h('p.sum', null, c.start.same ? `两份规划的起点有 ${c.start.common.length} 个共同知识点。` : '两份规划的起点没有共同的知识点。'), h('div.two2', null, card('A', a, b), card('B', b, a)));
}

// ---------------------------------------------------------------- 3 差异
function diff({ A, a, b, c }) {
  const say = h('div.say2', null, h('p.mut', null, '点一条连线，看它连着哪些知识点。')), chips = (L, s) => h('div.chips2', null, L.slice(0, 40).map(n => h('span.s' + s, null, A.nd(n)))), max = Math.max(...c.chapters.flatMap(e => [e.a, e.b]));
  const link = (l, g) => { for (const e of g.parentNode.querySelectorAll('.lk')) e.classList.toggle('on', e === g); say.replaceChildren(h('p', null, no('A', l.i + 1), a.stages[l.i].title, ' 与 ', no('B', l.j + 1), b.stages[l.j].title), h('div.nds', null, l.n.map(A.nd))); };
  return h('div.rp', null, h('h1', null, '两条路线有哪些具体差异？'), h('p.sum', null, `两份规划共有 ${c.shared.nodes} 个相同的知识点。方案 A 另有 ${c.shared.only_a.length} 个，方案 B 另有 ${c.shared.only_b.length} 个。${c.flip_pairs ? `相同的知识点中，有 ${c.flips.length} 处先后相反。` : '相同的知识点，先后没有相反的。'}`),
    h('div.wv', null, h('div', null, h('div.wh', null, head('A'), head('B')), weave(a, b, link, Math.round(room() - (innerWidth <= 1100 ? 0 : 23 * parseFloat(getComputedStyle(document.documentElement).fontSize)))), h('p.mut', null, '线越粗，共同的知识点越多；线交叉，说明先后不同。')), say),
    c.flips.length ? h('section', null, h('h2', null, '先后相反的地方'), h('ul.flips', null, c.flips.map(f => h('li', null, h('p', null, h('b', null, f.a_first.map(A.node).slice(0, 3).join('、') + (f.a_first.length > 3 ? ` 等 ${f.a_first.length} 个` : '')), ' 与 ', h('b', null, f.a_later.map(A.node).slice(0, 3).join('、') + (f.a_later.length > 3 ? ` 等 ${f.a_later.length} 个` : ''))), h('p', null, badge('A'), `前者在第 ${f.a[0]} 段，后者在第 ${f.a[1]} 段`, badge('B'), `后者在第 ${f.b[0]} 段，前者在第 ${f.b[1]} 段`))))) : null,
    h('div.two2', null, h('section', null, h('h2', null, badge('A'), '只有方案 A 安排了'), chips(c.shared.only_a, 'A')), h('section', null, h('h2', null, badge('B'), '只有方案 B 安排了'), chips(c.shared.only_b, 'B'))),
    h('section', null, h('h2', null, '知识点分布在哪些章'), h('table.dist', null, h('tbody', null, c.chapters.map(e => h('tr', null, h('th', null, `第 ${e.id} 章 ${A.C.get(e.id)}`), h('td', null, ['A', 'B'].map(s => { const v = e[s.toLowerCase()]; return h('p', null, badge(s), h('i.s' + s, { style: `width:${v / max * 26}rem` }), h('em', null, v)); }))))))));
}

// ---------------------------------------------------------------- 4 图谱关系
const TRACE = [['A 的先后相反', '方案 A 安排的先后相反', 1], ['A 没有安排这一联系', '方案 A 没有同时安排这两个知识点', 1], ['A 没有引用，也这样安排', '方案 A 没有这条关系，也这样安排', 0], ['B 没有同时安排两端', '方案 B 引用了，路线里却缺其中一端', -1], ['B 自己没有照做', '方案 B 引用了，安排的先后却相反', -1]];
function graph({ A, r, k, b, c }) {
  const bad = c.cited.filter(e => !e.exists), n = c.cited.length, diffn = c.cited.filter(e => ['A 的先后相反', 'A 没有安排这一联系'].includes(e.trace)).length, same = c.traced['A 没有引用，也这样安排'] || 0, off = n - diffn - same;
  const row = e => { const m = A.names.edges[e.id], key = `B${k}/${e.id}`, now = r.effects[key], [l, z] = e.type === 'uses' ? [e.to, e.from] : [e.from, e.to];
    const sel = h('select', { 'aria-label': '影响', onchange: async v => { await A.api.post('effect', { x: r.id, run: 'B' + k, edge: e.id, effect: v.target.value, note: '' }); r.effects[key] = { effect: v.target.value }; A.say('已记录'); } }, h('option', { value: '', disabled: '', selected: now ? null : '' }, '教师判断…'), ['有帮助', '造成绕行', '关系有误', '说不准'].map(t => h('option', { selected: now?.effect === t ? '' : null }, t)));
    return h('li', null, h('div.rel2', null, h('span', null, A.nd(e.from)), h('i.t-' + e.type, null, REL[e.type]), h('span', null, A.nd(e.to))), h('div', null, h('p', null, `第 ${e.stage} 段写道：${e.claim}`), h('small', null, `${e.id}，${m?.page ? `教材 P${m.page}` : '教材中没有直接原文'}${e.indirect ? '，间接先修' : ''}${e.disputed ? '，整理时有异议' : ''}。${m?.reason || ''}`)), h('div', null, r.summary_only ? (now?.effect || '未判断') : sel, now?.note && h('small', null, now.note))); };
  return h('div.rp', null, h('h1', null, '哪些差异能追溯到图谱关系？'), h('p.sum', null, n ? `方案 B 在这一对里引用了 ${n} 次关系。模型说用了某条关系，不能证明安排真由它决定，所以这里只与方案 A 的实际安排对照。` : '方案 B 这一次没有引用任何关系。'),
    n ? h('div.tiles', null, h('div', null, h('b', null, diffn), '与方案 A 的安排不同'), h('div', null, h('b', null, same), '方案 A 没有它，也这样安排'), h('div', null, h('b', null, off), '引用有问题')) : null,
    TRACE.map(([t, say]) => { const L = c.cited.filter(e => e.trace === t); return L.length ? h('section', null, h('h2', null, say, h('small', null, `${L.length} 条`)), h('ul.rels', null, L.map(row))) : null; }),
    bad.length ? h('section', null, h('h2', null, '编号不存在', h('small', null, `${bad.length} 条`)), h('ul.rels', null, bad.map(e => h('li', null, h('div.rel2', null, h('span', null, e.id)), h('div', null, h('p', null, `第 ${e.stage} 段写道：${e.claim}`)), h('div', null, '记为质量问题'))))) : null,
    c.stages_without_edges.length ? h('p.mut', null, `方案 B 的第 ${c.stages_without_edges.join('、')} 段没有引用关系，那里的安排不能归因于图谱。`) : null);
}

// ---------------------------------------------------------------- 5 没解决的
function left({ A, r, k, a, b, c }) {
  const crit = A.crit, T = r.summary.roles.teacher, B = T?.basics[k], miss = s => crit.common.filter(i => B ? B[i.id][s] === '漏了' : !c.basics[s].common[i.id].length), both = miss('A').filter(i => miss('B').includes(i)), only = s => miss(s).filter(i => !both.includes(i)), Z = r.runs['B' + k].meta.quality.filter(e => /关系/.test(e.kind)), W = r.runs['A' + k].meta.quality.concat(r.runs['B' + k].meta.quality).filter(e => !/关系/.test(e.kind)), weak = T ? T.dims.filter(d => ['?', '='].includes(d.pairs[k]?.judge)) : [];
  const list = (t, L, f) => h('section', null, h('h2', null, t), L.length ? h('ul.dots2', null, L.map(e => h('li', null, f(e)))) : h('p.mut', null, '没有发现')), item = i => [i.text, h('small', null, `教材 P${i.pages.map(p => p[0] === p[1] ? p[0] : p.join('–')).join('、')}`)];
  return h('div.rp', null, h('h1', null, '引入图谱以后，哪些问题仍然存在？'), h('p.sum', null, B ? '必要基础以教师的评阅为准。' : '教师没有核对清单，这里只按知识点编号初查。没查到编号，不等于内容没有覆盖。'),
    h('div.two2', null, list('两种方案都漏掉的必要基础', both, item), h('div', null, only('B').length ? list('只有方案 B 漏掉的', only('B'), item) : null, only('A').length ? list('只有方案 A 漏掉的', only('A'), item) : null, !only('A').length && !only('B').length ? list('只有一方漏掉的必要基础', [], item) : null)),
    h('div.two2', null, h('section', null, h('h2', null, badge('A'), '方案 A 自己说缺的'), a.gaps.length ? h('ul.dots2', null, a.gaps.map(g => h('li', null, g))) : h('p.mut', null, '没有写')), h('section', null, h('h2', null, badge('B'), '方案 B 自己说缺的'), b.gaps.length ? h('ul.dots2', null, b.gaps.map(g => h('li', null, g))) : h('p.mut', null, '没有写'))),
    h('div.two2', null, list('引用课程关系时出现的问题', Z, e => `第 ${e.stage} 段：${e.text}`), h('div', null, list('教师认为没有差别或证据不足的', weak, d => `${d.title}：${JUDGE[d.pairs[k].judge]}`), W.length ? list('其他质量问题', W, e => e.text) : null)),
    h('section.limits', null, h('h2', null, '这次比较本身的限度'), h('ul.dots2', null, LIMITS.map(t => h('li', null, t)))));
}

// ---------------------------------------------------------------- 6 评阅
function judge({ A, r }) {
  const V = r.valid, R = r.summary.roles, say = v => ({ '倾向于 A': '在本案例中倾向于方案 A', '倾向于 B': '在本案例中倾向于方案 B' }[v] || v);
  const table = (id, S) => h('section', null, id !== 'teacher' && h('h2', null, S.label, S.after_reveal && h('small', null, '揭示之后填写')), h('table.jd', null, h('thead', null, h('tr', null, h('th', null, '比较什么'), V.map(k => h('th', null, `第 ${k} 对`)), h('th', null, id === 'teacher' ? '三对合起来' : ''))), h('tbody', null, S.dims.map(d => h('tr', null, h('th', null, d.title, h('small', null, d.question)), V.map(k => { const p = d.pairs[k]; return h('td', null, p ? h('button.jc.j' + ({ '=': 'e', '?': 'q' }[p.judge] || p.judge), { onclick: () => A.dlg(`${d.title}，第 ${k} 对`, h('p.jl', null, JUDGE[p.judge]), h('dl', null, h('dt', null, badge('A')), h('dd', null, p.A), h('dt', null, badge('B')), h('dd', null, p.B))) }, JUDGE[p.judge]) : '—'); }), h('td.vd', null, id === 'teacher' ? say(d.verdict) : ''))))), guess(S));
  const guess = S => { const G = Object.values(S.guess), y = G.filter(v => v === true).length, n = G.filter(v => v === null).length; return h('p.mut', null, `评阅时猜方案：猜对 ${y} 对，猜错 ${G.length - y - n} 对，看不出 ${n} 对。${y * 2 > G.length ? '多数被猜中，隐名的效果有限，解读时须注意。' : ''}`); };
  return h('div.rp', null, h('h1', null, '教师怎样评？'), h('p.sum', null, `评阅时只看到 X 和 Y。同一项至少两对方向一致，且没有相反的一对，才写“倾向于”。${V.length < 2 ? '有效的不足两对，整体为证据不足。' : ''}点一格看证据。`), Object.entries(R).map(([id, S]) => table(id, S)), h('section.limits', null, h('h2', null, '结论适用的范围'), h('ul.dots2', null, LIMITS.map(t => h('li', null, t)), h('li', null, '不能据此推断统计上的显著差异，也不能推断教学效果。'))));
}

// ---------------------------------------------------------------- 7 核对
function check({ A, r }) {
  const L = Object.values(r.runs), U = new Set(L.map(e => e.input.shared_input_sha256)), pay = m => m.usd_list_price == null ? '未知' : `${m.usd_list_price.toFixed(2)} 美元`, tok = m => m.tokens ? Object.entries(m.tokens).filter(([k]) => k !== 'output_tokens').reduce((a, [, v]) => a + v, 0).toLocaleString() + ' / ' + (m.tokens.output_tokens || 0).toLocaleString() : '未知';
  const raw = run => { const e = r.runs[run]; A.dlg(`${run} 的原始输出`, h('p.mut', null, `共 ${e.attempts.length} 次尝试。以下是${r.simulated ? '样例的' : '模型返回的'}原文，保存后不可修改。`), e.attempts.map(t => h('section', null, h('h3', null, `第 ${t.attempt} 次${t.error ? '：不合要求' : '：通过校验'}`), t.error && h('p.warn', null, t.error), t.network_retries ? h('p.mut', null, `此前断线，重发 ${t.network_retries} 次`) : null, h('small.sha', null, `SHA-256 ${t.sha256}`), h('pre', null, t.output)))); };
  return h('div.rp', null, h('h1', null, '这些结果能不能核对？'), h('section.same' + (U.size === 1 ? '.ok' : '.no'), null, h('b', null, U.size === 1 ? `${L.length} 次运行的共同输入完全相同` : '共同输入不一致，结果不能比较'), h('small.sha', null, `SHA-256 ${[...U].join('，')}`), h('button.plain', { onclick: () => A.go('ready') }, '看输入包含什么')),
    h('table.runs', null, h('thead', null, h('tr', null, ['运行', '本对中第几个运行', '结果', '尝试', '输入 / 输出 token', '标价', '实际模型', ''].map(t => h('th', null, t)))), h('tbody', null, r.pairs.flatMap(p => p.order).filter(i => r.runs[i]).map(i => { const m = r.runs[i].meta; return h('tr', null, h('th', null, badge(m.condition), i), h('td', null, `第 ${m.turn} 个`), h('td', null, m.status === 'ok' ? '通过校验' : '不合格'), h('td', null, `${m.attempts} 次${m.network_retries ? `，断线重发 ${m.network_retries} 次` : ''}${m.reused_attempts ? `，续做时沿用 ${m.reused_attempts} 次` : ''}`), h('td', null, tok(m)), h('td', null, pay(m)), h('td', null, m.resolved_models.join('、')), h('td', null, r.runs[i].attempts ? h('button.link', { 'data-raw': i, onclick: () => raw(i) }, '看原始输出') : '原文保存在本机')); }))),
    h('p.mut', null, `先后顺序在运行前随机定下。现场展示的是 ${r.showcase.run || '（无）'}：${r.showcase.why}。`),
    h('section', null, h('h2', null, '质量问题'), h('ul.dots2', null, L.flatMap(e => e.meta.quality.map(z => h('li', null, `${e.meta.run_id}${z.stage ? ` 第 ${z.stage} 段` : ''}：${z.text}`)))), !L.some(e => e.meta.quality.length) && h('p.mut', null, '没有发现')),
    h('section', null, h('h2', null, '人工修改'), r.routes.length ? r.routes.map(v => h('div.edits', null, h('h3', null, `${v.origin_label}，第 ${v.version} 版`, h('small', null, `来自 ${v.source_run}，${v.published_at}`)), v.edits.length ? h('table', null, h('thead', null, h('tr', null, ['位置', '原值', '新值', '理由', '修改人'].map(t => h('th', null, t)))), h('tbody', null, v.edits.map(e => h('tr', null, h('td', null, `原第 ${e.stage} 段 ${e.field ? FIELD[e.field] : e.kind}`), h('td', null, val(A, e, e.old)), h('td', null, e.kind === '删除' ? '（删去）' : val(A, e, e.new)), h('td', null, e.reason), h('td', null, e.by))))) : h('p.mut', null, '没有修改内容，只补了定位和对应任务。'))) : h('p.mut', null, '还没有审阅成路线，两份原始输出都未改动。')));
}
export const FIELD = { title: '名称', reason: '理由', task: '代表任务', done_sign: '完成标志', node_ids: '知识点', resource_ids: '资源' };
const val = (A, e, v) => e.kind === '移动' ? `第 ${v} 位` : Array.isArray(v) ? v.map(i => A.names.nodes[i]?.name || A.names.resources[i]?.title || i).join('、') : v ?? '';

// ---------------------------------------------------------------- 系统规划展示（现场约 30 秒）
export async function show(A, x) {
  const r = await A.api.get('report?x=' + x.id); if (r.locked) return locked(A, r); const run = r.showcase.run; if (!run) return h('div.empty', null, h('h1', null, '没有可以展示的规划'), h('p', null, r.showcase.why));
  const o = r.runs[run].output, m = r.runs[run].meta, st = o.stages[o.start_stage - 1], R = (r.remarks || []).filter(e => e.run === run), E = st.order_basis.flatMap(b => b.edge_ids).filter(i => A.names.edges[i]);
  const list = h('ol.sl', { hidden: '' }, o.stages.map((t, i) => h('li', null, h('div', null, no('B', i + 1), h('b', null, t.title), h('p', null, t.reason), R.filter(e => e.stage === i + 1).map(e => h('p.rk', null, '教师标注：' + e.text))))));
  return h('div.showp', null, h('aside', null, h('p.src2', null, `系统规划 · 已保存的结果 · ${A.day(m.finished_at)}运行`), h('blockquote.need', null, h('span', null, 'H'), h('p', null, A.need)), h('small', null, '系统建议从这里开始'), h('h1', null, no('B', o.start_stage), st.title), h('p.why', null, st.reason), h('small', null, '会学到'), h('div.nds', null, st.node_ids.map(A.nd)),
    E.length ? h('details', null, h('summary', null, `引用了 ${E.length} 条课程关系`), E.map(i => { const e = A.names.edges[i]; return h('p', null, `${A.node(e.from)} ${e.type === 'contrasts' ? '—' : '→'} ${A.node(e.to)}`, h('small', null, `${REL[e.type]}，${i}${e.page ? `，教材 P${e.page}` : ''}`)); })) : null, R.filter(e => e.stage === o.start_stage).map(e => h('p.rk', null, '教师标注：' + e.text)),
    h('button.link', { id: 'all', onclick: e => { list.hidden = !list.hidden; e.target.textContent = list.hidden ? `看全部 ${o.stages.length} 段` : '收起'; } }, `看全部 ${o.stages.length} 段`), list, h('div.do', null, h('button.go', { id: 'demo', onclick: async () => { await A.api.post('select', { route: null }); location.href = './#/'; } }, '体验人工编排的示范路线', ic('next')), h('p.mut', null, '示范路线由人工编排，不是这份规划的一部分。'))),
    h('div.mapbox', null, routeMap(A.D, o, 'B', frame(A.D, [o], 1.45))));
}

// ---------------------------------------------------------------- 准备情况
export async function ready(A) {
  const r = await A.api.get('ready'), c = r.criteria, n = r.manifest.counts, ch = r.manifest.chars, w = v => `${(v / 1e4).toFixed(1)} 万字`, pg = P => 'P' + P.map(p => p[0] === p[1] ? p[0] : p.join('–')).join('、'), no1 = t => !r.missing.some(m => m.includes(t));
  return h('div.rp.rd2', null, h('h1', null, r.missing.length ? '正式实验还不能开始' : '正式实验可以开始'), h('p.sum', null, r.missing.length ? '下面几项齐备之前，程序不会发起真实的模型调用。' : '在命令行中建立并运行，界面不会自动发起调用。'),
    h('ol.gate', null, gate(true, '两种方案的程序、评阅与对照页', '已用模拟数据走通'), gate(true, '规划输入已冻结', `第 1 版，SHA-256 ${r.manifest.shared_input_sha256.slice(0, 12)}…`), gate(no1('评价标准'), c.confirmed ? '评价标准与两份清单已由教师确认' : '评价标准与两份清单待教师确认', c.confirmed ? c.confirmed.at : `第 ${c.version} 版草案，${c.drafted_by}`), gate(no1('负责人'), no1('负责人') ? '模型与额度已批准' : '模型与额度待负责人批准', `规划已调用 ${r.budget.calls} 次，上限 ${r.budget.max_calls} 次；标价上限 ${r.budget.max_usd} 美元`)),
    h('section', null, h('h2', null, '两种方案各看到什么'), h('div.ins', null, h('div.inA', { style: `flex:${ch.A}` }, h('b', null, `两种方案都有，逐字相同，${w(ch.A)}`), h('p', null, `H 的自述，12 章章名，${n.知识点} 个知识点的名称，${n.教材小节} 个教材小节和 ${n.视频} 讲视频，任务说明与输出格式`)), h('div.inB', { style: `flex:${ch.B - ch.A}` }, h('b', null, `只有方案 B 有，${w(ch.B - ch.A)}`), h('p', null, `${n.关系.toLocaleString()} 条课程关系：先修、用到、对比。附一句说明：可以参考，也可以不采用`))), h('p.mut', null, '两种方案都看不到：人工示范路线、演示用的标签和推荐语、学习目标、教材正文。')),
    h('details', null, h('summary', null, '资源清单按章的数量'), h('table.runs', null, h('thead', null, h('tr', null, h('th', null, '章'), h('th', null, '教材小节'), h('th', null, '王卓视频'))), h('tbody', null, r.chapters.map(e => h('tr', null, h('th', null, `第 ${e.id} 章 ${e.title}`), h('td', null, e.book), h('td', null, e.video || '无')))))),
    h('section', null, h('h2', null, '共同基础', h('small', null, '走哪条路线都需要')), h('table.crit', null, h('tbody', null, c.common.map(i => h('tr', null, h('th', null, i.id), h('td', null, i.text, h('small', null, i.why)), h('td.pp', null, pg(i.pages))))))),
    h('section', null, h('h2', null, '任务所需基础', h('small', null, '选了某个任务才需要，可以用到时补看')), h('table.crit', null, h('tbody', null, c.task.map(i => h('tr', null, h('th', null, i.id), h('td.tk', null, i.task), h('td', null, i.text, h('small', null, i.why)), h('td.pp', null, pg(i.pages))))))),
    h('section', null, h('h2', null, '评分表'), h('table.crit', null, h('tbody', null, c.dimensions.map(d => h('tr', null, h('td.tk', null, d.title), h('td', null, d.question, h('small', null, d.guide.join('；'))), h('td.pp', null, `证据：${d.evidence}`)))))),
    h('section', null, h('h2', null, '用模拟数据试走流程'), h('div.do', null, h('button.plain', { id: 'mk', onclick: () => A.simulate('revealed') }, '生成一套完整的'), h('button.plain', { id: 'mk2', onclick: () => A.simulate('run') }, '生成一套待评阅的'))));
}
