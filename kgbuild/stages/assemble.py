"""组装原生图谱、施加人工修正、做结构校验。"""
import re
from collections import Counter, defaultdict

from ..text import full_key
from ..ws import VERSION, now, sha
from .relate import scc


def nid(name):
    """编号由名称决定：重新生成时同名知识点编号不变，学习记录不会断链。"""
    return "k" + sha(full_key(name))[:10]


def run(ws, llm):
    book, plan = ws.read("book/book.json"), ws.read("plan/modules.json")
    B = {b["id"]: b for b in ws.read("book/blocks.json")}
    N, E = ws.read("resolve/nodes.json"), [r for r in ws.read("relate/relations.json")]
    mods = [m for m in plan["modules"] if m["enabled"]]
    sect = {s["id"]: s for s in book["sections"]}
    ment = ws.read("relate/mentions.json", {})

    def src(e):
        b = B[e["block"]]
        return {**e, "section": b["section"], "printed": b["printed"], "pdf": b["spans"][0]["pdf"], "spans": b["spans"]}
    new, nodes = {}, []
    for n in N:
        i = nid(n["name"])
        assert i not in new.values(), n["name"]
        new[n["key"]] = i
    for n in N:
        S = [src(e) for e in n["evidence"]]
        nodes.append({"id": new[n["key"]], "name": n["name"], "type": n["type"], "aliases": n["aliases"], "en": n["en"], "level": n["level"], "definition": n["definition"], "objective": n["objective"], "basis": n["basis"],
                      "module": n["module"], "also_in": n["modules"][1:], "parent": new.get(n["parent"]), "sources": S, "facts": [src(f) for f in n["facts"]], "mentioned_in": ment.get(n["key"], [])[:60],
                      "history": {"added_by": n.get("added_by", "extract"), "merged": len(n["merged"])}})
    edges = [{**{k: v for k, v in r.items() if k not in ("evidence", "from", "to")}, "from": new[r["from"]], "to": new[r["to"]], "sources": [src(e) for e in r["evidence"]]} for r in E]
    applied = correct(ws, nodes, edges, mods)

    by = {n["id"]: n for n in nodes}
    P = {m["id"]: m for m in mods}
    ch = [s for s in book["sections"] if s["level"] == 1]
    chapters = [{"id": s["id"], "title": s["title"], "printed": s["printed"], "pdf": s["pdf"], "modules": [m["id"] for m in mods if m["chapter"] == s["id"]]} for s in ch]
    st = ws.build
    g = {"format": "kemai-kg/1", "title": plan["title"], "subject": plan["subject"], "audience": plan.get("audience", ""), "goal": plan["goal"],
         "source": {**st["source"], "pages": book["pages"], "page_offset": book["page_offset"]},
         "generated": {"at": now(), "pipeline": VERSION, "models": ws.cfg["models"], "corrections": applied},
         "chapters": [c for c in chapters if c["modules"]], "sections": [{k: s[k] for k in ("id", "title", "level", "parent", "optional", "printed", "pdf")} for s in book["sections"]],
         "modules": [{k: m[k] for k in ("id", "title", "aim", "chapter", "sections")} for m in mods],
         "nodes": nodes, "edges": edges}
    g["checks"] = validate(g, B)
    ws.write("graph.json", g)
    c = g["checks"]
    ws.event("assemble", f"{len(nodes)} 个知识点，{c['accepted']} 条采纳关系（跨章 {c['cross_chapter']}），{c['disputed']} 条存疑；有教材引文的节点 {c['nodes_with_source']}；结构问题 {len(c['problems'])} 项")


