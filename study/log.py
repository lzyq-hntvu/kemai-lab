"""个人学习记录：只追加的事件日志。所有状态（证据、待办、偏好）都由日志算出，改正也是追加一条，不覆盖原记录。"""
import json
import sqlite3
import time
import uuid
from datetime import datetime

from kemai.config import VAR

DB = VAR / "learn.db"
KINDS = {"task", "goal", "answer", "build", "hint", "clip_open", "clip_back", "read", "note", "question", "resolve", "self", "ai", "verify", "ext", "handoff", "void"}
DAY = 86400
now = time.time
_c = {}


def con():
    if "c" not in _c or _c["p"] != str(DB):
        DB.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(DB, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS event(id TEXT PRIMARY KEY,at REAL,task TEXT,kind TEXT,data TEXT)")
        c.execute("CREATE INDEX IF NOT EXISTS e1 ON event(at)")
        c.commit()
        _c.update(c=c, p=str(DB))
    return _c["c"]


def add(kind, data=None, task=None, at=None):
    if kind not in KINDS:
        raise ValueError(f"没有这种记录：{kind}")
    s = json.dumps(data or {}, ensure_ascii=False)
    if len(s) > 60000:
        raise ValueError("内容过长，请分成几条保存")
    i = uuid.uuid4().hex[:12]
    con().execute("INSERT INTO event VALUES(?,?,?,?,?)", (i, at or now(), task, kind, s))
    con().commit()
    return i


def events(task=None, kinds=None, raw=False):
    R = [dict(r, data=json.loads(r["data"])) for r in con().execute("SELECT * FROM event ORDER BY at,rowid")]
    if not raw:
        gone = {r["data"].get("ref") for r in R if r["kind"] == "void"}
        R = [r for r in R if r["kind"] != "void" and r["id"] not in gone]
    return [r for r in R if (task is None or r["task"] == task) and (kinds is None or r["kind"] in kinds)]


# ---------------------------------------------------------------- 证据阶梯
LEVEL = ["未知", "接触过", "自己觉得懂了", "有提示或单选做对", "独立做对", "隔天仍能独立做对"]


def evidence(E, kcs, seen=()):
    """每个知识点目前最强的证据。播放、阅读只算“接触过”；没有记录就是未知，不推断为不会。
    只有填空题或亲手搭全的结果才算“独立”，单选做对可能含猜测。"""
    out = {k: {"level": 0, "why": [], "first": None, "last": None, "wrong": None} for k in kcs}

    def up(k, lv, why, at):
        if k not in out:
            return
        x = out[k]
        if lv > x["level"] or lv == x["level"] and lv < 5:
            x["level"], x["why"] = lv, [{"at": at, "text": why}]
        x["last"] = at
    for k, text in seen:
        up(k, 1, text, None)
    for e in E:
        d, at = e["data"], e["at"]
        ks = [k for k in d.get("kcs") or [] if k in out]
        if e["kind"] in ("clip_back", "read"):
            for k in ks:
                up(k, 1, d.get("label") or "看过相关内容", at)
        elif e["kind"] == "self":
            for k in ks:
                up(k, 2, "你自己标记为懂了", at)
        elif e["kind"] == "answer":
            if not d.get("correct"):
                for k in d.get("wrong_kcs") or ks:
                    if k in out:
                        out[k]["wrong"] = {"at": at, "text": d.get("label", "做错过一次")}
                continue
            if d.get("conf") == "guess":
                continue
            ind = d.get("form") != "choice" and not d.get("hinted")
            for k in ks:
                x = out[k]
                if not ind:
                    up(k, 3, d.get("label", "做对") + ("（用过提示）" if d.get("hinted") else "（单选，可能含猜测）"), at)
                elif x["first"] is not None and at - x["first"][0] >= DAY * .75 and x["first"][1] != d.get("item") and _day(at) != _day(x["first"][0]):
                    up(k, 5, d.get("label", "做对") + f"，距首次独立做对 {max(1, round((at - x['first'][0]) / DAY))} 天", at)
                else:
                    up(k, 4, d.get("label", "独立做对"), at)
                    x["first"] = x["first"] or (at, d.get("item"))
                x["wrong"] = None
    for x in out.values():
        x["name"] = LEVEL[x["level"]]
        x.pop("first")
    return out


def _day(t):
    return datetime.fromtimestamp(t).date()


def due(E):
    """独立做对之后第 1、3、7、21 天各回来验证一次；答错则次日再来。"""
    T = {}
    for e in E:
        if e["kind"] != "answer" or not e["task"]:
            continue
        d = e["data"]
        x = T.setdefault(e["task"], {"step": -1, "at": None, "last": 0})
        if d.get("form") == "choice" or d.get("practice"):
            continue
        new_day = not x["last"] or _day(e["at"]) != _day(x["last"])
        if d.get("correct") and not d.get("hinted"):
            if x["step"] < 0 or new_day and e["at"] >= (x["at"] or 0) - DAY / 2:
                x["step"] = min(3, x["step"] + 1)
                x["at"] = e["at"] + [1, 3, 7, 21][x["step"]] * DAY
        else:
            x["step"], x["at"] = 0, e["at"] + DAY
        x["last"] = e["at"]
    return {t: x for t, x in T.items() if x["at"]}


def export():
    return {"app": "kemai-study", "version": 1, "exported": datetime.now().isoformat(timespec="seconds"), "events": events(raw=True)}


def load(data):
    if not isinstance(data, dict) or data.get("app") != "kemai-study" or not isinstance(data.get("events"), list):
        raise ValueError("这不是课脉导出的学习记录")
    n = 0
    for e in data["events"]:
        if e.get("kind") not in KINDS or not isinstance(e.get("data"), dict):
            raise ValueError("文件中有无法识别的记录，未导入任何内容")
    for e in data["events"]:
        n += con().execute("INSERT OR IGNORE INTO event VALUES(?,?,?,?,?)", (str(e["id"])[:40], float(e["at"]), e.get("task"), e["kind"], json.dumps(e["data"], ensure_ascii=False))).rowcount
    con().commit()
    return n
