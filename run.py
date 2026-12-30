#!/usr/bin/env python3
"""启动课脉 v1.2：python run.py [--port 8765] [--no-browser] [--reset]"""
import argparse
import os
import sys
import webbrowser

if sys.version_info < (3, 10):
    sys.exit("需要 Python 3.10 或更高版本，当前为 " + sys.version.split()[0])


def main():
    a = argparse.ArgumentParser(description="课脉 v1.2")
    a.add_argument("--port", type=int, default=8765)
    a.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    a.add_argument("--reset", action="store_true", help="清空 v1.0 沙箱并重建（学习记录、快照与实验结果保留）")
    o = a.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    from kemai import config
    from atlas import server
    if o.reset:
        (config.VAR / "sandbox.db").unlink(missing_ok=True)
    print("正在准备数据……", flush=True)
    try:
        s, full = server.serve(o.port)
    except FileNotFoundError as e:
        sys.exit(f"缺少数据文件：{e.filename}\n请完整解压压缩包；若文件名是乱码，请换用支持 UTF-8 文件名的解压工具。")
    except OSError as e:
        sys.exit(f"端口 {o.port} 无法使用（{e}）。请换一个端口：python run.py --port {o.port + 1}")
    url = f"http://127.0.0.1:{o.port}/"
    if full:
        print(f"课脉已启动：学习台 {url}　导学（2.0） {url}guide/　图谱工坊 {url}kg/　v1.0 实验台 {url}lab/\n按 Ctrl+C 停止。", flush=True)
    else:
        print(f"演示模式：未找到完整课程数据，只提供导学（2.0） {url}guide/ 与图谱工坊 {url}kg/\n导入数据的方法见 data/README.md。按 Ctrl+C 停止。", flush=True)
    from guide import server as guide
    print("\n".join("· " + x for x in guide.ready(server.BUILDS)), flush=True)
    if not o.no_browser:
        webbrowser.open(url)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。学习记录保存在 var/learn.db，下次启动会继续使用。")


if __name__ == "__main__":
    main()
