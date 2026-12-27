#!/usr/bin/env python3
"""检验：没有转写时，只靠弹幕能否找到“老师正在讲某词”的时间点。
用有转写的分P当标准答案：对每个（分P，术语），取弹幕最密的 60 秒窗，看老师在附近是否真的说了该词，
并与“同一分P随机取一个窗”的命中率比较。"""
import json, random, sys
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from study import find as F
T = "分裂 合并 向上取整 失败结点 叶子结点 根结点 关键字 磁盘 兄弟 二叉排序树 索引 阶 高度 平衡 查找 插入 删除 指针".split()
E = F.eps(); rng = random.Random(7)
seg = defaultdict(list)
for r in F.q("SELECT * FROM tr"): seg[r["ep"]].append(r)
rows, lags = [], []
for t in T:
    alt = F.ALT.get(t, [t]) + ([t.replace("结点", "节点")] if "结点" in t else [])
    dm = defaultdict(lambda: defaultdict(list))
    c, a = F._like("text", t)
    for r in F.con().execute(f"SELECT * FROM dm WHERE {c}", a):
        if r["ep"] in seg: dm[r["ep"]][r["s"] // 60].append(r["s"])
    for ep, W in dm.items():
        S = seg[ep]; dur = S[-1]["e"]
        if dur < 300: continue
        said = [(s["s"], s["e"]) for s in S if any(x in s["text"] for x in alt)]
        if not said: continue
        b = max(W, key=lambda k: len(W[k])); at = min(W[b])
        ok = lambda x: any(s - 15 <= x and x - 45 <= e for s, e in said)     # 从 x 往前 45 秒到往后 15 秒内讲到
        rnd = sum(ok(rng.uniform(0, dur)) for _ in range(200)) / 200
        rows.append((t, len(W[b]), ok(at), rnd))
        near = [at - s for s, e in said if -30 <= at - s <= 90]
        if len(W[b]) >= 2 and near: lags.append(min(near, key=abs))
def show(name, R):
    if R: print(f"{name}: n={len(R)} 弹幕定位命中 {sum(r[2] for r in R)/len(R):.1%} 随机 {sum(r[3] for r in R)/len(R):.1%}")
show("全部", rows)
for k in (1, 2, 3): show(f"窗内弹幕≥{k}条", [r for r in rows if r[1] >= k])
hard = [r for r in rows if r[3] < .35]; show("老师只在少数时段提到（随机<35%）", hard); show("  且≥2条", [r for r in hard if r[1] >= 2])
lags.sort(); print("弹幕相对该段转写起点的滞后 中位数", lags[len(lags)//2], "四分位", lags[len(lags)//4], lags[len(lags)*3//4])
out = {"rows": len(rows), "all": [sum(r[2] for r in rows)/len(rows), sum(r[3] for r in rows)/len(rows)], "hard_n": len(hard), "hard": [sum(r[2] for r in hard)/max(1,len(hard)), sum(r[3] for r in hard)/max(1,len(hard))], "lag_median": lags[len(lags)//2]}
(ROOT / "data/study/danmaku_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
