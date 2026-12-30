// 课程地图验收。需要 Playwright 与正在运行的课脉：
//   node tests/browser/accept.js func|labels|perf [地址] [输出目录]
// func 检查功能，labels 检查文字重叠与遮挡，perf 测性能（请单独运行，避免互相抢占处理器）。
// 设 ROUTE=1 时，labels 与 perf 在已载入学习路线的地图上测。学习记录由脚本模拟，不写入本机的 var/guide.db。
const fs = require('fs'), path = require('path'), { chromium } = require('playwright');
const [part = 'func', base = 'http://127.0.0.1:8765/guide/', out = 'var/m1'] = process.argv.slice(2);
const geo = JSON.parse(fs.readFileSync(path.join(__dirname, '../../data/guide/geo.json'), 'utf8')), ID = Object.keys(geo.pt), by = n => ID.find(i => geo.pt[i].name === n);
const SIZE = [[1920, 1080], [1366, 768]], R = { part, at: new Date().toISOString(), checks: [], data: {} };
const ok = (id, name, pass, info) => { R.checks.push({ id, name, pass: !!pass, info }); console.log(pass ? '通过' : '未过', id, name, info === undefined ? '' : JSON.stringify(info)); };
let seed = 20261230; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648, q = (T, p) => [...T].sort((a, b) => a - b)[Math.min(T.length - 1, Math.floor(T.length * p))];
const rest = async p => { await p.waitForTimeout(60); await p.waitForFunction(() => !kemaiMap.moving); await p.waitForTimeout(280); };
const pos = (p, id) => p.evaluate(id => { const m = kemaiMap, n = m.N.get(id), r = m.box.getBoundingClientRect(); return [m.sx(n.x) + r.left, m.sy(n.y) + r.top]; }, id);
const wheel = async (p, x, y, dy, n, gap = 45) => { await p.mouse.move(x, y); for (let i = 0; i < n; i++) { await p.mouse.wheel(0, dy); await p.waitForTimeout(gap); } };
const wheelTo = async (p, id, lv) => { const [x, y] = await pos(p, id); await p.mouse.move(x, y); for (let i = 0; i < 40 && !(await p.evaluate(l => kemaiMap.level >= l && kemaiMap.v.k > (l === 3 ? 7 : 3), lv)); i++) { await p.mouse.wheel(0, -100); await p.waitForTimeout(45); } await rest(p); return [x, y]; };
const ROUTE = !!process.env.ROUTE, mock = async p => { const g = JSON.parse(fs.readFileSync(path.join(__dirname, '../../data/guide/current.json'), 'utf8')), s = { session_id: 't', no: 1, route: `${g.route}@${g.version}`, started_at: 1, events: [{ kind: 'route', task_id: null, at: 1, data: {} }, { kind: 'start', task_id: 'nearly-sorted', at: 2, data: {} }] }; await p.route('**/api/sessions', r => r.fulfill({ json: ROUTE ? [s] : [] })); };
const open = async (b, [w, h], hash = '#/map') => { const p = await b.newPage({ viewport: { width: w, height: h } }); await mock(p); p.errors = []; p.on('pageerror', e => p.errors.push(e.message)); p.on('console', m => m.type() === 'error' && p.errors.push(m.text())); await p.goto(base + hash); await p.waitForFunction(() => window.kemaiMap); await rest(p); return p; };
const names = p => p.evaluate(() => { const c = s => document.querySelectorAll(s + '.on').length; return { level: kemaiMap.level, k: +kemaiMap.v.k.toFixed(2), 章: c('.chap'), 主题: c('.lb.topic'), 路标: c('.sign'), 知识点: c('.pt'), 关系: +getComputedStyle(document.querySelector('.rel')).opacity ? kemaiMap.links.length : 0, 桥: +getComputedStyle(document.querySelector('.bridges path')).strokeOpacity }; });

