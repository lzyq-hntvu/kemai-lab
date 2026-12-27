// 自主图谱与星光图谱的比较：汇总表＋逐个知识点并排查看
const $ = document.querySelector.bind(document), m = $('#m');
document.documentElement.dataset.t = localStorage.theme || 'light';
const h = (sel, a, ...k) => { const [t, ...c] = sel.split('.'), e = document.createElement(t || 'div'); if (c.length) e.className = c.join(' '); if (a === null || typeof a !== 'object' || a.nodeType || Array.isArray(a)) { k.unshift(a); a = {}; } for (const [n, v] of Object.entries(a)) if (v != null && v !== false) n.startsWith('on') ? e.addEventListener(n.slice(2), v) : e.setAttribute(n, v); for (const x of k.flat(9)) if (x != null && x !== false) e.append(x.nodeType ? x : String(x)); return e; };
const pct = (a, b) => b ? (a / b * 100).toFixed(1) + '%' : '—', of = (a, b) => `${a}（${pct(a, b)}）`;
const table = (rows, head = ['', '自主图谱', '星光图谱']) => h('table', h('tr', head.map((x, i) => h('th' + (i ? '.n' : ''), x))), rows.map(r => h('tr', r.map((x, i) => h('td' + (i ? '.n' : ''), x)))));
(async () => {
  let r = await fetch('api/compare'), D = await r.json();
  if (!r.ok) { m.replaceChildren(h('p', D.error)); return; }
  const id = D.workspace, G = await (await fetch('api/graph?ws=' + encodeURIComponent(id))).json(), g = G.graph || G;
  const a = D.auto, s = D.star, I = D.index, M = D.match, E = D.edges, X = D.exam, ju = Object.keys(E);
  const A = new Map(g.nodes.map(n => [n.id, n])), S = new Map(D.star_nodes.map(n => [n.id, n]));
  const pre = (edges, i, k) => edges.filter(e => e[1] === 'prerequisite' && e[k ? 0 : 2] === i).map(e => e[k ? 2 : 0]);
  const ge = g.edges.filter(e => e.status === 'accepted').map(e => [e.from, e.type, e.to]);
  const card = (T, n, edges, src, kind) => n ? h('div.c', h('span.sm.mut', kind), h('h2', n.name), h('p', n.definition), n.facts?.length > 0 && h('ul', n.facts.map(f => h('li', f.text))), h('h3', '先修'), pre(edges, n.id).length ? h('ul', pre(edges, n.id).map(i => h('li', T.get(i)?.name))) : h('p.mut', '没有给出'), h('h3', '教材依据'), src(n), kind === '自主图谱' && h('a', { href: `./#/${encodeURIComponent(id)}/n/${encodeURIComponent(n.name)}` }, '在工坊中查看原页')) : h('div.c', h('span.sm.mut', kind), h('p.mut', '没有对应的知识点'));
  const sA = n => n.sources.length ? h('div.stack', n.sources.slice(0, 3).map(x => h('p.mut', `第 ${x.printed} 页：“${x.quote}”`))) : h('p.mut', '推断'), sS = n => n.quote ? h('p.mut', `第 ${n.pages[0] ?? '？'} 页：“${n.quote}”`) : h('p.mut', n.basis === 'inferred' ? '标为推断，没有引文' : '没有引文');
  const back = {}; for (const [i, [v, t]] of Object.entries(D.pairs.auto)) if (v === 'same') (back[t] ??= i);
  const list = [...Object.entries(D.pairs.auto).map(([i, [v, t]]) => ({ k: v === 'absent' ? 'a' : v, a: i, s: t, t: A.get(i)?.name })), ...Object.entries(D.pairs.star).filter(([i, [v]]) => v !== 'same' || !back[i]).map(([i, [v, t]]) => ({ k: v === 'absent' ? 's' : v, a: t, s: i, t: S.get(i)?.name }))].filter(x => x.t);
  const f = h('select', { 'aria-label': '对应情况', onchange: () => draw() }, [['', '全部对应情况'], ['same', '两套都有'], ['part', '一方粒度更粗'], ['a', '只在自主图谱中'], ['s', '只在星光图谱中']].map(([v, t]) => h('option', { value: v }, t))), i = h('input', { type: 'search', placeholder: '找知识点', oninput: () => draw() }), ls = h('div.stack', { style: 'gap:0' }), l = h('div.l', i, f, ls), box = h('div.pick', l);
  const show = (x, b) => { ls.querySelector('.on')?.classList.remove('on'); b?.classList.add('on'); box.replaceChildren(l, card(A, A.get(x.a), ge, sA, '自主图谱'), card(S, S.get(x.s), D.star_edges, sS, '星光图谱')); };
  const draw = () => { const R = list.filter(x => (!f.value || x.k === f.value) && (!i.value || x.t.includes(i.value.trim()))); ls.replaceChildren(h('span.sm.mut', `${R.length} 条${R.length > 300 ? '，显示前 300 条' : ''}`), ...R.slice(0, 300).map(x => { const b = h('button', { type: 'button', onclick: () => show(x, b) }, x.t); return b; })); if (R[0]) show(R[0], ls.querySelector('button')); };
  m.replaceChildren(
    h('section', h('h1', '同一本教材的两套图谱'), h('p.mut', `自主图谱只依据教材 PDF 生成，已冻结为 ${D.release}；冻结之后才读取星光图谱。统计星光的知识点数时不含章、模块两层，但判断它有没有某项内容时这两层也算在内。`)),
    h('section', h('h2', '覆盖'), table([
      ['教材书末索引术语，有对应知识点', of(I.auto.by_name + I.auto.same, I.auto.terms), of(I.star.by_name + I.star.same, I.star.terms)], ['其中名称直接相同', of(I.auto.by_name, I.auto.terms), of(I.star.by_name, I.star.terms)], ['索引术语，图谱中找不到', I.auto.absent, I.star.absent],
      ['在对方图谱中有同一知识点', of(M.auto_in_star.same || 0, M.auto_in_star.total), of(M.star_in_auto.same || 0, M.star_in_auto.total)], ['被对方更粗的知识点包含', of(M.auto_in_star.part || 0, M.auto_in_star.total), of(M.star_in_auto.part || 0, M.star_in_auto.total)], ['对方没有', of(M.auto_in_star.absent || 0, M.auto_in_star.total), of(M.star_in_auto.absent || 0, M.star_in_auto.total)]])),
    h('section', h('h2', '结构与关系'), table([['节点总数', a.nodes, s.nodes], ['重名节点', 0, s.duplicate_names], ['语义关系', a.edges, s.edges], ['先修关系', a.prerequisites, s.prerequisites], ['先修与目录上下级重合', of(a.prereq_equals_hierarchy, a.prerequisites), of(s.prereq_equals_hierarchy, s.prerequisites)], ['跨章关系', of(a.cross_chapter, a.edges), of(s.cross_chapter, s.edges)], ['有先修的节点', of(a.nodes_with_prereq, a.nodes), of(s.nodes_with_prereq, s.nodes)], ['没有任何语义关系的节点', of(a.no_semantic_edge, a.nodes), of(s.no_semantic_edge, s.nodes)], ['有教材引文的节点', of(a.with_quote, a.nodes), of(s.with_quote, s.nodes)]])),
    h('section', h('h2', '先修关系评审'), h('p.mut', `两套各抽 ${E[ju[0]].auto.n} 条，隐去来源、混排后由两个模型分别评审。这两个模型都参与过自主图谱的生成或复核，结果可能偏向自主图谱。`), table(ju.flatMap((j, k) => [[`评审${'甲乙'[k]}：成立`, pct(E[j].auto.valid, 1), pct(E[j].star.valid, 1)], [`评审${'甲乙'[k]}：成立且对教学有用`, pct(E[j].auto.useful, 1), pct(E[j].star.useful, 1)]]))),
    h('section', h('h2', '能否定位真题考点'), h('p.mut', `随机抽取 ${X.questions} 道考研真题，两套图谱用同一检索方法各取 8 个知识点，隐去来源后评审。`), table([['直接对应核心考点', of(X.auto.yes || 0, X.questions), of(X.star.yes || 0, X.questions)], ['只有相关知识点', of(X.auto.partial || 0, X.questions), of(X.star.partial || 0, X.questions)], ['没有合适的', of(X.auto.no || 0, X.questions), of(X.star.no || 0, X.questions)]])),
    h('section', h('h2', '逐个知识点对照'), box));
  draw();
})();
