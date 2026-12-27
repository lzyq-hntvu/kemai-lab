import { h, s, add, put, api, store, kind, st, G, head, btn, lk, seg, tabs, table, picker, current, dotmap, toast } from './core.js';
const pan = (...k) => h('div.pan.stack', ...k);
export const go = (p, name) => { if (name) store.cur = name; if (location.hash === '#/' + p) dispatchEvent(new HashChangeEvent('hashchange')); else location.hash = '#/' + p; };

// ================================================================ 导览
const QA = [
  ['为什么要同时建三种图谱？', '三种图谱各答一类问题：知识图谱说「有什么、谁包含谁」，问题图谱说「哪些知识要一起用」，能力图谱说「学到什么程度、为了什么」。', [['实验 X9 看三者的信息增量', 'lab?X9'], ['在三图谱联动里从一个知识点走到问题和能力', 'graphs']]],
  ['为什么建设和运行要用不同的数据结构？', '建设端要保留引文、推断标记、分解关系，方便专家审核；运行端要快速按标签找题、找资源、算掌握率，所以拆成节点、边、标签和绑定四张表。', [['转换工坊对照同一节点的两种形态', 'bridge'], ['实验 X1 看哪些字段过不去', 'lab?X1']]],
  ['为什么一个知识点能同时挂多种资源？', '题目、课件、教材都不直接连图，它们各自绑定到「标签」。标签的 ID 与节点 ID 相同，所以一个节点能汇集任意类型的内容。', [['标签与资源里打开一个知识点', 'tags']]],
  ['资源挂上之后，系统怎么真正用起来？', '挂标签只让内容可被检索。要让学生用到，还需要发布活动、设定页段、把题目抽进练习，并等次日批处理更新掌握率。', [['教学运行里走一遍完整流程', 'run'], ['实验 X4 看定位粒度的影响', 'lab?X4']]],
  ['更新知识图谱时，原有资产会怎样？', '整体替换会重新分配节点 ID。旧题目、页段、掌握记录还指向旧 ID，于是悬空。能否保住，取决于有没有新旧节点的映射。', [['更新影响里改一个名字试试', 'impact'], ['实验 X3 比较五种策略', 'lab?X3']]],
  ['去掉知识图谱，哪些教学功能真的受影响？', '去掉先修等语义边，原有功能几乎不变；只删图、留标签，检索、组卷和掌握率照常；连标签一起删，功能全部失效。', [['消融台对一个知识点逐项删除', 'ablate'], ['实验 X5 看总体比例', 'lab?X5']]]];

