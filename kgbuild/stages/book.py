"""章节结构与内容块：目录解析、标题对齐、页码映射、跨页合并。全部为规则，不调用模型。

检索性附录（名词索引等）单独存入 book/withheld.json，后续生成阶段一律不读，只供评价使用。
"""
import re
from collections import Counter
from statistics import mode

from ..pdf import parse_pages, Pdf
from ..text import jac, name_key

CN = "零一二三四五六七八九十百"
NUM = re.compile(r"^\s*(?:第\s*([\d%s]+)\s*[章篇]|chapter\s+(\d+)|((?:\d+|[A-Z])(?:\s*[.．]\s*\d+)+)|(\d+)(?=\s+[^\d\s.、)）]))\s*[.:：]?\s*" % CN, re.I)
BACK = re.compile(r"^\W*(附录|参考文献|参考书目|索引|名词索引|术语表|appendix|references|bibliography|index|glossary)", re.I)


def cn(s):
    if s.isdigit():
        return int(s)
    a, _, b = s.partition("十") if "十" in s else ("", "", s)
    return (CN.index(a) if a else 1) * 10 + (CN.index(b) if b else 0) if "十" in s else CN.index(s)


def number(title):
    """返回 (编号, 去编号标题, 层级)；没有编号时编号为 None。"""
    t = re.sub(r"^[\s*※★\\]+|\*\*$", "", title).strip()
    m = NUM.match(t)
    if not m:
        return None, t, None
    try:
        n = str(cn(m[1])) if m[1] else m[2] or m[4] or re.sub(r"\s", "", m[3]).replace("．", ".")
    except (ValueError, IndexError):
        return None, t, None
    return n, t[m.end():].strip(), n.count(".") + 1


def read_toc(pages):
    out = []
    for p in pages:
        for b in p["blocks"]:
            if b["type"] != "toc":
                continue
            for x in b["text"].split("\n"):
                m = re.match(r"(.+?)\s*[|…·.]+\s*(\d+)\s*$", x.strip())
                t = m[1] if m else x.strip()
                n, name, lv = number(t)
                if not name or name_key(name) in ("目录", "contents"):
                    continue
                if n or BACK.match(name):
                    out.append({"id": n or name, "title": name, "level": lv or 1, "optional": bool(re.match(r"\s*\\?[*※★]", t)), "printed": int(m[2]) if m else None, "back": not n and bool(BACK.match(name))})
    seen, r = set(), []
    for e in out:
        if e["id"] not in seen:
            seen.add(e["id"])
            r.append(e)
    return r


