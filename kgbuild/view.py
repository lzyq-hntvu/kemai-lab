"""图谱工坊界面的后端。handle() 不绑定具体服务器，课脉把它挂载在 /kg/ 下，单独运行时由 serve() 提供。"""
import json
import mimetypes
import os
import re
import signal
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .export import releases
from .report import usage
from .ws import LABEL, STAGES, Workspace

WEB, LOCK = Path(__file__).parent / "web", threading.Lock()
JOBS, PDFS = {}, {}


class Err(Exception):
    pass


def roots(root):
    return [Path(r) for r in (root if isinstance(root, (list, tuple)) else [root])]


def spaces(root):
    """root 可以是一个目录，也可以是多个；新建的工作区总是放在第一个目录里。"""
    out = {}
    for r in roots(root):
        for p in sorted(r.glob("*/build.json")) if r.exists() else []:
            out.setdefault(p.parent.name, Workspace(p.parent))
    return out


def pick(root, name):
    s = spaces(root)
    if name not in s:
        raise Err("没有这个工作区")
    return s[name]


def alive(ws):
    j = JOBS.get(str(ws.root))
    return bool(j and j.poll() is None)


def lines(p, n=None):
    L = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
    return L[-n:] if n else L


def g_list(root, q):
    out = []
    for k, w in spaces(root).items():
        g = w.read("graph.json", {})
        out.append({"id": k, "title": g.get("title") or w.build["source"]["name"], "ready": bool(g), "nodes": len(g.get("nodes", [])), "at": g.get("generated", {}).get("at"), "running": alive(w), "releases": [r["release"] for r in releases(w)]})
    return out


def g_graph(root, q):
    w = pick(root, q["ws"])
    if q.get("release"):
        return w.read(f"releases/{re.sub(r'[^r0-9]', '', q['release'])}/graph.json")
    return w.read("graph.json")


def g_build(root, q):
    w = pick(root, q["ws"])
    st, plan, book = w.state()["stages"], w.read("plan/modules.json", {}), w.read("book/book.json", {})
    return {"build": w.build, "config": w.cfg, "running": alive(w), "stages": [{"id": s, "label": LABEL[s], **st.get(s, {})} for s in STAGES], "usage": usage(w), "events": lines(w.p("progress.jsonl"), 60),
            "modules": plan.get("modules", []), "warnings": book.get("warnings", []), "corrections": len(lines(w.p("corrections.jsonl"))), "releases": [{k: r[k] for k in ("release", "at", "graph_sha256")} for r in releases(w)]}


def g_review(root, q):
    """需要人看一眼的事项，按影响大小排列。"""
    w = pick(root, q["ws"])
    cmp, done = w.read("layout/compare.json", {}), {r.get("page") for r in w.corrections("page")}
    pages = [{"page": int(p), "score": v.get("second"), "missing": v.get("missing", []), "unsupported": v.get("unsupported", []), "fallback": v.get("fallback")} for p, v in cmp.items()
             if v["kind"] == "body" and int(p) not in done and (v.get("missing") or v.get("unsupported") or v.get("fallback") or (v.get("second") or 1) < w.cfg["digitize"]["min_agreement"])]
    return {"pages": sorted(pages, key=lambda x: x["score"] or 0), "unresolved": w.read("relate/unresolved.json", [])}


def g_page(root, q):
    w, p = pick(root, q["ws"]), int(q["page"])
    return {"blocks": [b for b in w.read("book/blocks.json", []) if any(s["pdf"] == p for s in b["spans"])], "compare": w.read("layout/compare.json", {}).get(str(p))}


def g_eval(root, q):
    return pick(root, q["ws"]).read("evaluation/result.json", {})


def p_correct(root, d):
    w = pick(root, d.pop("ws"))
    kind = d.pop("kind")
    if kind not in ("node", "edge", "block", "module", "page"):
        raise Err("未知的修正类型")
    if alive(w):
        raise Err("流水线正在运行，请等它结束后再修正")
    if not w.p("relate/relations.json").exists() and kind in ("node", "edge"):
        raise Err("这里只有图谱成品，没有中间产物，不能修正")
    with LOCK:
        w.correct(kind, **d)
        if kind in ("node", "edge"):
            from .stages import assemble
            assemble.run(w, None)                       # 只重新组装，不调用模型
    return {"ok": True}


def p_start(root, d):
    name = d["ws"]
    if not re.fullmatch(r"[\w\u4e00-\u9fff\-]{1,40}", name):
        raise Err("工作区名称只能用中英文、数字、下划线和短横线")
    w = spaces(root).get(name) or Workspace(roots(root)[0] / name)
    r = w.root
    if alive(w):
        raise Err("已经在运行")
    a = [sys.executable, "-m", __package__, "run", str(r)]
    if not (r / "build.json").exists():
        f = roots(root)[0] / ".upload" / f"{name}.pdf"
        if not f.exists():
            raise Err("请先选择 PDF 文件")
        a += ["--pdf", str(f)]
    if d.get("until") in STAGES:
        a += ["--until", d["until"]]
    if d.get("start") in STAGES:
        a += ["--from", d["start"]]
    if d.get("set"):
        a += ["--set", *map(str, d["set"])]
    r.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).parent.parent)}
    with open(r / "run.log", "a", encoding="utf-8") as log:
        JOBS[str(r)] = subprocess.Popen(a, stdout=log, stderr=log, env=env)
    return {"ok": True}


