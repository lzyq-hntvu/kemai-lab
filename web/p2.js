import { h, add, put, api, store, st, G, head, btn, lk, seg, tabs, table, picker, current, nq, toast, save, csv } from './core.js';
const pan = (...k) => h('div.pan.stack', ...k);
const stats = L => h('div.stats', L.map(([a, b]) => h('div', h('span', a), h('b.big', b))));
const LOST = '无';

// ================================================================ 转换工坊
export async function bridge(el) {
  add(el, [head('转换工坊', '同一份资产离开星光、进入小雅时，结构怎样改变，什么被带走，什么被丢下。'), tabs([['imp', '问题图谱导入', imp], ['shape', '同一节点的两种形态', shape], ['fid', '字段保真清单', fid]])]);
  async function imp(e) {
    const { files } = await api('bridge_files', {}, 1), HD = ['层级名称', '问题题干', '答案描述', '关联问题', '关联知识点'];
    let rows = [], pg = 0, o = { mode: 'cover', rules: 'baseline', base: 'empty', inject: 0, seed_: 1 }, src = 'full-28.xlsx';
    const grid = h('div'), out = h('div.stack.l'), per = 6;
    const draw = () => put(grid, h('div.tw', h('table', h('thead', h('tr', h('th'), HD.map(x => h('th', x)), h('th'))), h('tbody', rows.slice(pg * per, pg * per + per).map((r, i) => h('tr', h('td.n.mut', pg * per + i + 1), r.map((v, j) => h('td', { style: `width:${[11, 25, 24, 20, 20][j]}%` }, h('textarea', { rows: 2, value: v || '', 'aria-label': HD[j], style: 'font-size:12.5px;padding:4px 6px', onchange: x => { r[j] = x.target.value || null; } }))), h('td', lk('删行', () => { rows.splice(pg * per + i, 1); draw(); }))))))),
      h('div.row', btn('上一页', () => { pg = Math.max(0, pg - 1); draw(); }), h('span.num', `${pg + 1} / ${Math.max(1, Math.ceil(rows.length / per))}　共 ${rows.length} 行`), btn('下一页', () => { pg = Math.min(Math.ceil(rows.length / per) - 1, pg + 1); draw(); }), btn('加一行', () => { rows.splice(pg * per, 0, [rows[0]?.[0] || '课程全局层', '新问题？', '答案', null, null]); draw(); }), btn('下载为 xlsx', async () => { const r = await api('bridge_export', { rows }); save('问题图谱导入.xlsx', new Blob([Uint8Array.from(atob(r.b64), c => c.charCodeAt(0))])); })));
    const load = async id => { rows = structuredClone((await api('bridge_rows', { id }, 1)).rows); pg = 0; draw(); };
    const run = commit => async () => {
      if (commit && !confirm('将直接改写当前沙箱的问题图谱。继续？')) return;
      const r = await api('bridge_run', { rows, ...o, commit }), iss = r.issues, idn = Object.fromEntries(r.back.problems.map(p => [p.id, p.name]));
      put(out, pan(h('div.row', h('strong', '平台提示：'), h('span', `「${r.message}」`), r.hidden && st(`实际有 ${iss.length} 处内容没有写入或存在歧义`, 'crit'), !iss.length && r.ok && st('没有丢失', 'good'), r.injected > 0 && h('span.mut', `本次注入 ${r.injected} 处错误`)),
        r.ok && stats([['问题节点', r.problems], ['关联边', r.gl], ['知识点关联', r.kp], ['孤儿标签', r.orphans.length]]),
        r.real && h('p', `与原平台真实回读对照：关联边相同 ${r.real.same}/${r.real.gl}，多出 ${r.real.extra}；每题知识点数相同 ${r.real.kpSame}/${r.real.n}。`)),
        iss.length > 0 && pan(h('div.row.sb', h('h2', `被隐藏的问题（${iss.length}）`), btn('导出 CSV', () => save('导入问题清单.csv', csv(['类型', '所在题目', '内容', '建议修复'], iss.map(i => [i.type, i.row, i.value, i.fix]))))), table(['类型', '所在题目', '内容', '建议修复'], iss.map(i => [i.type, i.row, i.value, i.fix || h('span.mut', LOST)]), { scroll: true })),
        r.ok && pan(h('h2', '导入后读回来的样子'), h('p.mut.sm', '所有问题都落在同一层深度，层次只能从容器名称读出；分解关系以「关联」边存在。'), table(['所在容器', '问题', '关联到', '知识点数'], r.back.problems.map(p => [p.levelName, p.name, p.children.length ? h('div.sm', p.children.map(c => h('div', '→ ' + idn[c]))) : '', p.knowledge.length]), { scroll: true, max: 120 })));
      if (commit) toast('已写入沙箱');
    };
    const f = h('input', { type: 'file', accept: '.xlsx', hidden: true, onchange: async x => { const b = x.target.files[0]; if (!b) return; const u = new Uint8Array(await b.arrayBuffer()); let t = ''; for (let i = 0; i < u.length; i += 32768) t += String.fromCharCode(...u.subarray(i, i + 32768)); rows = (await api('bridge_rows', { b64: btoa(t) }, 1)).rows; pg = 0; draw(); toast(`读入 ${rows.length} 行`); x.target.value = ''; } });
    const rng = h('span.num', '0%');
    add(e, [pan(h('div.row', h('select', { 'aria-label': '文件', onchange: x => load(x.target.value) }, files.map(x => h('option', { value: x.id, selected: x.id === src }, x.name))), btn('上传 xlsx', () => f.click()), f), grid),
      pan(h('div.row', seg([['cover', '覆盖导入'], ['append', '追加导入']], o.mode, v => o.mode = v), seg([['baseline', '原平台规则'], ['strict', '先校验再写入'], ['repair', '修复并报告']], o.rules, v => o.rules = v), seg([['empty', '从空图谱开始'], ['sandbox', '接在沙箱现状上']], o.base, v => o.base = v)),
        h('div.row', h('label.f', '随机注入填写错误', h('input', { type: 'range', min: 0, max: 30, value: 0, oninput: x => { o.inject = x.target.value / 100; rng.textContent = x.target.value + '%'; } }), rng), h('label.f', '随机种子', h('input', { type: 'number', value: 1, onchange: x => o.seed_ = +x.target.value })), btn('试运行', run(false), 'p'), btn('写入沙箱', run(true))),
        h('p.mut.sm', '「试运行」在副本上执行。「原平台规则」已用 7 份真实测试文件核对：层级超过 5 种会拒绝，其余错误静默丢弃，仍提示「导入成功」。')), out]);
    await load(src); await run(false)();
  }
  async function shape(e) {
    const out = h('div.stack.l'), cur = await current();
    const show = async n => { const r = await api('bridge_shapes', { name: n }), j = x => h('pre', JSON.stringify(x, null, 1)); store.cur = n;
      put(out, h('div.cols', h('div.stack.l', pan(h('h2', '星光：为审核而设计'), h('p', '嵌套在父节点里，带定义、教学目标、教材引文；边按名称书写。'), j(r.star), h('h3', '相关的边'), j(r.starEdges))), h('div.stack.l', pan(h('h2', '小雅：为查询而设计（真实回读）'), h('p', '平铺成行，靠 parentNodeId 找上级；每个节点有独立 ID，边按 ID 书写。'), j(r.xiaoya), h('h3', '相关的边'), j(r.xiaoyaEdges.map(({ outNodeId, inNodeId, edgeEnName, edgeName, spoId, _out, _in }) => ({ spoId, outNodeId, inNodeId, edgeEnName, edgeName, '（起点）': _out, '（终点）': _in })))))),
        r.problem && h('div.cols', pan(h('h2.g2', '引用它的一个问题：星光'), j(r.problem)), pan(h('h2', '同一问题在 Excel 中'), table(['列', '内容'], ['层级名称', '问题题干', '答案描述', '关联问题', '关联知识点'].map((c, i) => [c, r.row[i] || h('span.mut', '空')])), h('p.mut.sm', '引文、重难点、情境、单元没有对应的列，到此为止。')))); };
    add(e, [h('div.row', { style: 'max-width:420px' }, picker(1, r => show(r.name), '搜索知识点', cur?.name)), out]); await show(cur?.name || '深度优先搜索').catch(() => show('深度优先搜索'));
  }
  async function fid(e) {
    const { fidelity: F } = await api('bridge_shapes', {}, 1);
    add(e, [h('p', '数量由原始文件与真实回读逐项计算。「未核对」表示现有材料不足以判断。'), pan(table(['图谱', '字段', '原始数量', '经过的列', '落到哪里', '保留', '说明'], F.map(f => [f.graph, f.field, f.total, f.xlsx || LOST, f.land || LOST, f.kept == null ? st('未核对', 'warn') : f.kept === f.total ? st('全部', 'good') : f.kept ? st(`${f.kept}`, 'warn') : st('丢失', 'crit'), f.note])))]);
  }
}

