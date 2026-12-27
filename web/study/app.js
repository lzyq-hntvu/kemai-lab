import { h, s, put, api as raw, btn, lk, seg, tabs, toast, save } from '/lab/core.js';
const api = (n, a) => raw('s_' + n, a, 1), log = (kind, data, task) => api('event', { kind, data, task });
const R = document.documentElement, app = document.getElementById('study'), Q8 = '2025-Q008';
R.dataset.t = localStorage.theme || (matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light');
const NAV = [['', '今天'], ['exams', '真题'], ['find', '找讲解'], ['me', '我的档案']];
const GOAL = { solve: '先把这道题解开', why: '想知道规则为什么这样定', system: '把 B 树系统过一遍', check: '做完了，对照别人怎么讲' };
const day = 86400, when = t => { const d = new Date(t * 1000), n = new Date(), p = x => String(x).padStart(2, '0'), hm = `${p(d.getHours())}:${p(d.getMinutes())}`, k = Math.round((new Date(n.toDateString()) - new Date(d.toDateString())) / 864e5); return k === 0 ? '今天 ' + hm : k === 1 ? '昨天 ' + hm : `${d.getMonth() + 1}月${d.getDate()}日 ` + hm; };
const len = x => x < 90 ? Math.round(x) + ' 秒' : Math.round(x / 60) + ' 分钟', mm = t => `${t / 60 | 0}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
const ladder = n => h('span.lad', { role: 'img', 'aria-label': `证据等级 ${n}/5` }, [1, 2, 3, 4, 5].map(i => h('i' + (i <= n ? '.f' : ''))));
const field = (ph, on, label = '保存', rows = 2) => { const t = h('textarea', { rows, placeholder: ph, 'aria-label': ph }); return h('div.stack', { style: 'gap:7px' }, t, btn(label, async () => { if (!t.value.trim()) return toast('请先写点内容', 1); await on(t.value.trim()); t.value = ''; })); };

// ---------- 树的绘制 ----------
export function tree(t, big) {
  const K = big ? 22 : 16, H = big ? 24 : 18, gap = big ? 14 : 9, vg = big ? 24 : 17, P = [];
  const w = x => { x.w = x.k.length * K + 4; if (x.c.length) { x.cw = x.c.map(w).reduce((a, b) => a + b + gap, -gap); return x.W = Math.max(x.w, x.cw); } return x.W = x.w; };
  const go = (x, X, y) => {
    const cx = X + x.W / 2; let q = X + (x.W - (x.cw || 0)) / 2;
    x.c.forEach((c, i) => { const c0 = go(c, q, y + H + vg); P.unshift(s('line', { x1: cx - x.w / 2 + 2 + K * i, y1: y + H, x2: c0, y2: y + H + vg })); q += c.W + gap; });
    P.push(s('rect', { x: cx - x.w / 2, y, width: x.w, height: H, rx: 5 }), x.k.map((k, i) => s('text', { x: cx - x.w / 2 + 2 + K * (i + .5), y: y + H / 2 + 4, 'text-anchor': 'middle' }, k)));
    return cx;
  };
  const W = w(t); go(t, 1, 1); const dep = x => 1 + (x.c.length ? Math.max(...x.c.map(dep)) : 0), T = dep(t) * (H + vg) - vg + 2;
  return s('svg', { class: 'tr', width: W + 2, height: T, viewBox: `0 0 ${W + 2} ${T}`, role: 'img', 'aria-label': 'B 树示意图' }, P.flat(3));
}
function fromShape(t) {
  const L = t.split('｜').map(r => r.split(',').map(Number)); let cur = L.at(-1).map(k => ({ n: k, c: [] }));
  for (const r of L.slice(0, -1).reverse()) { let i = 0; cur = r.map(k => ({ n: k, c: cur.slice(i, i += k + 1) })); }
  let v = 0; const lab = x => { const k = []; for (let i = 0; i <= x.n; i++) { if (x.c[i]) lab(x.c[i]); if (i < x.n) k.push(++v); } x.k = k; }; lab(cur[0]); return cur[0];
}
const minis = L => h('div.minis', L.map(t => h('figure', tree(fromShape(t)), h('figcaption', t))));

// ---------- 去看视频、回来记录 ----------
let pend = null; const bar = h('div');
function openClip(c, task) {
  window.open(c.url, '_blank', 'noopener');
  const d = { bv: c.bv, p: c.p, t: c.a ?? c.at ?? 0, teacher: c.teacher, label: `${c.teacher} P${c.p} ${mm(c.a ?? c.at ?? 0)}`, kcs: c.kc || [], clip: c.id, spoil: c.spoil || 0, part: c.part };
  log('clip_open', d, task); pend = { ...d, task }; drawBar();
}
function drawBar() {
  if (!pend) return put(bar);
  const p = pend, note = h('input', { type: 'text', placeholder: '顺手记一句：明白了什么，或哪里讲得不对（可不填）', style: 'width:100%', 'aria-label': '看完后的笔记' });
  const end = r => async () => {
    await log('clip_back', { ...p, result: r }, p.task); if (note.value.trim()) await log('note', { text: note.value.trim(), kcs: p.kcs, src: p.label }, p.task);
    pend = null; drawBar(); toast('已记下'); route();
  };
  put(bar, h('section.back', { 'aria-label': '看完视频后记录' }, h('div.row.sb', h('strong', `你去看了 ${p.label}${p.part ? '（' + p.part + '）' : ''}，有用吗？`), lk('没看，忽略', async () => { await log('clip_back', { ...p, kcs: [], result: 'skip', label: p.label + '（没看）' }, p.task); pend = null; drawBar(); })),
    note, h('div.row', btn('解决了', end('yes'), 'p'), btn('懂了一部分', end('part')), btn('没帮助', end('no')))));
}

// ---------- 今天 ----------
async function home(P) {
  const d = await api('home'), first = !d.n_events;
  const q = h('input', { type: 'search', placeholder: '例：为什么根结点可以只有一个关键字', 'aria-label': '你的问题' }), go = () => q.value.trim() && (location.hash = '#/find?' + encodeURIComponent(q.value.trim())); q.onkeydown = e => e.key === 'Enter' && go();
  const soon = d.due.filter(x => x.ready), T = d.tasks[0];
  put(P,
    first ? h('section.pan.stack', h('h1', '从一道不会的真题开始'), h('p.mut', '先自己试，卡住了再找。这里替你做三件事：把卡住的地方对应到具体规则，找到视频里讲它的那几十秒，记下你还没弄清的问题。用哪位老师、看不看教材、按什么顺序，都由你决定。'),
      h('div.stem', '2025 年第 8 题　给 7 个不同的关键字，能够构成的不同 4 阶 B 树的个数是（　）'), h('div.row', h('a', { href: '#/t/' + Q8 }, btn('开始做这道题', () => {}, 'p')), h('a', { href: '#/exams' }, '选别的真题')))
      : h('section.pan.stack', h('h1', '接着上次'), T && h('div.stack', { style: 'gap:6px' }, h('div.stem', `${T.id}　${T.stem.split("（A.")[0]}`), d.last && h('p.mut', `上次停在：${d.last.name}${d.last.text ? '「' + d.last.text + '」' : ''}，${when(d.last.at)}`)), T && h('div.row', h('a', { href: '#/t/' + T.id }, btn('继续', () => {}, 'p')), h('a', { href: '#/exams' }, '换一道真题'))),
    soon.length > 0 && h('section.pan.stack', h('h2', '今天该验证一下'), h('p.mut', '上次做对了，隔了些时间，换一组数还能不能做对？'), soon.map(x => h('div.row.sb', h('span', `${x.id}　${x.stem.split("（A.")[0].slice(0, 50)}`), h('a', { href: `#/t/${x.id}?check` }, btn('做一道变式', () => {}))))),
    h('section.stack', h('h2', '有个具体问题'), h('div.ask', q, btn('找讲解', go, 'p')), h('p.mut.sm', `会同时翻 ${d.counts.ep.toLocaleString()} 个分P的标题、${d.counts.tr_ep} 份逐句转写、${Math.round(d.counts.dm / 1e4)} 万条同学的弹幕、教材和图谱，直接给出视频里的时间点。`)),
    h('div.cols', h('section.stack', h('h2', '还没解决的疑问'), d.open.length ? h('div', d.open.map(n => qItem(n))) : h('p.empty', { style: 'padding:0' }, '暂时没有。学习中冒出的问题会留在这里，直到你说解决了。')),
      h('section.stack', h('h2', 'B 树视频，你停在这里'), h('div', d.resume.map(r => h('div.qs', h('div', h('strong', r.teacher), '　' + r.title.slice(0, 30)), h('div.sm.mut', `${r.day} 停在 ${r.at}，全长 ${r.dur}。`), r.next && h('div.sm', `${r.next.at} 起：${r.next.text}`), h('div', h('a', { href: r.url, target: '_blank', rel: 'noopener' }, '接着看'))))), h('p.sm.mut', '来自你的播放记录，只说明播放器停在哪里，不代表学到了哪里。'))));
}
const qItem = n => h('div.qs', h('div', n.text), h('div.row.sm', h('span.mut', when(n.at) + (n.task ? '　' + n.task : '')), h('a', { href: '#/find?' + encodeURIComponent(n.text.slice(0, 80)) }, '找讲解'), lk('解决了', async () => { const how = prompt('怎么解决的？写一句，方便以后回看。', ''); if (how === null) return; await log('resolve', { ref: n.id, how: how || '已解决', label: n.text.slice(0, 40) }, n.task); route(); })));

