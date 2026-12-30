"""模拟练习：手写的示例文字与示例答案。不调用模型，不计费，也不能正式发布。"""
import json
import re
from functools import lru_cache

from .. import data
from . import ask

FILE = data.ROOT / "data/guide/tag/sim-1.txt"
MARK = re.compile(r"\{([NTF]\??)([^:{}]*?)(\*?):([^{}]*)\}")
LATE = "wz-ds/ep166"            # 起初只有标题，点“补入示例转写”后才有内容
TOOL = "手写示例，不是老师原话"


@lru_cache
def book():
    """{资源编号: [{title, at, none, lines: [{text, marks}]}]}"""
    out, cur, b = {}, None, None
    name = {n["name"]: i for i, n in ask.nodes().items()}
    for ln in FILE.read_text(encoding="utf-8").splitlines():
        if ln.startswith("== "):
            cur, b = out.setdefault(ln[3:].strip(), []), None
        elif cur is None or not ln.strip():
            continue
        elif ln.startswith("# "):
            t, _, at = ln[2:].partition(" | ")
            b = {"title": t.strip(), "at": int(at) if at else None, "none": None, "lines": []}
            cur.append(b)
        elif ln.startswith("- "):
            b["none"] = ln[2:]
        else:
            if b is None:
                b = {"title": None, "at": None, "none": None, "lines": []}
                cur.append(b)
            b["lines"].append({"text": MARK.sub(lambda m: m[4], ln), "marks": [{"kind": m[1], "value": name[m[2]] if m[1] == "N" else m[2], "main": bool(m[3]), "quote": m[4]} for m in MARK.finditer(ln)]})
    return out


def evidence(r, extra=()):
    from . import library
    rid, B = r["resource_id"], book().get(r["resource_id"])
    if not B or B[0]["title"] is None or rid == LATE and rid not in extra:
        return None
    if r["medium"] == "video":
        rows, end = [], r["segment"][1] if r["segment"] else r["seconds"]
        for b, nx in zip(B, B[1:] + [None]):
            a, z = b["at"], (nx["at"] if nx else end) - 1
            step = (z - a) / len(b["lines"])
            rows += [(a + i * step, a + (i + 1) * step - .5, x["text"]) for i, x in enumerate(b["lines"])]
        return library.timed({**r, "segment": [min(r["segment"][0], B[0]["at"]), r["segment"][1]]} if r["segment"] else r, rows, TOOL, simulated=True)
    pre = library.stem(rid)
    segs = [{"id": f"{pre}-p{i:03d}", "text": x["text"], **({"page": b["at"]} if b["at"] else {})} for i, (b, x) in enumerate(((b, x) for b in B for x in b["lines"]), 1)]
    kind, level, unit = ("题干概述", "中", None) if r["medium"] == "exam" else ("正文", "高", "页")
    return library.seal({"resource_id": rid, "kind": kind, "level": level, "unit": unit, "tool": TOOL, "simulated": True, "segs": segs})


def answer(r, step, ev, v):
    """把示例答案写成模型应当输出的 JSON，再走与真实结果完全相同的核对。"""
    B = book().get(r["resource_id"], [])
    if step == "title":
        L = [{"id": m["value"], "quote": m["quote"]} for b in B if b["title"] is None for x in b["lines"] for m in x["marks"]]
        L = L or [{"id": i, "quote": n["name"]} for i, n in ask.nodes().items() if n["name"] in r["original_title"] and len(n["name"]) > 3][:3]
        return json.dumps({"nodes": L, "none": None if L else "标题里没有提到课程中的知识点"}, ensure_ascii=False)
    k, out, news, whole = 0, [], [], []
    for i, b in enumerate(B, 1):
        o = {"id": f"b{i}", "nodes": [], "topics": [], "fit": [], "none": b["none"]}
        ids = [s["id"] for s in ev["segs"][k:k + len(b["lines"])]]
        k += len(b["lines"])
        if step == "chunk":
            out.append({"title": b["title"], "from": ids[0], "to": ids[-1]})
            continue
        for sid, x in zip(ids, b["lines"]):
            for m in x["marks"]:
                f = {"N": "nodes", "T": "topics", "F": "fit"}[m["kind"][0]]
                if m["kind"].endswith("?") and m["value"] not in ask.words(v, f):
                    news.append({"field": f, "value": m["value"], "why": "这一段专门讲怎样避免越界，词表里没有合适的词"})
                    continue
                t = {"segs": [sid], "quote": m["quote"], **({"id": m["value"], "role": "主要讲" if m["main"] else "提到"} if f == "nodes" else {"value": m["value"]})}
                same = next((y for y in o[f] if (y.get("id"), y.get("value")) == (t.get("id"), t.get("value"))), None)
                if not same:
                    o[f].append(t)
                if f == "fit" and m["value"] not in {w["value"] for w in whole}:
                    whole.append(t)
        out.append(o)
    return json.dumps({"blocks": out} if step == "chunk" else {"blocks": out, "fit": whole, "way": [], "new_words": news}, ensure_ascii=False)


class Backend:
    """bad 指定让哪些资源答错几次，用来演示失败与重试。"""
    simulated, model, effort = True, "模拟", "无"

    def __init__(self, bad=None, pause=0):
        self.bad, self.pause, self.log = dict(bad or {}), pause, []

    def call(self, r, step, attempt, prompt, ev=None, v=None):
        import time
        time.sleep(self.pause)
        rid = r["resource_id"]
        self.log.append((rid, step, attempt))
        info = {"usd": 0, "tokens": {}, "models": ["模拟"], "stop": "end_turn"}
        if self.bad.get(rid, 0) > 0:
            self.bad[rid] -= 1
            return '{"blocks": []}', info
        return answer(r, step, ev, v), info
