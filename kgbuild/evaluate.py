"""质量评价。读取已生成的图谱，不改动它。

依据分三类，证据强度不同，报告中分开呈现：
  规则核对——引文、结构、留出的书末索引，可复算；
  模型评审——与生成者不同的模型抽样判断，混入已知错误以测出评审自身的漏判率；
  人工复核——由人抽样填写，见 evaluation/manual.json。
"""
import random
import re
from collections import Counter, defaultdict

from .llm import Invalid, parse_json, prompt
from .stages.relate import SAY
from .text import find_quote, jac, name_key

JUDGE = "你是严谨的学科评审专家。"


def index_terms(ws):
    """书末索引中的术语。生成阶段从未读取。"""
    out, seen = [], set()
    for p in ws.read("book/withheld.json")["pages"]:
        for b in p["blocks"]:
            if b["type"] not in ("index", "table", "para") or "//" in b["text"]:      # 含 // 的是函数索引
                continue
            for x in b["text"].split("\n"):
                m = re.match(r"\s*\|?\s*(.+?)\s*[|…·.\s]+\s*(\d+(?:\s*[,，、]\s*\d+)*)\s*\|?\s*$", x)
                if not m:
                    continue
                t = m[1].strip(" |*")
                e = re.search(r"[（(]([A-Za-z][^）)]*)[）)]\s*$", t)
                zh = re.sub(r"[（(][A-Za-z][^）)]*[）)]\s*$", "", t).strip()
                zh = re.sub(r"\s+[A-Z]{2,}$", "", zh)
                k = name_key(zh)
                if not x.strip().startswith("[") and re.search(r"[\u4e00-\u9fff]", zh) and k not in seen:
                    seen.add(k)
                    out.append({"term": zh, "en": e[1] if e else "", "pages": [int(v) for v in re.findall(r"\d+", m[2])]})
    return out


def strict(terms, nodes):
    I = defaultdict(list)
    for n in nodes:
        for x in [n["name"], *n["aliases"]]:
            for k in {name_key(x), re.sub(r"\s", "", x).lower()}:
                I[k].append(n)
    return {t["term"]: I.get(name_key(t["term"])) or I.get(name_key(re.sub(r"[（）()]", "", t["term"]))) or [] for t in terms}


def index_test(ws, llm, g):
    T, N = index_terms(ws), g["nodes"]
    if not T:
        return None
    hit = strict(T, N)
    miss = [t for t in T if not hit[t["term"]]]
    by = {n["id"]: n for n in N}

    def near(t):
        def s(n):
            pg = any(abs(x["printed"] - p) <= 1 for x in n["sources"] + n["facts"] for p in t["pages"])
            return max(jac(name_key(t["term"]), name_key(x)) for x in [n["name"], *n["aliases"]]) + .35 * pg + .5 * (t["term"] in n["definition"] + "".join(f["text"] for f in n["facts"]))
        return sorted(N, key=s, reverse=True)[:7]

    def one(bt):
        L, ids = [], {}
        for i, t in enumerate(bt, 1):
            ids[f"t{i}"] = t
            L.append(f"t{i}　{t['term']}（{t['en']}，第 {t['pages']} 页）\n" + "\n".join(f"   {n['id']}｜{n['name']}（{'、'.join(n['aliases'][:4])}）｜{n['definition'][:120]}｜{'；'.join(f['aspect'] + '：' + f['text'][:50] for f in n['facts'][:4])}" for n in near(t)))

        def check(o):
            d = {x.get("id"): x for x in parse_json(o)}
            if any((d.get(i) or {}).get("verdict") not in ("same", "covered", "absent") for i in ids):
                raise Invalid("有术语没有判断")
            return [{**d[i], "term": t["term"]} for i, t in ids.items()]
        return llm.ask("judge", prompt("judge_term", book=g["title"], items="\n\n".join(L)), JUDGE, check=check, tag="评价·索引")
    J = {x["term"]: x for r in llm.map("evaluate", [miss[i:i + 15] for i in range(0, len(miss), 15)], one) for x in r} if miss else {}
    rows, page_ok, page_n = [], 0, 0
    for t in T:
        n = hit[t["term"]][0] if hit[t["term"]] else by.get(J[t["term"]].get("node")) if J[t["term"]]["verdict"] != "absent" else None
        v = "name" if hit[t["term"]] else J[t["term"]]["verdict"]
        near_pg = bool(n) and any(abs(x["printed"] - p) <= 1 for x in n["sources"] + n["facts"] for p in t["pages"])
        if v == "name":
            page_n, page_ok = page_n + 1, page_ok + near_pg
        rows.append({**t, "verdict": v, "node": n["name"] if n else None, "page_match": near_pg})
    c = Counter(r["verdict"] for r in rows)
    return {"terms": len(T), "by_name": c["name"], "same": c["same"], "covered": c["covered"], "absent": c["absent"], "strict_recall": round(c["name"] / len(T), 4), "node_recall": round((c["name"] + c["same"]) / len(T), 4),
            "content_recall": round(1 - c["absent"] / len(T), 4), "page_agreement": round(page_ok / max(1, page_n), 4), "rows": rows}