def p_stop(root, d):
    w = pick(root, d["ws"])
    if alive(w):
        JOBS[str(w.root)].send_signal(signal.SIGTERM if os.name == "nt" else signal.SIGINT)
    return {"ok": True}


def p_freeze(root, d):
    from .export import freeze
    m = freeze(pick(root, d["ws"]))
    return {"release": m["release"], "graph_sha256": m["graph_sha256"]}


def p_export(root, d):
    from .export import export
    return {"files": export(pick(root, d["ws"]))}


GET = {"list": g_list, "graph": g_graph, "build": g_build, "review": g_review, "page": g_page, "eval": g_eval}
POST = {"correct": p_correct, "start": p_start, "stop": p_stop, "freeze": p_freeze, "export": p_export}


def page_png(root, name, n):
    w = pick(root, name)
    f = w.p(f"cache/png/{n}.png")
    if not f.exists():
        try:
            from .pdf import Pdf
        except ImportError:
            raise Err("显示教材原页需要 pypdfium2：pip install pypdfium2 pillow") from None
        with LOCK:
            d = PDFS.setdefault(name, None) or Pdf(w.p("source.pdf"))
            PDFS[name] = d
        if not 1 <= n <= len(d):
            raise Err("没有这一页")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(d.png(n, 1400))
    return f.read_bytes()


def handle(root, method, path, body=b""):
    """返回 (状态码, 内容类型, 内容, 附加响应头)。path 不含挂载前缀。"""
    u = urllib.parse.urlsplit(path)
    p, q = urllib.parse.unquote(u.path).strip("/"), dict(urllib.parse.parse_qsl(u.query))
    J = lambda x, c=200: (c, "application/json; charset=utf-8", json.dumps(x, ensure_ascii=False).encode(), {})
    try:
        if p.startswith("api/"):
            n = p[4:]
            if method == "POST" and n == "upload":
                if not re.fullmatch(r"[\w\u4e00-\u9fff\-]{1,40}", q.get("ws", "")) or not body.startswith(b"%PDF"):
                    raise Err("请选择 PDF 文件，并给工作区起一个只含中英文、数字、短横线的名称")
                f = roots(root)[0] / ".upload" / f"{q['ws']}.pdf"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(body)
                return J({"ok": True, "bytes": len(body)})
            f = (GET if method == "GET" else POST).get(n)
            if not f:
                return J({"error": "没有这个接口"}, 404)
            d = None if method == "GET" else json.loads(body or b"{}")
            if d is not None and (w := spaces(root).get(d.get("ws"))) and w.build.get("imported"):
                raise Err("这是外部导入的图谱，只能查看")
            return J(f(root, q if d is None else d))
        m = re.fullmatch(r"page/([^/]+)/(\d+)\.png", p)
        if m:
            return 200, "image/png", page_png(root, m[1], int(m[2])), {"Cache-Control": "max-age=86400"}
        m = re.fullmatch(r"export/([^/]+)/([\w.\-]+)", p)
        if m:
            f = pick(root, m[1]).p("export") / m[2]
            if f.is_file():
                return 200, "application/octet-stream", f.read_bytes(), {"Content-Disposition": f'attachment; filename="{m[2]}"'}
        f = (WEB / (p or "index.html")).resolve()
        if WEB.resolve() in f.parents and f.is_file():
            t = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            return 200, ("text/javascript" if f.suffix == ".js" else t) + "; charset=utf-8", f.read_bytes(), {"Cache-Control": "no-cache"}
        return J({"error": "没有这个页面"}, 404)
    except (Err, FileNotFoundError, KeyError, ValueError, SystemExit) as e:
        return J({"error": str(e)}, 400)


def local(h):
    """只接受来自本机页面的请求，挡住其他网站借浏览器发起的调用。"""
    host = (h.headers.get("Host") or "").rsplit(":", 1)[0]
    o = h.headers.get("Origin")
    return host in ("127.0.0.1", "localhost") and (not o or urllib.parse.urlsplit(o).netloc == h.headers.get("Host"))


def respond(h, root, method, path):
    if not local(h):
        return h.send_error(403)
    n = int(h.headers.get("Content-Length") or 0)
    c, t, b, x = handle(root, method, path, h.rfile.read(n) if n else b"")
    h.send_response(c)
    for k, v in {"Content-Type": t, "Content-Length": str(len(b)), **x}.items():
        h.send_header(k, v)
    h.end_headers()
    h.wfile.write(b)


def serve(root, port=8780, browser=True):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            respond(self, root, "GET", self.path)

        def do_POST(self):
            respond(self, root, "POST", self.path)

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    print(f"图谱工坊：{url}　按 Ctrl+C 停止", flush=True)
    if browser:
        import webbrowser
        webbrowser.open(url)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
