"""标注数据的存放。与学习记录同在 var/guide.db；只追加历史，草稿除外。

world 区分“real”（真实资源）与“sim”（模拟练习），两边的候选、草稿和版本互不可见。
"""
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .. import data, log

WORLDS = ("real", "sim")
SQL = """
CREATE TABLE IF NOT EXISTS tag_evidence(sha TEXT PRIMARY KEY,resource TEXT,body TEXT);
CREATE TABLE IF NOT EXISTS tag_batch(id TEXT PRIMARY KEY,world TEXT,body TEXT,at REAL);
CREATE TABLE IF NOT EXISTS tag_item(batch TEXT,resource TEXT,pos INT,phase TEXT,status TEXT,why TEXT,candidate TEXT,PRIMARY KEY(batch,resource));
CREATE TABLE IF NOT EXISTS tag_call(id INTEGER PRIMARY KEY,batch TEXT,resource TEXT,step TEXT,finger TEXT,ok INT,raw TEXT,errors TEXT,info TEXT,at REAL);
CREATE TABLE IF NOT EXISTS tag_candidate(id TEXT PRIMARY KEY,world TEXT,resource TEXT,batch TEXT,finger TEXT,evidence TEXT,body TEXT,sha TEXT,status TEXT,why TEXT,at REAL);
CREATE TABLE IF NOT EXISTS tag_draft(world TEXT,resource TEXT,candidate TEXT,body TEXT,at REAL,PRIMARY KEY(world,resource));
CREATE TABLE IF NOT EXISTS tag_revision(id INTEGER PRIMARY KEY,world TEXT,resource TEXT,kind TEXT,body TEXT,why TEXT,at REAL);
CREATE TABLE IF NOT EXISTS tag_version(key TEXT PRIMARY KEY,world TEXT,resource TEXT,no INT,body TEXT,sha TEXT,at REAL);
CREATE TABLE IF NOT EXISTS tag_release(id INTEGER PRIMARY KEY,scope TEXT,resource TEXT,key TEXT,action TEXT,at REAL);
CREATE TABLE IF NOT EXISTS tag_session(session_id TEXT PRIMARY KEY,body TEXT);
CREATE TABLE IF NOT EXISTS tag_note(world TEXT,k TEXT,body TEXT,at REAL);
"""


class Err(Exception):
    """说给使用者听的原因。"""


def dump(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(x):
    return data.sha((x if isinstance(x, str) else dump(x)).encode())


class DB:
    """每次操作单独打开。with 块内全部成功才写入。look 为真时只读，不会建出记录文件。"""

    def __init__(self, look=False):
        self.look = look

    def _open(self):
        if not self.look:
            return log.con()
        if os.path.exists(log.path()):
            c = sqlite3.connect(f"{Path(log.path()).resolve().as_uri()}?mode=ro", uri=True, timeout=10)
            c.row_factory = sqlite3.Row
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='tag_note'").fetchone():
                return c
            c.close()
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        return c

    def __enter__(self):
        log.LOCK.acquire()
        try:
            self.c = self._open()
            if not self.c.execute("SELECT 1 FROM sqlite_master WHERE name='tag_note'").fetchone():
                self.c.executescript(SQL)
        except BaseException:
            log.LOCK.release()
            raise
        return self

    def __exit__(self, t, *_):
        with closing(self.c):
            self.c.rollback() if t else self.c.commit()
        log.LOCK.release()

    def run(self, q, *a):
        return self.c.execute(q, a)

    def all(self, q, *a):
        return [{k: json.loads(r[k]) if k in ("body", "errors", "info") and r[k] is not None else r[k] for k in r.keys()} for r in self.c.execute(q, a)]

    def one(self, q, *a):
        return next(iter(self.all(q, *a)), None)

    # ---------------------------------------------------------------- 备注：词表版本、无需标注、演示起点
    def note(self, world, k, x):
        self.run("INSERT INTO tag_note VALUES(?,?,?,?)", world, k, dump(x), time.time())

    def notes(self, world, k):
        return [r["body"] for r in self.all("SELECT body FROM tag_note WHERE world=? AND k=? ORDER BY rowid", world, k)]

    def last(self, world, k):
        return next(iter(self.notes(world, k)[::-1]), None)

    def revise(self, world, resource, kind, body, why=""):
        self.run("INSERT INTO tag_revision(world,resource,kind,body,why,at) VALUES(?,?,?,?,?,?)", world, resource, kind, dump(body), why, time.time())
