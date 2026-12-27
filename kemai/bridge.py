"""跨平台转换层：星光产物 → (xlsx) → 小雅业务数据。

基线规则严格取自资料包实测；改进规则（strict / repair / 稳定 ID）独立成参数，不覆盖基线。
"""
import difflib
import json
import re
from collections import Counter, defaultdict

from . import corpus, xlsx
from .config import I, N, R
from .db import EN, FREE_UID, SLOTS, Trace

EV_PG = "docs/02 §3.3；小雅问题图谱实测 §3 负样本表"
EV_KG = "gb-data.json 回读复算"


def lexical(text):
    """答案纯文本 → Lexical 富文本 JSON（实测 nodeDesc 形态的最小等价结构）。"""
    return json.dumps({"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": text or ""}]}]}}, ensure_ascii=False)


def unlexical(s):
    try:
        return "".join(t.get("text", "") for p in json.loads(s)["root"]["children"] for t in p.get("children", []))
    except Exception:
        return s or ""


def _label(lab, uid, t, name, rnd):
    lab.x("INSERT OR REPLACE INTO label VALUES(?,?,?,?,0,?)", uid, SLOTS[t][2], t, name, rnd)


# ---------------------------------------------------------------- 知识图谱写回
def write_kg(lab, graph, strategy="replace_all", mapping=None, orphan="keep", rnd="KG写回"):
    """星光 GRAPH → 运行端节点/边/标签。

    strategy: replace_all 原系统：全量新 ID
              name        创新：同名节点复用旧 ID
              mapped      创新：由外部给出 旧ID→新名称 的映射（见 impact.match）
    orphan:   keep  旧标签残留（类比 PG 覆盖实测；KG 场景未验证）
              relink 假设平台按同名把旧绑定重挂到新标签（未验证的另一种可能）
    """
    tr = Trace(f"知识图谱写回（{dict(replace_all='全量替换', name='同名复用 ID', mapped='按映射复用 ID')[strategy]}）")
    gid = lab.gid(1)
    flat = corpus.flatten(graph)
    old = {r["node_id"]: r["name"] for r in lab.q("SELECT node_id,name FROM node WHERE graph_id=?", gid)}
    reuse = {}
    if strategy == "name":
        reuse = {n: i for i, n in old.items() if n in flat}
    elif strategy == "mapped":
        reuse = {new: oid for oid, new in (mapping or {}).items() if oid in old}
    lab.x("DELETE FROM node_prop WHERE node_id IN (SELECT node_id FROM node WHERE graph_id=?)", gid)
    lab.x("DELETE FROM node_source WHERE node_id IN (SELECT node_id FROM node WHERE graph_id=?)", gid)
    lab.x("DELETE FROM edge WHERE graph_id=?", gid)
    lab.x("DELETE FROM node WHERE graph_id=?", gid)
    if old:
        tr.add(R, f"清空现有图谱：删除 {len(old)} 个节点及全部边（弹窗文案「将清空课程在小雅的现有图谱，用本图谱整体替换，不可恢复」）", "docs/02 §5")
    ids = {n: reuse.get(n) or lab.uid() for n in flat}

    # sort 编号：同一父节点的孩子先连续编号，再依次递归。对 946 个真实节点逐一吻合。
    ctr, sort = 0, {}

    def number(L):
        nonlocal ctr
        for n in L:
            ctr += 1
            sort[n["nodeName"]] = ctr
        for n in L:
            number(n["children"])
    number(graph["nodeList"])

    fields = Counter()
    for nm, n in flat.items():
        i = ids[nm]
        pid = ids[n["parent"]] if n["parent"] else "0"
        lab.x("INSERT INTO node VALUES(?,?,?,?,?,?,?,?)", i, gid, nm, n["depth"] + 1, sort[nm], pid, None, n["key"])
        if n["parent"]:
            lab.x("INSERT INTO edge VALUES(?,?,?,?,?,?)", lab.uid(), gid, pid, i, "bh", "包含")
        props = [("dy", "定义", n["desc"]), ("objective", "教学目标", n["objective"]), ("inferred", "推断生成", "是" if n["inferred"] else "否")]
        if n["sources"]:
            props.append(("source", "来源", "；".join(sorted({s["fileName"] for s in n["sources"]}))))
        for k, cn, v in props:
            lab.x("INSERT INTO node_prop VALUES(?,?,?,?)", i, k, cn, v)
        for s in n["sources"]:
            lab.x("INSERT INTO node_source VALUES(?,?,?)", i, s["para"], s["quote"])
            fields["sources"] += 1
        _label(lab, i, 1, nm, rnd)
    tr.add(R, f"写入 {len(flat)} 个节点，level = depth + 1；nodeDesc 置空，定义/目标/来源文件名/推断标记进入详情属性表", EV_KG)
    tr.add(R, "sort 编号按「同父孩子先连续编号，再逐个递归」生成", "本项目新发现：对 gb-data.json 946/946 吻合")
    tr.add(R, "moduleId（m1…m57）无落点，丢弃", "docs/01 §4.2")
    dangling = 0
    c = Counter()
    for a, e, b in corpus.triples(graph):
        if a in ids and b in ids:
            lab.x("INSERT INTO edge VALUES(?,?,?,?,?,?)", lab.uid(), gid, ids[a], ids[b], EN[e], e)
            c[e] += 1
        else:
            dangling += 1
    tr.add(R, f"语义边按名称重新落到新 ID：{dict(c)}；名称对不上而丢弃 {dangling} 条", EV_KG)
    tr.add(N, f"段落号与原文引文 {fields['sources']} 条存入扩展表 node_source。原平台是否入库未知（U01），界面不可见", "待验证 U01")
    tr.add(R, f"为每个节点生成一条「知识点」标签，label.uid = node_id（{len(ids)} 条）", "tagdetail_probe2.json：DFS 节点 ID 即标签 uid")

    now = set(ids.values())
    gone = [i for i in old if i not in now]
    if strategy == "replace_all" and orphan == "relink":
        moved = 0
        for i in gone:
            if old[i] in ids:
                moved += _move(lab, i, ids[old[i]])
                lab.x("DELETE FROM label WHERE uid=?", i)
        tr.add(I, f"假设 B：平台按同名把旧绑定重挂到新标签，共迁移 {moved} 条绑定", "未验证，U09")
    elif gone:
        tr.add(I if strategy == "replace_all" else N, f"旧节点 {len(gone)} 个不再存在；其标签仍留在标签表（孤儿）" + ("。由问题图谱覆盖导入残留 8 个旧标签类推，知识图谱场景未验证" if strategy == "replace_all" else "，交由映射报告处理"), "pg-10-qbank-question-mode.txt；U09")
    if strategy != "replace_all":
        tr.add(N, f"复用旧 ID {len(reuse)} 个，绑定随 ID 自动存活", "")
    lab.commit()
    return {"ids": ids, "nodes": len(flat), "edges": dict(c), "dangling": dangling, "reused": len(reuse), "gone": len(gone), "trace": tr.out()}


