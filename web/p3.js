import { h, add, put, api, store, kind, st, head, btn, lk, seg, tabs, table, picker, current, nq, dotmap, chart, toast, save, csv } from './core.js';
const pan = (...k) => h('div.pan.stack', ...k);
const GR = { 精通: '--s4', 掌握: '--s3', 了解: '--s2', 不了解: '--ser', 未检测: '--s0' };

// ================================================================ 教学运行
export async function run(el) {
  let who = 's1', S; const bar = h('div'), cur = await current(); let kp = cur;
  if (!(await api('students', {}, 1)).rows.length) return add(el, [head('教学运行', '当前沙箱是「原平台现状」，没有学生和活动。'), h('p', h('a', { href: '#/' }, '到导览页重置为教学运行版'))]);
  const O = { count_self: false, pooled: false, window: 3 }; let refresh = async () => {};
  const drawBar = async () => { S = await api('students', {}, 1); const nm = h('input', { type: 'text', placeholder: '化名', style: 'width:100px', 'aria-label': '新学生化名' });
    put(bar, h('div.pan', h('div.row.sb', h('div.row', h('label.f', '学生', h('select', { onchange: x => { who = x.target.value; refresh(); } }, S.rows.map(r => h('option', { value: r.id, selected: r.id === who }, `${r.name}（${r.tasks} 次任务）`)))), nm, btn('添加', async () => { await api('student_add', { name: nm.value }); drawBar(); })), h('div.row', h('strong.num', `第 ${S.day} 日`), btn('推进到次日 01:00', async () => { const r = await api('next_day', O); toast(`更新了 ${r.updated} 个掌握率`); await drawBar(); await refresh(); }, 'p'), h('details.pl', h('summary', '计算口径'), h('div.stack', { style: 'padding-top:8px' }, h('label.f', '取最近', h('input', { type: 'number', min: 1, max: 20, value: O.window, onchange: x => O.window = +x.target.value }), '次任务'), h('label.f', h('input', { type: 'checkbox', checked: O.pooled, onchange: x => O.pooled = x.target.checked }), '逐题合并，不按任务平均'), h('label.f', h('input', { type: 'checkbox', checked: O.count_self, onchange: x => O.count_self = x.target.checked }), '自主练习也计入'), h('p.mut.sm', '原平台口径只有文案，未经实测。'))))))); };
  await drawBar();
  add(el, [head('教学运行', '扮演学生：点知识点、做题、等到次日，再看掌握度和推荐怎样变化。学生均为虚构。'), bar, tabs([['learn', '学习与掌握度', learn], ['paper', '智能组卷', paper], ['abil', '能力达成', abil], ['ai', 'AI 讲解的上下文', ai]])]);
  async function learn(e) {
    let roll = false; const map = h('div'), act = h('div.stack.l'), info = h('div.stack.l'); let M = [];
    const dm = () => put(map, dotmap(M, n => [GR[n.grade], n.value == null ? '未检测' : `${n.value}%　${n.grade}`], n => { kp = n; store.cur = n.name; pk.set(n.name); panel(); }, kp?.id));
    refresh = async () => { M = (await api('mastery', { student: who, rollup: roll }, 1)).rows; dm(); await panel(1); };
    const quiz = (Q, title, src) => { const sc = {}; put(act, pan(h('div.row.sb', h('h2', title + `（${Q.length} 题）`), h('span.mut.sm', src === '任务' ? '计入任务' : '自主练习')), Q.map(q => {
      const r = h('span'), set = v => { sc[q.id] = v; put(r, st(v === 1 ? '对' : v === 0 ? '错' : `得分 ${v}`, v === 1 ? 'good' : v ? 'warn' : 'crit')); };
      const box = q.type === '单选题' ? h('div.row', q.options.map((o, i) => { const l = 'ABCDEFGH'[i]; return btn(l, () => set(+(q.answer.trim() === l))); })) : q.type === '判断题' ? h('div.row', ['正确', '错误'].map(x => btn(x, () => set(+(q.answer.trim() === x))))) : h('div.row', h('span.mut.sm', '看过答案后自评：'), [[1, '会'], [.5, '部分会'], [0, '不会']].map(([v, t]) => btn(t, () => set(v))));
      return h('div', nq({ q, on: r }), box); }), h('div.row', btn('提交', async () => { const a = Object.entries(sc); if (!a.length) return toast('还没有作答', 1); const x = await api('submit', { student: who, answers: a, source: src }); toast('已提交'); put(act, pan(h('h2', '作答已记录'), h('p', `这次作答经题目标签涉及 ${x.kps.length} 个知识点：${x.kps.slice(0, 12).join('、')}。`), h('p.mut', '掌握度现在还没变。点上方「推进到次日」后才会更新。'))); drawBar(); }, 'p'), btn('放弃', () => put(act))))); };
    async function panel(quiet) {
      if (!kp) return; const [d, n] = await Promise.all([api('diagnose', { student: who, uid: kp.id }, quiet), api('node', { uid: kp.id }, 1)]);
      let scope = 'exact'; const cnt = h('span.mut.sm');
      put(info, pan(h('div.row.sb', h('h2', n.name), st(d.node.value == null ? '未检测' : `${d.node.value}%　${d.node.grade}`)), h('p.mut.sm', `标签下 ${n.nq} 题、${n.nr} 份资源`),
        h('h3', '去学习'), h('div.row', btn('点击节点', async () => { const r = await api('click', { uid: kp.id }); r.entry ? quiz(r.questions, r.entry.title, '任务') : put(act, pan(st(r.message, 'warn'), h('p', `标签下明明有 ${r.labelQuestions} 题、${r.labelResources} 份资源，但没有发布活动，入口就是空的。`), h('div.row', btn('以教师身份发布活动', async () => { const p = await api('publish', { uid: kp.id }); toast(`已发布，收入 ${p.questions} 题`); put(act); }), btn('改用自动聚合', async () => { const x = await api('click', { uid: kp.id, mode: 'auto' }); x.questions?.length ? quiz(x.questions, x.entry.title, '任务') : toast('该标签下没有题目，自动聚合也无能为力', 1); })))); }, 'p')),
        h('h3', '自选范围练习'), h('div.row', seg([['exact', '本标签'], ['subtree', '含下级'], ['problem', '再借问题图谱']], scope, v => scope = v), btn('抽 5 题', async () => { const r = await api('draw', { uid: kp.id, n: 5, scope, seed_: Date.now() % 1e6 }); cnt.textContent = `可用 ${r.available} 题`; r.questions.length ? quiz(r.questions, n.name + ' 练习', '自主练习') : put(act); }), cnt),
        h('h3', '快速造数据'), (() => { const a = h('input', { type: 'number', min: 0, max: 100, value: 40 }), b = h('input', { type: 'number', min: 1, max: 10, value: 1 }); return h('div.row', h('label.f', '得分率', a, '%'), h('label.f', '任务', b, '次'), btn('自动作答', async () => { const r = await api('simulate', { student: who, uid: kp.id, rate: a.value / 100, tasks: +b.value, seed_: Date.now() % 1e6 }); toast(`已自动作答 ${r.n} 题 × ${b.value} 次`); drawBar(); })); })()),
        pan(h('h2', '接下来学什么'), h('div.row', btn('原平台：学习树下一个', async () => { const r = await api('next_kp', { uid: kp.id }); r.next ? toast('下一个：' + r.next.name) : toast('已到末尾'); }), btn('改进：先修已达标的', async () => { const r = await api('next_kp', { uid: kp.id, mode: 'prereq', student: who }); toast(r.next ? '下一个：' + r.next.name : '没有候选'); })), h('h3', '薄弱诊断'), h('p', kind('推断'), `　只看本节点：${d.node.grade}，${d.node.value >= 50 ? '已达标，不提示' : '建议重练本节点'}。`), h('p', kind('创新'), '　沿先修边回溯：先处理「', h('strong', d.suggest), `」，${d.why}。`), d.chain.length > 0 && table(['先修', '距离', '掌握度', '题'], d.chain.slice(0, 12).map(c => [lk(c.name, () => { kp = c; store.cur = c.name; pk.set(c.name); refresh(); }), c.dist, c.value == null ? '未检测' : `${c.value}%　${c.grade}`, c.nq]))));
    }
    const pk = picker(1, r => { kp = r; store.cur = r.name; refresh(); }, '搜索知识点', kp?.name);
    add(e, [h('div.cols', { style: 'grid-template-columns:minmax(0,1.1fr) minmax(0,1fr)' }, h('div.stack.l', h('div.row', pk), info), act), pan(h('div.row.sb', h('h2', '全图掌握度'), h('div.row', h('div.lg', Object.entries(GR).map(([a, c]) => h('span', h('i', { style: `background:var(${c})` }), a))), h('label.f.sm', h('input', { type: 'checkbox', onchange: x => { roll = x.target.checked; refresh(); } }), '沿层级向上汇总', kind('创新')))), map)]);
    put(act, pan(h('h2', '从这里开始'), h('ol.steps', ['点「点击节点」，看有活动的节点能做题', '再选「堆排序算法」点一次，看标签有题却进不去', '用「自动作答」造几次低分任务', '点「推进到次日」，看点阵变色', '回来看「薄弱诊断」两种建议的差别'].map(x => h('li', x)))));
    await refresh();
  }
  async function paper(e) {
    let C = [], fill = 'none'; const L = h('div'), out = h('div.stack.l'), f = async n => (await api('search', { q: n }, 1)).rows.find(x => x.name === n);
    for (const n of ['深度优先搜索', '最小生成树', '快速排序', '栈的应用']) { const r = await f(n) || (await api('search', { q: n }, 1)).rows[0]; r && C.push({ uid: r.id, name: r.name, n: 3, dmin: 1, dmax: 5 }); }
    const num = (c, k, a, b) => h('input', { type: 'number', min: a, max: b, value: c[k], 'aria-label': k, onchange: x => c[k] = +x.target.value });
    const draw = () => put(L, table(['知识点', '题数', '最低难度', '最高难度', ''], C.map((c, i) => [c.name, num(c, 'n', 1, 50), num(c, 'dmin', 1, 5), num(c, 'dmax', 1, 5), lk('删除', () => { C.splice(i, 1); draw(); })])));
    add(e, [pan(h('p', '每个条件指定一个知识点。原平台按标签精确取题，题量不足时怎样处理未知，这里按少抽处理。换成扩展方式再抽一次，看缺口能补多少。'), L, h('div.row', { style: 'max-width:460px' }, picker(1, r => { C.push({ uid: r.id, name: r.name, n: 3, dmin: 1, dmax: 5 }); draw(); }, '添加知识点')), h('div.row', seg([['none', '精确标签'], ['subtree', '含下级'], ['problem', '再借问题图谱']], fill, v => fill = v), btn('组卷', async () => { const r = await api('paper', { conds: C, fill }); put(out, pan(h('h2', `需要 ${r.need} 题，抽到 ${r.got} 题`), r.parts.map(p => h('div', h('div.row', h('h3', p.name), st(`${p.got}/${p.need}`, p.got === p.need ? 'good' : p.got ? 'warn' : 'crit')), p.items.map(i => nq({ q: i.q, on: h('span.mut.sm', '来源：' + i.via) })))))); }, 'p'))), out]); draw();
  }
  async function abil(e) {
    const L = h('div'); refresh = async () => { const { rows } = await api('ability', { student: who }, 1); put(L, pan(rows.length ? table(['能力', '布鲁姆层级', '关联知识点', '有数据', '达成度'], rows.map(r => [h('span', { style: `padding-left:${(r.level - 1) * 22}px;${r.level < 3 ? 'font-weight:650' : ''}` }, r.name), r.bloom || '', r.kp, r.seen, r.value == null ? '暂无' : `${r.value}%`])) : h('p.mut', '没有能力图谱。'))); };
    add(e, [h('div.row', kind('创新'), h('p', '能力达成度＝关联知识点掌握率的加权平均，主责知识点权重为 2，其余为 1。「有数据」过少时，达成度不可靠。')), L]); await refresh();
  }
  async function ai(e) {
    const out = h('div.stack.l'), ans = h('div');
    const show = async r => { store.cur = r.name; const x = await api('ai', { uid: r.id }), T = { name: ['只有名称', '复现'], attr: ['加定义与目标', '创新'], graph: ['加先修与教材引文', '创新'] }; let k = 'name'; const P = h('div'), d = () => { const l = x.levels.find(y => y.level === k); store.traces.unshift(l.trace); store.onTrace(); put(P, h('div.row', kind(T[k][1]), h('span.mut.sm', `${l.prompt.length} 字`)), h('pre', l.prompt)); }; put(ans);
      put(out, pan(h('h2', '发给大模型的提示词'), seg(Object.entries(T).map(([a, b]) => [a, b[0]]), k, v => { k = v; d(); }), P, h('div.row', btn('用已配置的大模型生成讲解', async () => { const a = await api('ai_chat', { uid: r.id, level: k }); put(ans, pan(h('div.row', st(a.meta.mode, a.meta.mode === '真实调用' ? 'good' : 'warn'), h('span.mut', `${a.meta.model}　${a.meta.at}`)), h('pre', a.text))); }), !x.llm.ready && h('span.mut.sm', '未配置大模型，提示词可复制到任意对话工具中试用。')), ans),
        pan(h('h2', '如果用检索找依据，能找到教材原文吗'), h('p.mut.sm', x.retrieve.gold.length ? `这个知识点的真实出处是第 ${x.retrieve.gold.join('、')} 段。` : '这个知识点没有教材引文，无法判断命中。'), h('div.cols', x.retrieve.rows.map(q => h('div.stack', h('h3', q.mode), h('p.mut.sm', `查询：${q.query}`), q.hits.map(i => h('blockquote', h('div.row.sm', `第 ${i.para} 段　${i.score}`, i.gold && st('命中', 'good')), i.text))))))); d(); };
    add(e, [h('div.row', { style: 'max-width:420px' }, picker(1, show, '搜索知识点', kp?.name)), out]); if (kp) await show(kp);
  }
}

