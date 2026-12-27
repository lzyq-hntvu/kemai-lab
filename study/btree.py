"""B 树形态引擎：枚举、校验、误解诊断、出题。形态写作 (关键字数, (子形态, …))，叶结点的子形态为空。

高度按 408 口径，只数含关键字的结点层；严蔚敏教材把失败结点也画作一层，因此同一棵树教材里的深度多 1。
"""
import bisect
import math
import random
from functools import lru_cache

low = lambda m: math.ceil(m / 2) - 1        # 非根结点关键字下限


# ---------------------------------------------------------------- 枚举（规则可逐条改动）
def shapes(n, m, *, lo=None, hi=None, root_lo=1, level=True, max_h=None):
    """n 个关键字的全部 m 阶 B 树形态。命名参数用于故意改动某条规则。"""
    lo, hi = low(m) if lo is None else lo, m - 1 if hi is None else hi
    if n < 1:
        return []

    @lru_cache(None)
    def node(n, h, root):               # 高度恰为 h
        a = root_lo if root else max(1, lo)
        if h == 1:
            return [(n, ())] if a <= n <= hi else []
        return [(k, c) for k in range(a, min(hi, n) + 1) for c in kids(n - k, k + 1, h - 1)]

    @lru_cache(None)
    def kids(n, c, h):
        if c == 0:
            return [()] if n == 0 else []
        return [(x,) + r for i in range(1, n - c + 2) for x in node(i, h, False) for r in kids(n - i, c - 1, h)]

    @lru_cache(None)
    def loose(n, root):                 # 不要求叶子同层：每个结点要么没有孩子，要么 k+1 个非空孩子
        a = root_lo if root else max(1, lo)
        return ([(n, ())] if a <= n <= hi else []) + [(k, c) for k in range(a, min(hi, n) + 1) for c in lk(n - k, k + 1)]

    @lru_cache(None)
    def lk(n, c):
        if c == 0:
            return [()] if n == 0 else []
        return [(x,) + r for i in range(1, n - c + 2) for x in loose(i, False) for r in lk(n - i, c - 1)]
    if not level:
        return loose(n, True)
    return [s for h in range(1, (max_h or n) + 1) for s in node(n, h, True)]


height = lambda s: 1 + (height(s[1][0]) if s[1] else 0)
nodes = lambda s: 1 + sum(map(nodes, s[1]))
keys = lambda s: s[0] + sum(map(keys, s[1]))
flat = lambda s: (s[0], tuple(sorted(map(flat, s[1]))))         # 忽略孩子左右次序
widest = lambda s: max([s[0]] + [widest(c) for c in s[1]])


def show(s):
    """3｜1,1,1,1 这样的逐层写法。"""
    out, cur = [], [s]
    while cur:
        out.append(",".join(str(x[0]) for x in cur))
        cur = [c for x in cur for c in x[1]]
    return "｜".join(out)


def label(s, st=0):
    """按中序填入 1..n，得到真实的树。形态一定，填法就唯一。"""
    ks, ch = [], []
    for i in range(s[0] + 1):
        if s[1]:
            c, st = label(s[1][i], st)
            ch.append(c)
        if i < s[0]:
            st += 1
            ks.append(st)
    return (tuple(ks), tuple(ch)), st


# ---------------------------------------------------------------- 逐条改动规则
def tweaks(n, m):
    """每一条“记错/忘掉某规则”的说法，以及按该说法数出来的答案。"""
    S = shapes(n, m)
    two = min(map(height, S), default=0)
    R = [("order", "keys_m", f"把 {m} 阶理解成每个结点最多 {m} 个关键字", len(shapes(n, m, hi=m, lo=low(m)))),
         ("order", "no_hi", "忘了上限，一个结点放多少关键字都行", len(shapes(n, m, hi=n))),
         ("order", "must_full", f"以为必须真的出现一个 {m} 叉结点，才叫 {m} 阶", sum(widest(s) == m - 1 for s in S)),
         ("lower", "root_lo", "以为根结点也至少要有 2 个关键字", len(shapes(n, m, root_lo=2))),
         ("lower", "lo_up", f"把非根结点的关键字下限记成 {low(m) + 1}（应为 {low(m)}）", len(shapes(n, m, lo=low(m) + 1))),
         ("level", "level", "忘了叶子必须在同一层", len(shapes(n, m, level=False))),
         ("same", "flat", "以为孩子左右次序不同算同一棵", len({flat(s) for s in S})),
         ("height", "one_h", f"只考虑了 {two} 层的情形", sum(height(s) == two for s in S)),
         ("gen", "insert", "只数了从空树依次插入能得到的", len(by_insertion(n, m)) if n <= 9 else None)]
    if low(m) > 1:
        R.append(("lower", "lo1", "忘了非根结点的下限，以为有 1 个关键字就行", len(shapes(n, m, lo=1))))
    return [{"kc": k, "id": i, "text": t, "n": c} for k, i, t, c in R if c is not None]