// ---------- 真题 ----------
async function exams(P) {
  const list = h('div.exl'), q = h('input', { type: 'search', placeholder: '按知识点、题干或题号筛选', 'aria-label': '筛选真题' }), y = h('select', { 'aria-label': '年份' }, h('option', { value: '' }, '全部年份'));
  const draw = async () => { const d = await api('exams', { q: q.value, year: y.value || null }); if (y.length < 2) d.years.forEach(v => y.append(h('option', { value: v }, v))); put(list, d.rows.length ? d.rows.map(x => h('a', { href: '#/t/' + x.id }, h('span.num.mut', x.id), h('span', x.stem, x.sub && '（' + x.sub + '）', h('div.sm.mut', x.kp.replace('数据结构::', ''), x.secname && `　教材 ${x.sec}`)), h('span.row', x.deep && h('span.st', '已精读'), x.state && h('span.st' + (x.state === '做对过' ? '.good' : '.warn'), x.state)))) : h('p.empty', '没有符合的真题，换个词试试。')); };
  q.oninput = () => { clearTimeout(q.t); q.t = setTimeout(draw, 180); }; y.onchange = draw;
  put(P, h('div.hd', h('h1', '408 数据结构真题'), h('p', '2009 至 2026 年共 220 条。题干是摘要，图和选项请看你手边的真题册。只有 2025 年第 8 题做过逐段精读，其余题目的讲解由检索自动给出。')), h('div.row', q, y), h('section.pan', list)); q.style.width = '320px'; await draw();
}

