"""案例、路线、任务与资源：载入、校验、退回上一版。只读。"""
import json
import os
import re
from pathlib import Path

from . import data, sorts

DIR = data.ROOT / "data/guide"
ORIGINS = {"manual", "reviewed", "run-A", "run-B", "test"}
GOOD = {}           # 每个目录最近一次通过检查的路线；运行中文件被改坏时继续用它


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def check_tasks(tasks, resources, tags, nodes):
    bad, R, seen = [], {r["resource_id"] for r in resources}, set()
    node = lambda i, where: i in nodes or bad.append(f"{where}：没有知识点 {i}")
    res = lambda i, where: i in R or bad.append(f"{where}：没有资源 {i}")
    for k, t in enumerate(tasks):
        w = f"tasks[{k}]（{t.get('task_id')}）"
        if t["task_id"] in seen:
            bad.append(f"{w}：任务编号重复")
        seen.add(t["task_id"])
        node(t["anchor_node"], w + ".anchor_node")
        for f in ("related_nodes", "read"):
            for i in t.get(f, []):
                node(i, f"{w}.{f}")
        for f in ("refresh", "book"):
            t.get(f) and node(t[f], f"{w}.{f}")
        for i in ([t["watch"]] if "watch" in t else []) + t.get("more", []):
            res(i, w)
        if t["open"] and t["exercise"]["answer"] not in {o["id"] for o in t["exercise"]["options"]}:
            bad.append(f"{w}.exercise：正确选项不在选项中")
    for k, t in enumerate(tags):
        res(t["resource_id"], f"tags[{k}]")
        for n in t["nodes"]:
            node(n["id"], f"tags[{k}].nodes")
    return bad


def check_route(r, tasks, nodes):
    """返回问题列表，每条都写明位置。"""
    bad, T, seen = [], {t["task_id"] for t in tasks}, set()
    for f in ("route_id", "version", "origin", "origin_label", "goal", "reasons", "stages"):
        if f not in r:
            bad.append(f"缺少字段 {f}")
    if bad:
        return bad
    if r["origin"] not in ORIGINS:
        bad.append(f"origin：没有这种来源 {r['origin']}")
    if not r["stages"]:
        bad.append("stages：没有任何阶段")
    for k, s in enumerate(r["stages"]):
        w = f"stages[{k}]（{s.get('title', '无名称')}）"
        miss = [f for f in ("stage_id", "title", "goal", "task", "done_sign", "node_ids", "anchor_node", "task_ids") if f not in s]
        if miss:
            bad.append(f"{w}：缺少字段 {'、'.join(miss)}")
            continue
        if s["stage_id"] in seen:
            bad.append(f"{w}：阶段编号重复 {s['stage_id']}")
        seen.add(s["stage_id"])
        for j, i in enumerate(s["node_ids"]):
            if i not in nodes:
                bad.append(f"{w}.node_ids[{j}]：没有知识点 {i}")
        if s["anchor_node"] not in s["node_ids"]:
            bad.append(f"{w}.anchor_node：{s['anchor_node']} 不在本段知识点中")
        for j, i in enumerate(s["task_ids"]):
            if i not in T:
                bad.append(f"{w}.task_ids[{j}]：没有任务 {i}")
    if r.get("start_task") and r["start_task"] not in [i for s in r["stages"] for i in s.get("task_ids", [])]:
        bad.append(f"start_task：{r['start_task']} 不在任何阶段中")
    return bad


def reviewed_dir():
    return Path(os.environ.get("KEMAI_PLAN_DIR") or data.ROOT / "var/guide/plan") / "routes"


def chosen(d):
    """研究页中为学生端选定的审阅版路线；没有选定时为 None。"""
    f = reviewed_dir().parent / "selected.json"
    try:
        return read(f) if Path(d) == DIR and f.is_file() else None
    except (OSError, ValueError):
        return None


def choose(d, tasks, nodes):
    """选定的路线有误时，依次退回：运行中上一次可用的、同一路线的更早版本。返回 (路线, 问题)。"""
    cur, mine = read(d / "current.json"), chosen(d)
    want = os.environ.get("KEMAI_ROUTE") or (f"{mine['route']}@{mine['version']}" if mine else f"{cur['route']}@{cur['version']}")
    rid, ver = want.rsplit("@", 1)
    home = reviewed_dir() if mine and not os.environ.get("KEMAI_ROUTE") else d / "routes"

    def get(v):
        f = home / f"{rid}-v{v}.json"
        try:
            r = read(f)
            return r, check_route(r, tasks, nodes) or ([] if (r["route_id"], str(r["version"])) == (rid, str(v)) else ["编号或版本与文件名不一致"])
        except FileNotFoundError:
            return None, ["文件不存在"]
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return None, [f"无法读取（{type(e).__name__}：{e}）"]
    r, bad = get(ver)
    if not bad:
        GOOD[str(d)] = r
        return r, []
    bad = [f"路线 {want}：{b}" for b in bad]
    old = GOOD.get(str(d))
    if old:
        return old, bad
    have = sorted((int(m[1]) for f in home.glob("*.json") if (m := re.fullmatch(re.escape(rid) + r"-v(\d+)", f.stem))), reverse=True)
    for v in have:
        if not ver.isdigit() or v < int(ver):
            r, b = get(v)
            if not b:
                GOOD[str(d)] = r
                return r, bad
    raise data.Invalid(bad + ["没有可用的上一版"])


def kind(r):
    """资源类型由程序从登记信息判断，不靠标签。"""
    return "视频片段" if r.get("parent_id") else "整讲视频"


def published(session=None):
    """已发布的标签与对应资源。标注模块依赖本模块，所以用到时再载入。"""
    from .tag import review
    return review.student(session)


def scene(key):
    """学生端正在用的场次：与当前路线相同的最近一场。没有时为 None。"""
    from . import log
    return next((s for s in log.sessions() if s["route"] == key), None)


def route_key():
    r = choose(DIR, read(DIR / "tasks.json")["tasks"], {n["id"] for n in json.loads(data.load())["nodes"]})[0]
    return f"{r['route_id']}@{r['version']}"


def load(d=DIR, session=None):
    """session 为空时取正式版本；为 "now" 时取学生端正在用的场次；否则取指定场次的标签。"""
    d = Path(d)
    nodes = {n["id"] for n in json.loads(data.load())["nodes"]}
    tasks, res, tags = read(d / "tasks.json")["tasks"], read(d / "resources.json")["resources"], read(d / "tags.json")
    bad = check_tasks(tasks, res, tags["tags"], nodes)
    if bad:
        raise data.Invalid(bad)
    route, notes = choose(d, tasks, nodes)
    for t in tasks:
        if t.get("numbers"):
            t["counts"] = sorts.compare(t["numbers"])
    res = [{**r, "kind": kind(r)} for r in res]
    live, T = [], {t["resource_id"]: t for t in tags["tags"]}
    if d == DIR:
        if session == "now":
            session = (scene(f"{route['route_id']}@{route['version']}") or {}).get("session_id")
        T, live, bad = published(session)
        notes = notes + bad
    have = {r["resource_id"] for r in res}
    return {"case": read(d / "case.json"), "route": route, "notes": notes, "tasks": tasks,
            "resources": res + [r for r in live if r["resource_id"] not in have], "tags": T, "tag_baseline": tags["baseline"]}