def diagnose(n, m, value):
    """由错误答案反推可能的误解。只报告“数字吻合”，不断言学习者就是这么想的。"""
    right = len(shapes(n, m))
    if value == right:
        return {"ok": True, "right": right, "why": []}
    return {"ok": False, "right": right, "why": [t for t in tweaks(n, m) if t["n"] == value]}


# ---------------------------------------------------------------- 校验学习者搭的树
def parse(t, depth=0):
    if depth > 6 or not isinstance(t, dict):
        raise ValueError("树的格式不对")
    k = int(t.get("k", 0))
    c = t.get("c") or []
    if not 0 <= k <= 40 or len(c) > 41:
        raise ValueError("结点过大")
    return (k, tuple(parse(x, depth + 1) for x in c))


def check(s, n, m):
    """返回违反的规则，每条附位置路径（从根起第几个孩子）。"""
    bad, lv = [], []

    def go(x, path, d):
        k, c = x
        if k > m - 1:
            bad.append({"kc": "order", "at": path, "text": f"这个结点有 {k} 个关键字。{m} 阶最多 {m} 个孩子，所以最多 {m - 1} 个关键字。"})
        if k < 1:
            bad.append({"kc": "lower", "at": path, "text": "结点里没有关键字，不能算一个结点。"})
        elif path and k < low(m):
            bad.append({"kc": "lower", "at": path, "text": f"非根结点至少 {low(m)} 个关键字（⌈{m}/2⌉−1）。"})
        if c and len(c) != k + 1:
            bad.append({"kc": "order", "at": path, "text": f"{k} 个关键字隔出 {k + 1} 个区间，应有 {k + 1} 个孩子。"})
        if not c:
            lv.append((d, path))
        for i, y in enumerate(c):
            go(y, path + [i], d + 1)
    go(s, [], 1)
    if len({d for d, _ in lv}) > 1:
        deep = max(d for d, _ in lv)
        bad.append({"kc": "level", "at": next(p for d, p in lv if d < deep), "text": "最底层结点不在同一层：有的分支在这里就停了，有的还往下长。"})
    if keys(s) != n:
        bad.append({"kc": "enum", "at": [], "text": f"关键字总数是 {keys(s)}，题目要求恰好 {n} 个。"})
    return bad


# ---------------------------------------------------------------- 插入与删除（回答“这样的树怎么来的”）
def insert(t, k, m, left):
    """left=True 时，偶数阶分裂上移中间偏左的关键字。"""
    def go(t):
        ks, ch = t
        i = bisect.bisect(ks, k)
        if not ch:
            ks = ks[:i] + (k,) + ks[i:]
        else:
            u = go(ch[i])
            if len(u) == 2:
                ch = ch[:i] + (u,) + ch[i + 1:]
            else:
                ks, ch = ks[:i] + (u[1],) + ks[i:], ch[:i] + (u[0], u[2]) + ch[i + 1:]
        if len(ks) > m - 1:
            p = (m - 1) // 2 if left else m // 2
            return (ks[:p], ch[:p + 1]), ks[p], (ks[p + 1:], ch[p + 1:])
        return ks, ch
    if t is None:
        return (k,), ()
    u = go(t)
    return u if len(u) == 2 else ((u[1],), (u[0], u[2]))


