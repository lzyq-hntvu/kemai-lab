// 推荐理由 = H 的需求 + 已发布标签 + 今天的任务。学生端与教师端的预览共用这一份，保证两边说的一样。
const TOPIC = { 逐趟过程: '逐趟讲解过程', 比较次数: '讲比较次数', 移动次数: '讲移动次数', 代码实现: '讲怎样写成代码', 稳定性: '讲稳定性', 适用条件: '讲什么时候适用', 例题讲解: '讲例题' };
const FIT = { 第一次弄懂原因: '适合先弄懂原因', 看完就练: '看完就能练', 比较选择: '适合比较着选', 考前回顾: '适合快速回顾' };
const NOUN = { 整讲视频: '这一讲', 视频片段: '这一段', 教材小节: '这一节' };
export const clock = s => { s = Math.floor(s); const z = n => String(n).padStart(2, '0'); return s >= 3600 ? `${Math.floor(s / 3600)}:${z(Math.floor(s % 3600 / 60))}:${z(s % 60)}` : `${Math.floor(s / 60)}:${z(s % 60)}`; };

/** 没有已发布标签时返回 null，不给理由。标签多时先说与今天任务有关的，最多三项。 */
export function why(G, g, t, r) {
  if (!g || !g.topics.length) return null;
  const hit = t?.use && g.topics.includes('比较次数'), T = g.topics.slice(0, 3); if (hit && !T.includes('比较次数')) T[2] = '比较次数';
  const a = T.map(x => TOPIC[x] || `讲${x}`), f = g.fit.includes('第一次弄懂原因') ? '第一次弄懂原因' : g.fit[0];
  return `${G.case.need.text}。${NOUN[r?.kind] || '这一讲'}${a[0]}${a.length > 1 ? '，也' + a.slice(1).join('、') : ''}${f ? '，' + (FIT[f] || `适合${f}`) : ''}${hit ? '，' + t.use : ''}。`;
}
/** 一处依据写成一句话：原文摘录与位置，或教师的说明。 */
export const proof = e => e.kind === 'watched' ? `教师看过视频，约 ${clock(e.s)}` : e.kind === 'quote' ? `“${e.text}”${e.s != null ? ` ${clock(e.s)}` : e.page ? ` P${e.page}` : ''}` : e.field ? `标题：“${e.text}”` : e.text;
