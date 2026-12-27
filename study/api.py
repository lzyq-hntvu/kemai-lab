"""学习台接口。注册到 v1.0 的同一个本地服务，名称以 s_ 开头；v1.0 的代码与接口不作改动。"""
import json
import re
import time
from collections import Counter, deque
from functools import lru_cache

from kemai import server as V1
from kemai.config import WEB

from . import btree as B
from . import find as F
from . import log

Q8 = json.loads((F.DB.parent / "q8.json").read_text(encoding="utf-8"))
N, M, QID = Q8["n"], Q8["m"], Q8["id"]
KC = {k["id"]: k for k in Q8["kcs"]}
CORE = [k for k in KC if k != "gen"]
CLIP = {c["id"]: c for c in Q8["clips"]}
ALL = [B.show(s) for s in B.shapes(N, M)]
OPEN = {}                                   # 已出、未交的变式题
NUDGE = {"order": "一个 4 阶结点最多有几个孩子？对应最多几个关键字？", "lower": "根最少可以放几个？其他结点呢？把 ⌈4/2⌉ 分别换算成孩子数和关键字数。", "level": "最底层的结点都在同一层吗？有没有哪棵的某个分支先停了？",
         "same": "根放 2 个时，三个孩子分别放 1、1、3 和 3、1、1，算一棵还是两棵？", "height": "7 个关键字最少长几层，最多能长几层？你是怎么排除其他层数的？", "enum": "根可以放 1、2、3 个。每一种情况，剩下的关键字有几种拆法？", "gen": "题目问的是符合定义的树，还是依次插入能得到的树？"}
MISC = "这个数字对不上任何一条常见误解，更像是漏数或重复。可以在搭树台上一棵一棵搭出来核对。"


def api(f):
    V1.API["s_" + f.__name__] = f
    return f


def link(bv, p=1, t=0):
    return f"https://www.bilibili.com/video/{bv}?p={p}&t={int(t)}"


