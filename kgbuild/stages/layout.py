"""第二路解析：与转写互相独立，用来发现漏字与臆造，并为内容块提供页面坐标。"""
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter

from ..pdf import Pdf, parse_pages
from ..text import grams, norm

SKIP = {"number", "footer", "header", "image", "chart", "footer_image", "header_image", "seal"}


def _req(url, token=None, data=None, ctype=None, timeout=120, tries=5):
    q = urllib.request.Request(url, data)
    if token:
        q.add_header("Authorization", "bearer " + token)
    if ctype:
        q.add_header("Content-Type", ctype)
    for i in range(tries):
        try:
            return urllib.request.urlopen(q, timeout=timeout).read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise RuntimeError(f"HTTP {e.code}：{e.read()[:200].decode(errors='replace')}") from None
        except OSError:
            if i == tries - 1:
                raise
        time.sleep(4 * (i + 1))


def _submit(c, token, name, data):
    bd = uuid.uuid4().hex
    F = {"model": c["paddle_model"], "optionalPayload": json.dumps({"useDocOrientationClassify": False, "useDocUnwarping": False, "useChartRecognition": False})}
    body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in F.items())
    body += f'--{bd}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/pdf\r\n\r\n'.encode() + data + f"\r\n--{bd}--\r\n".encode()
    for i in range(6):
        j = json.loads(_req(c["paddle_url"], token, body, f"multipart/form-data; boundary={bd}", 300))
        if j.get("code") == 0:
            return j["data"]["jobId"]
        if j.get("code") != 12002:                                # 12002：提交过于频繁
            raise RuntimeError(f"PaddleOCR 提交失败：{j.get('msg')}")
        time.sleep(3 * (i + 1))
    raise RuntimeError("PaddleOCR 持续限流，请稍后重跑本阶段")


def fetch(ws, pdf, P):
    c = ws.cfg["digitize"]
    todo = [p for p in P if not ws.p(f"layout/raw/p{p:04d}.json").exists()]
    if not todo:
        return
    token = os.environ[c["paddle_token_env"]]
    ws.p("layout/raw").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    chunks = [todo[i:i + c["chunk_pages"]] for i in range(0, len(todo), c["chunk_pages"])]

    def submit(ps):
        f = ws.p(f"layout/chunk{ps[0]}.pdf")
        pdf.subset(ps, f)
        try:
            return _submit(c, token, f"part{ps[0]}.pdf", f.read_bytes())
        finally:
            f.unlink()

    live = [[submit(ps), ps, 0] for ps in chunks]
    ws.event("layout", f"已提交 {len(live)} 个任务，共 {len(todo)} 页")
    while live:
        time.sleep(5)
        if time.time() - t0 > c["paddle_wait"]:
            raise RuntimeError(f"PaddleOCR 仍有 {len(live)} 个任务未返回；已取回的页不会重复解析")
        for j in list(live):
            d, why = json.loads(_req(f"{c['paddle_url']}/{j[0]}", token))["data"], None
            if d["state"] == "done":
                try:
                    _store(ws, c, j[1], _req(d["resultUrl"]["jsonUrl"], tries=2))
                    live.remove(j)
                    ws.event("layout", f"取回 {len(j[1])} 页，用时 {time.time() - t0:.0f} 秒")
                    continue
                except (OSError, RuntimeError) as e:              # 结果存储按编号分片，个别分片可能不可达：重新提交
                    why = str(e)
            elif d["state"] == "failed":
                why = d.get("errorMsg")
            if why:
                j[2] += 1
                if j[2] > 6:
                    raise RuntimeError(f"PaddleOCR 任务多次失败：{why}")
                j[0] = submit(j[1])


def _store(ws, c, ps, data):
    R = [r for l in data.decode().splitlines() if l.strip() for r in json.loads(l)["result"]["layoutParsingResults"]]
    if len(R) != len(ps):
        raise RuntimeError(f"返回 {len(R)} 页，应为 {len(ps)} 页")
    for p, r in zip(ps, R):
        u = r["prunedResult"]
        W, H = u["width"], u["height"]
        ws.write(f"layout/raw/p{p:04d}.json", {"pdf": p, "engine": c["paddle_model"], "blocks": [
            {"label": b["block_label"], "bbox": [round(b["block_bbox"][0] / W, 4), round(b["block_bbox"][1] / H, 4), round(b["block_bbox"][2] / W, 4), round(b["block_bbox"][3] / H, 4)], "text": b["block_content"]} for b in u["parsing_res_list"]]})


