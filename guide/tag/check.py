"""核对模型输出。不合格时抛 Invalid 并写明位置，附回给模型重写一次。

程序只能确认“原文里有这句话”，不能确认“这句话支持这个标签”，后者由教师判断。
"""
import unicodedata

from kgbuild.llm import Invalid, parse_json

from . import ask

ROLES = ("主要讲", "提到")


def norm(t):
    """去掉空格与标点，字母不分大小写。"""
    return "".join(c for c in unicodedata.normalize("NFKC", str(t)).lower() if unicodedata.category(c)[0] in "LN")


def _obj(text):
    x = parse_json(text)
    if not isinstance(x, dict):
        raise Invalid("最外层应是一个 JSON 对象")
    return x


def _end(bad):
    if bad:
        raise Invalid("；".join(bad[:12]) + (f"；另有 {len(bad) - 12} 处" if len(bad) > 12 else ""))


def chunk(text, ev):
    """各块必须首尾相接，盖住全部片段。"""
    B, ids = _obj(text).get("blocks"), [s["id"] for s in ev["segs"]]
    if not isinstance(B, list) or not B:
        raise Invalid("没有给出内容块（blocks 应是非空数组）")
    bad, at, out = [], 0, []
    for k, b in enumerate(B, 1):
        w = f"第 {k} 块"
        if not isinstance(b, dict) or not isinstance(b.get("title"), str) or not b["title"].strip():
            bad.append(f"{w}缺少 title")
            break
        if b.get("from") not in ids or b.get("to") not in ids:
            bad.append(f"{w}的起止编号不存在：{b.get('from')}、{b.get('to')}")
            break
        i, j = ids.index(b["from"]), ids.index(b["to"])
        if i != at or j < i:
            bad.append(f"{w}应从 {ids[at] if at < len(ids) else '（已到结尾）'} 开始，写成了 {b['from']} 到 {b['to']}")
            break
        at = j + 1
        out.append({"id": f"b{k}", "title": b["title"].strip()[:40], "from": b["from"], "to": b["to"]})
    if not bad and at < len(ids):
        bad.append(f"{ids[at]} 到 {ids[-1]} 没有归入任何一块")
    _end(bad)
    return out


def where(ev, segs):
    """程序由片段编号换算时间或页码，模型不写。"""
    S = [s for s in ev["segs"] if s["id"] in segs]
    if ev["unit"] == "秒":
        return {"s": S[0]["s"], "e": max(x["e"] for x in S)}
    return {"page": S[0]["page"]} if ev["unit"] == "页" else {}


def cite(ev, segs, quote, least=6, most=60, among=None):
    """核对一处出处。返回问题，没有问题时返回 None。"""
    ids = [s["id"] for s in (among or ev["segs"])]
    if not isinstance(segs, list) or not segs or not all(isinstance(i, str) for i in segs):
        return "没有写出处的段编号"
    out = [i for i in segs if i not in ids]
    if out:
        return f"段编号 {'、'.join(out[:3])} 不在这一块内" if among else f"没有段编号 {'、'.join(out[:3])}"
    n = [ids.index(i) for i in segs]
    if n != list(range(n[0], n[0] + len(n))):
        return "段编号应依次相邻"
    q = norm(quote or "")
    if len(q) < min(least, len(norm("".join(s["text"] for s in ev["segs"])))) - (least > 2):       # 去掉标点后可少一字
        return f"摘录太短：“{quote}”"
    if len(str(quote)) > most + 20:
        return f"摘录超过 {most} 字"
    if q not in norm("".join(s["text"] for s in ev["segs"] if s["id"] in segs)):
        return f"摘录“{str(quote)[:40]}”不在 {'、'.join(segs[:4])} 中"
    return None


