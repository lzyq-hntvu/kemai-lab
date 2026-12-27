"""图谱更新影响分析：对 GRAPH 做编辑 → 按不同策略写回 → 逐条核对既有绑定的去向。"""
import copy
import random
import re
from collections import Counter

from . import corpus
from .bridge import write_kg
from .config import N
from .db import Trace


def keyed(graph):
    g = copy.deepcopy(graph)

    def walk(L):
        for n in L:
            n.setdefault("_k", n["nodeName"])
            walk(n["children"])
    walk(g["nodeList"])
    return g


def index(g):
    out = {}

    def walk(L, par):
        for n in L:
            out[n["nodeName"]] = (n, L, par)
            walk(n["children"], n)
    walk(g["nodeList"], None)
    return out


def _ren(g, old, new):
    for s in g["spoList"]:
        if s["outNodeName"] == old:
            s["outNodeName"] = new
        s["inNodeNames"] = [new if t == old else t for t in s["inNodeNames"]]


def _drop(g, gone):
    for s in g["spoList"]:
        s["inNodeNames"] = [t for t in s["inNodeNames"] if t not in gone]
    g["spoList"] = [s for s in g["spoList"] if s["outNodeName"] not in gone and s["inNodeNames"]]


def apply(g, ops):
    """ops: {op: rename|delete|move|add|reuse, node, to}。就地修改；出错抛 ValueError。"""
    for o in ops:
        ix = index(g)
        if o["node"] not in ix:
            raise ValueError(f"节点不存在：{o['node']}")
        n, L, par = ix[o["node"]]
        if o["op"] == "rename":
            to = (o.get("to") or "").strip()
            if not to or to in ix:
                raise ValueError(f"新名称为空或已存在：{to}")
            _ren(g, n["nodeName"], to)
            n["nodeName"] = to
        elif o["op"] == "delete":
            sub = []

            def col(x):
                sub.append(x["nodeName"])
                [col(c) for c in x["children"]]
            col(n)
            L.remove(n)
            _drop(g, set(sub))
        elif o["op"] == "move":
            if o.get("to") not in ix:
                raise ValueError(f"目标父节点不存在：{o.get('to')}")
            t, a = ix[o["to"]][0], ix[o["to"]][0]
            while a:
                if a is n:
                    raise ValueError("不能移动到自身或其下级")
                a = ix[a["nodeName"]][2]
            L.remove(n)
            t["children"].append(n)
        elif o["op"] == "add":
            to = (o.get("to") or "").strip()
            if not to or to in ix:
                raise ValueError(f"新名称为空或已存在：{to}")
            n["children"].append(dict(nodeName=to, description=o.get("desc", ""), objective="", inferred=True, sources=[], children=[], _k="新增:" + to))
        elif o["op"] == "reword":     # 含义不变、措辞改写
            n["description"] = o.get("to") or n["description"]
        elif o["op"] == "reuse":      # 名称不变、含义换掉
            n["_k"] = "换义:" + n["nodeName"]
            n["description"] = o.get("to") or "（该名称现在指向另一个概念）"
            n["sources"] = []
        else:
            raise ValueError("未知操作")
    return g


def reword(text, others, w, rng):
    """模拟重新生成时的定义改写：按强度 w 丢弃原分句，并混入同章其他定义的分句。"""
    cl = [c for c in re.split(r"[，。；：、]", text) if c]
    keep = [c for c in cl if rng.random() > w]
    noise = [c for c in re.split(r"[，。；：、]", rng.choice(others)) if c]
    k = max(0, round(w * len(cl)))
    return "，".join((keep or cl[:1]) + rng.sample(noise, min(k, len(noise))))


