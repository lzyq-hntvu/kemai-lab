"""逐页转写：页面图像 → 带类型的内容块。"""
import re

from ..llm import Budget, Invalid, prompt
from ..pdf import Pdf, parse_pages

TYPES = {"heading", "para", "definition", "theorem", "proof", "example", "exercise", "algorithm", "adt", "formula", "table", "figure", "toc", "index"}
KINDS = {"cover", "front", "toc", "body", "appendix", "index", "blank"}
SYSTEM = "你是文档数字化引擎，负责忠实转写扫描的教材页面。不增删，不解释。"


def parse(t):
    L = re.sub(r"^```\w*\n|\n```\s*$", "", t.strip()).split("\n")
    m = re.match(r"@@page\s+printed=(\S+)\s+kind=(\w+)", L[0].strip())
    if not m or m[2] not in KINDS:
        raise Invalid("第一行必须是 @@page printed=… kind=…")
    B = []
    for x in L[1:]:
        h = re.match(r"@@(\w+)\b(.*)$", x.strip())
        if h and h[1] in TYPES:
            a = dict(re.findall(r"(\w+)=(\w+)", h[2]))
            rest = re.sub(r"\w+=\w+", "", h[2]).strip()
            B.append({"type": h[1], **({"level": int(a["level"])} if a.get("level", "").isdigit() else {}), **({"cont": 1} if a.get("cont") == "1" else {}), "text": rest + ("\n" if rest else "")})
        elif h and h[1] != "page":
            raise Invalid(f"未知的块标记 @@{h[1]}")
        elif B:
            B[-1]["text"] += x + "\n"
        elif x.strip():
            raise Invalid("内容前缺少块标记")
    for b in B:
        b["text"] = b["text"].strip("\n")
        if b["type"] != "algorithm":
            b["text"] = b["text"].strip()
    B = [b for b in B if b["text"]]
    if not B and m[2] not in ("blank", "cover"):
        raise Invalid("没有任何内容块")
    pr = m[1].strip("·.-")
    return {"printed": int(pr) if pr.isdigit() else None, "kind": m[2], "blocks": B}


def from_layout(ws, p):
    """不用大模型时，直接由版面解析结果得到内容块（没有黑体与图意说明）。"""
    M = {"doc_title": ("heading", 1), "paragraph_title": ("heading", 3), "algorithm": ("algorithm", None), "table": ("table", None), "display_formula": ("formula", None), "formula": ("formula", None), "figure_title": ("figure", None), "content": ("toc", None), "reference_content": ("index", None)}
    d, B, pr = ws.read(f"layout/raw/p{p:04d}.json"), [], None
    for b in d["blocks"]:
        if b["label"] == "number":
            pr = int(re.sub(r"\D", "", b["text"]) or 0) or None
        if b["label"] in ("number", "footer", "header", "image", "chart", "footer_image", "header_image") or not b["text"].strip():
            continue
        t, lv = M.get(b["label"], ("para", None))
        if t == "heading":
            n = re.match(r"\s*(\d+(?:\.\d+)*)", b["text"])
            lv = 1 if re.match(r"\s*第.{1,3}章", b["text"]) else min(4, n[1].count(".") + 1) if n and "." in n[1] else 4
        B.append({"type": t, **({"level": lv} if lv else {}), "text": b["text"].strip()})
    k = "blank" if not B else "toc" if sum(b["type"] == "toc" for b in B) > len(B) / 2 else "body"
    return {"printed": pr, "kind": k, "blocks": B}


def run(ws, llm):
    from . import layout
    pdf, c = Pdf(ws.p("source.pdf")), ws.cfg
    P = parse_pages(c["pages"], len(pdf))

    def one(p):
        if c["digitize"]["primary"] == "paddle":
            d = from_layout(ws, p)
        else:
            try:
                d = llm.ask("transcribe", prompt("transcribe"), SYSTEM, [pdf.png(p, c["render"]["height"])], parse, f"第{p}页")
            except Budget:
                raise
            except (RuntimeError, Invalid) as e:                  # 个别页可能被模型服务拒绝：改用第二路解析，并标记待复核
                if c["digitize"]["second"] != "paddle":
                    raise
                layout.fetch(ws, pdf, [p])
                d = {**from_layout(ws, p), "fallback": str(e)[:200]}
                ws.event("pages", f"第 {p} 页改用第二路解析：{str(e)[:80]}")
        ws.write(f"pages/p{p:04d}.json", {"pdf": p, **d})
        return d

    if c["digitize"]["primary"] == "paddle":
        layout.fetch(ws, pdf, P)
    R = llm.map("pages", P, one, lambda p: f"第{p}页")
    from collections import Counter
    ws.event("pages", f"{len(P)} 页，{sum(len(r['blocks']) for r in R)} 块；" + "，".join(f"{k} {v}" for k, v in Counter(b["type"] for r in R for b in r["blocks"]).most_common()))