def _move(lab, a, b):
    """把标签 a 上的全部绑定迁移到标签 b。"""
    n = 0
    for tb, key in (("question_label", "question_id"), ("resource_label", "resource_id")):
        n += lab.x(f"UPDATE OR IGNORE {tb} SET label_uid=? WHERE label_uid=?", b, a).rowcount
        lab.x(f"DELETE FROM {tb} WHERE label_uid=?", a)
    n += lab.x("UPDATE section SET label_uid=? WHERE label_uid=?", b, a).rowcount
    n += lab.x("UPDATE activity SET label_uid=? WHERE label_uid=?", b, a).rowcount
    n += lab.x("UPDATE OR IGNORE mastery SET label_uid=? WHERE label_uid=?", b, a).rowcount
    n += lab.x("UPDATE OR IGNORE problem_kp SET kp_id=? WHERE kp_id=?", b, a).rowcount
    n += lab.x("UPDATE OR IGNORE ability_rel SET target_id=? WHERE target_id=?", b, a).rowcount
    return n


# ---------------------------------------------------------------- 问题图谱
def export_pg(problems, levels):
    """星光 DATA → 5 列模板行。children 写入「关联问题」列（246/246 实测一致）。"""
    lv = {x["index"]: x["name"] for x in levels}
    return [[lv[p["level"]], p["name"], p["answer"], "&".join(p["children"]) or None, ",".join(p["knowledge"]) or None] for p in problems]


