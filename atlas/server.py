"""课脉 v1.2 服务：/ 为学习台，/lab/ 为 v1.0 实验台，/kg/ 为图谱工坊，/guide/ 为 2.0 课程地图。

完整课程数据属于私有资产，不随仓库分发。缺少时自动进入演示模式：只提供图谱工坊与公开教材的示例图谱。
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from guide import server as guide
from kgbuild import view

ROOT = Path(__file__).resolve().parents[1]
WEB = Path(__file__).parent / "web"
BUILDS = [Path(os.environ.get("KG_BUILDS") or ROOT / "builds"), ROOT / "data" / "demo"]


def full_data():
    return all((ROOT / p).exists() for p in ("data/raw/knowledge_graph_GRAPH.json", "data/study/index.db", "data/derived/paras.json"))


def kg(h, method):
    """处理 /kg/ 下的请求；处理了返回 True。"""
    p = h.path
    if p.split("?")[0] == "/kg":
        h.send_response(302)
        h.send_header("Location", "/kg/")
        h.send_header("Content-Length", "0")
        h.end_headers()
        return True
    if not p.startswith("/kg/"):
        return False
    p, name = p[3:], p[4:].split("?")[0]
    if name.startswith("compare."):
        f = WEB / name
        if f.is_file():
            return send(h, 200, {"html": "text/html", "js": "text/javascript"}[f.suffix[1:]], f.read_bytes())
    if name == "api/compare":
        if not view.local(h):
            h.send_error(403)
            return True
        try:
            from . import compare
            return send(h, 200, "application/json", json.dumps(compare.load(BUILDS), ensure_ascii=False).encode())
        except FileNotFoundError as e:
            return send(h, 400, "application/json", json.dumps({"error": str(e)}, ensure_ascii=False).encode())
    view.respond(h, BUILDS, method, p)
    return True


def send(h, code, ctype, body):
    h.send_response(code)
    h.send_header("Content-Type", ctype + "; charset=utf-8")
    h.send_header("Content-Length", str(len(body)))
    h.end_headers()
    h.wfile.write(body)
    return True


def serve(port):
    if full_data():
        from study import api as study

        class H(study.H):
            def do_GET(self):
                guide.handle(self, "GET", BUILDS) or kg(self, "GET") or super().do_GET()

            def do_POST(self):
                guide.handle(self, "POST") or kg(self, "POST") or super().do_POST()
        s = study.serve(port)
        s.RequestHandlerClass = H
        return s, True

    class D(BaseHTTPRequestHandler):
        def do_GET(self):
            if not (guide.handle(self, "GET", BUILDS) or kg(self, "GET")):
                self.send_response(302)
                self.send_header("Location", "/kg/")
                self.send_header("Content-Length", "0")
                self.end_headers()

        def do_POST(self):
            guide.handle(self, "POST") or kg(self, "POST") or self.send_error(404)

        def log_message(self, *a):
            pass
    return ThreadingHTTPServer(("127.0.0.1", port), D), False
