// 图谱工坊：浏览、审核、构建、质量
const $ = document.querySelector.bind(document), root = $('#kg');
export function h(sel, a, ...kids) {
  const [t, ...c] = sel.split('.'), e = document.createElement(t || 'div'); if (c.length) e.className = c.join(' ');
  if (a === null || typeof a !== 'object' || a.nodeType || Array.isArray(a)) { kids.unshift(a); a = {}; }
  for (const [k, v] of Object.entries(a)) { if (v == null || v === false) continue; if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'style') e.style.cssText = v; else if (k in e && !['list', 'form', 'type'].includes(k)) e[k] = v; else e.setAttribute(k, v === true ? '' : v); }
  for (const x of kids.flat(9)) if (x != null && x !== false) e.append(x.nodeType ? x : String(x)); return e;
}
const put = (e, ...k) => { e.replaceChildren(...k.flat(9).filter(x => x != null && x !== false).map(x => x.nodeType ? x : document.createTextNode(x))); return e; };
const S = (t, a, ...k) => { const e = document.createElementNS('http://www.w3.org/2000/svg', t); for (const [n, v] of Object.entries(a || {})) n.startsWith('on') ? e.addEventListener(n.slice(2), v) : v != null && e.setAttribute(n, v); e.append(...k.flat(9)); return e; };
let tt; const toast = (m, bad) => { $('.toast')?.remove(); const e = h('div.toast' + (bad ? '.e' : ''), { role: 'status' }, m); document.body.append(e); clearTimeout(tt); tt = setTimeout(() => e.remove(), bad ? 6000 : 2600); };
async function call(url, opt) { let r, j; try { r = await fetch(url, opt); j = await r.json(); } catch { toast('连接不上本地服务，请确认程序仍在运行', 1); throw Error('offline'); } if (!r.ok) { toast(j.error || '操作失败', 1); throw Error(j.error); } return j; }
const get = (n, q = {}) => call(`api/${n}?` + new URLSearchParams(q)), post = (n, d) => call('api/' + n, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) });
const btn = (t, f, c = '') => h('button.b' + (c && '.' + c), { type: 'button', onclick: async e => { const b = e.currentTarget; b.disabled = true; try { await f(e); } catch (x) { if (x instanceof TypeError) throw x; } finally { b.disabled = false; } } }, t);
const lk = (t, f) => h('button.t', { type: 'button', onclick: f }, t);
const TY = { concept: '概念', structure: '结构', algorithm: '算法', theorem: '定理性质', method: '方法', application: '应用', unspecified: '未分类' }, LV = { core: '核心', normal: '一般', extension: '拓展', unspecified: '未分级' };
const RT = { prerequisite: ['先修', '需要先懂', '学会后可以学'], is_a: ['属于', '是下列的一种', '包含的种类'], uses: ['用到', '用到', '被用于'], implements: ['实现', '实现了', '实现方式'], applies_to: ['应用于', '用来解决', '可用的方法'], derives: ['推导', '可推出', '由此推出'], contrasts: ['对比', '对比', '对比'], related: ['相关', '相关', '相关'], synonym: ['同义', '同义', '同义'] };
const ST = { accepted: '采纳', disputed: '存疑', rejected: '已否决' }, pct = x => x == null ? '—' : (x * 100).toFixed(1) + '%';

let ws = '', G = null, by = {}, kids = {}, out = {}, inn = {};
async function load() {
  if (G && G._ws === ws) return G;
  G = await get('graph', { ws }); G._ws = ws; by = {}; kids = {}; out = {}; inn = {};
  for (const n of G.nodes) by[n.id] = n;
  for (const n of G.nodes) (kids[n.parent && by[n.parent].module === n.module ? n.parent : n.module] ??= []).push(n);
  for (const e of G.edges) { (out[e.from] ??= []).push(e); (inn[e.to] ??= []).push(e); }
  return G;
}
const go = (v, x) => location.hash = `#/${encodeURIComponent(ws)}/${v}${x ? '/' + encodeURIComponent(x) : ''}`;