export async function home(el) {
  const { counts: c, preset } = await api('state');
  const box = (t, a, n, p, q) => h('a', { href: '#/' + p }, h('span' + (q ? '.g' + q : ''), t), h('em', n));
  const ar = () => s('svg', { viewBox: '0 0 24 24' }, s('path', { d: 'M3 12h17m-6-6 6 6-6 6', fill: 'none', stroke: 'var(--ink3)', 'stroke-width': 1.6 }));
  add(el, [head('一本教材怎样变成可运行的课程', '课脉实验台用严蔚敏《数据结构》的真实数据，把星光「建图谱」到小雅「用图谱」的过程拆开来看。每一步都能改输入、看中间结果、重复实验。'),
    pan(h('div.flow',
      h('div.fb', h('h3', '材料'), box('教材', 0, '4,388 段', 'gen'), box('课件', 0, '12 份', 'tags')), ar(),
      h('div.fb', h('h3', '建设端（星光）'), box(G(1), 0, `${c.node1} 节点`, 'graphs', 1), box(G(2), 0, `${Math.max(0, c.node2 - 3)} 问题`, 'graphs', 2), box(G(3), 0, `${c.node3} 节点`, 'graphs', 3)), ar(),
      h('div.fb', h('h3', '运行端（小雅）'), box('转换与导入', 0, '5 列模板', 'bridge'), box('标签与绑定', 0, `${(c.question_label + c.resource_label).toLocaleString()} 条`, 'tags')), ar(),
      h('div.fb', h('h3', '教学使用'), box('练习与掌握度', 0, `${c.question} 题`, 'run'), box('更新与失效', 0, `${c.orphan} 个孤儿标签`, 'impact'), box('功能消融', 0, '15 项功能', 'ablate')))),
    h('div.cols.b', pan(h('h2', '六个核心问题'), h('div', QA.map(([q, a, ls], i) => {
      const ta = h('textarea', { rows: 2, placeholder: '先写下你的判断，再去操作，回来修改', value: localStorage['qa' + i] || '', oninput: e => localStorage['qa' + i] = e.target.value, 'aria-label': '我的判断：' + q });
      return h('details.qa', h('summary', q), h('div', ta, h('div', h('strong', '去验证　'), ls.map(([t, p], j) => [j ? '；' : '', h('a', { href: '#/' + p }, t)])), h('details.pl', h('summary', '看参考结论'), h('p', { style: 'padding-top:6px' }, a))));
    }))),
    h('div.stack.l', pan(h('h2', '三种标记'), h('dl.kv', h('dt', kind('复现')), h('dd', '有原平台实测证据，附出处'), h('dt', kind('推断')), h('dd', '按现有证据给出的一种可能实现，不代表厂商算法'), h('dt', kind('创新')), h('dd', '原平台没有，本项目新增')), h('p.mut.sm', '每次操作的内部步骤和标记都显示在右侧「机制追踪」。')),
      pan(h('h2', '沙箱'), sandbox(preset, c)))),
  ]);
}
export function sandbox(preset) {
  const name = h('input', { type: 'text', placeholder: '快照名', maxLength: 40, 'aria-label': '快照名', style: 'width:130px' }), list = h('div.stack');
  const ref = async () => { const r = await api('state', {}, 1); put(list, r.snapshots.length ? r.snapshots.map(n => h('div.row.sb', h('span', n), lk('恢复', async () => { if (confirm(`用快照「${n}」覆盖当前沙箱？`)) { await api('restore', { name: n }); toast('已恢复'); go('home'); } }))) : h('p.mut.sm', '还没有快照')); };
  ref();
  const rs = p => async () => { if (!confirm('重置会清除你在沙箱中的全部改动，快照保留。继续？')) return; const r = await api('reset', { preset: p }); store.traces = r.log.map(x => x.trace).reverse(); store.onTrace(); toast('已重置'); go('home'); };
  return [h('p.mut.sm', preset === 'asis' ? '当前：原平台现状。重放了知识图谱写回、30 题写回与 7 次问题图谱导入。' : '当前：教学运行版。在原平台现状上补齐了 274 题问题图谱、能力图谱、课件页段和 176 道派生题。'),
    h('div.row', btn('重置为教学运行版', rs('full')), btn('重置为原平台现状', rs('asis'))), h('div.row', name, btn('存快照', async () => { await api('snapshot', { name: name.value.trim() }); name.value = ''; toast('已保存'); ref(); })), list];
}

// ================================================================ 证据复核
export async function audit(el) {
  add(el, h('div.mut', '正在从原始文件重算…'));
  const { items } = await api('audit_all'), T = { 推翻: 'crit', 修正: 'warn', 补充: '', 确认: 'good', 未解: '' };
  let f = '全部'; const list = h('div.stack');
  const draw = () => put(list, items.filter(i => f === '全部' || i.verdict === f).map(i => h('details.pan', { open: i.verdict === '推翻' },
    h('summary', { style: 'cursor:pointer' }, st(i.verdict, T[i.verdict]), h('strong', '　' + i.claim)),
    h('div.stack', { style: 'padding-top:12px' }, h('p', i.note), table(['现场重算', '结果'], i.rows), h('p.mut.sm', '原说法出处：' + i.source)))));
  draw();
  put(el, head('证据复核', '资料包中的报告先当作待检验的说法。下面每个数字都在打开本页时从原始文件重新计算。'), seg(['全部', '推翻', '修正', '补充', '确认', '未解'].map(k => [k, k === '全部' ? k : `${k} ${items.filter(i => i.verdict === k).length}`]), f, v => { f = v; draw(); }), list);
}

