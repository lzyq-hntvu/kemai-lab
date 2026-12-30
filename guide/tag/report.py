"""查漏、台账、新旧对照。只统计数量，不称为准确率。"""
import csv
import io
import time
from collections import Counter

from . import ask, library, review, run
from .store import DB, Err, dump, sha

FILTERS = ("未标", "缺项", "待核", "已确认", "内容已更新", "无需标注")
AUDIT = {"pending": "待核", "adopted": "已采纳", "revised": "修改后采纳", "rejected": "已拒绝"}
RESULT = {"done": "成功", "failed": "失败", "skipped": "跳过", "todo": "未处理"}


def lacks(x):
    """缺哪些必填项。只有高依据才要求讲解主题与适合环节。"""
    has = lambda f: any(t["field"] == f for t in x["tags"])
    return [n for f, n in (("nodes", "关联知识点"), *((("topics", "讲解主题"), ("fit", "适合环节")) if x["level"] == "高" else ())) if not has(f)]


def resources(world):
    """每条资源的三件事：候选状态、已发布版本、证据是否变化；再推出属于哪些筛选。"""
    s = review.latest_session()
    with DB() as db:
        ex, form = run.extra(db), review.formal(db)
        now = review.current(db, s["session_id"]) if s else {}
        out = []
        for rid, r in library.library()[1].items():
            try:
                ev, broken = library.evidence(rid, world, ex), None
            except (Err, OSError, ValueError, KeyError) as e:
                ev, broken = None, str(e) if isinstance(e, Err) else f"{type(e).__name__}"
            c, d, no = review.newest(db, world, rid), review.draft(db, world, rid), db.last(world, f"exempt:{rid}")
            key = now.get(rid) if world == "sim" else form.get(rid)
            key = key if key and key.startswith(world) else None
            v = next((x for x in review.versions(db, world, rid) if x["key"] == key), None)
            off = bool(no and no["on"])
            # 初始标签没有记录证据，按“只有标题”比较
            was = {x for x in (c and c["evidence"], d and d["evidence"], v and (v.get("evidence_sha") or library.title(r)["sha"])) if x}
            changed = bool(ev and any(x != ev["sha"] for x in was))
            have = d or (c["body"] if c and c["status"] != "rejected" else None)
            miss = lacks(have) if have else ([] if not v or v.get("candidate") or v.get("evidence_sha") else [n for f, n in (("topics", "讲解主题"), ("fit", "适合环节")) if not v[f]])
            F = ["无需标注"] if off else [f for f, on in (("未标", not c and not v and not d), ("缺项", bool(miss)), ("待核", bool(c and c["status"] == "pending")), ("已确认", bool(v and v["checked"] and not changed)), ("内容已更新", changed)) if on]
            out.append({**{k: r[k] for k in ("resource_id", "title", "kind", "medium")}, "level": ev and ev["level"], "basis": ev and ev["kind"], "broken": broken, "need": r["expects"] if ev and ev["kind"] == "标题" and r["expects"] else None,
                        "candidate": AUDIT[c["status"]] if c else "无", "draft": d and d["state"], "edits": d["edits"] if d else 0, "version": v and v["version"], "checked": bool(v and v["checked"]), "changed": changed, "miss": miss, "exempt": no["why"] if off else None, "filters": F,
                        "can_bulk": bool(c and c["status"] == "pending" and c["body"]["level"] == "高" and not d and not changed), "newer": bool(d and c and d["candidate"] != c["id"]), "nodes": len({t["value"] for t in have["tags"] if t["field"] == "nodes"}) if have else None})
        return out


def brief(t):
    return ask.nodes()[t["value"]]["name"] if t["field"] == "nodes" else t["value"]


def at(x):
    m = lambda s: f"{int(s) // 3600}:{int(s) % 3600 // 60:02d}:{int(s) % 60:02d}" if s >= 3600 else f"{int(s) // 60}:{int(s) % 60:02d}"
    return (f"约 {m(x['s'])}" if x.get("watched") else f"{m(x['s'])}–{m(x['e'])}") if "s" in x else f"P{x['page']}" if "page" in x else ""


def batches(world):
    with DB() as db:
        return [head(db, b["id"]) for b in db.all("SELECT id FROM tag_batch WHERE world=? ORDER BY at DESC", world)]


