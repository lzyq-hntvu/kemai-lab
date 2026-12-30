"""资源清单与证据。证据只在本机读取，不入库：转写在 data/raw/transcripts，教材正文与题干概述来自已有的私有数据。

证据的统一格式：{resource_id, kind, level, unit, tool, segs: [{id, text, s, e} 或 {id, text, page}]}
"""
import json
import os
import re
import sqlite3
from functools import lru_cache
from pathlib import Path

from .. import data
from . import sim
from .store import Err, sha

BASE = data.ROOT / "data/guide/tag"
KIND = {"video": "整讲视频", "book": "教材小节", "exam": "题目", "other": "其他"}
MARGIN = 30         # 转写末尾允许超出登记时长的秒数


def raw():
    return Path(os.environ.get("KEMAI_RAW") or data.ROOT / "data")


@lru_cache
def library():
    x = json.loads((BASE / "library.json").read_text(encoding="utf-8"))
    return x["first"], {r["resource_id"]: {**r, "kind": "视频片段" if r["parent_id"] else KIND[r["medium"]]} for r in x["resources"]}


def get(rid):
    r = library()[1].get(rid)
    if not r:
        raise Err(f"没有资源 {rid}")
    return r


def stem(rid):
    """片段编号的前缀：wz-ds/ep160 → ep160。"""
    return rid.split("/")[-1]


def seal(e):
    e["sha"] = sha({k: v for k, v in e.items() if k != "sha"})
    return e


def title(r):
    return seal({"resource_id": r["resource_id"], "kind": "标题", "level": "低", "unit": None, "tool": None, "segs": [{"id": f"{stem(r['resource_id'])}-title", "text": r["original_title"]}]})


def timed(r, rows, tool, kind="转写", simulated=False):
    """rows 为 [(开始, 结束, 文字)]，按时间先后编号。"""
    lo, hi = r["segment"] or (0, r["seconds"] + MARGIN)
    rows = sorted((round(float(s), 2), round(float(e), 2), str(t).strip()) for s, e, t in rows if str(t).strip())
    if not rows:
        raise Err("转写中没有文字")
    for s, e, _ in rows:
        if not lo - 1 <= s <= e <= hi + 1:
            raise Err(f"有一段的时间是 {s}–{e} 秒，超出这一讲的 {r['seconds']} 秒。请确认单位是秒，并且对应的是这一讲")
    return seal({"resource_id": r["resource_id"], "kind": kind, "level": "高", "unit": "秒", "tool": tool, **({"simulated": True} if simulated else {}),
                 "segs": [{"id": f"{stem(r['resource_id'])}-s{i:04d}", "text": t, "s": s, "e": e} for i, (s, e, t) in enumerate(rows, 1)]})


def clean(t):
    return re.sub(r"\s+", " ", re.sub(r"</?t[rdh][^>]*>|</?table[^>]*>", " ", t)).strip()


@lru_cache(maxsize=1)
def paras(p, _):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def book(r):
    f = raw() / "derived/paras.json"
    if not f.is_file():
        return None
    P = paras(str(f), f.stat().st_mtime)
    head = re.compile(re.escape(r["section"]) + r"\s*\D")
    a = next((i for i, x in enumerate(P) if x["h"] in (1, 2, 3) and head.match(x["text"]) and int(x["page"]) == r["pages"][0]), None)
    if a is None:
        return None
    b = next((i for i in range(a + 1, len(P)) if P[i]["h"] in (1, 2, 3)), len(P))
    segs = [(int(x["page"]), clean(x["text"])) for x in P[a + 1:b]]
    return seal({"resource_id": r["resource_id"], "kind": "正文", "level": "高", "unit": "页", "tool": "教材解析稿", "segs": [{"id": f"{stem(r['resource_id'])}-p{i:03d}", "text": t, "page": p} for i, (p, t) in enumerate((x for x in segs if x[1]), 1)]})


def query(q, *a):
    f = raw() / "study/index.db"
    if not f.is_file():
        return []
    c = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True)
    try:
        return c.execute(q, a).fetchall()
    finally:
        c.close()