// ================================================================ 教材 → 图谱
const hl = (t, q) => { const n = q && t.indexOf(q.slice(0, 14)); if (!q || n < 0) return t; const m = Math.min(t.length, n + q.length); return [t.slice(0, n), h('mark', t.slice(n, m)), t.slice(m)]; };
export async function gen(el) {
  const inf = await api('gen_info');
  add(el, [head('教材怎样变成知识点', '星光用大模型生成图谱，提示词与算法不可见。这里先追溯真实产物的来源，再用一套透明规则处理同一段教材，看清哪些工作靠规则就够，哪些必须理解。'),
    tabs([['prov', '溯源', prov], ['ext', '规则抽取', ext], ['pre', '先修推断', pre], ['cross', '同名误绑', cross], ['llm', '大模型抽取', llm]])]);
  async function prov(e) {
    const cur = await current(), out = h('div.stack.l');
    const show = async n => {
      store.cur = n; const r = await api('gen_provenance', { name: n }), k = r.node;
      put(out, h('div.cols', pan(h('h2', k.name), h('dl.kv', h('dt', '位置'), h('dd', k.path.join(' › ') || '顶层'), h('dt', '定义'), h('dd', k.desc || '（无）'), h('dt', '教学目标'), h('dd', k.objective || '（无）'), h('dt', '命名方式'), h('dd', r.literal == null ? '无引文，无法判断' : r.literal ? '摘取：名称出现在引文段落中' : '概括：引文段落中没有这个名称'), k.children.length > 0 && [h('dt', '下级'), h('dd', h('div.chips', k.children.map(c => h('button.chip.t1', { onclick: () => { p.set(c); show(c); } }, c))))]),
        h('h3', '语义边'), r.edges.length ? table(['关系', '另一端'], r.edges.map(x => [(x.type === '先修' ? (x.dir === '入' ? '先修（先学它）' : '先修于（之后学）') : x.type), h('span', lk(x.name, () => { p.set(x.name); show(x.name); }), x.far && '　跨章')])) : h('p.mut', '没有语义边')),
      h('div.stack.l', r.sources.length ? r.sources.map(x => pan(h('div.row.sb', h('h3', `${x.section || ''}　原书第 ${x.page} 页`), h('span.mut.sm', x.para === x.actual ? `第 ${x.para} 段` : `标注第 ${x.para} 段，实为第 ${x.actual} 段`)), x.context.map(c => h('p' + (c.hit ? '' : '.mut.sm'), { style: 'max-width:none' }, c.hit ? hl(c.text, x.quote) : c.text.slice(0, 160))))) : pan(h('p', k.inferred ? '没有引文，星光标记为「推断生成」。' : '没有引文。')),
        pan(h('h3', '被谁使用'), h('p', `${r.uses.problems.length} 个问题、${r.uses.abilities.length} 个能力点引用了它。`), h('div.chips', r.uses.problems.slice(0, 6).map(q => h('span.chip.t2', { style: 'cursor:default' }, q.name)), r.uses.abilities.map(q => h('span.chip.t3', { style: 'cursor:default' }, q.name + (q.primary ? '（主责）' : '')))))))); };
    const p = picker(1, r => show(r.name), '搜索知识点', cur?.name || '');
    add(e, [h('div.row', { style: 'max-width:420px' }, p), out, pan(h('h2', '全图统计：名称是摘取还是概括'), table(['深度', '摘取', '概括', '无引文'], Object.entries(inf.naming).map(([d, v]) => [['章', '模块', '第 2 层', '第 3 层', '第 4 层', '第 5 层', '第 6 层'][d], v['摘取'], v['概括'], v['无引文']])), h('p.mut.sm', '层级越细，概括命名越多。概括出来的名称在教材里搜不到，后续检索资源、匹配标签都会受影响。'))]);
    if (cur) await show(cur.name);
  }
  async function ext(e) {
    let i = inf.sections.findIndex(x => x.title.startsWith('7.3')), on = new Set(Object.keys(inf.rules)), src = 'book', mh = 1;
    const out = h('div.stack.l'), ta = h('textarea', { rows: 6, placeholder: '粘贴任意中文教材文字，每段一行', hidden: true }), sel = h('select', { onchange: x => { i = +x.target.value; } }, inf.sections.filter(x => x.level < 4).map(x => h('option', { value: x.i, selected: x.i === i }, '\u3000'.repeat(x.level - 1) + x.title + `（${x.nodes}）`)));
    const run = async () => {
      const r = await api('gen_extract', src === 'book' ? { section: i, rules: [...on], min_hits: mh } : { text: ta.value, rules: [...on], min_hits: mh }), m = r.metrics;
      let ck = '全部'; const lst = h('div'); const dl = () => put(lst, table(['候选', '英文', '依据规则', '证据', '名词索引', ...(m ? ['对应的星光知识点'] : [])], r.candidates.filter(c => ck === '全部' || !c.match).map(c => [c.name, c.en, [...new Set(c.hits.map(x => inf.rules[x.rule][0]))].join('、'), h('span.sm', `［${c.hits[0].para}］${c.hits[0].quote}`), c.index ? '有' : '', ...(m ? [c.match ? [h('span', c.gold), h('span.mut.sm', c.match === 2 ? '　精确' : '　近似')] : h('span.mut', '无对应')] : [])]), { scroll: true })); dl();
      put(out, m && pan(h('div.stats', [['候选', m.n], ['星光知识点', m.gold], ['精确召回', m.recall + '%'], ['含近似召回', m.recallLoose + '%'], ['候选准确率', m.precision + '%']].map(([a, b]) => h('div', h('span', a), h('b.big', b))))),
        pan(h('div.row.sb', h('h2', `规则找到的候选（${r.candidates.length}）`), m && seg([['全部', '全部'], ['x', '只看无对应']], ck, v => { ck = v; dl(); })), lst),
        m && pan(h('h2', `规则漏掉的知识点（${r.gold.filter(g => !g.hit).length}）`), h('div.chips', r.gold.filter(g => !g.hit).map(g => h('button.chip' + (g.literal ? '.t1' : '.off'), { title: g.literal ? '名称在本节原文中出现过' : '名称在本节原文中不存在', style: 'cursor:pointer', onclick: () => { store.cur = g.name; go('gen'); } }, g.name))), h('p.mut.sm', '实底：原文出现过，可以靠补充规则找回。虚线：原文没有这个说法，只能靠概括。')));
    };
    add(e, [pan(h('div.row', seg([['book', '教材章节'], ['own', '自己的文本']], src, v => { src = v; sel.hidden = v !== 'book'; ta.hidden = v === 'book'; }), sel, h('label.f', '至少命中', h('input', { type: 'number', min: 1, max: 9, value: 1, onchange: x => mh = +x.target.value }), '次'), btn('运行抽取', run, 'p')), ta,
      h('div.row', Object.entries(inf.rules).map(([k, v]) => h('label.f', { title: v[1] }, h('input', { type: 'checkbox', checked: true, onchange: x => x.target.checked ? on.add(k) : on.delete(k) }), v[0])))), out,
      btn('按章跑完全书', async () => { const r = await api('gen_all'); put(all, pan(h('h2', '全书分章基准'), table(['章', '候选', '星光知识点', '精确召回 %', '含近似召回 %', '候选准确率 %', '漏掉', '其中原文没有该名称'], r.rows.map(x => [x.chapter, x.n, x.gold, x.recall, x.recallLoose, x.precision, x.missed, x.abstract])))); })]);
    const all = h('div'); e.append(all); await run();
  }
  async function pre(e) {
    const o = { chapter: '', basis: 'desc', scope: 'sibling', order: true }, out = h('div.stack.l');
    const run = async () => { const r = await api('gen_prereq', o); let f = 't';
      const L = h('div'), d = () => put(L, f === 'm' ? table(['先修', '后续'], r.missed.map(x => [x.from, x.to]), { scroll: true }) : table(['先修', '后续', '判断依据', '真实图谱'], r.pred.filter(x => f === 'a' || (f === 't') === x.true).map(x => [x.from, x.to, h('span.sm', '…' + x.why + '…'), x.true ? st('有此边', 'good') : x.reversed ? st('方向相反', 'crit') : st('没有此边')]), { scroll: true })); d();
      put(out, pan(h('div.stats', [['推断', r.n], ['真实先修边', r.true], ['相同', r.hit], ['查准', r.precision + '%'], ['查全', r.recall + '%'], ['方向相反', r.reversed]].map(([a, b]) => h('div', h('span', a), h('b.big', b))))), pan(seg([['t', '推断正确'], ['f', '多推的'], ['m', '漏掉的']], f, v => { f = v; d(); }), L)); };
    add(e, [pan(h('p', '规则：若 A 的名称出现在 B 的定义里，且 A 在教材中先出现，就推断「先学 A，再学 B」。改变条件，观察查准与查全怎样此消彼长。'), h('div.row', h('select', { 'aria-label': '章', onchange: x => { o.chapter = x.target.value; run(); } }, h('option', { value: '' }, '全书'), inf.chapters.map(c => h('option', c))), seg([['desc', '看定义'], ['quote', '看引文']], 'desc', v => { o.basis = v; run(); }), seg([['sibling', '同一父节点'], ['module', '同一模块'], ['chapter', '同一章']], 'sibling', v => { o.scope = v; run(); }), h('label.f', h('input', { type: 'checkbox', checked: true, onchange: x => { o.order = x.target.checked; run(); } }), '要求先出现'))), out]);
    await run();
  }
  async function cross(e) {
    const { rows } = await api('gen_cross');
    add(e, [h('p', '边按名称连接。名称全图唯一，仍可能连错对象：同一个词在不同章节可以指不同的概念。全书只有 14 条跨章边，逐条对照两端定义后，6 条指向了错误的同名概念。'),
      rows.map(r => pan(h('div.row', st(r.verdict ? '指错对象' : '未见问题', r.verdict ? 'crit' : 'good'), h('strong', `${r.from} — ${r.type} → ${r.to}`), r.verdict && h('span.mut', r.verdict)), h('div.cols', h('div', h('h3', r.from + '　', h('span.mut.sm', r.fromChapter)), h('p.sm', r.fromDesc)), h('div', h('h3', r.to + '　', h('span.mut.sm', r.toChapter)), h('p.sm', r.toDesc)))))]);
  }
  async function llm(e) {
    const c = inf.llm, out = h('div.stack.l'), i = inf.sections.findIndex(x => x.title.startsWith('7.3')), sel = h('select', inf.sections.filter(x => x.level > 1).map(x => h('option', { value: x.i, selected: x.i === i }, x.title)));
    const run = rp => async () => { const r = await api('gen_llm', { section: +sel.value, replay: rp }); put(out, pan(h('div.row', st(r.meta.mode, r.meta.mode === '真实调用' ? 'good' : 'warn'), h('span', `${r.meta.model}　${r.meta.at}`)), h('p', `得到 ${r.items.length} 个知识点；引文能在原段落逐字找到的 ${r.quoteOk} 个。精确召回 ${r.metrics.recall}%，含近似 ${r.metrics.recallLoose}%。`), table(['知识点', '定义', '段', '引文核对', '对应的星光知识点'], r.items.map(x => [x.name, x.description, x.para, x.quoteOk ? st('一致', 'good') : st('找不到', 'crit'), x.gold || h('span.mut', '无对应')]), { scroll: true }))); };
    add(e, [pan(h('p', '可选功能。接入任何兼容 OpenAI chat/completions 的服务（含本机 Ollama、vLLM），对同一节教材做抽取，并逐条核对引文是否真实存在。'), h('div.row', c.ready ? st('已配置 ' + c.model, 'good') : st('未配置，其余功能不受影响'), sel, btn('运行（有存档则回放）', run(true), 'p'), btn('强制重新调用', run(false))),
      !c.ready && h('pre', 'KEMAI_LLM_BASE=http://127.0.0.1:11434/v1\nKEMAI_LLM_MODEL=模型名\nKEMAI_LLM_KEY=密钥（本机服务可不填）'), h('p.mut.sm', '点击后，所选章节的教材文字会发送到你配置的服务地址；若为付费服务会产生费用。结果会存档，并标明是「真实调用」还是「回放」。')), out]);
  }
}

