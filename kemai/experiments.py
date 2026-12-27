"""可重复实验。每个实验：参数 → 真实计算 → 表格 / 图 / 由数据生成的结论 / 适用边界。"""
import datetime as dt
import json
import random
import re
import statistics as st
from collections import Counter, defaultdict

from . import corpus, impact, retrieval, runtime as rt
from .bridge import export_pg, fidelity, import_pg, read_pg, write_kg
from .config import RESULTS
from .db import Lab

pct = lambda a, b=1: round(100 * a / b, 1) if b else 0.0


def _bar(title, x, series, unit="%", **k):
    return dict(type="bar", title=title, x=x, series=[dict(name=n, values=v) for n, v in series], unit=unit, **k)


def _line(title, x, series, unit="", xlabel="", **k):
    return dict(type="line", title=title, x=x, series=[dict(name=n, values=v) for n, v in series], unit=unit, xlabel=xlabel, **k)


# ---------------------------------------------------------------- X1
def x1(lab, p):
    """问题图谱跨平台保真与可逆性"""
    F = fidelity()
    c = Lab()
    write_kg(c, corpus.kg())
    import_pg(c, corpus.rows_pg(), "cover")
    P, back = corpus.problems(), read_pg(c)
    idn = {q["id"]: q["name"] for q in back["problems"]}
    lv = {q["name"]: q["level"] for q in back["problems"]}
    ch = {(q["name"], idn[t]) for q in back["problems"] for t in q["children"]}
    true = {(a["name"], t) for a in P.values() for t in a["children"]}
    # 真实回读对照：第七章 28 题
    T = corpus.readback("pg-tree-final.json")["data"]
    n = {x["nodeId"]: x for x in T["nodeList"]}
    real = {(n[e["outNodeId"]]["nodeName"], n[e["inNodeId"]]["nodeName"]) for e in T["linkList"] if e["edgeEnName"] == "gl"}
    c2 = Lab()
    write_kg(c2, corpus.kg())
    import_pg(c2, corpus.pg_test("full-28.xlsx"), "cover")
    b2 = read_pg(c2)
    i2 = {q["id"]: q["name"] for q in b2["problems"]}
    mine = {(q["name"], i2[t]) for q in b2["problems"] for t in q["children"]}
    rk = {x["nodeName"]: x["nodeProperty"][0]["businessNum"] for x in T["nodeList"] if x["level"] == 2}
    mk = {q["name"]: len(q["knowledge"]) for q in b2["problems"]}
    rows = [["分解关系（全 274 题）", len(true), len(ch & true), "模拟导入后回读"],
            ["三层归属（全 274 题）", len(P), sum(lv[k] == v["level"] for k, v in P.items()), "由层级容器顺序恢复"],
            ["分解关系（第七章，真实回读）", len({t for t in true if t[0] in rk and t[1] in rk}), len(real & true), "pg-tree-final.json"],
            ["复现系统 gl 边 = 真实 gl 边", len(real), len(mine & real), f"多出 {len(mine - real)}"],
            ["复现系统每题知识点数 = 真实", len(rk), sum(rk[k] == mk.get(k) for k in rk), "逐题比对"]]
    lost = [f for f in F if f["kept"] == 0]
    return dict(tables=[dict(title="拓扑能否由 5 列模板还原", cols=["对象", "应有", "吻合", "说明"], rows=rows),
                        dict(title="字段保真矩阵", cols=["图谱", "字段", "原始数量", "模板列", "落点", "保留", "说明"],
                             rows=[[f["graph"], f["field"], f["total"], f["xlsx"] or "无", f["land"] or "无", "未核对" if f["kept"] is None else f["kept"], f["note"]] for f in F])],
                charts=[_bar("问题图谱各字段保留率", [f["field"] for f in F if f["graph"] == "问题图谱"], [("保留率", [pct(f["kept"], f["total"]) for f in F if f["graph"] == "问题图谱"])], horizontal=True)],
                conclusion=[f"分解关系并未丢失：{len(true)} 条 children 全部写在「关联问题」列，导入后成为 gl 边，可 100% 还原。",
                            "真正发生的是改名：「分解」变成「关联」。拓扑还在，但接收端只当作普通关联，界面与下游不再知道它表示上位—下位。",
                            f"不可逆的是属性：{len(lost)} 类字段没有模板列，包括教材引文、重难点、情境、单元与层级认知要求。"],
                caveats=["只有第七章 28 题有真实回读，其余 246 题为按同一规则的模拟。"])


# ---------------------------------------------------------------- X2
def _noise(rows, rate, rng):
    rows, truth = [list(r) for r in rows], []
    lvn = {r[1]: r[0] for r in rows}
    all_q = list(lvn)
    for r in rows:
        ks = (r[4] or "").split(",") if r[4] else []
        for j, k in enumerate(ks):
            if rng.random() < rate:
                kind = rng.choice(["错字", "括号", "同义改写"])
                new = {"错字": k[:-1] + rng.choice("的式法型类"), "括号": k + "(概念)", "同义改写": k.replace("算法", "方法") if "算法" in k else "关于" + k}[kind]
                if new != k:
                    ks[j] = new
                    truth.append((r[1], "kp", k))
        r[4] = ",".join(ks) or None
        if len(ks) > 1 and rng.random() < rate:
            r[4] = r[4].replace(",", "、")
            truth += [(r[1], "kp", k) for k in ks if (r[1], "kp", k) not in truth]
        qs = (r[3] or "").split("&") if r[3] else []
        for j, q in enumerate(qs):
            if rng.random() < rate:
                truth.append((r[1], "gl", q))
                qs[j] = q.rstrip("？") + "?" if rng.random() < .5 else rng.choice([x for x in all_q if lvn[x] == r[0] and x != r[1]])
        r[3] = "&".join(qs) or None
    return rows, truth