def exam(r):
    # 只取题干概述。原表另有知识点与能力标注，不能给模型看
    x = query("SELECT stem FROM exam WHERE id=?", stem(r["resource_id"]))
    return seal({"resource_id": r["resource_id"], "kind": "题干概述", "level": "中", "unit": None, "tool": None, "segs": [{"id": f"{stem(r['resource_id'])}-q1", "text": x[0][0]}]}) if x else None


def transcripts():
    return raw() / "raw/transcripts"


def transcript(r):
    d = transcripts()
    now = json.loads((d / "index.json").read_text(encoding="utf-8")).get(r["resource_id"]) if (d / "index.json").is_file() else None
    if now:
        e = json.loads((d / now).read_text(encoding="utf-8"))
        if sha({k: v for k, v in e.items() if k != "sha"}) != e["sha"]:
            raise Err(f"{r['title']}：转写文件与导入时不同，请重新导入")
        return e
    if r["parent_id"]:
        a, b = r["segment"]
        x = query("SELECT t.s,t.e,t.text FROM tr t JOIN ep e ON t.ep=e.id WHERE e.bv=? AND t.s>=? AND t.e<=? ORDER BY t.s", r["bvid"], a - .01, b + .01)
        return timed(r, x, "自动转写，待听原声核对") if x else None
    return None


def evidence(rid, world="real", extra=()):
    """现有的最好证据；什么都没有时退回标题。"""
    r = get(rid)
    if world == "sim":
        return sim.evidence(r, extra) or title(r)
    f = {"video": transcript, "book": book, "exam": exam}.get(r["medium"])
    return f and f(r) or title(r)


def missing():
    """缺少的材料：应当有内容证据、现在只有标题的资源。"""
    return [{"resource_id": i, "title": r["title"], "need": r["expects"]} for i, r in library()[1].items() if r["expects"] and evidence(i)["kind"] == "标题"]


# ---------------------------------------------------------------- 导入转写
def stamp(t):
    h, m, s = re.fullmatch(r"\s*(\d+):(\d\d):(\d\d[.,]\d+)\s*", t).groups()
    return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))


def parse(name, text):
    """认得 SRT，以及带 segments（start、end、text）的 JSON。没有时间的整篇文字不当作转写。"""
    if name.lower().endswith(".srt"):
        out = []
        for b in re.split(r"\n\s*\n", text.replace("\r", "").lstrip("\ufeff").strip()):
            L = b.split("\n")
            k = next((i for i, x in enumerate(L) if "-->" in x), None)
            if k is not None:
                a, z = L[k].split("-->")
                out.append((stamp(a), stamp(z), "".join(L[k + 1:])))
        return out, {}
    x = json.loads(text)
    S = x.get("segments") if isinstance(x, dict) else x
    if not isinstance(S, list) or not S:
        raise Err("文件里没有 segments。需要每段的开始、结束时间和文字")
    return [(s.get("start", s.get("s")), s.get("end", s.get("e")), s["text"]) for s in S], {k: x[k] for k in ("engine", "tool", "model") if isinstance(x, dict) and x.get(k)}


def bring(rid, path, tool=None):
    """导入一份转写。旧文件保留，只改变当前使用的是哪一份。"""
    r, p, d = get(rid), Path(path), transcripts()
    if r["medium"] != "video":
        raise Err("只有视频需要导入转写")
    try:
        rows, meta = parse(p.name, p.read_text(encoding="utf-8-sig"))
        e = timed(r, rows, tool or "、".join(map(str, meta.values())) or "未注明")
    except (ValueError, KeyError, TypeError, AttributeError) as x:
        raise Err(f"{p.name} 的格式认不出来（{type(x).__name__}）") from None
    d.mkdir(parents=True, exist_ok=True)
    f = f"{stem(rid)}-{e['sha'][:10]}.json"
    (d / f).write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    idx = json.loads((d / "index.json").read_text(encoding="utf-8")) if (d / "index.json").is_file() else {}
    (d / "index.json").write_text(json.dumps({**idx, rid: f}, ensure_ascii=False, indent=1), encoding="utf-8")
    return e
