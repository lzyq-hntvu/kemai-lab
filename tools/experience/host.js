// 体验外壳：在浏览器里运行课脉的真实后端，切换学生端与教师端，并在旁边放操作导览。
import { ROUTE, STEPS } from './guide.js';
const $ = s => document.querySelector(s), h = (t, a = {}, ...c) => { const e = document.createElement(t); for (const [k, v] of Object.entries(a)) k.startsWith('on') ? e.addEventListener(k.slice(2), v) : v != null && e.setAttribute(k, v); e.append(...c.flat().filter(x => x != null)); return e; };
const F = { student: $('#student'), teacher: $('#teacher') }; let P, ask, at = 'student', step = 0, rev = 0, seed;

// ---------------------------------------------------------------- 记录：只存在这个浏览器里
const idb = (mode, f) => new Promise((ok, no) => { const o = indexedDB.open('kemai-' + ROUTE.id, 1); o.onupgradeneeded = () => o.result.createObjectStore('s'); o.onerror = () => no(o.error); o.onsuccess = () => { const t = o.result.transaction('s', mode), r = f(t.objectStore('s')); t.oncomplete = () => { ok(r.result); o.result.close(); }; t.onerror = () => no(t.error); }; });
const get = k => idb('readonly', s => s.get(k)).catch(() => null), put = (k, v) => idb('readwrite', s => s.put(v, k)).catch(() => null);
const DB = '/app/var/guide.db', drop = () => { try { P.FS.unlink(DB); } catch { /* 还没有记录 */ } };
/** 另一个标签页改过时，先读入它的记录，这样分开打开两端也能同步。 */
async function pull() { const r = await get('rev'); if (r && r !== rev) { const b = await get('db'); if (b) { P.FS.writeFile(DB, b); rev = r; } } }
async function push() { rev = Date.now() + Math.random(); await put('db', P.FS.readFile(DB)); await put('rev', rev); }
let queue = Promise.resolve();
const serve = m => queue = queue.catch(() => {}).then(async () => { await pull(); const x = JSON.parse(ask(m.method || 'GET', m.url, m.body || '')); if (m.method === 'POST') await push(); return x; });

// ---------------------------------------------------------------- 两端
const say = (...c) => { const n = $('#say'); n.replaceChildren(...c, h('button', { class: 'x', 'aria-label': '关闭', onclick: () => { n.hidden = true; } }, '×')); n.hidden = false; };
const send = (k, m) => F[k].contentWindow?.postMessage(m, '*');
function show(k, quiet) { at = k; for (const [n, f] of Object.entries(F)) f.classList.toggle('on', n === k); for (const b of document.querySelectorAll('[data-to]')) b.setAttribute('aria-pressed', String(b.dataset.to === k)); if (!quiet) { try { history.replaceState(null, '', '#' + k); } catch { /* 地址不变也不影响使用 */ } } send(k, { do: 'show' }); }
addEventListener('message', async e => {
  const d = e.data, k = d?.kemai; if (!k || e.source !== F[k]?.contentWindow) return;
  if (d.url) { try { const [status, type, body] = await serve(d); send(k, { id: d.id, status, type, body }); } catch (x) { console.error(x); send(k, { id: d.id, status: 500, type: 'application/json', body: '{"error":"体验环境出错了，请点“重新开始”。"}' }); } }
  else if (d.media) send(k, { id: d.id, url: await media() });
  else if (d.to) show(d.to);
  else if (d.other) say(ROUTE.other);
  else if (d.csv) { const [, , t] = await serve({ url: d.csv }); say(h('b', {}, '这批标签的表格'), h('textarea', { readonly: '', rows: 7, 'aria-label': '表格内容' }, t)); }
  else if (d.link) say('这是站外视频。 ', h('a', { href: d.link, target: '_blank', rel: 'noopener' }, '在新标签页打开'));
});
let clip; const media = () => clip ??= globalThis.KEMAI.file('clip.mp4').then(b => URL.createObjectURL(new Blob([b], { type: 'video/mp4' }))).catch(() => null);
/** 课脉按电脑屏幕设计。窗口较窄时整体缩小，不改变排版。 */
function fit() { const b = $('#stage').getBoundingClientRect(), w = Math.max(1180, b.width), z = b.width / w; for (const f of Object.values(F)) { f.style.width = w + 'px'; f.style.height = b.height / z + 'px'; f.style.transform = `scale(${z})`; } }
new ResizeObserver(fit).observe($('#stage'));

