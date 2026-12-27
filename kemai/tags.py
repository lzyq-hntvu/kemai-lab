"""统一标签层：资源、题目与图谱节点之间的唯一业务纽带。"""
import difflib
import json

from .config import I, N, R
from .db import Trace

CAT = {1: "知识点", 2: "问题点", 3: "能力点", 90: "其他标签"}


def qrow(lab, r):
    r = dict(r)
    r["options"] = json.loads(r["options"] or "[]")
    r["labels"] = lab.q("SELECT l.uid,l.type,l.name,l.is_free, EXISTS(SELECT 1 FROM node n WHERE n.node_id=l.uid) live FROM question_label q JOIN label l ON l.uid=q.label_uid WHERE q.question_id=? ORDER BY l.type", r["id"])
    return r


def tag_detail(lab, uid):
    """仿 tagDetail(labelUid, uid)。"""
    tr = Trace("标签详情 tagDetail")
    l = lab.one("SELECT * FROM label WHERE uid=?", uid)
    if not l:
        return {"found": False, "trace": tr.add(R, "标签表中无此 uid").out()}
    qs = [qrow(lab, r) for r in lab.q("SELECT q.* FROM question q JOIN question_label b ON b.question_id=q.id WHERE b.label_uid=? ORDER BY q.origin,q.rowid", uid)]
    rs = lab.q("SELECT r.* FROM resource r JOIN resource_label b ON b.resource_id=r.id WHERE b.label_uid=?", uid)
    for r in rs:
        r["sections"] = lab.q("SELECT id,start,end,name FROM section WHERE resource_id=? AND label_uid=? ORDER BY start", r["id"], uid)
    node = lab.one("SELECT * FROM node WHERE node_id=?", uid)
    tr.add(R, f"按 label.uid = {uid[:8]}… 查绑定表：题目 {len(qs)}、资源 {len(rs)}。全程未访问 edge 表", "tagdetail_probe2.json")
    if not node and not l["is_free"]:
        tr.add(I, "图谱中已无对应节点：孤儿标签。标签与绑定仍可查到（原平台旧 uid 是否仍返回 200 未知）", "U12")
    return {"found": True, "label": l, "orphan": not node and not l["is_free"], "questions": qs, "resources": rs, "trace": tr.out()}


def filter_questions(lab, typ, uid=None):
    """题库的标签模式。uid=None 全部；'0' 未关联该类图谱节点。"""
    tr = Trace(f"题库筛选（{CAT[typ]}模式）")
    if uid == "0":
        rows = lab.q("SELECT * FROM question q WHERE NOT EXISTS(SELECT 1 FROM question_label b JOIN label l ON l.uid=b.label_uid WHERE b.question_id=q.id AND l.type=?)", typ)
        tr.add(R, "labelDetailUid = 0：未关联该类图谱节点的题目", "docs/01 §5.3")
    elif uid:
        rows = lab.q("SELECT q.* FROM question q JOIN question_label b ON b.question_id=q.id WHERE b.label_uid=?", uid)
        tr.add(R, "labelFilter 精确匹配单个 labelDetailUid；不沿包含关系取子节点", "docs/01 §5.3；子树不展开为代码级推断")
    else:
        rows = lab.q("SELECT * FROM question")
    return {"questions": [qrow(lab, r) for r in rows], "trace": tr.out()}


def append_labels(lab, qids, uids):
    if len(qids) > 200:
        raise ValueError("QUESTION_LABEL_BATCH_LIMIT：单次最多支持 200 道题目，请分批操作")
    if len(uids) > 50:
        raise ValueError("QUESTION_LABEL_DETAIL_LIMIT：标签明细合计最多 50 个")
    add = 0
    for q in qids:
        for u in uids:
            add += lab.x("INSERT OR IGNORE INTO question_label SELECT ?,uid FROM label WHERE uid=?", q, u).rowcount
    lab.commit()
    return {"addedCount": add, "skippedCount": len(qids) * len(uids) - add,
            "trace": Trace("批量追加题目标签").add(I, f"追加 {add} 条绑定，已有的跳过；不清空旧标签", "代码摘录 12（B 级，未在线执行）").out()}


def unbind_question(lab, qid, uid):
    n = lab.x("DELETE FROM question_label WHERE question_id=? AND label_uid=?", qid, uid).rowcount
    lab.commit()
    return {"removed": n, "trace": Trace("仅解除题目与该标签的绑定").add(N, "原平台节点面板只有「删除题目」，这里补上安全的「移除」", "docs/01 §5.3").out()}


def delete_question(lab, qid):
    tr = Trace("删除题目（bathDeleteQuestions）")
    uids = lab.q("SELECT l.name FROM question_label b JOIN label l ON l.uid=b.label_uid WHERE question_id=?", qid)
    lab.x("DELETE FROM question WHERE id=?", qid)
    lab.x("DELETE FROM question_label WHERE question_id=?", qid)
    n = 0
    for a in lab.q("SELECT id,question_ids FROM activity"):
        ids = json.loads(a["question_ids"] or "[]")
        if qid in ids:
            lab.x("UPDATE activity SET question_ids=? WHERE id=?", json.dumps([i for i in ids if i != qid]), a["id"])
            n += 1
    lab.commit()
    tr.add(I, f"题目本体被删除，并从 {len(uids)} 个标签（{'、'.join(u['name'] for u in uids)}）和 {n} 个活动中一并消失", "官方提示文案；代码摘录 13（未在线执行）")
    return {"labels": len(uids), "activities": n, "trace": tr.out()}


