"""自主图谱与星光图谱的比较。只能在自主图谱冻结之后运行；对两套图谱使用同一套代码、同一批评审和随机混排。

python -m atlas.compare builds/ds-c           比较，结果写入 evaluation/compare.json
python -m atlas.compare import builds/ds-c    把星光图谱导入为只读工作区，供工坊切换查看
"""
import json
import random
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

from kgbuild import evaluate as V, export
from kgbuild.llm import LLM, Invalid, parse_json
from kgbuild.stages.relate import scc
from kgbuild.text import find_quote, jac, name_key
from kgbuild.ws import Workspace

ROOT = Path(__file__).resolve().parents[1]
STAR = ROOT / "data/raw/knowledge_graph_GRAPH.json"


def load(builds):
    for r in builds:
        for f in sorted(Path(r).glob("*/evaluation/compare.json")):
            return {**json.loads(f.read_text(encoding="utf-8")), "workspace": f.parents[1].name}
    raise FileNotFoundError("还没有比较结果。需要星光图谱数据和已冻结的自主图谱，运行 python -m atlas.compare 工作区目录")


def star():
    """把星光图谱转成与自主图谱同构的最小结构；只改变形式，不改内容。段落号经教材分段表换算成页码。"""
    g, P = json.loads(STAR.read_text(encoding="utf-8")), json.loads((ROOT / "data/derived/paras.json").read_text(encoding="utf-8"))
    N, seen = [], Counter()

    def walk(L, depth, parent, chapter):
        for n in L:
            seen[n["nodeName"]] += 1
            i = f"s{len(N) + 1}"
            c = chapter or n["nodeName"]
            pages = [int(P[s["para"]]["page"]) for s in n.get("sources") or [] if s["para"] < len(P) and re.fullmatch(r"-?\d+", str(P[s["para"]]["page"]))]
            N.append({"id": i, "name": n["nodeName"], "aliases": [], "definition": n["description"], "objective": n["objective"], "facts": [], "basis": "inferred" if n["inferred"] else "textbook", "depth": depth, "parent": parent, "chapter": c,
                      "sources": [{"printed": p, "quote": s["quote"]} for p, s in zip(pages, n.get("sources") or [])]})
            walk(n.get("children") or [], depth + 1, i, c)
    walk(g["nodeList"], 1, None, None)
    by = {}
    for n in N:
        by.setdefault(n["name"], n["id"])
    E = [{"from": by[s["outNodeName"]], "type": {"先修": "prerequisite", "相关": "related", "同义": "synonym"}.get(s["edgeName"], s["edgeName"]), "to": by[t], "status": "accepted"} for s in g["spoList"] for t in s["inNodeNames"] if s["outNodeName"] in by and t in by]
    return {"title": g["name"], "nodes": N, "edges": E, "modules": len(g["modules"])}, sum(v - 1 for v in seen.values() if v > 1)