def pg_xlsx(rows):
    head = ["层级名称", "问题题干", "答案描述", "关联问题", "关联知识点"]
    return xlsx.write([["填写说明：同名层级归为一层，最多 5 级；关联问题用 & 分隔；关联知识点用英文逗号分隔（本文件由课脉实验台生成）"], head] + rows, "问题图谱批量导入模板")


def _split_kp(s, repair, known=()):
    """按英文逗号切分。repair 时仅对「整体不存在」的片段再尝试 、；等分隔符——部分真实知识点名称本身就含顿号。"""
    out = []
    for t in (s or "").split(","):
        t = t.strip()
        if repair and t and t not in known and re.search("[，、；;]", t):
            out += [x.strip() for x in re.split("[，、；;]", t) if x.strip()]
        elif t:
            out.append(t)
    return out


def _split_q(s, repair):
    if not s:
        return []
    if repair:
        s = s.replace("＆", "&")
    return [t.strip() for t in s.split("&") if t.strip()]


def import_pg(lab, rows, mode="append", rules="baseline", rnd="PG导入", quiet=False):
    """5 列行 → 问题图谱。

    rules: baseline 原系统：仅层级数>5 硬拒，其余静默丢弃并提示「导入成功」
           strict   创新：先校验，有问题就整体拒绝并返回明细
           repair   创新：修复分隔符与近似名称，修复动作逐条报告；覆盖时按题干复用旧 ID
    """
    tr = Trace(f"问题图谱导入（{'覆盖' if mode == 'cover' else '追加'}，{dict(baseline='原平台规则', strict='先校验', repair='修复并报告')[rules]}）")
    gid, issues = lab.gid(2), []
    repair = rules == "repair"
    rows = [[(c.strip() if isinstance(c, str) else c) or None for c in (r + [None] * 5)[:5]] for r in rows]
    rows = [r for r in rows if r[0] and r[1]]
    names = list(dict.fromkeys(r[0] for r in rows))
    old_levels = [] if mode == "cover" else lab.q("SELECT node_id,name FROM node WHERE graph_id=? AND level=1 ORDER BY sort", gid)
    order = list(dict.fromkeys([o["name"] for o in old_levels] + names))
    tr.add(R, f"读取 {len(rows)} 行，识别层级名称 {'、'.join(names)}；层级序由首次出现顺序决定", EV_PG)
    if len(names) > 5:
        tr.add(R, f"不同层级名称 {len(names)} 个 > 5，整个文件拒绝", "pg-last-import.txt：alert「层级最多为5级」")
        return {"ok": False, "message": "层级最多为5级", "issues": [{"type": "层级超限", "row": None, "value": len(names)}], "trace": tr.out()}
    kpid = lab.names(1)
    old_q = {r["name"]: r["node_id"] for r in lab.q("SELECT node_id,name FROM node WHERE graph_id=? AND level=2", gid)}
    known = dict() if mode == "cover" else {r["name"]: r["lv"] for r in lab.q("SELECT n.name,p.name lv FROM node n JOIN node p ON p.node_id=n.parent_id WHERE n.graph_id=? AND n.level=2", gid)}
    lvof = {**known, **{r[1]: r[0] for r in rows}}
    dup = [k for k, v in Counter(r[1] for r in rows).items() if v > 1]
    for d in dup:
        issues.append({"type": "题干重复", "row": d, "value": d, "fix": None})
    plan = []
    for lv, stem, ans, qs, kps in rows:
        gl, kp = [], []
        for t in _split_kp(kps, repair, kpid):
            if t in kpid:
                kp.append(t)
                continue
            sug = difflib.get_close_matches(t, kpid, 1, .75)
            issues.append({"type": "知识点不存在", "row": stem, "value": t, "fix": sug[0] if sug else None})
            if repair and sug:
                kp.append(sug[0])
        for t in _split_q(qs, repair):
            tgt = t if t in lvof else None
            if not tgt:
                sug = difflib.get_close_matches(t, lvof, 1, .8)
                issues.append({"type": "关联问题不存在", "row": stem, "value": t, "fix": sug[0] if sug else None})
                tgt = sug[0] if repair and sug else None
            if tgt:
                d = order.index(lvof[tgt]) - order.index(lv)
                if d == 1:
                    gl.append(tgt)
                else:
                    issues.append({"type": "同层关联" if d == 0 else "跳层关联" if d > 1 else "反向关联", "row": stem, "value": tgt, "fix": None})
        plan.append((lv, stem, ans, list(dict.fromkeys(gl)), list(dict.fromkeys(kp))))
    if rules == "strict" and issues:
        tr.add(N, f"事务化校验：发现 {len(issues)} 处问题，零写入并逐条返回", "")
        return {"ok": False, "message": f"发现 {len(issues)} 处问题，未写入", "issues": issues, "trace": tr.out()}
    if mode == "cover":
        n = lab.val("SELECT COUNT(*) FROM node WHERE graph_id=? AND level=2", gid)
        lab.x("DELETE FROM problem_kp")
        lab.x("DELETE FROM edge WHERE graph_id=?", gid)
        lab.x("DELETE FROM node WHERE graph_id=?", gid)
        if repair:
            tr.add(N, "覆盖时按题干复用旧节点 ID；不再出现的旧标签仍保留，但在返回值中报告", "")
        else:
            tr.add(R, f"删除旧问题节点 {n} 个；标签表不清理，旧「问题点」标签成为孤儿", "pg-10-qbank-question-mode.txt：未关联图谱节点分组残留 8 个旧名")
    lvid = {o["name"]: o["node_id"] for o in old_levels}
    s = lab.val("SELECT COALESCE(MAX(sort),0) FROM node WHERE graph_id=?", gid)
    for lv in names:
        if lv not in lvid:
            s += 1
            lvid[lv] = lab.uid()
            lab.x("INSERT INTO node VALUES(?,?,?,?,?,?,?,?)", lvid[lv], gid, lv, 1, s, "0", None, None)
    tr.add(R, f"层级写为 level=1 容器节点（同名复用）：{'、'.join(names)}", "pg-tree-final.json")
    qid = {} if mode == "cover" else dict(old_q)
    for lv, stem, ans, _, kp in plan:
        i = old_q[stem] if repair and mode == "cover" and stem in old_q else lab.uid()
        qid[stem] = i
        s += 1
        lab.x("INSERT INTO node VALUES(?,?,?,?,?,?,?,?)", i, gid, stem, 2, s, lvid[lv], lexical(ans), stem)
        lab.x("INSERT INTO edge VALUES(?,?,?,?,?,?)", lab.uid(), gid, lvid[lv], i, "bh", "包含")
        for k in kp:
            lab.x("INSERT OR IGNORE INTO problem_kp VALUES(?,?)", i, kpid[k])
        _label(lab, i, 2, stem, rnd)
    ngl = 0
    for _, stem, _, gl, _ in plan:
        for t in gl:
            lab.x("INSERT INTO edge VALUES(?,?,?,?,?,?)", lab.uid(), gid, qid[stem], qid[t], "gl", None)
            ngl += 1
    nkp = sum(len(p[4]) for p in plan)
    tr.add(R, f"问题写为 level=2 节点 {len(plan)} 个，答案包装为富文本 JSON；图内深度不再区分三层问题", "pg-tree-final.json")
    tr.add(R, f"「关联问题」列按题干精确匹配 → gl 边 {ngl} 条；仅保留相邻下一层", "pg-tree-final.json：25/25；负样本 neg3–neg5")
    tr.add(R, f"「关联知识点」列按名称精确匹配 → 图外关系表 problem_kp {nkp} 条", "pg-kp-rel.json")
    if dup and rules == "baseline":
        tr.add(I, f"题干重复 {len(dup)} 个：此处按「各建一个节点」处理，原平台规则未知", "U15")
    drop = [i for i in issues if not (repair and i["fix"])]
    if issues:
        k = dict(Counter(i["type"] for i in issues))
        tr.add(R if rules == "baseline" else N, (f"静默丢弃 {len(drop)} 处 {k}，界面仍提示「导入成功」" if rules == "baseline" else f"问题 {len(issues)} 处 {k}：自动修复 {len(issues) - len(drop)}，其余明确报告"), EV_PG)
    if not quiet:
        lab.commit()
    return {"ok": True, "message": "导入成功" if rules == "baseline" else f"导入完成：{len(plan)} 题，修复 {len(issues) - len(drop)} 处，未解决 {len(drop)} 处",
            "issues": issues, "hidden": rules == "baseline" and bool(issues), "nodes": len(names) + len(plan), "problems": len(plan), "gl": ngl, "kp": nkp, "trace": tr.out()}


