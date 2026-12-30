"""隐名评阅：发给评阅人的内容、草稿、封存、统一揭示、汇总。

评阅接口的返回中不含方案名、运行编号、关系编号、模型和用量；X、Y 的对应关系只在服务端。
"""
import os
import time

from .. import data
from . import inputs
from .run import once

ROLES = {"teacher": "教师", "owner": "课题负责人（看过原型）", "aux": "辅助意见"}
SIDE = {"X 较好": "X", "Y 较好": "Y", "相当": "=", "证据不足": "?"}
COVER = ("有", "用到时补看", "漏了", "不适用")


class Err(data.Invalid):
    def __init__(self, t):
        super().__init__([t])


def criteria(base=None):
    return inputs.read((inputs.BASE if base is None else base) / "criteria-1.json")


def blind(x):
    return {p["pair"]: p for p in inputs.read(x.dir / "blind.json")["pairs"]}


def sealed(x, role=None):
    """已封存的评阅。逐份核对校验值。"""
    out = []
    for e in x.events("sealed"):
        f = x.dir / "review" / f"{e['role']}-{e['pair']}.json"
        if not f.is_file() or inputs.sha(f.read_bytes()) != e["sha256"]:
            raise Err(f"{ROLES[e['role']]}对第 {e['pair']} 对的评阅与封存时不符，拒绝使用")
        if role in (None, e["role"]):
            out.append(inputs.read(f))
    return out


def revealed(x):
    return next(iter(x.events("revealed")), None)


def cards(x, fz):
    """评阅人看到的内容：每对两份，去掉一切能指向方案的字段。"""
    from .compare import basics
    B, out, crit = blind(x), [], x.criteria()
    for k in [p["pair"] for p in x.x["pairs"]]:
        if k not in x.valid():
            out.append({"pair": k, "complete": False})
            continue
        side = {}
        for s in "XY":
            o = x.load(B[k][s])["output"]
            side[s] = {"start_stage": o["start_stage"], "gaps": o["gaps"], "found": basics(o, crit), "stages": [{**{f: t[f] for f in ("title", "reason", "task", "done_sign")},
                "nodes": [{"id": i, "name": fz.nodes[i]["name"], "chapter": fz.nodes[i]["chapter"]} for i in t["node_ids"]],
                "resources": [{f: fz.resources[i][f] for f in ("id", "title", "kind", "pages", "seconds")} for i in t["resource_ids"]],
                "claims": [b["claim"] for b in t["order_basis"]]} for t in o["stages"]]}
        out.append({"pair": k, "complete": True, **side})
    return out


def desk(x, fz, role):
    if role not in ROLES:
        raise Err("没有这种评阅角色")
    if not x.status()["complete"]:
        raise Err("三对还没有全部运行完，暂不能评阅")
    f = x.dir / "review" / f"draft-{role}.json"
    S = {r["pair"]: r for r in sealed(x, role)}
    return {"id": x.id, "title": x.x["title"], "simulated": x.simulated, "role": role, "roles": ROLES, "criteria": x.criteria(), "pairs": cards(x, fz), "drafts": inputs.read(f) if f.is_file() else {}, "sealed": S,
            "need": x.valid(), "revealed": bool(revealed(x)), "ready": ready(x)}


def ready(x):
    """教师封存全部有效的对之后，才能揭示。"""
    done = {r["pair"] for r in sealed(x, "teacher")}
    return x.status()["complete"] and bool(x.valid()) and set(x.valid()) <= done


def draft(x, role, pair, form):
    if role not in ROLES:
        raise Err("没有这种评阅角色")
    if any(r["pair"] == pair for r in sealed(x, role)):
        raise Err("这一对已经封存，不能再改")
    if pair not in x.valid():
        raise Err("这一对没有完整结果，记为证据不足，不需要评阅")
    f = x.dir / "review" / f"draft-{role}.json"
    f.parent.mkdir(exist_ok=True)
    D = inputs.read(f) if f.is_file() else {}
    D[str(pair)] = form
    tmp = f.with_suffix(".tmp")
    tmp.write_text(inputs.dump(D), encoding="utf-8")
    os.replace(tmp, f)


def missing(form, crit):
    """封存前必须填好的内容。"""
    out = []
    for d in crit["dimensions"]:
        a = (form.get("dims") or {}).get(d["id"]) or {}
        if a.get("judge") not in SIDE:
            out.append(f"“{d['title']}”还没有判断")
        elif not (a.get("X") or "").strip() or not (a.get("Y") or "").strip():
            out.append(f"“{d['title']}”还缺证据位置")
    B = form.get("basics") or {}
    out += [f"共同基础 {c['id']} 还没有核对" for c in crit["common"] if any((B.get(c["id"]) or {}).get(s) not in COVER for s in "XY")]
    if form.get("guess") not in ("X 用了图谱", "Y 用了图谱", "看不出"):
        out.append("还没有写猜测的方案")
    return out