plain = lambda s: norm(re.sub(r"<[^>]+>|\|[-:| ]+\||[*#|]", " ", s))


def overlap(a, b):
    """两段文本的二元组多重集 F1，不受分块与阅读顺序影响。"""
    x, y = Counter(a[i:i + 2] for i in range(len(a) - 1)), Counter(b[i:i + 2] for i in range(len(b) - 1))
    n = sum((x & y).values())
    return 2 * n / (sum(x.values()) + sum(y.values())) if x and y else (1.0 if not x and not y else 0.0)


def compare(page, raw, native, stamp=()):
    """核对一页：一致度、疑似漏转写、疑似无依据，并给每个块定位。"""
    B = page["blocks"]
    R = [r for r in raw["blocks"] if r["label"] not in SKIP and len(plain(r["text"])) > 3] if raw else []
    main = "".join(plain(b["text"] if b["type"] != "figure" else b["text"].split("\n")[0]) for b in B)
    out = {"native": round(overlap(main, plain(native)), 3) if native else None}
    if not raw:
        return out
    body = [r for r in R if plain(r["text"]) not in stamp]
    out["second"] = round(overlap(main, "".join(plain(r["text"]) for r in body)), 3)
    G = grams(main)
    out["missing"] = [r["text"][:120] for r in body if len(t := plain(r["text"])) >= 12 and len(grams(t) & G) / len(grams(t)) < .6 and r["label"] != "table"]
    S = grams("".join(plain(r["text"]) for r in raw["blocks"]))
    out["unsupported"] = []
    boxes = []
    for i, b in enumerate(B):
        t = plain(b["text"].split("\n")[0] if b["type"] == "figure" else b["text"])
        if len(t) >= 16 and b["type"] not in ("figure", "table", "formula") and len(grams(t) & S) / len(grams(t)) < .6:
            out["unsupported"].append(b["text"][:120])
        g, box = grams(t), None
        hit = [r for r in raw["blocks"] if (u := grams(plain(r["text"]))) and len(plain(r["text"])) > 1 and (len(g & u) / len(u) > .6 or len(g & u) / max(1, len(g)) > .6) and r["label"] not in ("footer", "number", "header")]
        if b["type"] == "figure":
            hit += [r for r in raw["blocks"] if r["label"] in ("image", "chart") and hit and abs(r["bbox"][3] - hit[0]["bbox"][1]) < .12]
        if hit:
            box = [min(r["bbox"][0] for r in hit), min(r["bbox"][1] for r in hit), max(r["bbox"][2] for r in hit), max(r["bbox"][3] for r in hit)]
        boxes.append(box)
    out["boxes"] = boxes
    return out


def run(ws, llm):
    c, pdf = ws.cfg, Pdf(ws.p("source.pdf"))
    P = parse_pages(c["pages"], len(pdf))
    use = c["digitize"]["second"] == "paddle"
    if use and not os.environ.get(c["digitize"]["paddle_token_env"]) and not all(ws.p(f"layout/raw/p{p:04d}.json").exists() for p in P):
        use = False
        ws.event("layout", f"未设置环境变量 {c['digitize']['paddle_token_env']}，跳过第二路解析：不能核对转写，也不能在原页上标出依据位置")
    if use:
        fetch(ws, pdf, P)
    raw = {p: ws.read(f"layout/raw/p{p:04d}.json") for p in P} if use else {}
    n = Counter(t for r in raw.values() for t in {plain(b["text"]) for b in r["blocks"]} if 3 < len(t) < 60)
    stamp = {t for t, k in n.items() if k >= max(5, .2 * len(P))}    # 在许多页上重复出现的短行是水印或页眉，不参与核对
    out = {}
    for p in P:
        d = ws.read(f"pages/p{p:04d}.json")
        out[p] = {"kind": d["kind"], **({"fallback": d["fallback"]} if d.get("fallback") else {}), **compare(d, raw.get(p), pdf.text(p), stamp)}
    ws.write("layout/compare.json", out)
    B = [v for v in out.values() if v["kind"] == "body"]
    if use and B:
        v = sorted(x["second"] for x in B)
        low = [p for p, x in out.items() if x["kind"] == "body" and (x["second"] < c["digitize"]["min_agreement"] or x["missing"] or x["unsupported"] or x.get("fallback"))]
        nb = [b for x in out.values() for b in x["boxes"]]
        ws.event("layout", f"正文页两路一致度中位数 {v[len(v) // 2]:.3f}，最低 {v[0]:.3f}；待复核 {len(low)} 页；{sum(b is not None for b in nb)}/{len(nb)} 块已定位")
