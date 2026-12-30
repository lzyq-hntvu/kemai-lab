"""审阅映射：把一份原始输出变成学生端能用的路线。原始输出不变，每处修改单独记录。

路线 = 原始输出 + 逐条修改 + 审阅时补齐的定位知识点和对应任务。三者都存着，随时可以重算核对。
"""
import re
import time

from .. import content, data
from . import inputs, review
from .run import once, root

FIELDS = {"title": "阶段名称", "reason": "安排理由", "task": "代表任务", "done_sign": "完成标志", "node_ids": "知识点", "resource_ids": "资源"}


class Err(review.Err):
    pass


def apply(out, edits):
    """按次序施加修改，逐条核对原值。返回 [(原来第几段, 阶段)]。"""
    S = [(k, {**s}) for k, s in enumerate(out["stages"], 1)]
    for n, e in enumerate(edits, 1):
        at = next((i for i, (k, _) in enumerate(S) if k == e.get("stage")), None)
        if at is None:
            raise Err(f"第 {n} 条修改：没有第 {e.get('stage')} 段，或它已被删除")
        if not str(e.get("reason") or "").strip() or not str(e.get("by") or "").strip():
            raise Err(f"第 {n} 条修改：需要写明理由和修改人")
        k, s = S[at]
        if e["kind"] == "修改":
            if e.get("field") not in FIELDS:
                raise Err(f"第 {n} 条修改：不能改这个字段")
            if s[e["field"]] != e.get("old"):
                raise Err(f"第 {n} 条修改：原值与记录不符")
            if type(e.get("new")) is not type(e["old"]) or not e["new"] or e["new"] == e["old"]:
                raise Err(f"第 {n} 条修改：新值为空或没有变化")
            s[e["field"]] = e["new"]
        elif e["kind"] == "删除":
            S.pop(at)
        elif e["kind"] == "移动":
            to = e.get("new")
            if not isinstance(to, int) or not 1 <= to <= len(S) or e.get("old") != at + 1 or to == at + 1:
                raise Err(f"第 {n} 条修改：移动的位置有误")
            S.insert(to - 1, S.pop(at))
        else:
            raise Err(f"第 {n} 条修改：没有这种修改")
    if not S:
        raise Err("所有阶段都被删除了")
    return S


def suggest(out, tasks):
    """建议的映射：任务的定位知识点在该段中，才算匹配；几段都有时给最靠前的一段。只作建议，由审阅人决定。"""
    L, used, at = [], set(), set()
    for k, s in enumerate(out["stages"], 1):
        hit = [t for t in tasks if t["anchor_node"] in s["node_ids"] and t["task_id"] not in used]
        used |= {t["task_id"] for t in hit}
        spot = hit[0]["anchor_node"] if hit else next((i for i in s["node_ids"] if i not in at), s["node_ids"][0])
        at.add(spot)
        L.append({"stage": k, "anchor_node": spot, "task_ids": [t["task_id"] for t in hit]})
    return L