// ---------- 题目 ----------
let D;
async function task(P, id, arg) {
  D = await api('task', { id }); if (!D.log.length || Date.now() / 1000 - D.log.at(-1).at > 3600) log('task', { label: id }, id);
  const x = D.exam, body = h('div.stack.l'), rail = h('aside.rail', { 'aria-label': '我的进展与疑问' });
  put(P, h('div.two', body, rail)); drawRail(rail, id);
  put(body, h('section.pan.stack', h('div.row.sb', h('span.mut', `${x.year} 年　${x.type}　${x.score} 分　${x.id}`), D.due && h('span.sm.mut', (D.due.at * 1 < Date.now() / 1000 ? '该回来验证了' : '建议回来验证：' + when(D.due.at).split(' ')[0]))),
    h('div.stem', D.deep ? '给 7 个不同的关键字，能够构成的不同 4 阶 B 树的个数是（　）' : x.stem + (x.sub ? '（' + x.sub + '）' : '')), D.has_answer ? answer(id) : h('p.mut', '这道题没有可核对的标准答案，可以记笔记和疑问。')),
    D.deep ? tabs([['b', '搭树台', bench], ['c', '讲解与教材', clips], ['v', '同学也这样问', voices], ['t', '检验', check], ['g', '图谱与规则', graph], ['a', '交给 AI', e => handoff(e, id)]], arg === 'check' ? 't' : sessionStorage.tab8 || 'b') : generic(id));
  if (D.deep) body.querySelector('.tabs').addEventListener('click', e => { const i = [...e.currentTarget.children].indexOf(e.target.closest('button')); if (i >= 0) sessionStorage.tab8 = 'bcvtga'[i]; });
}
function answer(id) {
  const o = D.deep ? D.options : { A: '', B: '', C: '', D: '' }, out = h('div'), box = h('div.opts'); let pick, conf = 'unsure';
  const draw = () => put(box, Object.entries(o).map(([k, v]) => h('button', { type: 'button', 'aria-pressed': String(k === pick), onclick: () => { pick = k; draw(); } }, k, v !== '' && '　' + v))); draw();
  const sub = async () => {
    if (!pick) return toast('先选一个选项', 1);
    const r = await api('answer', { choice: pick, conf, task: id });
    put(out, r.ok ? h('div.msg.good', h('strong', '选对了。'), D.deep ? h('div', conf === 'guess' ? '你说是猜的，这次不计入证据。到搭树台把每一棵都搭出来，才知道自己是不是真会。' : '四个选项猜中的机会有四分之一。能在搭树台把每一棵都搭出来，或换一组数还能做对，才算独立解决。') : h('div', '已记为“单选做对”。'))
      : h('div.msg.warn', h('strong', D.deep ? `${r.value} 不对。先别急着看答案，想想这个问题：` : '不对。'), r.nudge.map(n => h('div', n.text)), D.deep && h('div.row', lk('看看哪种想法会得到 ' + r.value, async e => { const w = await api('why', { value: r.value }); put(out.querySelector('.w'), w.why.map(t => h('div', '· ' + t.text))); }), lk('去找讲解', () => { sessionStorage.kc = JSON.stringify(r.nudge.map(n => n.kc)); sessionStorage.tab8 = 'c'; route(); })), h('div.w')));
    drawRail(null, id);
  };
  return h('div.stack', box, h('div.row', seg([['guess', '猜的'], ['unsure', '不太确定'], ['sure', '有把握']], conf, v => { conf = v; }), btn('提交', sub, 'p'), D.deep && !D.seen_answer && lk('我以前见过答案', async () => { await log('hint', { what: 'known', label: '事先知道答案' }, id); toast('好。搭全会记为“有提示”，换一组数做对才算独立'); D.seen_answer = true; })), out);
}
let railE;
async function drawRail(e, id) {
  railE = e || railE; const d = e ? D : await api('task', { id }); if (!e) D = d;
  put(railE, h('section.pan.stack', h('h2', d.deep ? '这道题的七个关键点' : '涉及的知识点'), h('div.ev', d.kcs.map(k => h('button', { type: 'button', onclick: () => d.deep && kcCard(k, id) }, h('b', k.name), ladder(k.ev.level), h('small', k.ev.name, k.ev.wrong && '；最近做错过一次')))), h('p.sm.mut', '没有记录就是未知，不代表不会。看视频最多到第一格。')),
    h('section.pan.stack', h('h2', '随手记'), field('冒出的疑问', async t => { await log('question', { text: t }, id); drawRail(null, id); toast('已放进待解决的疑问'); }, '存为疑问'),
      d.notes.filter(n => n.kind === 'question' && !n.done).map(qItem),
      h('details.pl', h('summary', `笔记 ${d.notes.filter(n => n.kind !== 'question').length} 条`), h('div.stack', { style: 'padding-top:8px' }, field('笔记', async t => { await log('note', { text: t }, id); drawRail(null, id); }, '保存笔记'), d.notes.filter(n => n.kind !== 'question').reverse().map(n => h('div.qs.sm', h('div', n.text), h('span.mut', (n.src || (n.kind === 'ai' ? 'AI 讨论' : '')) + '　' + when(n.at)))))))); 
}
function dialog(title, ...k) {
  const d = h('dialog.pan', { style: 'max-width:660px;width:92vw;color:inherit;max-height:84vh;overflow:auto', onclick: e => e.target === d && d.close(), onclose: () => d.remove() }, h('div.stack', h('div.row.sb', h('h2', title), lk('关闭', () => d.close())), k)); document.body.append(d); d.showModal(); return d;
}
function kcCard(k, id) {
  const d = dialog(k.name, k.ev.why.length > 0 && h('p.sm.mut', '目前证据：' + k.ev.why.map(w => w.text + (w.at ? `（${when(w.at)}）` : '')).join('；')), h('blockquote', '先自己想：' + k.nudge), h('details.pl', h('summary', '看解释'), h('div.stack', { style: 'padding-top:10px' }, h('p', k.text), k.book.map(b => bookBit(b, id, k.id)))),
    h('div.row', btn('找讲这一点的片段', () => { sessionStorage.kc = JSON.stringify([k.id]); sessionStorage.tab8 = 'c'; d.close(); route(); }, 'p'), btn('我觉得懂了', async () => { await log('self', { kcs: [k.id], label: k.name }, id); d.close(); drawRail(null, id); })));
}
const bookBit = (b, id, kc) => h('div.qs', h('div.sm.mut', `教材 ${b.page} 页`), h('div', b.text), h('div.sm', lk('看前后文', async () => { const r = await api('book', { para: b.para }); log('read', { kcs: kc ? [kc] : [], label: `教材 ${b.page} 页` }, id); dialog(`教材 ${b.page} 页前后`, r.rows.map(x => h('p' + (x.i === r.para ? '' : '.mut'), { style: 'max-width:none' }, x.i === r.para ? h('mark', x.text) : x.text)), h('p.sm.mut', '文字由教材扫描识别得到，公式可能有误，以纸质书为准。')); })));

