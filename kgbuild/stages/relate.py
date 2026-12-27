"""关系构建与核验：全书关系提议 → 另一模型盲审（随机方向）→ 分歧仲裁 → 断环 → 标出直接先修。"""
import random
import re
from collections import Counter, defaultdict

from ..llm import Invalid, parse_json, prompt
from ..text import name_key, norm
from .extract import REL, cite

SYSTEM = "你是资深的学科教师，判断知识点之间的教学依赖，重证据，不凑数。"
SAY = {"prerequisite": "学习「{b}」之前，必须先理解「{a}」", "is_a": "「{a}」是「{b}」的一种", "uses": "「{a}」的定义或步骤用到「{b}」", "implements": "「{a}」是「{b}」的一种实现或存储表示",
       "applies_to": "「{a}」用来解决「{b}」", "derives": "由「{a}」可以推出「{b}」", "contrasts": "「{a}」与「{b}」是值得专门比较或容易混淆的一对"}


def mentions(N, blocks, mod_of):
    """哪些块在正文里提到某节点（名称或别名，长度至少 2，取最长匹配）。"""
    names = sorted({(norm(x), n["key"]) for n in N for x in [n["name"], *n["aliases"]] if len(name_key(x)) >= 2 and len(norm(x)) >= 2}, key=lambda x: -len(x[0]))
    pat = re.compile("|".join(re.escape(x) for x in dict.fromkeys(a for a, _ in names)))
    own = defaultdict(set)
    for a, k in names:
        own[a].add(k)
    M = defaultdict(list)
    for b in blocks:
        c = Counter(pat.findall(norm(b["text"])))
        for a in c:
            if len(own[a]) == 1:
                M[next(iter(own[a]))].append(b["id"])
    return M


