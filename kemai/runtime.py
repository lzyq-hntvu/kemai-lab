"""教学运行层：活动卡、练习、掌握度、导航、诊断、组卷、AI 上下文。"""
import json
import random
from collections import defaultdict

from . import corpus, retrieval
from .config import I, N, R
from .db import Trace
from .tags import qrow

BUCKETS = {"learningArray": "学习", "practiceArray": "练习", "quizArray": "测验", "workArray": "作业", "themeArray": "主题"}


def grade(v):
    """阈值 90/50/10 来自前端代码（摘录 06）。"""
    if v is None or v < 0:
        return "未检测"
    return "精通" if v >= 90 else "掌握" if v >= 50 else "了解" if v >= 10 else "不了解"


# ---------- 图访问 ----------
def study_tree(lab):
    """学习树拍平顺序（深度优先、同级按 sort）。与真实接口相比仅「二叉排序树」一处同级次序不同。"""
    kids = defaultdict(list)
    for n in lab.q("SELECT node_id,name,parent_id,level FROM node WHERE graph_id=? ORDER BY sort", lab.gid(1)):
        kids[n["parent_id"]].append(n)
    out, st = [], list(reversed(kids["0"]))
    while st:
        n = st.pop()
        out.append(n)
        st += reversed(kids[n["node_id"]])
    return out


def subtree(lab, uid):
    return [r["node_id"] for r in lab.q("WITH RECURSIVE t(node_id) AS (SELECT ? UNION SELECT e.in_id FROM edge e JOIN t ON e.out_id=t.node_id WHERE e.en='bh') SELECT node_id FROM t", uid)]


def prereq(lab, uid, depth=99):
    """沿先修边逆向追溯，返回 [(node_id, 距离)]。"""
    seen, cur, out = {uid}, [uid], []
    for d in range(1, depth + 1):
        nxt = []
        for u in cur:
            for r in lab.q("SELECT out_id FROM edge WHERE in_id=? AND en='xx'", u):
                if r["out_id"] not in seen:
                    seen.add(r["out_id"])
                    nxt.append(r["out_id"])
                    out.append((r["out_id"], d))
        if not nxt:
            break
        cur = nxt
    return out


def neighbors(lab, uid):
    """仿 getOutVertexs。接口名为 Out，但 3/3 样本的返回集合恰等于「无向一跳、全部边类型」。"""
    return lab.q("""SELECT n.node_id,n.name,e.en,'出' dir FROM edge e JOIN node n ON n.node_id=e.in_id WHERE e.out_id=?
      UNION ALL SELECT n.node_id,n.name,e.en,'入' FROM edge e JOIN node n ON n.node_id=e.out_id WHERE e.in_id=?""", uid, uid)


def nm(lab, uid):
    return lab.val("SELECT name FROM node WHERE node_id=?", uid) or lab.val("SELECT name FROM label WHERE uid=?", uid) or uid[:8]


# ---------- 活动 ----------
def publish(lab, uid, bucket="practiceArray"):
    qs = [r["question_id"] for r in lab.q("SELECT question_id FROM question_label WHERE label_uid=?", uid)]
    res = lab.val("SELECT resource_id FROM resource_label WHERE label_uid=? LIMIT 1", uid)
    i = lab.uid()
    lab.x("INSERT INTO activity VALUES(?,?,?,?,?,?,1,?)", i, bucket, f"{nm(lab, uid)}·{BUCKETS[bucket]}", uid, res if bucket == "learningArray" else None, json.dumps(qs), "本地发布")
    lab.commit()
    return {"id": i, "questions": len(qs), "trace": Trace("发布活动").add(I, f"为该节点建立一条活动记录（{BUCKETS[bucket]}），收入 {len(qs)} 题。标签绑定只提供备选，发布才产生可执行入口", "activityCardDetail 分桶结构").out()}


