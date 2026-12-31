"""让 guide.server 的真实路由在浏览器里运行：把一次请求装成它认得的样子。不改动任何产品代码。"""
import io
import json
import sys
import threading
import time

sys.path.insert(0, "/app")


class Now(threading.Thread):
    """浏览器里没有线程。批次改为当场做完，其余逻辑相同。"""
    def start(self):
        self.run()

    def is_alive(self):
        return False


threading.Thread = Now
time.sleep = lambda s: None
from guide import server  # noqa: E402


class Req:
    def __init__(self, path, body):
        b = body.encode()
        self.path, self.rfile, self.wfile, self.status, self.kind = path, io.BytesIO(b), io.BytesIO(), 200, ""
        self.headers = {"Host": "localhost", "Content-Type": "application/json", "Content-Length": str(len(b))}

    def send_response(self, c):
        self.status = c

    def send_header(self, k, v):
        if k == "Content-Type":
            self.kind = v

    def end_headers(self):
        pass

    def send_error(self, c):
        self.status = c


def ask(method, url, body):
    r = Req("/guide/" + url, body)
    server.handle(r, method)
    return json.dumps([r.status, r.kind or "text/plain", r.wfile.getvalue().decode()], ensure_ascii=False)
