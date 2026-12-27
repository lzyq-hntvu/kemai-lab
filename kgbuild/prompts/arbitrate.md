对教材《{{book}}》中若干关系，抽取者与复核者意见不一。请阅读双方理由和教材原文，作出裁决。

关系类型：prerequisite 不先懂 from 就学不会 to｜is_a from 是 to 的一种｜uses from 的定义或步骤用到 to｜implements from 是 to 的实现或存储表示｜applies_to from 用来解决 to｜derives 由 from 可推出 to｜contrasts 二者被明确比较或极易混淆

裁决：
- keep：按原方向原类型成立
- flip：方向写反了，对调后成立
- retype：两者确有关系，但类型应改；给出 type，方向按你给的 from、to
- drop：不成立或没有教学价值
- open：教材没有定论、合理的教师也会有分歧，保留为“存疑”

{{items}}

只输出 JSON 数组：[{"id":"","verdict":"keep|flip|retype|drop|open","type":"","from":"A|B","to":"A|B","why":"不超过 40 字"}]
