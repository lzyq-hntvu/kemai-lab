"""对照：两份结果的程序对比。只作描述，不判断好坏，也不用图谱关系检查 A 的对错。"""
from collections import Counter

from . import check, model, review


def basics(out, crit):
    """按知识点编号初步对照两份清单，供评阅人参考。编号没有出现，不等于内容没有覆盖。"""
    P = check.place(out)
    hit = lambda L: sorted({P[i] + 1 for i in L if i in P})
    return {"common": {c["id"]: hit(c["nodes"]) for c in crit["common"]}, "task": {c["id"]: {"chosen": hit(c["task_nodes"]), "base": hit(c["nodes"])} for c in crit["task"]}}


def pair(a, b, fz, crit):
    PA, PB, name = check.place(a), check.place(b), lambda i: fz.nodes[i]["name"]
    both = [i for i in PA if i in PB]
    sa, sb = ({i for i in o["stages"][o["start_stage"] - 1]["node_ids"]} for o in (a, b))
    chap = lambda P: Counter(fz.nodes[i]["chapter"] for i in P)
    ca, cb = chap(PA), chap(PB)
    flips = [(u, v) for u in both for v in both if PA[u] < PA[v] and PB[u] > PB[v]]
    # 起点相同的几对合并成一条，避免逐对罗列
    G = {}
    for u, v in flips:
        G.setdefault((PA[u], PA[v], PB[v], PB[u]), [set(), set()])
        G[PA[u], PA[v], PB[v], PB[u]][0].add(u)
        G[PA[u], PA[v], PB[v], PB[u]][1].add(v)
    order = lambda s, P: sorted(s, key=lambda i: (P[i], name(i)))
    cited, seen = [], set()
    for k, s in enumerate(b["stages"], 1):
        for c in s["order_basis"]:
            for i in c["edge_ids"]:
                e = fz.edges.get(i)
                row = {"id": i, "stage": k, "claim": c["claim"], "exists": bool(e)}
                if e:
                    inb, ina = check.edge_state(e, PB), check.edge_state(e, PA)
                    row |= {"type": e["type"], "from": e["from"], "to": e["to"], "indirect": e["indirect"], "disputed": e["disputed"], "in_B": inb, "in_A": ina, "trace": trace(inb, ina)}
                cited.append(row)
                seen.add(i)
    return {"shared": {"nodes": len(both), "only_a": order(set(PA) - set(PB), PA), "only_b": order(set(PB) - set(PA), PB), "both": order(both, PA), "a": len(PA), "b": len(PB)},
            "start": {"a": a["start_stage"], "b": b["start_stage"], "common": sorted(sa & sb), "same": bool(sa & sb)},
            "chapters": [{"id": c, "a": ca[c], "b": cb[c]} for c in sorted(set(ca) | set(cb), key=int)],
            "flips": [{"a_first": order(u, PA), "a_later": order(v, PA), "a": [x + 1, y + 1], "b": [z + 1, w + 1]} for (x, y, z, w), (u, v) in sorted(G.items(), key=lambda g: -len(g[1][0]) * len(g[1][1]))], "flip_pairs": len(flips),
            "cited": cited, "traced": Counter(r["trace"] for r in cited if r["exists"]), "stages_without_edges": [k for k, s in enumerate(b["stages"], 1) if not any(c["edge_ids"] for c in s["order_basis"])],
            "basics": {"A": basics(a, crit), "B": basics(b, crit)}}


def trace(b, a):
    """B 引用的一条关系，与 A 的安排相比，对应着什么。"""
    if b == "方向相反":
        return "B 自己没有照做"
    if b in ("缺一端", "都没有"):
        return "B 没有同时安排两端"
    if a in ("缺一端", "都没有"):
        return "A 没有安排这一联系"
    if a == "方向相反":
        return "A 的先后相反"
    return "A 没有引用，也这样安排"


def report(x, fz, raw=True):
    """对照页的全部内容。揭示前只返回进度，不返回任何规划内容。"""
    s, r, crit = x.status(), review.revealed(x), x.criteria()
    head = {"id": x.id, "title": x.x["title"], "simulated": x.simulated, "created_at": x.x["created_at"], "model": x.x["model"], "effort": x.x["effort"], "input_version": x.x["input_version"], "criteria": x.x["criteria"],
            "rules": x.x["rules"], "status": s, "valid": x.valid(), "sealed": sorted(e["pair"] for e in x.events("sealed") if e["role"] == "teacher"), "ready": review.ready(x), "locked": not r}
    if not r:
        return head
    runs, C = {}, {}
    for k in s["runs"]:
        v = x.load(k)
        if v:
            runs[k] = {"meta": v["meta"], "input": v["input"], "output": v["output"], **({"attempts": [{"attempt": a["attempt"], "error": a["error"], "output": a["output"], "sha256": a["output_sha256"], "models": a["models"], "network_retries": a["network_retries"]} for a in v["attempts"]]} if raw else {})}
    for k in x.valid():
        C[k] = pair(runs[f"A{k}"]["output"], runs[f"B{k}"]["output"], fz, crit)
    pick, why = x.showcase()
    return {**head, "revealed_at": r["at"], "pairs": x.x["pairs"], "runs": runs, "compare": C, "summary": review.summary(x), "effects": review.effects(x), "remarks": [{k: e[k] for k in ("run", "stage", "text", "at")} for e in x.events("remark")], "showcase": {"run": pick, "why": why},
            "usage": usage(runs)}


def usage(runs):
    out = {}
    for c in "AB":
        M = [v["meta"] for v in runs.values() if v["meta"]["condition"] == c]
        U = [m["usd_list_price"] for m in M]
        out[c] = {"runs": len(M), "attempts": sum(m["attempts"] for m in M), "usd_list_price": None if None in U or not U else round(sum(U), 4), "tokens": {k: sum((m["tokens"] or {}).get(k, 0) for m in M) for k in model.USAGE} if any(m["tokens"] for m in M) else None}
    return out
