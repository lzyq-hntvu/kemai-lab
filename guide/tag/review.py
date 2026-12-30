"""教师复核：修改、采纳、拒绝、批量采纳、发布、恢复。每一步都留记录，历史不删除。"""
import json
import time

from .. import content, log
from . import ask, check, library, run
from .store import DB, Err, dump, sha

PUBLISHED = library.BASE / "published.json"


# ---------------------------------------------------------------- 已发布的版本
def base():
    """随仓库提供的版本：人工初始标签与导出的正式版本。{key: 版本}"""
    out = {}
    for t in content.read(content.DIR / "tags.json")["tags"]:
        out[f"real|{t['resource_id']}|{t['version']}"] = {**t, "world": "real", "clips": [], "way": [], "why": "随仓库提供的初始标签"}
    if PUBLISHED.is_file():
        for v in json.loads(PUBLISHED.read_text(encoding="utf-8"))["versions"]:
            out[f"real|{v['resource_id']}|{v['version']}"] = v
    return out


def version(db, key):
    x = db.one("SELECT * FROM tag_version WHERE key=?", key)
    if x and sha(x["body"]) != x["sha"]:
        raise Err(f"{x['resource']} 版本 {x['no']} 与发布时不同，不予使用")
    v = x["body"] if x else base().get(key)
    if not v:
        raise Err("没有这个版本")
    return v


def versions(db, world, rid):
    """某个资源的全部版本，新的在前。初始标签两边都能看到。"""
    L = [{"key": k, **v} for k, v in base().items() if v["resource_id"] == rid]
    have = {x["key"] for x in L}
    L += [{"key": x["key"], **x["body"]} for x in db.all("SELECT key,body FROM tag_version WHERE resource=? AND world=?", rid, world) if x["key"] not in have]
    return sorted(L, key=lambda v: -v["version"])


def formal(db):
    """{资源: 版本键}。撤下的不在其中。"""
    out = {}
    for k, v in base().items():                 # 同一资源取版本号最大的
        if v["resource_id"] not in out or v["version"] > int(out[v["resource_id"]].rsplit("|", 1)[1]):
            out[v["resource_id"]] = k
    for x in db.all("SELECT resource,key FROM tag_release WHERE scope='formal' ORDER BY id"):
        out[x["resource"]] = x["key"]
    return {k: v for k, v in out.items() if v}


def current(db, session=None):
    """学生端此刻应当看到的版本。没有场次时为正式版。"""
    if not session:
        return formal(db)
    s = db.one("SELECT body FROM tag_session WHERE session_id=?", session)
    out = dict(s["body"]) if s else {k.split("|")[1]: k for k, v in base().items() if v.get("editor") == "人工初始设定"}
    for x in db.all("SELECT resource,key FROM tag_release WHERE scope=? ORDER BY id", f"session:{session}"):
        out[x["resource"]] = x["key"]
    return {k: v for k, v in out.items() if v}


def snapshot(session):
    """新开一场：记下此刻的正式版本。之后的正式发布不影响这一场。"""
    with DB() as db:
        db.run("INSERT OR IGNORE INTO tag_session VALUES(?,?)", session, dump(formal(db)))


def latest_session():
    """学生端正在用的场次，“发布到本场”就发到这里。"""
    return content.scene(content.route_key())


def with_releases(L):
    """给每个场次附上这一场的标签发布记录。"""
    with DB(look=True) as db:
        for s in L:
            s["released"] = [{"title": library.get(x["resource"])["title"], "version": int(x["key"].rsplit("|", 1)[1]) if x["key"] else None, "simulated": bool(x["key"] and x["key"].startswith("sim|")), "action": x["action"], "at": x["at"]}
                             for x in db.all("SELECT * FROM tag_release WHERE scope=? ORDER BY id", f"session:{s['session_id']}")]
    return L


# ---------------------------------------------------------------- 草稿
def candidate(db, cid):
    c = db.one("SELECT * FROM tag_candidate WHERE id=?", cid)
    if not c:
        raise Err("没有这份候选")
    if sha(c["body"]) != c["sha"]:
        raise Err("这份候选与保存时不同，不能使用。请重新标注")
    return c


def newest(db, world, rid):
    return db.one("SELECT * FROM tag_candidate WHERE world=? AND resource=? ORDER BY rowid DESC LIMIT 1", world, rid)