def x2(lab, p):
    """静默丢弃：模板填写出错时，提示「导入成功」意味着什么"""
    rates = [0, .02, .05, .1, .2]
    P = corpus.problems()
    true = {(a["name"], t) for a in P.values() for t in a["children"]} | {(a["name"], t) for a in P.values() for t in a["knowledge"]}
    base = Lab()
    write_kg(base, corpus.kg())
    out, ser = [], {"基线：静默保留率": [], "修复模式：保留率": []}
    for r in rates:
        rows, _ = _noise(corpus.rows_pg(), r, random.Random(p["seed"]))
        cells = []
        for rule in ("baseline", "repair"):
            c = base.clone()
            res = import_pg(c, rows, "cover", rule)
            b = read_pg(c)
            idn = {q["id"]: q["name"] for q in b["problems"]}
            got = {(q["name"], idn[t]) for q in b["problems"] for t in q["children"]} | {(q["name"], k["name"]) for q in b["problems"] for k in q["knowledge"]}
            cells.append((len(got & true), len(got - true), len(res["issues"]), res["message"]))
        a, b = cells
        out.append([f"{r:.0%}", len(true), a[0], len(true) - a[0], a[3], b[0], b[1], b[2]])
        ser["基线：静默保留率"].append(pct(a[0], len(true)))
        ser["修复模式：保留率"].append(pct(b[0], len(true)))
    last = out[-1]
    return dict(tables=[dict(title="错误注入结果", cols=["出错率", "应有关联", "基线保留", "基线丢失", "基线提示", "修复后保留", "误修", "报告问题数"], rows=out)],
                charts=[_line("关联保留率随填写出错率的变化", [f"{r:.0%}" for r in rates], list(ser.items()), "%", "单元格出错率", ymin=60)],
                conclusion=[f"出错率 20% 时，基线丢失 {last[3]} 条关联，界面提示依旧是「导入成功」。", f"同样输入下，修复模式可保留 {pct(last[5], last[1])}%，并列出 {last[7]} 处问题；但有 {last[6]} 条被修到了错误目标，所以修复结果仍需人工过目。"],
                caveats=["错误类型（错字、括号、改写、分隔符混用、同层错连）由本项目设定，真实教师的错误分布未知。"])


# ---------------------------------------------------------------- X3
def x3(lab, p):
    """更新知识图谱后，已有绑定的去向"""
    levels = [("小修", dict(rename=.02, delete=.01, move=.01, reuse=0, reword_w=.05)), ("中改", dict(rename=.08, delete=.03, move=.03, reuse=.01, reword_w=.3)),
              ("重新生成", dict(rename=.3, delete=.08, move=.08, reuse=.03, reword_w=.6))]
    from .seed import full
    src, _ = full()        # 固定起点，结果不受沙箱当前状态影响
    g = impact.corpus_graph(src)
    rows, ser = [], defaultdict(list)
    for nm, kw in levels:
        r = impact.compare(src, impact.random_ops(g, seed=p["seed"], **kw))
        for s in r["strategies"]:
            t = Counter(s["total"])
            n = t["完好"] + t["悬空"] + t["错挂"]
            rows.append([nm, s["name"], s["kind"], n, t["完好"], t["悬空"], t["错挂"], pct(t["完好"], n), s["confirmations"]])
            ser[s["name"]].append(pct(t["完好"], n))
    w = [r for r in rows if r[0] == "重新生成"]
    return dict(tables=[dict(title="绑定去向（已扣除概念本身被删除的绑定）", cols=["更新幅度", "策略", "性质", "有效绑定", "完好", "悬空", "错挂", "完好率 %", "需人工确认"], rows=rows)],
                charts=[_bar("绑定完好率", [l[0] for l in levels], list(ser.items()))],
                conclusion=["若平台不做重挂，全量替换会让知识点上的绑定全部悬空，与改动大小无关：根因是 ID 重新生成，而非内容变化。",
                            f"按名称延续（无论平台重挂还是同名复用 ID）在「重新生成」幅度下保留 {w[1][7]}%，另有 {w[1][6]} 条错挂到已换义的同名节点，且不会报错。",
                            f"定义感知映射保留 {w[3][7]}%，错挂 {w[3][6]} 条。定义改得越多，自动映射越没有把握；若把拿不准的 {w[4][8]} 项交给人确认，保留率升至 {w[4][7]}%。"],
                caveats=["原平台知识图谱重复写回后的真实行为未验证（U09），「残留」与「同名重挂」是两种并列假设。", "编辑比例与改写强度为本项目设定。", "各策略「有效绑定」略有差异：概念已被换掉、但绑定仍落在同名新节点上的，计为错挂；找不到任何节点的，计为概念已删除，不进分母。"])