// ---------- 搭树台 ----------
function bench(E) {
  const mk = (k, c) => ({ k, c: c || [] }), key = 'bench8'; let T, nums = true, step = 0, bad = [];
  try { T = JSON.parse(sessionStorage[key]); } catch { T = mk(1, [mk(1), mk(1)]); }
  const area = h('div.bench'), out = h('div'), got = h('div.stack'), used = h('strong.num');
  const sum = t => t.k + t.c.reduce((a, c) => a + sum(c), 0), at = (p, q = bad) => q.some(b => b.at.join() === p.join());
  const fit = t => { while (t.c.length && t.c.length < t.k + 1) t.c.push(mk(1, t.c[0].c.length ? [mk(1), mk(1)] : [])); t.c.length = t.c.length ? t.k + 1 : 0; };
  const change = f => () => { f(); bad = []; put(out); draw(); };
  function draw() {
    sessionStorage[key] = JSON.stringify(T); let v = 0;
    const node = (t, p) => {
      const ks = []; const kids = []; for (let i = 0; i <= t.k; i++) { if (t.c[i]) kids.push(node(t.c[i], [...p, i])); if (i < t.k) ks.push(++v); }
      return h('div.nd' + (at(p) ? '.bad' : ''), h('div.bx', h('button', { type: 'button', title: '少放一个关键字', 'aria-label': '少放一个关键字', disabled: t.k <= 1, onclick: change(() => { t.k--; fit(t); }) }, '−'), h('span.ks', ks.map(n => h('i', nums ? n : ''))), h('button', { type: 'button', title: '多放一个关键字', 'aria-label': '多放一个关键字', disabled: t.k >= 6, onclick: change(() => { t.k++; fit(t); }) }, '+')),
        h('button.gr', { type: 'button', onclick: change(() => { t.c = t.c.length ? [] : Array.from({ length: t.k + 1 }, () => mk(1)); }) }, t.c.length ? '收起孩子' : p.length > 2 ? '' : '长出孩子'), kids.length > 0 && h('div.ch', kids));
    };
    const el = node(T, []); put(area, el); const n = sum(T); put(used, `已放 ${n} / 7 个关键字`); used.style.color = n === 7 ? '' : 'var(--ink2)';
  }
  const drawGot = L => put(got, h('h3', L.length ? `你已搭出 ${L.length} 棵` : '还没有搭出的树'), L.length ? minis(L) : h('p.mut', '搭好一棵就放进来，系统会检查它是否合法、是否重复。'));
  const sub = async () => {
    const r = await api('build', { tree: T }); bad = r.bad; draw(); drawGot(r.found);
    put(out, r.bad.length ? h('div.msg.warn', h('strong', '这棵还不行：'), r.bad.map(b => h('div', '· ' + b.text))) : r.dup ? h('div.msg', '这一棵你已经搭过了。') : h('div.msg.good', '合法，已放进来。'));
  };
  put(E, h('p.mut', '把你能想到的树一棵一棵搭出来。孩子个数会随关键字个数自动变化，其余规则要你自己把关。总共有几棵，不会提前告诉你。'),
    h('section.pan.stack', h('div.row.sb', used, h('label.f.sm', h('input', { type: 'checkbox', checked: nums, onchange: e => { nums = e.target.checked; draw(); } }), '按顺序填上 1～7')), area, h('div.row', btn('检查并放进来', sub, 'p')), out),
    h('section.pan.stack', got, h('div.row', btn('我找全了', async () => { const r = await api('build_done'); put(out2, r.ok ? h('div.msg.good', h('strong', `全部 ${r.n} 棵，一棵不漏。`), h('div', r.hinted ? `这次用过提示（${r.hinted}），记为“有提示做对”。换一组数再做对，才算独立。` : '没有用提示，记为“独立做对”。明天再换一组数试试。'), h('div', lk('去做一道变式', () => { sessionStorage.tab8 = 't'; route(); }))) : h('div.msg.warn', '还没全。再想想有没有哪一类你没试过。')); drawRail(null, Q8); }), btn('给点提示', async () => { step = Math.min(3, step + 1); const r = await api('build_hint', { step }); put(out2, h('div.msg', r.text, step < 3 && h('div.sm.mut', '再点一次，提示会更具体。'))); }), lk('清空重搭', async () => { if (!confirm('清空已搭出的树？之前的记录仍保留在档案里。')) return; drawGot((await api('build_reset')).found); step = 0; })), h('div')));
  const out2 = E.lastChild.lastChild; draw(); drawGot(D.found);
}

