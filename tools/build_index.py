#!/usr/bin/env python3
"""从移交包构建学习台的只读索引 data/study/index.db。
用法：python tools/build_index.py <移交包目录>
日常使用不需要运行本脚本；索引已随包附带。弹幕只保留正文与时间点，不带发送者标识。"""
import csv, json, re, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kemai import corpus  # noqa: E402

P, OUT = Path(sys.argv[1]), ROOT / "data/study/index.db"
rd = lambda f: list(csv.DictReader(open(P / f, encoding="utf-8-sig")))
num = lambda x: int(float(x)) if x not in (None, "") else None
CJK = re.compile(r"[\u4e00-\u9fff]")
ASK = re.compile(r"[?？]|吗|为什么|为啥|怎么|啥意思|是不是|不懂|不理解|没懂|没听懂|区别|难道|应该|因为|所以|其实|不是|相当于|注意|讲错|错了|不对|举例|比如|例如|真题|\d{2}年")
NOISE = re.compile(r"打卡|哈哈|三连|投币|up主|我爱|老师好|考研加油|上岸|前方高能|弹幕|火钳|666|[a-zA-Z]{12,}")


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.unlink(missing_ok=True)
    src = sqlite3.connect(f"file:{P / 'data/sqlite/bilibili_ds_research.sqlite'}?mode=ro", uri=True)
    db = sqlite3.connect(OUT)
    db.executescript("""PRAGMA journal_mode=OFF;PRAGMA synchronous=OFF;
    CREATE TABLE ep(id INTEGER PRIMARY KEY,bv TEXT,p INT,part TEXT,dur INT,teacher TEXT,video TEXT,cat TEXT,np INT);
    CREATE TABLE tr(ep INT,s REAL,e REAL,text TEXT);
    CREATE TABLE dm(ep INT,s INT,text TEXT);
    CREATE TABLE cm(bv TEXT,likes INT,text TEXT);
    CREATE TABLE watch(bv TEXT,p INT,sec INT,dur INT,at TEXT,title TEXT,teacher TEXT,kind TEXT);
    CREATE TABLE exam(id TEXT PRIMARY KEY,year INT,type TEXT,score TEXT,kp TEXT,kp2 TEXT,sec TEXT,secname TEXT,ability TEXT,stem TEXT,sub TEXT,answer TEXT);
    CREATE TABLE tpref(teacher TEXT PRIMARY KEY,score REAL,note TEXT);
    CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT);""")
    course = {r[0]: r for r in src.execute("SELECT course_id,instructor_display,category,title FROM courses")}
    teach = {r[0]: r[1] for r in src.execute("SELECT course_id,(SELECT name FROM instructors i WHERE i.instructor_id=c.instructor_id) FROM courses c")}
    vid = {r[0]: r for r in src.execute("SELECT video_id,course_id,title,n_pages FROM videos")}
    ep = {}
    for i, (bv, p, part, dur) in enumerate(src.execute("SELECT video_id,page,part,duration_sec FROM episodes ORDER BY video_id,page"), 1):
        v = vid[bv]
        ep[bv, p] = i
        db.execute("INSERT INTO ep VALUES(?,?,?,?,?,?,?,?,?)", (i, bv, p, part, dur, teach.get(v[1]) or course[v[1]][1], v[2], course[v[1]][2], v[3]))
    for x in rd("data/derived/transcript_index_all_133.csv"):
        k = ep.get((x["verified_video_id"], int(x["verified_page"])))
        if k is None:
            print("转写无对应分P，跳过", x["name"]); continue
        db.executemany("INSERT INTO tr VALUES(?,?,?,?)", [(k, s["start"], s["end"], s["text"]) for s in json.load(open(P / x["package_dir"] / (x["name"] + ".json"), encoding="utf-8"))["segments"]])
    # 领域词：图谱节点名 + 同义词 + 常用说法
    dom = {n for n in corpus.kg_flat() if 2 <= len(n) <= 8}
    dom |= set("结点 节点 关键字 分支 子树 叶子 指针 链表 数组 队列 循环 递归 复杂度 遍历 排序 查找 哈希 散列 出栈 入栈 栈顶 平衡 旋转 分裂 合并 删除 插入 下标 单链 双链 头插 尾插 前驱 后继 先序 中序 后序 层序 线索 哈夫曼 拓扑 关键路径 最短路径 生成树 邻接 顶点 递推 卡特兰 公式 向上取整 失败 next kmp KMP 模式串 主串 度为 阶".split())
    drx = re.compile("|".join(sorted(map(re.escape, dom), key=len, reverse=True)))
    seen, n, keep = set(), 0, []
    for bv, p, s, t in src.execute("SELECT video_id,page,sec,text FROM danmaku"):
        n += 1
        t = t.strip()
        z = len(CJK.findall(t))
        if z < 5 or len(set(t)) < 6 or len(t) > 120 or NOISE.search(t):
            continue
        d, a = drx.search(t), ASK.search(t)
        if not (d and (a or z >= 7) or a and z >= 11):
            continue
        k = (bv, p, t)
        if k in seen or (bv, p) not in ep:
            continue
        seen.add(k)
        keep.append((ep[bv, p], int(s), t))
    keep.sort()
    db.executemany("INSERT INTO dm VALUES(?,?,?)", keep)
    cm = {(b, m.strip()): l for b, l, m in src.execute("SELECT video_id,like_count,message FROM comments WHERE message IS NOT NULL") if len(CJK.findall(m)) >= 12 and drx.search(m)}
    db.executemany("INSERT INTO cm VALUES(?,?,?)", [(b, l, m[:600]) for (b, m), l in cm.items()])
    for r in rd("data/derived/watch_history_bilibili_114_mapped.csv"):
        db.execute("INSERT INTO watch VALUES(?,?,?,?,?,?,?,?)", (r["bvid_derived_from_aid"] or r["aid_matched_video_id"], num(r["mapped_page"]), num(r["progress_sec"]), num(r["duration_sec_reported_d"]), r["view_at_gmt8"], r["title"], r["author_name"], "B站播放记录（退出位置）"))
    for r in rd("data/derived/chrome_bv_visits_62.csv"):
        for p in [int(x) for x in re.findall(r"\d+", r["pages_visited"] or "")] or [None]:
            db.execute("INSERT INTO watch VALUES(?,?,?,?,?,?,?,?)", (r["video_id"], p, None, None, r["last_visit"], r["title"], r["owner_name"], "浏览器访问（无进度）"))
    for r in rd("data/external_ref/408/DS真题索引.csv"):
        db.execute("INSERT OR REPLACE INTO exam VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (r["题号"], int(r["年份"]), r["题型"], r["分值"], r["v3.1主知识点"], r["v3.1关联知识点"], r["教材节号"], r["教材节名"], r["能力标签(v3.1)"], r["题干摘要"], r["小问"], r["答案"]))
    db.execute("UPDATE exam SET stem='给 7 个不同的关键字，能够构成的不同 4 阶 B 树的个数是（A.7　B.8　C.9　D.10）',answer='C' WHERE id='2025-Q008'")
    j = json.load(open(P / "data/derived/r5_method_A_B_C_vectors.json", encoding="utf-8"))
    db.execute("INSERT INTO tpref VALUES('蓝不过海呀',35,'你本人确认喜欢的教师')")
    for it in j["method_C"]["items"]:
        db.execute("INSERT OR IGNORE INTO tpref VALUES(?,?,?)", (it["name"], sum(it["vector"]), it["evidence"]))
    c = lambda t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    m = {t: c(t) for t in ("ep", "tr", "dm", "cm", "watch", "exam")}
    m.update(dm_raw=n, tr_ep=db.execute("SELECT COUNT(DISTINCT ep) FROM tr").fetchone()[0], dm_ep=db.execute("SELECT COUNT(DISTINCT ep) FROM dm").fetchone()[0])
    db.execute("INSERT INTO meta VALUES('counts',?)", (json.dumps(m),))
    db.execute("CREATE INDEX i1 ON dm(ep)"); db.execute("CREATE INDEX i2 ON tr(ep)"); db.commit(); db.execute("VACUUM"); db.close()
    print(m, OUT.stat().st_size >> 20, "MB")


main()
