// 装在学生端、教师端两个页面里：把页面发往本机服务的请求交给外壳，其余行为不变。
(() => {
  const me = document.currentScript, who = me.dataset.who, offline = me.dataset.offline === '1', wait = new Map(); let n = 0;
  const ask = m => new Promise(r => { const id = ++n; wait.set(id, r); parent.postMessage({ kemai: who, id, ...m }, '*'); }), tell = m => parent.postMessage({ kemai: who, ...m }, '*');
  addEventListener('message', e => {
    const d = e.data; if (e.source !== parent || !d) return;
    if (d.id) { wait.get(d.id)?.(d); wait.delete(d.id); }
    else if (d.do === 'show') { document.dispatchEvent(new Event('visibilitychange')); }
    else if (d.do === 'go') location.hash = d.hash;
  });
  const real = window.fetch.bind(window);
  window.fetch = async (u, o = {}) => {
    if (typeof u !== 'string' || !u.startsWith('api/')) return real(u, o);
    const r = await ask({ url: u, method: o.method || 'GET', body: o.body || '' });
    return new Response(r.body, { status: r.status, headers: { 'Content-Type': r.type } });
  };
  const set = Element.prototype.setAttribute;
  HTMLVideoElement.prototype.setAttribute = function (k, v) { if (k === 'src' && String(v).startsWith('media/')) { ask({ media: v.slice(6) }).then(r => set.call(this, k, r.url || v)); return; } set.call(this, k, v); };
  if (!offline) window.open = u => { tell({ link: String(u) }); return null; };
  addEventListener('click', e => {
    if (e.target.closest?.('#blocked button')) { e.preventDefault(); e.stopImmediatePropagation(); return tell({ other: true }); }
    const a = e.target.closest?.('a[href], [data-w]'); if (!a) return;
    if (a.dataset.w) { if (a.dataset.w !== me.dataset.world) { e.preventDefault(); e.stopImmediatePropagation(); tell({ other: true }); } return; }
    const u = a.getAttribute('href');
    if (u.startsWith('teacher.html') || u.startsWith('./#')) { e.preventDefault(); tell({ to: u.startsWith('teacher') ? 'teacher' : 'student' }); }
    else if (u.startsWith('api/')) { e.preventDefault(); tell({ csv: u }); }
    else if (!offline && /^https:/.test(u)) { e.preventDefault(); tell({ link: u }); }
  }, true);
  // 有的环境不允许页面存放临时数据或改写地址，换成只在内存里记住
  try { sessionStorage.getItem('x'); } catch { const m = new Map(); Object.defineProperty(window, 'sessionStorage', { value: { getItem: k => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k) } }); }
  for (const k of ['pushState', 'replaceState']) { const f = history[k].bind(history); history[k] = (...a) => { try { f(...a); } catch { /* 地址不变，页面照常 */ } }; }
})();