def run(ws, llm=None):
    n = len(Pdf(ws.p("source.pdf")))
    P = [ws.read(f"pages/p{p:04d}.json") for p in parse_pages(ws.cfg["pages"], n)]
    cmp = ws.read("layout/compare.json", {})
    fix = {c["block"]: c for c in ws.corrections("block")}
    warn = []
    # 页码映射：以众数偏移为准，修正个别误读
    off = Counter(p["pdf"] - p["printed"] for p in P if p["printed"] and p["kind"] in ("body", "appendix", "index"))
    offset = off.most_common(1)[0][0] if off else 0
    for p in P:
        if p["printed"] and p["kind"] in ("body", "appendix", "index") and p["pdf"] - p["printed"] != offset:
            warn.append(f"第 {p['pdf']} 页读得印刷页码 {p['printed']}，与全书偏移不符，按 {p['pdf'] - offset} 处理")
    toc = read_toc([p for p in P if p["kind"] == "toc"])
    want = {e["id"]: e for e in toc if not e["back"]}
    backs = [e["printed"] + offset for e in toc if e["back"] and e["printed"]]
    back_from = min(backs) if backs else 10 ** 9

    blocks, sections, found, withheld, strays, cur, prev = [], [], set(), [], [], None, None

    def open_section(i, title, level, optional, page):
        s = {"id": i, "title": title, "level": level, "optional": optional, "pdf": page, "printed": page - offset}
        sections.append(s)
        found.add(i)
        return s

    for p in P:
        if p["kind"] in ("cover", "front", "toc", "blank"):
            continue
        if p["kind"] in ("appendix", "index") or p["pdf"] >= back_from:
            withheld.append(p)
            continue
        box = (cmp.get(str(p["pdf"])) or {}).get("boxes") or []
        first = True
        for i, b in enumerate(p["blocks"], 1):
            bid = f"p{p['pdf']}-{i}"
            span = {"pdf": p["pdf"], **({"box": box[i - 1]} if i <= len(box) and box[i - 1] else {})}
            text = fix[bid]["text"] if bid in fix else b["text"].replace("\\*\\*", "**")
            if b["type"] == "heading":
                num, name, lv = number(text.split("\n")[0])
                e = want.get(num) if num else None
                if e and not (jac(name_key(name), name_key(e["title"])) >= .4 or name_key(name) in name_key(e["title"]) or name_key(e["title"]) in name_key(name)):
                    e = None
                if not e and want:                                     # 编号读错或缺失：按标题在附近页码中找
                    near = [x for x in want.values() if x["id"] not in found and x["printed"] and abs(x["printed"] + offset - p["pdf"]) <= 1 and name_key(x["title"]) == name_key(name)]
                    e = near[0] if len(near) == 1 else None
                if e and e["id"] not in found:
                    cur = open_section(e["id"], e["title"], e["level"], e["optional"], p["pdf"])
                    prev = None
                    continue
                if not want and (num or b.get("level", 9) <= 2):        # 没有目录的书：直接用正文标题
                    cur = open_section(num or f"s{len(sections) + 1}", name, lv or b.get("level", 2), text.strip().startswith("*"), p["pdf"])
                    prev = None
                    continue
                if want and num and lv and 1 < lv <= 3 and num.split(".")[0] == (cur or {"id": ""})["id"].split(".")[0] and num not in want:
                    strays.append(f"正文第 {p['pdf']} 页的标题“{text[:30]}”带编号但不在目录中")
            if cur is None:
                cur = open_section("0", "引言", 1, False, p["pdf"])
            if b.get("cont") and prev and prev["type"] == b["type"] and first and p["pdf"] - prev["spans"][-1]["pdf"] <= 1:
                sep = "\n" if b["type"] in ("algorithm", "adt", "table", "exercise") else ""
                prev["text"] += sep + text
                prev["spans"].append(span)
                first = False
                continue
            blk = {"id": bid, "type": b["type"], "section": cur["id"], "printed": p["pdf"] - offset, "text": text, "spans": [span]}
            blocks.append(blk)
            if b["type"] not in ("figure", "table") and not re.match(r"\s*[①②③④*†]", text):
                prev, first = blk, False if not b.get("cont") else first
    here = {p["pdf"] for p in P}
    for e in want.values():
        if e["id"] not in found and (not e["printed"] or e["printed"] + offset in here):
            warn.append(f"目录中的 {e['id']} {e['title']} 未在正文找到标题，其内容并入前一节")
    for e in want.values():                                        # 编号断档：目录很可能漏读了一项
        h, _, k = e["id"].rpartition(".")
        if k.isdigit() and int(k) > 1 and f"{h + '.' if h else ''}{int(k) - 1}" not in want:
            warn.append(f"目录编号不连续：有 {e['id']}，缺 {h + '.' if h else ''}{int(k) - 1}")
    warn += strays
    # 章节父子
    ids = {s["id"] for s in sections}
    for s in sections:
        q = s["id"]
        s["parent"] = None
        while "." in q:
            q = q.rsplit(".", 1)[0]
            if q in ids:
                s["parent"] = q
                break
    size = Counter()
    for b in blocks:
        size[b["section"]] += len(b["text"])
    for s in sections:
        s["chars"] = size[s["id"]]
    low = [int(k) for k, v in cmp.items() if v.get("second") is not None and v["kind"] == "body" and (v["second"] < ws.cfg["digitize"]["min_agreement"] or v["missing"] or v["unsupported"] or v.get("fallback"))]
    front = "\n".join(b["text"] for p in P if p["kind"] in ("cover", "front") for b in p["blocks"])[:6000]
    ws.write("book/book.json", {"pages": n, "page_offset": offset, "sections": sections, "toc_entries": len(want), "front": front, "warnings": warn, "review_pages": low,
                                "block_types": dict(Counter(b["type"] for b in blocks)), "chars": sum(size.values())})
    ws.write("book/blocks.json", blocks)
    ws.write("book/withheld.json", {"note": "检索性附录。生成阶段不得读取，仅供评价。", "pages": withheld})
    md, last = [], None
    T = {s["id"]: s for s in sections}
    for b in blocks:
        if b["section"] != last:
            last = b["section"]
            md.append(f"\n{'#' * min(6, T[last]['level'])} {last} {T[last]['title']}\n")
        md.append(f"<!-- {b['id']} 第{b['printed']}页 {b['type']} -->\n" + ("```\n" + b["text"] + "\n```" if b["type"] in ("algorithm", "adt") else b["text"]) + "\n")
    ws.write("book/book.md", "\n".join(md))
    due = sum(not e["printed"] or e["printed"] + offset in here for e in want.values())
    ws.event("book", f"{len(sections)}/{due or len(sections)} 个目录条目对齐，{len(blocks)} 个内容块，{sum(size.values())} 字，印刷页码偏移 {offset}，留出附录 {len(withheld)} 页，提示 {len(warn)} 条")