// ---------- 讲解 ----------
function clipCard(c, id) {
  const mx = 6.2;
  return h('div.clip', h('h3', c.teacher, h('span', `　P${c.p}　${c.part}　${mm(c.a)}–${mm(c.b)}，${len(c.b - c.a)}`)), h('div', c.why), h('div.quo', `转写原话：“${c.quote}”`), c.note && h('div.sm', h('span.st.warn', '留意'), ' ' + c.note),
    h('div.row', btn('去 B 站看这一段', () => openClip(c, id), 'p'), c.spoil > 0 && h('span.st', c.spoil === 2 ? '含答案' : '会提示解法'), c.seen_text && h('span.sm.mut', c.seen_text)),
    h('details.pl', h('summary', '为什么排在这里'), h('div.bars', { style: 'padding-top:8px' }, Object.entries(c.parts).flatMap(([k, v]) => [h('span', k), h('span', h('i' + (v < 0 ? '.neg' : ''), { style: `width:${Math.min(100, Math.abs(v) / mx * 100)}%` })), h('span.num', (v > 0 ? '+' : '') + v)])), h('p.sm.mut', { style: 'padding-top:6px' }, '教师偏好：' + c.pref_note)));
}
function clips(E) {
  let kcs = []; try { kcs = JSON.parse(sessionStorage.kc || '[]'); } catch { } sessionStorage.removeItem('kc');
  const S = { goal: D.goal || 'solve', kcs, pref: 1, fresh: 1, short: 1, spoil: false }, list = h('div'), ch = h('div.chips'), bk = h('div'); let all = false;
  const draw = async () => {
    const r = await api('clips', S), n = all ? r.rows.length : 4;
    put(ch, D.kcs.map(k => h('button.chip', { type: 'button', 'aria-pressed': String(S.kcs.includes(k.id)), onclick: () => { S.kcs = S.kcs.includes(k.id) ? S.kcs.filter(x => x !== k.id) : [...S.kcs, k.id]; draw(); } }, k.name)));
    put(list, r.rows.length ? r.rows.slice(0, n).map(c => clipCard(c, Q8)) : h('p.empty', '精读过的片段里没有专门讲这一点的。看看下面的教材原文，或到搭树台动手试。'), r.rows.length > n && btn(`再看 ${r.rows.length - n} 段`, () => { all = true; draw(); }));
    const B = D.kcs.filter(k => !S.kcs.length || S.kcs.includes(k.id)).flatMap(k => k.book.map(b => [b, k.id])); put(bk, B.length ? B.map(([b, k]) => bookBit(b, Q8, k)) : h('p.mut', '教材没有直接讲这一点。'));
  };
  const rg = (k, t) => h('label.f', t, h('input', { type: 'range', min: 0, max: 3, step: .5, value: S[k], onchange: e => { S[k] = +e.target.value; draw(); } }));
  put(E, h('div.stack', h('h3', '这次想要什么'), seg(Object.entries(GOAL), S.goal, v => { S.goal = v; S.spoil = v === 'check'; log('goal', { goal: v }, Q8); D.goal = v; all = false; draw(); }), h('h3', '卡在哪一点（可多选，不选就是全部）'), ch,
    h('details.pl', h('summary', '调整排序依据'), h('div.row', { style: 'padding-top:8px;gap:20px' }, rg('pref', '我偏好的老师'), rg('fresh', '没看过的优先'), rg('short', '短的优先'), h('label.f', h('input', { type: 'checkbox', onchange: e => { S.spoil = e.target.checked; draw(); } }), '允许会提示解法的片段')))),
    h('section.pan', list), h('section.pan.stack', h('h2', '教材怎么说'), bk)); return draw();
}

// ---------- 同学的疑问 ----------
function voices(E) {
  put(E, h('p.mut', '这些是弹幕里真实出现过的问题。先自己答，再点开。答案由本系统的枚举程序或教材核对过。'), h('section.pan', D.voices.map(v => h('div.qs', h('strong', v.text), h('div.sm.mut', `${v.teacher} P${v.p} ${v.at} 处的弹幕　关于“${D.kcs.find(k => k.id === v.kc).name}”`), h('details.pl', { ontoggle: e => e.target.open && log('hint', { what: 'voice', label: '看了同学疑问的回应' }, Q8) }, h('summary', '看回应'), h('p', { style: 'padding-top:6px' }, v.answer)), h('div.sm', lk('这也是我的疑问', async () => { await log('question', { text: v.text, src: '弹幕' }, Q8); drawRail(null, Q8); }))))));
}

// ---------- 检验 ----------
function check(E) {
  const box = h('div.stack'), real = h('div'); let kind = 'auto', turn = 0;
  const quiz = (v, host, again) => {
    const out = h('div'), inp = h('input', { type: 'number', min: 0, style: 'width:110px;font-size:16px', 'aria-label': '你的答案' });
    const send = async x => { const r = await api('variant_answer', { id: v.id, value: x }); put(out, h('div.msg' + (r.ok ? '.good' : '.warn'), h('strong', r.ok ? '对。' : `不对，应为 ${r.answer}。`), r.diag.length > 0 && h('div', '你的数字与这种想法吻合：' + r.diag.join('；')), r.why.map(t => h('div', t))), again && btn('再来一道', again)); drawRail(null, Q8); };
    inp.onkeydown = e => e.key === 'Enter' && inp.value !== '' && send(inp.value);
    put(host, h('div.stem', v.stem), v.tree && tree(v.tree, 1), v.options ? h('div.opts', v.options.map(([k, t]) => h('button', { type: 'button', onclick: () => send(k) }, t))) : h('div.row', inp, btn('提交', () => inp.value === '' ? toast('先填一个数', 1) : send(inp.value), 'p')), out);
  };
  const next = async () => { const my = ++turn, v = await api('variant', { kind }); if (my === turn) quiz(v, box, next); };
  put(E, h('p.mut', '变式由程序枚举出题并算出答案，不是题库里的原题。同一天里反复做对，只能到“独立做对”；隔天换一组数还做对，才到最后一格。'),
    h('section.pan.stack', seg([['auto', '我最没把握的'], ['count', '数形态'], ['height', '判断高度'], ['min', '最少关键字'], ['legal', '是不是 B 树'], ['reach', '只靠插入']], kind, k => { kind = k; next(); }), box),
    h('section.pan.stack', h('h2', '用同一套规则能做的真题'), h('p.mut', '改成了填数，避免选项帮你排除。'), real));
  put(real, D.real.map(r => { const b = h('div.stack', { style: 'padding-top:8px' }); return h('details.qa', { ontoggle: e => e.target.open && !b.children.length && quiz({ ...r }, b) }, h('summary', r.id, r.done && '　已做对'), b); }));
  return next();
}