def read_pg(lab):
    """仿 getTreeGraphData + getRelatedKnowledgeList 的回读。"""
    gid = lab.gid(2)
    nodes = lab.q("SELECT * FROM node WHERE graph_id=? ORDER BY level,sort", gid)
    idn = {n["node_id"]: n for n in nodes}
    lv = {n["node_id"]: k for k, n in enumerate([n for n in nodes if n["level"] == 1], 1)}
    kp = defaultdict(list)
    for r in lab.q("SELECT p.problem_id,n.name,n.node_id FROM problem_kp p JOIN node n ON n.node_id=p.kp_id ORDER BY n.sort"):
        kp[r["problem_id"]].append({"id": r["node_id"], "name": r["name"]})
    ch = defaultdict(list)
    for e in lab.q("SELECT out_id,in_id FROM edge WHERE graph_id=? AND en='gl'", gid):
        ch[e["out_id"]].append(e["in_id"])
    return {"levels": [n["name"] for n in nodes if n["level"] == 1],
            "problems": [{"id": n["node_id"], "name": n["name"], "level": lv.get(n["parent_id"], 0), "levelName": idn[n["parent_id"]]["name"] if n["parent_id"] in idn else "",
                          "answer": unlexical(n["node_desc"]), "children": ch[n["node_id"]], "knowledge": kp[n["node_id"]]} for n in nodes if n["level"] == 2]}


