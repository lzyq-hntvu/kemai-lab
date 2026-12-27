"""证据复核：对资料包中的说法逐条现场重算。所有数字来自原始文件，不预存。

裁决：推翻 / 修正 / 补充 / 确认 / 未解
"""
import functools
import re
from collections import Counter

from . import corpus
from .bridge import import_pg, write_kg
from .db import Lab
from .gen import crosslinks, index_coverage

P2 = lambda a, b: f"{a}/{b}（{100 * a / b:.1f}%）" if b else "0"


@functools.lru_cache(None)
def _rb():
    d = corpus.readback("gb-data.json")["data"]
    return d, {n["nodeId"]: n for n in d["nodeList"]}


def a_children():
    P = corpus.problems()
    true = {(p["name"], c) for p in P.values() for c in p["children"]}
    x = {(r[1], t.strip()) for r in corpus.rows_pg() for t in (r[3] or "").split("&") if t.strip()}
    T = corpus.readback("pg-tree-final.json")["data"]
    n = {i["nodeId"]: i["nodeName"] for i in T["nodeList"]}
    gl = {(n[e["outNodeId"]], n[e["inNodeId"]]) for e in T["linkList"] if e["edgeEnName"] == "gl"}
    sub = {(a, b) for a, b in true if a in n.values() and b in n.values()}
    par = Counter(b for _, b in true)
    L = [p for p in P.values() if p["level"] > 1]
    ex = next(iter(sorted(gl)))
    return [["children 在 Excel「关联问题」列中的比例", P2(len(true & x), len(true))], ["Excel 中多出的关系", len(x - true)],
            ["第七章：原始分解关系与真实回读 gl 边一致", P2(len(sub & gl), len(sub))], ["真实 gl 边中方向相反或多余的", len(gl - true)],
            ["恰有一个上级问题的 L2/L3 问题", P2(sum(par[p["name"]] == 1 for p in L), len(L))], ["例", f"{ex[0]} → {ex[1]}"]]


def a_sort():
    c, e = [0], {}

    def w(L):
        for n in L:
            c[0] += 1
            e[n["nodeName"]] = c[0]
        for n in L:
            w(n["children"])
    w(corpus.kg()["nodeList"])
    real = {n["nodeName"]: n["sort"] for n in _rb()[0]["nodeList"]}
    dfs = {k: i for i, k in enumerate(corpus.kg_flat(), 1)}
    return [["「同父先连续编号，再逐个下钻」吻合", P2(sum(e[k] == v for k, v in real.items()), len(real))], ["对照假设：普通深度优先编号吻合", P2(sum(dfs[k] == v for k, v in real.items()), len(real))]]


def a_homonym():
    X = crosslinks()
    bad = [x for x in X if x["verdict"]]
    F = corpus.kg_flat()
    return [["节点名重复数", len(F) - len(set(F))], ["跨章语义边", len(X)], ["人工复核判为指错对象", len(bad)],
            ["例", "；".join(f"{x['from']}—{x['type']}→{x['to']}" for x in bad[:3])], ["「二叉树的存储结构」的下级节点", "、".join(F["二叉树的存储结构"]["children"])],
            ["第一章「树」的定义", F["树"]["desc"][:60]]]


def a_coverage():
    F, C = corpus.kg_flat(), corpus.cg()
    ck = {k["name"] for n in C["nodes"] for k in n["knowledge"]}
    K = {k for k, v in F.items() if v["depth"] >= 2}
    return [["能力图谱关联的不同知识点", len(ck)], ["其中属于「模块」一级、不计入的", len(ck - K)], ["分母：深度 ≥2 的知识点", len(K)],
            ["重算结果", f"{len(ck & K)}/{len(K)} = {len(ck & K) / len(K):.4f}"], ["平台自报", C["stats"]["knowledgeCoverage"]]]