def correct(ws, nodes, edges, mods):
    """重放人工修正。节点按编号或名称指认，因此重新生成后仍能对上。"""
    n_ok = 0
    for r in ws.corrections("node"):
        n = next((x for x in nodes if x["id"] == r.get("id") or full_key(x["name"]) == full_key(r.get("name", ""))), None)
        if not n:
            ws.event("assemble", f"修正未能应用：找不到知识点 {r.get('name') or r.get('id')}")
            continue
        op, n_ok = r["op"], n_ok + 1
        if op == "edit":
            n.update({k: v for k, v in r["set"].items() if k in ("name", "type", "aliases", "en", "level", "definition", "objective", "parent", "module")})
            n["reviewed"] = r["at"]
        elif op == "confirm":
            n["reviewed"] = r["at"]
        elif op in ("drop", "merge"):
            to = next((x for x in nodes if x["id"] == r.get("into")), None) if op == "merge" else None
            for x in nodes:
                if x["parent"] == n["id"]:
                    x["parent"] = to["id"] if to and to is not x else n["parent"]
            for e in list(edges):
                for k in ("from", "to"):
                    if e[k] == n["id"]:
                        e[k] = to["id"] if to else None
                if not e["from"] or not e["to"] or e["from"] == e["to"]:
                    edges.remove(e)
            if to:
                to["sources"] += n["sources"]
                to["aliases"].append(n["name"])
            nodes.remove(n)
    ids = {n["id"] for n in nodes}
    for r in ws.corrections("edge"):
        e = next((x for x in edges if (x["from"], x["type"], x["to"]) == (r["from"], r["type"], r["to"])), None)
        if r["op"] == "add" and not e and r["from"] in ids and r["to"] in ids:
            edges.append({"id": f"t{len(edges) + 1}", "from": r["from"], "type": r["type"], "to": r["to"], "reason": r.get("reason", ""), "basis": "teacher", "origin": "teacher", "status": "accepted", "check": {"by": "teacher"}, "sources": []})
            n_ok += 1
        elif e:
            e["status"], e["check"] = {"accept": "accepted", "reject": "rejected", "dispute": "disputed"}.get(r["op"], e["status"]), {**e["check"], "by": "teacher"}
            if r["op"] == "flip":
                e["from"], e["to"] = e["to"], e["from"]
            n_ok += 1
    return n_ok


def validate(g, blocks=None):
    N, E = {n["id"]: n for n in g["nodes"]}, [e for e in g["edges"] if e["status"] == "accepted"]
    ch, pr = {m["id"]: m["chapter"] for m in g["modules"]}, []
    names = Counter(full_key(n["name"]) for n in g["nodes"])
    pr += [f"名称重复：{k}" for k, v in names.items() if v > 1]
    pr += [f"{n['name']} 的上级不存在" for n in g["nodes"] if n["parent"] and n["parent"] not in N]
    pr += [f"关系端点不存在：{e['id']}" for e in g["edges"] if e["from"] not in N or e["to"] not in N]
    for t in ("prerequisite", "is_a"):
        for c in scc([(e["from"], e["to"]) for e in E if e["type"] == t]):
            pr.append(f"{t} 存在循环：{'、'.join(N[x]['name'] for x in list(c)[:6])}")
    deg = Counter(x for e in E for x in (e["from"], e["to"])) + Counter(n["parent"] for n in g["nodes"] if n["parent"])
    lone = [n["name"] for n in g["nodes"] if not deg[n["id"]] and not n["parent"]]
    x = [e for e in E if ch[N[e["from"]]["module"]] != ch[N[e["to"]]["module"]]]
    return {"problems": pr, "nodes": len(N), "accepted": len(E), "disputed": sum(e["status"] == "disputed" for e in g["edges"]), "rejected": sum(e["status"] == "rejected" for e in g["edges"]),
            "by_type": dict(Counter(n["type"] for n in g["nodes"])), "edges_by_type": dict(Counter(e["type"] for e in E)), "cross_chapter": len(x), "cross_module": sum(N[e["from"]]["module"] != N[e["to"]]["module"] for e in E),
            "nodes_with_source": sum(bool(n["sources"]) for n in g["nodes"]), "inferred_nodes": sum(n["basis"] == "inferred" for n in g["nodes"]), "edges_with_source": sum(bool(e["sources"]) for e in E), "isolated": lone}