def build(x, run, mapping, edits, version, fz, case, tasks):
    v = x.load(run)
    if not v or not v["output"]:
        raise Err("这份结果没有通过校验，不能审阅成路线")
    S, M, T = apply(v["output"], edits), {m["stage"]: m for m in mapping}, {t["task_id"]: t for t in tasks}
    stages, used, at = [], set(), set()
    for k, s in S:
        m = M.get(k) or {}
        ids = [i for i in m.get("task_ids") or []]
        if m.get("anchor_node") not in s["node_ids"]:
            raise Err(f"原第 {k} 段：还没有从本段知识点中选定位置")
        if m["anchor_node"] in at and set(s["node_ids"]) - at:
            raise Err(f"原第 {k} 段：这个位置已用于前面的阶段，编号会重叠，请另选一个知识点")
        at.add(m["anchor_node"])
        for i in ids:
            if i not in T or i in used:
                raise Err(f"原第 {k} 段：任务 {i} 不存在或已用于别的阶段")
            used.add(i)
        if bad := [i for i in s["node_ids"] if i not in fz.nodes] + [i for i in s["resource_ids"] if i not in fz.resources]:
            raise Err(f"原第 {k} 段：没有编号 {bad[0]}")
        stages.append({"stage_id": f"s{k}", "source_stage": k, "title": s["title"], "kind": f"{len(s['node_ids'])} 个知识点", "tag": s["title"] if len(s["title"]) <= 8 else s["title"][:7] + "…", "goal": s["reason"], "task": s["task"], "done_sign": s["done_sign"], "node_ids": s["node_ids"], "anchor_node": m["anchor_node"],
                       "task_ids": ids, "resource_ids": s["resource_ids"], "resources": [{f: fz.resources[i][f] for f in ("id", "title", "kind", "pages", "seconds")} for i in s["resource_ids"]], "optional": False, "open": any(T[i]["open"] for i in ids)})
    first = next((s for s in stages if s["source_stage"] == v["output"]["start_stage"]), stages[0])
    start = next((i for i in first["task_ids"] if T[i]["open"]), None)
    c, sim = v["meta"]["condition"], x.simulated
    label = f"系统规划（方案 {c}）的审阅版" if edits else f"系统规划（方案 {c}），内容未改"
    return {"route_id": f"plan-{x.id}-{run.lower()}", "version": version, "origin": "test" if sim else "reviewed", "origin_label": ("模拟数据 · " if sim else "") + label, "simulated": sim,
            "source_run": f"{x.id}/{run}", "source_sha256": inputs.sha((x.dir / "runs" / run / "output.json").read_bytes()), "run_at": v["meta"]["finished_at"], "published_at": time.strftime("%Y-%m-%d"), "case_id": case["case_id"], "checked": False,
            "goal": "想把数据结构捡起来，也想知道什么时候选哪一种排序", "start_task": start, "start_stage": first["stage_id"], "reasons": [{"say": case["quote"], "from": "H 的自述", "so": first["goal"]}],
            "stages": stages, "edits": edits, "mapping": [M[k] for k, _ in S], "gaps": v["output"]["gaps"]}


def routes():
    return root() / "routes"


def versions(rid):
    return sorted(int(m[1]) for f in routes().glob(f"{rid}-v*.json") if (m := re.fullmatch(re.escape(rid) + r"-v(\d+)", f.stem)))


def publish(x, run, mapping, edits, fz, by):
    """生成新的审阅版本。旧版本保留。"""
    if not review.revealed(x):
        raise Err("评阅还没有揭示，不能审阅成路线")
    if not str(by or "").strip():
        raise Err("请写明审阅人")
    now = time.time()
    edits = [{**{f: e.get(f) for f in ("kind", "stage", "field", "old", "new", "reason")}, "by": e.get("by") or by, "at": e.get("at") or now} for e in edits]
    d = content.DIR
    tasks, case, rid = content.read(d / "tasks.json")["tasks"], content.read(d / "case.json"), f"plan-{x.id}-{run.lower()}"
    r = {**build(x, run, mapping, edits, (versions(rid) or [0])[-1] + 1, fz, case, tasks), "reviewed_by": by}
    if bad := content.check_route(r, tasks, set(fz.nodes)):
        raise data.Invalid(bad)
    once(routes() / f"{rid}-v{r['version']}.json", r)
    x.event("route", route=rid, version=r["version"], run=run)
    return r


def select(want):
    """设定学生端显示哪条路线。空值表示换回示范路线。"""
    f = root() / "selected.json"
    if not want:
        f.unlink(missing_ok=True)
        return None
    m = re.fullmatch(r"([a-z0-9-]+)@(\d+)", str(want))
    if not m or not (routes() / f"{m[1]}-v{m[2]}.json").is_file():
        raise Err("没有这条路线")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(inputs.dump({"route": m[1], "version": int(m[2])}), encoding="utf-8")
    return want