def click_node(lab, uid, mode="baseline"):
    """学生点击图谱节点「去学习」。"""
    tr = Trace("点击节点去学习（activityCardDetail）")
    acts = lab.q("SELECT * FROM activity WHERE label_uid=? AND published=1", uid)
    card = {b: [a for a in acts if a["bucket"] == b] or None for b in BUCKETS}
    nq = lab.val("SELECT COUNT(*) FROM question_label WHERE label_uid=?", uid)
    nr = lab.val("SELECT COUNT(*) FROM resource_label WHERE label_uid=?", uid)
    tr.add(R, "按 knowledgeId 查活动卡五个分桶：" + "、".join(f"{BUCKETS[b]} {len(v or [])}" for b, v in card.items()), "api_node_panels_batch.json")
    tr.add(R, f"该节点标签下另有题目 {nq}、资源 {nr}，但这一步不读取它们", "docs/01 §6.5")
    first = ((card["learningArray"] or []) + (card["practiceArray"] or []))[:1]
    if first:
        tr.add(I, "取 [...learningArray, ...practiceArray][0] 的 activityId 打开", "docs/01 §6.5（代码级）")
        return {"entry": first[0], "card": card, "message": f"进入活动：{first[0]['title']}", "trace": tr.out()}
    if mode == "auto" and nq:
        qs = draw(lab, uid, 5, "exact")
        tr.add(N, f"改进：无活动时由标签自动聚合出临时练习 {len(qs)} 题", "")
        return {"entry": {"id": "auto-" + uid[:8], "title": nm(lab, uid) + "·自动练习", "question_ids": json.dumps(qs), "bucket": "practiceArray"}, "card": card, "message": "已自动生成临时练习", "trace": tr.out()}
    tr.add(R, "全部为空 → 提示「您选择的节点下暂无活动！」", "docs/01 §6.5")
    return {"entry": None, "card": card, "message": "您选择的节点下暂无活动！", "labelQuestions": nq, "labelResources": nr, "trace": tr.out()}


def draw(lab, uid, n, scope="exact", seed=0, types=None, exclude=()):
    """抽题。scope: exact 仅本标签；subtree 含包含子树；problem 再借道问题图谱（关联本知识点的问题所带题目）。"""
    ids = [uid] if scope == "exact" else subtree(lab, uid) or [uid]
    lab_ids = set(ids)
    if scope == "problem":
        for i in ids:
            lab_ids |= {r["problem_id"] for r in lab.q("SELECT problem_id FROM problem_kp WHERE kp_id=?", i)}
    ph = ",".join("?" * len(lab_ids))
    rows = lab.q(f"SELECT DISTINCT q.id,q.type FROM question q JOIN question_label b ON b.question_id=q.id WHERE b.label_uid IN ({ph}) AND q.adapt<>'0' ORDER BY q.rowid", *sorted(lab_ids))
    rows = [r["id"] for r in rows if (not types or r["type"] in types) and r["id"] not in exclude]
    random.Random(seed).shuffle(rows)
    return rows[:n]


def questions(lab, ids):
    return [qrow(lab, lab.one("SELECT * FROM question WHERE id=?", i)) for i in ids if lab.one("SELECT 1 FROM question WHERE id=?", i)]


def submit(lab, student, answers, source="任务"):
    """answers: [(question_id, 0..1)]。写入作答记录，不立即更新图谱掌握度。"""
    t, day = lab.uid(), lab.get("day")
    for q, s in answers:
        lab.x("INSERT INTO attempt(student,task,source,question_id,score,day) VALUES(?,?,?,?,?,?)", student, t, source, q, max(0, min(1, float(s))), day)
    lab.commit()
    kps = lab.q(f"SELECT DISTINCT l.name FROM question_label b JOIN label l ON l.uid=b.label_uid WHERE l.type=1 AND b.question_id IN ({','.join('?' * len(answers))})", *[a[0] for a in answers])
    return {"task": t, "kps": [k["name"] for k in kps],
            "trace": Trace("提交作答").add(I, f"第 {day} 日写入 {len(answers)} 条作答，经题目标签波及 {len(kps)} 个知识点；图谱掌握度要等次日 01:00 批处理", "官方文案「次日更新」（计算效果未验证，E02/E03）").out()}


