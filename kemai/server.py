"""本地 HTTP 服务（仅标准库）。所有接口均为 POST /api/<名称> + JSON，只监听本机。"""
import base64
import io
import json
import mimetypes
import re
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import audit, bridge, corpus, experiments as ex, gen, impact, runtime as rt, seed, tags, xlsx
from .config import DERIVED, I, N, R, RAW, RESULTS, VAR, WEB
from .db import Lab, Trace

API, LOCK = {}, threading.RLock()
LAB = None


def api(f):
    API[f.__name__] = f
    return f


def boot():
    global LAB
    VAR.mkdir(parents=True, exist_ok=True)
    (VAR / "snap").mkdir(exist_ok=True)
    LAB = Lab(VAR / "sandbox.db")
    if LAB.get("preset") is None:
        LAB.restore_from(seed.full()[0])
        LAB.commit()
    return LAB


def _snap(name):
    if not re.fullmatch(r"[\w\u4e00-\u9fff\- ]{1,40}", name or ""):
        raise ValueError("快照名只能含中英文、数字、下划线、短横线与空格，最长 40 字")
    return VAR / "snap" / (name + ".db")


# ---------------------------------------------------------------- 沙箱
@api
def state():
    return {"counts": LAB.counts(), "preset": LAB.get("preset"), "edits": len(LAB.get("edits", [])), "snapshots": sorted(p.stem for p in (VAR / "snap").glob("*.db")),
            "llm": {k: v for k, v in gen.llm_conf().items() if k != "base"}}


@api
def reset(preset="full"):
    new, log = (seed.asis if preset == "asis" else seed.full)()
    LAB.restore_from(new)
    LAB.commit()
    return {"log": [{"step": k, "message": v.get("message", ""), "ok": v.get("ok", True), "trace": v["trace"]} for k, v in log], **state()}


@api
def snapshot(name):
    p = _snap(name)
    if p.exists():
        raise ValueError("同名快照已存在，请换一个名称")
    s = Lab(p)
    s.restore_from(LAB)
    s.db.close()
    return state()


@api
def restore(name):
    p = _snap(name)
    if not p.exists():
        raise ValueError("快照不存在")
    s = Lab(p)
    LAB.restore_from(s)
    s.db.close()
    return state()


# ---------------------------------------------------------------- 证据复核 / 生成
@api
def audit_all():
    return {"items": audit.run()}


@api
def gen_info():
    F = corpus.kg_flat()
    return {"sections": gen.sections(), "rules": {k: v[:2] for k, v in gen.RULES.items()}, "naming": gen.naming_stats(), "index": gen.index_coverage(), "llm": gen.llm_conf(),
            "chapters": [c["nodeName"] for c in corpus.kg()["nodeList"]], "inferred": sum(v["inferred"] for v in F.values()), "total": len(F)}


@api
def gen_provenance(name):
    return gen.provenance(name)


@api
def gen_extract(section=None, text=None, rules=None, min_hits=1):
    return gen.extract(section, text, rules, min_hits)


@api
def gen_all():
    return {"rows": gen.extract_all()}


@api
def gen_prereq(chapter=None, basis="desc", scope="sibling", order=True):
    return gen.infer_prereq(chapter or None, basis, scope, order)


@api
def gen_cross():
    return {"rows": gen.crosslinks()}


@api
def gen_llm(section, replay=True):
    return gen.llm_extract(section, replay)


# ---------------------------------------------------------------- 图谱浏览
@api
def tree(type=1):
    """某一图谱的树（含每个节点的题目/资源数）。"""
    n = LAB.q("SELECT n.node_id id,n.name,n.level,n.parent_id par,(SELECT COUNT(*) FROM question_label b WHERE b.label_uid=n.node_id) nq,(SELECT COUNT(*) FROM resource_label b WHERE b.label_uid=n.node_id) nr FROM node n WHERE graph_id=? ORDER BY sort", LAB.gid(int(type)))
    return {"nodes": n}


@api
def search(q="", type=1, limit=30):
    q = (q or "").strip()
    return {"rows": LAB.q("SELECT n.node_id id,n.name,n.level,p.name par FROM node n LEFT JOIN node p ON p.node_id=n.parent_id WHERE n.graph_id=? AND instr(lower(n.name),lower(?))>0 ORDER BY length(n.name),n.sort LIMIT ?", LAB.gid(int(type)), q, int(limit))}


