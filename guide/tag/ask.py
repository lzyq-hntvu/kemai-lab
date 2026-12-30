"""拼提示词。提示词、词表都在 skill/ 目录，不写进代码。"""
import json
import re
from functools import lru_cache
from pathlib import Path

from ..plan import inputs
from .store import sha

SKILL = Path(__file__).parent / "skill"
SYSTEM = "你协助一位《数据结构》教师整理教学资源。你只根据给出的文字判断，结果供教师核对。"
FIELDS = ("topics", "way", "fit")
UNSEEN = ("动画演示", "板书推导")          # 只看文字判断不了


@lru_cache
def template(name):
    return (SKILL / f"{name}-1.md").read_text(encoding="utf-8").replace("\r\n", "\n")


@lru_cache
def nodes():
    """{编号: {name, chapter}}，按教材先后。"""
    return {n["id"]: n for n in inputs.read(inputs.BASE / "input-1/catalogue.json")}


@lru_cache
def catalogue():
    C = inputs.read(inputs.BASE / "input-1/chapters.json")
    return "\n\n".join(f"第 {c['id']} 章 {c['title']}\n" + "\n".join(f"{n['id']} {n['name']}" for n in nodes().values() if n["chapter"] == c["id"]) for c in C)


def vocab(db, world):
    """当前词表。第 1 版随仓库提供，之后的版本由教师在页面上修改产生。"""
    return db.last(world, "vocab") or json.loads((SKILL / "vocab-1.json").read_text(encoding="utf-8"))


def words(v, f):
    return [x["value"] for x in v[f]]


def fill(name, **kw):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: kw[m[1]], template(name))


def lines(segs):
    return "\n".join(f"[{s['id']}] {s['text']}" for s in segs)


def inside(ev, b):
    ids = [s["id"] for s in ev["segs"]]
    return ev["segs"][ids.index(b["from"]):ids.index(b["to"]) + 1]


def chunk(r, ev):
    return fill("chunk", title=r["original_title"], text=lines(ev["segs"]))


def match(r, ev, blocks, v):
    voc = "\n".join(f"{f}\n" + "\n".join(f"- {x['value']}：{x['means']}" for x in v[f]) for f in FIELDS)
    basis = {"转写": "视频转写，由语音识别得来，可能有错字", "正文": "教材正文", "题干概述": "只有题干的概述，没有完整题目"}[ev["kind"]]
    return fill("match", title=r["original_title"], basis=basis, vocab=voc, catalogue=catalogue(), text="\n\n".join(f"【{b['id']}】{b['title']}\n{lines(inside(ev, b))}" for b in blocks))


def title(r):
    return fill("title", title=r["original_title"], catalogue=catalogue())


def finger(rid, ev, v, model, effort):
    """与结果有关的一切。相同就沿用已有候选，不再调用。"""
    return sha([rid, ev["sha"], sha(catalogue()), sha([v[f] for f in FIELDS]), [sha(template(t)) for t in ("chunk", "match", "title")], sha(SYSTEM), model, effort])