def a_scope():
    F = corpus.kg_flat()
    ck = {k["name"] for n in corpus.cg()["nodes"] for k in n["knowledge"]}
    opt = {"第八章 动态存储管理", "第十一章 外部排序", "第十二章 文件"}
    K = [k for k, v in F.items() if v["depth"] >= 2]
    o = [k for k in K if F[k]["chapter"] in opt or F[k]["module"] in ("回溯法与树的遍历", "树的计数")]
    m = [k for k in K if k not in set(o)]
    return [["大纲列为选讲/自学的知识点被能力图谱覆盖", P2(sum(k in ck for k in o), len(o))], ["必讲范围", P2(sum(k in ck for k in m), len(m))],
            *[[c, P2(sum(k in ck for k in K if F[k]["chapter"] == c), sum(F[k]["chapter"] == c for k in K))] for c in sorted(opt)], ["产物自述 hasSyllabus", str(corpus.cg()["basis"]["hasSyllabus"])]]


def a_out():
    d, idn = _rb()
    und, out = {}, {}
    for e in d["spoList"]:
        und.setdefault(e["outNodeId"], set()).add(e["inNodeId"])
        und.setdefault(e["inNodeId"], set()).add(e["outNodeId"])
        out.setdefault(e["outNodeId"], set()).add(e["inNodeId"])
    r = []
    for v in corpus.readback("api_outvertexs_samples.json").values():
        got = {x["id"] for x in v["res"]}
        r.append([idn[v["vid"]]["nodeName"], f"返回 {len(got)}；无向一跳 {len(und[v['vid']])}（{'一致' if got == und[v['vid']] else '不一致'}）；仅出边 {len(out.get(v['vid'], ()))}（{'一致' if got == out.get(v['vid'], set()) else '不一致'}）"])
    return r


def a_orphan():
    c = Lab()
    write_kg(c, corpus.kg())
    names = []
    from .seed import TIMELINE
    for f, m in TIMELINE:
        ok = import_pg(c, corpus.pg_test(f), m)["ok"]
        if m == "append" and ok:
            names += [r[1] for r in corpus.pg_test(f)]
    t = (corpus.RAW / "readback" / "pg-10-qbank-question-mode.txt").read_text(encoding="utf-8")
    t = t[t.find("未关联图谱节点\""):]
    real = set(re.findall(r'treeitem "([^"]+)" \[ctx: 未关联图谱节点\]', t))
    mine = {r["name"] for r in c.q("SELECT name FROM label l WHERE type=2 AND NOT EXISTS(SELECT 1 FROM node n WHERE n.node_id=l.uid)")}
    return [["原平台界面残留名称数", len(real)], ["覆盖前已成功导入的问题节点", len(names)], ["重放后孤儿名称与界面一致", P2(len(real & mine), len(real))], ["多出", len(mine - real)]]


def a_quote():
    ps, n, ok, near, bad = corpus.paras(), 0, 0, 0, []
    for k in corpus.kg_flat().values():
        for s in k["sources"]:
            q, i = corpus.norm(s["quote"])[:25], s["para"] - 1
            n += 1
            if q in corpus.norm(ps[i]["text"]):
                ok += 1
            elif any(0 <= j < len(ps) and q in corpus.norm(ps[j]["text"]) for j in (i - 1, i + 1)):
                near += 1
                bad.append(f"{k['name']}（{s['para']}）")
    return [["引文与标注段落吻合", P2(ok, n)], ["实际在相邻段落", near], ["两者合计", P2(ok + near, n)], ["段号差一的节点", "、".join(bad)]]


def a_pgsum():
    P = corpus.problems()
    u = lambda p: set().union(*[P[c]["knowledge"] for c in p["children"]]) if p["children"] else set()
    r = []
    for lv, nm in ((1, "课程全局层"), (2, "单元综合层")):
        L = [p for p in P.values() if p["level"] == lv]
        r.append([nm, f"等于下层并集 {P2(sum(set(p['knowledge']) == u(p) for p in L), len(L))}；包含下层并集 {sum(set(p['knowledge']) >= u(p) for p in L)}"])
    for lv in (1, 2, 3):
        L = [p for p in P.values() if p["level"] == lv]
        r.append([f"第 {lv} 层标为推断生成", P2(sum(p["inferred"] for p in L), len(L))])
    return r