def next_day(lab, count_self=False, pooled=False, window=3):
    """推进到次日 01:00 并批处理掌握率：最近 window 次答题任务的平均得分率。"""
    day = lab.get("day") + 1
    lab.set("day", day)
    tr = Trace(f"第 {day} 日 01:00 批处理")
    cond = "" if count_self else "AND a.source='任务'"
    rows = lab.q(f"SELECT a.student,b.label_uid,a.task,a.score,a.id FROM attempt a JOIN question_label b ON b.question_id=a.question_id JOIN label l ON l.uid=b.label_uid WHERE l.is_free=0 {cond} ORDER BY a.id")
    g = defaultdict(lambda: defaultdict(list))
    for r in rows:
        g[(r["student"], r["label_uid"])][r["task"]].append(r["score"])
    lab.x("DELETE FROM mastery")
    for (s, u), tasks in g.items():
        last = list(tasks.values())[-window:]
        v = sum(map(sum, last)) / sum(map(len, last)) if pooled else sum(sum(t) / len(t) for t in last) / len(last)
        lab.x("INSERT INTO mastery VALUES(?,?,?,?,?)", s, u, round(v * 100, 1), len(last), day)
    lab.commit()
    tr.add(I, f"按（学生, 标签）聚合 {len(rows)} 条作答，取最近 {window} 次任务{'逐题合并' if pooled else '先按任务求得分率再平均'}，更新 {len(g)} 个掌握率", "官方文案「最新 3 次答题任务」；合并方式未知")
    tr.add(I, "自主练习" + ("计入" if count_self else "不计入") + "（未知项，可切换）", "E02")
    tr.add(R, "计算只用到 题目→标签 绑定，没有读取任何图边；没有直接被考到的节点保持「未检测」", "docs/01 §6.4")
    return {"day": day, "updated": len(g), "trace": tr.out()}


def mastery(lab, student, rollup=False):
    m = {r["label_uid"]: r["value"] for r in lab.q("SELECT label_uid,value FROM mastery WHERE student=?", student)}
    if rollup:   # 创新：沿包含边自下而上平均
        for n in reversed(study_tree(lab)):
            if n["node_id"] not in m:
                v = [m[r["in_id"]] for r in lab.q("SELECT in_id FROM edge WHERE out_id=? AND en='bh'", n["node_id"]) if r["in_id"] in m]
                if v:
                    m[n["node_id"]] = round(sum(v) / len(v), 1)
    return m


# ---------- 导航与诊断 ----------
def next_kp(lab, uid, mode="baseline", student=None):
    tr = Trace("下一知识点")
    T = study_tree(lab)
    ids = [n["node_id"] for n in T]
    if uid not in ids:
        return {"next": None, "trace": tr.add(R, "节点不在学习树中").out()}
    r = ids.index(uid)
    if mode == "baseline":
        n = T[r + 1] if r + 1 < len(T) else None
        tr.add(I, f"学习树拍平后取 T[{r}+1]，不看先修边，也不看掌握度", "docs/01 §6.4（代码级）")
        return {"next": n, "trace": tr.out()}
    m = mastery(lab, student) if student else {}
    done = {k for k, v in m.items() if v >= 50} | {uid}
    has = {r["in_id"] for r in lab.q("SELECT in_id FROM edge WHERE en='xx' AND graph_id=?", lab.gid(1))}
    for n in T[r + 1:] + T[:r]:
        i = n["node_id"]
        if i in done:
            continue
        pre = [p for p, d in prereq(lab, i, 1)] if i in has else []
        if pre and all(p in done for p in pre):
            tr.add(N, f"首个「直接先修均已达标」的后继：先修 = {'、'.join(nm(lab, p) for p in pre)}", "")
            return {"next": n, "trace": tr.out()}
    tr.add(N, "没有先修条件已满足的节点，退回学习树顺序", "")
    return {"next": T[r + 1] if r + 1 < len(T) else None, "trace": tr.out()}


