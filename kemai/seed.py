"""沙箱初始化。asis = 逐步重放真实操作时间线；full = 在其上补齐运行所需数据（来源逐条标注）。"""
import json
import re

from . import corpus
from .bridge import import_cg, import_pg, import_qb, write_kg
from .db import Lab, SLOTS

TIMELINE = [("min-1.xlsx", "append"), ("neg1-6levels.xlsx", "append"), ("neg2-bad-kp.xlsx", "append"), ("neg3-bad-q.xlsx", "append"),
            ("neg4-same-level.xlsx", "append"), ("neg5-skip-level.xlsx", "append"), ("full-28.xlsx", "cover")]


def asis(lab=None):
    """重放 12-23/12-24 的真实操作：KG 写回 → 题库追加 → 7 次问题图谱导入。"""
    lab = lab or Lab()
    log = [("KG 写回", write_kg(lab, corpus.kg()))]
    log.append(("题库写回", import_qb(lab)))
    for f, mode in TIMELINE:
        log.append((f, import_pg(lab, corpus.pg_test(f), mode, rnd=f)))
    lab.set("preset", "asis")
    lab.commit()
    return lab, log


def attach_slides(lab):
    """真实课件 12 份，按知识点名称在页面文字中的出现自动挂接页段（挂接为本项目自主构造）。"""
    F = corpus.kg_flat()
    ids = lab.names(1)
    n = 0
    for stem, pages in corpus.slides().items():
        rid = lab.uid()
        lab.x("INSERT INTO resource VALUES(?,?,?,?,1,?)", rid, stem + ".pptx", "pptx", len(pages), "平台真实课件")
        for nm, k in F.items():
            if k["chapter"] != stem or nm not in ids:
                continue
            if k["depth"] == 0:
                lab.x("INSERT INTO resource_label VALUES(?,?)", rid, ids[nm])
                continue
            core = re.sub(r"（.*?）", "", nm)
            hit = [i for i, p in enumerate(pages, 1) if i > 1 and len(core) >= 2 and core in "".join(p)]
            if hit:
                lab.x("INSERT INTO resource_label VALUES(?,?)", rid, ids[nm])
                for a, b in _runs(hit):
                    lab.x("INSERT INTO section(resource_id,label_uid,start,end,name) VALUES(?,?,?,?,?)", rid, ids[nm], a, b, f"P{a}-P{b}")
                    n += 1
    return n


def _runs(xs):
    out = []
    for x in xs:
        if out and x == out[-1][1] + 1:
            out[-1][1] = x
        else:
            out.append([x, x])
    return out


def attach_textbook(lab):
    """教材按章作为文档资源；页段由星光知识点的真实引文段号换算到原书页码。"""
    ps, F, ids = corpus.paras(), corpus.kg_flat(), lab.names(1)
    chap = [s for s in corpus.sections() if s["level"] == 1]
    for s, ch in zip(chap, corpus.kg()["nodeList"]):
        rid = lab.uid()
        p0, p1 = int(ps[s["start"] - 1]["page"]), int(ps[s["end"] - 1]["page"])
        lab.x("INSERT INTO resource VALUES(?,?,?,?,1,?)", rid, f"教材 {s['title']}（原书 {p0}–{p1} 页）", "document", p1, "教材（引文换算）")
        lab.x("INSERT INTO resource_label VALUES(?,?)", rid, ids[ch["nodeName"]])
        for nm, k in F.items():
            if k["chapter"] != ch["nodeName"] or k["depth"] == 0:
                continue
            pg = sorted({int(ps[q["para"] - 1]["page"]) for q in k["sources"]})
            if pg:
                lab.x("INSERT INTO resource_label VALUES(?,?)", rid, ids[nm])
                for a, b in _runs(pg):
                    lab.x("INSERT INTO section(resource_id,label_uid,start,end,name) VALUES(?,?,?,?,?)", rid, ids[nm], a, b, f"P{a}-P{b}")


def derive_questions(lab):
    """把 176 道知识点应用层问题派生为简答题：题干/答案/知识点均为星光真实产物，「作为试题」是本项目构造。"""
    k, p = lab.names(1), lab.names(2)
    diff = {"一般": 1, "重点": 2, "难点": 3, "易错点": 3}
    n = 0
    for q in corpus.problems().values():
        if q["level"] != 3:
            continue
        i = lab.uid()
        lab.x("INSERT INTO question VALUES(?,?,?,?,?,?,?,?,?,?)", i, "简答题", q["name"], "[]", q["answer"], "", diff.get(q["keyPoint"], 2), 1.0, "20001", "问题图谱派生题")
        for nm in q["knowledge"]:
            lab.x("INSERT OR IGNORE INTO question_label VALUES(?,?)", i, k[nm])
        if q["name"] in p:
            lab.x("INSERT OR IGNORE INTO question_label VALUES(?,?)", i, p[q["name"]])
        n += 1
    return n


def full(lab=None):
    """教学运行版：274 题全量问题图谱 + 能力图谱 + 课件/教材资源 + 派生题 + 示例活动与学生。"""
    lab, log = asis(lab)
    log.append(("274 题覆盖导入", import_pg(lab, corpus.rows_pg(), "cover", rnd="全量274题")))
    log.append(("能力图谱", import_cg(lab)))
    attach_slides(lab)
    attach_textbook(lab)
    derive_questions(lab)
    for i, nm in enumerate(["示例学生甲", "示例学生乙", "示例学生丙"], 1):
        lab.x("INSERT INTO student VALUES(?,?,?)", f"s{i}", nm, "虚构")
    # 只给「图的遍历」与「深度优先搜索」发布活动，其余节点保持「有标签、无活动」，便于对照
    from .runtime import publish
    for nm in ("深度优先搜索", "图的遍历"):
        publish(lab, lab.names(1)[nm], "practiceArray")
    lab.set("preset", "full")
    lab.commit()
    return lab, log


def slot_uid(t):
    return SLOTS[t][2]


_ = json
