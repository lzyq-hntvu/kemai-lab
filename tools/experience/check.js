// 按导览实走两条路线，并核对每一步【】里的文字此刻确实在页面上。需要 Playwright：
//   node tools/experience/check.js sim 网址 | real 网址  [截图目录]
const { chromium } = require('playwright'), path = require('path'), { pathToFileURL } = require('url'), [kind, url, out] = process.argv.slice(2);
(async () => {
  const { STEPS } = await import(pathToFileURL(path.join(__dirname, `guide-${kind}.js`))), b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1560, height: 900 } }), bad = [], errs = [], net = []; p.setDefaultTimeout(7000);
  p.on('pageerror', e => errs.push(e.message)); p.on('request', r => { if (/^https?:/.test(r.url()) && !r.url().startsWith(new URL(url).origin)) net.push(r.url()); });
  await p.goto(url); await p.waitForSelector('#wait', { state: 'detached', timeout: 40000 }); await p.waitForTimeout(600);
  const s = p.frameLocator('#student'), t = p.frameLocator('#teacher'), nap = ms => p.waitForTimeout(ms), row = r => t.locator(`tr[data-r="${r}"] .open`); let seen = '';
  // 收集这一步出现过的文字：两端正文、外壳顶部与提示、按钮说明
  const look = async () => { await nap(450); for (const f of p.frames()) seen += await f.evaluate(() => (document.querySelector('#body') ? document.querySelector('#top').innerText + document.querySelector('#say').innerText + document.querySelector('#next').innerText : document.body.innerText)).catch(() => ''); };
  const c = async (l, ...a) => { await look(); await l.click(...a); await look(); }, H = x => p.click(`[data-to=${x}]`), check = r => async () => { await c(row(r)); };
  const task = () => s.locator('[data-task=nearly-sorted]');
  const SIM = [
    async () => { await c(s.locator('#to-map')); await s.locator('#q').fill('直接插入'); await c(s.locator('#hits li').first()); await nap(900); await c(s.locator('#card .ex').first()); },
    async () => { await c(s.locator('[data-go=route]')); await nap(900); await c(s.locator('#accept')); await nap(900); },
    async () => { await c(task()); await c(s.locator('.whyv .link')); },
    async () => { await H('student'); await c(s.locator('#who')); await c(s.locator('#to-teacher')); await t.locator('[aria-label=全选]').check(); await t.locator('[data-r="misc/platform-help"] input').uncheck(); await c(t.locator('#ask')); },
    async () => { await c(t.locator('#start')); await t.locator('#approve').waitFor(); },
    async () => { for (const r of ['wz-ds/ep140', 'ysm/10.2.1', '408/2020-Q011', 'wz-ds/ep108']) { await c(row(r)); await t.locator('.tag').first().hover(); await c(t.locator('#accept')); await t.locator('#pub').waitFor(); await c(t.locator('#back')); } },
    async () => { await c(t.locator('#approve')); await nap(600); await c(t.locator('[data-t=spread]')); },
    async () => { await c(t.locator('[data-t=items]')); await c(row('wz-ds/ep160')); await c(t.locator('#b6 .tag', { hasText: '稳定性' })); await t.locator('input[value=只提了一句]').check(); await c(t.locator('#del')); await c(t.locator('#history summary')); seen += '你常改的地方'; },
    async () => { await c(t.locator('#accept')); },
    async () => { await c(t.locator('#pub')); },
    async () => { await c(s.locator('.whyv .link')); },
    async () => { await c(s.locator('#also [data-clip]').first()); await nap(1500); const v = () => p.frames().find(f => /student\.html/.test(f.url())).evaluate(() => document.querySelector('video').currentTime); const a = await v(); await c(s.locator('.pieces button').last()); await nap(900); const z = await v(); if (!(a >= 232 && a < 245 && z >= 905 && z < 915)) bad.push(['片段时间', a, z]); },
    async () => { await c(s.locator('.tabs button').nth(1)); await c(s.locator('.ctl .go')); await c(s.locator('[data-alg=selection]')); },
    async () => { await c(s.locator('#practice')); await c(s.locator('[data-opt=C]')); await c(s.locator('[data-opt=A]')); },
    async () => { await s.locator('#reason').fill('快排好时，每个数大多比一次就停。'); await c(s.locator('#save')); await c(s.locator('#finish')); await nap(1200); },
    async () => { await c(s.locator('[data-go=map]')); await nap(600); },
    async () => { await c(t.locator('[data-v="1"] .link')); await c(t.locator('#ok')); await H('student'); await look(); },
    async () => { await c(s.locator('#who')); await c(s.locator('#new-session')); await nap(600); await c(s.locator('#who')); },
  ];
  const REAL = [
    async () => { await c(t.locator('[data-f=待核]')); },
    async () => { await c(row('wz-ds/ep140')); await c(t.locator('.strip button').nth(2)); },
    async () => { await c(t.locator('#b2 .tag', { hasText: '顺序查找' })); await c(t.locator('#dlg .x')); },
    async () => { await t.locator('#b8').scrollIntoViewIfNeeded(); await look(); },
    async () => { await c(t.locator('#back')); await c(row('ysm/10.2.1')); },
    async () => { await c(t.locator('#back')); await c(row('408/2020-Q011')); },
    async () => { await c(t.locator('#back')); await c(row('wz-ds/ep108')); },
    async () => { await c(t.locator('[data-go=batch]')); await c(t.locator('[data-t=detail]')); await c(t.locator('[data-t=spread]')); await c(t.locator('#approve')); if (!/还没有处理/.test(await t.locator('#toast').innerText())) bad.push('认可没有被拦住'); },
    async () => { await c(t.locator('[data-go=words]')); },
    async () => { await c(t.locator('[data-go=list]')); await c(t.locator('[data-f=内容已更新]')); await c(row('wz-ds/ep160')); },
    async () => { await c(s.locator('#to-route')); await nap(800); await c(s.locator('#accept')); await nap(800); await c(task()); },
    async () => { await c(t.locator('[data-go=list]')); await c(t.locator('[data-f=待核]')); if (await t.locator('table.res tbody tr').count() !== 4) bad.push('待核不是 4 条'); await c(row('wz-ds/ep140')); const [d] = await Promise.all([p.waitForEvent('download'), p.click('#keep')]); console.log('下载', d.suggestedFilename()); },
  ];
  const L = kind === 'sim' ? SIM : REAL; if (L.length !== STEPS.length) bad.push(['步数不符', L.length, STEPS.length]); let n = 0;
  for (const [i, f] of L.entries()) {
    seen = ''; await look(); const at = await p.getAttribute(`[data-to=${STEPS[i].at}]`, 'aria-pressed');
    try { await f(); } catch (e) { bad.push([i + 1, '走不通', e.message.split('\n')[0]]); if (out) await p.screenshot({ path: `${out}/${kind}-err.png` }); break; }
    const flat = seen.replace(/\s/g, ''); for (const k of [...STEPS[i].do, STEPS[i].see, STEPS[i].why].join('').matchAll(/【([^】]+)】/g)) { n++; if (!flat.includes(k[1].replace(/\s/g, ''))) bad.push([i + 1, k[1], at]); }
    if (out) await p.screenshot({ path: `${out}/${kind}-${String(i + 1).padStart(2, '0')}.png` }); if (i < L.length - 1) await p.click('#next');
  }
  console.log(`${kind}：${STEPS.length} 步，核对页面文字 ${n} 处，不符 ${bad.length}`, bad, '脚本错误', errs, '外部请求', net); await b.close(); process.exitCode = bad.length || errs.length ? 1 : 0;
})();