def evidence_of(db, world, rid, want):
    e = db.one("SELECT body FROM tag_evidence WHERE sha=?", want)
    if e:
        return e["body"]
    ev = library.evidence(rid, world, run.extra(db))
    if ev["sha"] != want:
        raise Err("找不到这份草稿所依据的原文")
    return ev


def draft(db, world, rid, make=False):
    d = db.one("SELECT * FROM tag_draft WHERE world=? AND resource=?", world, rid)
    if d or not make:
        return d and d["body"]
    c = newest(db, world, rid)
    if c and c["status"] != "rejected":
        return from_candidate(candidate(db, c["id"]))
    ev = library.evidence(rid, world, run.extra(db))          # 没有候选时，教师也可以从空白开始
    db.run("INSERT OR IGNORE INTO tag_evidence VALUES(?,?,?)", ev["sha"], rid, dump(ev))
    return {"resource_id": rid, "candidate": None, "evidence": ev["sha"], "level": ev["level"], "basis": ev["kind"], "simulated": world == "sim", "blocks": [], "tags": [], "none": None, "state": "editing", "edits": 0, "vocab": ask.vocab(db, world)["version"]}


def from_candidate(c):
    b = c["body"]
    return {"resource_id": c["resource"], "candidate": c["id"], "evidence": c["evidence"], **{k: b[k] for k in ("level", "basis", "simulated", "blocks", "tags", "none", "vocab")}, "state": "editing", "edits": 0}


def put(db, world, d):
    db.run("INSERT OR REPLACE INTO tag_draft VALUES(?,?,?,?,?)", world, d["resource_id"], d["candidate"], dump(d), time.time())


def edit(world, rid, op, why=""):
    """改一处。原值、新值与原因都记下。"""
    why = str(why or "").strip()
    with DB() as db:
        d, V = draft(db, world, rid, True), ask.vocab(db, world)
        ev, k = evidence_of(db, world, rid, d["evidence"]), op.get("key")
        old = next((t for t in d["tags"] if t["key"] == k), None)
        kind = op.get("op")
        if kind in ("remove", "replace") and not old:
            raise Err("没有这个标签，请刷新")
        if kind in ("remove", "replace") and not why:
            raise Err("请选择或写明修改原因")
        new = None
        if kind in ("add", "replace"):
            new = make_tag(d, ev, V, {**(old or {}), **{f: op[f] for f in ("block", "field", "value", "role", "segs", "quote", "watched") if f in op}}, kind == "add", op)
            if any(t is not old and (t["block"], t["field"], t["value"]) == (new["block"], new["field"], new["value"]) for t in d["tags"]):
                raise Err("这里已经有这个标签")
            new["key"] = k if old else f"t{max([int(t['key'][1:]) for t in d['tags']] + [d.get('top', 0)]) + 1}"
            d["top"] = max(d.get("top", 0), int(new["key"][1:]))
            d["tags"] = [new if t is old else t for t in d["tags"]] if old else d["tags"] + [new]
        elif kind == "remove":
            d["top"] = max([int(t["key"][1:]) for t in d["tags"]] + [d.get("top", 0)])
            d["tags"] = [t for t in d["tags"] if t is not old]
            b = next((b for b in d["blocks"] if b["id"] == old["block"]), None)
            if b and old["field"] == "nodes" and not any(t["block"] == b["id"] and t["field"] == "nodes" for t in d["tags"]):
                b["none"], b["clip"] = f"教师删去了知识点：{why}", False
        elif kind in ("clip", "title"):
            b = next((b for b in d["blocks"] if b["id"] == op.get("block")), None)
            if not b or kind == "clip" and "s" not in b:
                raise Err("这一块不能单独作为片段")
            val = bool(op.get("value")) if kind == "clip" else str(op.get("value") or "").strip()[:40]
            if val == "":
                raise Err("标题不能为空")
            old, new, b[kind] = {kind: b[kind]}, {kind: val, "block": b["id"]}, val
        elif kind == "bounds":
            old, new = bounds(d, ev, op)
        else:
            raise Err("没有这种修改")
        d["edits"], d["state"] = d["edits"] + 1, "editing"
        put(db, world, d)
        mark(db, d, "pending")
        db.revise(world, rid, "edit", {"op": kind, "old": old, "new": new, "candidate": d["candidate"]}, why)
        return d