def _node(uid):
    n = LAB.one("SELECT node_id id,graph_id,name,level,sort,parent_id par,node_desc,logical_id FROM node WHERE node_id=?", uid)
    if not n:
        raise ValueError("节点不存在，图谱可能已被更新")
    return n


@api
def ego(uid, hops=1):
    """以某知识点为中心的三图谱联动子图。"""
    c, gt = _node(uid), {LAB.gid(t): t for t in (1, 2, 3)}
    t0 = gt[c["graph_id"]]
    nodes, edges = {uid: {"id": uid, "name": c["name"], "t": t0, "lv": c["level"], "c": 1}}, []

    def add(i, t):
        if i not in nodes:
            r = LAB.one("SELECT name,level FROM node WHERE node_id=?", i)
            if not r:
                return False
            nodes[i] = {"id": i, "name": r["name"], "t": t, "lv": r["level"]}
        return True
    cur = [uid]
    for _ in range(max(1, min(int(hops), 2))):
        nxt = []
        for u in cur:
            for e in LAB.q("SELECT out_id a,in_id b,en FROM edge WHERE out_id=? OR in_id=?", u, u):
                o = e["b"] if e["a"] == u else e["a"]
                if o not in nodes and add(o, nodes[u]["t"]):
                    nxt.append(o)
                if (e["a"], e["b"], e["en"]) not in {(x["a"], x["b"], x["en"]) for x in edges}:
                    edges.append(e)
        cur = nxt
        if len(nodes) > 150:
            break
    L = lambda sql: LAB.q(sql, uid)
    if t0 == 1:
        for r in L("SELECT problem_id i FROM problem_kp WHERE kp_id=?"):
            add(r["i"], 2) and edges.append({"a": r["i"], "b": uid, "en": "pk"})
        for r in L("SELECT ability_id i,prim FROM ability_rel WHERE kind='kp' AND target_id=?"):
            add(r["i"], 3) and edges.append({"a": r["i"], "b": uid, "en": "ak1" if r["prim"] else "ak"})
    elif t0 == 2:
        for r in L("SELECT kp_id i FROM problem_kp WHERE problem_id=?"):
            add(r["i"], 1) and edges.append({"a": uid, "b": r["i"], "en": "pk"})
        for r in L("SELECT ability_id i FROM ability_rel WHERE kind='pb' AND target_id=?"):
            add(r["i"], 3) and edges.append({"a": r["i"], "b": uid, "en": "ap"})
    else:
        for r in L("SELECT target_id i,kind,prim FROM ability_rel WHERE ability_id=?"):
            add(r["i"], 1 if r["kind"] == "kp" else 2) and edges.append({"a": uid, "b": r["i"], "en": "ap" if r["kind"] == "pb" else "ak1" if r["prim"] else "ak"})
    ids = set(nodes)
    return {"nodes": list(nodes.values()), "edges": [e for e in edges if e["a"] in ids and e["b"] in ids],
            "trace": Trace("三图谱联动").add(R, "包含/先修/相关/同义边与问题—知识点关系来自运行端表", "gb-data.json；pg-kp-rel.json").add(N, "能力图谱与知识点/问题的连线来自原生 JSON 旁路附件；原平台模板不携带", "ability_graph_DATA.json").out()}


@api
def node(uid):
    c = _node(uid)
    t = {LAB.gid(i): i for i in (1, 2, 3)}[c["graph_id"]]
    path, p = [], c["par"]
    while p and p != "0":
        r = LAB.one("SELECT node_id id,name,parent_id FROM node WHERE node_id=?", p)
        if not r:
            break
        path.insert(0, {"id": r["id"], "name": r["name"]})
        p = r["parent_id"]
    c.update(type=t, path=path, props=LAB.q("SELECT name,cn,value FROM node_prop WHERE node_id=?", uid), sources=LAB.q("SELECT para,quote FROM node_source WHERE node_id=?", uid),
             desc=bridge.unlexical(c.pop("node_desc")) if t == 2 else c.pop("node_desc"),
             nq=LAB.val("SELECT COUNT(*) FROM question_label WHERE label_uid=?", uid), nr=LAB.val("SELECT COUNT(*) FROM resource_label WHERE label_uid=?", uid),
             problems=LAB.q("SELECT n.node_id id,n.name,p.name lv FROM problem_kp k JOIN node n ON n.node_id=k.problem_id JOIN node p ON p.node_id=n.parent_id WHERE k.kp_id=? ORDER BY n.sort", uid),
             kps=LAB.q("SELECT n.node_id id,n.name FROM problem_kp k JOIN node n ON n.node_id=k.kp_id WHERE k.problem_id=? ORDER BY n.sort", uid),
             abilities=LAB.q("SELECT n.node_id id,n.name,a.prim FROM ability_rel a JOIN node n ON n.node_id=a.ability_id WHERE a.target_id=?", uid),
             targets=LAB.q("SELECT n.node_id id,n.name,a.kind,a.prim FROM ability_rel a JOIN node n ON n.node_id=a.target_id WHERE a.ability_id=? ORDER BY a.kind,n.sort", uid),
             neighbors=rt.neighbors(LAB, uid))
    if t == 2:
        q = corpus.problems().get(c["logical_id"] or c["name"])
        c["lost"] = q and {k: q[k] for k in ("keyPoint", "contexts", "unit", "sources", "inferred")}
    return c