// ================================================================ 消融台
export async function ablate(el) {
  const out = h('div.stack.l'), cur = await current(), S = { same: ['', '不变'], changed: ['warn', '改变'], gone: ['crit', '失效'] };
  const cell = (c, i) => h('td.sm', c.state === 'na' ? h('span.mut', '本来就没有') : [i > 0 && c.state !== 'same' && h('div', st(S[c.state][1], S[c.state][0])), i && c.state === 'same' ? h('span.mut', '不变') : c.state === 'gone' ? '' : c.text]);
  const show = async r => {
    store.cur = r.name; const x = await api('ablate', { uid: r.id });
    const body = x.rows.map((q, j) => [
      (!j || x.rows[j - 1].kind !== q.kind) && h('tr', h('td', { colSpan: 8, style: 'padding-top:16px;font-weight:650' }, q.kind === '基线' ? '原平台已有的功能' : ['本项目新增的功能　', kind('创新')])),
      h('tr', h('td', { style: 'min-width:150px' }, q.name), q.cells.map(cell))]);
    put(out, pan(h('div.row', h('h2', r.name), h('span.mut.sm', '每格是该功能此刻真实返回的内容')),
      h('div.tw', h('table', h('thead', h('tr', h('th', '功能'), x.cuts.map(c => h('th', { style: 'white-space:normal;min-width:118px' }, c)))), h('tbody', body)))),
    pan(h('h2', '读这张表'), h('p', '看第二列：去掉语义边以后，原有功能里只有画布邻居变化。看第四列：删掉图、留下标签，筛题和组卷照常。看第五列：标签也删掉，才全部失效。所以原平台里真正支撑教学功能的是标签词表；先修等边要靠新增的诊断和上下文功能才能发挥作用。'), h('p', h('a', { href: '#/lab?X5' }, '用实验 X5 在 200 个知识点上验证'))));
  };
  add(el, [head('消融台', '选一个知识点，逐项真实删除图谱成分，再调用同样的 15 项功能，看输出是否改变。'), h('div.row', { style: 'max-width:420px' }, picker(1, show, '搜索知识点', cur?.name)), out]);
  if (cur) await show(cur);
}

