"""教材段落检索（BM25，中文字符二元组）与 AI 讲解的上下文组装。"""
import functools
import math
import re
from collections import Counter, defaultdict

from . import corpus


def grams(t):
    t = t.lower()
    out = re.findall(r"[a-z0-9]+", t)
    for run in re.findall(r"[\u4e00-\u9fff]+", t):
        out += [run[i:i + 2] for i in range(len(run) - 1)] or [run]
    return out


@functools.lru_cache(None)
def index():
    post, ln = defaultdict(list), {}
    for i, p in enumerate(corpus.paras(), 1):
        if i < 215 or i >= 3895 or len(p["text"].strip()) < 4:
            continue
        g = Counter(grams(p["text"]))
        ln[i] = sum(g.values())
        for k, v in g.items():
            post[k].append((i, v))
    return post, ln, sum(ln.values()) / len(ln)


def search(query, k=5, span=None):
    post, ln, avg = index()
    s = defaultdict(float)
    for t, qf in Counter(grams(query)).items():
        P = post.get(t)
        if P:
            idf = math.log(1 + (len(ln) - len(P) + .5) / (len(P) + .5))
            for i, f in P:
                if span and not span[0] <= i <= span[1]:
                    continue
                s[i] += qf * idf * f * 2.2 / (f + 1.2 * (.25 + .75 * ln[i] / avg))
    return sorted(s.items(), key=lambda x: (-x[1], x[0]))[:k]