def diagnose(lab, student, uid, thr=50):
    """薄弱诊断：基线只看本节点；创新沿先修边回溯。"""
    m = mastery(lab, student)
    tr = Trace("薄弱诊断")
    v = m.get(uid)
    base = {"id": uid, "name": nm(lab, uid), "value": v, "grade": grade(v)}
    tr.add(I, f"基线：读取本节点掌握率 = {v if v is not None else '无'}（{grade(v)}），建议「重练本节点」", "掌握率档位驱动，未见先修回溯（E04）")
    chain = []
    for p, d in prereq(lab, uid):
        pv = m.get(p)
        chain.append({"id": p, "name": nm(lab, p), "dist": d, "value": pv, "grade": grade(pv),
                      "nq": lab.val("SELECT COUNT(*) FROM question_label WHERE label_uid=?", p)})
    weak = [c for c in chain if c["value"] is not None and c["value"] < thr]
    unk = [c for c in chain if c["value"] is None]
    tr.add(N, f"沿 xx 边逆向找到先修 {len(chain)} 个：薄弱 {len(weak)}、未检测 {len(unk)}", "")
    sug = max(weak, key=lambda c: c["dist"])["name"] if weak else (min(unk, key=lambda c: c["dist"])["name"] if unk else base["name"])
    why = "图谱里没有它的先修边，回溯不到更早的原因" if not chain else "最上游的薄弱先修" if weak else "先修没有数据，先检测最近的一个" if unk else "先修均达标，问题在本节点"
    if v is not None and v >= thr and not weak:
        sug, why = base["name"], "本节点已达标，也没有发现薄弱先修"
    tr.add(N, f"建议先处理「{sug}」：{why}", "")
    return {"node": base, "chain": chain, "suggest": sug, "why": why, "trace": tr.out()}


# ---------- 组卷 ----------
def smart_paper(lab, conds, fill="none", seed=1):
    """conds: [{uid, dmin, dmax, type, n}]。fill: none（基线，题量不足就少抽）/ subtree / problem。"""
    if len(conds) > 50:
        raise ValueError("选题条件最多 50 条")
    tr, used, out = Trace("智能组卷"), set(), []
    for c in conds:
        got = []
        for sc in ["exact"] + ([] if fill == "none" else ["subtree"] if fill == "subtree" else ["subtree", "problem"]):
            for q in draw(lab, c["uid"], 9999, sc, seed, [c["type"]] if c.get("type") else None, used):
                d = lab.val("SELECT difficulty FROM question WHERE id=?", q)
                if c.get("dmin", 1) <= d <= c.get("dmax", 5) and len(got) < c["n"]:
                    got.append((q, sc))
                    used.add(q)
        cn = {"exact": "本标签", "subtree": "子树扩展", "problem": "经问题图谱"}
        out.append({"name": nm(lab, c["uid"]), "need": c["n"], "got": len(got), "items": [{"id": q, "via": cn[s]} for q, s in got]})
        tr.add(I if fill == "none" else N, f"{nm(lab, c['uid'])}：需要 {c['n']}，抽到 {len(got)}（" + "、".join(f"{cn[s]} {sum(1 for g in got if g[1] == s)}" for s in cn if any(g[1] == s for g in got)) + "）",
               "标签+难度+题型条件（代码级）；不足时的处理未知 E17" if fill == "none" else "")
    qs = {q["id"]: q for q in questions(lab, [i["id"] for o in out for i in o["items"]])}
    for o in out:
        for i in o["items"]:
            i["q"] = qs[i["id"]]
    return {"parts": out, "need": sum(c["n"] for c in conds), "got": sum(o["got"] for o in out), "trace": tr.out()}