def head(db, bid):
    b = run.batch(db, bid)
    I, C = b["items"], {}
    for x in I:
        if x["candidate"]:
            C[x["candidate"]] = db.one("SELECT * FROM tag_candidate WHERE id=?", x["candidate"])
    n = Counter(x["status"] for x in I)
    audit = Counter(C[x["candidate"]]["status"] for x in I if x["status"] == "done")
    pilot = [x for x in I if x["phase"] == "pilot"]
    phase = "pilot" if any(x["status"] == "todo" for x in pilot) else "review" if len(pilot) < len(I) and not (b["approved"] or {}).get("ok") else "rest" if n["todo"] else "done"
    return {**{k: b[k] for k in ("id", "no", "title", "vocab", "by", "at", "approved")}, "total": len(I), "result": {RESULT[k]: n[k] for k in RESULT}, "audit": {v: audit[k] for k, v in AUDIT.items()}, "phase": phase, "counted_at": time.time(),
            "items": [{"resource_id": x["resource"], "title": library.get(x["resource"])["title"], "phase": x["phase"], "status": RESULT[x["status"]], "why": x["why"], "audit": AUDIT[C[x["candidate"]]["status"]] if x["candidate"] else None} for x in I]}


def account(bid):
    """一批的台账。数字取自同一时点；同时把写入的数据重新读一遍。"""
    with DB() as db:
        h, b = head(db, bid), run.batch(db, bid)
        levels, spread, rows, bad = Counter(), Counter(), [], []
        long = []
        for x in b["items"]:
            r = library.get(x["resource"])
            row = {"resource_id": x["resource"], "title": r["title"], "result": RESULT[x["status"]], "why": x["why"], "audit": None, "tags": []}
            rows.append(row)
            if not x["candidate"]:
                continue
            c = db.one("SELECT * FROM tag_candidate WHERE id=?", x["candidate"])
            row["audit"], row["teacher"] = AUDIT[c["status"]], c["why"]
            row["check"] = "通过" if sha(c["body"]) == c["sha"] else "与写入时不同"
            if row["check"] != "通过":
                bad.append(f"{r['title']}：候选与写入时不同")
            y = c["body"]
            k = len({t["value"] for t in y["tags"] if t["field"] == "nodes"})
            levels[y["level"]] += 1
            spread["3 个及以上" if k > 2 else f"{k} 个"] += 1
            if len(y["blocks"]) >= 3:
                long.append(k)
            name = {z["id"]: z for z in y["blocks"]}
            row["tags"] = [{"block": name[t["block"]]["title"] if t["block"] else "整份资源", "field": t["field"], "value": brief(t), "role": t.get("role"), "quote": t["quote"], "at": at(t), "segs": t["segs"]} for t in y["tags"]]
            row["empty"] = [{"block": z["title"], "why": z["none"]} for z in y["blocks"] if z.get("none")] + ([{"block": "整份资源", "why": y["none"]}] if y.get("none") else [])
        rids = {x["resource"] for x in b["items"]}
        for v in db.all("SELECT * FROM tag_version WHERE world=?", b["world"]):
            if v["resource"] in rids and sha(v["body"]) != v["sha"]:
                bad.append(f"{library.get(v['resource'])['title']} 版本 {v['no']}：与发布时不同")
        L = run.ledger(b["world"]).rows()
        mine = {r["call"] for r in L if r["kind"] == "begin" and r["run"].startswith(bid + "/")}
        usd = [r.get("usd") for r in L if r["kind"] == "end" and r["call"] in mine]
        cost = {"calls": len(mine), "usd": round(sum(x for x in usd if x is not None), 4), "unknown": len(mine) - sum(x is not None for x in usd)}
    ok = sum(h["result"].values()) == h["total"] and sum(h["audit"].values()) == h["result"]["成功"]
    return {**h, "sums_ok": ok, "levels": {k: levels[k] for k in "高中低"}, "spread": {k: spread[k] for k in ("0 个", "1 个", "2 个", "3 个及以上")}, "rows": rows, "readback": {"ok": not bad, "problems": bad}, "cost": cost,
            "hint": "内容较长的资源大多只关联了 1 个知识点，可能有遗漏，请抽查。" if len(long) >= 3 and sum(k <= 1 for k in long) > len(long) / 2 else None}