async function func(b) {
  const p = await open(b, SIZE[0]), shot = n => p.screenshot({ path: `${out}/${n}.png` }), S = by('直接插入排序'), G = by('广度优先搜索') || ID.find(i => geo.pt[i].ch === 7 && geo.pt[i].lv === 'core');
  // MAP-02
  const a = await names(p); await shot('1_全景');
  await p.evaluate(() => { window.KS = []; const m = kemaiMap, t = m.tick.bind(m); m.tick = () => { t(); KS.push([m.v.k, m.level]); }; });
  const [x, y] = (await pos(p, S)).map(Math.round); /* 滚轮事件的坐标是整数，按整数像素下的课程位置检查 */ const under = () => p.evaluate(([x, y]) => { const r = kemaiMap.box.getBoundingClientRect(); return [kemaiMap.gx(x - r.left), kemaiMap.gy(y - r.top)]; }, [x, y]), u0 = await under(); await wheel(p, x, y, -100, 4); await rest(p); const c = await names(p); await shot('2_局部');
  await wheel(p, x, y, -100, 5); await rest(p); const d = await names(p), u1 = await under(), drift = Math.hypot(u1[0] - u0[0], u1[1] - u0[1]) * d.k; await shot('3_近景');
  const KS = await p.evaluate(() => KS), jump = Math.max(...KS.slice(1).map((v, i) => Math.abs(Math.log(v[0] / KS[i][0]))));
  ok('MAP-02', '全景只有章名和桥', a.level === 1 && a.章 === 12 && !a.主题 && !a.知识点 && a.桥 === 1, a);
  ok('MAP-02', '局部出现主题名，隐藏知识点名', c.level === 2 && c.主题 > 0 && !c.章 && !c.知识点, c);
  ok('MAP-02', '近景出现知识点名，隐藏主题名', d.level === 3 && d.知识点 > 5 && !d.主题 && !d.章, d);
  ok('MAP-02', '滚轮放大连续：中间比例多，单帧变化小', KS.length > 40 && jump < .13, { 画面数: KS.length, 单帧最大倍率: +Math.exp(jump).toFixed(3) });
  ok('MAP-02', '从全景放大到近景，光标下的课程位置不动（像素偏差）', drift < .5, +drift.toFixed(4));
  await wheel(p, x, y, 100, 14); await rest(p); const e = await names(p); await wheelTo(p, G, 3); const f = await names(p);
  ok('MAP-02', '返回全景后再进入另一章', e.level === 1 && f.level === 3 && await p.evaluate(() => kemaiMap.focus) === 7, { 返回: e.k, 再进入: f.k, 章: 7 }); await shot('4_另一章近景');
  // 阈值处不来回闪动
  const flips = await p.evaluate(() => { const m = kemaiMap; m.stop(); let n = 0, l; for (let i = 0; i < 60; i++) { m.v = { ...m.v, k: 5.5 + (i % 2 ? .2 : -.2) }; m.tick(); if (l && l !== m.level) n++; l = m.level; } return n; }); ok('4.2', '在级别边界小幅抖动时不闪动', flips <= 1, { 切换次数: flips });
  // MAP-03：从画面元素反算课程坐标
  const back = () => p.evaluate(() => { const M = document.querySelector('.base').getCTM().inverse(), O = {}; for (const e of document.querySelectorAll('.dots .dot')) for (const m of e.getAttribute('d').matchAll(/M([\d.]+),([\d.]+)h/g)) O[m[1] + ',' + m[2]] = 1; const n = kemaiMap; const P = {}; for (const i of n.N.keys()) { const q = n.N.get(i), s = new DOMPoint(n.sx(q.x), n.sy(q.y)).matrixTransform(M); P[i] = [q.x, q.y, s.x, s.y, !!O[q.x + ',' + q.y]]; } return P; });
  const T = [...ID].sort(() => rnd() - .5).slice(0, 20); let worst = 0, drawn = true; const cmp = async () => { const P = await back(); for (const i of T) { const g = geo.pt[i], v = P[i]; drawn = drawn && v[4] && v[0] === g.x && v[1] === g.y; worst = Math.max(worst, Math.hypot(v[2] - g.x, v[3] - g.y)); } };
  await cmp(); await p.click('#home'); await rest(p); await cmp(); await p.evaluate(() => kemaiMap.goChapter(6)); await rest(p); await cmp(); const u = p.url(), v0 = await p.evaluate(() => kemaiMap.v); await p.reload(); await p.waitForFunction(() => window.kemaiMap); await rest(p); await cmp(); const v1 = await p.evaluate(() => kemaiMap.v);
  ok('MAP-03', '缩放、切换、刷新后抽查 20 点，绘制坐标与冻结坐标相同', drawn && worst < 1e-3, { 数据偏差: 0, 屏幕反算最大误差: +worst.toExponential(1) });
  ok('MAP-03', '刷新后回到同一位置', Math.abs(v0.x - v1.x) < .1 && Math.abs(v0.k - v1.k) < .01, u.split('#')[1]);
  // MAP-04
  await p.evaluate(i => kemaiMap.on.jump(i), S); await rest(p); await shot('5_知识点卡片');
  const crumb = await p.$$eval('#crumb button', B => B.map(b => b.textContent));
  const mini = await p.evaluate(() => { const m = kemaiMap, f = document.querySelector('#mini .fr'), [l, t, r, b] = m.open(), g = n => +f.getAttribute(n); return Math.max(Math.abs(g('x') - m.gx(l)), Math.abs(g('y') - m.gy(t)), Math.abs(g('width') - (r - l) / m.v.k), Math.abs(g('height') - (b - t) / m.v.k)); });
  ok('MAP-04', '小地图取景框与主图一致（课程坐标偏差）', mini < .02, +mini.toFixed(4));
  await p.click('#crumb button:nth-of-type(3)'); await rest(p); const l3 = await names(p); await p.click('#crumb button:nth-of-type(2)'); await rest(p); const l2 = await names(p); await p.evaluate(i => kemaiMap.goNode(i), S); await rest(p); await p.click('#crumb button:nth-of-type(1)'); await rest(p); const l1 = await names(p);
  ok('MAP-04', '路径栏逐级可点，“数据结构”回到全景', crumb.length === 3 && crumb[0] === '数据结构' && l3.level === 3 && l2.level === 2 && l1.level === 1, crumb);
  await p.evaluate(i => kemaiMap.goNode(i), S); await rest(p); await p.click('#home'); await rest(p); ok('MAP-04', '回全景按钮', (await names(p)).level === 1 && await p.evaluate(i => kemaiMap.sel === i, S), '所选知识点保留');
  // MAP-08 与卡片
  await p.evaluate(i => kemaiMap.on.jump(i), S); await rest(p); const card = await p.innerText('#card');
  ok('MAP-08', '未载入路线时卡片没有路线信息', !/路线|第 ?\d ?段|任务/.test(card) && /先会/.test(card) && /P265/.test(card)); const orange = await p.evaluate(() => [...document.querySelectorAll('#stage *')].filter(e => /rgb\((22[0-9]|23[0-9]|24[0-9]), (8|9|10|11)\d?, /.test(getComputedStyle(e).fill + getComputedStyle(e).backgroundColor)).length); ok('UI-01', '本模块界面不出现橙色', orange === 0, orange);
  await p.click('[data-edge=r1887] .ex'); const src = await p.innerText('[data-edge=r1887] dl'); ok('MAP-12', '关系来源取自图谱（r1887）', /r1887/.test(src) && /由“先修”改为“属于”/.test(src) && /模型推断/.test(src) && /尚未核对/.test(src)); await shot('6_关系来源');
  const rel = await p.evaluate(i => { const m = kemaiMap, on = m.links.map(l => l.e.id).sort(), all = m.near.get(i).map(e => e.id).sort(); return [on, all]; }, S); ok('4.5', '近景画出当前知识点的全部关系', rel[0].join() === rel[1].join(), rel[0].length + ' 条');
  const bold = await p.evaluate(async () => { const m = kemaiMap, bad = []; for (const id of m.N.keys()) { m.on.node(id); const more = [...document.querySelectorAll('#card .more')]; more.forEach(b => b.click()); const a = new Set([...document.querySelectorAll('#card [data-edge]')].map(e => e.dataset.edge)), b = m.near.get(id); if (a.size !== b.length || b.some(e => !a.has(e.id)) || /undefined|null|NaN/.test(document.querySelector('#card').innerText)) bad.push(id); } return bad; }); ok('4.5', '711 张卡片逐一打开，关系齐全且无异常文字', !bold.length, { 有误: bold.length });
  // MAP-07
  await p.evaluate(() => kemaiMap.on.blank()); await p.click('#home').catch(() => {}); await rest(p); await p.click('[data-key=c2]'); await rest(p); const link = await p.innerText('.row.link[data-to="5"]'); ok('MAP-07', '线性表的卡片列出数组和广义表 15 条', /数组和广义表/.test(link) && /15 条/.test(link) && /不相邻/.test(link), link.replace(/\s+/g, ' ')); await shot('7_章卡片');
  await p.click('.row.link[data-to="5"]'); ok('MAP-07', '可展开这 15 条关系', await p.$$eval('.pairs li', L => L.length - 1) === 15);
  // 其他操作
  await p.keyboard.press('Escape'); await rest(p); ok('操作', 'Esc 关闭卡片', await p.$eval('#card', e => e.hidden));
  await p.fill('#q', '希尔排序'); await p.waitForTimeout(60); await p.keyboard.press('Enter'); await rest(p); ok('MAP-09', '输入“希尔排序”可定位（可选项）', await p.evaluate(i => kemaiMap.sel === i, by('希尔排序')));
  await p.goBack(); await rest(p); ok('操作', '浏览器后退回到上一处', await p.evaluate(() => kemaiMap.sel) === null);
  await p.evaluate(() => kemaiMap.on.blank()); await p.evaluate(() => kemaiMap.goChapter(10)); await rest(p); const h = await p.evaluate(() => { const m = kemaiMap, r = m.box.getBoundingClientRect(), n = m.D.nodes.find(n => n.ch === 10 && m.pick(m.sx(n.x), m.sy(n.y)) === n && document.elementFromPoint(m.sx(n.x), m.sy(n.y) + r.top)?.closest('#map') && !document.elementFromPoint(m.sx(n.x), m.sy(n.y) + r.top).closest('.lb')); return [n.name, m.sx(n.x), m.sy(n.y) + r.top]; }); await p.mouse.move(h[1], h[2]); await p.waitForTimeout(200); ok('4.2', '被隐藏的名称悬停可见', await p.innerText('#tip') === h[0], h[0]);
  const v2 = await p.evaluate(() => kemaiMap.v); await p.mouse.move(700, 600); await p.mouse.down(); await p.mouse.move(850, 660, { steps: 6 }); await p.waitForTimeout(90); await p.mouse.up(); await rest(p); const v3 = await p.evaluate(() => kemaiMap.v), mv = [(v2.x - v3.x) * v2.k, (v2.y - v3.y) * v2.k]; ok('操作', '拖动时地图跟手', Math.abs(mv[0] - 150) < 6 && Math.abs(mv[1] - 60) < 6, mv.map(Math.round));
  const v4 = v3; await p.mouse.move(700, 600); await p.mouse.down(); for (let i = 1; i < 9; i++) await p.mouse.move(700 + i * 25, 600); await p.mouse.up(); await rest(p); const gl = await p.evaluate(() => kemaiMap.v); ok('操作', '松手后有惯性滑行', (v4.x - gl.x) * v4.k > 215, Math.round((v4.x - gl.x) * v4.k) + ' 像素，拖动 200');
  await p.focus('#map svg'); await p.keyboard.press('0'); await rest(p); await p.keyboard.press('+'); await rest(p); ok('操作', '键盘可缩放', await p.evaluate(() => !kemaiMap.isHome()));
  // MAP-11
  const deep = []; for (let ch = 1; ch <= 12; ch++) { await p.evaluate(() => kemaiMap.goHome()); await rest(p); const L = ID.filter(i => geo.pt[i].ch === ch && geo.pt[i].lv === 'core'), id = L[Math.floor(rnd() * L.length)]; await wheelTo(p, id, 3); const r = await p.evaluate(i => ({ f: kemaiMap.focus, k: kemaiMap.v.k, on: kemaiMap.live.has('p' + i) }), id), [X, Y] = await pos(p, id); await p.mouse.click(X, Y); await rest(p); const t = await p.$eval('#card h2', e => e.textContent).catch(() => ''), g = await p.evaluate(() => [kemaiMap.focus, document.querySelector('#crumb').textContent.split('›')[1]]), same = g[0] === ch && g[1] === await p.evaluate(c => kemaiMap.C.get(c).title, ch); deep.push({ 章: ch, 知识点: geo.pt[id].name, 比例: +r.k.toFixed(1), 名称可见: r.on, 卡片: t === geo.pt[id].name, 打开卡片后路径栏仍为本章: same, 过: same && r.f === ch && r.k > 5.5 && t === geo.pt[id].name && r.on }); await p.keyboard.press('Escape'); await rest(p); }
  ok('MAP-11', '12 章都能用滚轮连续放大到知识点并打开', deep.every(d => d.过), deep);
  ok('通用', '浏览器无报错', !p.errors.length, p.errors.slice(0, 3));
  // MAP-12：数据有误时拒绝载入
  const z = await b.newPage(); await z.route('**/api/map', r => r.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ error: '课程数据没有通过检查，未载入', problems: ['坐标中缺少知识点：k5eb5a4816d'] }) })); await z.goto(base); await z.waitForSelector('#fail:not([hidden])'); ok('MAP-12', '数据有误时说明问题，不显示地图', /缺少知识点/.test(await z.innerText('#fail')) && !await z.$('#map svg'));
}

