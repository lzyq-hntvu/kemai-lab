"""对照实验。回答三个问题：分模块多轮流程比一次直抽好在哪里；同一输入重复运行有多稳定；换用较便宜的模型损失多少。

结果写入 evaluation/experiments.json，不改动图谱。
"""
import copy
import time
from concurrent.futures import ThreadPoolExecutor

from .evaluate import index_terms, strict
from .llm import Invalid, parse_json, prompt
from .stages.audit import gaps
from .stages.extract import SYSTEM, module_blocks, outline, show, tidy
from .text import jac, name_key


def align(A, B):
    """两次抽取的节点对应率：名称或别名相同，或名称相近且引用了同一块。"""
    def same(a, b):
        ka, kb = [{name_key(x) for x in [n["name"], *n["aliases"]]} for n in (a, b)]
        return bool(ka & kb) or (jac(name_key(a["name"]), name_key(b["name"])) >= .4 and bool({e["block"] for e in a["evidence"]} & {e["block"] for e in b["evidence"]}))
    m = sum(any(same(a, b) for b in B) for a in A), sum(any(same(b, a) for a in A) for b in B)
    return {"a": len(A), "b": len(B), "a_in_b": m[0], "b_in_a": m[1], "agreement": round(sum(m) / max(1, len(A) + len(B)), 4)}


def run(ws, llm, chapter=None, modules=None):
    plan, book, g = ws.read("plan/modules.json"), ws.read("book/book.json"), ws.read("graph.json")
    get, M = module_blocks(ws), [m for m in plan["modules"] if m["enabled"]]
    size = {}
    for m in M:
        size[m["chapter"]] = size.get(m["chapter"], 0) + m["chars"]
    ch = chapter or max(size, key=size.get)                       # 默认取篇幅最大的一章，直抽最吃力的情形
    title = next(s["title"] for s in book["sections"] if s["id"] == ch)
    pick = [m for m in M if m["id"] in modules] if modules else sorted(M, key=lambda m: m["chars"])[len(M) // 2 - 2:len(M) // 2 + 2]
    pages = [s for s in book["sections"] if s["id"].split(".")[0] == ch]
    nxt = [c["printed"] for c in book["sections"] if c["level"] == 1 and c["printed"] > pages[0]["printed"]]
    lo, hi = pages[0]["printed"], (min(nxt) - 1 if nxt else 10 ** 9)

    def extract(m, role, salt):
        ref = get(m)
        t = prompt("extract", book=plan["title"], subject=plan["subject"], module=m["title"], aim=m["aim"], quote=ws.cfg["extract"]["quote_max"], outline=outline(book, m["chapter"]), text=show(ref))
        return llm.ask(role, t, SYSTEM, check=lambda o: tidy(parse_json(o), ref), tag=f"实验 {m['id']}", salt=salt)

    def baseline():
        ref, t0 = [b for m in M if m["chapter"] == ch for b in get(m)], time.time()
        raw = {}

        def check(o):
            d = parse_json(o)
            raw["d"] = copy.deepcopy(d)
            return tidy(d, ref, limit=2)                         # 不因引文错误退回，保留直抽的原貌
        try:
            d = llm.ask("extract", prompt("baseline", book=plan["title"], chapter=title, text=show(ref)), SYSTEM, check=check, tag="实验 直抽")
        except Invalid as e:
            return {"error": str(e)}
        return {"nodes": d["nodes"], "relations": len(d["relations"]), "quotes": d["check"]["quotes"], "bad_quotes": len(d["check"]["failed"]), "sec": round(time.time() - t0, 1), "gaps": len(gaps(ref, d["nodes"]))}

    with ThreadPoolExecutor(llm.b["parallel"]) as ex:
        fb = ex.submit(baseline)
        fs = [(m, ex.submit(extract, m, "extract", ""), ex.submit(extract, m, "extract", "repeat"), ex.submit(extract, m, "verify", "")) for m in pick]
        B = fb.result()
        S = [(m, *(f.result() for f in x)) for m, *x in fs]
    T = [t for t in index_terms(ws) if any(lo <= p <= hi for p in t["pages"])]
    mods = {m["id"] for m in M if m["chapter"] == ch}
    full = [n for n in g["nodes"] if n["module"] in mods]
    ref = [b for m in M if m["chapter"] == ch for b in get(m)]
    hits = lambda L: sum(bool(v) for v in strict(T, L).values())
    out = {"chapter": {"id": ch, "title": title, "chars": size[ch], "index_terms": len(T)},
           "baseline": B if "error" in B else {**{k: v for k, v in B.items() if k != "nodes"}, "nodes": len(B["nodes"]), "index_by_name": hits(B["nodes"])},
           "pipeline": {"nodes": len(full), "index_by_name": hits(full), "relations": sum(e["status"] == "accepted" and {e["from"], e["to"]} <= {n["id"] for n in full} for e in g["edges"]),
                        "gaps": len(gaps(ref, [{**n, "evidence": n["sources"]} for n in full]))},
           "repeat": {m["id"]: align(a["nodes"], b["nodes"]) for m, a, b, _ in S}, "cheaper_model": {m["id"]: {**align(a["nodes"], c["nodes"]), "facts": [sum(len(n["facts"]) for n in a["nodes"]), sum(len(n["facts"]) for n in c["nodes"])], "bad_quotes": len(c["check"]["failed"])} for m, a, _, c in S}}
    ws.write("evaluation/experiments.json", out)
    print(out)
    return out