def unbind_resource(lab, rid, uid):
    lab.x("DELETE FROM resource_label WHERE resource_id=? AND label_uid=?", rid, uid)
    lab.x("DELETE FROM section WHERE resource_id=? AND label_uid=?", rid, uid)
    lab.commit()
    return {"ok": True, "trace": Trace("移除资源（unbindResource）").add(I, "只解除绑定，资源文件保留——与「删除题目」不对称", "docs/01 §5.3（代码级）").out()}


def bind_resource(lab, rid, uid):
    lab.x("INSERT OR IGNORE INTO resource_label VALUES(?,?)", rid, uid)
    lab.commit()
    return {"ok": True, "trace": Trace("资源挂标签").add(I, "写入 (resource, label) 绑定；此时粒度为整份文件", "getKnowSegment 四类标签组").out()}


def save_sections(lab, rid, uid, secs):
    """仿 saveSection：按「资源 × 标签」整体覆盖片段。"""
    r = lab.one("SELECT * FROM resource WHERE id=?", rid)
    clean = []
    for a, b in secs:
        a, b = sorted((int(a), int(b)))
        if a < 1 or (r["pages"] and b > r["pages"]):
            raise ValueError(f"页码不得超出 1–{r['pages']}")
        clean.append((a, b))
    if len(clean) > 50:
        raise ValueError("单个资源片段总数不得超过 50")
    lab.x("INSERT OR IGNORE INTO resource_label VALUES(?,?)", rid, uid)
    lab.x("DELETE FROM section WHERE resource_id=? AND label_uid=?", rid, uid)
    for a, b in clean:
        lab.x("INSERT INTO section(resource_id,label_uid,start,end,name) VALUES(?,?,?,?,?)", rid, uid, a, b, f"P{a}-P{b}")
    lab.commit()
    return {"ok": True, "trace": Trace("保存片段 saveSection").add(I, f"整体覆盖该资源在此标签下的片段（{len(clean)} 段）；起止颠倒自动交换；不同标签的片段允许重叠", "segment_module_excerpt.js（代码级）").out()}


def open_resource(lab, rid, uid, mode="baseline"):
    """从标签详情/图谱节点点开资源。"""
    r = lab.one("SELECT * FROM resource WHERE id=?", rid)
    secs = lab.q("SELECT start,end,name FROM section WHERE resource_id=? AND label_uid=? ORDER BY start", rid, uid)
    tr = Trace("打开资源")
    if mode == "baseline":
        tr.add(I, "跳转地址只带 resourceId，片段名仅作文字展示 → 从第 1 页打开", "代码摘录 17：window.open('/z-resource/preview?resourceId=…')")
        url, page = f"/z-resource/preview?resourceId={rid[:8]}…", 1
    else:
        page = secs[0]["start"] if secs else 1
        tr.add(N, f"把首个片段的起点写入跳转参数 → 直达第 {page} 页", "")
        url = f"/z-resource/preview?resourceId={rid[:8]}…&startPos={page}"
    text = None
    if r["type"] == "pptx":
        from . import corpus
        text = corpus.slides()[r["name"][:-5]]
    elif r["origin"].startswith("教材"):
        from . import corpus
        text = {}
        for i, p in enumerate(corpus.paras(), 1):
            if 215 <= i < 3895 and p["page"] == str(page) and p["text"].strip():
                text.setdefault("page", []).append(p["text"])
    return {"resource": r, "sections": secs, "url": url, "page": page, "text": text, "trace": tr.out()}


def smart_match(lab):
    """仿 /tag/smartMatch：游离标签名称 ↔ 图谱标签名称的字符串相似度。"""
    tr = Trace("智能匹配标签 smartMatch")
    names = {r["name"]: r["uid"] for r in lab.q("SELECT l.uid,l.name FROM label l JOIN node n ON n.node_id=l.uid WHERE l.type=1")}
    import re
    out = []
    for f in lab.q("SELECT uid,name,(SELECT COUNT(*) FROM question_label b WHERE b.label_uid=label.uid) n FROM label WHERE is_free=1"):
        best = lambda s: max(((difflib.SequenceMatcher(None, s, k).ratio(), k) for k in names), default=(0, ""))
        s1, k1 = best(f["name"])
        s2, k2 = best(re.sub(r"^\d+\.\d+\s*", "", f["name"]))
        g = lambda s: "高" if s >= .9 else "中" if s >= .6 else "无"
        out.append({"free": f["name"], "n": f["n"], "raw": [k1, round(s1, 2), g(s1)], "clean": [k2, round(s2, 2), g(s2)]})
    tr.add(I, "逐对计算名称相似度并分档：≥90% 高、60–89% 中、其余无。相似度公式为本项目选用（difflib），原平台公式未知；该功能不读正文", "docs/02 §4.8")
    tr.add(N, "对照列：先去掉「7.3 」这类节号再匹配", "")
    return {"rows": out, "trace": tr.out()}


def orphans(lab):
    return lab.q("""SELECT l.uid,l.type,l.name,l.round,
        (SELECT COUNT(*) FROM question_label b WHERE b.label_uid=l.uid) nq,
        (SELECT COUNT(*) FROM resource_label b WHERE b.label_uid=l.uid) nr
        FROM label l WHERE is_free=0 AND NOT EXISTS(SELECT 1 FROM node n WHERE n.node_id=l.uid) ORDER BY nq+nr DESC, l.type""")
