"""生成规划用的资源清单（需要本机的 data/study/index.db），并冻结输入。只在开发期使用。

  python tools/build_plan_input.py resources     重新生成 data/guide/plan/resources.json
  python tools/build_plan_input.py freeze 1      由课程数据、案例和资源清单冻结 input-1
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guide import data  # noqa: E402
from guide.plan import inputs  # noqa: E402

LIST = inputs.BASE / "resources.json"
WZ = {1: "1", 2: "2", 3: "3", 5: "6", 6: "7", 7: "9", 8: "10"}     # 王卓课程的章 → 教材的章；第 4 章含串、数组和广义表，按节区分
# 本机索引缺第 123 讲。标题与时长取自同一索引中另一份同课合集，其前后三讲的时长与原课一致
MISSING = {(10, 12): ("6.5图的遍历2--深度优先搜索遍历实现--邻接矩阵上的遍历算法", 703)}


def videos():
    c, L, seen = sqlite3.connect(f"file:{data.ROOT / 'data/study/index.db'}?mode=ro", uri=True), [], set()
    for t, d in c.execute("SELECT part,dur FROM ep WHERE teacher LIKE '%王卓%'"):
        m = re.match(r"视频--第0?(\d+)周0?([a-z]|\d+)--(.*)", t)
        k = int(m[1]), ord(m[2]) - 96 if m[2].isalpha() else int(m[2])
        seen.add(k)
        L.append((*k, m[3].strip(), d))          # 第 7 周有两讲同为 10 号，用标题中的节号排先后
    assert not set(MISSING) & seen
    L += [(*k, *v) for k, v in MISSING.items()]
    out, last = [], 1
    for i, (_, _, t, d) in enumerate(sorted(L), 1):
        m = re.search(r"(?<!\d)([1-8])\.(\d)", t)
        if m:
            last = int(m[1])
            ch = ("5" if m[2] in "45" else "4") if last == 4 else WZ[last]
        else:
            ch = "4" if last == 4 else WZ[last]
        out.append({"id": f"wz-ds/ep{i}", "title": re.sub(r"\s*-{1,2}\s*", " · ", t), "kind": "视频", "chapter": ch, "pages": None, "seconds": d})
    assert len(out) == 173
    return out


def sections(G):
    S = sorted((s for s in G["sections"]), key=lambda s: (s["pdf"], [int(x) for x in s["id"].split(".")]))
    top, out = {s["id"]: s["id"].split(".")[0] for s in S}, []
    for i, s in enumerate(S):
        if s["level"] == 1:
            continue
        nxt = next((x for x in S[i + 1:] if not x["id"].startswith(s["id"] + ".")), None)
        out.append({"id": f"bk/{s['id']}", "title": f"{s['id']} {inputs.clean(s['title'])}", "kind": "教材小节", "chapter": top[s["id"]], "pages": [s["printed"], max(s["printed"], nxt["printed"] if nxt else s["printed"])], "seconds": None})
    return out


if __name__ == "__main__":
    G = inputs.read(data.GRAPH)
    if sys.argv[1:] == ["resources"]:
        R = sections(G) + videos()
        LIST.write_text(inputs.dump({"note": "全课程资源清单：教材各小节与王卓《数据结构与算法基础》全部 173 讲。只有编号、标题、类型、所属章、页码或时长；不含标签、推荐语和关联知识点。王卓课程没有动态存储管理、外部排序和文件三章。第 123 讲在本机索引中缺失，标题与时长取自同课的另一份合集。", "resources": R}), encoding="utf-8", newline="\n")
        print(len(R))
    elif sys.argv[1:2] == ["freeze"]:
        s = inputs.snapshot(G, inputs.read(data.ROOT / "data/guide/case.json"), inputs.read(LIST)["resources"])
        print(json.dumps(inputs.freeze(s, inputs.BASE / f"input-{sys.argv[2]}"), ensure_ascii=False, indent=1))
    else:
        sys.exit(__doc__)