// ---------------------------------------------------------------- 导览
const rich = t => t.split(/(【[^】]+】)/).map(x => x[0] === '【' ? h('kbd', {}, x.slice(1, -1)) : x);
function draw() {
  const s = STEPS[step], G = $('#guide');
  $('#body').replaceChildren(h('p', { class: 'where' }, `${s.part} · ${s.at === 'student' ? '学生端' : '教师端'}`), h('h2', {}, s.title), h('ol', {}, s.do.map(x => h('li', {}, rich(x)))), h('h3', {}, '你会看到'), h('p', {}, rich(s.see)), h('h3', {}, '为什么这样设计'), h('p', {}, rich(s.why)));
  $('#n').textContent = `${step + 1} / ${STEPS.length}`; $('#prev').disabled = !step; $('#next').disabled = step === STEPS.length - 1; G.scrollTop = 0; $('#all').value = step;
}
const move = i => { step = Math.max(0, Math.min(STEPS.length - 1, i)); draw(); const s = STEPS[step]; if (s.at !== at) show(s.at); put('step', step); };
$('#prev').onclick = () => move(step - 1); $('#next').onclick = () => move(step + 1); $('#all').onchange = e => move(+e.target.value);
$('#all').append(...STEPS.map((s, i) => h('option', { value: i }, `${i + 1}. ${s.title}`)));
const side = on => { document.body.classList.toggle('noguide', !on); $('#toggle').setAttribute('aria-pressed', String(on)); };
$('#toggle').onclick = () => side(document.body.classList.contains('noguide'));
for (const b of document.querySelectorAll('[data-to]')) b.onclick = () => show(b.dataset.to);
$('#again').onclick = () => say('清除这个浏览器里的操作记录，回到最初状态？ ', h('button', { id: 'sure', onclick: async () => { drop(); if (seed) P.FS.writeFile(DB, seed); await push(); await put('step', 0); location.reload(); } }, '重新开始'));
if ($('#keep')) $('#keep').onclick = async () => { const a = h('a', { href: URL.createObjectURL(new Blob([P.FS.readFile(DB)])), download: '课脉复核记录.db' }); a.click(); };

// ---------------------------------------------------------------- 启动
async function start() {
  const T = $('#wait b'), K = globalThis.KEMAI; T.textContent = '正在载入运行环境';
  P = await K.python(); T.textContent = '正在载入课程数据';
  const mk = p => { let d = ''; for (const x of p.split('/').slice(1, -1)) { d += '/' + x; try { P.FS.mkdir(d); } catch { /* 已有 */ } } };
  for (const [p, t] of Object.entries(await K.files())) { mk('/app/' + p); P.FS.writeFile('/app/' + p, t && t.b64 ? Uint8Array.from(atob(t.b64), c => c.charCodeAt(0)) : t); }
  mk(DB); for (const [k, v] of Object.entries(ROUTE.env)) P.runPython(`import os\nos.environ[${JSON.stringify(k)}] = ${JSON.stringify(v)}`);
  try { seed = P.FS.readFile(DB); } catch { seed = null; }
  P.runPython(await K.shim()); ask = P.globals.get('ask'); await pull();
  step = Math.min((await get('step')) || 0, STEPS.length - 1); draw(); const want = location.hash.slice(1); show(F[want] ? want : STEPS[step].at, !F[want]);
  await Promise.all(Object.entries(F).map(([k, f]) => new Promise(async r => { f.onload = r; f.src = await K.page(k); }))); $('#wait').remove(); fit();
}
addEventListener('hashchange', () => { const k = location.hash.slice(1); if (F[k] && k !== at) show(k, true); });
if (innerWidth < 760) side(false);
start().catch(e => { console.error(e); $('#wait').replaceChildren(h('b', {}, '没有打开'), h('p', {}, '请用新版 Chrome 或 Edge 打开，然后刷新页面。'), h('small', {}, String(e).slice(0, 200))); });
