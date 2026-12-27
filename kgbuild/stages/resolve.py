"""全书消歧合并：程序提出候选对，模型逐对裁决；同名异义的改用限定名，保证名称全书唯一。"""
from collections import defaultdict

from ..llm import Invalid, parse_json, prompt
from ..text import full_key, jac, name_key

SYSTEM = "你是课程知识工程师，负责统一全书的知识点名称，既不重复也不误并。"


def keys(n):
    return {name_key(x) for x in [n["name"], *n["aliases"]] if name_key(x)}


def candidates(N, limit):
    pairs, idx = set(), defaultdict(set)
    for n in N:
        for k in keys(n):
            idx[k].add(n["key"])
    for v in idx.values():
        v = sorted(v)
        pairs |= {(a, b) for i, a in enumerate(v) for b in v[i + 1:]}
    for i, a in enumerate(N):
        for b in N[i + 1:]:
            if a["type"] == b["type"] and jac(name_key(a["name"]), name_key(b["name"])) >= limit:
                pairs.add(tuple(sorted((a["key"], b["key"]))))
    return pairs


def brief(n, mod):
    return f"“{n['name']}”" + (f"（又称 {'、'.join(n['aliases'][:5])}）" if n["aliases"] else "") + f"［{n['type']}，{mod[n['module']]}］{n['definition'][:220]}"