def delete(t, k, m):
    lo = low(m)

    def fix(ks, ch, i):
        if len(ch[i][0]) >= lo:
            return ks, ch
        for j in (i - 1, i + 1):                                        # 先向兄弟借
            if 0 <= j < len(ch) and len(ch[j][0]) > lo:
                (ak, ac), (bk, bc) = ch[min(i, j)], ch[max(i, j)]
                s = min(i, j)
                if j < i:
                    a, x, b = (ak[:-1], ac[:-1]), ak[-1], ((ks[s],) + bk, ac[-1:] + bc)
                else:
                    a, x, b = (ak + (ks[s],), ac + bc[:1]), bk[0], (bk[1:], bc[1:])
                return ks[:s] + (x,) + ks[s + 1:], ch[:s] + (a, b) + ch[s + 2:]
        s = i - 1 if i else 0                                           # 借不到则合并
        (ak, ac), (bk, bc) = ch[s], ch[s + 1]
        return ks[:s] + ks[s + 1:], ch[:s] + ((ak + (ks[s],) + bk, ac + bc),) + ch[s + 2:]

    def go(t, k):
        ks, ch = t
        i = bisect.bisect_left(ks, k)
        if i < len(ks) and ks[i] == k:
            if not ch:
                return ks[:i] + ks[i + 1:], ch
            p = ch[i]
            while p[1]:
                p = p[1][-1]
            ks = ks[:i] + (p[0][-1],) + ks[i + 1:]
            return fix(ks, ch[:i] + (go(ch[i], p[0][-1]),) + ch[i + 1:], i)
        return fix(ks, ch[:i] + (go(ch[i], k),) + ch[i + 1:], i)
    ks, ch = go(t, k)
    return ch[0] if not ks and ch else (ks, ch)


shape_of = lambda t: (len(t[0]), tuple(map(shape_of, t[1])))


@lru_cache(64)
def by_insertion(n, m, left=True):
    """只做插入能得到的形态。插入落点只取决于间隙，因此按形态逐层推进即可，不必枚举 n! 个序列。"""
    cur = {(1, ())}
    for i in range(1, n):
        cur = {shape_of(insert(label(s)[0], g + .5, m, left)) for s in cur for g in range(i + 1)}
    return frozenset(cur)


@lru_cache(16)
def by_deletion(n, m, extra, left=True):
    """先插入到 n+extra 个，再删除 extra 个，能得到的形态。"""
    cur = set(by_insertion(n + extra, m, left))
    for i in range(extra):
        cur = {shape_of(delete(label(s)[0], k, m)) for s in cur for k in range(1, n + extra - i + 1)}
    return frozenset(cur)


# ---------------------------------------------------------------- 极值与出题
min_keys = lambda h, m: 2 * math.ceil(m / 2) ** (h - 1) - 1
max_keys = lambda h, m: m ** h - 1


def heights(n, m):
    return min(h for h in range(1, 40) if max_keys(h, m) >= n), max(h for h in range(1, 40) if min_keys(h, m) <= n)


COUNT = [(n, m) for m in (3, 4, 5, 6) for n in range(5, 13) if (n, m) != (7, 4)]


