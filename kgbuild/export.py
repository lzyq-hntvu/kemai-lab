"""冻结与导出。原生格式信息最全；兼容格式供其他系统读取，会损失的内容在 LOSS 中写明。"""
import csv
import io
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from .ws import VERSION, now, sha

ZH = {"is_a": "属于", "uses": "用到", "implements": "实现", "applies_to": "应用于", "derives": "推导", "contrasts": "对比", "prerequisite": "先修"}
TYPE = {"concept": "概念", "structure": "结构", "algorithm": "算法", "theorem": "定理性质", "method": "方法", "application": "应用"}
LOSS = "星光兼容格式只有先修与相关两种语义边；属于、用到、实现、应用、推导、对比都并入“相关”，存疑与被否决的关系、核验过程、页面坐标不保留。"


def freeze(ws):
    """冻结：把当前图谱连同全部中间产物的哈希存为一个发布版本。之后的人工修正只影响工作副本。"""
    g = ws.p("graph.json").read_bytes()
    for r in releases(ws):
        if r["graph_sha256"] == sha(g):
            return r
    F = [p for d in ("pages", "layout", "book", "plan", "extract", "audit", "resolve", "relate") for p in sorted(ws.p(d).rglob("*.json"))] + [p for p in (ws.p("corrections.jsonl"), ws.p("calls.jsonl")) if p.exists()]
    n = len(releases(ws)) + 1
    m = {"release": f"r{n}", "at": now(), "pipeline": VERSION, "source_sha256": ws.build["source"]["sha256"], "graph_sha256": sha(g), "config": ws.cfg,
         "prompts": {p.name: sha(p.read_bytes()) for p in sorted((Path(__file__).parent / "prompts").glob("*.md"))}, "files": {str(p.relative_to(ws.root)): sha(p.read_bytes()) for p in F}}
    ws.write(f"releases/r{n}/graph.json", g.decode("utf-8"))
    ws.write(f"releases/r{n}/MANIFEST.json", m)
    return m


def releases(ws):
    return [ws.read(str(p.relative_to(ws.root))) for p in sorted(ws.p("releases").glob("*/MANIFEST.json"), key=lambda p: int(p.parent.name[1:]))] if ws.p("releases").exists() else []


def verify(ws, name=None):
    """核对冻结版本：图谱本身必须一致；中间产物若已改动则逐个列出。"""
    R = releases(ws)
    if not R:
        raise SystemExit("还没有冻结版本")
    m = next((r for r in R if r["release"] == name), R[-1])
    bad = [] if sha(ws.p(f"releases/{m['release']}/graph.json").read_bytes()) == m["graph_sha256"] else ["graph.json"]
    return m, bad, [f for f, h in m["files"].items() if not ws.p(f).exists() or not intact(ws.p(f), h)]


def intact(p, h):
    """只增日志允许在冻结之后继续追加，只要冻结时已有的部分没有改动。"""
    if p.suffix != ".jsonl":
        return sha(p.read_bytes()) == h
    x = hashlib.sha256()
    for line in p.read_bytes().splitlines(keepends=True):
        x.update(line)
        if x.hexdigest() == h:
            return True
    return False


def compat(g):
    """转为“嵌套节点树＋spoList”的兼容结构，以便导入按名称关联的系统。"""
    ch, kids = {c["id"]: c for c in g["chapters"]}, {}
    for n in g["nodes"]:
        kids.setdefault(n["parent"] or n["module"], []).append(n)

    def node(n):
        return {"nodeName": n["name"], "moduleId": n["module"], "description": n["definition"], "objective": n["objective"], "inferred": n["basis"] == "inferred",
                "sources": [{"fileName": g["source"]["name"], "para": s["block"], "quote": s["quote"], "page": s["printed"]} for s in n["sources"]], "children": [node(x) for x in kids.get(n["id"], [])]}
    P = {n["id"]: n for n in g["nodes"]}
    for n in g["nodes"]:                                         # 上级在别的模块时，仍随上级摆放
        assert not n["parent"] or n["parent"] in P
    tree = [{"nodeName": f"{c['title']}", "moduleId": "", "description": "", "objective": "", "inferred": False, "sources": [], "children": [
        {"nodeName": m["title"], "moduleId": m["id"], "description": m["aim"], "objective": m["aim"], "inferred": True, "sources": [], "children": [node(n) for n in kids.get(m["id"], [])]} for m in g["modules"] if m["chapter"] == c["id"]]} for c in ch.values()]
    out = {}
    for e in g["edges"]:
        if e["status"] == "accepted" and (e["type"] != "prerequisite" or e.get("direct", True)):
            out.setdefault((P[e["from"]]["name"], "先修" if e["type"] == "prerequisite" else "相关"), []).append(P[e["to"]]["name"])
    return {"name": g["title"], "goal": g["goal"], "course": g["title"], "materials": [g["source"]["name"]], "modules": [{"moduleId": m["id"], "title": m["title"]} for m in g["modules"]],
            "nodeList": tree, "spoList": [{"outNodeName": a, "edgeName": t, "inNodeNames": list(dict.fromkeys(b))} for (a, t), b in out.items()], "relationTypes": ["先修", "相关"], "note": LOSS}


def export(ws):
    g, d = ws.read("graph.json"), "export/"
    N = {n["id"]: n for n in g["nodes"]}

    def table(rows, head):
        b = io.StringIO()
        w = csv.writer(b)
        w.writerow(head)
        w.writerows(rows)
        return "\ufeff" + b.getvalue()
    ws.write(d + "nodes.csv", table([[n["id"], n["name"], TYPE[n["type"]], "；".join(n["aliases"]), n["en"], n["level"], n["module"], N[n["parent"]]["name"] if n["parent"] else "", n["definition"], n["objective"], n["basis"], "；".join(f"第{s['printed']}页 {s['block']}：{s['quote']}" for s in n["sources"])] for n in g["nodes"]],
                                 ["编号", "名称", "类型", "别名", "英文", "层次", "模块", "上级", "定义", "教学目标", "依据", "教材引文"]))
    ws.write(d + "edges.csv", table([[N[e["from"]]["name"], ZH[e["type"]], N[e["to"]]["name"], e["status"], e["reason"], e["basis"], e["check"].get("by") or "", "；".join(f"第{s['printed']}页：{s['quote']}" for s in e["sources"])] for e in g["edges"]], ["起点", "关系", "终点", "状态", "理由", "依据", "核验", "教材引文"]))
    x = ['<?xml version="1.0" encoding="UTF-8"?>\n<graphml xmlns="http://graphml.graphdrawing.org/xmlns">', '<key id="name" for="node" attr.name="name" attr.type="string"/><key id="type" for="all" attr.name="type" attr.type="string"/><key id="def" for="node" attr.name="definition" attr.type="string"/>', '<graph edgedefault="directed">']
    x += [f'<node id={quoteattr(n["id"])}><data key="name">{escape(n["name"])}</data><data key="type">{n["type"]}</data><data key="def">{escape(n["definition"])}</data></node>' for n in g["nodes"]]
    x += [f'<edge source="{e["from"]}" target="{e["to"]}"><data key="type">{e["type"]}</data></edge>' for e in g["edges"] if e["status"] == "accepted"]
    ws.write(d + "graph.graphml", "\n".join(x + ["</graph></graphml>"]))
    ws.write(d + "starlight-compatible.json", compat(g))
    return ["nodes.csv", "edges.csv", "graph.graphml", "starlight-compatible.json"]
