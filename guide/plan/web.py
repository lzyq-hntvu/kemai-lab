"""研究页的数据接口：/guide/api/plan/…。只读写 KEMAI_PLAN_DIR，不发起模型调用。"""
import json
import urllib.parse

from .. import content, data
from . import adopt, compare, inputs, ledger, model, review, run, sim


def frozen():
    return inputs.Frozen(1)


def saved():
    """随仓库提供的规划摘要。没有运行记录的机器用它展示。"""
    d = inputs.BASE / "results"
    return {p.stem: inputs.read(p) for p in sorted(d.glob("*.json"))} if d.is_dir() else {}


def ready():
    """正式实验前的准备情况。"""
    a, miss = model.allowed()
    fz, c = frozen(), review.criteria()
    lim = {"usd": (a or {}).get("usd", 10.0), "calls": (a or {}).get("calls", 15)}
    L = ledger.Ledger(run.root() / "ledger-plan.jsonl", lim["usd"], lim["calls"])
    per = [{"id": ch["id"], "title": ch["title"], "book": sum(r["chapter"] == ch["id"] and r["kind"] == "教材小节" for r in fz.resources.values()), "video": sum(r["chapter"] == ch["id"] and r["kind"] == "视频" for r in fz.resources.values())} for ch in fz.s["chapters.json"]]
    return {"missing": miss, "manifest": fz.manifest, "chapters": per, "criteria": {**c, "confirmed": inputs.read(p) if (p := inputs.BASE / "criteria-1.confirmed.json").is_file() else None}, "budget": L.state(), "case": fz.s["case.json"]}


def state():
    L = [{"id": x.id, "title": x.x["title"], "simulated": x.simulated, "created_at": x.x["created_at"], "complete": x.status()["complete"], "revealed": bool(review.revealed(x)), "source": "本机"} for x in run.listing()]
    have = {x["id"] for x in L}
    L += [{"id": k, "title": r["title"], "simulated": r["simulated"], "created_at": r["created_at"], "complete": True, "revealed": True, "source": "随仓库提供的摘要"} for k, r in saved().items() if k not in have]
    cur = content.load()["route"]
    return {"experiments": L, "route": {k: cur.get(k) for k in ("route_id", "version", "origin", "origin_label", "source_run")}}


def report(xid):
    if not (run.root() / xid / "experiment.json").is_file() and xid in saved():
        return {**saved()[xid], "summary_only": True}
    x = run.Experiment(xid)
    r = compare.report(x, x.frozen())
    r["routes"] = [route_card(x, e["route"], e["version"]) for e in x.events("route")]
    return r


def route_card(x, rid, v):
    r = inputs.read(adopt.routes() / f"{rid}-v{v}.json")
    o = x.load(r["source_run"].split("/")[1])["output"]
    adopt.apply(o, r["edits"])                      # 与原始输出重新核对一次
    return {k: r[k] for k in ("route_id", "version", "origin_label", "source_run", "published_at", "edits", "start_task")} | {"stages": [{k: s[k] for k in ("title", "source_stage", "anchor_node", "task_ids")} for s in r["stages"]]}


def names():
    """页面显示名称所需的对照表。"""
    fz = frozen()
    G = json.loads(data.load())
    E = {e["id"]: e for e in G["edges"]}
    return {"nodes": {i: {"name": n["name"], "chapter": n["chapter"]} for i, n in fz.nodes.items()}, "resources": {i: {k: r[k] for k in ("title", "kind", "pages", "seconds")} for i, r in fz.resources.items()},
            "edges": {i: {**{k: e[k] for k in ("type", "from", "to", "indirect", "disputed")}, "reason": E[i]["reason"], "page": E[i]["src"][0]["pg"] if E[i]["src"] else None} for i, e in fz.edges.items() if i in E}, "tasks": [{k: t[k] for k in ("task_id", "title", "anchor_node", "open")} for t in content.load()["tasks"]]}


def get(p, q):
    if p == "state":
        return state()
    if p == "ready":
        return ready()
    if p == "names":
        return names()
    if p == "report":
        return report(q.get("x", ""))
    if p == "review":
        x = run.Experiment(q.get("x", ""))
        return review.desk(x, x.frozen(), q.get("role", "teacher"))
    if p == "suggest":
        x = run.Experiment(q.get("x", ""))
        if not review.revealed(x):
            raise adopt.Err("评阅还没有揭示，不能审阅成路线")
        v = x.load(q.get("run", ""))
        if not v or not v["output"]:
            raise adopt.Err("没有这份结果")
        return {"output": v["output"], "mapping": adopt.suggest(v["output"], content.read(content.DIR / "tasks.json")["tasks"])}
    return None


def post(p, b):
    if p == "simulate":
        return {"id": sim.make("run" if b.get("upto") == "run" else "revealed").id}
    if p == "select":
        adopt.select(b.get("route"))
        return state()["route"]
    x = run.Experiment(b.get("x"))
    if p in ("draft", "seal"):
        if not isinstance(b.get("form"), dict) or not isinstance(b.get("pair"), int):
            raise review.Err("评阅内容格式有误")
        review.draft(x, b.get("role"), b["pair"], b["form"]) if p == "draft" else review.seal(x, b.get("role"), b["pair"], b["form"])
        return {"ok": True, "ready": review.ready(x)}
    if p == "reveal":
        review.reveal(x)
        return {"ok": True}
    if p == "effect":
        review.contribute(x, str(b.get("run")), str(b.get("edge")), b.get("effect"), b.get("note"))
        return {"effects": review.effects(x)}
    if p == "remark":
        review.remark(x, str(b.get("run")), b.get("stage"), b.get("text"))
        return {"ok": True}
    if p == "publish":
        r = adopt.publish(x, str(b.get("run")), b.get("mapping") or [], b.get("edits") or [], x.frozen(), b.get("by"))
        return {"route": f"{r['route_id']}@{r['version']}", "start_task": r["start_task"]}
    return None


def handle(method, path, query, body=b""):
    """返回 (状态码, 内容)。"""
    try:
        x = get(path, dict(urllib.parse.parse_qsl(query))) if method == "GET" else post(path, json.loads(body or b"{}"))
        return (200, x) if x is not None else (404, {"error": "没有这个接口"})
    except data.Invalid as e:
        return 409, {"error": "；".join(e.problems[:6]), "problems": e.problems}
    except (ledger.Stop, FileExistsError) as e:
        return 409, {"error": str(e) if isinstance(e, ledger.Stop) else "已经保存过，不能覆盖"}
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration) as e:
        return 400, {"error": f"请求内容有误（{type(e).__name__}）"}