// ---------- 图谱与规则 ----------
function graph(E) {
  const box = h('div.stack.l'), show = async () => {
    const [d, k] = await Promise.all([api('need'), api('kg')]), nm = Object.fromEntries(D.kcs.map(x => [x.id, x.name]));
    put(box, h('section.pan.stack', h('h2', '改动一条规则，答案变不变'), h('p.mut', `正确是 ${d.right}。答案变了，说明这条规则是解题必需的；这比看题目标签可靠，标签只写着“B 树”。`),
      h('div.tw', h('table', h('thead', h('tr', h('th', '如果这样想'), h('th.n', '会数出'), h('th', '说明必须懂'))), h('tbody', d.tweaks.map(t => h('tr', h('td', t.text), h('td.n', t.n), h('td', nm[t.kc])))))), h('h3', '改了也不影响答案，所以这道题不必先学'), d.same.map(x => h('div', h('strong', x.name), '　', h('span.mut', x.text)))),
      kgView(k), solver());
  };
  put(E, box); if (D.seen_answer || D.complete) return show();
  put(box, h('section.pan.stack', h('p', '这一页会显示答案，以及每条规则对答案的影响。建议先自己作答或搭过树再看。'), h('div', btn('现在就看', show))));
}
function kgView(k) {
  const w = h('section.pan.stack'), redraw = r => put(w, ...view(r));
  const route1 = p => h('div.route', p.flatMap((n, i) => [i > 0 && '→', i === 0 || i === p.length - 1 ? h('b', n) : n]));
  const view = k => [h('h2', '图谱能带你走到哪里'), h('p.mut', `从图谱里的“B-树”出发，相邻的知识点有 ${k.near.length - 1} 个，这道题真正用到的只有标记的几个。`),
    h('div.chips', k.near.map(n => h('span.chip' + (n.need ? '.t1' : '.off'), { title: n.need || '本题不需要' }, n.name + (n.need ? '　要用' : '')))),
    h('p', `还缺的一块在第六章：“${k.far.map(f => f.name).join('”和“')}”。在 v1.0 图谱里，从“B-树”走到“${k.target}”要 ${k.path.length - 1} 步，${k.no_contain ? '' : '如果只走先修和相关关系，则根本走不到。'}沿着图谱推荐下一个知识点，不会遇到它。`),
    h('details.pl', h('summary', `看这 ${k.path.length - 1} 步`), route1(k.path)), k.path2 && k.path2.length < k.path.length && h('div.msg.good', `加上你确认的补充后，只要 ${k.path2.length - 1} 步：`, route1(k.path2)),
    h('h3', '可以补进图谱的知识点'), h('p.sm.mut', '补充只存在你的学习记录里，不改动 v1.0 图谱。每次修改都留有记录。'), k.ext.map(x => h('div.qs', h('div.row', h('strong', x.name), h('span.st' + (x.status === 'confirmed' ? '.good' : ''), { proposed: '待你确认', confirmed: '已采用', rejected: '不采用' }[x.status]), h('span.sm.mut', x.by)), h('div.sm', x.rel.map(r => `${r[0]}「${r[1]}」`).join('　')), h('div', x.why), h('div.sm.mut', '来源：' + (x.src || '未填写')), x.rev.length > 0 && h('details.pl.sm', h('summary', `修改记录 ${x.rev.length} 次`), x.rev.map(r => h('div', when(r.at) + '　' + r.text))),
      h('div.row.sm', x.status !== 'confirmed' && lk('采用', async () => redraw(await api('ext_save', { name: x.name }))), lk('修改说明', async () => { const t = prompt('新的说明', x.why); if (t) redraw(await api('ext_save', { name: x.name, why: t })); }), x.status !== 'rejected' && lk('不采用', async () => redraw(await api('ext_save', { name: x.name, status: 'rejected' })))))), addExt(redraw)];
  redraw(k); return w;
}
function addExt(done) {
  const n = h('input', { type: 'text', placeholder: '知识点名称', 'aria-label': '知识点名称' }), t = h('input', { type: 'text', placeholder: '与哪个知识点有关，如 B-树', 'aria-label': '相关知识点', list: 'kps' }), r = h('select', { 'aria-label': '关系' }, ['相关', '先修', '包含于', '类比'].map(x => h('option', x))), w = h('input', { type: 'text', placeholder: '为什么要补', 'aria-label': '理由' }), src = h('input', { type: 'text', placeholder: '来源：视频时间点、教材页码或 AI 名称', 'aria-label': '来源' }), dl = h('datalist', { id: 'kps' });
  t.oninput = async () => { const L = (await raw('search', { q: t.value, type: 1, limit: 12 }, 1)).rows; put(dl, L.map(x => h('option', { value: x.name }))); };
  return h('details.pl', h('summary', '自己补一个'), h('div.stack', { style: 'padding-top:10px' }, h('div.row', n, r, t, dl), w, src, btn('保存', async () => { done(await api('ext_save', { name: n.value, rel: t.value ? [[r.value, t.value.trim()]] : [], why: w.value, src: src.value })); toast('已补充'); })));
}
function solver() {
  const n = h('input', { type: 'number', min: 1, max: 12, value: 6, 'aria-label': '关键字个数' }), m = h('input', { type: 'number', min: 3, max: 8, value: 4, 'aria-label': '阶' }), out = h('div.stack');
  return h('section.pan.stack', h('h2', '枚举器：拿它核对任何说法'), h('p.mut', '例如 AI 告诉你“6 个关键字有 6 棵”，这里可以当场验证。'), h('div.row', n, '个关键字', m, '阶', btn('列出来', async () => { const r = await api('solve', { n: n.value, m: m.value }); put(out, h('strong', `共 ${r.count} 种，高度 ${r.heights[0] === r.heights[1] ? r.heights[0] : r.heights.join(' 到 ')} 层。固定一种分裂方式只做插入，能得到其中 ${r.insert_one} 种。`), h('div.minis', r.trees.map(t => h('figure', tree(t.tree), h('figcaption', t.shape))))); })), out);
}

