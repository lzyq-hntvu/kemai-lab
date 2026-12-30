"""资源标注的命令行。

  python -m guide.tag status [--world sim]        各条资源的状态与缺少的材料
  python -m guide.tag import wz-ds/ep140 文件      导入转写（SRT，或带 segments 的 JSON）；--tool 注明转写工具
  python -m guide.tag estimate                    不调用模型，估算首批的次数与费用
  python -m guide.tag authorize --model M --effort E --usd N --calls N --by 姓名     由负责人执行
                                                  用 Gemini 时另加 --provider gemini --price-in N --price-out N（每百万 token 美元）
  python -m guide.tag batch [资源编号…] [--pilot 编号…]   建批次；不写编号时为首批 20 条，试点为约定的 4 条
  python -m guide.tag run 批次 [--retry]           处理到试点结束或全部完成；中断后重跑同一命令即可续做
  python -m guide.tag approve 批次 [--no 原因]     教师认可试点（或不认可）
  python -m guide.tag report 批次 [--csv 文件]     台账
  python -m guide.tag export                      把正式版本写进仓库文件
  python -m guide.tag simulate                    建一批模拟数据并做完试点

默认处理真实资源；加 --world sim 改为模拟练习。
"""
import argparse
import json
import sys
import time
from pathlib import Path

from .. import data
from ..plan.ledger import Stop
from . import ask, gemini, library, report, review, run
from .store import DB, Err


def size(rid):
    """一条资源要发送多少字、预计输出多少字。不调用模型。"""
    r, ev = library.get(rid), library.evidence(rid)
    with DB() as db:
        v = ask.vocab(db, "real")
    n = sum(len(s["text"]) for s in ev["segs"])
    if ev["level"] == "低":
        return {"calls": 1, "in": len(ask.title(r)), "out": 200, "kind": ev["kind"], "segs": 1}
    S = ev["segs"]
    # 块数未知，按每 1200 字一块估算；切块前后发送的原文相同
    k = max(1, round(n / 1200)) if ev["level"] == "高" else 1
    step = max(1, -(-len(S) // k))
    B = [{"id": f"b{i // step + 1}", "title": "内容块标题", "from": S[i]["id"], "to": S[min(i + step, len(S)) - 1]["id"]} for i in range(0, len(S), step)]
    m = len(ask.match(r, ev, B, v))
    return {"calls": 2 if ev["level"] == "高" else 1, "in": m + (len(ask.chunk(r, ev)) if ev["level"] == "高" else 0), "out": len(B) * 700 + 300, "kind": ev["kind"], "segs": len(S)}


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m guide.tag", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["status", "import", "estimate", "authorize", "batch", "run", "approve", "report", "export", "simulate"])
    p.add_argument("args", nargs="*")
    p.add_argument("--world", choices=["real", "sim"], default="real")
    p.add_argument("--pilot", nargs="*", default=None)
    p.add_argument("--retry", action="store_true")
    p.add_argument("--no", default=None)
    p.add_argument("--csv", default=None)
    for f in ("tool", "model", "effort", "by"):
        p.add_argument("--" + f, default=None)
    p.add_argument("--provider", choices=["claude", "gemini"], default="claude")
    p.add_argument("--price-in", type=float)
    p.add_argument("--price-out", type=float)
    p.add_argument("--usd", type=float)
    p.add_argument("--calls", type=int)
    a = p.parse_args(argv)
    first, lib = library.library()
    one = lambda: a.args[0] if a.args else sys.exit("请写明批次编号")
    if a.what == "status":
        for x in report.resources(a.world):
            print(f"{x['resource_id']:<30}{x['level'] or '—'}（{x['basis'] or '无法读取'}）  {'、'.join(x['filters']) or '已处理'}  {x['title']}")
        for x in library.missing() if a.world == "real" else []:
            print(f"缺材料：{x['resource_id']} 需要{x['need']}")
        for b in report.batches(a.world):
            print(f"{b['id']} {b['title']}：{b['result']}  {b['audit']}")
    elif a.what == "import":
        if len(a.args) != 2:
            sys.exit("用法：python -m guide.tag import 资源编号 文件")
        e = library.bring(a.args[0], a.args[1], a.tool)
        r, z = library.get(a.args[0]), e["segs"][-1]["e"]
        print(f"已导入 {len(e['segs'])} 段，{e['segs'][0]['s']}–{z} 秒。工具：{e['tool']}。没有调用模型。")
        if not r["segment"] and r["seconds"] - z > 60:
            print(f"注意：这一讲长 {r['seconds']} 秒，转写在 {z} 秒就结束了，可能不完整。")
    elif a.what == "estimate":
        R = {r: size(r) for r in lib if lib[r]["medium"] != "other"}
        print(json.dumps({"pilot": {r: R[r] for r in first}, "rest": {r: x for r, x in R.items() if r not in first}}, ensure_ascii=False, indent=1))
    elif a.what == "authorize":
        if not all((a.model, a.effort, a.usd, a.calls, a.by)):
            sys.exit("需要写明 --model --effort --usd --calls --by")
        if a.provider == "gemini" and not (a.price_in and a.price_out):
            sys.exit("Gemini 的接口不返回金额，请写明 --price-in 与 --price-out（每百万 token 的美元标价）")
        if a.provider == "gemini" and a.effort not in gemini.LEVELS:
            sys.exit(f"思考强度只能是 {'、'.join(gemini.LEVELS)}")
        run.home().mkdir(parents=True, exist_ok=True)
        (run.home() / "authorization.json").write_text(json.dumps({**{k: getattr(a, k) for k in ("provider", "model", "effort", "price_in", "price_out", "usd", "calls", "by")}, "at": time.time()}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"已登记：标价不超过 {a.usd} 美元，调用不超过 {a.calls} 次（重试计入）。此时还没有调用模型。")
    elif a.what == "batch":
        L = a.args or [r for r in lib if lib[r]["medium"] != "other"]
        print(run.create(a.world, L, a.pilot or [r for r in first if r in L], "首批 20 条" if not a.args else None))
    elif a.what == "run":
        n = run.Runner(one()).run(a.retry)
        with DB() as db:
            h = report.head(db, one())
        print(f"本次处理 {n} 条。{h['result']}")
        print({"review": "试点已做完。请教师复核后执行 approve。", "done": "这一批已处理完。"}.get(h["phase"], "还有条目没有处理。"))
    elif a.what == "approve":
        run.approve(one(), a.no is None, a.no or "")
        print("已记录。" + ("可以继续处理其余条目。" if a.no is None else "其余条目不会处理。"))
    elif a.what == "report":
        if a.csv:
            Path(a.csv).write_text(report.table(one()), encoding="utf-8", newline="")
        x = report.account(one())
        print(json.dumps({k: x[k] for k in ("title", "total", "result", "audit", "sums_ok", "levels", "spread", "readback", "cost", "hint")}, ensure_ascii=False, indent=1))
    elif a.what == "export":
        print(f"已写入 {review.export()} 条正式版本：{review.PUBLISHED.relative_to(data.ROOT)}")
    else:
        i = run.create("sim", [r for r in lib if lib[r]["medium"] != "other"], first, "模拟 20 条")
        run.Runner(i).run()
        print(f"{i}：模拟试点已做完，请在教师页复核。")


if __name__ == "__main__":
    try:
        main()
    except (Err, Stop, data.Invalid) as e:
        sys.exit(str(e))
