// 学习进度。只保存发生过的事，进度每次由这些事重新算出；浏览地图不会产生任何记录。
const call = async (u, body) => { const r = await fetch(u, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }), j = await r.json(); if (!r.ok) throw j; return j; };
export const serverIO = { get: u => call('api/' + u), post: (u, b) => call('api/' + u, b) };

export function reduce(events, id) {
  const p = { status: 'new', step: 'watch', answers: [], wrong: 0, ok: false, explained: false, reason: null, later: false, started: null };
  for (const e of events) {
    if (e.task_id !== id) continue; const d = e.data;
    if (e.kind === 'start') { p.started ??= e.at; if (p.status === 'new') p.status = 'learning'; }
    else if (e.kind === 'practice') { if (!p.ok) { p.step = 'practice'; p.status = 'learning'; } }
    else if (e.kind === 'answer' && !p.ok) { p.answers.push(d); p.status = 'learning'; if (d.ok) { p.ok = true; p.step = 'reason'; p.status = 'owing'; } else { p.wrong++; p.step = 'practice'; } }
    else if (e.kind === 'explain') p.explained = true;
    else if (e.kind === 'later') p.later = true;
    else if (e.kind === 'reason') { p.reason = d.text; p.step = 'done'; p.status = 'done'; }
  }
  return p;
}

export class Store {
  constructor(io, guide, changed) { Object.assign(this, { io, G: guide, changed, cur: null, all: [] }); this.key = `${guide.route.route_id}@${guide.route.version}`; }
  /** 换了路线版本，旧进度留在旧路线下，不带过来。 */
  async load() { this.all = await this.io.get('sessions'); this.cur = this.all.find(s => s.route === this.key) || null; }
  async fresh() { this.cur = await this.io.post('session', {}); this.all.unshift(this.cur); this.changed(); }
  /** 连续点击时逐条保存，不会重复或乱序。 */
  add(kind, task, data) { return this.queue = (this.queue || Promise.resolve()).catch(() => {}).then(async () => { if (!this.cur) await this.fresh(); const s = await this.io.post('event', { session_id: this.cur.session_id, kind, task_id: task || null, data: data || {} }); Object.assign(this.cur, s); this.changed(); }); }
  get events() { return this.cur?.events || []; }
  has(kind) { return this.events.some(e => e.kind === kind); }
  get learning() { return this.events.findLast(e => e.kind === 'start')?.task_id || null; }
  task(id) { return reduce(this.events, id); }
}