def window(text, names, size=130):
    for x in names:
        i = text.find(x)
        if i >= 0:
            a = max(0, i - size // 2)
            return text[a:a + size].replace("\n", " ")
    return text[:size].replace("\n", " ")


def scc(E):
    """Tarjan 强连通分量（迭代），返回含环的分量。"""
    G = defaultdict(list)
    for a, b in E:
        G[a].append(b)
    idx, low, st, on, out, n = {}, {}, [], set(), [], 0
    for s in list(G):
        if s in idx:
            continue
        work = [(s, iter(G[s]))]
        idx[s] = low[s] = n
        n += 1
        st.append(s)
        on.add(s)
        while work:
            v, it = work[-1]
            w = next(it, None)
            if w is None:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == idx[v]:
                    c = []
                    while True:
                        x = st.pop()
                        on.discard(x)
                        c.append(x)
                        if x == v:
                            break
                    if len(c) > 1:
                        out.append(set(c))
            elif w not in idx:
                idx[w] = low[w] = n
                n += 1
                st.append(w)
                on.add(w)
                work.append((w, iter(G[w])))
            elif w in on:
                low[v] = min(low[v], idx[w])
    return out


def score(r):
    return {"agreed": 2, "arbitrated": 1}.get(r["check"]["by"], 0) + (1 if r["basis"] == "textbook" else 0) + (.5 if r["origin"] == "module" else 0)


def run(ws, llm):
    plan, N, E = ws.read("plan/modules.json"), ws.read("resolve/nodes.json"), ws.read("resolve/relations.json")
    blocks = ws.read("book/blocks.json")
    by, B = {n["key"]: n for n in N}, {b["id"]: b for b in blocks}
    mods = [m for m in plan["modules"] if m["enabled"]]
    sec = {s: m["id"] for m in plan["modules"] for s in m["sections"]}
    M = mentions(N, blocks, sec)
    ws.write("relate/mentions.json", M)
    index = "\n".join(f"## {m['title']}\n" + "；".join(f"{n['key']}｜{n['name']}" for n in N if n["module"] == m["id"]) for m in mods)

    def propose(m):
        own = [n for n in N if n["module"] == m["id"]]
        lines = []
        for n in own:
            for i in [x for x in M.get(n["key"], []) if sec.get(B[x]["section"]) not in (m["id"], None)][:4]:
                lines.append(f"[{i}|{B[i]['printed']}|{sec[B[i]['section']]}] 提到 {n['name']}：{window(B[i]['text'], [n['name'], *n['aliases']])}")
        ids = set(by)

        def check(o):
            d = parse_json(o)
            out, bad = [], []
            for r in d.get("relations") or []:
                if r.get("type") not in REL:
                    raise Invalid(f"关系类型无效：{r.get('type')}")
                if r.get("from") not in ids or r.get("to") not in ids:
                    bad.append(f"{r.get('from')}→{r.get('to')}")
                    continue
                if r["from"] == r["to"]:
                    continue
                c = cite(r, [B[r["block"]]] if r.get("block") in B else []) if r.get("basis") == "textbook" else None
                out.append({"from": r["from"], "type": r["type"], "to": r["to"], "reason": r.get("reason", ""), "basis": "textbook" if c else "inferred", "evidence": [c] if c else [], "origin": "global"})
            if len(bad) > 2:
                raise Invalid(f"这些编号不在索引中：{bad[:10]}")
            return out, d.get("unresolved") or []
        t = prompt("relate", book=plan["title"], module=m["title"], index=index, mentions="\n".join(lines[:90]) or "（无）",
                   own="\n".join(f"{n['key']}｜{n['type']}｜{n['name']}｜{n['definition'][:160]}｜{'、'.join(n['needs']) or '—'}" for n in own))
        return llm.ask("relate", t, SYSTEM, check=check, tag=f"关系 {m['id']}")

    got = llm.map("relate", mods, propose, lambda m: m["id"])
    seen = {(r["from"], r["type"], r["to"]): r for r in E}
    for rs, _ in got:
        for r in rs:
            k = (r["from"], r["type"], r["to"])
            if k not in seen and not (r["type"] == "contrasts" and (r["to"], "contrasts", r["from"]) in seen):
                seen[k] = r
                E.append(r)
    ws.event("relate", f"提议完成：{len(E)} 条（其中跨模块 {sum(by[r['from']]['module'] != by[r['to']]['module'] for r in E)} 条）")

    # ---- 盲审：复核者看不到提议方向与理由
    rnd = random.Random(7)
    for i, r in enumerate(E):
        r["id"], r["_flip"] = f"r{i + 1}", rnd.random() < .5
    size, order = ws.cfg["relate"]["verify_batch"], list(E)
    rnd.shuffle(order)

    def verify(bt):
        L = []
        for r in bt:
            a, b = (by[r["to"]], by[r["from"]]) if r["_flip"] else (by[r["from"]], by[r["to"]])
            L.append(f"{r['id']}　{SAY[r['type']].format(a=a['name'], b=b['name'])}\n  {a['name']}：{a['definition'][:140]}\n  {b['name']}：{b['definition'][:140]}")

        def check(o):
            d = {x.get("id"): x for x in parse_json(o) if x.get("answer") in ("yes", "reverse", "no", "unsure")}
            if len({r["id"] for r in bt} - set(d)):
                raise Invalid(f"缺少判断：{sorted({r['id'] for r in bt} - set(d))}")
            return d
        return llm.ask("verify", prompt("verify", book=plan["title"], items="\n\n".join(L)), "你是严格的学科教师，只对有把握的陈述作肯定判断。", check=check, tag="盲审")
    V = {}
    for d in llm.map("relate", [order[i:i + size] for i in range(0, len(order), size)], verify, lambda b: b[0]["id"]):
        V.update(d)
    for r in E:
        a, f = V[r["id"]]["answer"], r.pop("_flip")
        if r["type"] == "contrasts":
            a = "yes" if a == "reverse" else a
        elif f:
            a = {"yes": "reverse", "reverse": "yes"}.get(a, a)
        r["check"] = {"answer": {"yes": "agree", "reverse": "reversed"}.get(a, a), "why": V[r["id"]].get("why", ""), "by": "agreed" if a == "yes" else None}
        r["status"] = "accepted" if a == "yes" else None

    # ---- 仲裁
    open_ = [r for r in E if r["status"] is None]

    def arb(bt):
        L = []
        for r in bt:
            a, b = by[r["from"]], by[r["to"]]
            ev = [e for e in r["evidence"]] or a["evidence"][:1] + b["evidence"][:1]
            L.append(f"{r['id']}\n  A = {a['name']}：{a['definition'][:160]}\n  B = {b['name']}：{b['definition'][:160]}\n  抽取者：from=A, type={r['type']}, to=B。{r['reason']}\n  复核者：{ {'reversed': '方向相反', 'no': '不成立', 'unsure': '难以判定'}[r['check']['answer']]}。{r['check']['why']}\n  教材：" + " / ".join(f"“{e['quote'][:160]}”" for e in ev))

        def check(o):
            d = {x.get("id"): x for x in parse_json(o)}
            for r in bt:
                x = d.get(r["id"]) or {}
                if x.get("verdict") not in ("keep", "flip", "retype", "drop", "open") or x["verdict"] == "retype" and (x.get("type") not in REL or {x.get("from"), x.get("to")} != {"A", "B"}):
                    raise Invalid(f"{r['id']} 的裁决缺失或无效")
            return d
        return llm.ask("relate", prompt("arbitrate", book=plan["title"], items="\n\n".join(L)), SYSTEM, check=check, tag="仲裁")
    W = {}
    for d in llm.map("relate", [open_[i:i + 15] for i in range(0, len(open_), 15)], arb, lambda b: b[0]["id"]) if open_ else []:
        W.update(d)
    have = {(r["from"], r["type"], r["to"]) for r in E if r["status"]}
    for r in open_:
        x = W[r["id"]]
        r["check"].update(by="arbitrated", verdict=x["verdict"], note=x.get("why", ""))
        r["status"] = {"drop": "rejected", "open": "disputed"}.get(x["verdict"], "accepted")
        if x["verdict"] in ("flip", "retype") and x.get("why"):          # 原理由是为原方向、原类型写的，换成仲裁的说法
            r["reason_was"], r["reason"] = r["reason"], x["why"]
        if x["verdict"] == "flip":
            r["from"], r["to"] = r["to"], r["from"]
        if x["verdict"] == "retype":
            ab = {"A": r["from"], "B": r["to"]}
            r["was"], r["type"], r["from"], r["to"] = r["type"], x["type"], ab[x["from"]], ab[x["to"]]
        k = (r["from"], r["type"], r["to"])
        if r["status"] == "accepted" and k in have:
            r["status"] = "rejected"
            r["check"]["note"] += "（与已有关系重复）"
        elif r["status"] == "accepted":
            have.add(k)

    # ---- 断环：is_a 与 prerequisite 必须无环，从最弱的边断开
    cut = 0
    for t in ("prerequisite", "is_a"):
        while True:
            A = [r for r in E if r["type"] == t and r["status"] == "accepted"]
            cs = scc([(r["from"], r["to"]) for r in A])
            if not cs:
                break
            for c in cs:
                w = min((r for r in A if r["from"] in c and r["to"] in c), key=lambda r: (score(r), r["id"]))
                w["status"], w["check"]["note"] = "disputed", "与其他关系构成循环，取证据最弱的一条存疑"
                cut += 1
    # ---- 直接先修：能由其他先修推出的标 direct=false，不删除
    G = defaultdict(set)
    for r in E:
        if r["type"] == "prerequisite" and r["status"] == "accepted":
            G[r["from"]].add(r["to"])
    for r in E:
        if r["type"] == "prerequisite" and r["status"] == "accepted":
            st, seen2 = [x for x in G[r["from"]] if x != r["to"]], set()
            while st:
                v = st.pop()
                if v not in seen2:
                    seen2.add(v)
                    st += G[v]
            r["direct"] = r["to"] not in seen2
    ws.write("relate/relations.json", E)
    ws.write("relate/unresolved.json", [u for _, us in got for u in us])
    s, c = Counter(r["status"] for r in E), Counter(r["check"]["answer"] for r in E)
    ws.event("relate", f"盲审：同意 {c['agree']}，方向相反 {c['reversed']}，不成立 {c['no']}，不确定 {c['unsure']}；仲裁后采纳 {s['accepted']}，存疑 {s['disputed']}，否决 {s['rejected']}；断环 {cut} 处")