# ---------- 能力达成 ----------
def ability(lab, student):
    """创新：能力点达成度 = 关联知识点掌握率加权平均（主关联权重 2，次关联 1）；只统计有数据的知识点并给出覆盖率。"""
    m = mastery(lab, student)
    rows = lab.q("SELECT n.node_id,n.name,n.level,n.parent_id,b.value bloom FROM node n LEFT JOIN node_prop b ON b.node_id=n.node_id AND b.name='bloom' WHERE graph_id=? ORDER BY sort", lab.gid(3))
    out = {}
    for r in rows:
        rel = lab.q("SELECT target_id,prim FROM ability_rel WHERE ability_id=? AND kind='kp'", r["node_id"])
        have = [(1 + x["prim"], m[x["target_id"]]) for x in rel if x["target_id"] in m]
        out[r["node_id"]] = {**r, "kp": len(rel), "seen": len(have), "value": round(sum(w * v for w, v in have) / sum(w for w, _ in have), 1) if have else None}
    for lv in (2, 1):
        for r in rows:
            if r["level"] == lv:
                k = [o for o in out.values() if o["parent_id"] == r["node_id"]]
                v = [(o["seen"], o["value"]) for o in k if o["value"] is not None]
                out[r["node_id"]].update(kp=sum(o["kp"] for o in k), seen=sum(o["seen"] for o in k), value=round(sum(a * b for a, b in v) / sum(a for a, _ in v), 1) if v else None)
    return list(out.values())


# ---------- AI 上下文 ----------
def ai_context(lab, uid, level="name"):
    """name 基线（仅课程名+图谱名+节点名）；attr 加定义/目标/路径；graph 再加先修邻居、教材引文与掌握度。"""
    n = nm(lab, uid)
    if n == uid[:8]:
        return {"prompt": "", "cites": [], "trace": Trace("AI 讲解上下文").add(R, "节点与标签都不存在，无法取得名称").out()}
    p = f"请为我讲解《数据结构（C语言版）》课程中，图谱《知识图谱》的节点《{n}》。"
    tr = Trace(f"AI 讲解上下文（{level}）")
    if level == "name":
        tr.add(R, "提示词只拼接课程名、图谱名、节点名；不含节点 ID、定义、边、掌握度", "aiExplain-yLv4WS6H.js（前端代码级；后端是否补充检索未知 E05）")
        return {"prompt": p, "cites": [], "trace": tr.out()}
    pr = {r["name"]: r["value"] for r in lab.q("SELECT name,value FROM node_prop WHERE node_id=?", uid)}
    path, c = [], lab.one("SELECT * FROM node WHERE node_id=?", uid)
    while c and c["parent_id"] != "0":
        c = lab.one("SELECT * FROM node WHERE node_id=?", c["parent_id"])
        if c:
            path.insert(0, c["name"])
    p += f"\n【所在位置】{' > '.join(path + [n])}\n【定义】{pr.get('dy', '')}\n【教学目标】{pr.get('objective', '')}"
    tr.add(N, "注入节点属性：层级路径、定义、教学目标", "node_prop")
    cites = []
    if level == "graph":
        nb = [x for x in neighbors(lab, uid) if x["en"] != "bh"]
        for en, d, cn in (("xx", "入", "先修知识"), ("xx", "出", "后续知识"), ("xg", None, "相关知识")):
            v = [x["name"] for x in nb if x["en"] == en and (d is None or x["dir"] == d)]
            if v:
                p += f"\n【{cn}】{'、'.join(v)}"
        cites = lab.q("SELECT para,quote FROM node_source WHERE node_id=?", uid)
        for s in cites:
            p += f"\n【教材第 {s['para']} 段】{s['quote']}"
        p += "\n请只依据以上教材引文讲解，并在句末标注段号。"
        tr.add(N, f"注入语义邻居 {len(nb)} 个、教材引文 {len(cites)} 条", "edge；node_source")
    return {"prompt": p, "cites": cites, "trace": tr.out()}


def ai_retrieve(lab, uid):
    """不同查询构造方式能否找回该节点的真实引文段落。"""
    n = nm(lab, uid)
    k = corpus.kg_flat().get(n)
    gold = {s["para"] for s in k["sources"]} if k else set()
    out = []
    for lab_, q in (("仅名称", n), ("名称 + 上级路径", " ".join((k["path"] if k else []) + [n]))):
        hit = retrieval.search(q, 5)
        out.append({"mode": lab_, "query": q, "hits": [{"para": i, "score": round(s, 2), "gold": i in gold, "text": corpus.paras()[i - 1]["text"][:160]} for i, s in hit]})
    return {"gold": sorted(gold), "rows": out}
