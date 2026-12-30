"""双方案规划的命令。

  python -m guide.plan status                     准备情况、各实验进度与额度
  python -m guide.plan prompt A|B                 输出将要发出的提示词全文（不调用模型）
  python -m guide.plan simulate [--unreviewed]    用模拟数据走完全流程；加参数则停在评阅之前
  python -m guide.plan confirm                    教师确认评价标准与两份清单
  python -m guide.plan authorize --model … --effort … --usd 10 --calls 15    负责人批准额度
  python -m guide.plan create <编号>              建立正式实验（先后顺序此时随机定下）
  python -m guide.plan run <编号> [--rest | --only A1]      默认只跑第一对，看过用量再加 --rest
  python -m guide.plan export <编号>              揭示后导出摘要到 data/guide/plan/results
"""
import argparse
import sys
import time

from .. import data
from . import export, inputs, model, review, run, sim, web
from .ledger import Stop

sys.stdout.reconfigure(encoding="utf-8")


def ask(say):
    print(say)
    return input("输入“确认”继续：").strip() == "确认"


def show(x):
    s = x.status()
    b = s["budget"]
    print(f"\n{x.id}　{x.x['title'] or ('模拟' if x.simulated else '正式实验')}")
    print("　运行　" + "　".join(f"{r} {({'ok': '完成', 'invalid': '不合格', 'todo': '未运行'})[v]}" for r, v in s["runs"].items()))
    print(f"　用量　{b['calls']} / {b['max_calls']} 次，标价 {b['usd']:.2f} / {b['max_usd']:.2f} 美元" + (f"，另有 {b['unknown']} 次费用未知" if b["unknown"] else ""))
    if s["paused"]:
        print("　已暂停　" + s["paused"])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m guide.plan", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("prompt").add_argument("condition", choices=("A", "B"))
    sub.add_parser("simulate").add_argument("--unreviewed", action="store_true")
    sub.add_parser("confirm")
    a = sub.add_parser("authorize")
    a.add_argument("--model", required=True)
    a.add_argument("--effort", required=True, choices=("low", "medium", "high", "xhigh", "max"))
    a.add_argument("--usd", type=float, required=True)
    a.add_argument("--calls", type=int, required=True)
    sub.add_parser("create").add_argument("id")
    r = sub.add_parser("run")
    r.add_argument("id")
    r.add_argument("--only")
    r.add_argument("--rest", action="store_true")
    sub.add_parser("export").add_argument("id")
    o = ap.parse_args(argv)
    try:
        return go(o) or 0
    except data.Invalid as e:
        print("未完成：" + "\n　".join(e.problems), file=sys.stderr)
    except Stop as e:
        print(f"已停止：{e}", file=sys.stderr)
    return 1


def go(o):
    if o.cmd == "status":
        r = web.ready()
        n = r["manifest"]["counts"]
        print("规划输入　已冻结：" + "，".join(f"{k} {v}" for k, v in n.items()))
        print("正式实验　" + ("可以开始" if not r["missing"] else "还不能开始\n　" + "\n　".join(r["missing"])))
        for x in run.listing():
            show(x)
    elif o.cmd == "prompt":
        print(inputs.Frozen(1).prompt(o.condition))
    elif o.cmd == "simulate":
        x = sim.make("run" if o.unreviewed else "revealed")
        print(f"已生成模拟实验 {x.id}。启动课脉后打开 /guide/research.html 查看。")
    elif o.cmd == "confirm":
        f = inputs.BASE / "criteria-1.json"
        c = inputs.read(f)
        for x in c["common"]:
            print(f"{x['id']}　{x['text']}")
        for x in c["task"]:
            print(f"{x['id']}　{x['task']}：{x['text']}")
        if not ask("\n以上清单与评价标准（全文见 data/guide/plan/criteria-1.json）确认后再有改动，须重新确认。"):
            return 1
        (inputs.BASE / "criteria-1.confirmed.json").write_text(inputs.dump({"sha256": inputs.sha(f.read_bytes()), "by": "教师", "at": time.strftime("%Y-%m-%d %H:%M")}), encoding="utf-8")
        print("已确认。")
    elif o.cmd == "authorize":
        if not ask(f"批准使用 {o.model}（思考强度 {o.effort}）运行规划实验：最多 {o.calls} 次调用，标价合计不超过 {o.usd} 美元。"):
            return 1
        (inputs.BASE / "authorization.json").write_text(inputs.dump({"model": o.model, "effort": o.effort, "usd": o.usd, "calls": o.calls, "by": "课题负责人", "at": time.strftime("%Y-%m-%d %H:%M")}), encoding="utf-8")
        print("已记录。")
    elif o.cmd in ("create", "run"):
        a, miss = model.allowed()
        x = run.Experiment(o.id) if o.cmd == "run" else None
        if x and x.simulated:
            x.run(sim.Backend(sim.answers(x.frozen())), only=o.only, rest=o.rest)
            return show(x)
        if miss:
            raise Stop("还不能进行真实调用：" + "；".join(miss))
        b = model.Claude(a["model"], a["effort"])
        if o.cmd == "create":
            x = run.Experiment.create(o.id, b, {"usd": a["usd"], "calls": a["calls"]}, title="正式实验")
            print("已建立。各对的先后：" + "；".join("、".join(p["order"]) for p in x.x["pairs"]))
            return
        x.limits = {"usd": a["usd"], "calls": a["calls"]}
        x.run(b, only=o.only, rest=o.rest)
        show(x)
        f = x.forecast()
        if f["left"]:
            print(f"　还剩 {f['left']} 次，按已用最高推算约 " + (f"{f['usd']:.2f} 美元（标价）" if f["usd"] is not None else "未知") + "。确认后加 --rest 继续。")
    elif o.cmd == "export":
        print(f"已导出 {export.write(run.Experiment(o.id))}")


if __name__ == "__main__":
    sys.exit(main())
