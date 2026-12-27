"""找讲解：在标题、转写、弹幕、评论、教材、图谱、真题里按秒定位。

弹幕当作“学习者留下的索引”用：大多数分P没有转写，但同学在听到某处时会就地提问，
所以一段时间内同时出现查询词的弹幕，往往意味着老师正在讲它。
"""
import json
import math
import re
import sqlite3
from functools import lru_cache

from kemai import corpus
from kemai.config import DERIVED

DB = DERIVED.parent / "study/index.db"
WIN = 60            # 弹幕聚合窗口（秒）
LEAD = 20           # 弹幕通常晚于讲解，起播点提前量；依据见 docs/v1.1/02
SAY = {"996的全栈ROOT": "小码哥（恋上数据结构，搬运）", "老网恋教父了（搬运）": "邓俊辉（清华）", "平凡走向不凡（搬运）": "陈越（浙大）", "87师兄（搬运合集）": "王卓（搬运）"}
STOP = set("的 了 是 吗 呢 么 什么 怎么 怎样 如何 为什么 为啥 一个 这个 那个 有没有 可以 能够 能 不能 是不是 到底 请问 哪些 哪里 多少 我 老师 讲 讲解 视频 区别 关系 和 与 在 时候 理解 不懂 不会 还是 如果 那么 需要 应该 会 要 都 就 也 不 有 又 吧 啊 到 从 把 被 对 上 下 中 里 个 种 几 只 才 再 或 而 但 所以 因为 必须 一定 最".split())
SYN = {"节点": "结点", "b树": "B树", "B-树": "B树", "b-树": "B树", "B－树": "B树", "b+树": "B+树", "散列": "哈希", "hash": "哈希", "关键码": "关键字", "先序": "前序", "先根": "前序", "堆栈": "栈", "4阶": "四阶", "3阶": "三阶", "5阶": "五阶"}
ALT = {"结点": ["结点", "节点"], "B树": ["B树", "b树", "B-树", "b-树", "B数", "b数"], "B+树": ["B+树", "b+树", "b加树", "B加树", "b加数"], "哈希": ["哈希", "散列", "hash"], "前序": ["前序", "先序"], "四阶": ["四阶", "4阶"], "三阶": ["三阶", "3阶"], "五阶": ["五阶", "5阶"], "关键字": ["关键字", "关键码"]}


@lru_cache(1)
def con():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def q(sql, *a):
    return [dict(r) for r in con().execute(sql, a)]


def who(t):
    return SAY.get(t, t)


@lru_cache(1)
def eps():
    return {r["id"]: r for r in q("SELECT * FROM ep")}


def ep_at(bv, p):
    r = q("SELECT * FROM ep WHERE bv=? AND p=?", bv, p)
    return r[0] if r else None


@lru_cache(1)
def vocab():
    v = {n for n in corpus.kg_flat() if 2 <= len(n) <= 10}
    v |= set("分裂 合并 上溢 下溢 半满 向上取整 失败结点 叶子结点 根结点 关键字 分支 子树 高度 层数 卡特兰 形态 磁盘 索引 四阶 三阶 五阶 阶 B树 B+树 红黑树 AVL 旋转 堆 栈 队列 链表 头结点 头指针 循环 递归 复杂度 哈希 冲突 装填因子 前序 中序 后序 层序 线索 哈夫曼 拓扑排序 关键路径 最短路径 生成树 邻接表 邻接矩阵 稳定性 快速排序 归并排序 堆排序 希尔排序 基数排序 插入 删除 查找 计数 不同 二叉排序树 二叉树 平衡 kmp next 兄弟 借 稀疏矩阵 广义表".split())
    return sorted(v, key=len, reverse=True)