def shape(N, E, chapter):
    by, pre = {n["id"]: n for n in N}, [e for e in E if e["type"] == "prerequisite"]
    pc = {(n["parent"], n["id"]) for n in N if n["parent"]}
    sib = lambda a, b: by[a]["parent"] and by[a]["parent"] == by[b]["parent"]
    first = lambda i: min([s["printed"] for s in by[i]["sources"]] or [0])
    have = {e["to"] for e in pre}
    d = Counter(x for e in E for x in (e["from"], e["to"]))
    return {"nodes": len(N), "edges": len(E), "by_type": dict(Counter(e["type"] for e in E)), "prerequisites": len(pre), "prereq_equals_hierarchy": sum((e["from"], e["to"]) in pc or (e["to"], e["from"]) in pc for e in pre), "prereq_between_siblings": sum(bool(sib(e["from"], e["to"])) for e in pre),
            "prereq_against_text": sum(bool(first(e["from"]) and first(e["to"]) and first(e["from"]) > first(e["to"])) for e in pre), "cross_chapter": sum(chapter(by[e["from"]]) != chapter(by[e["to"]]) for e in E), "nodes_with_prereq": len(have), "no_semantic_edge": sum(not d[n["id"]] for n in N),
            "inferred": sum(n["basis"] == "inferred" for n in N), "with_quote": sum(bool(n["sources"]) for n in N), "cycles": len(scc([(e["from"], e["to"]) for e in pre])), "def_chars_median": sorted(len(n["definition"]) for n in N)[len(N) // 2]}


def rank(n, L, k=7):
    pg = {s["printed"] for s in n["sources"]}
    nk = name_key(n["name"])

    def s(m):
        a = max(jac(nk, name_key(x)) for x in [m["name"], *m["aliases"]])
        return a + .3 * any(abs(p - q["printed"]) <= 1 for p in pg for q in m["sources"]) + .8 * jac(name_key(n["definition"]), name_key(m["definition"])) + .3 * (nk in m["definition"] + "".join(f["text"] for f in m["facts"]))
    return sorted(L, key=s, reverse=True)[:k]


def ask(llm, file, items, size, check1, tag, role="judge", **kw):
    """分批评审。items: [(文字, 附带数据)]；check1(结果, 数据) 返回整理后的结果或 None。"""
    T = (Path(__file__).parent / file).read_text(encoding="utf-8")
    for k, v in kw.items():
        T = T.replace("{{" + k + "}}", v)

    def one(b):
        def check(o):
            d = {x.get("id"): x for x in parse_json(o)}
            R = [check1(d.get(f"t{i}") or {}, x[1]) for i, x in enumerate(b, 1)]
            if any(r is None for r in R):
                raise Invalid("有条目没有判断")
            return R
        return llm.ask(role, T.replace("{{items}}", "\n\n".join(f"t{i}　{x[0]}" for i, x in enumerate(b, 1))), V.JUDGE, check=check, tag=tag)
    return [y for r in llm.map("compare", [items[i:i + size] for i in range(0, len(items), size)], one) for y in r]


def match(llm, A, B, title, tag):
    """A 中每个节点在 B 中有没有对应。名称相同的直接算，其余交评审。"""
    I = defaultdict(list)
    for m in B:
        for x in [m["name"], *m["aliases"]]:
            I[name_key(x)].append(m)
    out, rest = {}, []
    for n in A:
        h = next((I[name_key(x)][0] for x in [n["name"], *n["aliases"]] if I.get(name_key(x))), None)
        if h:
            out[n["id"]] = ("same", h["id"])
        else:
            c = rank(n, B)
            rest.append((f"{n['name']}：{n['definition'][:130]}\n" + "\n".join(f"   {m['id']}｜{m['name']}｜{m['definition'][:110]}" + (f"｜{'；'.join(f['aspect'] for f in m['facts'][:6])}" if m["facts"] else "") for m in c), (n["id"], {m["id"] for m in c})))
    named = len(out)
    for i, v, m in ask(llm, "prompts_match.md", rest, 20, lambda x, d: (d[0], x["verdict"], x.get("node") if x.get("node") in d[1] else None) if x.get("verdict") in ("same", "part", "absent") else None, tag, book=title):
        out[i] = (v if m or v == "absent" else "absent", m)
    return out, named


def exam(llm, A, B, title):
    c = sqlite3.connect(f"file:{ROOT / 'data/study/index.db'}?mode=ro", uri=True)
    rows = c.execute("SELECT id,stem,sub,kp FROM exam ORDER BY id").fetchall()
    rnd = random.Random(5)
    rows = sorted(rnd.sample(rows, min(100, len(rows))))

    def top(L, text):                                             # 同一检索函数：题干与人工标注的考点名对名称、别名、定义做字面匹配
        k = name_key(text)
        g = {k[i:i + 2] for i in range(len(k) - 1)}

        def s(n):
            nm = max(len(g & {x[i:i + 2] for i in range(len(x) - 1)}) / max(2, len(x) - 1) for x in map(name_key, [n["name"], *n["aliases"]]))
            t = name_key(n["definition"] + "".join(f["text"] for f in n["facts"]))
            nm += .5 * any(x and x in k for x in map(name_key, [n["name"], *n["aliases"]]))       # “栈”“堆”这类短名称
            return nm + len(g & {t[i:i + 2] for i in range(len(t) - 1)}) / (len(g) + 1)
        return sorted(L, key=s, reverse=True)[:8]
    items = []
    for i, stem, sub, kp in rows:
        f = rnd.random() < .5
        a, b = top(A, stem + (sub or "") + kp.split("::")[-1]), top(B, stem + (sub or "") + kp.split("::")[-1])
        x, y = (b, a) if f else (a, b)
        S = lambda L: "；".join(f"{n['name']}（{n['definition'][:45]}）" for n in L)
        items.append((f"{stem}{'　' + sub if sub else ''}\n  甲：{S(x)}\n  乙：{S(y)}", (i, f, [n["id"] for n in a], [n["id"] for n in b])))
    R = ask(llm, "prompts_exam.md", items, 10, lambda x, d: {"id": d[0], "auto": x["yi" if d[1] else "jia"], "star": x["jia" if d[1] else "yi"], "why": x.get("why", ""), "auto_top": d[2], "star_top": d[3]} if {x.get("jia"), x.get("yi")} <= {"yes", "partial", "no"} else None, "比较·真题")
    return {"questions": len(R), "auto": dict(Counter(r["auto"] for r in R)), "star": dict(Counter(r["star"] for r in R)), "rows": R}


def edges(llm, auto, st, title, k=100):
    """只比较两边都有的先修关系：各抽样 k 条混排，由两个不同的模型分别评审。"""
    rnd, out = random.Random(11), {}
    pool = []
    for tag, g in (("auto", auto), ("star", st)):
        N = {n["id"]: n for n in g["nodes"]}
        E = [e for e in g["edges"] if e["type"] == "prerequisite" and e["status"] == "accepted"]
        pool += [(tag, N[e["from"]], N[e["to"]]) for e in rnd.sample(E, min(k, len(E)))]
    rnd.shuffle(pool)
    items = [(V.SAY["prerequisite"].format(a=a["name"], b=b["name"]) + f"\n  {a['name']}：{a['definition'][:160]}\n  {b['name']}：{b['definition'][:160]}", (t, a["name"], b["name"])) for t, a, b in pool]
    for role in ("judge", "relate"):
        R = ask(llm, "../kgbuild/prompts/judge_edge.md", items, 20, lambda x, d: {"g": d[0], "from": d[1], "to": d[2], "valid": x["valid"], "useful": x.get("useful"), "why": x.get("why", "")} if x.get("valid") in ("yes", "no") else None, "比较·先修", role, book=title)
        out[llm.cfg["models"][role]] = {t: {"n": sum(r["g"] == t for r in R), "valid": round(sum(r["g"] == t and r["valid"] == "yes" for r in R) / sum(r["g"] == t for r in R), 4), "useful": round(sum(r["g"] == t and r["valid"] == "yes" and r["useful"] == "yes" for r in R) / sum(r["g"] == t for r in R), 4)} for t in ("auto", "star")} | {"rows": R}
    return out


def run(root):
    ws = Workspace(root)
    m, bad, _ = export.verify(ws)
    if bad:
        raise SystemExit("冻结版本已被改动，不能比较")
    g, (s, dup), llm = ws.read(f"releases/{m['release']}/graph.json"), star(), LLM(ws)
    ch = {x["id"]: x["chapter"] for x in g["modules"]}
    R = {"release": m["release"], "graph_sha256": m["graph_sha256"], "auto": shape(g["nodes"], [e for e in g["edges"] if e["status"] == "accepted"], lambda n: ch[n["module"]]), "star": {**shape(s["nodes"], s["edges"], lambda n: n["chapter"]), "duplicate_names": dup}}
    L = [n for n in s["nodes"] if n["depth"] >= 3]                 # 统计“星光的知识点”时不含章、模块两层目录
    whole = s["nodes"]                                             # 但检查星光“有没有”某内容时，章、模块节点也算有
    print("比较", len(g["nodes"]), "与", len(L))
    a, an = match(llm, g["nodes"], whole, g["title"], "比较·自主→星光")
    b, bn = match(llm, L, g["nodes"], g["title"], "比较·星光→自主")
    R["match"] = {"auto_in_star": {**Counter(v for v, _ in a.values()), "by_name": an, "total": len(a)}, "star_in_auto": {**Counter(v for v, _ in b.values()), "by_name": bn, "total": len(b)}}
    NA, NS = {n["id"]: n for n in g["nodes"]}, {n["id"]: n for n in s["nodes"]}
    R["pairs"] = {"auto": {i: list(v) for i, v in a.items()}, "star": {i: list(v) for i, v in b.items()}}
    R["star_nodes"] = [{k: n[k] for k in ("id", "name", "definition", "basis", "chapter", "depth", "parent")} | {"pages": [q["printed"] for q in n["sources"]], "quote": (n["sources"] or [{"quote": ""}])[0]["quote"]} for n in s["nodes"]]
    R["star_edges"] = [[e["from"], e["type"], e["to"]] for e in s["edges"]]
    # 两端都能对应的先修：方向是否一致
    pa = {(e["from"], e["to"]) for e in g["edges"] if e["type"] == "prerequisite" and e["status"] == "accepted"}
    G = defaultdict(set)
    for x, y in pa:
        G[x].add(y)

    def reach(x, y):
        st, seen = [x], set()
        while st:
            v = st.pop()
            if v == y:
                return True
            if v not in seen:
                seen.add(v)
                st += G[v]
        return False
    c = Counter()
    for e in s["edges"]:
        if e["type"] == "prerequisite":
            x, y = b.get(e["from"], ("", None)), b.get(e["to"], ("", None))
            if x[0] != "same" or y[0] != "same" or x[1] == y[1]:
                c["not_comparable"] += 1
            else:
                c["same" if (x[1], y[1]) in pa else "implied" if reach(x[1], y[1]) else "reversed" if reach(y[1], x[1]) else "missing"] += 1
    R["prereq_overlap"] = dict(c)
    # 星光引文在本次转写中能否找到（检验两套教材文本，而不是评判对错）
    B = defaultdict(list)
    for x in ws.read("book/blocks.json"):
        for sp in x["spans"]:
            B[sp["pdf"] - g["source"]["page_offset"]].append((x["id"], x["text"]))
    q = Counter()
    for n in s["nodes"]:
        for x in n["sources"]:
            h = find_quote(x["quote"], [y for p in (x["printed"], x["printed"] - 1, x["printed"] + 1) for y in B[p]])
            q[h[1] if h else "missing"] += 1
    R["star_quotes_in_new_transcript"] = dict(q)
    ix = V.index_test(ws, llm, {"title": g["title"], "nodes": whole})
    ia = ws.read("evaluation/result.json")["index"]
    R["index"] = {k: {x: v[x] for x in ("terms", "by_name", "same", "covered", "absent")} for k, v in (("auto", ia), ("star", ix))}
    R["index_absent"] = {"auto": [r["term"] for r in ia["rows"] if r["verdict"] == "absent"], "star": [r["term"] for r in ix["rows"] if r["verdict"] == "absent"]}
    R["edges"] = edges(llm, g, s, g["title"])
    R["exam"] = exam(llm, g["nodes"], whole, g["title"])
    ws.write("evaluation/compare.json", R)
    print(json.dumps({k: v for k, v in R.items() if k not in ("pairs", "star_nodes", "star_edges", "edges", "exam")}, ensure_ascii=False, indent=1))
    print({k: {t: v[t] for t in ("auto", "star")} for k, v in R["edges"].items()}, {k: v for k, v in R["exam"].items() if k != "rows"})


def native(root, like):
    """把星光图谱写成一个只读工作区，供图谱工坊切换查看。类型、级别等原图谱没有的信息标为未分类，不补写。"""
    raw, (s, _) = json.loads(STAR.read_text(encoding="utf-8")), star()
    w, src = Workspace(like), Path(root)
    g0 = w.read("graph.json")
    off, mod, chap = g0["source"]["page_offset"], [], []
    title = {m["moduleId"]: m["title"] for m in raw["modules"]}
    N, by, cur = [], {n["id"]: n for n in s["nodes"]}, {}

    def flat(L):
        for n in L:
            yield n
            yield from flat(n.get("children") or [])
    for n, r in zip(s["nodes"], flat(raw["nodeList"])):
        if n["depth"] == 1:
            chap.append({"id": str(len(chap) + 1), "title": n["name"], "printed": 1, "pdf": 1 + off, "modules": []})
        m = r.get("moduleId") if r.get("moduleId") in title else f"c{len(chap)}"
        if m not in cur:
            cur[m] = 1
            mod.append({"id": m, "title": title.get(m, chap[-1]["title"]), "aim": "", "chapter": chap[-1]["id"], "sections": []})
            chap[-1]["modules"].append(m)
        S = [{"role": "definition", "block": "", "quote": q["quote"], "match": "exact", "section": "", "printed": q["printed"], "pdf": q["printed"] + off, "spans": []} for q in n["sources"]]
        N.append({"id": n["id"], "name": n["name"], "type": "unspecified", "aliases": [], "en": "", "level": "unspecified", "definition": n["definition"], "objective": n["objective"], "basis": n["basis"], "module": m, "also_in": [], "parent": n["parent"], "sources": S, "facts": [], "mentioned_in": [], "history": {}})
    E = [{"id": f"r{i}", **e, "reason": "原图谱没有附理由。", "basis": "inferred", "origin": "imported", "direct": True, "check": {}, "sources": []} for i, e in enumerate(s["edges"], 1)]
    g = {"format": g0["format"], "title": "星光图谱（只读）", "subject": "", "audience": "", "goal": raw["goal"], "readonly": True, "source": {**g0["source"], "name": "星光图谱导出（knowledge_graph_GRAPH.json）"}, "generated": {"at": "", "pipeline": "外部导入", "models": {}, "corrections": 0}, "chapters": chap, "sections": [], "modules": mod, "nodes": N, "edges": E, "checks": {}}
    src.mkdir(parents=True, exist_ok=True)
    (src / "graph.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    (src / "build.json").write_text(json.dumps({**w.build, "imported": True}, ensure_ascii=False, indent=1), encoding="utf-8")
    pdf = src / "source.pdf"
    if not pdf.exists():
        try:
            pdf.symlink_to(Path(like).resolve() / "source.pdf")
        except OSError:                                          # Windows 默认不允许建链接
            pdf.write_bytes((Path(like) / "source.pdf").read_bytes())
    print("已写入", src, len(N), len(E))


if __name__ == "__main__":
    if sys.argv[1:2] == ["import"]:
        native(ROOT / "builds/xingguang", sys.argv[2] if len(sys.argv) > 2 else "builds/ds-c")
        sys.exit()
    run(sys.argv[1] if len(sys.argv) > 1 else "builds/ds-c")