def random_ops(g, rename=0, delete=0, move=0, reuse=0, add=0, reword_w=0, seed=0):
    """按比例随机生成编辑。改名方式模拟再次生成时常见的措辞变化。"""
    rng = random.Random(seed)
    ix = index(g)
    pool = [k for k, (n, _, p) in ix.items() if p is not None and ix[p["nodeName"]][2] is not None]
    rng.shuffle(pool)
    leaf = [k for k in pool if not ix[k][0]["children"]]
    ops, used, names = [], set(), set(ix)
    N_ = len(pool)

    def take(src, k):
        r = [x for x in src if x not in used][:int(round(k * N_))]
        used.update(r)
        return r
    for k in take(leaf, delete):
        ops.append({"op": "delete", "node": k})
    for k in take(pool, reuse):
        other = rng.choice([x for x in pool if ix[x][2] is not ix[k][2]])
        ops.append({"op": "reuse", "node": k, "to": ix[other][0]["description"]})
    for k in take(pool, rename):
        par = ix[k][2]["nodeName"]
        cand = [k.replace("的", "", 1) if "的" in k[1:-1] else f"{par}的{k}", k + "（概念）", f"{k}及其特点", k.replace("算法", "方法") if "算法" in k else f"关于{k}"]
        cand = [c for c in cand if c not in names]
        to = rng.choice(cand)
        names.add(to)
        ops.append({"op": "rename", "node": k, "to": to})
    for k in take(leaf, move):
        ops.append({"op": "move", "node": k, "to": rng.choice([x for x in pool if x not in used and x != ix[k][2]["nodeName"]])})
    for k in range(int(round(add * N_))):
        ops.append({"op": "add", "node": rng.choice([x for x in pool if x not in used]), "to": f"新增知识点{k + 1}"})
    if reword_w:
        descs = [ix[x][0]["description"] for x in pool]
        for k in pool:
            if not any(o["node"] == k and o["op"] in ("delete", "reuse") for o in ops):
                ops.append({"op": "reword", "node": k, "to": reword(ix[k][0]["description"], descs, reword_w, rng)})
    # 先处理以原名引用父节点的移动/新增，再改名与删除
    pr = {"move": 0, "add": 1, "reuse": 2, "reword": 2, "rename": 3, "delete": 4}
    return sorted(ops, key=lambda o: pr[o["op"]])


def _bg(s):
    s = corpus.norm(s)
    return {s[i:i + 2] for i in range(len(s) - 1)} or {s}


def _jac(a, b):
    return len(a & b) / len(a | b) if a | b else 0


def match(lab, graph, thr=.55):
    """旧节点 → 新名称 的映射：不使用隐藏真值，只看名称、定义与父节点。"""
    flat = corpus.flatten(graph)
    olds = lab.q("SELECT n.node_id,n.name,p.name par,d.value dy FROM node n LEFT JOIN node p ON p.node_id=n.parent_id LEFT JOIN node_prop d ON d.node_id=n.node_id AND d.name='dy' WHERE n.graph_id=?", lab.gid(1))
    mp, rep, left = {}, [], []
    feat = {k: _bg(v["desc"]) for k, v in flat.items()}
    for o in olds:
        n = flat.get(o["name"])
        if n:
            ds = _jac(_bg(o["dy"] or ""), feat[o["name"]])
            if ds < .15 and (o["dy"] or "") != n["desc"]:
                rep.append({"old": o["name"], "new": o["name"], "score": round(ds, 2), "verdict": "同名但定义已变，暂不继承"})
                continue
            mp[o["node_id"]] = o["name"]
        else:
            left.append(o)
    free = [k for k in flat if k not in set(mp.values()) and k not in {r["new"] for r in rep}]
    cand = []
    for o in left:
        od, on = _bg(o["dy"] or ""), _bg(o["name"])
        for k in free:
            s = .35 * _jac(on, _bg(k)) + .5 * _jac(od, feat[k]) + .15 * (flat[k]["parent"] == o["par"])
            if s >= .3:
                cand.append((s, o["node_id"], o["name"], k))
    seen = set()
    for s, i, a, k in sorted(cand, reverse=True):
        if i in mp or i in seen or k in seen:
            continue
        if s >= thr:
            mp[i] = k
            seen.add(k)
            rep.append({"old": a, "new": k, "score": round(s, 2), "verdict": "判定为改名，继承旧 ID"})
        else:
            seen.add(i)
            rep.append({"old": a, "new": k, "score": round(s, 2), "verdict": "相似度不足，需人工确认"})
    for o in left:
        if o["node_id"] not in mp and o["node_id"] not in seen:
            rep.append({"old": o["name"], "new": None, "score": 0, "verdict": "无对应，视为删除"})
    return mp, rep


KINDS = {"question_label": ("label_uid", "题目绑定"), "section": ("label_uid", "资源片段"), "activity": ("label_uid", "活动"),
         "problem_kp": ("kp_id", "问题—知识点"), "ability_rel": ("target_id", "能力—知识点"), "mastery": ("label_uid", "掌握记录")}