// ================================================================ 标签与资源
export async function tags(el) {
  add(el, [head('标签与资源', '题目、课件、教材都不直接连接图谱，它们绑定到标签；标签的 ID 等于节点 ID，图谱靠这个相等关系把内容汇集起来。'), tabs([['tag', '按标签查看', byTag], ['un', '未关联的题目', un], ['sm', '智能匹配标签', sm], ['res', '资源清单', res]])]);
  async function byTag(e) {
    let t = 1, q = '', orp = false; const L = h('div'), D = h('div.stack.l', h('p.empty', '从左侧选择一个标签。'));
    const list = async pick => { const r = await api('labels', { type: t, q, orphan: orp }, 1); put(L, h('p.mut.sm', `${r.total} 个标签${r.orphans ? `，其中 ${r.orphans} 个已没有对应节点` : ''}`), table(['标签', '题', '资源'], r.rows.map(x => [x.live || x.is_free ? x.name : h('span', x.name, '　', st('孤儿', 'crit')), x.nq, x.nr]), { scroll: true, on: i => show(r.rows[i].uid) })); if (pick) { const x = r.rows.find(y => y.name === pick) || r.rows[0]; x && show(x.uid); } };
    async function show(uid) {
      const r = await api('tag', { uid }), l = r.label; if (l.type === 1 && !r.orphan) store.cur = l.name;
      const again = () => show(uid), old = r.questions.length;
      put(D, pan(h('div.row', h('h2', l.name), r.orphan && st('孤儿：图谱里已无此节点', 'crit')), h('dl.kv', h('dt', '标签 uid'), h('dd.num', l.uid), h('dt', '写入批次'), h('dd', l.round || '')), r.orphan && h('p.mut', '节点已经删除，标签和它名下的绑定仍留在库中。按标签查得到，从图谱上再也点不到。')),
        pan(h('h2', `资源（${r.resources.length}）`), r.resources.length ? r.resources.map(x => resource(x, uid, again)) : h('p.mut', '没有资源。'), l.type === 1 && !r.orphan && await adder(uid, again)),
        pan(h('h2', `题目（${old}）`), old ? r.questions.map(x => nq({ q: x, on: lk('移除标签', async () => { await api('tag_unbind', { qid: x.id, uid }); toast('已从该标签移除，题目仍在题库'); again(); }), del: lk('删除题目', async () => { if (confirm(`这是原平台节点面板提供的操作：题目会从题库彻底删除，并从全部 ${x.labels.length} 个标签中消失。继续？`)) { const d = await api('question_delete', { qid: x.id }); toast(`已删除，波及 ${d.labels} 个标签、${d.activities} 个活动`); again(); } }) })) : h('p.mut', '没有题目直接挂在这个标签上。')));
    }
    const s = h('input', { type: 'search', placeholder: '搜索标签', oninput: x => { q = x.target.value; clearTimeout(s.t); s.t = setTimeout(list, 160); }, style: 'width:100%' });
    add(e, h('div.cols', { style: 'grid-template-columns:minmax(270px,360px) minmax(0,1fr)' }, pan(seg([[1, '知识点'], [2, '问题点'], [3, '能力点'], [90, '其他']], 1, v => { t = v; list(); }), s, h('label.f.sm', h('input', { type: 'checkbox', onchange: x => { orp = x.target.checked; list(); } }), '只看孤儿标签'), L), D));
    const c = await current(); if (c) { q = c.name; s.value = q; } await list(c?.name);
  }
  async function adder(uid, again) {
    const { rows } = await api('resources', {}, 1), sel = h('select', rows.map(r => h('option', { value: r.id }, r.name)));
    return h('div.row', sel, btn('挂到此标签', async () => { await api('resource_bind', { rid: sel.value, uid }); again(); }));
  }
  function resource(r, uid, again) {
    const inp = h('input', { type: 'text', value: r.sections.map(x => x.start === x.end ? x.start : `${x.start}-${x.end}`).join(', '), 'aria-label': '页段', style: 'width:190px' }), view = h('div.stack');
    const open = m => async () => { const o = await api('resource_open', { rid: r.id, uid, mode: m }); const L = Array.isArray(o.text) ? o.text[o.page - 1] : o.text?.page; put(view, h('div.row.sm', st(`打开第 ${o.page} 页`, m === 'baseline' && r.sections.length ? 'warn' : 'good'), h('span.mut', o.url)), h('blockquote', { style: 'max-height:230px;overflow:auto' }, (L || ['（该页没有文字）']).map(x => h('div', x)))); };
    return h('div.q', h('div.row.sb', h('strong', r.name), h('span.mut.sm', r.origin)), h('div.row', h('label.f', '页段', inp), btn('保存', async () => { const secs = inp.value.split(/[,，;；]/).map(x => x.trim()).filter(Boolean).map(x => { const m = x.match(/^(\d+)(?:\s*[-–~]\s*(\d+))?$/); if (!m) throw toast(`看不懂「${x}」，请写成 3-5, 8`, 1), new Error('fmt'); return [m[1], m[2] || m[1]]; }); await api('resource_sections', { rid: r.id, uid, secs }); toast('已保存'); again(); }), lk('原平台方式打开', open('baseline')), lk('直达页段打开', open('jump')), lk('移除', async () => { await api('resource_unbind', { rid: r.id, uid }); toast('已解除绑定，文件保留'); again(); })), view);
  }
  async function un(e) {
    let t = 1; const L = h('div.stack.l'); const go = async () => { const r = await api('bank', { type: t, uid: '0' }); put(L, h('p', `${r.total} 题没有关联任何${G(t)}节点。`), r.total > 0 && pan(r.questions.slice(0, 40).map(q => nq({ q })))); };
    add(e, [seg([[1, G(1)], [2, G(2)], [3, G(3)]], 1, v => { t = v; go(); }), L]); await go();
  }
  async function sm(e) {
    const r = await api('smart_match'), c = v => h('span', v[0], '　', st(`${v[1]}　${v[2]}`, v[2] === '高' ? 'good' : v[2] === '中' ? 'warn' : ''));
    add(e, [h('p', '题库写回时带来一批「章；节」形式的游离标签。智能匹配按名称相似度把它们对应到知识点。节号会拉低相似度，去掉节号后再看一次。'), pan(table(['游离标签', '题', '直接匹配', '去掉节号后匹配'], r.rows.map(x => [x.free, x.n, c(x.raw), c(x.clean)])))]);
  }
  async function res(e) { const { rows } = await api('resources'); add(e, pan(table(['资源', '类型', '页数', '关联标签', '页段', '来源'], rows.map(r => [r.name, r.type, r.pages, r.nl, r.ns, r.origin])))); }
}

