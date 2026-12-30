"""合并图谱与坐标。graph.json 提供含义、关系与出处，geo.json 只提供位置与图形。"""
import hashlib
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "data/demo/ds-c/graph.json"
GEO = ROOT / "data/guide/geo.json"
META = ROOT / "data/guide/geo.meta.json"
MANY = 4            # 两章之间先修关系达到几条，算“联系较多”


class Invalid(Exception):
    def __init__(self, problems):
        super().__init__("；".join(problems))
        self.problems = problems


def sha(b):
    # Windows 检出时可能把换行改成 CRLF，不应因此判为版本不符
    return hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest()


def some(ids, n=5):
    ids = sorted(ids)
    return "、".join(ids[:n]) + (f" 等 {len(ids)} 个" if len(ids) > n else "")


def check(graph, geo, canvas):
    """返回发现的问题。空列表表示可以载入。"""
    bad = []
    ids = [n["id"] for n in graph["nodes"]]
    N, P = set(ids), set(geo["pt"])
    if len(ids) != len(N):
        bad.append("图谱中有重复的知识点编号：" + some(i for i, c in Counter(ids).items() if c > 1))
    if N - P:
        bad.append("坐标中缺少知识点：" + some(N - P))
    if P - N:
        bad.append("图谱中缺少知识点：" + some(P - N))
    E = [e for e in graph["edges"] if e["status"] == "accepted"]
    dup = [i for i, c in Counter(e["id"] for e in graph["edges"]).items() if c > 1]
    if dup:
        bad.append("关系编号重复：" + some(dup))
    lost = [e["id"] for e in graph["edges"] if e["from"] not in N or e["to"] not in N]
    if lost:
        bad.append("图谱中有关系指向不存在的知识点：" + some(lost))
    lost = [f"{a}→{b}" for a, _, b in geo["edges"] if a not in P or b not in P]
    if lost:
        bad.append("坐标文件中有关系指向不存在的知识点：" + some(lost))
    a, b = Counter((e["from"], e["type"], e["to"]) for e in E), Counter(map(tuple, geo["edges"]))
    if a != b:
        bad.append(f"两份文件的关系不一致：图谱多出 {sum((a - b).values())} 条，坐标文件多出 {sum((b - a).values())} 条")
    M, C = {m["id"]: m for m in graph["modules"]}, {c["id"] for c in graph["chapters"]}
    if set(M) != set(geo["mod"]) or C != set(geo["ch"]):
        bad.append("两份文件的章或主题不一致")
    wrong = [n["id"] for n in graph["nodes"] if n["id"] in P and (n["module"] != geo["pt"][n["id"]]["m"] or n["module"] not in M or str(M[n["module"]]["chapter"]) != str(geo["pt"][n["id"]]["ch"]))]
    if wrong:
        bad.append("知识点所属的章或主题不一致：" + some(wrong))
    out = [i for i, p in geo["pt"].items() if not (0 <= p["x"] <= canvas[0] and 0 <= p["y"] <= canvas[1])]
    if out:
        bad.append("坐标超出画布：" + some(out))
    if any(x not in C for k in geo["bridges"] for x in k.split("-")):
        bad.append("桥位指向不存在的章")
    return bad


def links(graph):
    """两章之间的先修关系，不分方向。只保留联系较多的。"""
    ch = {m["id"]: int(m["chapter"]) for m in graph["modules"]}
    at = {n["id"]: ch[n["module"]] for n in graph["nodes"]}
    L = {}
    for e in graph["edges"]:
        a, b = at[e["from"]], at[e["to"]]
        if e["status"] == "accepted" and e["type"] == "prerequisite" and a != b:
            L.setdefault((min(a, b), max(a, b)), []).append(e["id"])
    return {k: v for k, v in L.items() if len(v) >= MANY}


def src(s):
    return {"sec": s["section"], "pg": s["printed"], "pdf": s["pdf"], "box": [x["box"] for x in s["spans"] if x["pdf"] == s["pdf"] and "box" in x]}


def build(graph, geo, meta):
    L = links(graph)
    ch = {m["id"]: int(m["chapter"]) for m in graph["modules"]}
    nodes = []
    for n in graph["nodes"]:
        p = geo["pt"][n["id"]]
        nodes.append({"id": n["id"], "x": p["x"], "y": p["y"], "name": n["name"], "alias": n["aliases"], "en": n["en"], "type": n["type"], "core": n["level"] == "core",
                      "m": n["module"], "ch": ch[n["module"]], "def": n["definition"], "basis": n["basis"], "src": [src(s) for s in n["sources"][:1]]})
    edges = []
    for e in graph["edges"]:
        if e["status"] == "accepted":
            c = e["check"]
            edges.append({"id": e["id"], "from": e["from"], "to": e["to"], "type": e["type"], "reason": e["reason"], "basis": e["basis"], "direct": e.get("direct", True),
                          "by": c["by"], "was": e.get("was"), "note": c.get("note") or c.get("why") or "", "src": [src(s) for s in e["sources"][:1]]})
    return {
        "course": graph["title"], "book": graph["source"]["name"], "canvas": meta["canvas"],
        "version": {"graph": meta["graph_sha256"][:12], "geo": meta["geo_sha256"][:12]},
        "land": geo["land"], "river": geo["river"],
        "chapters": [{"id": int(c["id"]), "title": c["title"], "pg": c["printed"], "poly": geo["ch"][c["id"]]["poly"], "at": geo["ch"][c["id"]]["cx"], "n": geo["ch"][c["id"]]["n"]} for c in graph["chapters"]],
        "topics": [{"id": m["id"], "ch": int(m["chapter"]), "title": m["title"], "poly": geo["mod"][m["id"]]["poly"], "at": geo["mod"][m["id"]]["c"], "n": geo["mod"][m["id"]]["n"]} for m in graph["modules"]],
        "nodes": nodes, "edges": edges,
        "links": [{"a": a, "b": b, "edges": v, "bridge": geo["bridges"].get(f"{a}-{b}")} for (a, b), v in sorted(L.items())],
    }


@lru_cache(4)
def _load(graph, geo, meta, stamp):
    g, p, m = (Path(x).read_bytes() for x in (graph, geo, meta))
    m = json.loads(m)
    bad = [f"{name}版本不符：应为 {m[k][:12]}，实为 {sha(b)[:12]}" for name, k, b in (("图谱", "graph_sha256", g), ("坐标", "geo_sha256", p)) if sha(b) != m[k]]
    g, p = json.loads(g), json.loads(p)
    bad += check(g, p, m["canvas"])
    if bad:
        raise Invalid(bad)
    return json.dumps(build(g, p, m), ensure_ascii=False, separators=(",", ":")).encode()


def load(graph=GRAPH, geo=GEO, meta=META):
    """返回可直接发送的 JSON。文件未变时使用上次的结果。"""
    f = [Path(x) for x in (graph, geo, meta)]
    return _load(*map(str, f), tuple((x.stat().st_mtime_ns, x.stat().st_size) for x in f))
