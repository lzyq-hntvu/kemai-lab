同事已从教材的一个主题模块中抽取了知识点，请你对照原文查漏和纠错。教材：《{{book}}》，模块：{{module}}。

【知识点标准】可独立教学、教材在此处有实质说明、有稳定名称，三条同时满足才单独成节点；附属的性能指标、优缺点、适用条件写进 facts。

【已有节点】key｜类型｜名称（别名）｜从属于｜定义
{{nodes}}

【程序发现的疑似遗漏】以下是正文中的黑体术语、带编号的算法、抽象数据类型、定理和定义块，按名称没有匹配到已有节点。逐条处理，每条都要有去向：
{{gaps}}

请做四件事：
1. add：确应独立成节点的，补充完整节点。字段与要求：
{"key":"a1","name":"","type":"concept|structure|algorithm|theorem|method|application","aliases":[],"en":"","parent":"已有或新增节点的 key，或 null","definition":"","basis":"textbook|inferred","evidence":[{"block":"","quote":"逐字照抄 10 到 160 字","role":"definition|statement|steps|analysis|example|figure"}],"objective":"","level":"core|normal|extension","facts":[{"aspect":"","text":"","block":"","quote":""}],"needs":[]}
2. alias：其实是已有节点的另一叫法，或应归入已有节点的，写 {"item":"疑似遗漏的编号","key":"已有节点","name":"作为别名补充的名称，不宜作别名则留空"}
3. skip：不必收录的，写 {"item":"编号","reason":"简短原因"}
4. fix：已有节点中确有错误的才改，写 {"key":"","problem":"","change":{"name|type|parent|definition|level":"新值"}}；不够格成为节点的写 {"key":"","problem":"","drop":true}；与另一节点重复的写 {"key":"","problem":"","same_as":"另一 key"}。没有错误就不改。
也可以补充程序没有列出、但你在原文中发现的重要遗漏（放进 add）。

【模块正文】每块以 [块编号|类型|印刷页码] 开头
{{text}}

只输出 JSON：{"add":[],"alias":[],"skip":[],"fix":[]}。字符串里的反斜杠写成 \\，双引号写成 \"。