def quotes(ws, g):
    B = {b["id"]: b["text"] for b in ws.read("book/blocks.json")}
    c = Counter()
    for o in g["nodes"] + g["edges"]:
        for s in o["sources"] + o.get("facts", []):
            h = find_quote(s["quote"], [(s["block"], B[s["block"]])])
            c[h[1] if h else "missing"] += 1
    return dict(c)


def sample(L, k, key, rnd):
    """按 key 分层，比例抽样，每层至少一个。"""
    G = defaultdict(list)
    for x in L:
        G[key(x)].append(x)
    out = []
    for v in G.values():
        rnd.shuffle(v)
        out += v[:max(1, round(k * len(v) / len(L)))]
    return out


def panel(ws, llm, g, k=120):
    """独立评审：每批约六分之一是故意弄错的对照项，用来衡量评审本身是否可信。"""
    rnd, B = random.Random(20), {b["id"]: b["text"] for b in ws.read("book/blocks.json")}
    N = {n["id"]: n for n in g["nodes"]}
    S = [{"n": n, "def": n["definition"], "fake": False} for n in sample([n for n in g["nodes"] if n["sources"]], k, lambda n: n["type"], rnd)]
    same = defaultdict(list)
    for n in g["nodes"]:
        same[n["module"]].append(n)
    for x in rnd.sample(S, len(S) // 5):
        o = rnd.choice([m for m in same[x["n"]["module"]] if m["id"] != x["n"]["id"]] or g["nodes"])
        S.append({"n": x["n"], "def": o["definition"], "fake": True})        # 张冠李戴：换成同模块另一节点的定义
    rnd.shuffle(S)

    def node_batch(b):
        L = []
        for i, x in enumerate(b, 1):
            src = {s["block"] for s in x["n"]["sources"]}
            L.append(f"t{i}　名称：{x['n']['name']}　类型：{x['n']['type']}\n定义：{x['def']}\n教材原文：" + "\n".join(B[s][:1500] for s in list(src)[:3]))

        def check(o):
            d = {y.get("id"): y for y in parse_json(o)}
            if any((d.get(f"t{i}") or {}).get("support") not in ("full", "partial", "none") for i in range(1, len(b) + 1)):
                raise Invalid("有条目没有判断")
            return [{"name": x["n"]["name"], "fake": x["fake"], **{q: d[f"t{i}"].get(q) for q in ("support", "grain", "name_ok", "why")}, "name_clear": d[f"t{i}"].get("name")} for i, x in enumerate(b, 1)]
        return llm.ask("judge", prompt("judge_node", book=g["title"], items="\n\n".join(L)), JUDGE, check=check, tag="评价·节点")
    nodes = [y for r in llm.map("evaluate", [S[i:i + 10] for i in range(0, len(S), 10)], node_batch) for y in r]

    A = [e for e in g["edges"] if e["status"] == "accepted"]
    T = [{"e": e, "a": e["from"], "b": e["to"], "fake": False} for e in sample(A, k, lambda e: e["type"], rnd)]
    for x in rnd.sample([t for t in T if t["e"]["type"] != "contrasts"], len(T) // 5):
        T.append({**x, "a": x["b"], "b": x["a"], "fake": True} if rnd.random() < .5 else {**x, "b": rnd.choice(same[N[x["b"]]["module"]])["id"], "fake": True})     # 方向颠倒，或终点换成同模块的另一节点
    T = [t for t in T if t["a"] != t["b"]]
    rnd.shuffle(T)

    def edge_batch(b):
        L = [f"t{i}　{SAY[x['e']['type']].format(a=N[x['a']]['name'], b=N[x['b']]['name'])}\n  {N[x['a']]['name']}：{N[x['a']]['definition'][:200]}\n  {N[x['b']]['name']}：{N[x['b']]['definition'][:200]}" for i, x in enumerate(b, 1)]

        def check(o):
            d = {y.get("id"): y for y in parse_json(o)}
            if any((d.get(f"t{i}") or {}).get("valid") not in ("yes", "no") for i in range(1, len(b) + 1)):
                raise Invalid("有条目没有判断")
            return [{"from": N[x["a"]]["name"], "type": x["e"]["type"], "to": N[x["b"]]["name"], "fake": x["fake"], "basis": x["e"]["basis"], **{q: d[f"t{i}"].get(q) for q in ("valid", "useful", "why")}} for i, x in enumerate(b, 1)]
        return llm.ask("judge", prompt("judge_edge", book=g["title"], items="\n\n".join(L)), JUDGE, check=check, tag="评价·关系")
    edges = [y for r in llm.map("evaluate", [T[i:i + 15] for i in range(0, len(T), 15)], edge_batch) for y in r]
    r = lambda L, f: round(sum(map(f, L)) / len(L), 4) if L else None
    n0, n1, e0, e1 = [x for x in nodes if not x["fake"]], [x for x in nodes if x["fake"]], [x for x in edges if not x["fake"]], [x for x in edges if x["fake"]]
    return {"nodes": {"sample": len(n0), "full": r(n0, lambda x: x["support"] == "full"), "partial": r(n0, lambda x: x["support"] == "partial"), "none": r(n0, lambda x: x["support"] == "none"), "grain": dict(Counter(x["grain"] for x in n0)), "name_vague": r(n0, lambda x: x["name_clear"] == "vague"),
                      "controls": len(n1), "controls_caught": r(n1, lambda x: x["support"] != "full")},
            "edges": {"sample": len(e0), "valid": r(e0, lambda x: x["valid"] == "yes"), "useful": r(e0, lambda x: x["valid"] == "yes" and x["useful"] == "yes"), "by_type": {t: [sum(x["valid"] == "yes" for x in e0 if x["type"] == t), sum(x["type"] == t for x in e0)] for t in sorted({x["type"] for x in e0})},
                      "controls": len(e1), "controls_caught": r(e1, lambda x: x["valid"] == "no")}, "rows": {"nodes": nodes, "edges": edges}}


def order(g):
    """先修关系与教材次序：全部顺着教材说明只是抄了目录。"""
    first = lambda n: min([s["pdf"] for s in n["sources"]] or [0])
    N = {n["id"]: n for n in g["nodes"]}
    E = [e for e in g["edges"] if e["type"] == "prerequisite" and e["status"] == "accepted" and N[e["from"]]["sources"] and N[e["to"]]["sources"]]
    adj = {(n["parent"], n["id"]) for n in g["nodes"] if n["parent"]}
    return {"prerequisites": len(E), "against_text_order": sum(first(N[e["from"]]) > first(N[e["to"]]) for e in E), "same_as_hierarchy": sum((e["from"], e["to"]) in adj or (e["to"], e["from"]) in adj for e in E),
            "nodes_with_prerequisite": len({e["to"] for e in E}), "nodes": len(N)}


def digitization(ws):
    c = [(int(p), v) for p, v in ws.read("layout/compare.json", {}).items() if v["kind"] == "body"]
    s = sorted(v["second"] for _, v in c if v.get("second") is not None)
    t = sorted(v["native"] for _, v in c if v.get("native") is not None)
    q = lambda L, x: L[min(len(L) - 1, int(len(L) * x))] if L else None
    return {"body_pages": len(c), "second_median": q(s, .5), "second_p5": q(s, .05), "second_min": q(s, 0), "native_median": q(t, .5), "flagged_missing": sum(bool(v.get("missing")) for _, v in c), "flagged_unsupported": sum(bool(v.get("unsupported")) for _, v in c)}


def run(ws, llm):
    g = ws.read("graph.json")
    prev = ws.read("evaluation/result.json", {})
    R = {**prev, "graph": g["checks"], "digitization": digitization(ws), "quotes": quotes(ws, g), "order": order(g), "index": index_test(ws, llm, g), "panel": panel(ws, llm, g)}
    # 查漏环节的贡献：同一份索引，分别在抽取后、查漏后计算逐字命中
    T = index_terms(ws)
    if T:
        E = [n for k in ws.read("extract/index.json") for n in ws.read(f"extract/{k}.json")["nodes"]]
        A = [n for m in ws.read("plan/modules.json")["modules"] if m["enabled"] for n in ws.read(f"audit/{m['id']}.json")["nodes"]]
        R["ablation_audit"] = {k: {"nodes": len(L), "index_by_name": sum(bool(v) for v in strict(T, L).values())} for k, L in (("extract", E), ("audit", A), ("final", g["nodes"]))}
    ws.write("evaluation/result.json", R)
    i, p = R["index"], R["panel"]
    print("引文", R["quotes"], "\n先修", R["order"], "\n数字化", R["digitization"])
    if i:
        print({k: v for k, v in i.items() if k != "rows"}, R["ablation_audit"])
    print(p["nodes"], p["edges"])
    return R
