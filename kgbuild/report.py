"""进度、用量与待复核清单。"""
from collections import defaultdict

from .ws import LABEL, STAGES


def usage(ws):
    f, T = ws.p("calls.jsonl"), defaultdict(lambda: {"calls": 0, "failed": 0, "in": 0, "out": 0, "usd": 0.0, "sec": 0.0})
    import json
    for r in (json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()) if f.exists() else []:
        t = T[(r["role"], r["model"])]
        if not r["ok"]:
            t["failed"] += 1
            continue
        t["calls"] += 1
        for k in ("in", "out", "usd", "sec"):
            t[k] += r.get(k, 0)
    return [{"role": a, "model": m, **v, "usd": round(v["usd"], 3), "sec": round(v["sec"], 1)} for (a, m), v in T.items()]


def status(ws):
    st, b = ws.state()["stages"], ws.build
    print(f"教材：{b['source']['name']}  SHA-256 {b['source']['sha256'][:16]}…")
    for s in STAGES:
        x = st.get(s, {})
        print(f"  {LABEL[s]:<10}{ {'done': '完成', 'running': '进行中', 'stopped': '已停止'}.get(x.get('status'), '未开始')}" + (f"  {x['done']}/{x['total']}" if x.get("total") else "") + (f"  {x['sec']:.0f} 秒" if x.get("sec") else "") + (f"  {x['error']}" if x.get("error") else ""))
    U = usage(ws)
    for u in U:
        print(f"  用量 {u['role']}/{u['model']}：{u['calls']} 次，输入 {u['in']}，输出 {u['out']}，标价 {u['usd']:.2f} 美元" + (f"，失败 {u['failed']} 次" if u["failed"] else ""))
    print(f"  合计 {sum(u['calls'] for u in U)} 次，标价 {sum(u['usd'] for u in U):.2f} 美元")
    from .export import releases
    for r in releases(ws):
        print(f"  已冻结 {r['release']}：{r['at']}  图谱 SHA-256 {r['graph_sha256'][:16]}…")
