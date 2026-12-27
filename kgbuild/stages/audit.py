"""查漏与纠错：先由程序列出“教材有明显标志、图谱却没有”的项目，再由模型逐条给出去向。"""
import re

from ..llm import Invalid, parse_json, prompt
from ..text import name_key
from .extract import NODE, SYSTEM, module_blocks, show, tidy
from .plan import bold


def gaps(blocks, nodes):
    """疑似遗漏：每一项都来自版式或编号标志，不依赖任何外部词表。"""
    names = {name_key(x) for n in nodes for x in [n["name"], *n["aliases"], n["en"]] if x}
    cited = {e["block"] for n in nodes for e in n["evidence"] + n["facts"]}
    text = " ".join(name_key(n["name"] + n["definition"] + "".join(f["text"] for f in n["facts"])) for n in nodes)
    out, seen = [], set()
    for b in blocks:
        for t in bold(b["text"]):
            k = name_key(t)
            if len(k) < 2 or k in seen or re.match(r"^(例|算法|定理|性质|图|表|第)?[\s\d.\-()（）]+$", t) or any(k == n or (len(k) > 3 and k in n) for n in names):
                continue
            seen.add(k)
            out.append({"kind": "黑体术语" + ("（已在某定义中提到）" if k in text else ""), "text": t, "block": b["id"]})
        if b["id"] not in cited and b["type"] in ("definition", "theorem", "adt", "algorithm"):
            m = re.findall(r"算法\s*[\d.]+", b["text"])
            out.append({"kind": {"definition": "定义块未被引用", "theorem": "定理或性质未被引用", "adt": "抽象数据类型未被引用", "algorithm": "算法未被引用"}[b["type"]], "text": (m[-1] + " " if m else "") + b["text"][:90].replace("\n", " "), "block": b["id"]})
    for i, g in enumerate(out, 1):
        g["item"] = f"g{i}"
    return out


def run(ws, llm):
    plan, get = ws.read("plan/modules.json"), module_blocks(ws)
    M = {m["id"]: m for m in plan["modules"]}

    def one(mid):
        ref, parts = get(M[mid]), [ws.read(f"extract/{k}.json") for k in ws.read("extract/index.json") if k.startswith(mid)]
        N, R = [n for p in parts for n in p["nodes"]], [r for p in parts for r in p["relations"]]
        G = gaps(ref, N)
        name = {n["key"]: n["name"] for n in N}
        t = prompt("audit", book=plan["title"], module=M[mid]["title"], text=show(ref), gaps="\n".join(f"{g['item']}｜{g['kind']}｜{g['text']}｜块 {g['block']}" for g in G) or "（无）",
                   nodes="\n".join(f"{n['key']}｜{n['type']}｜{n['name']}" + (f"（{'、'.join(n['aliases'])}）" if n["aliases"] else "") + f"｜{name.get(n['parent'], '—')}｜{n['definition']}" for n in N))

        def check(o):
            d = parse_json(o)
            add = tidy({"nodes": d.get("add") or []}, ref, name)
            told = {x.get("item") for x in (d.get("alias") or []) + (d.get("skip") or [])}
            left = [g["item"] for g in G if g["item"] not in told]
            if len(left) > max(3, len(add["nodes"]) + len(G) * .15):
                raise Invalid(f"这些疑似遗漏没有给出去向：{left[:20]}")
            return d, add

        d, add = llm.ask("audit", t, SYSTEM, check=check, tag=f"查漏 {mid}")
        by, log = {n["key"]: n for n in N}, []
        f = lambda k: k if k in by else f"{mid}-{k}" if k else None
        for n in add["nodes"]:
            n.update(key=f"{mid}-{n['key']}", parent=f(n["parent"]), module=mid, added_by="audit")
        N += add["nodes"]
        by = {n["key"]: n for n in N}
        for x in d.get("alias") or []:
            n, a = by.get(x.get("key")) or by.get(f(x.get("key"))), (x.get("name") or "").strip()
            if n and a and name_key(a) not in {name_key(y) for y in [n["name"], *n["aliases"]]}:
                n["aliases"].append(a)
        gone = {}
        for x in d.get("fix") or []:
            n = by.get(x.get("key"))
            if not n:
                continue
            log.append({"key": n["key"], "name": n["name"], **{k: v for k, v in x.items() if k != "key"}})
            if x.get("drop"):
                gone[n["key"]] = None
            elif x.get("same_as") in by and x["same_as"] != n["key"] and x["same_as"] not in gone:
                o = by[x["same_as"]]
                o["aliases"] += [a for a in [n["name"], *n["aliases"]] if name_key(a) not in {name_key(y) for y in [o["name"], *o["aliases"]]}]
                o["evidence"] += n["evidence"]
                o["facts"] += n["facts"]
                gone[n["key"]] = o["key"]
            else:
                for k, v in (x.get("change") or {}).items():
                    if k in ("name", "definition") and v or k == "type" and v in NODE or k == "level" and v in ("core", "normal", "extension") or k == "parent" and (v is None or v in by and v != n["key"]):
                        n[k] = v

        def to(k):
            for _ in range(9):
                if k not in gone:
                    return k
                k = gone[k]
            return None
        N = [n for n in N if n["key"] not in gone]
        for n in N:
            p = n["parent"]
            if p in gone:
                p = to(p) or by[p]["parent"]
            n["parent"] = to(p) if p != n["key"] else None
        R = [{**r, "from": to(r["from"]), "to": to(r["to"])} for r in R]
        R = [r for r in R if r["from"] and r["to"] and r["from"] != r["to"]]
        out = {"module": mid, "nodes": N, "relations": R, "gaps": G, "alias": d.get("alias") or [], "skip": d.get("skip") or [], "fix": log, "added": len(add["nodes"]), "removed": len(gone), "check": add["check"]}
        ws.write(f"audit/{mid}.json", out)
        return out

    R = llm.map("audit", [m["id"] for m in plan["modules"] if m["enabled"]], one)
    ws.event("audit", f"疑似遗漏 {sum(len(r['gaps']) for r in R)} 项；补充 {sum(r['added'] for r in R)} 个节点，去除或合并 {sum(r['removed'] for r in R)} 个，修改 {sum(len(r['fix']) for r in R) - sum(r['removed'] for r in R)} 处；现有 {sum(len(r['nodes']) for r in R)} 个")
