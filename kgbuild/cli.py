"""命令行：python -m kgbuild <命令>。"""
import argparse
import importlib
import sys
import time

from .llm import LLM, Budget
from .ws import LABEL, STAGES, Workspace, now


def run_stages(ws, start=None, until=None, only=None, force=False):
    llm = LLM(ws)
    i0 = STAGES.index(start) if start else 0
    i1 = STAGES.index(until) if until else len(STAGES) - 1
    todo = [only] if only else STAGES[i0:i1 + 1]
    done = ws.state()["stages"]
    dirty = force or bool(only) or bool(start)
    for s in todo:
        if not dirty and done.get(s, {}).get("status") == "done":
            print(f"[{LABEL[s]}] 已完成，跳过")
            continue
        dirty = True                                    # 上游重跑后，下游一律重算（未变的模型调用走缓存）
        t0, c0 = time.time(), llm.spent
        ws.mark(s, status="running", started=now(), failures=[], done=0, total=0)
        try:
            importlib.import_module(f".stages.{s}", __package__).run(ws, llm)
        except (Exception, KeyboardInterrupt) as e:
            ws.mark(s, status="stopped", error=str(e)[:400], sec=round(time.time() - t0, 1))
            if isinstance(e, (RuntimeError, FileNotFoundError, KeyboardInterrupt)):
                sys.exit(f"[{LABEL[s]}] 停止：{e}\n再次运行同一命令即可从断点继续。" + ("" if not isinstance(e, Budget) else ""))
            raise
        ws.mark(s, status="done", finished=now(), sec=round(time.time() - t0, 1), usd=round(llm.spent - c0, 4), error=None)
        if llm.used:                                    # 本阶段最终采用了哪些调用：用来区分净成本与调试中的重复开销
            ws.write(f"used/{s}.json", sorted(llm.used))
            llm.used = set()


def main(argv=None):
    a = argparse.ArgumentParser(prog="kgbuild", description="从一份教材 PDF 生成课程知识图谱")
    s = a.add_subparsers(dest="cmd", required=True)
    q = s.add_parser("run", help="建立工作区并运行；重复执行即续跑")
    q.add_argument("workspace")
    q.add_argument("--pdf", help="首次运行时必填")
    q.add_argument("--set", nargs="*", metavar="参数=值", help="修改参数，如 backend.parallel=4")
    q.add_argument("--from", dest="start", choices=STAGES, help="从某阶段起重算")
    q.add_argument("--until", choices=STAGES, help="运行到某阶段为止，便于人工检查")
    q.add_argument("--only", choices=STAGES)
    q.add_argument("--force", action="store_true")
    q = s.add_parser("status", help="查看进度、用量与待复核事项")
    q.add_argument("workspace")
    for c, t in (("export", "导出 CSV、GraphML 与兼容格式"), ("freeze", "冻结当前图谱为一个发布版本"), ("verify", "核对冻结版本是否被改动"), ("evaluate", "质量评价（会调用模型）"), ("experiment", "对照实验（会调用模型）")):
        q = s.add_parser(c, help=t)
        q.add_argument("workspace")
    q = s.add_parser("view", help="打开图谱工坊界面")
    q.add_argument("root", nargs="?", default="builds", help="存放各工作区的目录")
    q.add_argument("--port", type=int, default=8780)
    q.add_argument("--no-browser", action="store_true")
    o = a.parse_args(argv)
    if o.cmd == "view":
        from .view import serve
        return serve(o.root, o.port, not o.no_browser)
    ws = Workspace(o.workspace)
    if o.cmd == "run":
        if o.pdf:
            ws = Workspace.create(o.workspace, o.pdf)
        elif not ws.p("build.json").exists():
            sys.exit("首次运行请用 --pdf 指定教材")
        ws.set(o.set)
        run_stages(ws, o.start, o.until, o.only, o.force)
    elif o.cmd == "status":
        from .report import status
        status(ws)
    elif o.cmd == "export":
        from .export import export
        print("已导出到", ws.p("export"), "：", "、".join(export(ws)))
    elif o.cmd == "freeze":
        from .export import freeze
        m = freeze(ws)
        print(f"已冻结 {m['release']}，图谱 SHA-256 {m['graph_sha256']}，中间产物 {len(m['files'])} 个")
    elif o.cmd == "verify":
        from .export import verify
        m, bad, moved = verify(ws)
        print(f"{m['release']}：图谱{'已被改动' if bad else '一致'}；中间产物 {len(m['files']) - len(moved)}/{len(m['files'])} 一致" + (f"，已变化：{moved[:5]}" if moved else ""))
        sys.exit(bool(bad))
    elif o.cmd == "evaluate":
        from .evaluate import run
        run(ws, LLM(ws))
    elif o.cmd == "experiment":
        from .experiments import run
        run(ws, LLM(ws))
