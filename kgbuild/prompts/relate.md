为教材《{{book}}》的一个主题模块补全它与全书其他部分之间的关系。模块：{{module}}。

【本模块的知识点】编号｜类型｜名称｜定义｜抽取时记录的“必须先懂”
{{own}}

【全书知识点索引】按模块列出，编号｜名称
{{index}}

【其他章节中提到本模块知识点的原文】[块编号|印刷页码|所在模块] 片段
{{mentions}}

请给出两类关系：
1. 本模块知识点与其他模块知识点之间的关系；
2. 本模块内部遗漏的先修关系。

类型与读法（from … to）：
prerequisite：不先懂 from 就学不会 to｜is_a：from 是 to 的一种｜uses：from 的定义或步骤用到 to｜implements：from 是 to 的一种实现或存储表示｜applies_to：from 用来解决 to｜derives：由 from 可推出 to｜contrasts：from 与 to 是教材明确比较或极易混淆的一对

要求：
- “必须先懂”中的每个名称，在索引里找到对应编号，确认成立后写成 prerequisite；找不到对应的写进 unresolved。
- 先修只写直接的一步：如果 A→B→C 已足够，不写 A→C。优先连到最具体的那个知识点，不要都连到章的总概念。
- 教材次序靠前不等于先修；主题相似、出现在同一章，也不等于有关系。检验方法：设想学习者完全不懂 from，他会具体卡在 to 的哪一步？说不出就不要写。
- 其他章节的原文能直接支持的，basis 写 textbook，并给出 block 和逐字照抄的 quote（10 到 160 字）；否则 basis 写 inferred，二者留空。
- reason 用一句话写清“为什么”，先修关系要写明卡在哪里。
- 有几条写几条，可以为空，不凑数。

只输出 JSON：{"relations":[{"from":"","type":"","to":"","reason":"","basis":"textbook|inferred","block":"","quote":""}],"unresolved":[{"node":"","need":""}]}