def mmss(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


# ---------------------------------------------------------------- 观看记录
@lru_cache(1)
def watched():
    """外部播放记录：{(bv,p): 退出秒数}。只代表播放器停在哪里，不代表学会。"""
    W, seen = {}, {}
    for r in F.q("SELECT * FROM watch"):
        k = (r["bv"], r["p"])
        if r["sec"] is not None:
            W[k] = max(W.get(k, 0), r["sec"])
        else:
            seen[k] = r["at"]
    return W, seen


def seen_state(bv, p, a, b, E):
    mine = [e for e in E if e["kind"] == "clip_back" and e["data"].get("bv") == bv and e["data"].get("p") == p and abs(e["data"].get("t", 0) - a) < 5]
    if mine:
        r = mine[-1]["data"].get("result")
        return ("done" if r == "yes" else "part"), {"yes": "你看过，记为解决了", "part": "你看过，记为懂了一部分", "no": "你看过，记为没帮助"}.get(r, "你看过")
    W, S = watched()
    s = W.get((bv, p))
    if s is not None and s >= b - 5:
        return "past", f"播放记录停在 {mmss(s)}，已越过这一段"
    if s is not None:
        return ("next" if a - 90 <= s else "none"), f"播放记录停在 {mmss(s)}" + ("，从这里接着看就是" if a - 90 <= s else "")
    if (bv, p) in S:
        return "none", "浏览器打开过，没有进度"
    return "none", ""


# ---------------------------------------------------------------- 片段推荐
@lru_cache(1)
def pref():
    return {r["teacher"]: r for r in F.q("SELECT * FROM tpref")}


ALIAS = {"老网恋教父了（搬运）": "邓俊辉", "站长数据结构": "站长数据结构", "白话拆解数据结构": "白话拆解", "王道计算机教育": "王道考点"}
GOAL = {"solve": "先把这道题解开", "why": "想知道规则为什么这样定", "system": "把 B 树系统过一遍", "check": "做完了，对照别人怎么讲"}


def feedback(E):
    """每位教师的反馈：你标记“解决了”减去“没帮助”的次数。"""
    c = Counter()
    for e in E:
        if e["kind"] == "clip_back":
            c[e["data"].get("teacher")] += {"yes": 1, "no": -1}.get(e["data"].get("result"), 0)
    return c


def rank(E, goal, target, w, spoil):
    fb, R = feedback(E), []
    for c in Q8["clips"]:
        if c["spoil"] == 2 and not spoil or c["spoil"] == 2 and goal != "check" and not target:
            continue
        hit, half = [k for k in c["kc"] if k in target], [k for k in c["kc2"] if k in target]
        if not hit and not half:
            continue
        st, stx = seen_state(c["bv"], c["p"], c["a"], c["b"], E)
        p = pref().get(ALIAS.get(c["raw"], c["raw"]))
        fit = 2 * p["score"] / 35 if p else 1
        parts = {"讲到你要的点": round(3 * bool(hit) + 1.2 * min(2, len(hit)) - 1.2 * bool(hit) + .8 * bool(half) - .5 * (len(c["kc"]) - len(hit)), 2),
                 "符合这次的目的": 2 if goal in c["goals"] else 0,
                 "你的教师偏好": round((fit + max(-1, min(1, .5 * fb[c["teacher"]]))) * w["pref"], 2),
                 "还没看过": round({"next": 1, "none": .5, "part": 0, "past": -1, "done": -2.5}[st] * w["fresh"], 2),
                 "短": round(-min(2, (c["b"] - c["a"]) / 200) * w["short"], 2)}
        if c["spoil"] == 1 and not spoil:
            parts["会提示解法"] = -4
        R.append({**{k: v for k, v in c.items() if k != "raw"}, "url": link(c["bv"], c["p"], c["a"]), "score": round(sum(parts.values()), 2), "parts": parts, "seen": st, "seen_text": stx,
                  "pref_note": p["note"] if p else "没有你的偏好数据，按中间值算"})
    # 逐个挑选：主讲点都已被前面的片段覆盖时降分，减少反复听同一点
    out, cover = [], set()
    while R:
        for r in R:
            r["_s"] = r["score"] - (1.5 if set(r["kc"]) & set(target) <= cover else 0)
        b = max(R, key=lambda r: r["_s"])
        R.remove(b)
        if b["_s"] < b["score"]:
            b["parts"]["前面已有人讲过这一点"] = -1.5
        b["score"] = round(b.pop("_s"), 2)
        cover |= set(b["kc"]) & set(target)
        out.append(b)
    return out


@api
def clips(goal="solve", kcs=None, pref=1, fresh=1, short=1, spoil=False):
    E = log.events()
    tgt = [k for k in kcs or [] if k in KC] or CORE
    f = lambda x: max(0, min(3, float(x)))
    return {"rows": rank(E, goal if goal in GOAL else "solve", tgt, {"pref": f(pref), "fresh": f(fresh), "short": f(short)}, bool(spoil)), "goals": GOAL}


# ---------------------------------------------------------------- 题目页
def external_seen():
    out = []
    for c in Q8["clips"]:
        st, tx = seen_state(c["bv"], c["p"], c["a"], c["b"], [])
        if st == "past":
            out += [(k, f"播放过{c['teacher']} P{c['p']}（{tx}）") for k in c["kc"]]
    return out


def ev8(E):
    return log.evidence([e for e in E if e["task"] == QID], KC, external_seen())


def hinted(E):
    """当天看过提示、含提示的片段，或事先知道答案。"""
    t0 = time.time() - log.DAY * .75
    for e in reversed(E):
        if e["task"] == QID and e["at"] > t0 and (e["kind"] == "hint" or e["kind"] == "clip_open" and e["data"].get("spoil")):
            return e["data"].get("label") or "看过含提示的片段"
    return None


def saw(what, label):
    """记录看过答案或提示；12 小时内同一条不重复记。"""
    if not any(e["kind"] == "hint" and e["data"].get("label") == label and time.time() - e["at"] < 43200 for e in log.events(QID)):
        log.add("hint", {"what": what, "label": label}, QID)


def found(E):
    L = []
    for e in E:
        if e["kind"] == "build" and e["task"] == QID:
            if e["data"].get("reset"):
                L = []
            elif e["data"]["shape"] not in L:
                L.append(e["data"]["shape"])
    return L


def unshow(t):
    rows = [[int(x) for x in r.split(",")] for r in t.split("｜")]
    cur = [(k, ()) for k in rows[-1]]
    for r in reversed(rows[:-1]):
        it = iter(cur)
        cur = [(k, tuple(next(it) for _ in range(k + 1))) for k in r]
    return cur[0]


@api
def task(id=QID):
    x = F.q("SELECT * FROM exam WHERE id=?", id)
    if not x:
        raise ValueError("题库中没有这道题")
    x, E = x[0], log.events()
    mine = [e for e in E if e["task"] == id]
    ans = [e for e in mine if e["kind"] == "answer"]
    out = {"exam": {k: v for k, v in x.items() if k != "answer"}, "has_answer": bool(x["answer"]), "goal": next((e["data"]["goal"] for e in reversed(mine) if e["kind"] == "goal"), None),
           "answers": [{"at": e["at"], **e["data"]} for e in ans][-12:], "notes": notes(mine), "due": log.due(E).get(id), "seen_answer": any(e["kind"] == "hint" and e["data"].get("what") in ("answer", "known") for e in mine) or any(e["data"].get("correct") and e["data"].get("item") in ("choice", "build") for e in ans), "log": brief(mine)[-60:]}
    if id != QID:
        return {**out, **generic(x, E)}
    fd = found(E)
    return {**out, "deep": True, "n": N, "m": M, "options": Q8["options"], "kcs": [{**k, "ev": ev8(E)[k["id"]], "nudge": NUDGE[k["id"]]} for k in Q8["kcs"]], "found": fd, "complete": len(fd) == len(ALL), "hinted": hinted(E),
            "voices": [{**v, "url": link(v["bv"], v["p"], max(0, v["s"] - F.LEAD)), "at": mmss(v["s"])} for v in Q8["voices"]], "real": [{"id": r[0], "stem": r[2], "done": any(e["data"].get("item") == r[0] and e["data"].get("correct") for e in ans)} for r in Q8["real"]]}


def generic(x, E):
    """没有人工精读的真题：全部材料由检索自动给出，界面标明未核对。"""
    kp = [p.split("::")[-1].strip() for p in re.split(r"[;；|]", (x["kp"] or "") + ";" + (x["kp2"] or "")) if p.strip() not in ("", "—")]
    ts = list(dict.fromkeys(t for t in [t for k in kp for t in F.terms(k)] + F.terms(re.sub("叙述|的?特性|判断|处理|计算|结果|正确|错误|序列", " ", x["stem"])) if t != "查找" or "查找" in x["kp"].split("::")[-1]))[:6]
    r = F.search("", 8, ts)
    kid = "kp:" + (kp[0] if kp else x["secname"])
    rel = F.q("SELECT id,year,stem FROM exam WHERE kp=? AND id<>? ORDER BY year DESC LIMIT 8", x["kp"], x["id"])
    return {"deep": False, "kp": kp, "kcs": [{"id": kid, "name": kp[0] if kp else x["secname"], "ev": log.evidence([e for e in E], [kid])[kid]}], "rows": rows_out(r["rows"], E), "terms": ts, "book": F.book("", 4, ts), "similar": rel, "asks": asks("", ts)}


def rows_out(R, E):
    for r in R:
        r["url"] = link(r["bv"], r["p"], r["at"])
        r["at_text"] = mmss(r["at"])
        r["seen"], r["seen_text"] = seen_state(r["bv"], r["p"], r["at"], r["at"] + 60, E)
        r["spoil"] = next((c["spoil"] for c in Q8["clips"] if c["spoil"] and c["bv"] == r["bv"] and c["p"] == r["p"] and c["a"] - 30 <= r["at"] < c["b"]), 0)
        for d in r["dm"]:
            d["at"] = mmss(d["s"])
    return R


def asks(text, ts):
    return [{**a, "url": link(a["bv"], a["p"], max(0, a["s"] - F.LEAD)), "at": mmss(a["s"])} for a in F.questions_like(text, 6, ts)]


def notes(E):
    done = {e["data"].get("ref"): e for e in E if e["kind"] == "resolve"}
    ver = {e["data"].get("ref"): e["data"] for e in E if e["kind"] == "verify"}
    return [{"id": e["id"], "at": e["at"], "task": e["task"], "kind": e["kind"], **e["data"], "done": done[e["id"]]["data"].get("how", "已解决") if e["id"] in done else None, "verify": ver.get(e["id"])} for e in E if e["kind"] in ("note", "question", "ai")]


NAME = {"task": "打开题目", "goal": "选择目的", "answer": "作答", "build": "搭出一棵", "hint": "看提示", "clip_open": "去看视频", "clip_back": "看完回来", "read": "读教材", "note": "笔记", "question": "疑问", "resolve": "疑问解决", "self": "自评", "ai": "AI 讨论结论", "verify": "核实", "ext": "补充图谱", "handoff": "交给 AI"}


def brief(E):
    out = []
    for e in E:
        d = e["data"]
        t = {"answer": lambda: f"{d.get('label', '')}：{'对' if d.get('correct') else '错'}", "build": lambda: "重新开始" if d.get("reset") else d["shape"], "goal": lambda: GOAL.get(d.get("goal"), ""), "clip_back": lambda: f"{d.get('label', '')}：{ {'yes': '解决了', 'part': '懂了一部分', 'no': '没帮助'}.get(d.get('result'), '')}"
             }.get(e["kind"], lambda: d.get("label") or d.get("text") or d.get("name") or d.get("how") or "")()
        out.append({"id": e["id"], "at": e["at"], "task": e["task"], "kind": e["kind"], "name": NAME[e["kind"]], "text": t[:160]})
    return out


# ---------------------------------------------------------------- 记录
@api
def event(kind, data=None, task=None):
    if kind in ("answer", "build"):
        raise ValueError("作答与搭树由系统判定，不能直接写入")
    d = data or {}
    if kind in ("note", "question", "ai") and not str(d.get("text", "")).strip():
        raise ValueError("请先写点内容")
    return {"id": log.add(kind, d, task)}


@api
def answer(choice, conf="unsure", task=QID):
    E = log.events()
    if task != QID:
        x = F.q("SELECT * FROM exam WHERE id=?", task)[0]
        ok = str(choice).strip().upper() == x["answer"].strip().upper()
        kid = generic(x, E)["kcs"][0]["id"]
        log.add("answer", {"item": "choice", "form": "choice", "value": choice, "correct": ok, "conf": conf, "kcs": [kid], "label": f"{task} 选 {choice}"}, task)
        return {"ok": ok, "nudge": []}
    v = Q8["options"].get(choice)
    if v is None:
        raise ValueError("请选择 A、B、C 或 D")
    d, h = B.diagnose(N, M, v), hinted(E)
    ks = list(dict.fromkeys(w["kc"] for w in d["why"] if w["id"] not in ("flat", "must_full") or v == 5))
    log.add("answer", {"item": "choice", "form": "choice", "value": v, "correct": d["ok"], "conf": conf, "kcs": CORE, "wrong_kcs": ks or ["enum"], "hinted": h, "label": f"第 8 题选 {choice}（{v}）"}, QID)
    return {"ok": d["ok"], "nudge": [{"kc": k, "text": NUDGE[k]} for k in ks] or ([] if d["ok"] else [{"kc": "enum", "text": MISC}]), "value": v}


@api
def why(value):
    """说明与该答案数字吻合的误解（算作提示）。"""
    d = B.diagnose(N, M, int(value))
    log.add("hint", {"what": "why", "label": f"看了答 {value} 的可能原因"}, QID)
    return {"why": [{"kc": w["kc"], "text": w["text"]} for w in d["why"]] or [{"kc": "enum", "text": MISC}]}


# ---------------------------------------------------------------- 搭树台
def tree_out(s):
    t = B.label(s)[0]
    f = lambda x: {"k": list(x[0]), "c": [f(y) for y in x[1]]}
    return {"shape": B.show(s), "tree": f(t)}


@api
def build(tree):
    E = log.events()
    s = B.parse(tree)
    bad, fd = B.check(s, N, M), found(E)
    if bad:
        return {"bad": bad, "found": fd}
    t = B.show(s)
    if t in fd:
        return {"bad": [], "dup": True, "shape": t, "found": fd}
    log.add("build", {"shape": t}, QID)
    return {"bad": [], "new": True, "shape": t, "found": fd + [t], "height": B.height(s)}


@api
def build_done():
    """学习者说“找全了”。没找全时只说还差，不说差几棵。"""
    E = log.events()
    fd = found(E)
    ok = len(fd) == len(ALL)
    h = hinted(E)
    again = any(e["task"] == QID and e["data"].get("item") == "build" and e["data"].get("correct") and e["at"] > max([x["at"] for x in E if x["kind"] == "build"], default=0) for e in E if e["kind"] == "answer")
    if not (ok and again):
        log.add("answer", {"item": "build", "form": "build", "value": len(fd), "correct": ok, "conf": "sure", "kcs": CORE, "wrong_kcs": ["enum"] + (["height"] if fd and all(t.count("｜") == 1 for t in fd) else []), "hinted": h, "label": "亲手搭出全部形态" if ok else f"认为 {len(fd)} 棵就是全部"}, QID)
    return {"ok": ok, "n": len(fd), "hinted": h}


@api
def build_hint(step=1):
    fd = found(log.events())
    miss = [t for t in ALL if t not in fd]
    if not miss:
        return {"text": "已经全了。"}
    grp = lambda t: (t.count("｜") + 1, t.split("｜")[0])
    if int(step) <= 1:
        text = NUDGE["height"] if not any(t.count("｜") == 2 for t in fd) and any(t.count("｜") == 2 for t in miss) else NUDGE["enum"]
    elif int(step) == 2:
        c, have = Counter(map(grp, ALL)), Counter(map(grp, fd))
        g = next(k for k in c if have[k] < c[k])
        text = f"去看看“{g[0]} 层、根放 {g[1]} 个”这一类，你找到了 {have[g]} 棵，还没找全。"
    else:
        text = f"其中一棵是 {miss[0]}（从上到下逐层写关键字个数）。"
    log.add("hint", {"what": f"build{step}", "label": "搭树提示"}, QID)
    return {"text": text}


@api
def build_reset():
    log.add("build", {"reset": True}, QID)
    return {"found": []}


# ---------------------------------------------------------------- 求解器与规则实验
@api
def solve(n=7, m=4):
    n, m = int(n), int(m)
    if not (1 <= n <= 12 and 3 <= m <= 8):
        raise ValueError("关键字个数取 1～12，阶取 3～8")
    S = B.shapes(n, m)
    ins = B.by_insertion(n, m) | B.by_insertion(n, m, False)
    if (n, m) == (N, M):
        saw("answer", "用枚举器看了第 8 题全部形态")
    return {"n": n, "m": m, "count": len(S), "trees": [{**tree_out(s), "ins": s in ins} for s in S[:60]], "tweaks": B.tweaks(n, m), "heights": B.heights(n, m), "insert_one": len(B.by_insertion(n, m))}


@api
def need():
    """第 8 题需要什么：逐条改动规则，看答案变不变。"""
    saw("answer", "看了规则改动对照（含答案）")
    T = B.tweaks(N, M)
    return {"right": len(ALL), "tweaks": T, "same": [
        {"name": "B-树的插入、结点分裂", "text": "分裂时上移偏左还是偏右，只会改变某个插入次序得到哪棵树，不改变符合定义的树的总数。"},
        {"name": "B-树的删除", "text": "同上。不过它能说明 9 种都可以真实出现。"},
        {"name": "B-树的查找、磁盘存取", "text": "解释为什么要发明 B 树，与数树无关。"},
        {"name": "B+树", "text": "另一种结构，规则不同。"}]}


# ---------------------------------------------------------------- 变式与迁移
@api
def variant(kind=None):
    E = [e for e in log.events() if e["task"] == QID]
    ev = ev8(E)
    if kind not in ("count", "height", "min", "legal", "reach"):
        weak = min(KC, key=lambda k: (ev[k]["level"], list(KC).index(k)))
        kind = {"order": "legal", "lower": "min", "level": "legal", "same": "count", "enum": "count", "height": "height", "gen": "reach"}[weak]
    v = B.variant(kind, int(time.time() * 1000) % 10 ** 9, {e["data"].get("item") for e in E if e["kind"] == "answer"})
    OPEN[v["id"]] = v
    o = {k: v[k] for k in ("id", "kind", "stem")}
    if kind == "legal":
        o.update(options=v["options"], tree=tree_out(v["tree"])["tree"])
    return o


@api
def variant_answer(id, value):
    r = next((r for r in Q8["real"] if r[0] == id), None)
    v = OPEN.get(id) or r and {"answer": r[1], "kcs": r[3], "why": [r[4]], "stem": r[2], "kind": "real"}
    if not v:
        raise ValueError("这道题已过期，请换一题")
    if v["kind"] != "legal":
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise ValueError("请填一个整数") from None
    ok = value == v["answer"]
    dg = B.diagnose(v["n"], v["m"], value)["why"] if v["kind"] == "count" and not ok else []
    again = v["kind"] == "real" and any(e["kind"] == "answer" and e["data"].get("item") == id for e in log.events(QID))
    log.add("answer", {"item": id, "hinted": again, "form": "choice" if v["kind"] == "legal" else "fill", "value": value, "correct": ok, "conf": "sure", "kcs": v["kcs"], "wrong_kcs": list({d["kc"] for d in dg}) or v["kcs"][:1], "label": (id + " " if v["kind"] == "real" else "变式：") + v["stem"][:40]}, QID)
    OPEN.pop(id, None)
    return {"ok": ok, "answer": dict(v["options"])[v["answer"]] if v["kind"] == "legal" else v["answer"], "why": v["why"], "diag": [d["text"] for d in dg]}


# ---------------------------------------------------------------- 找讲解
@api
def find(q, task=None):
    q = (q or "").strip()
    if len(q) < 2:
        raise ValueError("请至少输入两个字")
    if len(q) > 200:
        raise ValueError("问题太长，请控制在 200 字以内")
    ts, E = F.terms(q), log.events()
    if task == QID and not any("树" in t for t in ts):
        ts = (["B树"] + ts)[:8]
    r = F.search(q, 10, ts)
    flat = lambda n: n.replace("-", "")
    nm = [n for n in V1.LAB.names(1) if any(t in flat(n) or flat(n) in q for t in ts if len(t) > 1) and len(n) > 1]
    nm.sort(key=lambda n: (flat(n) not in (q, *ts), -sum(len(t) for t in ts if t in flat(n)), len(n)))
    ex = [x for x in F.q("SELECT id,stem,kp FROM exam ORDER BY year DESC") if sum(t in x["stem"] + x["kp"].replace(" ", "") for t in ts) >= min(2, len(ts))][:5]
    ext = [x for x in exts(E) if x["status"] != "rejected" and any(t in x["name"].replace("-", "") for t in ts)]
    return {"q": q, "terms": ts, "rows": rows_out(r["rows"], E), "book": F.book(q, 5, ts), "asks": asks(q, ts), "comments": [{**c, "url": link(c["bv"])} for c in F.comments(ts)], "kg": nm[:8], "ext": ext, "exam": ex}


@api
def book(para, span=5):
    P, i = F.paras(), int(para)
    a, b = max(0, i - int(span)), min(len(P), i + int(span) + 1)
    return {"para": i, "rows": [{"i": j, "page": P[j]["page"], "text": P[j]["text"][:1500]} for j in range(a, b)]}


# ---------------------------------------------------------------- 图谱在这道题里的作用
def exts(E):
    X = {x["name"]: {**x, "status": "proposed", "by": "系统提议", "rev": []} for x in Q8["ext"]}
    for e in E:
        if e["kind"] != "ext":
            continue
        d = e["data"]
        x = X.setdefault(d["name"], {"name": d["name"], "rel": [], "why": "", "src": "", "status": "confirmed", "by": "你", "rev": []})
        for k in ("rel", "why", "src", "status"):
            if d.get(k) is not None:
                x[k] = d[k]
        x["rev"].append({"at": e["at"], "text": {"confirmed": "确认", "rejected": "不采用"}.get(d.get("status"), "修改") + ("：" + d["why"] if d.get("why") else "")})
    return list(X.values())


@api
def ext_save(name, rel=None, why=None, src=None, status="confirmed"):
    name = (name or "").strip()[:40]
    if not name:
        raise ValueError("请写知识点名称")
    if name in V1.LAB.names(1):
        raise ValueError("图谱里已经有这个知识点")
    if status not in ("confirmed", "rejected"):
        raise ValueError("状态有误")
    known = set(V1.LAB.names(1)) | {x["name"] for x in exts(log.events())}
    for r in rel or []:
        if r[1] not in known:
            raise ValueError(f"图谱里没有“{r[1]}”，请从候选中选择")
    log.add("ext", {k: v for k, v in dict(name=name, rel=rel, why=why, src=src, status=status).items() if v is not None}, QID)
    return kg()


def graph(contain=True):
    L, G = V1.LAB, {}
    nm = {v: k for k, v in L.names(1).items()}
    for e in L.q("SELECT out_id a,in_id b,cn FROM edge"):
        if e["a"] in nm and e["b"] in nm and (contain or e["cn"] != "包含"):
            G.setdefault(nm[e["a"]], []).append((nm[e["b"]], e["cn"]))
            G.setdefault(nm[e["b"]], []).append((nm[e["a"]], e["cn"]))
    return G


def path(G, a, b):
    q, prev = deque([a]), {a: None}
    while q:
        x = q.popleft()
        if x == b:
            out = []
            while x:
                out.append(x)
                x = prev[x]
            return out[::-1]
        for y, _ in G.get(x, []):
            if y not in prev:
                prev[y] = x
                q.append(y)
    return None


NEEDED = {"B-树": "定义里的四条规则全部要用", "B-树的最大深度": "判断能长几层", "二叉树的相似": "规定怎样算不同", "二叉树计数递推公式": "先定根、再分配左右的数法"}


@api
def kg():
    E, G = log.events(), graph()
    X = [x for x in exts(E)]
    on = [x for x in X if x["status"] == "confirmed"]
    g2 = {k: list(v) for k, v in G.items()}
    for x in on:
        for r, t in x["rel"]:
            g2.setdefault(x["name"], []).append((t, r))
            g2.setdefault(t, []).append((x["name"], r))
    near = sorted({y for y, _ in G.get("B-树", [])} | {n for n in G if n.startswith(("B-树", "B+树"))})
    tgt = "二叉树的相似"
    return {"near": [{"name": n, "need": NEEDED.get(n)} for n in near if n != "动态查找表"], "root": "B-树", "target": tgt, "far": [{"name": n, "need": NEEDED[n]} for n in ("二叉树的相似", "二叉树计数递推公式")],
            "path": path(G, "B-树", tgt), "no_contain": path(graph(False), "B-树", tgt), "path2": path(g2, "B-树", tgt) if on else None, "ext": X, "size": len(G)}


# ---------------------------------------------------------------- 交给其他 AI
PURPOSE = {"talk": "讨论卡点", "check": "检查我的推理", "anim": "做一段动画", "quiz": "陪我练变式"}


@api
def handoff(purpose="talk", stuck="", kcs=None, task=QID):
    E = log.events(task)
    x = F.q("SELECT * FROM exam WHERE id=?", task)[0]
    ns = notes(E)
    L = [f"# 学习交接单（{PURPOSE.get(purpose, '')}）", "", f"我在自学数据结构，教材是严蔚敏《数据结构（C 语言版）》。正在研究 {x['year']} 年 408 真题 {x['id']}：", "", "> " + x["stem"], ""]
    if stuck.strip():
        L += ["## 我现在卡在", stuck.strip(), ""]
    tries = [e for e in E if e["kind"] == "answer"][-5:]
    if tries:
        L += ["## 我已经做过", *[f"- {e['data'].get('label')}：{'对' if e['data'].get('correct') else '不对'}" for e in tries]]
        if task == QID and found(E):
            L += [f"- 我亲手搭出来的形态（逐层写关键字个数）：{'；'.join(found(E))}"]
        L += [""]
    if [n for n in ns if n["kind"] == "question" and not n["done"]]:
        L += ["## 我还没解决的疑问", *[f"- {n['text']}" for n in ns if n["kind"] == "question" and not n["done"]], ""]
    if task == QID:
        solved = any(e["kind"] == "answer" and e["data"].get("correct") and e["data"].get("item") in ("choice", "build") for e in E) or any(e["kind"] == "hint" and e["data"].get("what") in ("answer", "known") for e in E)
        use = [KC[k] for k in kcs or [] if k in KC] or [KC[k] for k in ("order", "lower", "level", "same")]
        L += ["## 以教材定义为准", *[f"- {b['text'][:160]}（{b['page']} 页）" for k in use for b in k["book"]], "", "## 口径", "- 高度只数含关键字的结点层；教材把失败结点也算一层，深度比这里多 1。", "- 题目问的是符合定义的树有几种，不是依次插入能得到几种。", ""]
        if purpose == "anim":
            L += ["## 要做的动画", "用动画说明：同一组 1～7，怎样按“先定层数，再定根放几个，再把剩下的有序拆给孩子”得到全部形态。", "全部形态如下，由程序枚举，请逐一核对后再画：" if solved else "请先不要出现形态总数，我还没有做完这道题。"]
            L += [*[f"- {t}" for t in ALL]] if solved else []
            L += ["", "要求：每次只变一个量；说明每一类为什么没有更多；不要加入插入、分裂过程；中文解说，三分钟以内。"]
        else:
            L += ["## 请这样帮我", *{"talk": ["- 先问我一个问题，确认我卡在哪，再解释。", "- 解释时说明这条规则如果没有会怎样。"], "check": ["- 我会写出推理过程，请只指出第一处站不住的地方，并给一个反例。"], "quiz": ["- 换掉关键字个数或阶数出一道新题，等我答完再讲。", "- 给出答案前先自己逐类枚举一遍，不要套公式。"]}[purpose],
                  "- " + ("我已经知道原题答案是 9，可以直接引用。" if solved else "不要直接告诉我原题答案。"), "- 不确定的地方请说不确定。", "", "最后请用三句话以内总结结论，方便我记回学习档案。"]
    else:
        L += ["## 请这样帮我", "- 先问我一个问题，确认我卡在哪，再解释。", "- 不要直接告诉我答案。", "", "最后请用三句话以内总结结论。"]
    return {"text": "\n".join(L), "purposes": PURPOSE}


# ---------------------------------------------------------------- 首页与档案
def pending(E):
    """去看视频后还没有回来记录的一次。"""
    for e in reversed(E):
        if e["kind"] == "clip_back":
            return None
        if e["kind"] == "clip_open":
            return {"at": e["at"], "task": e["task"], **e["data"]} if time.time() - e["at"] < 14 * log.DAY else None
    return None


@api
def home():
    E = log.events()
    D, now = log.due(E), time.time()
    T = {}
    for e in E:
        if e["task"]:
            T[e["task"]] = e["at"]
    X = {x["id"]: x for x in F.q("SELECT id,year,stem,kp FROM exam")}
    last = brief([e for e in E if e["kind"] != "task"])[-1:] or None
    ev = ev8(E)
    return {"pending": pending(E), "tasks": [{**X[t], "at": a, "due": D.get(t, {}).get("at")} for t, a in sorted(T.items(), key=lambda x: -x[1]) if t in X][:6], "open": [n for n in notes(E) if n["kind"] == "question" and not n["done"]][-8:][::-1], "last": last and last[0], "now": now,
            "due": [{**X[t], "at": d["at"], "ready": d["at"] <= now + log.DAY * .3} for t, d in sorted(D.items(), key=lambda x: x[1]["at"]) if t in X], "counts": F.counts(), "first": QID, "ev": Counter(x["name"] for x in ev.values()), "n_events": len(E),
            "resume": resume()}


@lru_cache(1)
def resume():
    """从播放记录里挑出与 B 树有关、停在中途的视频。"""
    out = []
    for r in F.q("SELECT w.*,e.part,e.np FROM watch w JOIN ep e ON e.bv=w.bv AND e.p=w.p WHERE w.sec>60 AND w.sec<w.dur*0.95 AND (w.title LIKE '%B树%' OR w.title LIKE '%B+树%') ORDER BY w.at DESC"):
        c = next((c for c in Q8["clips"] if c["bv"] == r["bv"] and c["p"] == r["p"] and c["b"] > r["sec"] + 20 and c["a"] >= r["sec"] - 60), None)
        out.append({"teacher": r["teacher"], "title": r["title"], "at": mmss(r["sec"]), "dur": mmss(r["dur"]), "day": r["at"][:10], "url": link(r["bv"], r["p"], r["sec"]), "next": c and {"text": c["why"], "at": mmss(c["a"])}})
    return out


@api
def exams(q="", year=None):
    E = log.events()
    st = {}
    for e in E:
        if e["kind"] == "answer" and e["task"]:
            st[e["task"]] = "做对过" if e["data"].get("correct") or st.get(e["task"]) == "做对过" else "做错过"
    q = (q or "").replace(" ", "").lower()
    R = [x for x in F.q("SELECT id,year,type,score,kp,sec,secname,stem,sub FROM exam ORDER BY year DESC,id") if q in (x["id"] + x["kp"] + x["secname"] + x["stem"]).replace(" ", "").lower() and (not year or x["year"] == int(year))]
    return {"rows": [{**x, "state": st.get(x["id"], ""), "deep": x["id"] == QID} for x in R], "years": [r["year"] for r in F.q("SELECT DISTINCT year FROM exam ORDER BY year DESC")]}


@api
def profile():
    E = log.events()
    ev = ev8(E)
    gen = {}
    for e in E:
        for k in e["data"].get("kcs") or []:
            if str(k).startswith("kp:"):
                gen[k] = 1
    ge = log.evidence(E, gen)
    fb = Counter()
    for e in E:
        if e["kind"] == "clip_back":
            fb[e["data"].get("teacher"), e["data"].get("result")] += 1
    ts = sorted({t for t, _ in fb if t})
    return {"kcs": [{"id": k, **ev[k], "name": KC[k]["name"]} for k in KC], "other": [{"id": k, **v, "name": k[3:]} for k, v in ge.items()], "levels": log.LEVEL, "teachers": [{"name": t, "yes": fb[t, "yes"], "part": fb[t, "part"], "no": fb[t, "no"]} for t in ts], "notes": notes(E)[::-1], "log": brief(E)[::-1][:300], "ext": exts(E),
            "facts": [{**f, "url": f.get("url") and link(*f["url"])} for f in Q8["facts"] if not f.get("spoil") or any(e["kind"] == "answer" for e in E) or any(e["data"].get("what") == "known" for e in E)], "history": F.q("SELECT teacher,COUNT(DISTINCT bv) n,MAX(at) at FROM watch GROUP BY teacher ORDER BY n DESC LIMIT 12")}


@api
def export():
    return log.export()


@api
def load(data):
    return {"added": log.load(data)}


# ---------------------------------------------------------------- HTTP：/ 为学习台，/lab/ 为 v1.0
class H(V1.H):
    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/lab":
            self.send_response(302)
            self.send_header("Location", "/lab/")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.path = p[4:] if p.startswith("/lab/") else "/study" + (p if p != "/" else "/index.html")
        super().do_GET()


def serve(port):
    if not F.DB.exists():
        raise FileNotFoundError(2, "缺少索引", str(F.DB))
    V1.boot()
    log.con()
    return V1.ThreadingHTTPServer(("127.0.0.1", port), H)


assert (WEB / "study").is_dir()