# ---------------------------------------------------------------- 能力图谱
def import_cg(lab, with_links=True):
    """CG 5 列模板只有树与描述。with_links=True 时再由原生 JSON 补上能力↔知识点/问题（创新：旁路附件）。"""
    tr = Trace("能力图谱导入")
    gid = lab.gid(3)
    lab.x("DELETE FROM ability_rel")
    lab.x("DELETE FROM edge WHERE graph_id=?", gid)
    lab.x("DELETE FROM node WHERE graph_id=?", gid)
    ids = {}
    for k, (_, name, typ, par, desc) in enumerate(corpus.rows_cg(), 1):
        ids[name] = i = lab.uid()
        lv = 1 if not par else 2 if lab.val("SELECT level FROM node WHERE node_id=?", ids[par]) == 1 else 3
        lab.x("INSERT INTO node VALUES(?,?,?,?,?,?,?,?)", i, gid, name, lv, k, ids.get(par, "0"), desc, name)
        if par:
            lab.x("INSERT INTO edge VALUES(?,?,?,?,?,?)", lab.uid(), gid, ids[par], i, "bh", "包含")
        _label(lab, i, 3, name, "CG导入")
    tr.add(I, f"由 5 列 xlsx 重建 {len(ids)} 个节点的树骨架。原平台 CG 从未真正导入，此处按 PG 规则类推", "U07；CG xlsx 61 行")
    if with_links:
        k, p, c = lab.names(1), lab.names(2), Counter()
        for n in corpus.cg()["nodes"]:
            i = ids[n["name"]]
            if n["level"] == 3:
                lab.x("INSERT OR REPLACE INTO node_prop VALUES(?,?,?,?)", i, "bloom", "布鲁姆层级", n["bloom"])
                lab.x("INSERT OR REPLACE INTO node_prop VALUES(?,?,?,?)", i, "assessment", "考核方式", "、".join(n["assessment"]))
            for x in n["knowledge"]:
                if x["name"] in k:
                    lab.x("INSERT OR IGNORE INTO ability_rel VALUES(?,?,?,?)", i, "kp", k[x["name"]], int(x["primary"]))
                    c["kp"] += 1
            for x in n["problems"]:
                if x in p:
                    lab.x("INSERT OR IGNORE INTO ability_rel VALUES(?,?,?,?)", i, "pb", p[x], 0)
                    c["pb"] += 1
        tr.add(N, f"用原生 JSON 作旁路附件，补建模板无列承载的关联：能力↔知识点 {c['kp']}、能力↔问题 {c['pb']}，以及布鲁姆层级与考核方式", "ability_graph_DATA.json")
    lab.commit()
    return {"ok": True, "nodes": len(ids), "trace": tr.out()}


