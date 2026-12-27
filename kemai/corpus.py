"""原始材料装载：星光三图谱 JSON、教材段落、章节、课件与小雅回读。全部只读。"""
import functools
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict

from .config import RAW, DERIVED, XLSX_CG, XLSX_PG, XLSX_QB
from . import xlsx

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def jload(p):
    return json.loads((RAW / p).read_text(encoding="utf-8"))


def norm(t):
    return re.sub(r"[\W_]+", "", t or "")


@functools.lru_cache(None)
def kg():
    return jload("knowledge_graph_GRAPH.json")


@functools.lru_cache(None)
def pg():
    return jload("problem_graph_DATA.json")


@functools.lru_cache(None)
def cg():
    return jload("ability_graph_DATA.json")


@functools.lru_cache(None)
def readback(name):
    return jload("readback/" + name)


def flatten(graph):
    """把星光嵌套树压平：name -> {name, depth, parent, chapter, module, path, desc, objective, inferred, sources, children, order}"""
    out = {}

    def walk(n, d, par, path, mod):
        nm = n["nodeName"]
        mod = nm if d == 1 else mod
        out[nm] = dict(name=nm, depth=d, parent=par, chapter=path[0] if path else nm, module=mod, path=path,
                       desc=n.get("description") or "", objective=n.get("objective") or "",
                       inferred=bool(n.get("inferred")), sources=n.get("sources") or [],
                       children=[c["nodeName"] for c in n["children"]], order=len(out), key=n.get("_k", nm))
        for c in n["children"]:
            walk(c, d + 1, nm, path + [nm], mod)
    for n in graph["nodeList"]:
        walk(n, 0, None, [], None)
    return out


@functools.lru_cache(None)
def kg_flat():
    return flatten(kg())


def triples(graph):
    return [(s["outNodeName"], s["edgeName"], t) for s in graph["spoList"] for t in s["inNodeNames"]]


@functools.lru_cache(None)
def sem():
    return triples(kg())


@functools.lru_cache(None)
def problems():
    return {p["name"]: p for p in pg()["problems"]}


@functools.lru_cache(None)
def rows_pg():
    return [(r + [None] * 5)[:5] for r in xlsx.read(XLSX_PG)[1][2:] if len(r) > 1 and r[1]]


@functools.lru_cache(None)
def rows_cg():
    return [(r + [None] * 5)[:5] for r in xlsx.read(XLSX_CG)[1][3:] if len(r) > 1 and r[1]]


@functools.lru_cache(None)
def rows_qb():
    return [(r + [None] * 63)[:63] for r in xlsx.read(XLSX_QB)[1][3:] if r and r[0]]


def pg_test(name):
    return [(r + [None] * 5)[:5] for r in xlsx.read(RAW / "xlsx" / name)[1][2:] if len(r) > 1 and r[1]]


# ---------- 教材 ----------
def _docx_paras():
    """与 python-docx 的 doc.paragraphs 同序：仅 body 直接子级 w:p。para 编号 = 下标 + 1。"""
    f = next((RAW / "textbook").glob("*.docx"))
    z = zipfile.ZipFile(f)
    styles = {s.get(W + "styleId"): s.find(W + "name").get(W + "val")
              for s in ET.fromstring(z.read("word/styles.xml")).findall(W + "style")}
    out = []
    for p in ET.fromstring(z.read("word/document.xml")).find(W + "body").findall(W + "p"):
        s = p.find(f"{W}pPr/{W}pStyle")
        st = styles.get(s.get(W + "val"), "") if s is not None else ""
        buf = []
        for r in p.findall(W + "r"):
            for c in r:
                if c.tag == W + "t":
                    buf.append(c.text or "")
                elif c.tag in (W + "br", W + "cr"):
                    buf.append("\n")
                elif c.tag == W + "tab":
                    buf.append("\t")
        m = re.match(r"heading (\d)", st, re.I)
        out.append({"text": "".join(buf), "h": int(m.group(1)) if m else 0})
    return out


def _pages(paras):
    """用带页码锚点的 Markdown 给段落标注原书页码（单调对齐；对齐不上的段继承上一段页码）。"""
    md = next((RAW / "textbook").glob("*锚点.md")).read_text(encoding="utf-8")
    parts = re.split(r"<!--\s*▤\s*PDF页\s*(\d+)\s*｜\s*原书页\s*(\S+?)\s*-->", md)
    pages = [(int(parts[i]), parts[i + 1], norm(parts[i + 2])) for i in range(1, len(parts) - 2, 3)]
    cur, hit = 0, 0
    for p in paras:
        key = norm(p["text"])[:16]
        if len(key) >= 6:
            for j in range(cur, min(cur + 5, len(pages))):
                if key in pages[j][2]:
                    cur, hit = j, hit + 1
                    break
        p["pdf"], p["page"] = pages[cur][0], pages[cur][1]
    for i in range(len(paras) - 2, -1, -1):      # 标题过短无法对齐时，取其后正文的页码
        if paras[i]["h"]:
            paras[i]["pdf"], paras[i]["page"] = paras[i + 1]["pdf"], paras[i + 1]["page"]
    return hit


@functools.lru_cache(None)
def paras():
    f = DERIVED / "paras.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    ps = _docx_paras()
    _pages(ps)
    DERIVED.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(ps, ensure_ascii=False), encoding="utf-8")
    return ps


CN = "一二三四五六七八九十"


@functools.lru_cache(None)
def sections():
    """教材结构：章(h1)/节(h2)/小节(h3) 的段落区间 [start,end]（1-based，闭区间）。"""
    ps, out, open_ = paras(), [], {}
    for i, p in enumerate(ps, 1):
        if i < 215 or i >= 3895 or p["h"] not in (1, 2, 3):
            continue
        for lv in list(open_):
            if lv >= p["h"]:
                open_.pop(lv)["end"] = i - 1
        s = dict(level=p["h"], title=p["text"].strip(), start=i, end=3894,
                 chapter=open_[1]["title"] if 1 in open_ else p["text"].strip())
        out.append(s)
        open_[p["h"]] = s
    return out


def section_of(para, level):
    best = None
    for s in sections():
        if s["level"] <= level and s["start"] <= para <= s["end"]:
            best = s
    return best


@functools.lru_cache(None)
def slides():
    """12 份真实课件的逐页文字。"""
    out = {}
    for f in sorted((RAW / "pptx").glob("*.pptx")):
        z = zipfile.ZipFile(f)
        ns = sorted((int(m.group(1)), n) for n in z.namelist() if (m := re.match(r"ppt/slides/slide(\d+)\.xml$", n)))
        pages = []
        for i, n in ns:
            root = ET.fromstring(z.read(n))
            ts = ["".join(t.text or "" for t in p.iter(A + "t")) for p in root.iter(A + "p")]
            pages.append([t for t in ts if t.strip()])
        out[f.stem] = pages
    return out


@functools.lru_cache(None)
def edges_out():
    d = defaultdict(list)
    for a, e, b in sem():
        d[a].append((e, b))
    return d
