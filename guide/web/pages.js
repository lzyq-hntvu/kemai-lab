// 首页、我的路线、任务与学习。地图由 app.js 提供，这里只请求它移动，不直接改动它。
import { $, h, ic } from './dom.js';
import { why, proof, clock } from './reason.js';
const mmss = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`, day = t => { const d = new Date(t * 1000), z = n => String(n).padStart(2, '0'); return `${d.getMonth() + 1} 月 ${d.getDate()} 日 ${z(d.getHours())}:${z(d.getMinutes())}`; };
const STATUS = { new: '还没开始', learning: '正在学', owing: '还差一句理由', done: '做完了' };

export function pages(app) {
  const { G, D, S, store, env } = app, R = G.route, T = new Map(G.tasks.map(t => [t.task_id, t])), N = new Map(D.nodes.map(n => [n.id, n]));
  let RES; const sync = () => { RES = new Map(G.resources.map(r => [r.resource_id, r])); }; sync();
  const stage = id => R.stages.find(s => s.stage_id === id), no = s => R.stages.indexOf(s) + 1, stageOf = t => R.stages.find(s => s.task_ids.includes(t)), src = id => N.get(id).src[0], P = id => `P${src(id)?.pg}`;
  /** 已发布标签写明“主要讲”这个知识点的资源。片段跟着整讲走，单独列出。 */
  const about = id => Object.values(G.tags).filter(t => t.nodes.some(n => n.id === id && n.role === '主要讲')).map(t => RES.get(t.resource_id)).filter(Boolean);
  const videos = id => about(id).filter(r => r.bvid);
  const source = () => h('p.src', null, `${R.origin_label} · 第 ${R.version} 版${R.run_at ? ` · ${new Date(R.run_at * 1000).getMonth() + 1} 月 ${new Date(R.run_at * 1000).getDate()} 日运行` : ''}${R.checked ? '' : ' · 待教师审定'}`);
  /** 规划建议的起点。示范路线由起始任务决定，这里为空。 */
  const first = R.start_task ? null : stage(R.start_stage);

  /** 现在该做什么：正在学的任务；还没开始时，是路线的起点。 */
  function now() {
    const id = stageOf(store.learning) ? store.learning : R.start_task; if (!id) return null; const task = T.get(id), s = stageOf(id), p = store.task(id), started = !!store.learning, next = p.status === 'done' ? s.task_ids.map(i => T.get(i)).find(t => store.task(t.task_id).status !== 'done') : null;
    return { id, task, s, no: no(s), p, started, next, verb: !started ? '开始学' : p.status === 'done' ? '再看一遍' : p.status === 'owing' ? '补上理由' : '继续学', step: !started ? '先看视频，再练一题' : { watch: '看视频', practice: '练一题', reason: '写一句理由', done: '做完了' }[p.step] };
  }
  /** 交给地图画的路线。没有载入路线时为 null。 */
  let same; function way() {
    if (!store.has('route')) return null; const w = now(); same ??= R.stages.map((s, i) => ({ id: s.stage_id, no: i + 1, node: s.anchor_node, nodes: s.node_ids, title: s.title, tag: s.tag, opt: s.optional }));
    const n = s => s.task_ids.filter(i => store.task(i).status === 'done').length, tag = !w ? null : !w.started ? '从这里开始' : { done: '这件事做完了', owing: '还差一句理由' }[w.p.status] || '正在学';
    return { stages: same, view: S.stage, here: w?.s.stage_id || first?.stage_id, hereTag: w ? tag : first && '建议从这里开始', done: new Set(R.stages.filter(finished).map(s => s.stage_id)), part: new Map(R.stages.filter(s => n(s) && n(s) < s.task_ids.length).map(s => [s.stage_id, n(s) / s.task_ids.length])) };
  }
  const stagesWith = id => store.has('route') ? R.stages.filter(s => s.node_ids.includes(id)) : [];
  const finished = s => s.task_ids.length > 0 && s.task_ids.every(i => store.task(i).status === 'done');

  // ------------------------------------------------------------ 首页
  function home() {
    const w = store.has('route') && now();
    return [h('p.hello', null, '演示案例 · ', h('b', null, '学习者 H'), ` · 第 ${G.case.version} 版`), h('h1', null, '今天该先学什么？'), h('blockquote', null, h('span.who', null, 'H'), h('p', null, G.case.quote)),
      w && w.started ? h('div.resume', null, h('span.disc', null, w.no), h('div', null, h('small', null, w.p.status === 'done' ? '上次做完了' : `上次学到：${w.step}`), h('b', null, w.task.title)), h('button.go', { onclick: () => w.p.status === 'done' ? app.go('route', { stage: w.s.stage_id }) : learn(w.id) }, w.p.status === 'done' ? '看下一件' : w.verb)) : null,
      h('div.do', null, h(w && w.started ? 'button.ghost' : 'button.go', { id: 'to-route', onclick: openRoute }, '查看 H 的路线', ic('next')), h('button.plain', { id: 'to-map', onclick: () => app.go('map', { home: true }) }, ic('map'), '先逛逛课程地图'))];
  }
  /** 第一次打开路线时，路线从起点画到终点。 */
  async function openRoute() { const fresh = !store.has('route'); if (fresh) await store.add('route'); app.go('route', { stage: S.stage || now()?.s.stage_id || R.start_stage || R.stages[0].stage_id, why: !store.has('accept'), reveal: fresh, home: fresh }); }

  // ------------------------------------------------------------ 我的路线：左侧面板
  const swap = () => h('div.swap', { role: 'tablist' }, [['地图', false], ['列表', true]].map(([t, v]) => h('button', { role: 'tab', 'aria-selected': String(S.list === v), onclick: () => S.list !== v && app.go('route', { list: v }) }, t)));
  const say = r => h('div.say', null, h('p', null, h('span', null, '你说'), r.say), h('p.so', null, h('span', null, '所以'), r.so));
  function panel() {
    if (S.why) {
      const w = now(); return [h('div.top', null, h('h1', null, '这样安排，你看行不行')), R.reasons.map(say),
        w && h('div.first', null, h('small', null, `从这里开始 · 第 ${w.no} 段`), h('b', null, w.s.title), h('p', null, `学完${w.s.done_sign}`)),
        !w && first && h('div.first', null, h('small', null, `建议从这里开始 · 第 ${no(first)} 段`), h('b', null, first.title), h('p', null, `完成标志：${first.done_sign}`), h('p.mut', null, '这一段暂时没有可以学的任务，先看看整条路线。')),
        h('div.do', null, h('button.go', { id: 'accept', onclick: async () => { if (!store.has('accept')) await store.add('accept'); app.go('route', { why: false, stage: w?.s.stage_id || first?.stage_id || S.stage, fly: true }); } }, w ? '就按这个走' : '在地图上看这条路线'), h('button.plain', { onclick: () => app.go('route', { list: true }) }, `看全部 ${R.stages.length} 段`)), source()];
    }
    const w = now(); return [h('div.top', null, h('h1', null, '我的路线'), swap()), h('p.goal', null, R.goal, h('button.link', { onclick: () => app.go('route', { why: true }) }, '为什么这样安排')),
      h('ol.steps', null, R.stages.map((s, i) => { const on = s.stage_id === S.stage, here = w?.s === s, k = s.task_ids.filter(t => store.task(t).status === 'done').length;
        return h('li' + (on ? '.on' : '') + (here ? '.here' : '') + (s.optional ? '.opt' : ''), { 'data-stage': s.stage_id }, h('button.head', { 'aria-expanded': String(on), onclick: () => app.stage(s.stage_id) }, h('span.disc', null, finished(s) ? ic('ok') : i + 1), h('span.t', null, h('b', null, s.title), h('small', null, here ? h('em', null, w.started ? (k ? `做完 ${k} 件，共 ${s.task_ids.length} 件` : '正在学') : '今天从这里开始') : s === first ? h('em', null, '建议从这里开始') : s.optional ? '可跳过，用到再补看' : s.kind))), on && body(s, w)); })), source()];
  }
  const status = t => { const p = store.task(t.task_id); return !t.open ? (t.book ? '可看教材' : '暂未开放') : p.status === 'new' ? '今天的任务' : STATUS[p.status]; };
  function body(s, w) {
    const here = w?.s === s; return h('div.body', null, h('p', null, s.goal), s.why && h('p.why', null, s.why), !s.task_ids.length ? plan(s) : [
      h('ul.tasks', null, s.task_ids.map(i => T.get(i)).map(t => { const p = store.task(t.task_id); return h('li' + (p.status === 'done' ? '.done' : w?.next === t ? '.next' : ''), null, h('button', { 'data-task': t.task_id, onclick: () => app.go('task', { task: t.task_id }) }, h('i', null, p.status === 'done' && ic('ok')), h('span', null, t.title), h('small', null, w?.next === t ? '下一件 · 暂未开放' : status(t)))); })),
      here && w.p.status !== 'done' ? h('button.go.wide', { 'data-learn': w.id, onclick: () => learn(w.id) }, w.verb) : h('button.plain.wide', { onclick: () => app.go('task', { task: (here && w.next ? w.next : T.get(s.task_ids[0])).task_id }) }, here && w.next ? '看看下一件是什么' : '看这一段的安排')],
      h('h3', null, '会用到的知识点'), h('ul.pts', null, s.node_ids.map(i => { const v = videos(i); return h('li', null, h('button', { 'data-node': i, onclick: () => app.jump(i) }, N.get(i).name), h('small' + (v.length ? '.has' : ''), null, v.length ? [ic('play'), '视频'] : '暂无视频', ` · 教材 ${P(i)}`)); })));
  }

  /** 规划中的一段还没有可学任务时，只展示规划本身。 */
  const plan = s => h('dl.plan', null, h('dt', null, '代表任务'), h('dd', null, s.task), h('dt', null, '完成标志'), h('dd', null, s.done_sign), s.resources?.length && [h('dt', null, '规划选的资源'), s.resources.map(r => h('dd', null, r.title, h('small', null, r.pages ? `教材 P${r.pages[0]}` : `视频 ${mmss(r.seconds)}`)))], h('dd.none', null, '暂时没有可以学的任务'));

  // ------------------------------------------------------------ 我的路线：列表
  function list() {
    const w = now(); return h('div.list', null, h('div.top', null, h('h1', null, '我的路线'), h('p', null, R.goal), swap()), h('div.cols', { 'aria-hidden': 'true' }, h('span'), h('span', null, '目标'), h('span', null, '代表任务'), h('span', null, '完成标志')),
      h('ol', null, R.stages.map((s, i) => { const here = w?.s === s, k = s.task_ids.filter(t => store.task(t).status === 'done').length; return h('li' + (here ? '.here' : '') + (s.optional ? '.opt' : ''), { 'data-stage': s.stage_id }, h('span.disc', null, finished(s) ? ic('ok') : i + 1),
        h('button.rowb', { onclick: () => { app.look(s.stage_id); if (!s.task_ids.length) return app.go('route', { list: false, why: false, stage: s.stage_id, fly: true }); app.go('task', { task: (here && w ? w.id : s.task_ids[0]) }); } }, h('span.name', null, h('b', null, s.title), h('span.chips', null, h('em', null, s.kind), here && h('em.today', null, w.started ? (k ? `做完 ${k} 件，共 ${s.task_ids.length} 件` : w.p.status === 'owing' ? '还差一句理由' : '正在学') : '今天从这里开始'), s === first && h('em.today', null, '建议从这里开始'), s.optional && h('small', null, '可跳过，用到再补看'))), h('span', null, s.goal), h(here ? 'span.strong' : 'span', null, s.task), h('span', null, s.done_sign))); })), source());
  }

  // ------------------------------------------------------------ 任务页
  const chips = t => t.numbers && h('div.nums', null, t.numbers.map(n => h(t.wrong.includes(n) ? 'b' : 'span', null, n)));
  const cite = (i, txt) => h('button.cite', { 'data-book': i, onclick: () => app.book(i) }, txt || [N.get(i).name, h('small', null, `${src(i).sec}，${P(i)}`)]);
  const reason = (r, t) => why(G, G.tags[r.resource_id], t, r);
  function basis(r) {
    const g = G.tags[r.resource_id], names = [...g.topics, ...g.fit], E = g.evidence.filter(e => !e.field || names.includes(e.value)), L = E.filter((e, i) => !e.field || E.findIndex(x => x.value === e.value) === i);
    const box = h('dl.basis', { hidden: '' }, h('dt', null, 'H 说过'), h('dd', null, `“${G.case.need.from}”`), h('dt', null, '资源标签'), h('dd', null, `${names.join('、')}（第 ${g.version} 版，${g.editor}）`),
      h('dt', null, '依据'), L.map(e => h('dd', null, e.field && h('b', null, `${e.value}：`), proof(e))), h('dt', null, '核对'), h('dd', null, g.simulated ? '模拟数据：摘录是手写示例，不是老师原话' : g.checked ? '教师已逐条核对' : '还没有请教师看过视频核对'));
    return [h('button.link', { 'aria-expanded': 'false', onclick: e => { box.hidden = !box.hidden; e.currentTarget.setAttribute('aria-expanded', String(!box.hidden)); } }, '依据'), box];
  }
  const link = r => r.segment ? `${r.url}?t=${Math.floor(r.segment[0])}` : r.url, span = r => r.segment ? `${clock(r.segment[0])}–${clock(r.segment[1])}` : r.pages ? `P${r.pages[0]}${r.pages[1] > r.pages[0] ? '–' + r.pages[1] : ''}` : mmss(r.seconds);
  const from = r => r.medium === 'book' ? '教材' : r.parent_id ? `${r.teacher} · ${RES.get(r.parent_id)?.title || r.course}` : `${r.teacher} · ${r.school}`;
  const mock = r => G.tags[r.resource_id]?.simulated && h('em.mock', null, '模拟数据');
  /** 打开一条资源：教材翻到那一页；本页正在放的视频直接跳过去；其他去 B 站。 */
  const open1 = (r, t) => r.medium === 'book' ? h('button.cite', { onclick: () => app.book(G.tags[r.resource_id].nodes.find(n => n.role === '主要讲')?.id || t.anchor_node) }, `看教材 ${span(r)}`)
    : t && r.parent_id === t.watch && t.open ? h('button.cite', { 'data-clip': r.resource_id, onclick: () => clip(r, t) }, ic('play'), `从 ${clock(r.segment[0])} 看起`) : h('a.cite', { href: link(r), target: '_blank', rel: 'noopener' }, r.segment ? `去 B 站，从 ${clock(r.segment[0])} 看起` : '去 B 站看', ic('out'));
  /** 今天的任务还可以看什么：只用已发布标签挑选，主视频与没有主题标签的不列。 */
  function also(t) {
    const want = new Set([t.anchor_node, ...t.related_nodes]), score = r => { const g = G.tags[r.resource_id]; return (g.nodes.some(n => n.id === t.anchor_node && n.role === '主要讲') ? 4 : 0) + (t.use && g.topics.includes('比较次数') ? 2 : 0) + (g.fit.includes('第一次弄懂原因') ? 1 : 0); };
    return [...RES.values()].filter(r => r.resource_id !== t.watch && G.tags[r.resource_id]?.topics.length && G.tags[r.resource_id].nodes.some(n => want.has(n.id) && n.role === '主要讲')).map(r => [score(r), r]).sort((a, b) => b[0] - a[0]).slice(0, 3).map(x => x[1]);
  }
  const more = t => { const L = also(t); return L.length ? [h('h3.sec', null, '还可以看', h('small', null, '按教师发布的标签挑选')), h('ul.also', { id: 'also' }, L.map(r => h('li', { 'data-res': r.resource_id }, h('div', null, h('b', null, r.title), h('small', null, `${r.kind} · ${from(r)} · ${span(r)}`), mock(r)), h('p', null, reason(r, t).split('。').slice(1).join('。')), h('div.do', null, open1(r, t), basis(r)))))] : null; };
  /** 知识点卡片里的资源。 */
  function resources(id) {
    const L = about(id).filter(r => !r.parent_id || !about(id).some(x => x.resource_id === r.parent_id)); if (!L.length) return null;
    return h('section.grp.res', null, h('h3', null, '讲它的资源', h('small', null, '教师发布的标签')), L.map(r => h('div.it', { 'data-res': r.resource_id }, h('div', null, h('b', null, r.title), h('small', null, `${r.kind} · ${span(r)}`), mock(r)), h('p', null, [...G.tags[r.resource_id].topics, ...G.tags[r.resource_id].fit].join('、')), open1(r, { anchor_node: id }))));
  }
  const poster = r => h('span.poster', null, [22, 33, 45, 62, 54, 74, 86, 100].map((v, i) => h('i' + (i === 4 ? '.k' : ''), { style: `height:${v * .62}%` })), h('span.pb', null, ic('play')));
  const tags = r => { const g = G.tags[r.resource_id]; return h('p.tags', null, h('span', null, r.kind), g?.simulated && h('em.mock', null, '模拟数据'), [...(g?.topics || []), ...(g?.fit || [])].map(x => h('span', null, x)), g && !g.checked && (g.topics.length + g.fit.length) ? h('small', null, '初始标签，待教师核对') : null); };
  function task() {
    const t = T.get(S.task), s = stageOf(t.task_id), w = now(), mine = w?.id === t.task_id, p = store.task(t.task_id);
    const side = h('div.side', null, h('button.link.back', { onclick: () => app.go('route', { list: true }) }, ic('prev'), `全部 ${R.stages.length} 段`), h('div.stagehead', null, h('span.disc', null, no(s)), h('h2', null, s.title)),
      h('ol', null, s.task_ids.map(i => T.get(i)).map(x => { const q = store.task(x.task_id), nx = w?.next === x; return h('li' + (x === t ? '.on' : '') + (q.status === 'done' ? '.done' : ''), null, h('i', null, q.status === 'done' && ic('ok')), h('button', { 'data-task': x.task_id, 'aria-current': x === t ? 'true' : null, onclick: () => app.go('task', { task: x.task_id }) }, h('b', null, x.title), h('small', null, nx ? `下一件：${x.topic || ''} · 暂未开放` : x.topic ? `接着学：${x.topic} · 暂未开放` : status(x)))); })),
      h('div.sign', null, h('small', null, '这一段的完成标志'), h('b', null, s.done_sign)), h('button.plain.wide', { onclick: () => app.go('route', { list: false, why: false, stage: s.stage_id, fly: true }) }, ic('map'), '在地图上看'));
    const head = h('div.taskhead', null, h('div', null, h('h1', null, t.title), h('p', null, t.ask)), t.open ? h('button.go.big', { id: 'learn', onclick: () => learn(t.task_id) }, mine ? w.verb : '开始学') : h('span.soon', null, t.book ? '不用做题，看教材就行' : '暂未开放')), v = t.watch && RES.get(t.watch);
    return h('div.split', null, side, h('div.main', null, head, chips(t), p.status === 'owing' && h('p.owe', null, '还差一句理由。写完这件事才算做完。'), p.status === 'done' && h('div.mine', null, h('small', null, '你写下的理由'), h('p', null, p.reason)),
      v ? [h('h3.sec', null, '先看'), h('div.video', null, h('button.thumb', { 'aria-label': `去看 ${v.title}`, onclick: () => learn(t.task_id, 'watch') }, poster(v)), h('div', null, h('h2', null, v.title), h('p.by', null, `${v.teacher} · ${v.school}`, h('span', null, mmss(v.seconds))), tags(v), reason(v, t) && h('div.whyv', null, h('p', null, ic('chat'), h('b', null, '为什么给你这条：'), reason(v, t)), basis(v)))),
        h('h3.sec', null, '再读和练'), h('div.two', null, h('div.box', null, h('span.rd', null, ic('book')), h('div', null, h('h2', null, '对照教材'), t.read.map(i => cite(i)))), h('div.box', null, h('span.rd', null, ic('pen')), h('div', null, h('h2', null, '练一题'), h('p', null, '同一组数，两种排序各比几次'), h('p.mut', null, '看完就做，做完回到路线')))),
        more(t), h('p.more', null, ic('help'), '忘了怎么数循环次数？', cite(t.refresh, `补看“${N.get(t.refresh).name}”${P(t.refresh)}`), t.more.map(i => RES.get(i)).map(r => [h('span', null, '想看简单选择？'), h('a', { href: r.url, target: '_blank', rel: 'noopener' }, `${r.teacher} 8.4，${mmss(r.seconds)}`, ic('out'))]))]
        : [t.note && h('p.note', null, t.note), h('h3.sec', null, t.book ? '看教材' : '会学到'), h('ul.cards', null, [t.anchor_node, ...t.related_nodes].map(i => h('li', null, h('b', null, N.get(i).name), h('p', null, N.get(i).def), h('div', null, cite(i, `教材 ${P(i)}`), h('button.cite', { onclick: () => app.go('map', { node: i }) }, '在地图上看'), h('small', null, videos(i).length ? '有视频' : '暂无视频'))))),
          !t.book && w && w.id !== t.task_id && h('p.note', null, `这件事还没有做好练习，先看看要学什么。${w.p.status === 'done' ? '' : `现在可以做的是“${w.task.title}”。`}`)]));
  }

  // ------------------------------------------------------------ 学习页
  const learn = async (id, at) => { const t = T.get(id); if (!t?.open) return; if (store.learning !== id) await store.add('start', id); app.remember(); const p = store.task(id); app.go('learn', { task: id, step: at || (p.step === 'done' ? 'practice' : p.step === 'reason' ? 'practice' : p.step), side: null, stage: stageOf(id).stage_id }); };
  const clip = async (r, t) => { watching = 'video'; if (S.view !== 'learn' || S.step !== 'watch') await learn(t.task_id, 'watch'); player?.seek(r.segment[0]); };
  let player = null, draft = {}, watching = 'video';   // 播放器留用同一个元素，换右侧内容时不打断播放
  function video(r) {
    if (player?.r === r) return player.el; const el = h('div.screen'); let from0 = 0; player = { r, el, seek: null };
    const trouble = m => { el.replaceChildren(h('div.msg', null, h('b', null, m), h('p', null, '可以先看教材，或者看本页的逐步演示，一样能做后面的题。'), h('div', null, h('button.go', { onclick: () => { watching = 'steps'; app.paint(); } }, '看逐步演示'), h('button.plain', { onclick: () => { app.go('learn', { side: T.get(S.task).anchor_node }); } }, `看教材 ${P(T.get(S.task).anchor_node)}`)))); };
    const frame = () => navigator.onLine ? el.replaceChildren(h('iframe', { src: `https://player.bilibili.com/player.html?bvid=${r.bvid}&autoplay=1&danmaku=0&high_quality=1${from0 ? `&t=${Math.floor(from0)}` : ''}`, allow: 'autoplay; fullscreen', allowfullscreen: '', title: r.title, referrerpolicy: 'no-referrer' })) : trouble('现在没有联网，视频打不开');
    const web = () => { player.seek = s => { from0 = s; env.embed === false ? window.open(`${r.url}?t=${Math.floor(s)}`, '_blank', 'noopener') : frame(); }; if (!navigator.onLine) return trouble('现在没有联网，视频打不开'); el.replaceChildren(h(env.embed === false ? 'a.start' : 'button.start', env.embed === false ? { href: r.url, target: '_blank', rel: 'noopener' } : { onclick: frame }, poster(r), h('span.cap', null, env.embed === false ? '去 B 站看这一讲' : '点这里播放', h('small', null, '来自 B 站，需要联网')))); };
    if (env.videos?.includes(r.resource_id)) { const v = h('video', { controls: '', preload: 'metadata', src: `media/${r.resource_id}` }); v.addEventListener('error', web); el.append(v); player.seek = s => { const go = () => { v.currentTime = s; v.play().catch(() => {}); }; v.readyState ? go() : v.addEventListener('loadedmetadata', go, { once: true }); }; } else web(); return el;
  }
  /** 这一讲里与今天任务有关的片段。 */
  const pieces = t => { const want = new Set([t.anchor_node, ...t.related_nodes]), L = [...RES.values()].filter(r => r.parent_id === t.watch && G.tags[r.resource_id]?.nodes.some(n => want.has(n.id) && n.role === '主要讲')); return L.length ? h('div.pieces', null, h('small', null, '要紧的几段', mock(L[0])), L.map(r => h('button', { 'data-clip': r.resource_id, onclick: () => clip(r, t) }, h('span', null, clock(r.segment[0])), r.title))) : null; };
  const reset = () => { draft = {}; player = demo = live = null; watching = 'video'; };
  let live = null;   // 看视频时只换右侧一栏：移动播放器所在的元素会让播放从头开始
  let demo = null; function steps(t) { return (demo?.t === t ? demo : demo = { t, el: stepper(t) }).el; }
  function learnPage() {
    const t = T.get(S.task), s = stageOf(t.task_id), p = store.task(t.task_id), v = RES.get(t.watch), can = p.step !== 'watch', at = can && S.step !== 'watch' ? 'practice' : 'watch';
    const st = (k, n, name, done) => h('button.st' + (at === (k === 'reason' ? 'practice' : k) && !(k === 'practice' && p.ok) && !(k === 'reason' && !p.ok) ? '.on' : '') + (done ? '.done' : ''), { disabled: k !== 'watch' && !can || k === 'reason' && !p.ok || at === (k === 'reason' ? 'practice' : k) ? '' : null, onclick: () => app.go('learn', { step: k === 'watch' ? 'watch' : 'practice' }) }, h('i', null, done ? ic('ok') : n), name);
    const bar = h('div.bar', null, h('button.backto', { id: 'back', onclick: back }, ic('prev'), '回到我的路线'), h('b', null, `第 ${no(s)} 段 · ${t.title}`), h('div.sts', null, st('watch', 1, '看视频', can), h('hr'), st('practice', 2, '练一题', p.ok), h('hr'), st('reason', 3, '说理由', p.status === 'done')));
    const side = S.side ? h('aside.side.read', null, app.reader(S.side, () => app.go('learn', { side: null }))) : null, open = (i, txt) => h('button.near', { 'data-side': i, onclick: () => app.go('learn', { side: i }) }, ic(i === t.refresh ? 'help' : 'book'), txt);
    if (at === 'watch') {
      const aside = side || h('aside.side', null, h('div.ask', null, h('small', null, '带着这个问题看'), h('b', null, t.watch_question)), reason(v, t) && h('div.whybox', null, h('small', null, '为什么给你这条'), h('p', null, reason(v, t)), basis(v)), pieces(t), h('div.nearby', null, h('small', null, '旁边放着'), open(t.anchor_node, `教材 ${P(t.anchor_node)}：${N.get(t.anchor_node).name}`), open(t.refresh, `补看：${N.get(t.refresh).name} ${P(t.refresh)}`)));
      const key = [t.task_id, watching, can, p.status].join(), wide = 'cols2' + (S.side ? ' wide' : ''); if (live?.key === key && live.root.isConnected) { const c = live.root.lastChild; c.className = wide; c.lastChild.replaceWith(aside); return live.root; }
      const root = h('div.learn', null, bar, h('div', { class: wide }, h('div.left', null,
      h('div.tabs', { role: 'tablist' }, [['video', '老师讲解'], ['steps', '逐步演示']].map(([k, n]) => h('button', { role: 'tab', 'aria-selected': String(watching === k), onclick: () => { watching = k; app.paint(); } }, n))), watching === 'video' ? video(v) : steps(t),
      h('div.under', null, h('div', null, h('h2', null, watching === 'video' ? v.title : '同一组数，两种排序一步步怎么比'), h('p.by', null, watching === 'video' ? [`${v.teacher} · ${v.school}`, h('span', null, mmss(v.seconds))] : '比较次数按教材算法数出')), watching === 'video' && h('details.trouble', null, h('summary', null, '打不开？'), h('div', null, h('a', { href: v.url, target: '_blank', rel: 'noopener' }, '去 B 站打开这一讲', ic('out')), h('button', { onclick: () => app.go('learn', { side: t.anchor_node }) }, `看教材 ${P(t.anchor_node)}`), h('button', { onclick: () => { watching = 'steps'; app.paint(); } }, '看本页的逐步演示'))),
        h('button.go.big', { id: 'practice', onclick: async () => { if (!can) await store.add('practice', t.task_id); app.go('learn', { step: 'practice' }); } }, can ? '去练一题' : '看完了，练一题'))), aside)); live = { key, root }; return root;
    }
    return h('div.learn', null, bar, h('div.cols2' + (S.side ? '.wide' : ''), null, exercise(t, p), side || h('aside.side', null, write(t, p, s), !p.ok && h('div.nearby', null, h('small', null, '想再看看'), open(t.anchor_node, `教材 ${P(t.anchor_node)}：${N.get(t.anchor_node).name}`), open(t.read[1], `教材 ${P(t.read[1])}：${N.get(t.read[1]).name}`), open(t.refresh, `补看：${N.get(t.refresh).name} ${P(t.refresh)}`)))));
  }
  function exercise(t, p) {
    const x = t.exercise, last = p.answers.at(-1), tried = new Set(p.answers.filter(a => !a.ok).map(a => a.choice)), c = t.counts.near;
    const table = h('div.table', null, h('b', null, '每处理一个数，各要比几次'), h('table', null, h('tbody', null, h('tr', null, h('th', null, '直接插入'), c.insertion.rows.map(r => h('td', null, h('small', null, r.x), r.n)), h('td.sum', null, `共 ${c.insertion.n} 次`)), h('tr', null, h('th', null, '简单选择'), c.selection.rows.map((r, i) => h('td', null, h('small', null, `第${i + 1}趟`), r.n)), h('td.sum', null, `共 ${c.selection.n} 次`)))));
    const pair = (n, a, b, note) => h('div', null, h('b', null, n), [['直接插入', a, 'a'], ['简单选择', b, 'b']].map(([k, v, cl]) => h('p.bar1', null, h('span', null, k), h('i.' + cl, { style: `width:${v * .3}rem` }), h('em', null, `${v} 次`))), note && h('small', null, note));
    return h('div.left.ex', null, h('h2', null, x.question), chips(t), h('div.opts', { role: 'group', 'aria-label': '选项' }, x.options.map(o => { const right = p.ok && o.id === x.answer, bad = !p.ok && last?.choice === o.id; return h('button.opt' + (right ? '.right' : bad ? '.bad' : tried.has(o.id) ? '.tried' : ''), { 'data-opt': o.id, disabled: p.ok ? '' : null, onclick: async e => { e.currentTarget.disabled = true; await store.add('answer', t.task_id, { choice: o.id }); if (store.task(t.task_id).wrong >= 2 && !store.task(t.task_id).explained) await store.add('explain', t.task_id); } }, h('i', null, o.id), h('span', null, o.text), right && h('em', null, ic('ok'), '答对了'), bad && h('em', null, '再想想')); })),
      last && !p.ok && h('div.reply', { role: 'status' }, h('p', null, x.options.find(o => o.id === last.choice).reply), h('small', null, p.wrong >= 2 ? '看看下面的表，再选一次。' : '再试一次，不急。')), p.wrong >= 2 && !p.ok && table,
      p.ok && h('div.result', null, h('div.pairs2', null, pair('接近有序', c.insertion.n, c.selection.n), pair('完全倒过来', t.counts.reverse.insertion, t.counts.reverse.selection, '35 次里有 7 次是和监视哨比，不算它们也是 28 次')), h('p.end', null, x.conclusion), h('p.mut', null, x.limit), h('details', null, h('summary', null, '每一步是怎么比的'), table, h('p.mut', null, x.basis))));
  }
  function write(t, p, s) {
    if (!p.ok) return h('div.wait', null, h('small', null, '答对以后'), h('b', null, '用自己的话说一句理由'), h('p', null, '写给自己看，不打分'));
    if (p.status === 'done') { const w = now(); return h('div.fin', null, h('div.mine', null, h('small', null, '你写下的理由'), h('p', null, p.reason)), h('div.finbox', null, h('b', null, ic('ok'), '这件事做完了'), h('ol.dots', null, s.task_ids.map(i => T.get(i)).map(x => h('li' + (store.task(x.task_id).status === 'done' ? '.done' : ''), null, h('i', null, store.task(x.task_id).status === 'done' && ic('ok')), h('span', null, x.title)))), w.next && h('p', null, `下一件：${w.next.title}`, h('small', null, '暂未开放，可以先看说明')), h('button.go.wide.big', { id: 'finish', onclick: back }, '回到我的路线'))); }
    const box = h('textarea', { id: 'reason', rows: 5, maxlength: 2000, placeholder: '比如：数据快要排好时……', 'aria-label': '我的理由', oninput: e => { draft[t.task_id] = e.target.value; ok.disabled = !e.target.value.trim(); } }); box.value = draft[t.task_id] || '';
    const ok = h('button.go', { id: 'save', disabled: box.value.trim() ? null : '', onclick: async () => { ok.disabled = true; await store.add('reason', t.task_id, { text: box.value }); delete draft[t.task_id]; } }, '保存理由');
    return h('div.write', null, h('b', null, '用自己的话说一句理由'), h('p', null, '哪种比较更少？为什么？写给自己看，不打分'), box, h('div.do', null, ok, h('button.plain', { id: 'later', onclick: async () => { await store.add('later', t.task_id); back(); } }, '先不写')));
  }
  const back = () => app.back(stageOf(S.task).stage_id);

  // ------------------------------------------------------------ 地图下方的导航条
  function guidebar() {
    const w = store.has('route') && now(); if (!w) return null; const done = w.p.status === 'done';
    return [h('span.disc', null, w.no), h('div.t', null, h('small', null, !w.started ? '今天的任务' : done ? '下一件 · 暂未开放' : `正在学 · ${w.step}`), h('b', null, done && w.next ? w.next.title : w.task.title)), h('button.plain', { id: 'locate', onclick: () => app.locate() }, ic('here'), w.started ? '回到当前任务' : '去今天的任务'), h('button.go', { id: 'resume', onclick: () => done ? app.go('task', { task: (w.next || w.task).task_id }) : learn(w.id) }, done ? '看说明' : w.verb)];
  }
  /** 知识点卡片里与路线有关的部分。 */
  function inRoute(id) {
    const L = stagesWith(id); if (!L.length) return null; const to = L.find(s => s.stage_id === S.stage) || L.find(s => !finished(s)) || L[0];
    return h('section.inway', null, h('small', null, '在我的路线上'), L.map(s => h('p', null, h('span.disc', null, no(s)), s.title)), S.view === 'route' && S.stage === to.stage_id ? null : h('button.go', { id: 'to-stage', onclick: () => app.go('route', { stage: to.stage_id, why: false, list: false, keep: true }) }, '去我的路线'));
  }
  function menu() {
    const c = store.cur, old = store.all.filter(s => s !== c); return [h('p.k', null, '演示案例'), h('h2', null, G.case.name), h('p', null, c ? `第 ${c.no} 场，${day(c.started_at)}开始` : '还没有开始'), h('button.plain.wide', { id: 'new-session', onclick: () => app.fresh() }, '新开一场'), h('p.mut', null, '从头再来一遍，以前的记录都会保留。'),
      R.origin !== 'manual' && [h('p', null, `现在的路线：${R.origin_label}`), h('button.plain.wide', { id: 'to-demo', onclick: () => app.demo() }, '换回人工编排的示范路线')],
      h('a.plain.wide', { id: 'to-teacher', href: 'teacher.html', target: 'kemai-teacher' }, '去教师端'),
      old.length ? h('details', null, h('summary', null, `以前的 ${old.length} 场`), h('ul', null, old.map(s => { const A = s.events.filter(e => e.kind === 'answer'), r = s.events.findLast(e => e.kind === 'reason'); const U = s.released || []; return h('li', { 'data-session': s.session_id }, h('b', null, `第 ${s.no} 场`), h('small', null, day(s.started_at)), h('p', null, A.length ? `作答：${A.map(e => e.data.choice).join('、')}` : '没有作答'), r && h('p', null, `理由：${r.data.text}`), U.map(u => h('p', null, `标签：${u.title}，${u.version ? `第 ${u.version} 版` : '撤下'}${u.simulated ? '（模拟）' : ''}`))); }))) : null];
  }
  return { sync, resources, now, way, home, panel, list, task, learnPage, guidebar, inRoute, menu, openRoute, learn, stage, T, R, stageOf, reset };
}