def table(bid):
    """供导出的表格。摘录每条不超过 40 字，不含原文全文与提示词。"""
    a, f = account(bid), io.StringIO()
    w = csv.writer(f)
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v           # 防止表格软件把内容当公式
    field = {"nodes": "关联知识点", "topics": "讲解主题", "way": "教学方式", "fit": "适合环节"}
    w.writerow(["资源编号", "资源", "处理结果", "说明", "内容块", "维度", "标签", "主次", "位置", "原文摘录（至多 40 字）", "校验", "教师处理", "教师意见"])
    for r in a["rows"]:
        pre, post = [r["resource_id"], r["title"], r["result"], r["why"]], [r.get("check") or "", r["audit"] or "", r.get("teacher") or ""]
        L = [[t["block"], field[t["field"]], t["value"], t["role"] or "", t["at"], (t["quote"] or "")[:40]] for t in r["tags"]] + [[e["block"], "关联知识点", "无匹配", "", "", e["why"]] for e in r.get("empty", [])]
        for x in L or [[""] * 6]:
            w.writerow([safe(v) for v in pre + x + post])
    return "\ufeff" + f.getvalue()


# ---------------------------------------------------------------- 新旧对照
def flat(body):
    """同一资源内按“维度＋词＋主次”比较。块的划分可能不同，不作为差别。"""
    out = {}
    for t in body["tags"]:
        k = (t["field"], t["value"])
        if k not in out or t.get("role") == "主要讲":
            out[k] = t
    return {(*k, t.get("role") or ""): t for k, t in out.items()}


def compare(bid):
    """这一批的结果与同一资源上一份候选对照。"""
    with DB() as db:
        b, out = run.batch(db, bid), []
        for x in b["items"]:
            if not x["candidate"]:
                continue
            c = db.one("SELECT rowid AS n,* FROM tag_candidate WHERE id=?", x["candidate"])
            o = db.one("SELECT * FROM tag_candidate WHERE world=? AND resource=? AND rowid<? ORDER BY rowid DESC LIMIT 1", b["world"], x["resource"], c["n"])
            A, B = flat(o["body"]) if o else {}, flat(c["body"])
            say = lambda T: [{"field": t["field"], "value": brief(t), "role": t.get("role"), "at": at(t), "quote": t["quote"]} for t in T]
            out.append({"resource_id": x["resource"], "title": library.get(x["resource"])["title"], "before": bool(o), "added": say(B[k] for k in B if k not in A), "removed": say(A[k] for k in A if k not in B), "same": say(B[k] for k in B if k in A)})
        return out


# ---------------------------------------------------------------- 口径
def set_vocab(world, op):
    """改词表只产生新版本，不会触发任何重跑。"""
    f, val = op.get("field"), str(op.get("value") or "").strip()
    if f not in ask.FIELDS or not 0 < len(val) <= 12:
        raise Err("词语应为 1 到 12 个字")
    with DB() as db:
        v = {**ask.vocab(db, world)}
        L = [dict(x) for x in v[f]]
        if op.get("op") == "add":
            if val in [x["value"] for x in L]:
                raise Err("词表里已经有这个词")
            means = str(op.get("means") or "").strip()
            if not means:
                raise Err("请写明这个词的含义，模型要按它判断")
            L.append({"value": val, "means": means[:80], **({"say": f"讲{val}"} if f == "topics" else {"say": f"适合{val}"} if f == "fit" else {})})
        elif op.get("op") == "remove":
            if val not in [x["value"] for x in L]:
                raise Err("词表里没有这个词")
            L = [x for x in L if x["value"] != val]
            if not L:
                raise Err("每一类至少保留一个词")
        else:
            raise Err("没有这种修改")
        v.update({f: L, "version": v["version"] + 1})
        db.note(world, "vocab", v)
        db.revise(world, "", "vocab", {k: op.get(k) for k in ("op", "field", "value", "means")}, str(op.get("why") or ""))
        return v


def suggestions(world):
    """模型建议的新词，去掉已收入的。"""
    with DB() as db:
        v, out = ask.vocab(db, world), {}
        for c in db.all("SELECT resource,body FROM tag_candidate WHERE world=? ORDER BY rowid", world):
            for n in c["body"]["new_words"]:
                if n["value"] not in ask.words(v, n["field"]):
                    x = out.setdefault((n["field"], n["value"]), {**n, "from": []})
                    t = library.get(c["resource"])["title"]
                    t in x["from"] or x["from"].append(t)
        return list(out.values())


def why_changed(world):
    """教师修改的原因合计，用来改进词表与提示词。"""
    with DB() as db:
        L = db.all("SELECT kind,why FROM tag_revision WHERE world=? AND kind IN ('edit','reject')", world)
    return [{"why": k, "n": n} for k, n in Counter(x["why"] for x in L if x["why"]).most_common(8)]