def bounds(d, ev, op):
    """移动两块之间的分界。标签的出处若因此落到块外，须先处理。"""
    ids, B = [s["id"] for s in ev["segs"]], d["blocks"]
    i = next((i for i, b in enumerate(B) if b["id"] == op.get("block")), None)
    if i is None or i == 0 or op.get("from") not in ids:
        raise Err("请选择从哪一段开始")
    at = ids.index(op["from"])
    if not ids.index(B[i - 1]["from"]) < at <= ids.index(B[i]["to"]):
        raise Err("分界应落在相邻的两块之内")
    old, B[i]["from"], B[i - 1]["to"] = {"block": B[i]["id"], "from": B[i]["from"]}, op["from"], ids[at - 1]
    for b in B[i - 1:i + 1]:
        I = ask.inside(ev, b)
        b.update({"s": I[0]["s"], "e": I[-1]["e"]} if ev["unit"] == "秒" else {"page": I[0]["page"], "to_page": I[-1]["page"]} if ev["unit"] == "页" else {})
        for t in d["tags"]:
            if t["block"] == b["id"] and not set(t["segs"] or []) <= {s["id"] for s in I}:
                raise Err(f"“{b['title']}”中有标签的出处会落到块外，请先改它的出处")
    return old, {"block": B[i]["id"], "from": op["from"]}


def make_tag(d, ev, V, t, fresh, op):
    """教师写的标签同样要有依据：选定原文片段，或注明本人看过视频及大致时间。"""
    f, val = t.get("field"), t.get("value")
    if f == "nodes" and val not in ask.nodes() or f != "nodes" and (f not in ask.FIELDS or val not in ask.words(V, f)):
        raise Err("请从目录或词表中选择")
    if f == "nodes" and t.get("role") not in check.ROLES:
        raise Err("请选择“主要讲”或“提到”")
    b = next((b for b in d["blocks"] if b["id"] == t.get("block")), None)
    if t.get("block") and not b:
        raise Err("没有这个内容块")
    out = {"block": t.get("block") or None, "field": f, "value": val, **({"role": t["role"]} if f == "nodes" else {}), "by": "教师"}
    if op.get("watched") is not None:
        s, r = op["watched"], library.get(d["resource_id"])
        if r["medium"] != "video":
            raise Err("只有视频可以用“看过视频确认”作依据")
        lo, hi = r["segment"] or (0, r["seconds"])
        if not isinstance(s, (int, float)) or isinstance(s, bool) or not lo <= s <= hi:
            raise Err("请填写视频内的大致时间")
        return {**out, "segs": None, "quote": None, "watched": True, "s": s, "e": s}
    if t.get("watched") and "segs" not in op:
        return {**out, "segs": None, "quote": None, "watched": True, "s": t["s"], "e": t["e"]}
    if ev["kind"] == "标题" and f != "nodes":
        raise Err("这份资源只有标题，不能据此判断讲解主题。请先补充内容，或看过视频后注明时间")
    segs = t.get("segs")
    among = ask.inside(ev, b) if b else None
    quote = (op.get("quote") or "").strip() or (t.get("quote") if "segs" not in op else None)
    if not quote and segs:
        quote = "".join(s["text"] for s in ev["segs"] if s["id"] in segs)[:60]
    e = check.cite(ev, segs, quote, least=2, among=among)
    if e:
        raise Err("依据不合格：" + e)
    if f == "way" and val in ask.UNSEEN:
        raise Err("只看文字判断不了画面，请看过视频后注明时间")
    return {**out, "segs": segs, "quote": quote, **check.where(ev, segs)}


def mark(db, d, status, why=""):
    if d["candidate"]:
        db.run("UPDATE tag_candidate SET status=?,why=? WHERE id=?", status, why, d["candidate"])


def problems(db, world, d):
    """采纳前重新核对每一处出处。"""
    ev, bad = evidence_of(db, world, d["resource_id"], d["evidence"]), []
    for t in d["tags"]:
        if not t.get("watched"):
            b = next((b for b in d["blocks"] if b["id"] == t["block"]), None)
            e = check.cite(ev, t["segs"], t["quote"], least=2, among=ask.inside(ev, b) if b else None)
            if e:
                bad.append(f"{ask.nodes()[t['value']]['name'] if t['field'] == 'nodes' else t['value']}：{e}")
    return bad