// ---------------------------------------------------------------- 逐步演示：每一步取自程序按教材算法执行的记录
function stepper(t) {
  let alg = 'insertion', i = 0, timer = 0; const max = Math.max(...t.numbers), box = h('div.bars'), say = h('p.saying', { role: 'status' }), cnt = h('div.cnt'), pos = h('input', { type: 'range', min: 0, 'aria-label': '进度', oninput: e => { stop(); i = +e.target.value; draw(); } }), B = new Map(t.numbers.map(n => { const e = h('div', null, h('i', { style: `height:${n / max * 100}%` }), h('span', null, n)); box.append(e); return [n, e]; }));
  const F = () => t.counts.near[alg].steps, stop = () => { clearInterval(timer); timer = 0; go.replaceChildren(ic('play'), '播放'); }, step = d => { i = Math.max(0, Math.min(F().length - 1, i + d)); draw(); if (i === F().length - 1) stop(); };
  const go = h('button.go', { onclick: () => { if (timer) return stop(); if (i === F().length - 1) i = 0; draw(); go.replaceChildren(ic('pause'), '暂停'); timer = setInterval(() => go.isConnected ? step(1) : stop(), alg === 'insertion' ? 1500 : 800); } }), tab = [['insertion', '直接插入'], ['selection', '简单选择']].map(([k, n]) => h('button', { 'data-alg': k, onclick: () => { stop(); alg = k; i = 0; draw(); } }, n));
  const prev = h('button.plain', { 'aria-label': '上一步', onclick: () => { stop(); step(-1); } }, ic('prev')), next = h('button.plain', { 'aria-label': '下一步', onclick: () => { stop(); step(1); } }, ic('next'));
  function draw() { const f = F()[i], n = f.a.length; prev.disabled = !i; next.disabled = i === F().length - 1; pos.max = F().length - 1; pos.value = i; f.a.forEach((v, k) => { const e = B.get(v); e.style.left = `${k / n * 100}%`; e.style.width = `${100 / n}%`; e.className = f.at.includes(k) ? 'cmp' : k < f.ok ? 'ok' : ''; }); say.textContent = f.say; cnt.replaceChildren(h('b', null, f.n), ' 次比较'); tab.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.alg === alg))); }
  stop(); draw(); return h('div.screen.demo', null, h('div.dtop', null, h('div.swap', null, tab), cnt), box, say, h('div.ctl', null, prev, go, next, pos));
}