def match(text, ev, blocks, v):
    """返回 (blocks, tags, new_words)。tags 是平铺的标签，block 为 None 表示对整份资源的判断。"""
    x, bad, tags, news, N = _obj(text), [], [], [], ask.nodes()
    B = {b.get("id"): b for b in x.get("blocks") or [] if isinstance(b, dict)}
    extra = [str(i) for i in B if i not in {b["id"] for b in blocks}]
    if extra or len(B) != len(x.get("blocks") or []):
        bad.append(f"blocks 中有重复或不存在的块：{'、'.join(extra)}")

    def take(where_, f, L, b, among):
        seen = set()
        if not isinstance(L, list):
            bad.append(f"{where_} 的 {f} 应是数组")
            return
        for t in L:
            val = t.get("id" if f == "nodes" else "value") if isinstance(t, dict) else None
            w = f"{where_} 的 {f} “{val}”"
            if f == "nodes" and val not in N:
                bad.append(f"{w}：目录中没有这个编号")
            elif f == "nodes" and t.get("role") not in ROLES:
                bad.append(f"{w}：role 只能是“主要讲”或“提到”")
            elif f != "nodes" and val not in ask.words(v, f):
                bad.append(f"{w}：不在词表中，可写进 new_words")
            elif f == "way" and val in ask.UNSEEN:
                bad.append(f"{w}：只看文字判断不了，应留空")
            elif val in seen:
                bad.append(f"{w}：重复")
            elif e := cite(ev, t.get("segs"), t.get("quote"), among=among):
                bad.append(f"{w}：{e}")
            else:
                seen.add(val)
                tags.append({"block": b, "field": f, "value": val, **({"role": t["role"]} if f == "nodes" else {}), "segs": t["segs"], "quote": t["quote"].strip(), **where(ev, t["segs"]), "by": "AI"})
    out = []
    for b in blocks:
        m, w = B.get(b["id"]), f"{b['id']}"
        if not m:
            bad.append(f"缺少 {w}")
            continue
        among = ask.inside(ev, b)
        for f in ("nodes", "topics", "fit"):
            take(w, f, m.get(f) or [], b["id"], among)
        none = m.get("none") if isinstance(m.get("none"), str) and m["none"].strip() else None
        if not m.get("nodes") and not none:
            bad.append(f"{w} 既没有知识点，也没有在 none 中写明原因")
        out.append({**b, "none": None if m.get("nodes") else none})
    for f in ("fit", "way"):
        take("整份资源", f, x.get(f) or [], None, None)
    for n in x.get("new_words") or []:
        if isinstance(n, dict) and n.get("field") in ask.FIELDS and isinstance(n.get("value"), str) and 0 < len(n["value"].strip()) <= 12 and n["value"] not in ask.words(v, n["field"]):
            news.append({"field": n["field"], "value": n["value"].strip(), "why": str(n.get("why") or "")[:80]})
    _end(bad)
    return out, tags, news


def title(text, ev):
    x, bad, tags, N = _obj(text), [], [], ask.nodes()
    L = x.get("nodes")
    if not isinstance(L, list) or len(L) > 3:
        raise Invalid("nodes 应是不超过 3 项的数组")
    for t in L:
        i = t.get("id") if isinstance(t, dict) else None
        if i not in N:
            bad.append(f"目录中没有这个编号：{i}")
        elif i in {g["value"] for g in tags}:
            bad.append(f"{i} 重复")
        elif e := cite(ev, [ev["segs"][0]["id"]], t.get("quote"), least=2):
            bad.append(f"{i}：{e}")
        else:
            tags.append({"block": None, "field": "nodes", "value": i, "role": "主要讲", "segs": [ev["segs"][0]["id"]], "quote": t["quote"].strip(), "by": "AI"})
    extra = [k for k in ("topics", "fit", "way", "blocks") if x.get(k)]
    if extra:
        bad.append(f"只有标题时不能判断 {'、'.join(extra)}")
    none = x.get("none") if isinstance(x.get("none"), str) and x["none"].strip() else None
    if not L and not none:
        bad.append("没有知识点时，应在 none 中写明原因")
    _end(bad)
    return tags, None if L else none