def a_prereq():
    F, E = corpus.kg_flat(), [(a, b) for a, e, b in corpus.sem() if e == "先修"]
    adj = {}
    for a, b in E:
        adj.setdefault(a, []).append(b)
    state, cyc = {}, 0

    def dfs(u):
        nonlocal cyc
        state[u] = 1
        for v in adj.get(u, []):
            if state.get(v) == 1:
                cyc += 1
            elif v not in state:
                dfs(v)
        state[u] = 2
    for u in list(adj):
        if u not in state:
            dfs(u)
    ins = {b for _, b in E}
    return [["先修边", len(E)], ["环", cyc], ["连接同一父节点下的兄弟", P2(sum(F[a]["parent"] == F[b]["parent"] for a, b in E), len(E))], ["与教材出现顺序相反", sum(F[a]["order"] > F[b]["order"] for a, b in E)],
            ["有先修条件的知识点", P2(len(ins), len(F))], ["跨章", sum(F[a]["chapter"] != F[b]["chapter"] for a, b in E)]]


def a_route():
    d, idn = _rb()
    r = corpus.readback("api_recommend_route.json")["data"]
    seq = [r[0]["sourceName"]] + [x["targetName"] for x in r]
    E = {frozenset((e["outNodeId"], e["inNodeId"])) for e in d["spoList"]}
    o = {n["nodeName"]: n["sort"] for n in d["nodeList"]}
    s = [o[x] for x in seq]
    return [["序列", " → ".join(seq)], ["相邻两点在图中有边", P2(sum(frozenset((x["sourceId"], x["targetId"])) in E for x in r), len(r))], ["对应 sort 值", s], ["按 sort 单调", "是" if s == sorted(s) else "否"]]


def a_bank():
    rows, F = corpus.rows_qb(), corpus.kg_flat()
    ks = [t for r in rows for t in (r[8] or "").split("；") if t]
    pk = {k for p in corpus.problems().values() for k in p["knowledge"]}
    return [["题目", len(rows)], ["涉及的不同知识点", len(set(ks))], ["占深度 ≥2 知识点", P2(len(set(ks)), 877)], ["挂在深度 2 的比例", P2(sum(F[k]["depth"] == 2 for k in ks), len(ks))], ["题库用到而问题图谱未涉及", "、".join(sorted(set(ks) - pk)) or "无"]]


def a_primary():
    c, p = Counter(), Counter()
    for n in corpus.cg()["nodes"]:
        for k in n["knowledge"]:
            c[k["name"]] += 1
            p[k["name"]] += k["primary"]
    return [["知识点", len(c)], ["恰好一次 primary", P2(sum(v == 1 for v in p.values()), len(c))], ["被多个能力点关联的", sum(v > 1 for v in c.values())]]


def a_index():
    r = index_coverage()
    return [["名词索引条目", r["total"]], ["图谱中有同名节点", P2(r["exact"], r["total"])], ["名称相近", len(r["near"])], ["没有对应", len(r["miss"])], ["例", "、".join(r["miss"][:10])]]