// ---------- 浏览 ----------
let tree, cur, pgBox, opened = new Set();
async function browse(m, id) {
  await load();
  if (!tree || tree._ws !== ws || !m.contains(tree)) {
    const q = h('input', { type: 'search', placeholder: '找知识点、别名、英文或定义', 'aria-label': '搜索知识点' }), ty = h('select', { 'aria-label': '类型' }, h('option', { value: '' }, '全部类型'), Object.entries(TY).map(([k, v]) => h('option', { value: k }, v)), h('option', { value: '~inf' }, '含模型推断'), h('option', { value: '~rev' }, '已人工确认')), ls = h('div.ls');
    const draw = () => {
      const k = q.value.trim().toLowerCase(), f = ty.value;
      if (k || f) { const R = G.nodes.map(n => [n, !k ? 1 : n.name.toLowerCase().includes(k) ? 3 : (n.aliases.join('|') + n.en).toLowerCase().includes(k) ? 2 : n.definition.toLowerCase().includes(k) ? 1 : 0]).filter(([n, s]) => s && (!f || (f === '~inf' ? n.basis === 'inferred' : f === '~rev' ? n.reviewed : n.type === f))).sort((a, b) => b[1] - a[1]); return put(ls, h('div.sm.mut', { style: 'padding:4px 8px' }, `${R.length} 个`), R.slice(0, 300).map(([n]) => leaf(n, 0))); }
      put(ls, G.chapters.map(c => [h('button.c', { onclick: () => { opened.has(c.id) ? opened.delete(c.id) : opened.add(c.id); draw(); }, 'aria-expanded': String(opened.has(c.id)) }, `${c.id} ${c.title}`, h('span', G.nodes.filter(n => c.modules.includes(n.module)).length)), opened.has(c.id) && c.modules.map(i => { const M = G.modules.find(x => x.id === i); return [h('button.m', { title: M.aim, onclick: () => { opened.has(i) ? opened.delete(i) : opened.add(i); draw(); }, 'aria-expanded': String(opened.has(i)) }, M.title, h('span', G.nodes.filter(n => n.module === i).length)), opened.has(i) && (kids[i] || []).map(n => sub(n, 1))]; })]));
    };
    const leaf = (n, d) => h('button.x' + (n.basis === 'inferred' ? '.inf' : '') + (cur === n.id ? '.on' : ''), { style: `padding-left:${8 + (d ? 18 + d * 14 : 0)}px`, 'data-id': n.id, title: TY[n.type], onclick: () => go('n', n.id) }, n.name), sub = (n, d) => [leaf(n, d), (kids[n.id] || []).map(x => sub(x, d + 1))];
    q.oninput = ty.onchange = draw; tree = h('div.tree', h('div.fl', q, ty), ls); tree._ws = ws; tree._draw = draw; pgBox = h('aside.pg', { 'aria-label': '教材原页' });
    put(m, h('div.br', tree, h('div.nodev'), pgBox));
  }
  const n = by[id] || G.nodes.find(x => x.name === id); cur = n?.id;
  if (n) { opened.add(G.modules.find(x => x.id === n.module).chapter).add(n.module); }
  tree._draw(); const box = $('.nodev'); box.scrollTop = 0;
  if (!n) return home(box);
  tree.querySelector('.on')?.scrollIntoView({ block: 'nearest' }); detail(box, n);
  const s = n.sources[0] || n.facts[0]; s ? page(s.pdf, s) : put(pgBox, h('p.empty', '这个知识点没有教材引文，定义来自模型归纳，请核对后再使用。'));
}
function home(box) {
  const c = G.checks; put(box, h('h1', G.title), h('p.mut', G.goal),
    h('section', h('h2', '这份图谱'), h('div.tw', h('table', h('tbody', [['知识点', `${c.nodes} 个，其中 ${c.nodes_with_source} 个有教材引文`], ['关系', `采纳 ${c.accepted} 条，其中跨章 ${c.cross_chapter} 条；存疑 ${c.disputed} 条`], ['来源', `${G.source.name}，${G.source.pages} 页`], ['生成', G.generated.at.replace('T', ' ')], ['人工修正', `${G.generated.corrections} 处`]].map(([a, b]) => h('tr', h('th', a), h('td', b))))))),
    h('section', h('h2', '跨章先修'), h('p.mut.sm', '行是先学的一章，列是依赖它的一章，数字为先修关系条数。点格子查看。'), matrix()));
  put(pgBox, h('p.empty', '选中一个知识点后，这里显示它在教材中的原页，并标出依据所在位置。'));
}
function matrix() {
  const ch = Object.fromEntries(G.modules.map(m => [m.id, m.chapter])), T = {}, C = G.chapters, list = h('div');
  for (const e of G.edges) if (e.type === 'prerequisite' && e.status === 'accepted') { const a = ch[by[e.from].module], b = ch[by[e.to].module]; if (a !== b) (T[a + '>' + b] ??= []).push(e); }
  const mx = Math.max(1, ...Object.values(T).map(x => x.length));
  return h('div.stack', h('div.tw', h('table.mx', { style: 'width:auto' }, h('thead', h('tr', h('th'), C.map(c => h('th', { title: c.title }, c.id)))), h('tbody', C.map(a => h('tr', h('th.l', `${a.id} ${a.title}`), C.map(b => { const E = T[a.id + '>' + b.id]; return h('td', E && { style: `background:color-mix(in srgb,var(--c1) ${12 + 58 * E.length / mx}%,var(--sf))` }, E ? h('button.t', { style: 'color:inherit;width:100%;text-align:center', title: `${a.title} → ${b.title}`, onclick: () => put(list, h('h3', `${a.title} → ${b.title}`), E.map(e => h('div.rel', h('div', lk(by[e.from].name, () => go('n', e.from)), ' → ', lk(by[e.to].name, () => go('n', e.to))), h('small', e.reason)))) }, E.length) : ''); })))))), list);
}
function detail(box, n) {
  const M = G.modules.find(m => m.id === n.module), A = [], p = n.parent && by[n.parent];
  const rel = (e, o) => h('div.rel' + (e.status !== 'accepted' ? '.dis' : ''), h('div', lk(by[o].name, () => go('n', o)), ' ', e.type === 'prerequisite' && e.direct === false && h('span.tag', { title: '可由其他先修关系推出' }, '间接')), h('div.row', e.status !== 'accepted' && h('span.tag.w', ST[e.status]), e.check.by === 'teacher' && h('span.tag.g', '人工'), !G.readonly && lk('核对', () => edgeDlg(e))), h('small', e.reason, e.sources[0] ? [' ', lk(`教材第 ${e.sources[0].printed} 页`, () => page(e.sources[0].pdf, e.sources[0]))] : e.basis === 'teacher' ? '' : '（模型推断）'));
  for (const [t, L] of Object.entries(RT)) {
    const a = (t === 'contrasts' ? [...(out[n.id] || []), ...(inn[n.id] || [])] : t === 'prerequisite' ? inn[n.id] || [] : out[n.id] || []).filter(e => e.type === t && e.status !== 'rejected'), b = t === 'contrasts' ? [] : (t === 'prerequisite' ? out[n.id] || [] : inn[n.id] || []).filter(e => e.type === t && e.status !== 'rejected');
    if (a.length) A.push([L[1], a.map(e => rel(e, e.from === n.id ? e.to : e.from))]); if (b.length) A.push([L[2], b.map(e => rel(e, e.from === n.id ? e.to : e.from))]);
  }
  const src = s => h('button.src', { type: 'button', onclick: e => { document.querySelectorAll('.src.on').forEach(x => x.classList.remove('on')); e.currentTarget.classList.add('on'); page(s.pdf, s); } }, h('span', s.quote ? ['“', tex(s.quote), '”'] : '原文不随仓库分发'), h('small', `教材第 ${s.printed} 页${s.section ? `，${s.section} 节` : ''}`, s.match === 'fuzzy' && '，与转写略有出入'));
  put(box, h('div.stack', { style: 'gap:7px' }, h('div.sm.mut', `${M.title}`, p && [' / ', lk(p.name, () => go('n', p.id))]), h('div.row.sb', h('h1', n.name), !G.readonly && h('div.row', !n.reviewed && btn('确认无误', async () => { await post('correct', { ws, kind: 'node', op: 'confirm', id: n.id, name: n.name }); await refresh(n.id); toast('已确认'); }), btn('修改', () => editDlg(n)))),
    h('div.row', h('span.tag', TY[n.type]), h('span.tag', LV[n.level]), n.basis === 'inferred' && h('span.tag.w', { title: '教材没有明确定义，由模型归纳' }, '模型推断'), n.reviewed && h('span.tag.g', '已人工确认'), (n.aliases.length > 0 || n.en) && h('span.mut.sm', [n.aliases.length && '又称 ' + n.aliases.join('、'), n.en].filter(Boolean).join('；')))),
    h('p.def', tex(n.definition)), n.objective && h('p.mut', '学习目标：' + n.objective),
    nbh(n),
    h('section', h('h2', '教材依据'), n.sources.length ? n.sources.map(src) : h('p.mut', '没有教材引文。')),
    n.facts.length > 0 && h('section', h('h2', '性质与要点'), h('div', n.facts.map(f => h('div.fact', h('b', f.aspect), h('div', tex(f.text), ' ', lk(`第 ${f.printed} 页`, () => page(f.pdf, f))))))),
    A.map(([t, L]) => h('section', h('h2', t), h('div', L))),
    (kids[n.id] || []).length > 0 && h('section', h('h2', '下级知识点'), h('div.row', kids[n.id].map(x => lk(x.name, () => go('n', x.id))))),
    n.also_in.length > 0 && h('p.sm.mut', '也出现在：' + n.also_in.map(i => G.modules.find(m => m.id === i)?.title).filter(Boolean).join('、')));
}
const SUP = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹', '+': '⁺', '-': '⁻' };
const SYM = { times: '×', cdot: '·', le: '≤', leq: '≤', ge: '≥', geq: '≥', neq: '≠', ne: '≠', in: '∈', sum: '∑', lfloor: '⌊', rfloor: '⌋', lceil: '⌈', rceil: '⌉', cdots: '⋯', ldots: '…', dots: '…', alpha: 'α', beta: 'β', Delta: 'Δ', infty: '∞', rightarrow: '→', to: '→', emptyset: '∅', cup: '∪', cap: '∩', approx: '≈', log: 'log', ln: 'ln', min: 'min', max: 'max', left: '', right: '', langle: '⟨', rangle: '⟩', quad: ' ', pm: '±' };
function tex(t) { // 行内公式的轻量显示：上下标与常用符号；复杂公式保留原文，可看原页
  return t.replaceAll('**', '').split(/(\$[^$]+\$)/).map(x => { if (!x.startsWith('$')) return x; const e = h('span'); let v = x.slice(1, -1).replace(/\\(?:text|mathrm|operatorname|mathbf)\{([^}]*)\}/g, '$1').replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, '($1)/($2)').replace(/\\([a-zA-Z]+)\s?/g, (m, k) => k in SYM ? SYM[k] : m); for (const p of v.split(/(_\{[^{}]*\}|_[A-Za-z0-9]|\^\{[^{}]*\}|\^[A-Za-z0-9])/)) { const m = /^([_^])\{?([^{}]*)\}?$/.exec(p); e.append(m ? h(m[1] === '_' ? 'sub' : 'sup', m[2]) : p.replace(/[{}]/g, '')); } return e; });
}
function nbh(n) { // 直接先修 → 本点 → 后续
  const pick = (L, k) => (L || []).filter(e => e.type === 'prerequisite' && e.status === 'accepted' && e.direct !== false).map(e => by[e[k]]), a = pick(inn[n.id], 'from').slice(0, 7), b = pick(out[n.id], 'to').slice(0, 7); if (!a.length && !b.length) return null;
  const H = 26, g = 8, rows = Math.max(a.length, b.length, 1), ht = rows * (H + g) + 24, W = 200, cut = s => { let w = 0, r = ''; for (const c of s) { w += c.charCodeAt(0) > 255 ? 12 : 6.7; if (w > W - 26) return r + '…'; r += c; } return r; }, y = (i, k) => 24 + (rows - k) * (H + g) / 2 + i * (H + g), mid = y(0, 1) + H / 2;
  const box = (x, i, k, m, me) => S('g', me ? { class: 'me' } : { tabindex: 0, role: 'link', onclick: () => go('n', m.id), onkeydown: e => e.key === 'Enter' && go('n', m.id) }, S('title', {}, m.name), S('rect', { x, y: y(i, k), width: W, height: H, rx: 6 }), S('text', { x: x + 11, y: y(i, k) + 17 }, cut(m.name)));
  return h('section', h('h2', '学习路径'), S('svg', { class: 'nb', viewBox: `0 0 720 ${ht}`, role: 'img', 'aria-label': `${n.name} 的直接先修与后续` }, S('text', { class: 'cap', x: 0, y: 12 }, a.length ? '先学' : ''), S('text', { class: 'cap', x: 520, y: 12 }, b.length ? '之后可学' : ''),
    a.map((_, i) => S('path', { d: `M${W} ${y(i, a.length) + H / 2}C230 ${y(i, a.length) + H / 2} 230 ${mid} 260 ${mid}` })), b.map((_, i) => S('path', { d: `M460 ${mid}C490 ${mid} 490 ${y(i, b.length) + H / 2} 520 ${y(i, b.length) + H / 2}` })), a.map((m, i) => box(0, i, a.length, m)), box(260, 0, 1, n, 1), b.map((m, i) => box(520, i, b.length, m))));
}
async function page(p, s) { // 教材原页与依据位置
  const im = h('img', { src: `page/${encodeURIComponent(ws)}/${p}.png`, alt: `教材 PDF 第 ${p} 页`, onerror: async () => { const t = await get('page', { ws, page: p }), f = s?.block; put(sh, h('div', { style: 'padding:14px 16px;color:#15191e;font-size:13px;display:grid;gap:9px' }, h('p', { style: 'color:#59626d' }, '没有原书 PDF 或未安装 pypdfium2，不能显示原页。有转写文字时列在下面。'), t.blocks.map(b => h('div', { 'data-b': b.id, style: 'white-space:pre-wrap;overflow-wrap:anywhere;' + (b.id === f ? 'background:#f2a60026;outline:2px solid #f2a600;border-radius:3px' : '') }, b.text.replaceAll('**', ''))))); sh.querySelector(`[data-b='${f}']`)?.scrollIntoView({ block: 'center' }); } }), sh = h('div.sheet', im), off = G.source.page_offset;
  for (const x of s?.spans || []) if (x.pdf === p && x.box) sh.append(h('i', { style: `left:${x.box[0] * 100 - .6}%;top:${x.box[1] * 100 - .4}%;width:${(x.box[2] - x.box[0]) * 100 + 1.2}%;height:${(x.box[3] - x.box[1]) * 100 + .8}%` }));
  const span = s?.spans?.length > 1 && s.spans.find(x => x.pdf !== p);
  put(pgBox, h('div.row.sb', h('b.sm', p > off ? `教材第 ${p - off} 页` : `PDF 第 ${p} 页`), h('div.row', span && lk('本段跨页，看另一页', () => page(span.pdf, s)), btn('上一页', () => page(Math.max(1, p - 1), s)), btn('下一页', () => page(Math.min(G.source.pages, p + 1), s)))), sh, s && !(s.spans || []).some(x => x.box) && h('p.sm.mut', '这一段没有坐标，无法在图上标出，请按引文查找。')); pgBox.scrollTop = 0;
  const f = sh.querySelector('i'); if (f) im.onload = () => { pgBox.scrollTop = Math.max(0, f.offsetTop - 120); };
}
const refresh = async id => { G = null; tree = null; await load(); await browse($('#m'), id); };
function dlg(title, body, act) { const d = h('dialog', h('form', { method: 'dialog' }, h('h2', title), body, h('div.row', act, btn('取消', () => d.close())))); d.onclose = () => d.remove(); document.body.append(d); d.showModal(); return d; }
function editDlg(n) {
  const f = { name: h('input', { type: 'text', value: n.name }), type: h('select', Object.entries(TY).map(([k, v]) => h('option', { value: k, selected: k === n.type }, v))), level: h('select', Object.entries(LV).map(([k, v]) => h('option', { value: k, selected: k === n.level }, v))), aliases: h('input', { type: 'text', value: n.aliases.join('、') }), definition: h('textarea', { rows: 4, value: n.definition }), objective: h('textarea', { rows: 2, value: n.objective }) };
  const send = async (x, m) => { await post('correct', { ws, kind: 'node', id: n.id, name: n.name, ...x }); d.close(); await refresh(x.op === 'drop' ? '' : n.id); toast(m); };
  const d = dlg('修改知识点', [h('label', '名称', f.name), h('div.row', h('label', '类型', f.type), h('label', '层次', f.level)), h('label', '别名，用顿号分隔', f.aliases), h('label', '定义', f.definition), h('label', '学习目标', f.objective)], [btn('保存', () => send({ op: 'edit', set: { name: f.name.value.trim(), type: f.type.value, level: f.level.value, aliases: f.aliases.value.split(/[、,，]/).map(x => x.trim()).filter(Boolean), definition: f.definition.value.trim(), objective: f.objective.value.trim() } }, '已保存'), 'p'), btn('删除此知识点', () => confirm(`删除“${n.name}”及它的关系？修正记录会保留。`) && send({ op: 'drop' }, '已删除'), 'd')]);
}
function edgeDlg(e) {
  const act = (op, m) => btn(m, async () => { await post('correct', { ws, kind: 'edge', op, from: e.from, type: e.type, to: e.to }); d.close(); await refresh(cur); toast('已记录'); });
  const C = { agree: '同意', reversed: '认为方向相反', no: '认为不成立', unsure: '难以判定' }, V = { keep: '维持', flip: '改正方向', retype: '改为当前类型', drop: '否决', open: '保留存疑' };
  const d = dlg(`${by[e.from].name} → ${by[e.to].name}`, h('div.stack', h('div', h('span.tag', RT[e.type][0]), ' ', h('span.tag', ST[e.status])), h('p', '理由：' + (e.reason || '无')), e.check.answer && h('p.mut', `独立复核：${C[e.check.answer]}。${e.check.why || ''}`), e.check.verdict && h('p.mut', `仲裁：${V[e.check.verdict]}。${e.check.note || ''}`), e.sources.map(s => h('p.mut', `教材第 ${s.printed} 页：“`, tex(s.quote), '”'))), [e.status !== 'accepted' && act('accept', '采纳'), e.status !== 'disputed' && act('dispute', '标为存疑'), e.type !== 'contrasts' && act('flip', '方向反了'), act('reject', '否决')]);
}