// ---------- 交给 AI ----------
function handoff(E, id) {
  const st = h('textarea', { rows: 2, placeholder: '用自己的话写卡在哪里（可不填）', 'aria-label': '卡在哪里' }), out = h('textarea', { rows: 16, readOnly: true, 'aria-label': '交接单内容', style: 'font-size:13px' }); let p = 'talk';
  const draw = async () => { out.value = (await api('handoff', { purpose: p, stuck: st.value, task: id })).text; }; st.onchange = draw;
  const tool = h('input', { type: 'text', placeholder: '哪个 AI', style: 'width:150px', 'aria-label': 'AI 名称' }), back = h('textarea', { rows: 3, placeholder: '把讨论得出的结论贴回来', 'aria-label': 'AI 讨论结论' });
  put(E, h('section.pan.stack', h('h2', '带着上下文去问'), h('p.mut', '交接单写明了题目、教材定义、你做过什么、还疑惑什么，贴给任何 AI 都能直接开始。你还没做完时，它会要求对方不要说出答案。'), seg([['talk', '讨论卡点'], ['check', '检查推理'], ['quiz', '陪我练'], ...(id === Q8 ? [['anim', '做动画']] : [])], p, k => { p = k; draw(); }), st, out,
    h('div.row', btn('复制', async () => { try { await navigator.clipboard.writeText(out.value); } catch { out.select(); document.execCommand('copy'); } log('handoff', { purpose: p, label: p }, id); toast('已复制'); }, 'p'))),
    h('section.pan.stack', h('h2', '把结论带回来'), back, h('div.row', tool, btn('保存', async () => { if (!back.value.trim()) return toast('先贴上结论', 1); await log('ai', { text: back.value.trim(), src: 'AI：' + (tool.value.trim() || '未注明') }, id); back.value = ''; drawRail(null, id); toast('已存入笔记，标为尚未核实'); })), h('p.sm.mut', 'AI 的说法会标为“未核实”。数字类结论可以用“图谱与规则”里的枚举器验证，再到档案里改标记。'))); return draw();
}

// ---------- 没有精读过的真题 ----------
function generic(id) {
  return tabs([['c', '讲解与教材', e => { put(e, h('p.mut', `按“${D.terms.join('、')}”自动检索得到，没有人工核对。`), h('section.pan', D.rows.length ? D.rows.map(r => hit(r, id)) : h('p.empty', '没有找到合适的讲解。到“找讲解”换个说法试试。')), h('section.pan.stack', h('h2', '教材'), D.book.map(b => bookBit(b, id)))); }],
    ['v', '同学也这样问', e => put(e, h('section.pan', D.asks.length ? D.asks.map(a => ask(a, id)) : h('p.empty', '弹幕里没有找到相近的问题。')))], ['s', '同类真题', e => put(e, h('section.pan', h('div.exl', D.similar.length ? D.similar.map(x => h('a', { href: '#/t/' + x.id }, h('span.num.mut', x.id), x.stem)) : h('p.empty', '没有标为同一知识点的其他真题。'))))], ['a', '交给 AI', e => handoff(e, id)]]);
}
const hit = (r, id) => h('div.clip', h('h3', r.teacher, h('span', `　P${r.p}　${r.np === 1 ? r.video : r.part}`)), r.quote && h('div.quo', `${r.at_text} 转写：“${r.quote}”`), r.dm.length > 0 && h('div.dms', r.dm.slice(0, 3).map(d => h('div', h('span', d.at), d.text))),
  h('div.row', btn(`从 ${r.at_text} 看`, () => openClip(r, id), 'p'), h('span.st', { title: r.by === '转写' ? '老师的原话里出现了这些词' : '根据弹幕推断老师在讲这一点。抽查中约一半能对上，随机只有两成' }, r.by === '转写' ? '按原话定位' : '按弹幕推断'), r.spoil > 0 && h('span.st.warn', r.spoil === 2 ? '含第 8 题答案' : '会提示第 8 题解法'), r.seen_text && h('span.sm.mut', r.seen_text)));
const ask = (a, id) => h('div.qs', h('div', a.text), h('div.row.sm', h('span.mut', `${a.teacher} P${a.p} ${a.part}　${a.at}`), h('a', { href: a.url, target: '_blank', rel: 'noopener' }, '看老师当时在讲什么')));

// ---------- 找讲解 ----------
async function find(P, _, arg) {
  const q0 = arg ? decodeURIComponent(arg) : '', q = h('input', { type: 'search', value: q0, placeholder: '用自己的话写，例：一个结点只有一个关键字还算 4 阶吗', 'aria-label': '你的问题' }), out = h('div.stack.l'), go = () => { const v = q.value.trim(); if (v.length < 2) return toast('请至少输入两个字', 1); const t = '#/find?' + encodeURIComponent(v); location.hash === t ? run(v) : location.hash = t; };
  q.onkeydown = e => e.key === 'Enter' && go();
  const run = async v => {
    put(out, h('p.mut', '正在翻找……')); const r = await api('find', { q: v });
    put(out, h('div.row', h('span.mut', '按这些词找：' + r.terms.join('、')), btn('存为疑问', async () => { await log('question', { text: v }); toast('已放进待解决的疑问'); })),
      h('div.cols', { style: 'grid-template-columns:minmax(0,1.5fr) minmax(0,1fr)' }, h('section.pan.stack', h('h2', '视频里讲到的地方'), h('div', r.rows.length ? r.rows.map(x => hit(x)) : h('p.empty', '没有找到。换成教材里的说法，或只留一两个关键词再试。'))),
        h('div.stack.l', h('section.pan.stack', h('h2', '教材'), h('div', r.book.length ? r.book.map(b => bookBit(b)) : h('p.mut', '教材里没有直接对应的段落。'))), r.asks.length > 0 && h('section.pan.stack', h('h2', '同学问过'), h('div', r.asks.map(a => ask(a)))),
          (r.kg.length > 0 || r.ext.length > 0) && h('section.pan.stack', h('h2', '图谱里的知识点'), h('div.chips', r.kg.map(n => h('a.chip.t1', { href: '/lab/#/graphs', target: '_blank', onclick: () => { sessionStorage.cur = n; } }, n)), r.ext.map(x => h('span.chip', { title: x.why }, x.name + '（补充）')))), r.exam.length > 0 && h('section.pan.stack', h('h2', '考过的真题'), h('div.exl', r.exam.map(x => h('a', { href: '#/t/' + x.id }, h('span.num.mut', x.id), x.stem)))),
          r.comments.length > 0 && h('section.pan.stack', h('h2', '评论区'), h('div', r.comments.map(c => h('div.qs.sm', h('div', c.text), h('div.row', h('span.mut', `${c.teacher}　${c.likes || 0} 赞`), h('a', { href: c.url, target: '_blank', rel: 'noopener' }, '打开视频')))))))));
  };
  put(P, h('div.hd', h('h1', '找讲解'), h('p', '写下眼前的问题，直接到视频的时间点。大多数视频没有转写，会借助同学在那一刻发的弹幕来推断位置。')), h('div.ask', q, btn('找', go, 'p')), out); if (q0) await run(q0); else q.focus();
}