// ================================================================ 三图谱联动
export async function graphs(el) {
  let t = 1, uid = null, mode = 'nq'; const map = h('div'), ego = h('div.stack.l'), pk = h('div.grow'), scale = h('div.lg');
  const T = (await api('tree', { type: 1 }, 1)).nodes;
  const cur = await current(); uid = cur?.id;
  const SC = { nq: ['题目数', n => n.nq, [0, 1, 3, 6], ['0', '1–2', '3–5', '6 以上']], nr: ['资源数', n => n.nr, [0, 1, 2, 3], ['0', '1', '2', '3 以上']] };
  const dm = () => { const [nm, f, b, lb] = SC[mode]; const v = n => { const x = f(n); return [['--s0', '--s1', '--s2', '--s4'][b.filter(y => x >= y).length - 1], `${nm} ${x}`]; }; put(map, dotmap(T, v, n => show(n.id), uid)); put(scale, h('span', nm), lb.map((l, i) => h('span', h('i', { style: `background:var(${['--s0', '--s1', '--s2', '--s4'][i]})` }), l))); };
  const setT = v => { t = v; put(pk, picker(t, r => show(r.id), '搜索' + ['', '知识点', '问题', '能力'][t])); };
  const chip = n => h('button.chip.t' + n.t, { onclick: () => show(n.id) }, n.name);
  async function show(id) {
    uid = id; const [g, n] = await Promise.all([api('ego', { uid: id }), api('node', { uid: id }, 1)]);
    if (n.type === 1) store.cur = n.name; if (n.type !== t) { setT(n.type); put(sg, mk()); }
    map.querySelector('.cur')?.classList.remove('cur'); map.querySelector(`[data-id="${id}"]`)?.classList.add('cur');
    const N = Object.fromEntries(g.nodes.map(x => [x.id, x])), pick = f => [...new Set(g.edges.filter(f).map(e => e.a === id ? e.b : e.a))].map(x => N[x]).sort((a, b) => (a.lv || 0) - (b.lv || 0));
    const up = e => e.b === id, dn = e => e.a === id, is = (...k) => e => k.includes(e.en), and = (a, b) => e => a(e) && b(e), Z = [];
    const z = (c, r, title, L, dash, keep) => Z.push(L.length || keep ? h('div.z', { style: `grid-column:${c};grid-row:${r}`, 'data-d': L.length ? dash || '' : 'x' }, h('h3', `${title}（${L.length}）`), L.length ? h('div.chips', L.map(chip)) : h('span.mut.sm', '图谱里没有这样的边')) : null);
    if (n.type === 1) { z(1, 1, '所属能力', pick(is('ak', 'ak1')), 'n'); z(2, 1, '上级', pick(and(up, is('bh')))); z(3, 1, '相关 / 同义', pick(is('xg', 'ty'))); z(1, 2, '先修：先学这些', pick(and(up, is('xx'))), 'in', 1); z(3, 2, '后续：学完可学', pick(and(dn, is('xx'))), 'out', 1); z(2, 3, '下级', pick(and(dn, is('bh')))); z(3, 3, '涉及它的问题', pick(is('pk'))); }
    else if (n.type === 2) { z(1, 1, '考查的能力', pick(is('ap')), 'n'); z(2, 1, '上级问题 / 所在层', pick(and(up, is('gl', 'bh')))); z(3, 2, '用到的知识点', pick(is('pk'))); z(2, 3, '下级问题', pick(and(dn, is('gl', 'bh')))); }
    else { z(2, 1, '上级', pick(and(up, is('bh')))); z(1, 2, '主责知识点', pick(is('ak1')), 'n'); z(3, 2, '次要知识点', pick(is('ak')), 'n'); z(2, 3, '下级', pick(and(dn, is('bh')))); z(3, 3, '用来考查的问题', pick(is('ap')), 'n'); }
    const sv = s('svg'), c = h('div.z.c', { style: 'grid-column:2;grid-row:2' }, h('span.g' + n.type, n.name)), E = h('div.ego', sv, Z, c);
    const line = () => { const b = E.getBoundingClientRect(), m = c.getBoundingClientRect(), cx = m.x + m.width / 2 - b.x, cy = m.y + m.height / 2 - b.y; put(sv, s('defs', {}, s('marker', { id: 'ar', viewBox: '0 0 8 8', refX: 7, refY: 4, markerWidth: 8, markerHeight: 8, orient: 'auto' }, s('path', { d: 'M0 0 8 4 0 8z', fill: 'var(--ink2)' }))),
      Z.filter(q => q && q.dataset.d !== 'x').map(q => { const r = q.getBoundingClientRect(), L = r.x - b.x, R = L + r.width, T = r.y - b.y, B = T + r.height, qx = R < m.x - b.x ? R : L > m.right - b.x ? L : (L + R) / 2, qy = B < m.y - b.y ? B : T > m.bottom - b.y ? T : (T + B) / 2, sx = qx <= m.x - b.x ? m.x - b.x : qx >= m.right - b.x ? m.right - b.x : cx, sy = sx === cx ? (qy < cy ? m.y - b.y : m.bottom - b.y) : Math.max(m.y - b.y + 10, Math.min(m.bottom - b.y - 10, qy)), d = q.dataset.d;
        return s('line', { ...(d === 'in' ? { x1: qx, y1: qy, x2: sx, y2: sy } : { x1: sx, y1: sy, x2: qx, y2: qy }), stroke: 'var(--ink2)', 'stroke-width': d === 'in' || d === 'out' ? 2 : 1.2, 'stroke-dasharray': d === 'n' ? '4 4' : null, 'marker-end': d === 'in' || d === 'out' ? 'url(#ar)' : null }); })); };
    const lost = n.lost;
    put(ego, pan(E, h('p.mut.sm', '点击任一方块继续走。粗箭头为学习先后；虚线为原生 JSON 旁路补充的关联，平台导入模板不携带。')),
      pan(h('div.row.sb', h('h2', n.name), h('div.row', n.type === 1 && [h('a', { href: '#/gen' }, '看教材来源'), h('a', { href: '#/tags' }, '看题目与资源'), h('a', { href: '#/ablate' }, '做消融')])),
        h('dl.kv', h('dt', '图谱'), h('dd', G(n.type)), h('dt', '路径'), h('dd', n.path.map(x => x.name).join(' › ') || '顶层'), n.desc && [h('dt', n.type === 2 ? '答案' : '描述'), h('dd', n.desc)], n.props.map(x => [h('dt', x.cn), h('dd', x.value || '（空）')]), n.type === 1 && [h('dt', '标签绑定'), h('dd', `${n.nq} 题，${n.nr} 份资源`)], h('dt', '节点 ID'), h('dd.num', n.id)),
        lost && h('details.pl', h('summary', '导入时丢掉的信息'), h('dl.kv', { style: 'padding-top:8px' }, h('dt', '重难点'), h('dd', lost.keyPoint), h('dt', '情境'), h('dd', lost.contexts.join('、')), h('dt', '单元'), h('dd', lost.unit), h('dt', '教材引文'), h('dd', lost.sources.map(x => h('div', `［${x.para}］${x.quote}`)))))));
    new ResizeObserver(line).observe(E); line();
  }
  const mk = () => seg([[1, G(1)], [2, G(2)], [3, G(3)]], t, async v => { setT(v); const r = (await api('tree', { type: v }, 1)).nodes; const f = r.find(x => x.level === (v === 3 ? 3 : v === 2 ? 2 : 1)); if (f) show(v === 1 && uid ? (await current()).id : f.id); }), sg = h('div', mk());
  setT(1);
  add(el, [head('三图谱联动', '从任意一点出发，看它在知识、问题、能力三张图里的位置。'), h('div.row', sg, pk), ego,
    pan(h('div.row.sb', h('h2', '全图点阵：每个方块是一个知识点'), h('div.row', scale, seg([['nq', '按题目数'], ['nr', '按资源数']], mode, v => { mode = v; dm(); }))), map)]);
  dm(); if (uid) await show(uid);
}