def accept(world, rid, bulk=False, db=None):
    """采纳当前草稿。采纳后才能发布，此时学生端仍不变。"""
    if db is None:
        with DB() as db:
            return accept(world, rid, bulk, db)
    d = draft(db, world, rid, True)
    if bulk:
        c = newest(db, world, rid)
        if not c or c["status"] != "pending":
            raise Err("没有待核的候选")
        if d["level"] != "高":
            raise Err("只有高依据的候选可以批量采纳，请逐条打开")
        if d["edits"] or d["candidate"] != c["id"]:
            raise Err("已有修改中的草稿，请打开后采纳")
        if library.evidence(rid, world, run.extra(db))["sha"] != d["evidence"]:
            raise Err("内容已更新，请重新标注后再采纳")
    if not d["tags"] and not (d["none"] or d["blocks"]):
        raise Err("还没有任何标签")
    bad = problems(db, world, d)
    if bad:
        raise Err("；".join(bad[:4]))
    d["state"] = "accepted"
    put(db, world, d)
    mark(db, d, "revised" if d["edits"] else "adopted")
    db.revise(world, rid, "accept", {"bulk": bulk, "edits": d["edits"], "candidate": d["candidate"]})
    return d


def bulk(world, rids):
    """逐条判断，互不影响。"""
    out = []
    for r in dict.fromkeys(rids):
        try:
            library.get(r)
            accept(world, r, True)
            out.append({"resource_id": r, "ok": True})
        except Err as e:
            out.append({"resource_id": r, "ok": False, "why": str(e)})
    return out


def reject(world, rid, why):
    why = str(why or "").strip()
    if not why:
        raise Err("请写明拒绝的原因")
    with DB() as db:
        c, d = newest(db, world, rid), draft(db, world, rid)
        i = d["candidate"] if d else c and c["id"]
        if not i:
            raise Err("没有可以拒绝的候选")
        db.run("UPDATE tag_candidate SET status='rejected',why=? WHERE id=?", why, i)
        db.run("DELETE FROM tag_draft WHERE world=? AND resource=?", world, rid)
        db.revise(world, rid, "reject", {"candidate": i, "draft": d}, why)


def renew(world, rid):
    """用最新候选重新开始草稿。旧草稿存进历史。"""
    with DB() as db:
        c, d = newest(db, world, rid), draft(db, world, rid)
        if not c:
            raise Err("没有新的候选")
        n = from_candidate(candidate(db, c["id"]))
        put(db, world, n)
        db.run("UPDATE tag_candidate SET status='pending',why='' WHERE id=?", c["id"])
        db.revise(world, rid, "renew", {"from": d, "candidate": c["id"]}, "改用最新的候选")
        return n


def exempt(world, rid, on, why=""):
    library.get(rid)
    if on and not str(why).strip():
        raise Err("请写明为什么不需要标注")
    with DB() as db:
        db.note(world, f"exempt:{rid}", {"on": bool(on), "why": str(why).strip(), "at": time.time()})
        db.revise(world, rid, "exempt", {"on": bool(on)}, str(why).strip())