# ---------------------------------------------------------------- X4
def x4(lab, p):
    """粒度：知识点有多细，题目与资源就需要多细"""
    from .seed import full
    c, _ = full()
    T = [n for n in rt.study_tree(c) if n["level"] >= 3]
    own = {r["id"] for r in c.q("SELECT id FROM question WHERE origin='平台真实题'")}
    ql = defaultdict(set)
    for r in c.q("SELECT question_id q,label_uid u FROM question_label"):
        ql[r["u"]].add(r["q"])
    pk = defaultdict(set)
    for r in c.q("SELECT kp_id k,problem_id p FROM problem_kp"):
        pk[r["k"]].add(r["p"])
    par = {n["node_id"]: n["parent_id"] for n in rt.study_tree(c)}
    cover = {}
    for pool, flt in (("30 道真实题", lambda s: s & own), ("加 176 道派生题", lambda s: s)):
        ex = {n["node_id"] for n in T if flt(ql[n["node_id"]])}
        sub = set()
        for i in ex:
            while i in par:
                sub.add(i)
                i = par[i]
        pb = {n["node_id"] for n in T if any(flt(ql[q]) for q in pk[n["node_id"]])} | sub
        up = set(ex)
        for n in T:
            i = par[n["node_id"]]
            if i in ex and c.val("SELECT level FROM node WHERE node_id=?", i) >= 3:
                up.add(n["node_id"])
        ids = {n["node_id"] for n in T}
        cover[pool] = [len(ex & ids), len(sub & ids), len(up & ids), len(pb & ids)]
    N_ = len(T)
    # 资源粒度：同一知识点，不同定位粒度下学习者需要翻阅的教材字数
    ps, F = corpus.paras(), corpus.kg_flat()
    L = [0]
    for q in ps:
        L.append(L[-1] + len(q["text"].strip()))
    span = lambda a, b: L[b] - L[a - 1]
    page_chars = Counter()
    for q in ps[214:3894]:
        page_chars[q["page"]] += len(q["text"].strip())
    res = defaultdict(list)
    for k in F.values():
        if k["depth"] < 2 or not k["sources"]:
            continue
        P = sorted({s["para"] for s in k["sources"]})
        need = sum(len(ps[i - 1]["text"].strip()) for i in P)
        for nm, lv in (("整章", 1), ("节", 2), ("小节", 3)):
            u = {(s["start"], s["end"]) for i in P if (s := corpus.section_of(i, lv))}
            res[nm].append((sum(span(a, b) for a, b in u), need))
        res["页段"].append((sum(page_chars[g] for g in {ps[i - 1]["page"] for i in P}), need))
        res["引文段落 ±1"].append((sum(len(ps[j - 1]["text"].strip()) for j in {j for i in P for j in (i - 1, i, i + 1) if 215 <= j < 3895}), need))
    rr = [[k, len(v), round(st.median(a for a, _ in v)), round(100 * st.median(b / a for a, b in v if a), 1)] for k, v in res.items()]
    modes = ["精确标签（基线）", "向下汇总子树", "向上借用父节点", "再借道问题图谱"]
    a, b = cover["30 道真实题"], cover["加 176 道派生题"]
    return dict(tables=[dict(title=f"能抽到至少 1 题的知识点（共 {N_} 个）", cols=["题池"] + modes, rows=[[k] + v for k, v in cover.items()]),
                        dict(title="同一知识点在不同定位粒度下需翻阅的教材量", cols=["定位粒度", "知识点数", "需读字数（中位）", "其中直接依据占比 %（中位）"], rows=rr)],
                charts=[_bar("知识点可练习率", modes, [(k, [pct(x, N_) for x in v]) for k, v in cover.items()]), _bar("需翻阅字数（中位）", [r[0] for r in rr], [("字数", [r[2] for r in rr])], unit="字", horizontal=True)],
                conclusion=[f"30 道真实题只直接覆盖 {a[0]}/{N_} 个知识点（{pct(a[0], N_)}%）。图谱越细，精确标签匹配越容易落空。",
                            f"加入派生题后精确覆盖达到 {pct(b[0], N_)}%：问题图谱每题平均关联约 5 个知识点，天然是「一题多点」。",
                            f"运行时再经问题图谱找题，只比子树汇总多覆盖 {b[3] - b[1]} 个知识点。问题图谱的价值主要在建设阶段（作为出题来源），而非运行时跳转。",
                            f"从整章缩到页段，需翻阅量由 {rr[0][2]} 字降到 {rr[3][2]} 字。节点入口是否带上定位参数，决定学习者面对的是前者还是后者。"],
                caveats=["资源粒度用教材原文与星光真实引文段号计算，不含图片；一级、二级节点（章与模块）未计入分母。", "「向下汇总子树」指点击上位节点时可用其后代的题目。"])


# ---------------------------------------------------------------- X5 消融
CUTS = {"完整": [], "去掉语义边（先修/相关/同义）": ["sem"], "去掉包含层级": ["bh"], "只留标签，删除整张知识图谱": ["kg_nodes"], "删除知识图谱及其标签": ["kg_nodes", "kp_labels"], "删除问题图谱及其标签": ["pg"], "删除能力图谱": ["cg"]}