def terms(text):
    """查询 → 检索词。先取领域词（长词优先），剩余部分按连续汉字切出短片段。"""
    t = text.strip()
    for a, b in SYN.items():
        t = t.replace(a, b)
    out, rest = [], t
    for w in vocab():
        if w in rest:
            out.append(w)
            rest = rest.replace(w, "|")
    for w in STOP:
        if len(w) > 1:
            rest = rest.replace(w, "|")
    for frag in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9+]{2,}", rest):
        frag = frag.strip("".join(w for w in STOP if len(w) == 1))
        out += [frag] if 2 <= len(frag) <= 4 else [frag[i:i + 2] for i in range(0, len(frag) - 1, 2)] if frag else []
    return list(dict.fromkeys(out))[:8] or [text.strip()[:20]]


def _like(col, w):
    a = ALT.get(w, [w])
    return "(" + " OR ".join(f"{col} LIKE ?" for _ in a) + ")", [f"%{x}%" for x in a]


def _hits(table, ts, extra=""):
    """每个词的命中行；词越罕见权重越大。"""
    n = con().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    rows, w = {}, {}
    for t in ts:
        c, a = _like("text", t)
        R = con().execute(f"SELECT rowid rid,* FROM {table} WHERE {c} {extra}", a).fetchall()
        w[t] = math.log(1 + n / (1 + len(R)))
        for r in R:
            rows.setdefault(r["rid"], [dict(r), set()])[1].add(t)
    return list(rows.values()), w


def _title(e, ts):
    s = (e["part"] or "") + "｜" + (e["video"] if e["np"] == 1 else "")
    return {t for t in ts if any(x.lower() in s.lower() for x in ALT.get(t, [t]))}


