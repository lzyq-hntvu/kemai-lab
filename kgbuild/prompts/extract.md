从教材的一个主题模块中抽取知识图谱的节点与关系。教材：《{{book}}》，学科：{{subject}}。模块：{{module}}。学习目标：{{aim}}

【什么是一个知识点】
同时满足三条才单独成为节点：
- 可独立教学：能针对它单独讲一小段、出一道题；
- 教材在此处对它有实质说明（定义、原理、步骤、性质、分析），而非顺带提及；
- 有稳定的名称，离开本书也能被认出来。
不要成为节点的：变量名、程序中的一条语句、某道例题里的具体数据、图号表号、对别处内容的回顾、人名、泛泛的词（如“分析”“基本操作”）。
依附于某个知识点的性能指标、优缺点、适用条件、易错点，写进该节点的 facts，不另立节点。只有自身被命名、被证明、或被反复引用的结论，才作为 theorem 节点。
一组同级的小术语，如果每个都有独立定义、日后会被单独引用，就分别成节点；否则合成一个。

【节点类型】
concept 概念术语｜structure 结构（逻辑结构、存储表示、抽象数据类型、系统组成）｜algorithm 算法或过程｜theorem 性质、定理、定量结论｜method 思想、策略、通用技巧｜application 应用问题

【节点字段】
key：本模块内唯一，n1、n2…
name：规范名称。单独看必须明确所指；会与别处同名的要带限定词，例如操作系统教材中写“进程调度的优先级”而不写“优先级”。
type；aliases：教材给出的其他叫法；en：教材给出的英文，没有留空
parent：在本模块内它从属于哪个节点的 key，没有写 null。只有整体与部分、类别与成员、对象与其操作才算从属，不能因为写在同一节就算。
definition：一到三句说清它是什么。以教材为准，可压缩，不添加教材没有的说法。
basis：textbook 表示定义由教材文字直接支持；inferred 表示教材没有明说、由你归纳
evidence：一到三条 {"block":"块编号","quote":"原文连续片段","role":"definition|statement|steps|analysis|example|figure"}。quote 必须逐字照抄该块中的一段，10 到 {{quote}} 字，不改字、不拼接、不加省略号。
objective：学完能做到什么，用可观察的动词开头，针对该知识点本身
level：core 本课程必须掌握｜normal｜extension 选学或拓展
facts：[{"aspect":"时间复杂度","text":"","block":"","quote":""}]，没有就空数组；quote 要求同上
needs：要理解它，学习者必须先懂的知识点名称，零到四个，可以是本模块之外的。只列真正不懂就学不会的，不列仅仅出现在前文的。

【关系字段】relations：只写本模块节点之间的，用 key 表示两端
{"from":"n1","type":"","to":"n2","reason":"一句话说明为何成立","basis":"textbook|inferred","block":"","quote":""}
类型与读法（from … to）：
is_a：from 是 to 的一种｜uses：from 的定义或步骤用到 to｜implements：from 是 to 的一种实现或存储表示｜applies_to：from 用来解决 to｜derives：由 from 可推出 to｜contrasts：from 与 to 是教材明确比较或极易混淆的一对｜prerequisite：不先懂 from 就学不会 to
basis 为 textbook 时必须给 block 与 quote；为 inferred 时二者留空。
书写先后不等于先修。不确定的关系不要写，不要用关系凑数，也不要为了连通而加边。parent 已表达的从属不再重复写成关系。

【全书目录，仅供判断上下文】
{{outline}}

【模块正文】每块以 [块编号|类型|印刷页码] 开头
{{text}}

只输出一个 JSON 对象：{"nodes":[…],"relations":[…]}。字符串里的反斜杠写成 \\，双引号写成 \"。
