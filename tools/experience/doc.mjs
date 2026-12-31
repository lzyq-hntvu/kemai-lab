// 由两份导览生成 docs/m4/操作导览.md：node tools/experience/doc.mjs > docs/m4/操作导览.md
import { ROUTE as r1, STEPS as s1 } from './guide-sim.js'; import { ROUTE as r2, STEPS as s2 } from './guide-real.js';
const W = { student: '学生端', teacher: '教师端' };
let o = "# 课脉 M4 操作导览\n\n【】里是页面上的原文。体验版右侧有同样的导览，可以边看边点。两条路线各用一份独立数据，互不影响。\n";
for (const [r, S] of [[r1, s1], [r2, s2]]) { o += `\n## ${r.name}\n`; let p; S.forEach((s, i) => { if (s.part !== p) o += `\n### ${p = s.part}\n`; o += `\n**${i + 1}. ${s.title}**（${W[s.at]}）\n\n${s.do.map(x => '- ' + x).join('\n')}\n\n你会看到：${s.see}\n\n为什么这样设计：${s.why}\n`; }); }
process.stdout.write(o);