def windows(ts, use=("tr", "dm")):
    """按分P×时间窗聚合。返回 {(ep,窗号): {score, tr, dm, terms}}"""
    W = {}
    for tb in use:
        rows, w = _hits(tb, ts)
        for r, hit in rows:
            s = int(r["s"])
            k = (r["ep"], s // WIN)
            x = W.setdefault(k, {"tr": [], "dm": [], "t": {}, "s": s})
            x[tb].append((len(hit), s, r["text"], hit))
            for t in hit:
                x["t"][t] = max(x["t"].get(t, 0), w[t])
    return W


def search(text, limit=8, ts=None):
    ts = ts or terms(text)
    W, E, best = windows(ts), eps(), {}
    for (ep, b), x in W.items():
        e = E[ep]
        tl = _title(e, ts)
        co = sum(x["t"].values())
        line = max(sum(x["t"][t] for t in hit) * (1 + .25 * n) for n, _, _, hit in x["tr"] + x["dm"])     # 同一句里同时出现的词
        sc = line + .35 * co + .8 * math.log1p(len(x["dm"])) + (2.5 if x["tr"] else 0) + 1.2 * sum(x["t"].get(t, 3) for t in tl)
        if ep not in best or sc > best[ep][0]:
            best[ep] = (sc, b, x, tl)
    out = []
    for ep, (sc, b, x, tl) in sorted(best.items(), key=lambda t: -t[1][0])[:limit * 4]:
        if len(x["t"]) < min(2, len(ts)) and not tl:
            continue
        e = E[ep]
        tr, dm = sorted(x["tr"], key=lambda r: (-r[0], r[1])), sorted(x["dm"], key=lambda r: (-r[0], r[1]))
        at = int(tr[0][1]) if tr else max(0, min(r[1] for r in dm[:3]) - LEAD)
        out.append({"ep": ep, "bv": e["bv"], "p": e["p"], "np": e["np"], "part": e["part"], "video": e["video"], "dur": e["dur"], "teacher": who(e["teacher"]), "at": at, "score": round(sc, 1),
                    "by": "转写" if tr else "弹幕", "quote": _snip(tr[0][2], tr[0][3]) if tr else None, "dm": [{"s": r[1], "text": r[2]} for r in dm[:4]], "terms": sorted(x["t"]), "title_hit": sorted(tl)})
        if len(out) >= limit:
            break
    return {"terms": ts, "rows": out}


def _snip(text, hit, n=46):
    i = min([text.find(x) for t in hit for x in ALT.get(t, [t]) if x in text] or [0])
    a = max(0, i - n // 2)
    return ("…" if a else "") + text[a:a + n * 2] + ("…" if a + n * 2 < len(text) else "")


TEX = {r"\lceil": "⌈", r"\rceil": "⌉", r"\lfloor": "⌊", r"\rfloor": "⌋", r"\leqslant": "≤", r"\geqslant": "≥", r"\leq": "≤", r"\geq": "≥", r"\cdots": "…", r"\dots": "…", r"\times": "×", r"\cdot": "·", r"\sum": "Σ", r"\quad": " ", r"\eta": "n", r"\*": "*", "$": ""}


def tidy(s):
    """教材文本来自公式识别，去掉常见的排版命令，便于阅读。"""
    s = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", s)
    for a, b in TEX.items():
        s = s.replace(a, b)
    s = re.sub(r"\s*([_^])\s*\{([^{}]*)\}", lambda m: m[1] + (m[2].replace(" ", "") if len(m[2].replace(" ", "")) == 1 else "(" + m[2].replace(" ", "") + ")"), s)
    return re.sub(r"\\(?:mathbf|left|right|begin|end|array|mathrm)\b|\\[{}]", "", s)


@lru_cache(1)
def paras():
    return [{**p, "text": tidy(p["text"])} for p in corpus.paras()]


def book(text, limit=5, ts=None):
    ts = ts or terms(text)
    P = paras()
    A = {t: [x if t != "B树" else x for x in ALT.get(t, [t])] for t in ts}
    df = {t: 1 + sum(any(x in p["text"] for x in a) for p in P) for t, a in A.items()}
    R = []
    for i, p in enumerate(P):
        hit = [t for t, a in A.items() if any(x in p["text"] for x in a)]
        if hit and len(p["text"]) > 12:
            R.append((sum(math.log(len(P) / df[t]) for t in hit) * (1 + .3 * len(hit)), i, hit))
    R.sort(key=lambda r: (-r[0], r[1]))
    return [{"para": i, "page": P[i]["page"], "h": P[i].get("h"), "text": _snip(P[i]["text"], h, 90)} for _, i, h in R[:limit]]


def comments(ts, limit=4):
    rows, w = _hits("cm", ts)
    rows.sort(key=lambda r: -(sum(w[t] for t in r[1]) * (1 + .3 * len(r[1])) + .5 * math.log1p(r[0]["likes"] or 0)))
    v = {r["bv"]: r for r in q("SELECT bv,video,teacher FROM ep GROUP BY bv")}
    return [{"bv": r["bv"], "likes": r["likes"], "text": _snip(r["text"], h, 70), "teacher": who(v[r["bv"]]["teacher"])} for r, h in rows[:limit] if len(h) >= min(2, len(ts))]


def questions_like(text, limit=6, ts=None, ep=None):
    """弹幕里与此最像的真实疑问。"""
    ts = ts or terms(text)
    rows, w = _hits("dm", ts)
    ask = re.compile(r"[?？]|吗|为什么|为啥|怎么|是不是|不懂|区别")
    rows = [(sum(w[t] for t in h) * (1 + .4 * len(h)) / (1 + len(r["text"]) / 60), r) for r, h in rows if ask.search(r["text"]) and len(h) >= min(2, len(ts))]
    rows.sort(key=lambda x: -x[0])
    E = eps()
    return [{"text": r["text"], "s": r["s"], "bv": E[r["ep"]]["bv"], "p": E[r["ep"]]["p"], "teacher": who(E[r["ep"]]["teacher"]), "part": E[r["ep"]]["part"]} for _, r in rows[:limit]]


def counts():
    return json.loads(q("SELECT v FROM meta WHERE k='counts'")[0]["v"])