// ---------- 审核 ----------
async function review(m) {
  await load(); const R = await get('review', { ws }), dis = G.edges.filter(e => e.status === 'disputed'), inf = G.nodes.filter(n => n.basis === 'inferred' && !n.reviewed), T = [['存疑关系', dis.length, () => dis.map(e => h('div.rel', h('div', lk(by[e.from].name, () => go('n', e.from)), ` —${RT[e.type][0]}→ `, lk(by[e.to].name, () => go('n', e.to))), lk('核对', () => edgeDlg(e)), h('small', e.check.note || e.reason)))], ['推断的知识点', inf.length, () => inf.map(n => h('div.rel', lk(n.name, () => go('n', n.id)), h('span'), h('small', n.definition)))],
    ['转写待查', R.pages.length, () => [h('p.mut.sm', '两路独立解析不一致的页。点页码对照原页；转写确有错误时可直接改正，再从“章节结构”起重跑。'), R.pages.map(x => h('div.rel', lk(`PDF 第 ${x.page} 页`, () => pageDlg(x.page)), h('span.num.mut', x.score == null ? '' : '一致度 ' + pct(x.score)), h('small', x.fallback ? '本页主转写失败，已用第二路结果代替。' : '', x.missing.length ? `疑似漏转：${x.missing[0]}` : '', x.unsupported.length ? ` 疑似无依据：${x.unsupported[0]}` : '')))]], ['未落实的先修', R.unresolved.length, () => [h('p.mut.sm', '教材默认学习者已经会、但本书没有对应知识点的内容，多为先修课程。'), R.unresolved.map(u => h('div.rel', h('span', u.need), h('span'), h('small', '学习“' + (G.nodes.find(n => n.id === u.node)?.name || u.node) + '”时需要')))]]];
  const box = h('div.pan'), tabs = h('div.tabs', { role: 'tablist' }); let i = 0; const draw = () => { put(tabs, T.map(([t, n], k) => h('button', { role: 'tab', 'aria-selected': String(k === i), onclick: () => { i = k; draw(); } }, `${t} ${n}`))); const L = T[i][2](); put(box, L.length ? L : h('p.empty', '没有待处理事项。')); }; draw();
  put(m, h('main.w', h('h1', '需要人看一眼的地方'), h('p.mut', '程序自己没有把握的内容都列在这里。修正会单独记录，重新生成图谱时自动重放。'), tabs, box));
}
async function pageDlg(p) {
  const d0 = await get('page', { ws, page: p }), sel = h('select', d0.blocks.map(b => h('option', { value: b.id }, `${b.id}　${b.text.slice(0, 36)}`))), ta = h('textarea', { rows: 9 }), up = () => { ta.value = d0.blocks.find(b => b.id === sel.value)?.text || ''; }; sel.onchange = up; up();
  const d = dlg(`PDF 第 ${p} 页`, [h('a', { href: `page/${encodeURIComponent(ws)}/${p}.png`, target: '_blank' }, '在新窗口打开原页'), sel, ta], [btn('保存改正', async () => { await post('correct', { ws, kind: 'block', block: sel.value, text: ta.value }); d.close(); toast('已记录，重跑“章节结构”后生效'); }, 'p'), btn('本页无误', async () => { await post('correct', { ws, kind: 'page', page: p }); d.close(); route(); })]);
}