# ---------------------------------------------------------------- 转换工坊
@api
def bridge_files():
    d = RAW / "xlsx"
    return {"files": [{"id": "full", "name": "全量 274 题（星光导出）"}] + [{"id": p.name, "name": p.name} for p in sorted(d.glob("*.xlsx")) if re.match(r"(min|neg|full)", p.name)]}


@api
def bridge_rows(id=None, b64=None):
    if b64:
        raw = base64.b64decode(b64)
        if len(raw) > 8 << 20:
            raise ValueError("文件超过 8 MB")
        try:
            rows = xlsx.read(io.BytesIO(raw))[1]
        except Exception as e:
            raise ValueError(f"无法读取该 xlsx：{e}")
        return {"rows": [(r + [None] * 5)[:5] for r in rows[2:] if len(r) > 1 and r[1]]}
    return {"rows": corpus.rows_pg() if id == "full" else corpus.pg_test({p["id"]: p["id"] for p in bridge_files()["files"]}[id])}


@api
def bridge_run(rows, mode="append", rules="baseline", commit=False, base="empty", inject=0, seed_=1):
    """在副本（默认）或沙箱上执行导入，返回回读结果。"""
    import random
    if len(rows) > 5000:
        raise ValueError("最多 5000 行")
    rows = [[None if c in ("", None) else str(c) for c in (list(r) + [None] * 5)[:5]] for r in rows]
    inj = []
    if float(inject) > 0:
        rows, inj = ex._noise(rows, min(.5, float(inject)), random.Random(int(seed_)))
    if commit:
        lab = LAB
    else:
        lab = LAB.clone()
        if base == "empty":
            lab.x("DELETE FROM problem_kp")
            lab.x("DELETE FROM node WHERE graph_id=?", lab.gid(2))
            lab.x("DELETE FROM edge WHERE graph_id=?", lab.gid(2))
            lab.x("DELETE FROM label WHERE type=2")
    r = bridge.import_pg(lab, rows, mode, rules, rnd="转换工坊")
    back = bridge.read_pg(lab)
    r["back"], r["rows"], r["injected"] = back, rows, len(inj)
    r["orphans"] = [o["name"] for o in tags.orphans(lab) if o["type"] == 2]
    # 与真实回读比对（仅当内容恰为第七章 28 题）
    T = corpus.readback("pg-tree-final.json")["data"]
    nm = {x["nodeId"]: x["nodeName"] for x in T["nodeList"]}
    if {p["name"] for p in back["problems"]} == {x["nodeName"] for x in T["nodeList"] if x["level"] == 2}:
        idn = {p["id"]: p["name"] for p in back["problems"]}
        mine = {(p["name"], idn[c]) for p in back["problems"] for c in p["children"]}
        real = {(nm[e["outNodeId"]], nm[e["inNodeId"]]) for e in T["linkList"] if e["edgeEnName"] == "gl"}
        kp = {x["nodeName"]: x["nodeProperty"][0]["businessNum"] for x in T["nodeList"] if x["level"] == 2}
        r["real"] = {"gl": len(real), "same": len(mine & real), "extra": len(mine - real), "kpSame": sum(kp[p["name"]] == len(p["knowledge"]) for p in back["problems"]), "n": len(kp)}
    return r


@api
def bridge_export(rows):
    return {"b64": base64.b64encode(bridge.pg_xlsx([list(r)[:5] for r in rows[:5000]])).decode()}