// ---------- 档案 ----------
async function me(P) {
  const d = await api('profile'), up = h('input', { type: 'file', accept: '.json', hidden: true, onchange: async e => { try { const r = await api('load', { data: JSON.parse(await e.target.files[0].text()) }); toast(`导入 ${r.added} 条新记录`); route(); } catch (x) { if (x instanceof SyntaxError) toast('文件不是有效的 JSON', 1); } } });
  const kc = L => h('div.tw', h('table', h('thead', h('tr', h('th', '关键点'), h('th', '目前证据'), h('th', '依据'))), h('tbody', L.map(k => h('tr', h('td', k.name), h('td', h('div.row', ladder(k.level), h('span.sm', d.levels[k.level]))), h('td.sm', k.why.map(w => w.text + (w.at ? `，${when(w.at)}` : '')).join('；') || h('span.mut', '还没有记录'), k.wrong && h('div.mut', `做错过：${k.wrong.text}，${when(k.wrong.at)}`)))))));
  put(P, h('div.hd', h('div.row.sb', h('h1', '我的档案'), h('div.row', btn('导出', async () => save(`kemai-study_${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(await api('export'), (k, v) => k === '_ms' ? undefined : v), 'application/json')), btn('导入', () => up.click()), up)), h('p', '全部保存在这台电脑的 var/learn.db。换电脑时导出再导入，记录会合并，不会重复。')),
    h('section.pan.stack', h('h2', '2025 年第 8 题的关键点'), kc(d.kcs)), d.other.length > 0 && h('section.pan.stack', h('h2', '其他真题涉及的知识点'), kc(d.other)),
    h('div.cols', h('section.pan.stack', h('h2', '笔记、疑问与 AI 结论'), h('div', d.notes.length ? d.notes.map(n => h('div.qs', h('div', n.text), h('div.row.sm', h('span.mut', [{ note: '笔记', question: '疑问', ai: 'AI 结论' }[n.kind], n.task, n.src, when(n.at)].filter(Boolean).join('　')), n.done && h('span.st.good', n.done), n.kind === 'ai' && (n.verify ? h('span.st' + (n.verify.ok ? '.good' : '.crit'), n.verify.how) : [h('span.st.warn', '未核实'), lk('已核实', () => ver(n, true)), lk('发现有误', () => ver(n, false))])))) : h('p.empty', '还没有笔记。'))),
      h('div.stack.l', h('section.pan.stack', h('h2', '谁的讲解对你有用'), d.teachers.length ? h('div', d.teachers.map(t => h('div.qs.sm', h('strong', t.name), h('div', `解决了 ${t.yes} 次，懂了一部分 ${t.part} 次，没帮助 ${t.no} 次`)))) : h('p.mut', '看完片段回来点一下“解决了”或“没帮助”，这里会慢慢看出规律，也会影响推荐顺序。')),
        d.facts.length > 0 && h('section.pan.stack', h('h2', '已核对的资料错误与口径'), h('div', d.facts.map(f => h('div.qs.sm', h('strong', f.src), h('div', f.text), f.url && h('a', { href: f.url, target: '_blank', rel: 'noopener' }, '去原视频核对'))))))),
    h('section.pan.stack', h('h2', '学习过程'), d.log.length ? h('div.tl', d.log.slice(0, 80).map(e => h('div', h('span.mut.num', when(e.at)), h('span', e.name), h('span', e.text), lk('撤回', async () => { if (!confirm('撤回这条记录？原记录会保留，但不再计入证据。')) return; await log('void', { ref: e.id }); route(); })))) : h('p.empty', '还没有学习记录。')));
}
async function ver(n, ok) { const how = prompt(ok ? '怎么核实的？例：用枚举器数过、对照教材 239 页' : '哪里有误？', ''); if (how === null) return; await log('verify', { ref: n.id, ok, how: (ok ? '已核实：' : '有误：') + (how || '未说明') }, n.task); route(); }

// ---------- 路由 ----------
let seq = 0; const page = h('main.study'), nav = h('nav', { style: 'display:contents', 'aria-label': '主导航' });
async function route() {
  const [p, arg] = location.hash.replace(/^#\//, '').split('?'), [k, id] = p.split('/'), n = ++seq, el = h('div.stack.l'), y = scrollY, same = route.last === location.hash; route.last = location.hash;
  put(nav, NAV.map(([i, t]) => h('a.i' + (i === k || i === 'exams' && k === 't' ? '.on' : ''), { href: '#/' + i }, t)), h('a.i', { href: '/kg/' }, '知识图谱'));
  document.title = (NAV.find(x => x[0] === k)?.[1] || id || '今天') + ' · 课脉学习台';
  try { await ({ exams, find, me, t: task }[k] || home)(el, k === 't' ? decodeURIComponent(id || Q8) : null, arg); } catch (e) { console.error(e); if (!el.children.length) put(el, h('p.empty', '页面加载失败：' + e.message)); }
  if (n !== seq) return; put(page, bar, el); scrollTo(0, same ? y : 0);
}
addEventListener('hashchange', route);
const logo = h('span', { style: 'display:contents' }); logo.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M3 6c6 0 6 6 18 6" stroke="var(--c1)"/><path d="M3 12h18" stroke="var(--c2)"/><path d="M3 18c6 0 6-6 18-6" stroke="var(--c3)"/></svg>';
app.append(h('header.top', h('div', h('a.brand', { href: '#/' }, logo, '课脉'), nav, h('div.end', h('a', { href: '/lab/', target: '_blank' }, 'v1.0 实验台'), h('label.f', h('input', { type: 'checkbox', checked: R.dataset.t === 'dark', onchange: e => { R.dataset.t = localStorage.theme = e.target.checked ? 'dark' : 'light'; } }), '深色')))), page);
api('home').then(d => { pend = d.pending; drawBar(); }); route();