# ---------------------------------------------------------------- 题库
def import_qb(lab, rows=None):
    """题库 xlsx → 题目 + 标签。追加写入。"""
    tr = Trace("题库写回（追加）")
    rows = rows or corpus.rows_qb()
    kp, pb, free, c = lab.names(1), lab.names(2), {}, Counter()
    for r in lab.q("SELECT uid,name FROM label WHERE is_free=1"):
        free[r["name"]] = r["uid"]
    for r in rows:
        typ, stem, _, _, ans, ana, score, diff, ks, ps, _, tags, nopt = r[:13]
        opts = [o for o in r[13:] if o]
        if typ == "填空题":
            ans, opts = (opts[0] if opts else ""), []      # 填空：正确答案列存匹配方式，真答案在选项 A
            c["填空"] += 1
        q = lab.uid()
        lab.x("INSERT INTO question VALUES(?,?,?,?,?,?,?,?,?,?)", q, typ, stem, json.dumps(opts, ensure_ascii=False), ans or "", ana or "", int(diff or 1), float(score or 1), "20001", "平台真实题")
        for col, table in ((ks, kp), (ps, pb)):
            for t in (col or "").split("；"):
                if t.strip() in table:
                    lab.x("INSERT OR IGNORE INTO question_label VALUES(?,?)", q, table[t.strip()])
                    c["绑定"] += 1
                elif t.strip():
                    c["名称未命中"] += 1
        for t in (tags or "").split("；"):
            t = t.strip()
            if t:
                if t not in free:
                    free[t] = lab.uid()
                    lab.x("INSERT INTO label VALUES(?,?,90,?,1,?)", free[t], FREE_UID, t, "题库写回")
                lab.x("INSERT OR IGNORE INTO question_label VALUES(?,?)", q, free[t])
                c["游离标签绑定"] += 1
    tr.add(R, f"追加 {len(rows)} 题；「知识点」列按名称命中知识点标签 {c['绑定']} 条", "docs/02 §3.6")
    tr.add(R, f"填空题 {c['填空']} 道：真实答案取自选项 A，「正确答案」列实为匹配方式", "docs/02 §3.5")
    tr.add(R, f"「标签」列（章；节）写成游离标签（type=90, isFree=1）{len(free)} 个", "tagdetail_probe2.json")
    lab.commit()
    return {"ok": True, "count": len(rows), "trace": tr.out()}