// ---------- 构建 ----------
let timer; const dur = s => s == null ? '' : s < 90 ? `${Math.round(s)} 秒` : `${(s / 60).toFixed(1)} 分钟`;
async function build(m) {
  const box = h('main.w'); put(m, box); let D;
  const draw = async () => {
    D = await get('build', { ws }); if (!box.isConnected) return clearInterval(timer);
    const next = D.stages.find(s => s.status !== 'done'), run = x => async () => { await post('start', { ws, ...x }); toast('已开始'); await draw(); }, U = D.usage, tot = k => U.reduce((a, u) => a + u[k], 0), paused = next?.id === 'extract' && D.modules.length > 0 && !D.running;
    put(box, h('div.row.sb', h('h1', '构建过程'), h('div.row', D.running ? btn('停止', async () => { await post('stop', { ws }); toast('正在停止，已完成的部分会保留'); }) : [next && btn(next.id === 'pages' ? '开始' : '从断点继续', run({}), 'p'), next && next.id !== 'extract' && ['pages', 'layout', 'book', 'plan'].includes(next.id) && btn('运行到模块划分后暂停', run({ until: 'plan' }))])), h('p.mut', `输入：${D.build.source.name}（SHA-256 ${D.build.source.sha256.slice(0, 16)}…）。每个阶段的产物都单独保存，中断后只补未完成的部分。`),
      h('div.pan', h('div.tw', h('table', h('thead', h('tr', ['阶段', '状态', '进度', '最近一次用时', ''].map(x => h('th', x)))), h('tbody', D.stages.map(s => h('tr', h('td', s.label), h('td', { done: h('span.tag.g', '完成'), running: h('span.tag', D.running ? '进行中' : '已中断'), stopped: h('span.tag.r', '已停止') }[s.status] || h('span.mut', '未开始'), s.error && h('div.sm', { style: 'color:var(--crit)' }, s.error)), h('td', s.total ? h('div.row', h('div.bar', h('i', { style: `width:${100 * s.done / s.total}%` })), h('span.num.sm', `${s.done}/${s.total}`)) : ''), h('td.num', dur(s.sec)), h('td', !D.running && s.status === 'done' && lk('从这里重算', () => confirm(`从“${s.label}”起重算？内容未变的模型调用会直接用缓存。`) && run({ start: s.id })())))))))),
      D.modules.length > 0 && h('details.pan', { open: paused }, h('summary', h('b', `主题模块（${D.modules.length}）`), paused && '　请先确认划分是否合适，再继续'), h('div.tw', h('table', h('thead', h('tr', ['启用', '名称', '教材范围', '字数'].map(x => h('th', x)))), h('tbody', D.modules.map(x => h('tr', h('td', h('input', { type: 'checkbox', checked: x.enabled, disabled: D.running, 'aria-label': '启用 ' + x.title, onchange: async e => { await post('correct', { ws, kind: 'module', id: x.id, enabled: e.target.checked }); toast('已记录，从“主题模块划分”起重算后生效'); } })), h('td', D.running ? x.title : lk(x.title, async () => { const t = prompt('模块名称', x.title); if (t && t !== x.title) { await post('correct', { ws, kind: 'module', id: x.id, title: t }); toast('已记录，从“主题模块划分”起重算后生效'); } }), h('div.sm.mut', x.aim)), h('td', x.sections.length > 1 ? `${x.sections[0]} 至 ${x.sections.at(-1)}` : x.sections[0]), h('td.n', x.chars))))))),
      U.length > 0 && h('div.pan', h('h2', '模型用量'), h('div.tw', h('table', h('thead', h('tr', ['环节', '模型', '调用', '输入', '输出', '标价（美元）'].map((x, i) => h(i > 1 ? 'th.n' : 'th', x)))), h('tbody', U.map(u => h('tr', h('td', { transcribe: '转写', plan: '划分', extract: '抽取', audit: '查漏', resolve: '消歧', relate: '关系', verify: '盲审', judge: '评价' }[u.role] || u.role), h('td', u.model), h('td.n', u.calls), h('td.n', u.in.toLocaleString()), h('td.n', u.out.toLocaleString()), h('td.n', u.usd.toFixed(2)))), h('tr', h('td', h('b', '合计')), h('td'), h('td.n', tot('calls')), h('td.n', tot('in').toLocaleString()), h('td.n', tot('out').toLocaleString()), h('td.n', tot('usd').toFixed(2))))))),
      h('div.pan', h('h2', '记录'), D.warnings.map(w => h('p.sm', w)), h('div.log', D.events.slice().reverse().map(e => `${e.at.slice(5).replace('T', ' ')}　${e.msg}\n`))),
      D.stages.at(-1).status === 'done' && h('div.pan', h('h2', '冻结与导出'), D.releases.length > 0 && D.releases.map(r => h('p.sm.num', `${r.release}　${r.at.replace('T', ' ')}　${r.graph_sha256.slice(0, 20)}…`)), h('div.row', btn('冻结当前图谱', async () => { const r = await post('freeze', { ws }); toast(`已冻结 ${r.release}`); await draw(); }), btn('导出', async e => { const r = await post('export', { ws }), o = $('#ex'); put(o, r.files.map(f => h('a', { href: `export/${encodeURIComponent(ws)}/${f}` }, f))); }), h('span.row', { id: 'ex' }))));
  };
  await draw(); clearInterval(timer); timer = setInterval(() => D.running && !$('dialog') && draw(), 3000);
}
function create(m) {
  const f = h('input', { type: 'file', accept: 'application/pdf' }), n = h('input', { type: 'text', placeholder: '如 os-tang' }), pg = h('input', { type: 'text', placeholder: '留空为整本，如 1-60' });
  put(m, h('main.w', h('h1', '用一份教材 PDF 建立图谱'), h('div.pan', h('label.stack', h('span', '教材 PDF'), f), h('label.stack', h('span', '工作区名称'), n), h('label.stack', h('span', '页码范围（可选，先试一小段较稳妥）'), pg), h('p.sm.mut', '教材页面会发送给所配置的模型服务，以及用于核对的版面解析服务。'),
    h('div.row', btn('建立并运行到模块划分', async () => { if (!f.files[0] || !n.value.trim()) return toast('请选择 PDF 并填写名称', 1); const w = n.value.trim(); await call('api/upload?ws=' + encodeURIComponent(w), { method: 'POST', body: f.files[0] }); await post('start', { ws: w, until: 'plan', set: pg.value.trim() ? [`pages="${pg.value.trim()}"`] : [] }); setTimeout(async () => { await spaces(); ws = w; go('build'); }, 1500); }, 'p')))));
}