async function labels(b) {
  // 用实际渲染的文字与牌子外框两两比较；文字框按字号取高，不计行距
  const look = () => { const B = []; for (const e of document.querySelectorAll('.lb.on, .flag')) { if (!e.getBoundingClientRect().width) continue; const R = [...e.querySelectorAll('.pill, .rim')].map(x => x.getBoundingClientRect()); for (const t of e.querySelectorAll('text')) { const r = t.getBoundingClientRect(), f = +t.getAttribute('font-size'), c = (r.top + r.bottom) / 2; R.push({ left: r.left + 2, right: r.right - 2, top: c - f * .52, bottom: c + f * .52 }); } B.push([e.dataset.key, R]); } const H = (a, b) => a.left < b.right - .5 && a.right > b.left + .5 && a.top < b.bottom - .5 && a.bottom > b.top + .5, bad = []; for (let i = 0; i < B.length; i++) for (let j = i + 1; j < B.length; j++) if (B[i][1].some(a => B[j][1].some(c => H(a, c)))) bad.push([B[i][0], B[j][0]]); const W = [...document.querySelectorAll('[data-occlude]:not(.off):not([hidden])')].map(e => [e.id, e.getBoundingClientRect()]), hid = []; for (const [k, R] of B) if (k[0] !== 'f') /* 旗标与圆点一样位置固定，拖动时可以被面板盖住 */ for (const [n, w] of W) if (R.some(a => H(a, w))) hid.push([k, n]); return { n: B.length, bad, hid }; };
  await Promise.all(SIZE.map(async s => {
    const p = await open(b, s), T = { 1: [0, 0, 0, 0], 2: [0, 0, 0, 0], 3: [0, 0, 0, 0] }, ex = [];
    const run = async lv => { await rest(p); const r = await p.evaluate(look); T[lv][0]++; T[lv][1] += r.n; T[lv][2] += r.bad.length; T[lv][3] += r.hid.length; if (r.bad.length || r.hid.length) ex.push([lv, p.url().split('#')[1], r.bad.slice(0, 3), r.hid.slice(0, 3)]); };
    for (let i = 0; i < 10; i++) { await p.evaluate(([x, y, k]) => { const m = kemaiMap, w = m.whole(); m.stop(); m.interest = null; m.set({ x: w.x + x, y: w.y + y, k: Math.min(1.75, m.min * k) }); }, [(rnd() - .5) * 200, (rnd() - .5) * 120, 1 + rnd() * .5]); await run(1); }
    for (const lv of [2, 3]) for (let i = 0; i < 10; i++) { const id = ID[Math.floor(rnd() * 711)], g = geo.pt[id], k = lv === 2 ? 2.4 + rnd() * 2.8 : 6 + rnd() * 4; await p.evaluate(([x, y, k]) => { const m = kemaiMap; m.stop(); m.interest = [x, y]; m.set(m.at(x, y, k)); }, [g.x, g.y, k]); await run(lv); }
    for (let i = 0; i < 10; i++) { const id = ID[Math.floor(rnd() * 711)]; await p.evaluate(i => kemaiMap.on.jump(i), id); await run(3); }
    ok('MAP-10', `标签互不重叠、不被面板遮住 ${s.join('×')}`, !ex.length, Object.fromEntries(Object.entries(T).map(([l, t]) => ['级别' + l, { 位置: t[0], 标签: t[1], 重叠: t[2], 遮挡: t[3] }]))); if (ex.length) console.log(JSON.stringify(ex.slice(0, 6)));
    const f = await p.evaluate(() => { const S = {}; const add = (n, v) => S[n] = Math.min(S[n] ?? 99, v); kemaiMap.on.jump(kemaiMap.sel); for (const t of document.querySelectorAll('.lb text')) add(t.closest('.sel') ? '当前知识点名' : '地图文字', +t.getAttribute('font-size')); for (const e of document.querySelectorAll('#stage *, header *')) if ([...e.childNodes].some(c => c.nodeType === 3 && c.data.trim()) && !e.closest('svg')) add(e.matches('.def,.nm') ? '卡片正文' : '其他文字', parseFloat(getComputedStyle(e).fontSize)); return S; }); if (s[0] === 1920) ok('UI-03', '1080p 下正文与当前名称不小于 20px，其他不小于 16px', f.当前知识点名 >= 20 && f.卡片正文 >= 20 && f.地图文字 >= 16 && f.其他文字 >= 16, f); else R.data['字号 1366×768'] = f;
  }));
}