@api
def bridge_shapes(name="深度优先搜索"):
    """同一个知识点在两端的真实 JSON 形态。"""
    def find(L):
        for n in L:
            if n["nodeName"] == name:
                return n
            r = find(n["children"])
            if r:
                return r
    n = find(corpus.kg()["nodeList"])
    if not n:
        raise ValueError("原始图谱中没有该节点")
    d = corpus.readback("gb-data.json")["data"]
    r = next(x for x in d["nodeList"] if x["nodeName"] == name)
    spo = [s for s in corpus.kg()["spoList"] if s["outNodeName"] == name or name in s["inNodeNames"]]
    idn = {x["nodeId"]: x["nodeName"] for x in d["nodeList"]}
    e = [dict(s, _out=idn[s["outNodeId"]], _in=idn[s["inNodeId"]]) for s in d["spoList"] if r["nodeId"] in (s["outNodeId"], s["inNodeId"])]
    q = next((p for p in corpus.problems().values() if name in p["knowledge"]), None)
    return {"star": {**n, "children": [c["nodeName"] for c in n["children"]]}, "starEdges": spo, "xiaoya": r, "xiaoyaEdges": e, "problem": q,
            "row": q and next(x for x in corpus.rows_pg() if x[1] == q["name"]), "fidelity": bridge.fidelity()}


# ---------------------------------------------------------------- 标签与资源
@api
def labels(type=1, q="", orphan=False):
    s = "SELECT l.uid,l.name,l.is_free,l.round,EXISTS(SELECT 1 FROM node n WHERE n.node_id=l.uid) live,(SELECT COUNT(*) FROM question_label b WHERE b.label_uid=l.uid) nq,(SELECT COUNT(*) FROM resource_label b WHERE b.label_uid=l.uid) nr FROM label l WHERE type=? AND instr(lower(name),lower(?))>0"
    rows = LAB.q(s + " ORDER BY nq+nr DESC,l.rowid", int(type), q or "")
    return {"rows": [r for r in rows if not orphan or (not r["live"] and not r["is_free"])][:400], "total": len(rows), "orphans": sum(not r["live"] and not r["is_free"] for r in rows)}


@api
def tag(uid):
    return tags.tag_detail(LAB, uid)


@api
def bank(type=1, uid=None):
    r = tags.filter_questions(LAB, int(type), uid)
    r["total"], r["questions"] = len(r["questions"]), r["questions"][:120]
    return r


@api
def tag_append(qids, uids):
    return tags.append_labels(LAB, qids, uids)


@api
def tag_unbind(qid, uid):
    return tags.unbind_question(LAB, qid, uid)


@api
def question_delete(qid):
    return tags.delete_question(LAB, qid)


@api
def resources():
    return {"rows": LAB.q("SELECT r.*,(SELECT COUNT(*) FROM resource_label b WHERE b.resource_id=r.id) nl,(SELECT COUNT(*) FROM section s WHERE s.resource_id=r.id) ns FROM resource r")}


@api
def resource_unbind(rid, uid):
    return tags.unbind_resource(LAB, rid, uid)


@api
def resource_bind(rid, uid):
    return tags.bind_resource(LAB, rid, uid)


@api
def resource_sections(rid, uid, secs):
    return tags.save_sections(LAB, rid, uid, secs)


@api
def resource_open(rid, uid, mode="baseline"):
    return tags.open_resource(LAB, rid, uid, mode)


@api
def smart_match():
    return tags.smart_match(LAB)


# ---------------------------------------------------------------- 更新影响
@api
def impact_random(rename=0, delete=0, move=0, reuse=0, add=0, reword_w=0, seed_=1):
    f = lambda x: max(0, min(1, float(x)))
    return {"ops": impact.random_ops(impact.corpus_graph(LAB), f(rename), f(delete), f(move), f(reuse), f(add), f(reword_w), int(seed_))}


@api
def impact_try(ops):
    return impact.compare(LAB, ops)


@api
def impact_commit(ops, strategy="replace_all", orphan="keep"):
    r = impact.commit(LAB, ops, strategy, orphan)
    return {"trace": r["trace"], **state()}


# ---------------------------------------------------------------- 教学运行
@api
def students():
    m = LAB.q("SELECT s.*,(SELECT COUNT(DISTINCT task) FROM attempt a WHERE a.student=s.id) tasks,(SELECT COUNT(*) FROM mastery m JOIN label l ON l.uid=m.label_uid WHERE m.student=s.id AND l.type=1) known FROM student s")
    return {"rows": m, "day": LAB.get("day")}