// ---------- 质量 ----------
async function quality(m) {
  const R = await get('eval', { ws }); if (!R.graph) return put(m, h('main.w', h('h1', '质量评价'), h('p.empty', '还没有评价结果。在终端运行 python -m kgbuild evaluate 工作区目录。')));
  const i = R.index, p = R.panel, d = R.digitization, T = (H, L) => h('div.tw', h('table', h('thead', h('tr', H.map((x, k) => h(k ? 'th.n' : 'th', x)))), h('tbody', L.map(r => h('tr', r.map((x, k) => h(k ? 'td.n' : 'td', x))))))), q = R.quotes, qt = Object.values(q).reduce((a, b) => a + b, 0);
  put(m, h('main.w', h('h1', '质量评价'), h('p.mut', '按证据强度分开列出：规则核对可以复算；模型评审由不参与抽取的模型完成（它参与过关系盲审，关系一项可能偏乐观），并混入已知错误来检验评审本身；两者都不能代替教师判断。'),
    h('div.pan', h('h2', '规则核对'), T(['项目', '结果'], [['引文逐字见于教材转写', `${q.exact || 0} / ${qt}`], ['引文近似匹配（多为公式记法差异）', q.fuzzy || 0], ['引文找不到出处', q.missing || 0], ['正文页两路解析一致度（中位 / 最低）', `${pct(d.second_median)} / ${pct(d.second_min)}`], ['图谱结构问题', R.graph.problems.length], ['与教材次序相反的先修', `${R.order.against_text_order} / ${R.order.prerequisites}`]])),
    i && h('div.pan', h('h2', '书末索引检验'), h('p.mut.sm', '索引由教材作者编写，生成过程从未读取，因此可以检验是否漏掉了作者认为重要的术语。'), T(['索引术语', '数量', '占比'], [['有同名节点', i.by_name, pct(i.by_name / i.terms)], ['有节点，名称写法不同', i.same, pct(i.same / i.terms)], ['在某节点的定义或要点中讲到', i.covered, pct(i.covered / i.terms)], ['没有', i.absent, pct(i.absent / i.terms)]]), h('details', h('summary', '没有收录的术语'), h('p', i.rows.filter(r => r.verdict === 'absent').map(r => `${r.term}（第 ${r.pages.join('、')} 页）`).join('；')))),
    p && h('div.pan', h('h2', '模型评审'), T(['项目', '结果'], [[`定义完全有原文支持（抽样 ${p.nodes.sample}）`, pct(p.nodes.full)], ['定义部分有支持', pct(p.nodes.partial)], ['定义无支持', pct(p.nodes.none)], ['粒度合适', pct((p.nodes.grain.ok || 0) / p.nodes.sample)], [`关系成立（抽样 ${p.edges.sample}）`, pct(p.edges.valid)], ['关系成立且对教学有用', pct(p.edges.useful)], ['评审识破故意弄错的定义', pct(p.nodes.controls_caught)], ['评审识破故意弄错的关系', pct(p.edges.controls_caught)]])),
    R.ablation_audit && h('div.pan', h('h2', '查漏环节的作用'), T(['阶段', '节点数', '索引同名命中'], [['抽取后', R.ablation_audit.extract], ['查漏后', R.ablation_audit.audit], ['消歧合并后', R.ablation_audit.final]].map(([a, x]) => [a, x.nodes, x.index_by_name])))));
}