def bindings(lab):
    """当前全部指向知识点节点的绑定：(类别, rowid, 概念真值)。"""
    out = []
    for t, (c, cn) in KINDS.items():
        extra = " AND b.kind='kp'" if t == "ability_rel" else ""
        for r in lab.q(f"SELECT b.rowid i,n.logical_id k FROM {t} b JOIN node n ON n.node_id=b.{c} WHERE n.graph_id=?{extra}", lab.gid(1)):
            out.append((t, r["i"], r["k"]))
    return out


def evaluate(lab, before, graph):
    alive = {n["key"] for n in corpus.flatten(graph).values()}
    res = {t: Counter() for t in KINDS}
    samples = []
    for t, i, k in before:
        c = KINDS[t][0]
        r = lab.one(f"SELECT b.{c} u,n.logical_id k,n.name nm FROM {t} b LEFT JOIN node n ON n.node_id=b.{c} WHERE b.rowid=?", i)
        s = "概念已删除" if k not in alive and (not r or r["k"] is None) else "完好" if r and r["k"] == k else "悬空" if not r or r["k"] is None else "错挂"
        res[t][s] += 1
        if s in ("悬空", "错挂") and len(samples) < 60:
            samples.append({"kind": KINDS[t][1], "concept": k, "state": s, "now": r and r["nm"]})
    return {KINDS[t][1]: dict(c) for t, c in res.items() if c}, samples


def confirm(lab, graph, mp, rep):
    """理想人工确认：逐条裁决 match 拿不准的项目（用隐藏真值充当专家），返回需确认条数。"""
    flat, n = corpus.flatten(graph), 0
    old = {r["name"]: (r["node_id"], r["logical_id"]) for r in lab.q("SELECT node_id,name,logical_id FROM node WHERE graph_id=?", lab.gid(1))}
    used = set(mp.values())
    for r in rep:
        if "暂不继承" in r["verdict"] or "人工确认" in r["verdict"]:
            n += 1
            i, k = old[r["old"]]
            if flat[r["new"]]["key"] == k and r["new"] not in used:
                mp[i] = r["new"]
                used.add(r["new"])
    return n


STRATS = [("replace_all", "keep", "全量替换（旧标签残留）", "推断"), ("replace_all", "relink", "全量替换（假设平台按同名重挂）", "推断"),
          ("name", "keep", "同名复用 ID", "创新"), ("mapped", "keep", "定义感知映射", "创新"), ("mapped", "confirm", "映射＋人工确认（理想）", "创新")]


def compare(lab, ops, only=None):
    """在内存副本上并行试算四种策略。不影响沙箱。"""
    g = apply(keyed(corpus_graph(lab)), ops)
    out = []
    for st, orp, cn, kind in STRATS:
        if only and cn not in only:
            continue
        c = lab.clone()
        before = bindings(c)
        mp, rep = match(c, g) if st == "mapped" else (None, None)
        ask = confirm(c, g, mp, rep) if orp == "confirm" else None
        w = write_kg(c, g, st, mp, "keep" if orp == "confirm" else orp)
        res, sm = evaluate(c, before, g)
        tot = Counter()
        for v in res.values():
            tot.update(v)
        orphan = c.val("SELECT COUNT(*) FROM label l WHERE type=1 AND NOT EXISTS(SELECT 1 FROM node n WHERE n.node_id=l.uid)")
        out.append({"strategy": st, "orphanMode": orp, "name": cn, "kind": kind, "result": res, "total": dict(tot), "samples": sm, "report": rep, "orphanLabels": orphan, "confirmations": ask, "trace": w["trace"]})
    tr = Trace("更新影响分析").add(N, f"对图谱施加 {len(ops)} 项编辑，在 5 个内存副本上分别写回，再逐条核对 {sum(sum(o.values()) for o in [Counter(x[0] for x in before)])} 条既有绑定的指向", "")
    return {"ops": ops, "strategies": out, "trace": tr.out()}


def corpus_graph(lab):
    """当前沙箱对应的 GRAPH（含已应用的编辑历史）。"""
    g = keyed(corpus.kg())
    return apply(g, lab.get("edits", []))


def commit(lab, ops, strategy, orphan="keep"):
    g = apply(corpus_graph(lab), ops)
    mp = match(lab, g)[0] if strategy == "mapped" else None
    w = write_kg(lab, g, strategy, mp, orphan)
    lab.set("edits", lab.get("edits", []) + ops)
    lab.commit()
    return w
