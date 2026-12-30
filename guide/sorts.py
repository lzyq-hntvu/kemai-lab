"""按教材算法逐步执行两种简单排序，数出关键字比较次数。界面上的次数与动画都取自这里。"""


def insertion(a):
    """算法 10.1：先和前一个比；更小才放进监视哨，再往前逐个比，比到监视哨必停。"""
    r, n, steps, rows = list(a), 0, [], []
    for i in range(1, len(r)):
        x, start, j = r[i], n, i
        while True:
            n += 1
            if j == 0:
                steps.append({"a": r[:], "at": [0], "ok": i, "n": n, "say": f"{x} 已经到最前面，和监视哨比一次，停下"})
                break
            less = x < r[j - 1]
            steps.append({"a": r[:], "at": [j - 1, j], "ok": i, "n": n, "say": f"{x} 比 {r[j - 1]} 小，往前挪，继续比" if less else f"{x} 不比 {r[j - 1]} 小，停下，不用再往前比"})
            if not less:
                break
            r[j - 1], r[j] = r[j], r[j - 1]
            j -= 1
        rows.append({"x": x, "n": n - start})
    steps.append({"a": r[:], "at": [], "ok": len(r), "n": n, "say": f"排好了，一共比较 {n} 次"})
    return {"n": n, "rows": rows, "steps": steps, "sorted": r}


def selection(a):
    """算法 10.9：每一趟都把剩下的数比完，找出最小的，放到前面。"""
    r, n, steps, rows = list(a), 0, [], []
    for i in range(len(r) - 1):
        k, start = i, n
        for j in range(i + 1, len(r)):
            n += 1
            less = r[j] < r[k]
            steps.append({"a": r[:], "at": [k, j], "ok": i, "n": n, "say": f"第 {i + 1} 趟找最小的数：{r[j]} 比 {r[k]} 小，换它当最小" if less else f"第 {i + 1} 趟找最小的数：{r[j]} 不比 {r[k]} 小，接着比下一个"})
            if less:
                k = j
        r[i], r[k] = r[k], r[i]
        rows.append({"x": r[i], "n": n - start})
    steps.append({"a": r[:], "at": [], "ok": len(r), "n": n, "say": f"排好了，一共比较 {n} 次"})
    return {"n": n, "rows": rows, "steps": steps, "sorted": r}


def compare(a):
    b = sorted(a, reverse=True)
    return {"near": {"insertion": insertion(a), "selection": selection(a)}, "reverse": {"numbers": b, "insertion": insertion(b)["n"], "selection": selection(b)["n"]}}
