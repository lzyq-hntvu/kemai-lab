"""检查模型输出。结构错误可重试一次，A 与 B 规则相同；关系编号等只记为质量问题，不重试。"""
import re

from kgbuild.llm import Invalid, parse_json

TEXT = ("title", "reason", "task", "done_sign")
LIMIT = {"title": 20, "reason": 80, "task": 80, "done_sign": 80}
TELL = re.compile(r"图谱|所给关系|给出的关系|课程关系|关系编号|\br\d+\b")


def structure(text, frozen):
    """返回解析后的结果；不合格时抛 Invalid，写明位置。只查两组共有的要求。"""
    x, bad = parse_json(text), []
    if not isinstance(x, dict):
        raise Invalid("最外层应是一个 JSON 对象")
    S = x.get("stages")
    if not isinstance(S, list) or not S:
        raise Invalid("stages 应是非空数组")
    strs = lambda v: isinstance(v, list) and all(isinstance(i, str) for i in v)
    for k, s in enumerate(S, 1):
        w = f"第 {k} 个阶段"
        if not isinstance(s, dict):
            bad.append(f"{w}不是对象")
            continue
        bad += [f"{w}的 {f} 缺失或为空" for f in TEXT if not isinstance(s.get(f), str) or not s[f].strip()]
        for f, known, what in (("node_ids", frozen.nodes, "知识点"), ("resource_ids", frozen.resources, "资源")):
            if not strs(s.get(f)):
                bad.append(f"{w}的 {f} 应是编号数组")
                continue
            bad += [f"{w}的 {f} 中没有这个{what}：{i}" for i in s[f] if i not in known]
        if s.get("node_ids") == []:
            bad.append(f"{w}没有知识点")
        o = s.get("order_basis")
        if not isinstance(o, list) or not o or not all(isinstance(b, dict) and isinstance(b.get("claim"), str) and b["claim"].strip() and strs(b.get("edge_ids")) for b in o):
            bad.append(f"{w}的 order_basis 应至少有一条，每条含 claim 和 edge_ids")
    n = x.get("start_stage")
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(S):
        bad.append(f"start_stage 应是 1 到 {len(S)} 的整数")
    if not strs(x.get("gaps")):
        bad.append("gaps 应是文字数组")
    if bad:
        raise Invalid("；".join(bad[:12]) + (f"；另有 {len(bad) - 12} 处" if len(bad) > 12 else ""))
    keep = (*TEXT, "node_ids", "resource_ids")
    return {"stages": [{**{f: s[f] for f in keep}, "order_basis": [{"claim": b["claim"], "edge_ids": b["edge_ids"]} for b in s["order_basis"]]} for s in S], "start_stage": n, "gaps": x["gaps"]}


def place(out):
    """知识点 → 首次出现的阶段序号。"""
    P = {}
    for k, s in enumerate(out["stages"]):
        for i in s["node_ids"]:
            P.setdefault(i, k)
    return P


def edge_state(e, P):
    """这条关系的两端在路线中怎样安排。对比关系没有方向。"""
    a, b = (P.get(e["from"]), P.get(e["to"])) if e["type"] != "uses" else (P.get(e["to"]), P.get(e["from"]))
    if a is None or b is None:
        return "缺一端" if a is not None or b is not None else "都没有"
    if a == b:
        return "同一阶段"
    return "分在两段" if e["type"] == "contrasts" else "方向一致" if a < b else "方向相反"


def quality(out, condition, frozen):
    """质量问题只记录，不要求模型重写。"""
    notes, P, words = [], place(out), 0
    add = lambda k, kind, say: notes.append({"stage": k, "kind": kind, "text": say})
    for k, s in enumerate(out["stages"], 1):
        T = [(f, s[f]) for f in TEXT] + [("order_basis", b["claim"]) for b in s["order_basis"]]
        words += sum(len(t) for _, t in T)
        for f, t in T:
            if len(t) > LIMIT.get(f, 80):
                add(k, "篇幅", f"{f} 有 {len(t)} 字，超过要求")
            if m := TELL.search(t):
                add(k, "措辞", f"{f} 中出现“{m[0]}”，可能透露方案")
        for b in s["order_basis"]:
            for i in b["edge_ids"]:
                if condition == "A":
                    add(k, "关系编号", f"没有提供关系，却填写了 {i}")
                elif i not in frozen.edges:
                    add(k, "关系编号", f"{i} 不存在")
                elif (st := edge_state(frozen.edges[i], P)) == "方向相反":
                    add(k, "关系方向", f"引用了 {i}，安排的先后却与它相反")
                elif st in ("缺一端", "都没有"):
                    add(k, "关系两端", f"引用了 {i}，但路线中没有同时安排它的两端")
    if words > 3000:
        add(None, "篇幅", f"全部文字 {words} 字，超过 3000 字")
    return notes