def cut(c, what):
    g1 = c.gid(1)
    if "sem" in what:
        c.x("DELETE FROM edge WHERE graph_id=? AND en IN('xx','xg','ty')", g1)
    if "bh" in what:
        c.x("DELETE FROM edge WHERE graph_id=? AND en='bh'", g1)
        c.x("UPDATE node SET parent_id='0' WHERE graph_id=?", g1)
    if "kg_nodes" in what:
        ids = "SELECT node_id FROM node WHERE graph_id='%s'" % g1
        c.x(f"DELETE FROM node_prop WHERE node_id IN ({ids})")
        c.x(f"DELETE FROM node_source WHERE node_id IN ({ids})")
        c.x(f"DELETE FROM problem_kp WHERE kp_id IN ({ids})")
        c.x(f"DELETE FROM ability_rel WHERE kind='kp' AND target_id IN ({ids})")
        c.x("DELETE FROM edge WHERE graph_id=?", g1)
        c.x("DELETE FROM node WHERE graph_id=?", g1)
    if "kp_labels" in what:
        for t in ("question_label", "resource_label", "section", "activity", "mastery"):
            c.x(f"DELETE FROM {t} WHERE label_uid IN (SELECT uid FROM label WHERE type=1)")
        c.x("DELETE FROM label WHERE type=1")
    if "pg" in what:
        c.x("DELETE FROM problem_kp")
        c.x("DELETE FROM question_label WHERE label_uid IN (SELECT uid FROM label WHERE type=2)")
        c.x("DELETE FROM label WHERE type=2")
        c.x("DELETE FROM edge WHERE graph_id=?", c.gid(2))
        c.x("DELETE FROM node WHERE graph_id=?", c.gid(2))
        c.x("DELETE FROM ability_rel WHERE kind='pb'")
    if "cg" in what:
        c.x("DELETE FROM ability_rel")
        c.x("DELETE FROM node WHERE graph_id=?", c.gid(3))
        c.x("DELETE FROM label WHERE type=3")
    c.commit()


def probes():
    """(功能, 性质, 函数)。函数返回可比较的结果；与完整状态逐知识点比对。"""
    ids = lambda L: sorted(x["id"] if isinstance(x, dict) else x for x in L)

    def tree_pos(c, u):
        T = [n["node_id"] for n in rt.study_tree(c)]
        return T[T.index(u) + 1] if u in T and T.index(u) + 1 < len(T) else None
    return [
        ("题库按知识点筛题", "基线", lambda c, u: ids(rt.draw(c, u, 9999))),
        ("按知识点找资源与页段", "基线", lambda c, u: [(r["resource_id"], r["start"], r["end"]) for r in c.q("SELECT resource_id,start,end FROM section WHERE label_uid=? ORDER BY 1,2", u)]),
        ("点击节点进入活动", "基线", lambda c, u: ids(rt.click_node(c, u)["card"]["practiceArray"] or [])),
        ("智能组卷", "基线", lambda c, u: rt.draw(c, u, 3, "exact", 7)),
        ("掌握率计算", "基线", lambda c, u: c.val("SELECT value FROM mastery WHERE label_uid=? AND student='s1'", u)),
        ("题库左侧知识点树", "基线", lambda c, u: c.val("SELECT parent_id FROM node WHERE node_id=?", u)),
        ("下一知识点", "基线", tree_pos),
        ("AI 讲解提示词（仅名称）", "基线", lambda c, u: rt.ai_context(c, u)["prompt"]),
        ("画布邻居展示", "基线", lambda c, u: sorted((n["node_id"], n["en"]) for n in rt.neighbors(c, u))),
        ("子树扩展抽题", "创新", lambda c, u: ids(rt.draw(c, u, 9999, "subtree"))),
        ("经问题图谱扩题", "创新", lambda c, u: ids(rt.draw(c, u, 9999, "problem"))),
        ("先修回溯诊断", "创新", lambda c, u: sorted(x[0] for x in rt.prereq(c, u))),
        ("AI 上下文（属性+先修+引文）", "创新", lambda c, u: rt.ai_context(c, u, "graph")["prompt"]),
        ("从知识点进入问题链", "创新", lambda c, u: ids(r["problem_id"] for r in c.q("SELECT problem_id FROM problem_kp WHERE kp_id=?", u))),
        ("该知识点支撑哪些能力", "创新", lambda c, u: ids(r["ability_id"] for r in c.q("SELECT ability_id FROM ability_rel WHERE kind='kp' AND target_id=?", u))),
    ]


