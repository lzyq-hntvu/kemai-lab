"""把导学界面挂在 /guide/ 下。只写 var/guide.db，不碰学习台的记录。"""
import importlib.util
import json
import mimetypes
import urllib.parse
from pathlib import Path

from kgbuild import view

from . import content, data, log, media
from .plan import web as plan
from .tag import review, web as tag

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
    if method == "POST" and p in ("/guide/api/event", "/guide/api/session"):
        return post(h, p[11:])
    if p.startswith("/guide/api/plan/") and method in ("GET", "POST"):
        return relay(h, method, p[16:], plan)
    if p == "/guide/api/tag/csv" and method == "GET":
        code, x = tag.handle("GET", "table", urllib.parse.urlsplit(h.path).query)
        return send(h, 200, "text/csv", x.encode(), {"Content-Disposition": "attachment; filename=kemai-tags.csv"}) if code == 200 else send(h, code, "application/json", json.dumps(x, ensure_ascii=False).encode())
    if p.startswith("/guide/api/tag/") and method in ("GET", "POST"):
        return relay(h, method, p[15:], tag)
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
        return send(h, 200, J, json.dumps({"pages": f"/kg/page/{BOOK}/" if pages(builds) else None, "videos": [r["resource_id"] for r in content.read(content.DIR / "resources.json")["resources"] if media.find(r)]}).encode())
    if p == "api/guide":
        try:
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(h.path).query))
            return send(h, 200, J, json.dumps(content.load(session=q.get("s", "now")), ensure_ascii=False).encode())
        except data.Invalid as e:
            return send(h, 409, J, json.dumps({"error": "学习路线没有通过检查，未载入", "problems": e.problems}, ensure_ascii=False).encode())
        except (OSError, ValueError, KeyError, TypeError) as e:
            return send(h, 409, J, json.dumps({"error": "学习路线无法读取，未载入", "problems": [f"{type(e).__name__}：{e}"]}, ensure_ascii=False).encode())
    if p == "api/sessions":
        return send(h, 200, J, json.dumps(review.with_releases(log.sessions()), ensure_ascii=False).encode())
    if p.startswith("media/"):
        r = next((r for r in content.read(content.DIR / "resources.json")["resources"] if r["resource_id"] == p[6:]), None)
        f = r and media.find(r)
        return (media.send(h, f), True)[1] if f else send(h, 404, "text/plain", "本机没有这个视频".encode())
    f = (WEB / (p or "index.html")).resolve()
    if WEB.resolve() in f.parents and f.is_file():
        return send(h, 200, "text/javascript" if f.suffix == ".js" else mimetypes.guess_type(f.name)[0] or "application/octet-stream", f.read_bytes())
    return send(h, 404, "text/plain", "没有这个页面".encode())


def post(h, what):
    J = "application/json"
    try:
        n = int(h.headers.get("Content-Length") or 0)
        if not 0 <= n <= 20000 or J not in (h.headers.get("Content-Type") or ""):
            raise log.Err("请求格式有误")
        x = json.loads(h.rfile.read(n) or b"{}")
        g = content.load()
        if what == "session":
            out = log.new(f"{g['route']['route_id']}@{g['route']['version']}", g["tag_baseline"])
            review.snapshot(out["session_id"])
        else:
            out = log.add(x.get("session_id"), x.get("kind"), x.get("task_id"), x.get("data") or {}, {t["task_id"]: t for t in g["tasks"]})
    except (log.Err, data.Invalid, ValueError, AttributeError) as e:
        return send(h, 400, J, json.dumps({"error": str(e) if isinstance(e, (log.Err, data.Invalid)) else "请求格式有误"}, ensure_ascii=False).encode())
    return send(h, 200, J, json.dumps(out, ensure_ascii=False).encode())


def relay(h, method, p, to):
    n = int(h.headers.get("Content-Length") or 0) if (h.headers.get("Content-Length") or "0").isdigit() else -1
    if method == "POST" and (not 0 <= n <= 200000 or "application/json" not in (h.headers.get("Content-Type") or "")):
        code, x = 400, {"error": "请求格式有误"}
    else:
        code, x = to.handle(method, p, urllib.parse.urlsplit(h.path).query, h.rfile.read(n) if method == "POST" else b"")
    return send(h, code, "application/json", json.dumps(x, ensure_ascii=False).encode())


def ready(builds):
    """启动时说明缺了什么、有什么影响。"""
    out, d = [], media.folder()
    try:
        g = content.load()
        out += [f"路线有误，继续使用 {g['route']['route_id']}@{g['route']['version']}：" + "；".join(g["notes"])] * bool(g["notes"])
        n = [r["title"] for r in g["resources"] if media.find(r)]
        out.append("本机视频：" + ("、".join(n) if n else ("目录中没有认出所需的两讲" if d else "未设置目录") + "，将改用 B 站播放（需联网）"))
    except (data.Invalid, OSError, ValueError, KeyError, TypeError) as e:
        out.append(f"导学内容无法载入：{e}")
    out.append("教材原页：" + ("可显示" if pages(builds) else "本机没有教材或缺少 pypdfium2、Pillow，只显示页码"))
    return out


def send(h, code, ctype, body, extra=None):
    h.send_response(code)
    for k, v in {"Content-Type": ctype + "; charset=utf-8", "Content-Length": str(len(body)), "Cache-Control": "no-cache", **(extra or {})}.items():
        h.send_header(k, v)
    h.end_headers()
    h.wfile.write(body)
    return True