// ================================================================ 实验台
const PN = { seed: '随机种子', n: '抽样知识点数', students: '模拟学生数', budget: '学习步数', questions: '每次任务题数', chapter: '章' };
export async function lab(el, arg) {
  const { spec, history: H, chapters } = await api('exp_spec', {}, 1); let k = spec[arg] ? arg : 'X1', p; const L = h('div'), form = h('div.pan.stack'), out = h('div.stack.l');
  const show = r => put(out, pan(h('h2', '结论'), h('ul.steps', r.conclusion.map(x => h('li', x))), h('h3', '适用边界'), h('ul.steps.mut', r.caveats.map(x => h('li', x))), h('p.mut.sm', `${r.at.replace('T', ' ')} 运行，用时 ${(r.ms / 1000).toFixed(1)} 秒；参数 ${Object.entries(r.params).map(([a, b]) => `${PN[a]} ${b}`).join('，') || '无'}`)),
    r.charts.map(c => h('div.pan', chart(c))), r.tables.map(t => pan(h('div.row.sb', h('h3', t.title), lk('导出 CSV', () => save(`${r.key}_${t.title.slice(0, 20)}.csv`, csv(t.cols, t.rows)))), table(t.cols, t.rows, { heat: t.heat, scroll: t.rows.length > 30 }))));
  const pick = async x => { k = x; p = { ...spec[k].params }; hist(); const hs = H.filter(y => y.key === k);
    put(L, Object.entries(spec).map(([a, b]) => h('button.chip', { style: `display:block;width:100%;padding:8px 11px;margin-bottom:6px;${a === k ? 'border-color:var(--ink);box-shadow:inset 0 0 0 1px var(--ink)' : ''}`, 'aria-pressed': String(a === k), onclick: () => pick(a) }, h('strong', a + '　'), b.title)));
    put(form, h('h2', spec[k].title), h('p.mut', spec[k].sub), h('div.row', Object.keys(p).map(a => h('label.f', PN[a], a === 'chapter' ? h('select', { onchange: v => p[a] = v.target.value }, chapters.map(c => h('option', { selected: c === p[a] }, c))) : h('input', { type: 'number', value: p[a], onchange: v => p[a] = +v.target.value }))), btn('运行实验', async () => { const r = await api('exp_run', { key: k, params: p }); show(r); const n = await api('exp_spec', {}, 1); H.splice(0, H.length, ...n.history); hist(); toast('完成，结果已存档'); }, 'p'), hb));
    if (hs[0]) show(await api('exp_get', { file: hs[0].file }, 1)); else put(out, h('p.empty', '还没有结果，点「运行实验」。')); };
  const hb = h('span'), hist = () => { const L = H.filter(y => y.key === k); put(hb, L.length > 0 && h('label.f.sm', '历史', h('select', { onchange: async v => show(await api('exp_get', { file: v.target.value }, 1)) }, L.map(y => h('option', { value: y.file }, y.at.replace(/(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)/, '$1-$2-$3 $4:$5:$6')))))); };
  add(el, [head('实验台', '九个可重复的对照实验。结论由本次运行的数据生成，每次结果存入 results 目录。'), h('div.cols', { style: 'grid-template-columns:minmax(200px,250px) minmax(0,1fr)' }, L, h('div.stack.l', form, out))]); await pick(k);
}

// ================================================================ 待验证
export async function open(el) {
  const { items } = await api('open_questions'); const C = { 高: 'crit', 中: 'warn', 低: '' };
  add(el, [head('待验证清单', '以下问题靠现有材料无法判定，需要回到原平台测试。每条写明本系统目前的假设，以及什么结果会推翻它。', btn('导出 CSV', () => save('待验证清单.csv', csv(['编号', '优先级', '对应原编号', '问题', '当前假设', '影响', '操作步骤', '结果判读', '代价'], items.map(i => [i.id, i.pri, i.ref, i.q, i.assume, i.impact, i.how, i.expect, i.cost]))))),
    items.map(i => h('details.pan', h('summary', { style: 'cursor:pointer' }, st('优先级 ' + i.pri, C[i.pri]), h('strong', `　${i.q}`)), h('dl.kv', { style: 'padding-top:12px' }, h('dt', '本系统的假设'), h('dd', i.assume), h('dt', '为什么重要'), h('dd', i.impact), h('dt', '怎么测'), h('dd', i.how), h('dt', '怎样判读'), h('dd', i.expect), h('dt', '代价'), h('dd', i.cost), h('dt', '对应编号'), h('dd', i.ref))))]);
}