def with_answers(c, seed=1, day=2):
    """给 s1 造一批作答，让掌握率有值（虚构数据，仅用于功能探针）。"""
    rng = random.Random(seed)
    Q = [r["id"] for r in c.q("SELECT id FROM question")]
    for _ in range(day):
        rt.submit(c, "s1", [(q, rng.random() > .4) for q in rng.sample(Q, len(Q) // 2)])
        rt.next_day(c)
    return c


def x5(lab, p):
    """消融：去掉知识图谱，哪些功能真的受影响"""
    from .seed import full
    c, _ = full()
    with_answers(c, p["seed"])
    U = [n["node_id"] for n in rt.study_tree(c)]
    U = random.Random(p["seed"]).sample(U, int(p["n"]))
    # 保证样本里包含已发布活动的节点
    U = list(dict.fromkeys(U + [c.names(1)["深度优先搜索"], c.names(1)["图的遍历"]]))
    PR = probes()
    ref = {n: [f(c, u) for u in U] for n, _, f in PR}
    blank = lambda v: v in (None, [], "", 0)
    rows = {n: [n, k] for n, k, _ in PR}
    for cn, what in list(CUTS.items())[1:]:
        d = c.clone()
        cut(d, what)
        for n, k, f in PR:
            ne = ok = 0
            for u, r in zip(U, ref[n]):
                if blank(r):
                    continue
                ne += 1
                v = f(d, u)
                ok += v == r
            rows[n].append(pct(ok, ne) if ne else None)
    cols = ["功能", "性质"] + list(CUTS)[1:]
    R_ = list(rows.values())
    base = [r for r in R_ if r[1] == "基线"]
    keep_sem = [r[0] for r in base if r[2] == 100]
    hit_sem = [r[0] for r in base if r[2] is not None and r[2] < 100]
    dead = [r[0] for r in base if r[5] is not None and r[5] < 50]
    alive4 = [r[0] for r in base if r[4] == 100]
    return dict(tables=[dict(title="功能输出与完整状态一致的比例 %（仅统计原本有输出的知识点）", cols=cols, rows=R_, heat=True)],
                charts=[],
                conclusion=[f"基线的 {len(base)} 项功能中，删除全部 560 条语义边后有 {len(keep_sem)} 项输出一字不变，只影响：{'、'.join(hit_sem)}。",
                            f"只删图、保留标签时，仍完全正常的有：{'、'.join(alive4)}。这说明这些功能依赖的是标签，不是图。",
                            f"连标签一起删除后，{len(dead)} 项基线功能失效：{'、'.join(dead)}。所以知识图谱的实际价值首先是「提供受控的标签词表」。",
                            "先修边只有在创新功能（先修回溯、图谱增强上下文）里才产生作用。原平台存了边，却几乎没有消费者。"],
                caveats=["结论针对本系统按证据复现的功能范围；原平台后端是否在别处读取图边，仍以 E04、E05、E07 的在线验证为准。", "作答数据为虚构，只用来让掌握率这一项有值。"])


# ---------------------------------------------------------------- X6 先修
def x6(lab, p):
    """先修边值多少：不同依赖强度下的学习路径对照（模拟）"""
    F, ch = corpus.kg_flat(), p["chapter"]
    V = [k for k, n in F.items() if n["chapter"] == ch and n["depth"] >= 2]
    ix = {k: i for i, k in enumerate(V)}
    E = [(ix[a], ix[b]) for a, e, b in corpus.sem() if e == "先修" and a in ix and b in ix]
    pre = defaultdict(list)
    for a, b in E:
        pre[b].append(a)
    rng0 = random.Random(p["seed"])
    fake = defaultdict(list)          # 安慰剂：保持边数与入度，随机打乱来源（仍保证无环）
    for b, L in pre.items():
        for _ in L:
            if b:
                fake[b].append(rng0.randrange(b))
    B, S = int(p["budget"]), int(p["students"])
    lam = [0, .25, .5, .75, 1]
    names = ["随机", "教材顺序（T[R+1]）", "最薄弱优先（只看标签）", "先修回溯（真实边）", "先修回溯（打乱边）"]
    acc = {n: [] for n in names}

    def root(i, th, P, seen):
        for a in sorted(P[i], key=lambda a: th[a]):
            if a not in seen and th[a] < .6:
                seen.add(a)
                return root(a, th, P, seen)
        return i
    for l in lam:
        for nm in names:
            tot = []
            for s in range(S):
                r = random.Random(p["seed"] * 1000 + s)
                th = [min(1, max(0, r.gauss(.45, .2))) for _ in V]
                t0 = sum(th) / len(th)
                cur = 0
                for _ in range(B):
                    if nm == "随机":
                        i = r.randrange(len(V))
                    elif nm.startswith("教材"):
                        while cur < len(V) - 1 and th[cur] >= .8:
                            cur += 1
                        i = cur
                    else:
                        i = min(range(len(V)), key=lambda j: th[j])
                        if "先修" in nm:
                            i = root(i, th, pre if "真实" in nm else fake, {i})
                    ready = min([th[a] for a in pre[i]], default=1)
                    th[i] += (1 - th[i]) * .5 * ((1 - l) + l * ready)
                tot.append(sum(th) / len(th) - t0)
            acc[nm].append(round(100 * st.mean(tot), 2))
    d = [round(a - b, 2) for a, b in zip(acc[names[3]], acc[names[2]])]
    d2 = [round(a - b, 2) for a, b in zip(acc[names[3]], acc[names[4]])]
    return dict(tables=[dict(title=f"平均掌握度提升（百分点）：{ch}，{len(V)} 个知识点、{len(E)} 条章内先修边，{S} 名模拟学生，每人 {B} 步",
                             cols=["策略"] + [f"λ={x}" for x in lam], rows=[[n] + acc[n] for n in names])],
                charts=[_line("掌握度提升与先修依赖强度", [str(x) for x in lam], list(acc.items()), "百分点", "先修依赖强度 λ")],
                conclusion=[f"真实先修边相对「最薄弱优先」的净增益，随 λ 从 0 到 1 依次为 {'、'.join(map(str, d))} 百分点；相对打乱边的安慰剂为 {'、'.join(map(str, d2))} 百分点。",
                            ("增益随依赖强度上升，λ 足够大时先修边才有价值。" if d[-1] > max(d[0], 0) + .1 else "在该设定下，即使依赖很强，先修边带来的增益也很有限。"),
                            "所以「平台没用先修边」是否构成缺陷，取决于学科内容的真实 λ，这只能由真实学生数据估计，模拟无法替代。"],
                caveats=["λ 是假设的「先修未掌握时学习效率打折」强度。学生、起点与学习增益全部为模拟，本实验不能证明先修边在真实课堂有效。"])


# ---------------------------------------------------------------- X7 掌握度口径
def x7(lab, p):
    """掌握度口径：「最近 3 次任务平均」与其他算法"""
    S, D, k = int(p["students"]), 30, int(p["questions"])
    M = ["最近 3 次平均（基线，次日更新）", "最近 1 次", "历史总平均", "指数加权 α=0.4", "贝叶斯知识追踪 BKT"]
    err, lag, jit = defaultdict(list), defaultdict(list), defaultdict(list)
    curve = defaultdict(lambda: [0.0] * D)
    for s in range(S):
        r = random.Random(p["seed"] * 999 + s)
        jump = r.randint(8, 16)
        lo, hi = r.uniform(.1, .4), r.uniform(.75, .95)
        hist, ew, L, prev = [], None, .3, {m: None for m in M}
        shown = {m: None for m in M}
        reached = {}
        for d in range(D):
            truth = lo if d < jump else hi
            if d % 2 == 0:
                x = sum(r.random() < truth for _ in range(k)) / k
                hist.append(x)
                ew = x if ew is None else .6 * ew + .4 * x
                g, sl, T = .15, .1, .08
                for _ in range(round(x * k)):
                    L = L * (1 - sl) / (L * (1 - sl) + (1 - L) * g)
                for _ in range(k - round(x * k)):
                    L = L * sl / (L * sl + (1 - L) * (1 - g))
                L = L + (1 - L) * T
            now = {M[1]: hist[-1], M[2]: st.mean(hist), M[3]: ew, M[4]: L * .9 + (1 - L) * .15}
            est = {**now, M[0]: shown[M[0]]}      # 基线当天看到的是昨日批处理值
            for m in M:
                e = est[m]
                if e is None:
                    continue
                err[m].append((e - truth) ** 2)
                curve[m][d] += e / S
                if prev[m] is not None and d not in range(jump, jump + 6):
                    jit[m].append(abs(e - prev[m]))
                prev[m] = e
                if d >= jump and m not in reached and e >= (lo + hi) / 2:
                    reached[m] = d - jump
            curve["真实水平"][d] += truth / S
            shown[M[0]] = st.mean(hist[-3:])
        for m in M:
            lag[m].append(reached.get(m, D - jump))
    rows = [[m, round(st.mean(err[m]) ** .5 * 100, 1), round(st.mean(lag[m]), 1), round(100 * st.mean(jit[m]), 1)] for m in M]
    best = min(rows, key=lambda r: r[1])
    return dict(tables=[dict(title=f"{S} 名模拟学生，每 2 天一次任务，每次每知识点 {k} 题", cols=["口径", "均方根误差（百分点）", "真实进步后跟上所需天数", "平稳期日均抖动（百分点）"], rows=rows)],
                charts=[_line("估计值与真实水平（学生平均）", [str(i + 1) for i in range(D)], [(m, [round(100 * v, 1) if v else None for v in curve[m]]) for m in ["真实水平", M[0], M[2], M[4]]], "%", "第几天")],
                conclusion=[f"基线口径误差 {rows[0][1]}，跟上真实进步平均需要 {rows[0][2]} 天；历史总平均要 {rows[2][2]} 天。滑动窗口的意义是能「忘掉」早期失败。",
                            f"本设定下误差最小的是「{best[0]}」（{best[1]}）。",
                            f"每次每个知识点只抽 {k} 题时，单次得分率粒度为 {round(100 / k)} 个百分点，仅凭运气就会跨越 50 与 90 两条档位线。平台默认每知识点抽 2 题，档位波动不宜解读为学习变化。"],
                caveats=["学生为模拟：掌握水平在第 8–16 天间一次性跃升。BKT 参数未经真实数据拟合。", "基线中「次日更新」与「3 次任务」来自官方文案，实际计算未验证。"])


# ---------------------------------------------------------------- X8 检索
def x8(lab, p):
    """图谱上下文能否帮 AI 找到正确的教材依据"""
    F = corpus.kg_flat()
    nb = defaultdict(list)
    for a, e, b in corpus.sem():
        nb[a].append(b)
        nb[b].append(a)
    V = {"仅节点名（基线）": lambda n: n["name"], "名称＋章名": lambda n: n["name"] + " " + n["chapter"][3:],
         "名称＋上级节点": lambda n: n["name"] + " " + (n["parent"] or ""), "名称＋语义邻居": lambda n: " ".join([n["name"]] + nb[n["name"]]),
         "名称＋定义（上界，含泄漏）": lambda n: n["name"] + " " + n["desc"]}
    sec = {corpus.norm(re.sub(r"^[\d.]+\s*", "", s["title"])): (s["start"], s["end"]) for s in corpus.sections() if s["level"] == 2}
    chs = {c["nodeName"]: (s["start"], s["end"]) for c, s in zip(corpus.kg()["nodeList"], [s for s in corpus.sections() if s["level"] == 1])}
    scope = {"仅节点名，限定在所属章内检索": lambda n: chs[n["chapter"]], "仅节点名，限定在所属模块（节）内检索": lambda n: sec.get(corpus.norm(n["module"]), chs[n["chapter"]])}
    order = ["仅节点名（基线）", "名称＋章名", "名称＋上级节点", "名称＋语义邻居", *scope, "名称＋定义（上界，含泄漏）"]
    V.update({k: (lambda n: n["name"]) for k in scope})
    K = [n for n in F.values() if n["depth"] >= 2 and n["sources"]]
    cnt = Counter()
    for n in K:
        core = corpus.norm(re.sub(r"（.*?）", "", n["name"]))
        n["short"] = len(core) <= 3
    rows, ser = [], []
    for v in order:
        f = V[v]
        h1 = h5 = mrr = s5 = sn = 0
        for n in K:
            gold = {s["para"] for s in n["sources"]}
            hit = [i for i, _ in retrieval.search(f(n), 10, scope[v](n) if v in scope else None)]
            r = next((j for j, i in enumerate(hit, 1) if i in gold), None)
            h1 += r == 1
            h5 += bool(r and r <= 5)
            mrr += 1 / r if r else 0
            if n["short"]:
                sn += 1
                s5 += bool(r and r <= 5)
        rows.append([v, len(K), pct(h1, len(K)), pct(h5, len(K)), round(mrr / len(K), 3), pct(s5, sn)])
        cnt[v] = sn
    txt, sc = max(rows[1:4], key=lambda r: r[3]), max(rows[4:6], key=lambda r: r[3])
    d = lambda r: f"{rows[0][3]}% → {r[3]}%（{r[3] - rows[0][3]:+.1f}）"
    return dict(tables=[dict(title="以星光真实引文段号为标准答案", cols=["查询构造", "知识点数", "首位命中 %", "前 5 命中 %", "平均倒数排名", f"短名称（≤3 字，{sn} 个）前 5 命中 %"], rows=rows)],
                charts=[_bar("前 5 段内找到真实依据的比例", [r[0] for r in rows], [("前 5 命中", [r[3] for r in rows])], horizontal=True)],
                conclusion=[f"只给节点名时，{pct(100 - rows[0][3], 100)}% 的知识点在前 5 段里找不到星光所引用的教材依据。",
                            f"把图谱信息拼进查询文字" + ("并无帮助，反而稀释了关键词" if txt[3] <= rows[0][3] else "略有帮助") + f"：其中最好的「{txt[0]}」为 {d(txt)}。",
                            f"把图谱层级用作检索范围则有效：「{sc[0]}」为 {d(sc)}。图谱在此的作用是缩小范围，而非补充词语。",
                            f"直接给出节点定义可达 {rows[-1][3]}%。定义本由这些段落改写而来，因此是上界；这恰好说明「把已建好的节点属性传给 AI」比「让 AI 再检索一次」更可靠。"],
                caveats=["检索器为 BM25 字符二元组，未使用向量模型；绝对数值会随检索器变化，应关注相对差异。", "未命中不代表检索到的段落无用，只表示不是星光所引用的那一段。"])


# ---------------------------------------------------------------- X9 三图谱
def x9(lab, p):
    """三种图谱各自提供了什么别处没有的信息"""
    F, P, C = corpus.kg_flat(), corpus.problems(), corpus.cg()["nodes"]
    K = {k for k, n in F.items() if n["depth"] >= 2}
    adj = {frozenset((a, b)) for a, _, b in corpus.sem()} | {frozenset((n["name"], n["parent"])) for n in F.values() if n["parent"]}
    sib = lambda a, b: F[a]["parent"] == F[b]["parent"]

    def pairs(groups):
        s = set()
        for g in groups:
            g = sorted(set(g) & K)
            s |= {frozenset((a, b)) for i, a in enumerate(g) for b in g[i + 1:]}
        return s
    pgp = pairs(q["knowledge"] for q in P.values() if q["level"] == 3)
    L3 = [n for n in C if n["level"] == 3]
    cgp = pairs([k["name"] for k in n["knowledge"]] for n in L3)

    def split(s):
        c = Counter()
        for f in s:
            a, b = tuple(f)
            c["图中直接相连" if f in adj else "同父但未相连" if sib(a, b) else "同模块" if F[a]["module"] == F[b]["module"] else "跨模块"] += 1
        return c
    a, b = split(pgp), split(cgp)
    cats = ["图中直接相连", "同父但未相连", "同模块", "跨模块"]
    xmod = lambda ks: len({F[k]["module"] for k in ks if F[k]["depth"] >= 1}) > 1
    xch = lambda ks: len({F[k]["chapter"] for k in ks}) > 1
    g = [["问题：课程全局层", 28], ["问题：单元综合层", 70], ["问题：知识点应用层", 176]]
    rows = []
    for i, (n, _) in enumerate(g, 1):
        q = [x["knowledge"] for x in P.values() if x["level"] == i]
        rows.append([n, len(q), round(st.mean(map(len, q)), 1), pct(sum(map(xmod, q)), len(q)), pct(sum(map(xch, q)), len(q))])
    q = [[k["name"] for k in n["knowledge"]] for n in L3]
    rows.append(["能力点", len(q), round(st.mean(map(len, q)), 1), pct(sum(map(xmod, q)), len(q)), pct(sum(map(xch, q)), len(q))])
    pk = {k for x in P.values() for k in x["knowledge"]}
    ck = {k["name"] for n in L3 for k in n["knowledge"]}
    opt = ["第八章 动态存储管理", "第十一章 外部排序", "第十二章 文件"]
    optm = {"回溯法与树的遍历", "树的计数"}
    core = {k for k in K if F[k]["chapter"] not in opt and F[k]["module"] not in optm}
    cov = [["全部知识点", len(K), pct(len(pk & K), len(K)), pct(len(ck & K), len(K))], ["必讲范围", len(core), pct(len(pk & core), len(core)), pct(len(ck & core), len(core))],
           ["大纲列为选讲/自学", len(K - core), pct(len(pk & (K - core)), len(K - core)), pct(len(ck & (K - core)), len(K - core))]]
    un = sum(set(x["knowledge"]) == set().union(*[P[c]["knowledge"] for c in x["children"]]) for x in P.values() if x["level"] == 1)
    new = len(pgp) - a["图中直接相连"]
    return dict(tables=[dict(title="一个问题 / 能力点把多少知识点组织在一起", cols=["单元", "数量", "平均知识点数", "跨模块 %", "跨章 %"], rows=rows),
                        dict(title="同时出现的知识点对，在知识图谱里处于什么关系", cols=["来源", "知识点对"] + cats, rows=[["问题图谱（应用层）", len(pgp)] + [a[c] for c in cats], ["能力图谱（能力点）", len(cgp)] + [b[c] for c in cats]]),
                        dict(title="覆盖率按教学范围拆开", cols=["范围", "知识点", "问题图谱覆盖 %", "能力图谱覆盖 %"], rows=cov)],
                charts=[_bar("知识点对的来源构成", cats, [("问题图谱", [pct(a[c], len(pgp)) for c in cats]), ("能力图谱", [pct(b[c], len(cgp)) for c in cats])])],
                conclusion=[f"知识图谱回答「有什么、谁包含谁」；问题图谱回答「哪些知识要一起用」。应用层问题产生 {len(pgp)} 对共现，其中 {new} 对（{pct(new, len(pgp))}%）在知识图谱里并不直接相连。",
                            f"能力图谱回答「学到什么程度、为了什么」。能力点跨模块比例为 {rows[3][3]}%，远高于应用层问题的 {rows[2][3]}%：它按教学目标横切章节树。",
                            f"自检文案称能力图谱只覆盖 32%（参考 ≥50%）。按大纲拆开后，必讲范围为 {cov[1][3]}%，选讲范围仅 {cov[2][3]}%。低覆盖有一部分是范围取舍，而非质量缺陷。",
                            f"课程全局层 {un}/28 题的知识点集合恰等于其下层问题的并集，说明上层关联更像自下而上汇总，不含独立信息。"],
                caveats=["「选讲/自学」范围取自课程章节.json 的 syllabus.scope。", "共现只表示被同一问题或能力点引用，不等于存在认知依赖。"])


SPEC = {
    "X1": (x1, "跨平台保真：分解关系真的丢了吗", "问题图谱经 5 列 xlsx 进入小雅后，什么能还原、什么不能", {}),
    "X2": (x2, "静默丢弃：「导入成功」有多可信", "向模板注入填写错误，比较基线与可报告、可修复的导入器", {"seed": 7}),
    "X3": (x3, "更新影响：重建图谱后绑定去哪了", "三种更新幅度 × 五种写回策略，逐条核对绑定去向", {"seed": 7}),
    "X4": (x4, "粒度对齐：题目与资源要多细", "精确标签、子树汇总与问题图谱桥接的可练习率；教材定位粒度的阅读量", {}),
    "X5": (x5, "消融：去掉图谱后什么会坏", "真实删除数据后，逐知识点比较 15 项功能的输出", {"n": 200, "seed": 3}),
    "X6": (x6, "先修边的价值取决于什么", "在不同依赖强度下比较五种学习路径策略（模拟）", {"chapter": "第七章 图", "students": 60, "budget": 60, "seed": 1}),
    "X7": (x7, "掌握度口径：「最近 3 次」好不好", "与四种常见口径比较误差、滞后与抖动（模拟）", {"students": 300, "questions": 2, "seed": 1}),
    "X8": (x8, "图谱能否帮 AI 找到依据", "以 866 个知识点的真实引文为标准答案，比较查询构造方式", {}),
    "X9": (x9, "为什么要三种图谱", "量化问题图谱、能力图谱相对知识图谱的信息增量", {}),
}


def run(lab, key, params=None, save=True):
    f, title, sub, dft = SPEC[key]
    p = dict(dft)
    for k, v in (params or {}).items():
        if k in dft:
            p[k] = type(dft[k])(v)
    lim = {"n": (20, 946), "students": (5, 1000), "budget": (5, 200), "questions": (1, 20)}
    for k, (a, b) in lim.items():
        if k in p:
            p[k] = max(a, min(b, p[k]))
    t = dt.datetime.now()
    r = f(lab, p)
    r.update(key=key, title=title, sub=sub, params=p, at=t.isoformat(timespec="seconds"), ms=int((dt.datetime.now() - t).total_seconds() * 1000))
    if save:
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / f"{key}_{t:%Y%m%d-%H%M%S}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    return r


_ = export_pg