// ---------- 框架 ----------
let L = [], sel; const V = { n: ['图谱', browse], review: ['审核', review], build: ['构建', build], quality: ['质量', quality] };
async function spaces() { L = await get('list'); }
async function route() {
  clearInterval(timer); const [, w, v = 'n', x] = location.hash.split('/').map(decodeURIComponent); if (w === '+') { ws = ''; frame('+'); return create($('#m')); }
  ws = L.find(l => l.id === w)?.id || L.find(l => l.ready)?.id || L[0]?.id || ''; if (!ws) { frame('+'); return create($('#m')); }
  const item = L.find(l => l.id === ws), k = !item.ready && v !== 'build' ? 'build' : V[v] ? v : 'n'; frame(k); if (!(k === 'n' && $('#m').querySelector('.br'))) put($('#m'), h('p.empty', { style: 'padding:24px' }, '正在载入…')); await V[k][1]($('#m'), x || '');
}
function frame(k) {
  const D = document.documentElement; if (!$('#m')) root.append(h('header'), h('div', { id: 'm' }));
  sel = h('select', { 'aria-label': '选择图谱', onchange: e => location.hash = e.target.value === '+' ? '#/+' : `#/${encodeURIComponent(e.target.value)}/n` }, L.map(l => h('option', { value: l.id, selected: l.id === ws }, `${l.title}${l.ready ? '' : '（未完成）'}`)), h('option', { value: '+', selected: k === '+' }, '＋ 用新的 PDF 建图'));
  put($('header'), h('b', '图谱工坊'), h('nav', ws && Object.entries(V).map(([i, [t]]) => h('a' + (i === k ? '.on' : ''), { href: `#/${encodeURIComponent(ws)}/${i}` }, t))), h('div.end', location.pathname.startsWith('/kg') && [h('a', { href: '/kg/compare.html' }, '与星光图谱比较'), h('a', { href: '/' }, '学习台')], sel, btn(D.dataset.t === 'dark' ? '浅色' : '深色', () => { D.dataset.t = localStorage.theme = D.dataset.t === 'dark' ? 'light' : 'dark'; frame(k); })));
}
document.documentElement.dataset.t = localStorage.theme || 'light'; addEventListener('hashchange', route);
await spaces(); await route();