def run(ws, llm):
    plan = ws.read("plan/modules.json")
    A = [ws.read(f"audit/{m['id']}.json") for m in plan["modules"] if m["enabled"]]
    N, R = [n for a in A for n in a["nodes"]], [r for a in A for r in a["relations"]]
    by, mod = {n["key"]: n for n in N}, {m["id"]: m["title"] for m in plan["modules"]}
    order = {n["key"]: i for i, n in enumerate(N)}
    P = candidates(N, ws.cfg["resolve"]["min_similarity"])

    def pairs_ok(o):
        d = parse_json(o)
        if not isinstance(d, list):
            raise Invalid("应输出数组")
        return [tuple(sorted(map(str, x))) for x in d if isinstance(x, list) and len(x) == 2 and x[0] != x[1] and all(str(k) in by for k in x)]
    extra = llm.ask("resolve", prompt("aliases", book=plan["title"], names="\n".join(f"{n['key']}｜{n['name']}｜{mod[n['module']]}" for n in N)), SYSTEM, check=pairs_ok, tag="别名排查")
    lex = len(P)
    P = sorted(P | set(extra), key=lambda p: (order[p[0]], order[p[1]]))
    batches = [P[i:i + 25] for i in range(0, len(P), 25)]

    def one(bt):
        ids = {f"q{i}": p for i, p in enumerate(bt, 1)}

        def check(o):
            d = {x.get("id"): x for x in parse_json(o)}
            if set(ids) - set(d) or any(d[i].get("verdict") not in ("same", "different") for i in ids):
                raise Invalid(f"缺少或无效的判断：{sorted(set(ids) - set(d))[:10]}")
            return [{**d[i], "a": a, "b": b} for i, (a, b) in ids.items()]
        t = "\n\n".join(f"{i}\n  A {brief(by[a], mod)}\n  B {brief(by[b], mod)}" for i, (a, b) in ids.items())
        return llm.ask("resolve", prompt("resolve", book=plan["title"], pairs=t), SYSTEM, check=check, tag="消歧")
    V = [v for r in llm.map("resolve", batches, one, lambda b: b[0][0]) for v in r]

    up = {k: k for k in by}

    def root(k):
        while up[k] != k:
            k = up[k]
        return k
    no = {tuple(sorted((v["a"], v["b"]))) for v in V if v["verdict"] == "different"}
    members, blocked = {k: {k} for k in by}, 0
    for v in V:
        a, b = root(v["a"]), root(v["b"])
        if v["verdict"] == "same" and a != b:
            if any(tuple(sorted((x, y))) in no for x in members[a] for y in members[b]):
                blocked += 1                                      # 与某个“不同”的裁决矛盾：保守处理，不并
                continue
            a, b = sorted((a, b), key=lambda k: order[k])
            up[b] = a
            members[a] |= members.pop(b)
    rename = {}
    for v in V:
        if v["verdict"] == "different":
            for s in "ab":
                if v.get("name_" + s) and by[v["a"]]["name"] == by[v["b"]]["name"]:
                    rename.setdefault(root(v[s]), v["name_" + s].strip())

    out = []
    for r, ks in members.items():
        g = sorted((by[k] for k in ks), key=lambda n: (n["basis"] != "textbook", not any(e.get("role") == "definition" for e in n["evidence"]), order[n["key"]]))
        m = {**g[0], "key": r, "aliases": [], "evidence": [], "facts": [], "needs": [], "merged": sorted(ks) if len(ks) > 1 else []}
        m["name"] = rename.get(r, m["name"])
        seen, ev = {name_key(m["name"])}, set()
        for n in g:
            for a in [n["name"], *n["aliases"]]:
                if name_key(a) not in seen and a != g[0]["name"]:
                    seen.add(name_key(a))
                    m["aliases"].append(a)
            for f in ("evidence", "facts"):
                for e in n[f]:
                    if (f, e["block"], e["quote"]) not in ev:
                        ev.add((f, e["block"], e["quote"]))
                        m[f].append(e)
            m["needs"] += [x for x in n["needs"] if x not in m["needs"]]
            m["en"] = m["en"] or n["en"]
        m["modules"] = [m["module"]] + sorted({n["module"] for n in g} - {m["module"]})
        m["level"] = min((n["level"] for n in g), key=("core", "normal", "extension").index)
        m["parent"] = next((root(n["parent"]) for n in g if n["parent"] and root(n["parent"]) != r), None)
        out.append(m)
    # 从属关系不得成环
    idx = {n["key"]: n for n in out}
    for n in out:
        path, k = {n["key"]}, n["parent"]
        while k:
            if k in path:
                n["parent"] = None
                break
            path.add(k)
            k = idx[k]["parent"]
    # 名称唯一：仍重名的用所属模块限定
    used = defaultdict(list)
    for n in out:
        used[full_key(n["name"])].append(n)
    clash = 0
    for v in used.values():
        for n in v[1:]:
            clash += 1
            up_name = idx[n["parent"]]["name"] if n["parent"] else mod[n["module"]]
            n["name"] = f"{n['name']}（{up_name}）"
    # 别名若恰是另一节点的正式名，去掉，避免检索时指错
    formal = {name_key(n["name"]): n["key"] for n in out}
    for n in out:
        n["aliases"] = [a for a in n["aliases"] if formal.get(name_key(a), n["key"]) == n["key"]]
    E, seen = [], {}
    for r in R:
        a, b = root(r["from"]), root(r["to"])
        k = (a, r["type"], b)
        if a == b:
            continue
        if k in seen:
            seen[k]["evidence"] += [e for e in r["evidence"] if e not in seen[k]["evidence"]]
            seen[k]["basis"] = "textbook" if seen[k]["evidence"] else "inferred"
        else:
            seen[k] = {**r, "from": a, "to": b, "origin": "module"}
            E.append(seen[k])
    ws.write("resolve/nodes.json", out)
    ws.write("resolve/relations.json", E)
    ws.write("resolve/decisions.json", {"lexical_pairs": lex, "model_pairs": len(set(extra)), "blocked_merges": blocked, "forced_unique": clash, "decisions": [{**v, "a_name": by[v["a"]]["name"], "b_name": by[v["b"]]["name"]} for v in V]})
    ws.event("resolve", f"{len(N)} 个节点中比较 {len(P)} 对（名称候选 {lex}，模型另提 {len(P) - lex}），合并后 {len(out)} 个；同名异义改名 {len(rename)} 个，矛盾裁决保守保留 {blocked} 处")