// ================================================================ 更新影响
const OPN = { rename: '改名', delete: '删除', move: '移动', add: '新增下级', reword: '改写定义', reuse: '名称改指别的概念' };
export async function impact(el) {
  let ops = []; const L = h('div'), out = h('div.stack.l'), cur = await current();
  let node = cur?.name, op = 'rename', to = ''; const inp = h('input', { type: 'text', placeholder: '新名称', style: 'width:240px', oninput: x => to = x.target.value }), tp = picker(1, r => { to = r.name; }, '新的上级'), slot = h('span', inp);
  const draw = () => put(L, ops.length ? table(['操作', '知识点', '改为', ''], ops.map((o, i) => [OPN[o.op], o.node, (o.to || '').slice(0, 60), lk('撤销', () => { ops.splice(i, 1); draw(); })]), { scroll: true, max: 200 }) : h('p.mut', '还没有编辑。加一条，或用右侧按比例随机生成。'));
  const RN = { rename: 5, delete: 2, move: 2, reuse: 1, add: 3, reword_w: 20 }, RL = { rename: '改名', delete: '删除', move: '移动', reuse: '名称改指', add: '新增', reword_w: '定义改写强度' };
  let sd = 1; const C = { 完好: '--c1', 悬空: '--warn', 错挂: '--crit', 概念已删除: '--s0' };
  const run = async () => {
    if (!ops.length) return toast('请先添加至少一项编辑', 1);
    const r = await api('impact_try', { ops }); let k = 0; const D = h('div.stack.l');
    const det = () => { const x = r.strategies[k]; put(D, pan(h('h2', x.name + '：按绑定类型'), table(['绑定类型', ...Object.keys(C)], Object.entries(x.result).map(([a, b]) => [a, ...Object.keys(C).map(c => b[c] || 0)])), x.samples.length > 0 && [h('h3', '失效示例'), table(['类型', '原本指向的概念', '状态', '现在指向'], x.samples.slice(0, 12).map(y => [y.kind, y.concept, st(y.state, y.state === '错挂' ? 'crit' : 'warn'), y.now || h('span.mut', '找不到节点')]))], x.report?.length > 0 && [h('h3', '映射判断过程'), table(['旧节点', '候选新节点', '相似度', '判断'], x.report.map(y => [y.old, y.new, y.score, y.verdict]), { scroll: true })],
      h('div.row', btn('把这个策略应用到沙箱', async () => { if (!confirm(`用「${x.name}」把 ${ops.length} 项编辑写入沙箱？可先在首页存快照。`)) return; await api('impact_commit', { ops, strategy: x.strategy, orphan: x.orphanMode === 'confirm' ? 'keep' : x.orphanMode }); ops = []; draw(); put(out); toast('已应用，可到「标签与资源」查看孤儿标签'); }), x.orphanMode === 'confirm' && h('span.mut.sm', '应用时不含理想人工确认，等同于定义感知映射。')))); };
    put(out, pan(h('h2', '同一批编辑，五种写回策略'), h('div.lg', Object.entries(C).map(([a, c]) => h('span', h('i', { style: `background:var(${c})` }), a))), table(['策略', '性质', '既有绑定的去向', '完好', '悬空', '错挂', '需人工确认'], r.strategies.map(x => { const T = Object.values(x.total).reduce((a, b) => a + b, 0) || 1; return [x.name, x.kind, h('div.sbar', { style: 'width:230px' }, Object.entries(C).filter(([a]) => x.total[a]).map(([a, c]) => h('i', { style: `flex:${x.total[a] / T};background:var(${c})`, title: `${a} ${x.total[a]}` }))), x.total.完好 || 0, x.total.悬空 || 0, x.total.错挂 || 0, x.confirmations ?? (x.report ? x.report.filter(y => /人工|暂不/.test(y.verdict)).length : 0)]; }), { on: i => { k = i; det(); } }), h('p.mut.sm', '点击一行查看明细。悬空：绑定还在，节点没了。错挂：绑定指向了另一个概念，比悬空更难发现。')), D); det();
  };
  add(el, [head('更新影响', '修改知识图谱，再写回运行端，看题目、页段、活动和掌握记录还能不能找到原来的知识点。试算在副本上进行。'),
    h('div.cols', pan(h('h2', '编辑清单'), h('div.row', picker(1, r => { node = r.name; }, '要修改的知识点', node)), h('div.row', h('select', { 'aria-label': '操作', onchange: x => { op = x.target.value; to = ''; inp.value = ''; inp.placeholder = { rename: '新名称', add: '新节点名称', reword: '新的定义', reuse: '新含义的定义' }[op] || ''; put(slot, op === 'delete' ? '' : op === 'move' ? tp : inp); } }, Object.entries(OPN).map(([k, v]) => h('option', { value: k }, v))), slot, btn('加入', () => { if (!node) return; if (op !== 'delete' && !to.trim()) return toast('请填写内容', 1); ops.push({ op, node, to: to.trim() }); draw(); })), L),
      pan(h('h2', '按比例随机生成'), h('div', { style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:9px' }, Object.keys(RN).map(k => h('label.f', h('span', { style: 'width:7em' }, RL[k]), h('input', { type: 'number', min: 0, max: 100, value: RN[k], onchange: x => RN[k] = +x.target.value }), '%')), h('label.f', h('span', { style: 'width:7em' }, '随机种子'), h('input', { type: 'number', value: 1, onchange: x => sd = +x.target.value }))), h('div.row', btn('生成编辑', async () => { ops = (await api('impact_random', { ...Object.fromEntries(Object.entries(RN).map(([k, v]) => [k, v / 100])), seed_: sd }, 1)).ops; draw(); }), btn('清空', () => { ops = []; draw(); })), h('p.mut.sm', '模拟让大模型重新生成一遍图谱：名称措辞变化、部分增删、定义重写。'))),
    h('div.row', btn('试算五种策略', run, 'p')), out]);
  if (cur) ops.push({ op: 'rename', node: cur.name, to: cur.name === '深度优先搜索' ? '图的深度优先遍历' : cur.name + '（修订）' });
  draw(); if (ops.length) await run();
}