@api
def student_add(name):
    name = (name or "").strip()[:20]
    if not name:
        raise ValueError("请输入姓名（可用化名）")
    LAB.x("INSERT INTO student VALUES(?,?,?)", LAB.uid()[:8], name, "用户自建")
    LAB.commit()
    return students()


@api
def click(uid, mode="baseline"):
    r = rt.click_node(LAB, uid, mode)
    if r["entry"]:
        r["questions"] = rt.questions(LAB, json.loads(r["entry"]["question_ids"] or "[]")[:20])
    return r


@api
def publish(uid):
    return rt.publish(LAB, uid)


@api
def draw(uid, n=5, scope="exact", seed_=0):
    ids = rt.draw(LAB, uid, 9999, scope, int(seed_))
    return {"questions": rt.questions(LAB, ids[:max(1, min(int(n), 30))]), "available": len(ids),
            "trace": Trace("抽题").add(I if scope == "exact" else N, {"exact": "只取直接打了该标签的题", "subtree": "沿包含边汇总子树内全部知识点的题", "problem": "在子树基础上，再取关联到这些知识点的问题所带题目"}[scope] + f"：可用 {len(ids)} 题", "docs/01 §5.4" if scope == "exact" else "").out()}


@api
def submit(student, answers, source="任务"):
    if not answers:
        raise ValueError("没有作答")
    return rt.submit(LAB, student, answers, source)


@api
def simulate(student, uid, rate=.5, tasks=1, seed_=1):
    """按给定得分率自动作答，便于快速造出学习数据（虚构）。"""
    import random
    rng, ids = random.Random(int(seed_)), rt.draw(LAB, uid, 20, "subtree")
    if not ids:
        raise ValueError("该知识点子树内没有题目")
    for _ in range(max(1, min(int(tasks), 10))):
        r = rt.submit(LAB, student, [(q, rng.random() < float(rate)) for q in ids])
    r["n"] = len(ids)
    return r


@api
def next_day(count_self=False, pooled=False, window=3):
    return rt.next_day(LAB, count_self, pooled, max(1, min(int(window), 20)))


@api
def mastery(student, rollup=False):
    m = rt.mastery(LAB, student, rollup)
    return {"rows": [{"id": n["node_id"], "name": n["name"], "par": n["parent_id"], "level": n["level"], "value": m.get(n["node_id"]), "grade": rt.grade(m.get(n["node_id"]))} for n in rt.study_tree(LAB)]}


@api
def next_kp(uid, mode="baseline", student=None):
    return rt.next_kp(LAB, uid, mode, student)


@api
def diagnose(student, uid):
    return rt.diagnose(LAB, student, uid)


@api
def paper(conds, fill="none", seed_=1):
    return rt.smart_paper(LAB, conds, fill, int(seed_))


@api
def ability(student):
    return {"rows": rt.ability(LAB, student)}


@api
def ai(uid):
    return {"levels": [dict(rt.ai_context(LAB, uid, lv), level=lv) for lv in ("name", "attr", "graph")], "retrieve": rt.ai_retrieve(LAB, uid), "llm": gen.llm_conf()}


@api
def ai_chat(uid, level="graph", replay=True):
    with LOCK:
        c = rt.ai_context(LAB, uid, level)
    text, meta = gen.chat(c["prompt"], replay)
    return {"text": text, "meta": meta}


