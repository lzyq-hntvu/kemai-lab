"""导学的学习记录。只追加事件，进度由事件算出；与学习台的个人记录分属两个文件。

一个场次对应一次从头开始的演示。新开场次不删除旧记录。
"""
import json
import os
import sqlite3
import threading
import time
import uuid
from contextlib import closing

from .data import ROOT

LOCK = threading.RLock()          # 标注模块会在持有时再次读取场次
KINDS = {"route", "accept", "start", "practice", "answer", "explain", "reason", "later"}


class Err(Exception):
    pass


def path():
    return os.environ.get("KEMAI_GUIDE_DB") or str(ROOT / "var/guide.db")


def con():
    p = path()
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    c = sqlite3.connect(p, timeout=10)
    c.row_factory = sqlite3.Row
    c.executescript("CREATE TABLE IF NOT EXISTS session(session_id TEXT PRIMARY KEY,no INTEGER,kind TEXT,route TEXT,tag_baseline TEXT,started_at REAL);"
                    "CREATE TABLE IF NOT EXISTS event(event_id TEXT PRIMARY KEY,session_id TEXT,at REAL,task_id TEXT,kind TEXT,data TEXT);")
    return c


def _full(c, s):
    return {**dict(s), "events": [{**dict(e), "data": json.loads(e["data"])} for e in c.execute("SELECT event_id,at,task_id,kind,data FROM event WHERE session_id=? ORDER BY rowid", (s["session_id"],))]}


def sessions():
    if not os.path.exists(path()):
        return []
    with LOCK, closing(con()) as c:
        return [_full(c, s) for s in c.execute("SELECT * FROM session ORDER BY no DESC").fetchall()]


def new(route, baseline):
    with LOCK, closing(con()) as c, c:
        n = c.execute("SELECT COALESCE(MAX(no),0)+1 FROM session").fetchone()[0]
        i = uuid.uuid4().hex[:12]
        c.execute("INSERT INTO session VALUES(?,?,?,?,?,?)", (i, n, "demo", route, baseline, time.time()))
        return _full(c, c.execute("SELECT * FROM session WHERE session_id=?", (i,)).fetchone())


def add(sid, kind, task, value, tasks):
    """tasks 为 {任务编号: 任务}。不合规的记录一律拒绝，不能靠前端拦。"""
    if kind not in KINDS:
        raise Err("没有这种记录")
    if not isinstance(value, dict):
        raise Err("记录格式有误")
    if kind not in ("route", "accept"):
        t = tasks.get(task)
        if not t or not t["open"]:
            raise Err("这个任务暂未开放")
        if kind == "answer":
            O = {o["id"] for o in t["exercise"]["options"]}
            if value.get("choice") not in O:
                raise Err("没有这个选项")
            value = {"choice": value["choice"], "ok": value["choice"] == t["exercise"]["answer"]}
        if kind == "reason":
            s = str(value.get("text") or "").strip()
            if not s:
                raise Err("还没有写理由")
            if len(s) > 2000:
                raise Err("理由太长，请缩短到 2000 字以内")
            value = {"text": s}
    with LOCK, closing(con()) as c, c:
        s = c.execute("SELECT * FROM session WHERE session_id=?", (sid,)).fetchone()
        if not s:
            raise Err("没有这个场次，请刷新页面")
        if kind == "reason" and not any(json.loads(e["data"])["ok"] for e in c.execute("SELECT data FROM event WHERE session_id=? AND task_id=? AND kind='answer'", (sid, task))):
            raise Err("先答对这道题，再写理由")
        c.execute("INSERT INTO event VALUES(?,?,?,?,?,?)", (uuid.uuid4().hex[:12], sid, time.time(), task, kind, json.dumps(value, ensure_ascii=False)))
        return _full(c, s)