ITEMS = [
    ("children", "推翻", "问题图谱的分解关系在导入小雅后「拓扑整体丢失」", "docs/01 §3.3、§4.3；docs/05 M05；docs/07 E8", a_children,
     "关系没有丢。它写在「关联问题」列，导入后成为 gl 边，方向和条数都一致。变的是名字：「分解」成了「关联」，接收端不再知道这是上下位。真正丢失的是引文、重难点、情境等属性列。据此 EXP-R2「拓扑损失」实验的前提不成立，本项目改为 X1 保真实验与 X2 静默丢弃实验。"),
    ("homonym", "推翻", "946 个节点名零重名，所以按名映射零歧义", "docs/01 §4.5", a_homonym,
     "名称唯一不等于指代正确。「顺序存储结构」在第一章是通用概念，第六章讲的是二叉树的顺序存储，但边按名称连到了前者；「树」同理，指向的是对弈例子。推测成因（C 级）：分模块并行生成后按名称合并。"),
    ("coverage", "修正", "能力图谱 knowledgeCoverage = 0.3227 的计算口径未知（D）", "docs/02 §2.3", a_coverage, "口径可以复算：分子去掉了 4 个模块级节点，分母是深度 ≥2 的 877 个知识点。问题图谱的 0.9236 用的是同一分母。"),
    ("scope", "补充", "能力图谱只覆盖 32%，低于参考值 50%，且声称「未找到教学大纲」", "docs/01 §3.4", a_scope,
     "低覆盖集中在大纲列为选讲的章节。这说明覆盖率不能直接当质量分用；也说明产物自述的 hasSyllabus:false 与实际行为不一致，生成时很可能已受大纲影响（推断）。"),
    ("orphan", "补充", "覆盖导入后残留 8 个旧标签", "docs/02 §1.4；docs/06 U12", a_orphan, "8 个残留恰好是此前 5 次成功导入的全部问题节点，层级容器不残留。说明清理范围是「图」，标签表完全不动。"),
    ("quote", "修正", "4 条引文未命中是 OCR/跨段标点断行差异", "docs/02 §2.1", a_quote, "4 条都在相邻段落，是段号差一。±1 容差后全部可追溯，说明引文是真实摘取，不是编造。"),
    ("getout", "补充", "getOutVertexs 返回混合边类型的邻居", "docs/01 §6.4", a_out, "3 个样本都等于无向一跳、全部边类型。接口名里的 Out 有误导性，调用方若当成后继使用会把先修和后续混在一起。"),
    ("sort", "补充", "节点 sort 的生成规则未说明", "docs/02 §4", a_sort, "写回时先给同一父节点的孩子连续编号，再逐个下钻。复现系统据此生成 sort，与真实值逐个相同。"),
    ("pgsum", "补充", "L1/L2 问题的关联知识点来源未说明", "docs/02 §2.2", a_pgsum, "课程全局层的知识点集合恰好是下层并集，因此它不提供新的关联信息；它的价值在组织与提问，不在标注。"),
    ("prereq", "确认", "先修边偏局部、跨章稀少", "docs/01 §3.2", a_prereq, "确认，并补充：无环，约四分之三连接兄弟节点。先修链很短，长程依赖主要靠章节顺序隐含表达。"),
    ("primary", "确认", "每个被关联知识点恰好一次 primary:true", "docs/01 §3.4", a_primary, "确认。它相当于给每个知识点指定一个「主责」能力点，可直接用来分摊能力达成度权重。"),
    ("bank", "补充", "题库 30 题均能命中知识点", "docs/02 §3.5", a_bank, "命中率 100% 掩盖了覆盖稀疏：题目挂在较粗的第 2 层，绝大多数知识点没有题。详见 X4。"),
    ("index", "补充", "（报告未涉及）图谱是否漏掉教材术语", "教材附录 A 名词索引", a_index, "用教材自带的专家词表检验，这是独立于星光的标准。没有对应的多为别名（二叉查找树＝二叉排序树）和外部设备术语。"),
    ("route", "未解", "推荐路径不使用先修边", "docs/01 §6.4", a_route, "确认 0/7 段对应图中的边，也不按 sort 排列。试过列表序、顶层序、先修可达数均不能解释。算法保持未知，本项目不模拟它。"),
]


def run(key=None):
    out = []
    for k, verdict, claim, src, f, note in ITEMS:
        if key in (None, k):
            out.append({"key": k, "verdict": verdict, "claim": claim, "source": src, "note": note, "rows": f()})
    return out