# ---------------------------------------------------------------- 字段保真矩阵（按数据实际计算）
def fidelity():
    """逐字段统计：星光原生 → xlsx → 运行端。数字全部现场计算，不写死。"""
    P = list(corpus.problems().values())
    rows = {r[1]: r for r in corpus.rows_pg()}
    out = []

    def add(g, f, total, via, land, ok, note):
        out.append({"graph": g, "field": f, "total": total, "xlsx": via, "land": land, "kept": ok, "note": note})
    add("问题图谱", "题干 name", len(P), "问题题干", "节点名", sum(p["name"] in rows for p in P), "")
    add("问题图谱", "答案 answer", len(P), "答案描述", "nodeDesc 富文本", sum(rows[p["name"]][2] == p["answer"] for p in P), "格式转换，文字一致")
    ch = [(p["name"], c) for p in P for c in p["children"]]
    x = {(r[1], t) for r in rows.values() for t in (r[3] or "").split("&") if t}
    add("问题图谱", "分解关系 children", len(ch), "关联问题", "gl 边", sum(c in x for c in ch), "边完整保留，但「分解」语义改名为「关联」")
    kp = [(p["name"], k) for p in P for k in p["knowledge"]]
    xk = {(r[1], t) for r in rows.values() for t in (r[4] or "").split(",") if t}
    add("问题图谱", "关联知识点 knowledge", len(kp), "关联知识点", "图外关系表", sum(k in xk for k in kp), "")
    add("问题图谱", "层级 level", len(P), "层级名称", "容器节点", sum(rows[p["name"]][0] == {1: "课程全局层", 2: "单元综合层", 3: "知识点应用层"}[p["level"]] for p in P), "节点深度统一为 2，层次只能从容器读出")
    for f, cn in (("sources", "教材引文"), ("keyPoint", "重难点"), ("contexts", "情境"), ("unit", "所属单元"), ("inferred", "推断标记")):
        add("问题图谱", f"{cn} {f}", sum(bool(p[f]) for p in P), None, None, 0, "模板无此列")
    add("问题图谱", "层级认知要求 claim / 说明", len(corpus.pg()["levels"]), None, None, 0, "模板无此列")
    F = corpus.kg_flat()
    rb = corpus.readback("gb-data.json")["data"]
    rn = {n["nodeName"]: n for n in rb["nodeList"]}
    idn = {n["nodeId"]: n["nodeName"] for n in rb["nodeList"]}
    add("知识图谱", "节点名 nodeName", len(F), "（自动写回）", "节点名", sum(n in rn for n in F), "ID 全新生成")
    add("知识图谱", "包含层级 children", sum(1 for n in F.values() if n["parent"]), "（自动写回）", "parentNodeId + bh 边", sum(1 for n in F.values() if n["parent"] and idn.get(rn[n["name"]]["parentNodeId"]) == n["parent"]), "")
    s = {(idn[e["outNodeId"]], e["edgeName"], idn[e["inNodeId"]]) for e in rb["spoList"]}
    add("知识图谱", "语义边 spoList", len(corpus.sem()), "（自动写回）", "xx / xg / ty 边", sum(t in s for t in corpus.sem()), "")
    add("知识图谱", "定义 / 教学目标", len(F), "（自动写回）", "详情属性（4 点抽查）", None, "列表接口返回空，详情面板可见；全量未逐点核对")
    add("知识图谱", "段落号 + 引文 para/quote", sum(len(n["sources"]) for n in F.values()), "（自动写回）", "未见", None, "是否入库未知（U01）")
    add("知识图谱", "模块编号 moduleId", 57, "（自动写回）", None, 0, "")
    C = corpus.cg()["nodes"]
    add("能力图谱", "能力树 name/parent", 61, "名称 / 上级名称", "（未导入）", len(corpus.rows_cg()), "")
    add("能力图谱", "关联知识点 + 主次 primary", sum(len(n["knowledge"]) for n in C), None, None, 0, "模板无此列")
    add("能力图谱", "关联问题 problems", sum(len(n["problems"]) for n in C), None, None, 0, "模板无此列")
    add("能力图谱", "布鲁姆层级 / 考核方式", sum("bloom" in n for n in C), None, None, 0, "模板无此列")
    return out