# ---------------------------------------------------------------- 消融
@api
def ablate(uid):
    """对同一知识点，逐一删除不同成分，返回 15 项功能的实际输出摘要。"""
    c = LAB.clone()
    if not c.val("SELECT 1 FROM mastery LIMIT 1") and c.val("SELECT 1 FROM student WHERE id='s1'"):
        ex.with_answers(c)
    own = rt.draw(c, uid, 20, "exact")
    if own and not c.val("SELECT 1 FROM mastery WHERE student='s1' AND label_uid=?", uid) and c.val("SELECT 1 FROM student WHERE id='s1'"):
        rt.submit(c, "s1", [(q, k % 2) for k, q in enumerate(own, 1)])     # 虚构作答，仅让掌握率有值可比
        rt.next_day(c)
    PR, nm = ex.probes(), {}
    for r in c.q("SELECT uid i,name FROM label UNION SELECT node_id,name FROM node"):
        nm[r["i"]] = r["name"]

    def show(name, v):
        if v in (None, [], ""):
            return "—"
        if isinstance(v, list):
            if "先修" in name or "问题链" in name or "能力" in name:
                return f"{len(v)} 个：" + "、".join(nm.get(x, "?") for x in v[:4]) + ("…" if len(v) > 4 else "")
            if "邻居" in name:
                return f"{len(v)} 个：" + "、".join(nm.get(x[0], "?") for x in v[:4]) + ("…" if len(v) > 4 else "")
            if "页段" in name:
                return "；".join(f"P{a}–{b}" for _, a, b in v[:4]) + ("…" if len(v) > 4 else "")
            return f"{len(v)} " + ("个活动" if "活动" in name else "题")
        if "下一" in name or "树" in name:
            return nm.get(v, "根") if v != "0" else "（无上级）"
        if "掌握率" in name:
            return f"{v}%（{rt.grade(v)}）"
        return f"{len(v)} 字提示词" if isinstance(v, str) else str(v)
    rows = [{"name": n, "kind": k, "cells": []} for n, k, _ in PR]
    ref = None
    for cn, what in ex.CUTS.items():
        d = c.clone()
        ex.cut(d, what)
        vals = [f(d, uid) for _, _, f in PR]
        ref = ref or vals
        for r, v, o in zip(rows, vals, ref):
            blank = o in (None, [], "", 0)
            r["cells"].append({"text": show(r["name"], v), "state": "na" if blank else "same" if v == o else "gone" if v in (None, [], "", 0) else "changed"})
    return {"cuts": list(ex.CUTS), "rows": rows, "trace": Trace("单节点消融").add(N, f"在 {len(ex.CUTS)} 个内存副本上真实删除对应数据表记录，再调用同一批功能函数，比较输出", "").out()}


# ---------------------------------------------------------------- 实验
@api
def exp_spec():
    hist = [{"file": p.name, "key": p.name[:2], "at": p.name[3:18]} for p in sorted(RESULTS.glob("X*.json"), reverse=True)]
    return {"spec": {k: {"title": t, "sub": s, "params": d} for k, (_, t, s, d) in ex.SPEC.items()}, "history": hist, "chapters": [c["nodeName"] for c in corpus.kg()["nodeList"]]}


@api
def exp_run(key, params=None):
    if key not in ex.SPEC:
        raise ValueError("没有该实验")
    return ex.run(LAB, key, params)


@api
def exp_get(file):
    if not re.fullmatch(r"X\d_[\d\-]+\.json", file):
        raise ValueError("文件名不合法")
    return json.loads((RESULTS / file).read_text(encoding="utf-8"))


@api
def open_questions():
    return json.loads((DERIVED / "open_questions.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- HTTP
FREE = {"audit_all", "exp_run", "gen_llm", "ai_chat", "gen_all"}     # 不占用全局锁的长任务


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ct="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _local(self):
        return re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(:\d+)?", self.headers.get("Host", "")) is not None

    def do_GET(self):
        if not self._local():
            return self._send(403, b"forbidden", "text/plain")
        p = self.path.split("?")[0].lstrip("/") or "index.html"
        f = (WEB / p).resolve()
        if not f.is_relative_to(WEB.resolve()) or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        ct = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        self._send(200, f.read_bytes(), ct + "; charset=utf-8")

    def do_POST(self):
        out = lambda c, o: self._send(c, json.dumps(o, ensure_ascii=False, default=str).encode())
        n = int(self.headers.get("Content-Length") or 0)
        if n > 16 << 20:
            self.close_connection = True
            return out(413, {"error": "请求过大"})
        raw = self.rfile.read(n)
        if not self._local() or "application/json" not in self.headers.get("Content-Type", ""):
            return out(403, {"error": "仅接受本机 JSON 请求"})
        name = self.path.replace("/api/", "", 1)
        if name not in API:
            return out(404, {"error": f"没有接口 {name}"})
        t = time.time()
        try:
            a = json.loads(raw or b"{}")
            if name in FREE:
                r = API[name](**a)
            else:
                with LOCK:
                    r = API[name](**a)
            r = dict(r, _ms=round((time.time() - t) * 1000))
            out(200, r)
        except (ValueError, TypeError, KeyError) as e:
            LAB.db.rollback()
            out(400, {"error": str(e) if isinstance(e, ValueError) else f"参数有误：{e}"})
        except Exception as e:
            traceback.print_exc()
            out(500, {"error": f"内部错误：{e}"})


def serve(port=8765):
    boot()
    return ThreadingHTTPServer(("127.0.0.1", port), H)
