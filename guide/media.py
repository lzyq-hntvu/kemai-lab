"""本机教学视频。目录由使用者指定，仓库里只有编号；文件不复制、不上传。"""
import json
import mimetypes
import os
import re
from pathlib import Path

from .data import ROOT

EXT = {".mp4", ".m4v", ".webm", ".mov"}


def folder():
    p = os.environ.get("KEMAI_VIDEOS")
    f = ROOT / "var/guide.json"
    if not p and f.is_file():
        try:
            p = json.loads(f.read_text(encoding="utf-8")).get("videos")
        except (ValueError, AttributeError):
            p = None
    return Path(p).expanduser() if p else None


def find(r):
    """按 BV 号、文件名开头或“P160”形式的集号、原标题依次辨认。同一条件对上多个文件时不猜。"""
    d = folder()
    if not d or not d.is_dir():
        return None
    F = [f for f in d.rglob("*") if f.suffix.lower() in EXT and not f.name.startswith(".")]
    norm = lambda s: re.sub(r"[\s\-_—–.：:（）()]+", "", s).lower()
    ep = re.compile(rf"(?:^|[Pp第\[【])0*{r['episode']}(?!\d)")
    for ok in (lambda f: r["bvid"] in f.name, lambda f: ep.search(f.stem), lambda f: norm(r["original_title"]) in norm(f.stem)):
        hit = [f for f in F if ok(f)]
        if len(hit) == 1:
            return hit[0]
    return None


def send(h, f, head=False):
    """支持分段读取，否则浏览器不能拖动进度。"""
    size, a, b, code = f.stat().st_size, 0, None, 200
    b = size - 1
    g = h.headers.get("Range")
    if g:
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", g.strip())
        if m and (m[1] or m[2]):
            a, b = (int(m[1]), min(int(m[2]), b) if m[2] else b) if m[1] else (max(0, size - int(m[2])), b)
            code = 206
        if code != 206 or a > b or a >= size:
            h.send_response(416)
            h.send_header("Content-Range", f"bytes */{size}")
            h.send_header("Content-Length", "0")
            h.end_headers()
            return
    h.send_response(code)
    h.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "video/mp4")
    h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(b - a + 1))
    if code == 206:
        h.send_header("Content-Range", f"bytes {a}-{b}/{size}")
    h.end_headers()
    left = b - a + 1
    try:
        with open(f, "rb") as s:
            s.seek(a)
            while left > 0 and (x := s.read(min(1 << 18, left))):
                h.wfile.write(x)
                left -= len(x)
    except (BrokenPipeError, ConnectionResetError):
        pass        # 拖动进度时浏览器会中断上一次读取