# ---------------------------------------------------------------- 发布
def compile(d, no, world, when=None):
    """由采纳的草稿生成给学生端用的版本。片段作为子记录随整讲一起发布。"""
    r, T = library.get(d["resource_id"]), d["tags"]
    pick = lambda L, f: list(dict.fromkeys(t["value"] for t in L if t["field"] == f))

    def nodes(L):
        out = {}
        for t in (t for t in L if t["field"] == "nodes"):
            out[t["value"]] = "主要讲" if "主要讲" in (t["role"], out.get(t["value"])) else "提到"
        return [{"id": i, "role": x} for i, x in out.items()]

    def proof(L):
        return [{"field": t["field"], "value": t["value"], "kind": "watched" if t.get("watched") else "title" if d["basis"] == "标题" else "quote", "text": t["quote"], "segs": t["segs"], "by": t["by"], **{k: t[k] for k in ("s", "e", "page", "role") if k in t}} for t in L]
    whole = [t for t in T if t["block"] is None]
    clips = []
    for b in d["blocks"]:
        L = [t for t in T if t["block"] == b["id"]]
        if b.get("clip"):
            clips.append({"resource_id": f"{r['resource_id']}#{b['id']}", "title": b["title"], "s": b["s"], "e": b["e"], "nodes": nodes(L), "topics": pick(L, "topics"), "fit": pick(L, "fit"), "evidence": proof(L)})
    return {"resource_id": r["resource_id"], "version": no, "world": world, "simulated": bool(d["simulated"]), "nodes": nodes(T), "topics": pick(T, "topics"), "fit": pick(whole, "fit"), "way": pick(whole, "way"), "evidence": proof(T), "clips": clips,
            "level": d["level"], "basis": d["basis"], "evidence_sha": d["evidence"], "candidate": d["candidate"], "vocab": d["vocab"], "editor": "教师", "checked": True, "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(when or time.time()))}


def scope_of(world, scope):
    if scope == "formal":
        if world == "sim":
            raise Err("模拟数据不能正式发布，只能发布到本场")
        return "formal"
    s = latest_session()
    if not s:
        raise Err("还没有开始演示。请先在学生端开始，或选择正式发布")
    return f"session:{s['session_id']}"


def publish(world, rid, scope):
    where = scope_of(world, scope)
    with DB() as db:
        d = draft(db, world, rid)
        if not d or d["state"] != "accepted":
            raise Err("请先采纳，再发布")
        L = versions(db, world, rid)
        no = max([v["version"] for v in L] + [0]) + 1
        v = compile(d, no, world)
        same = next((x for x in L if x.get("draft_sha") == sha([d["tags"], d["blocks"]])), None)
        if same:                                # 同一份稿子先发到本场、再正式发布，不另起版本
            key = same["key"]
        else:
            v["draft_sha"], key = sha([d["tags"], d["blocks"]]), f"{world}|{rid}|{no}"
            db.run("INSERT INTO tag_version VALUES(?,?,?,?,?,?,?)", key, world, rid, no, dump(v), sha(v), time.time())
            back = db.one("SELECT body FROM tag_version WHERE key=?", key)["body"]
            if back != json.loads(dump(v)) or compile(d, no, world)["nodes"] != back["nodes"]:
                raise Err("写入后读回的内容与批准的稿子不一致，没有发布")
        db.run("INSERT INTO tag_release(scope,resource,key,action,at) VALUES(?,?,?,?,?)", where, rid, key, "publish", time.time())
        db.revise(world, rid, "publish", {"key": key, "scope": where})
        return key


def restore(world, rid, key, scope):
    """恢复旧版只改变当前指向，不产生新版本，也不删除任何版本。key 为 None 时撤下。"""
    where = scope_of(world, scope)
    with DB() as db:
        if key is not None and version(db, key)["resource_id"] != rid:
            raise Err("版本与资源不符")
        if key and key.startswith("sim|") and where == "formal":
            raise Err("模拟数据不能正式发布，只能发布到本场")
        db.run("INSERT INTO tag_release(scope,resource,key,action,at) VALUES(?,?,?,?,?)", where, rid, key, "restore" if key else "withdraw", time.time())
        db.revise(world, rid, "restore" if key else "withdraw", {"key": key, "scope": where})


def student(session=None):
    """学生端的标签与可推荐的资源。版本有问题时不显示标签，不影响学习。"""
    tags, res, bad = {}, [], []
    with DB(look=True) as db:
        for rid, key in current(db, session).items():
            try:
                v = version(db, key)
            except Err as e:
                bad.append(str(e))
                continue
            r = library.library()[1].get(rid)
            if not r or r["medium"] in ("exam", "other"):
                continue                        # 真题入口不向学生开放
            tags[rid] = {k: v.get(k) for k in ("resource_id", "version", "nodes", "topics", "fit", "evidence", "level", "basis", "editor", "checked", "at", "simulated")}
            one = {k: r[k] for k in ("resource_id", "title", "original_title", "medium", "kind", "teacher", "school", "course", "url", "bvid", "episode", "seconds", "parent_id", "segment", "section", "pages") if r.get(k) is not None}
            res.append(one)
            for c in v.get("clips") or []:
                tags[c["resource_id"]] = {**{k: tags[rid][k] for k in ("version", "level", "basis", "editor", "checked", "at", "simulated")}, **c}
                res.append({**one, "resource_id": c["resource_id"], "title": c["title"], "kind": "视频片段", "parent_id": rid, "segment": [c["s"], c["e"]], "seconds": round(c["e"] - c["s"])})
    return tags, res, bad


def export():
    """把正式版本写进仓库文件，供没有本机记录的电脑使用。摘录每条不超过 40 字。"""
    with DB() as db:
        out = []
        for rid, key in sorted(formal(db).items()):
            v = json.loads(dump(version(db, key)))
            if key.startswith("real|") and v["editor"] == "教师" and not v["simulated"]:
                for e in v["evidence"] + [e for c in v["clips"] for e in c["evidence"]]:
                    e["text"] = e["text"] and e["text"][:40]
                out.append({**{k: x for k, x in v.items() if k != "candidate"}, "why": "随仓库提供的正式版本"})
    PUBLISHED.write_text(json.dumps({"note": "教师正式发布的标签。由 python -m guide.tag export 生成，不要手改。", "versions": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return len(out)