def seal(x, role, pair, form):
    crit = x.criteria()
    if revealed(x) and role != "aux":
        raise Err("已经揭示，不能再补评")
    draft(x, role, pair, form)
    if m := missing(form, crit):
        raise Err("；".join(m))
    f = x.dir / "review" / f"{role}-{pair}.json"
    keep = {k: form.get(k) for k in ("dims", "basics", "tasks", "guess", "note")}
    once(f, {"pair": pair, "role": role, "after_reveal": bool(revealed(x)), "sealed_at": time.time(), "criteria_sha256": x.x["criteria"]["sha256"], **keep})
    x.event("sealed", role=role, pair=pair, sha256=inputs.sha(f.read_bytes()))


def reveal(x):
    if revealed(x):
        return
    if not ready(x):
        left = sorted(set(x.valid()) - {r["pair"] for r in sealed(x, "teacher")})
        raise Err(f"教师还没有封存第 {'、'.join(map(str, left))} 对，不能揭示" if left else "没有可以揭示的结果")
    x.event("revealed", blind=[blind(x)[k] for k in sorted(blind(x))])


def verdict(marks, total):
    """marks 是各有效对的方向：A、B、=、?。规则见评价标准。"""
    if total < 2:
        return "证据不足"
    a, b = marks.count("A"), marks.count("B")
    if a >= 2 and not b:
        return "倾向于 A"
    if b >= 2 and not a:
        return "倾向于 B"
    if marks.count("?") * 2 > total:
        return "证据不足"
    return "两对以上相当" if marks.count("=") >= 2 and not (a and b) else "没有一致的方向"


def summary(x):
    """揭示后把 X、Y 转回 A、B。只用教师的评阅下结论，其他角色并列展示。"""
    crit = x.criteria()
    if not revealed(x):
        raise Err("还没有揭示")
    B, V = blind(x), x.valid()
    turn = lambda k, s: B[k][s][0] if s in "XY" else s
    out = {"valid_pairs": V, "roles": {}}
    for role in ROLES:
        R = {r["pair"]: r for r in sealed(x, role)}
        if not R:
            continue
        dims = []
        for d in crit["dimensions"]:
            P = {k: {"judge": turn(k, SIDE[r["dims"][d["id"]]["judge"]]), **{B[k][s][0]: r["dims"][d["id"]][s] for s in "XY"}} for k, r in R.items()}
            dims.append({"id": d["id"], "title": d["title"], "question": d["question"], "pairs": P, "verdict": verdict([p["judge"] for p in P.values()], len(V))})
        flip = lambda g, k: {B[k][s][0]: v for s, v in g.items() if s in "XY"}
        guess = {k: None if r["guess"] == "看不出" else turn(k, r["guess"][0]) == "B" for k, r in R.items()}
        out["roles"][role] = {"label": ROLES[role], "after_reveal": any(r["after_reveal"] for r in R.values()), "dims": dims, "basics": {k: {i: flip(g, k) for i, g in r["basics"].items()} for k, r in R.items()},
                              "tasks": {k: {i: flip(g, k) for i, g in (r.get("tasks") or {}).items()} for k, r in R.items()}, "notes": {k: r["note"] for k, r in R.items() if r.get("note")}, "guess": guess, "guessed_right": sum(v is True for v in guess.values())}
    return out


# ---------------------------------------------------------------- 揭示后：图谱关系的贡献
EFFECT = ("有帮助", "造成绕行", "关系有误", "说不准")


def contribute(x, run, edge, effect, note):
    if not revealed(x):
        raise Err("揭示之后才能填写")
    if effect not in EFFECT:
        raise Err("请选择一种影响")
    o = x.load(run)
    if run[:1] != "B" or not o or edge not in {i for s in o["output"]["stages"] for b in s["order_basis"] for i in b["edge_ids"]}:
        raise Err("这份结果没有引用这条关系")
    x.event("effect", run=run, edge=edge, effect=effect, note=str(note or "")[:300])


def remark(x, run, stage, text):
    """教师在原文旁边的标注。原文不改。"""
    if not revealed(x):
        raise Err("揭示之后才能标注")
    o, text = x.load(run), str(text or "").strip()[:300]
    if not o or not o["output"] or not isinstance(stage, int) or not 1 <= stage <= len(o["output"]["stages"]) or not text:
        raise Err("标注的位置或内容有误")
    x.event("remark", run=run, stage=stage, text=text)


def effects(x):
    return {f"{e['run']}/{e['edge']}": {"effect": e["effect"], "note": e["note"], "at": e["at"]} for e in x.events("effect")}