def variant(kind, seed, used=()):
    """出一道数值确定、答案由引擎算出的新题。"""
    r = random.Random(seed)
    used = set(used)
    if kind == "count":
        P = [(n, m) for n, m in COUNT if 3 <= len(shapes(n, m)) <= 10 and f"count-{n}-{m}" not in used] or [(6, 4)]
        n, m = r.choice(P)
        S = shapes(n, m)
        lo, hi = heights(n, m)
        span = f"只能有 {lo} 层" if lo == hi else f"可以有 {lo} 到 {hi} 层"
        g = {}
        for s in S:
            g.setdefault((height(s), s[0]), []).append(show(s))
        why = [f"每个结点最多 {m - 1} 个关键字，非根结点至少 {low(m)} 个；{n} 个关键字{span}。"] + [f"{h} 层、根 {k} 个关键字：{len(v)} 棵（{'；'.join(v)}）" for (h, k), v in sorted(g.items())]
        return {"id": f"count-{n}-{m}", "kind": kind, "stem": f"给 {n} 个不同的关键字，能够构成多少种不同的 {m} 阶 B 树？", "answer": len(S), "kcs": ["order", "lower", "level", "same", "enum", "height"], "why": why, "n": n, "m": m}
    if kind == "reach":
        P = [(n, m) for n, m in COUNT if (n, m) != (7, 4) and 3 <= len(shapes(n, m)) <= 10 and f"reach-{n}-{m}" not in used] or [(6, 4)]
        n, m = r.choice(P)
        S, I = shapes(n, m), by_insertion(n, m)
        rest = [show(s) for s in S if s not in I]
        return {"id": f"reach-{n}-{m}", "kind": kind, "stem": f"{n} 个关键字的 {m} 阶 B 树共有 {len(S)} 种形态：{'；'.join(map(show, S))}。只从空树依次插入、不做删除（结点溢出时第 {math.ceil(m / 2)} 个关键字上移），能得到其中几种？", "answer": len(I), "kcs": ["gen"],
                "why": ["能得到：" + "；".join(show(s) for s in S if s in I) + "。", "只插入得不到：" + "；".join(rest) + "。它们仍然符合定义，配合删除可以出现。" if rest else "这组数恰好每一种都能只靠插入得到。"]}
    if kind == "height":
        n, m = r.choice([(n, m) for m in (3, 4, 5) for n in range(6, 40) if heights(n, m)[0] != heights(n, m)[1] and f"height-{n}-{m}" not in used])
        lo, hi = heights(n, m)
        return {"id": f"height-{n}-{m}", "kind": kind, "stem": f"含 {n} 个关键字的 {m} 阶 B 树，最高有几层？（只数含关键字的结点层）", "answer": hi, "kcs": ["height", "lower"],
                "why": [f"要高就要瘦：根 1 个关键字、其余每个结点 {low(m)} 个。", f"{hi} 层最少要 {min_keys(hi, m)} 个，{hi + 1} 层最少要 {min_keys(hi + 1, m)} 个，{n} 落在两者之间。"]}
    if kind == "min":
        h, m = r.choice([(h, m) for h in (2, 3, 4) for m in (3, 4, 5, 6, 7) if f"min-{h}-{m}" not in used and (h, m) != (2, 5)])
        c = math.ceil(m / 2)
        return {"id": f"min-{h}-{m}", "kind": kind, "stem": f"高度为 {h} 的 {m} 阶 B 树至少含多少个关键字？", "answer": min_keys(h, m), "kcs": ["height", "lower"],
                "why": [f"根最少 1 个关键字、2 个孩子；其余结点最少 {c - 1} 个关键字、{c} 个孩子。"] + [f"第 {i} 层：{2 * c ** (i - 2)} 个结点 × {c - 1} = {2 * c ** (i - 2) * (c - 1)}" for i in range(2, h + 1)]}
    if kind == "legal":
        n, m = r.choice([(7, 4), (8, 4), (6, 3), (9, 5), (10, 4)])
        S = shapes(n, m)
        good = r.random() < .4
        if good:
            s = r.choice(S)
        else:
            bad = [s for s in {*shapes(n, m, hi=m), *shapes(n, m, lo=1), *(x for x in shapes(n, m, level=False) if len(x[1]) < 5)} if len(check(s, n, m)) == 1]
            s = r.choice(sorted(bad))
        B = check(s, n, m)
        return {"id": f"legal-{m}-{show(s)}-{seed}", "kind": kind, "stem": f"这是不是一棵合法的 {m} 阶 B 树？", "tree": s, "answer": B[0]["kc"] if B else "ok", "m": m, "kcs": [B[0]["kc"]] if B else ["order", "lower", "level"],
                "options": [["ok", "合法"], ["order", "有结点关键字过多"], ["lower", "有结点关键字过少"], ["level", "最底层不在同一层"]], "why": [b["text"] for b in B] or [f"每个结点 {low(m)}～{m - 1} 个关键字（根至少 1 个），孩子数都等于关键字数加 1，最底层同层。"]}
    raise ValueError("没有这种题型")
