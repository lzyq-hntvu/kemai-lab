"""教师页的数据接口：/guide/api/tag/…。只供本机访问。"""
import json
import urllib.parse

from .. import data
from ..plan.ledger import Stop
from . import ask, library, report, review, run, sim
from .store import DB, WORLDS, Err


def world(x):
    if x not in WORLDS:
        raise Err("请指明是真实资源还是模拟练习")
    return x


def state(w):
    a, miss = run.authorization()
    s = review.latest_session()
    with DB() as db:
        v, ex = ask.vocab(db, w), run.extra(db)
    return {"resources": report.resources(w), "filters": report.FILTERS, "batches": report.batches(w), "vocab": v, "suggest": report.suggestions(w), "whys": report.why_changed(w), "first": library.library()[0], "missing": library.missing() if w == "real" else [],
            "can_run": w == "sim" or not miss, "blocked": [] if w == "sim" else miss, "budget": run.ledger(w).state(), "session": s and {"no": s["no"], "id": s["session_id"]}, "late": sim.LATE if w == "sim" and sim.LATE not in ex else None, "progress": run.progress()}


def desk(w, rid):
    """复核一条资源所需的全部内容。原文只发给本机页面。"""
    r, s = library.get(rid), review.latest_session()
    with DB() as db:
        d, c = review.draft(db, w, rid), review.newest(db, w, rid)
        if c:
            review.candidate(db, c["id"])
        cur = library.evidence(rid, w, run.extra(db))
        body = d or (review.from_candidate(c) if c and c["status"] != "rejected" else None)
        ev = review.evidence_of(db, w, rid, body["evidence"]) if body else cur
        V = [{k: v.get(k) for k in ("key", "version", "nodes", "topics", "fit", "way", "clips", "editor", "at", "simulated", "why", "level", "basis", "checked")} for v in review.versions(db, w, rid)]
        return {"resource": r, "evidence": ev, "evidence_changed": cur["sha"] != ev["sha"], "body": body, "started": bool(d), "new_words": c["body"]["new_words"] if c else [], "status": report.AUDIT[c["status"]] if c else "无", "reject_why": c["why"] if c and c["status"] == "rejected" else None, "newer": bool(d and c and d["candidate"] != c["id"]), "versions": V,
                "formal": review.formal(db).get(rid), "session": review.current(db, s["session_id"]).get(rid) if s else None, "session_no": s and s["no"], "history": db.all("SELECT kind,body,why,at FROM tag_revision WHERE world=? AND resource=? ORDER BY id DESC LIMIT 60", w, rid),
                "exempt": db.last(w, f"exempt:{rid}")}


def get(p, q):
    w = world(q.get("w"))
    if p == "state":
        return state(w)
    if p == "progress":
        return {**run.progress(), "batches": report.batches(w)}
    if p == "desk":
        return desk(w, q.get("r"))
    if p == "account":
        return report.account(q.get("b"))
    if p == "compare":
        return report.compare(q.get("b"))
    if p == "table":
        return report.table(q.get("b"))
    if p == "nodes":
        return [{"id": n["id"], "name": n["name"], "chapter": n["chapter"]} for n in ask.nodes().values()]
    return None


def post(p, b):
    w, r = world(b.get("w")), b.get("r")
    if p == "edit":
        review.edit(w, r, b.get("op") or {}, b.get("why"))
    elif p == "accept":
        review.accept(w, r)
    elif p == "reject":
        review.reject(w, r, b.get("why"))
    elif p == "renew":
        review.renew(w, r)
    elif p == "publish":
        return {"key": review.publish(w, r, b.get("scope")), **desk(w, r)}
    elif p == "restore":
        review.restore(w, r, b.get("key"), b.get("scope"))
    elif p == "bulk":
        return {"result": review.bulk(w, b.get("resources") or []), "state": state(w)}
    elif p == "exempt":
        review.exempt(w, r, b.get("on"), b.get("why") or "")
    elif p == "batch":
        i = run.create(w, b.get("resources") or [], b.get("pilot"), str(b.get("title") or "")[:40] or None)
        if b.get("start"):
            run.start(i, backend=backend(w, b))
        return {"id": i, "state": state(w)}
    elif p == "start":
        run.start(b.get("b"), bool(b.get("retry")), backend(w, b))
        return state(w)
    elif p == "stop":
        run.NOW.get("stop") and run.NOW["stop"].set()
        return state(w)
    elif p == "approve":
        run.approve(b.get("b"), b.get("ok"), str(b.get("note") or ""))
        return state(w)
    elif p == "vocab":
        report.set_vocab(w, b)
        return state(w)
    elif p == "late":
        if w != "sim":
            raise Err("真实转写请用命令行导入")
        with DB() as db:
            db.note("sim", "extra", [sim.LATE])
        return state(w)
    else:
        return None
    return desk(w, r)


def backend(w, b):
    """模拟时放慢一点，便于看清逐条处理；fail 让指定条目出错，用来演示重试。"""
    if w != "sim":
        return None
    bad = b.get("fail")
    return sim.Backend({x: run.FIX + 1 for x in bad if isinstance(x, str)} if isinstance(bad, list) else {}, .35)


def handle(method, path, query, body=b""):
    try:
        x = get(path, dict(urllib.parse.parse_qsl(query))) if method == "GET" else post(path, json.loads(body or b"{}"))
        return (200, x) if x is not None else (404, {"error": "没有这个接口"})
    except (Err, Stop, data.Invalid) as e:
        return 409, {"error": str(e)}
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration) as e:
        return 400, {"error": f"请求内容有误（{type(e).__name__}）"}
