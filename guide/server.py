"""把导学界面挂在 /guide/ 下。只读，不写任何文件。"""
import importlib.util
import json
import mimetypes
import urllib.parse
from pathlib import Path

from kgbuild import view

from . import data

WEB = Path(__file__).parent / "web"
BOOK = "ds-c"


def pages(builds):
    """本机是否能显示教材原页。"""
    return any((Path(b) / BOOK / "source.pdf").is_file() for b in builds) and importlib.util.find_spec("pypdfium2") is not None and importlib.util.find_spec("PIL") is not None


def handle(h, method, builds=()):
    """处理 /guide/ 下的请求；处理了返回 True。"""
    p = urllib.parse.unquote(urllib.parse.urlsplit(h.path).path)
    if p != "/guide" and not p.startswith("/guide/"):
        return False
    if not view.local(h):
        h.send_error(403)
        return True
    if method != "GET":
        h.send_error(405)
        return True
    if p == "/guide":
        return send(h, 302, "text/plain", b"", {"Location": "/guide/"})
    p = p[7:]
    J = "application/json"
    if p == "api/map":
        try:
            return send(h, 200, J, data.load())
        except data.Invalid as e:
            return send(h, 409, J, json.dumps({"error": "课程数据没有通过检查，未载入", "problems": e.problems}, ensure_ascii=False).encode())
        except (OSError, ValueError, KeyError, TypeError) as e:
            return send(h, 409, J, json.dumps({"error": "课程数据无法读取，未载入", "problems": [f"{type(e).__name__}：{e}"]}, ensure_ascii=False).encode())
    if p == "api/env":
        return send(h, 200, J, json.dumps({"pages": f"/kg/page/{BOOK}/" if pages(builds) else None}).encode())
    f = (WEB / (p or "index.html")).resolve()
    if WEB.resolve() in f.parents and f.is_file():
        return send(h, 200, "text/javascript" if f.suffix == ".js" else mimetypes.guess_type(f.name)[0] or "application/octet-stream", f.read_bytes())
    return send(h, 404, "text/plain", "没有这个页面".encode())


def send(h, code, ctype, body, extra=None):
    h.send_response(code)
    for k, v in {"Content-Type": ctype + "; charset=utf-8", "Content-Length": str(len(body)), "Cache-Control": "no-cache", **(extra or {})}.items():
        h.send_header(k, v)
    h.end_headers()
    h.wfile.write(body)
    return True
