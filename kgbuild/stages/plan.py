"""主题模块划分。模型提出方案，程序保证不重不漏；教师可用修正记录改名、合并或排除模块。"""
import re

from ..llm import Invalid, parse_json, prompt


def bold(t):
    return [x.strip(" ，。、:：()（）") for x in re.findall(r"\*\*(.+?)\*\*", t) if 1 < len(x.strip()) <= 24]


def run(ws, llm):
    book, blocks, c = ws.read("book/book.json"), ws.read("book/blocks.json"), ws.cfg["plan"]
    S = [s for s in book["sections"]]
    B = {}
    for b in blocks:
        B.setdefault(b["section"], []).append(b)
    live = [s["id"] for s in S if s["chars"]]
    line = lambda s: f"{'  ' * (s['level'] - 1)}{s['id']} {s['title']}（{s['chars']} 字）" + (" 选学" if s["optional"] else "") + (f"｜{'、'.join(dict.fromkeys(x for b in B.get(s['id'], []) for x in bold(b['text'])))[:160]}" if s["chars"] else "")
    chap = lambda i: i.split(".")[0]
    pos = {i: k for k, i in enumerate(live)}
    size = {s["id"]: s["chars"] for s in S}

    def check(out):
        d = parse_json(out)
        seq = [str(x) for m in d.get("modules", []) for x in m["sections"] if str(x) in pos]
        miss, dup = [x for x in live if x not in seq], {x for x in seq if seq.count(x) > 1}
        if miss or dup:
            raise Invalid(f"漏掉的节 {miss[:12]}；重复的节 {sorted(dup)[:12]}")
        for m in d["modules"]:
            m["sections"] = [str(x) for x in m["sections"] if str(x) in pos]
            if len({chap(x) for x in m["sections"]}) > 1:
                raise Invalid(f"模块“{m['title']}”跨章")
            n = sum(size[x] for x in m["sections"])
            if n > c["max_chars"] * 1.15 and len(m["sections"]) > 1:
                raise Invalid(f"模块“{m['title']}”有 {n} 字，超过上限，请拆分")
        d["modules"] = [m for m in d["modules"] if m["sections"]]
        if [x for m in d["modules"] for x in m["sections"]] != live:
            raise Invalid("模块内的节必须保持教材原有次序且连续")
        return d

    d = llm.ask("plan", prompt("plan", target=c["target_chars"], max=c["max_chars"], front=book["front"], outline="\n".join(map(line, S))), "你是课程设计专家，熟悉如何把教材组织成教学单元。", check=check, tag="模块划分")
    for i, m in enumerate(d["modules"], 1):
        m.update(id=f"m{i:02d}", chapter=chap(m["sections"][0]), chars=sum(size[x] for x in m["sections"]), enabled=True)
    for r in ws.corrections("module"):
        m = next((m for m in d["modules"] if m["id"] == r["id"]), None)
        if m:
            m.update({k: r[k] for k in ("title", "aim", "enabled") if k in r})
    if not any(m["enabled"] for m in d["modules"]):
        raise RuntimeError("至少要保留一个主题模块")
    d["title"] = ws.cfg["title"] or d["title"]
    ws.write("plan/modules.json", d)
    z = [m["chars"] for m in d["modules"]]
    ws.event("plan", f"《{d['title']}》划分为 {len(z)} 个主题模块，每个 {min(z)}～{max(z)} 字")