async function perf(b) {
  R.data.浏览器 = 'Chromium ' + b.version(); R.data.处理器核数 = require('os').cpus().length; R.data.显卡 = '无，软件绘制';
  for (const s of SIZE) {
    const L = []; for (let i = 0; i < 5; i++) { const c = await b.newContext({ viewport: { width: s[0], height: s[1] } }), p = await c.newPage(); await mock(p); await p.goto(base + '#/map'); await p.waitForFunction(() => performance.getEntriesByName('map-ready').length); L.push(await p.evaluate(() => performance.getEntriesByName('map-ready')[0].startTime)); await c.close(); }
    ok('MAP-10', `首次显示不超过 3 秒 ${s.join('×')}`, q(L, .5) <= 3000, { 中位毫秒: Math.round(q(L, .5)), 各次: L.map(Math.round) });
    const p = await open(b, s), watch = () => p.evaluate(() => { window.FT = []; let l; const f = t => { if (l) FT.push(t - l); l = t; window.FR = requestAnimationFrame(f); }; FR = requestAnimationFrame(f); }), stop = () => p.evaluate(() => { cancelAnimationFrame(FR); return FT; });
    for (const [n, sel] of [['', null], ['，已选中知识点并打开卡片', by('直接插入排序')]]) {
      if (sel) { await p.evaluate(i => kemaiMap.on.jump(i), sel); await rest(p); await p.click('#home'); await rest(p); }
      const [x, y] = await pos(p, by('直接插入排序')); await p.mouse.move(x, y); await watch(); let lo = 9, hi = 0; for (let r = 0; r < 5; r++) { for (const d of [-100, 100]) { for (let i = 0; i < 11; i++) { await p.mouse.wheel(0, d); await p.waitForTimeout(50); } await p.waitForTimeout(200); const k = await p.evaluate(() => kemaiMap.v.k); lo = Math.min(lo, k); hi = Math.max(hi, k); } }
      const F = await stop(); ok('MAP-10', `连续缩放，95% 的帧间隔不超过 33 毫秒 ${s.join('×')}${n}`, q(F, .95) <= 33.5 && hi > 5.5 && lo < 2, { 往返: 5, 比例: [+lo.toFixed(2), +hi.toFixed(2)], 帧数: F.length, 中位: +q(F, .5).toFixed(1), 九五分位: +q(F, .95).toFixed(1), 最长: +Math.max(...F).toFixed(1), 超过33毫秒: (F.filter(t => t > 33.5).length / F.length * 100).toFixed(1) + '%' });
    }
    await p.keyboard.press('Escape'); await rest(p); const t = [], off = [];
    for (let i = 0; i < 20; i++) { const id = ID[Math.floor(rnd() * 711)]; const r = await p.evaluate(id => new Promise(done => { const m = kemaiMap, t0 = performance.now(); m.on.jump(id); const f = () => { if (m.anim || m.zt) return requestAnimationFrame(f); const n = m.N.get(id), [l, t, r, b] = m.open(); done([performance.now() - t0, Math.abs(m.sx(n.x) - (l + r) / 2) / (r - l), Math.abs(m.sy(n.y) - (t + b) / 2) / (b - t)]); }; requestAnimationFrame(f); }), id); t.push(r[0]); off.push(Math.max(r[1], r[2])); await p.waitForTimeout(60); }
    ok('MAP-10', `定位不超过 0.6 秒，落在中央三分之一 ${s.join('×')}`, Math.max(...t) <= 600 && Math.max(...off) <= 1 / 6, { 次数: 20, 最长毫秒: Math.round(Math.max(...t)), 最大偏离: (Math.max(...off) * 100).toFixed(1) + '%' }); await p.close();
  }
}

(async () => { fs.mkdirSync(out, { recursive: true }); const b = await chromium.launch(); try { await { func, labels, perf }[part](b); } finally { await b.close(); fs.writeFileSync(`${out}/${part}${ROUTE ? '_route' : ''}.json`, JSON.stringify(R, null, 1)); } const n = R.checks.filter(c => !c.pass).length; console.log(`${R.checks.length} 项，未通过 ${n} 项`); process.exit(n ? 1 : 0); })();
