// 录制连续缩放操作。实时录屏，不加速、不剪辑；画面中的光标是脚本画上去的，因为自动操作不会移动系统光标。
//   xvfb-run -s "-screen 0 1920x1080x24" node tests/browser/record.js [地址] [输出.mp4]
const { spawn } = require('child_process'), { chromium } = require('playwright');
const [base = 'http://127.0.0.1:8765/guide/', out = 'var/m1/连续缩放.mp4'] = process.argv.slice(2);
(async () => {
  const dir = require('fs').mkdtempSync(require('os').tmpdir() + '/kemai-'), b = await chromium.launchPersistentContext(dir, { viewport: null, locale: 'zh-CN', headless: false, args: ['--lang=zh-CN', '--disable-features=Translate', '--window-size=1920,1080', '--window-position=0,0', '--hide-scrollbars'], ignoreDefaultArgs: ['--enable-automation'] });
  const p = b.pages()[0], c = await b.newCDPSession(p), { windowId } = await c.send('Browser.getWindowForTarget'); await c.send('Browser.setWindowBounds', { windowId, bounds: { windowState: 'fullscreen' } }); await p.goto(base); await p.waitForFunction(() => window.kemaiMap); console.log(await p.evaluate(() => innerWidth + '×' + innerHeight));
  await p.evaluate(() => { const c = document.createElement('div'); c.innerHTML = '<svg width="34" height="42" viewBox="0 0 24 30"><path d="M3 2L3 23L8.4 18.2L12 27L16 25.2L12.4 16.8L19.6 16.4Z" fill="#1B2838" stroke="#fff" stroke-width="2"/></svg>'; c.style.cssText = 'position:fixed;left:-4px;top:-3px;z-index:99;pointer-events:none;will-change:transform'; document.body.append(c); addEventListener('mousemove', e => { c.style.transform = `translate(${e.clientX}px,${e.clientY}px)`; }, true); window.FT = []; let l; const f = t => { if (l) FT.push(t - l); l = t; requestAnimationFrame(f); }; requestAnimationFrame(f); });
  let mx = 960, my = 900; const go = async (x, y, n = 24) => { for (let i = 1; i <= n; i++) { const e = i / n, s = e * e * (3 - 2 * e); await p.mouse.move(mx + (x - mx) * s, my + (y - my) * s); await p.waitForTimeout(14); } mx = x; my = y; };
  const at = n => p.evaluate(n => { const m = kemaiMap, q = m.D.nodes.find(x => x.name === n), r = m.box.getBoundingClientRect(); return [m.sx(q.x), m.sy(q.y) + r.top]; }, n), W = async (d, n, gap = 95) => { for (let i = 0; i < n; i++) { await p.mouse.wheel(0, d); await p.waitForTimeout(gap); } }, S = t => p.waitForTimeout(t);
  await S(7000); await go(960, 700); const rec = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'x11grab', '-framerate', '30', '-video_size', '1920x1080', '-draw_mouse', '0', '-i', process.env.DISPLAY, '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '20', '-pix_fmt', 'yuv420p', out + '.raw.mp4'], { stdio: ['pipe', 'inherit', 'inherit'] });
  await S(1800); await p.evaluate(() => { FT.length = 0; });
  // 全景 → 内部排序 → 直接插入排序
  await go(...await at('直接插入排序')); await S(500); await W(-60, 7); await S(1300); await W(-60, 7); await S(1300); await p.mouse.down(); await p.mouse.up(); await S(2200);
  // 看关系来源，沿关系走到希尔排序
  const e = await p.$('[data-edge=r1887] .ex'), r = await e.boundingBox(); await go(r.x + r.width / 2, r.y + r.height / 2); await p.mouse.click(mx, my); await S(2200); await go(...await at('希尔排序')); await p.mouse.click(mx, my); await S(1700);
  // 拖动后连续缩小回全景
  await go(760, 760); await p.mouse.down(); await go(980, 560, 18); await p.mouse.up(); await S(1000); await W(60, 24, 80); await S(1500); const x = await (await p.$('#card .x')).boundingBox(); await go(x.x + 18, x.y + 18); await p.mouse.click(mx, my); await S(1200);
  // 再进入另一章：图
  await go(...await at('最小生成树')); await W(-60, 15); await S(1000); await p.mouse.click(mx, my); await S(2000);
  // 路径栏逐级返回
  for (const i of [2, 1]) { const q = await (await p.$(`#crumb button:nth-of-type(${i})`)).boundingBox(); await go(q.x + q.width / 2, q.y + q.height / 2); await p.mouse.click(mx, my); await S(1700); }
  const F = (await p.evaluate(() => FT)).sort((a, b) => a - b); console.log('录制期间帧间隔（毫秒）中位', F[F.length >> 1].toFixed(1), '95 分位', F[Math.floor(F.length * .95)].toFixed(1));
  rec.stdin.write('q'); await new Promise(d => rec.on('close', d)); await b.close(); require('fs').rmSync(dir, { recursive: true });
})();
