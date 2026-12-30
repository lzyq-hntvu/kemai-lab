"""批量标注：先试点，教师认可后才处理其余；逐条保存，可续做，可只重试失败项。

模型从不直接改动草稿和已发布的标签，只产生新的候选。
"""
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from kgbuild.llm import Invalid

from .. import log
from ..plan import model
from ..plan.ledger import Ledger, Stop
from ..plan.run import alone
from . import ask, check, gemini, library, sim
from .store import DB, Err, dump, sha

NET, FIX, RESERVE = 2, 1, .5         # 网络错误最多重发 2 次；结构不合格最多重写 1 次；金额不明的调用按此预留
PILOT = (3, 5)


def home():
    """台账与授权的位置，与学习记录放在一起，不入库。"""
    return Path(os.environ.get("KEMAI_TAG_DIR") or Path(log.path()).parent / "guide-tag")


def authorization():
    """真实调用需要负责人先批准。返回 (授权内容, 缺少的事项)。"""
    f, miss = home() / "authorization.json", []
    a = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    if not a or not all(a.get(k) for k in ("model", "effort", "usd", "calls", "by")):
        miss.append("负责人还没有批准模型与额度")
    elif a.get("provider") == "gemini" and not all(isinstance(a.get(k), (int, float)) and a[k] > 0 for k in ("price_in", "price_out")):
        miss.append("授权中没有写明 Gemini 的单价，无法控制金额")
    if os.environ.get("KEMAI_TAG_LOCK"):
        miss.append("本机设置了 KEMAI_TAG_LOCK，不允许真实调用")
    return a, miss


def ledger(world, limits=None):
    a = limits or (authorization()[0] if world == "real" else None) or {"usd": 10.0, "calls": 100}
    return Ledger(home() / f"ledger-tag{'' if world == 'real' else '-sim'}.jsonl", a["usd"], a["calls"] if world == "real" or limits else 10 ** 6, RESERVE)


def extra(db):
    """模拟世界中，已经补入示例转写的资源。"""
    return db.last("sim", "extra") or []


# ---------------------------------------------------------------- 批次
def create(world, resources, pilot, title=None, who=None):
    """建批次。只登记，不调用模型。"""
    resources = list(dict.fromkeys(resources))
    pilot = [r for r in dict.fromkeys(pilot or [])]
    for r in resources:
        library.get(r)
    if not resources:
        raise Err("还没有选择资源")
    if not set(pilot) <= set(resources):
        raise Err("试点条目应从所选资源中挑")
    if len(resources) <= PILOT[1]:
        pilot = resources                       # 总共不超过 5 条时，整批就是试点
    elif not PILOT[0] <= len(pilot) <= PILOT[1]:
        raise Err(f"请先选 {PILOT[0]} 到 {PILOT[1]} 条试点")
    a = authorization()[0] if world == "real" else {"model": "模拟", "effort": "无"}
    with DB() as db:
        i = f"{world}-{uuid.uuid4().hex[:8]}"
        n = db.run("SELECT COUNT(*) FROM tag_batch WHERE world=?", world).fetchone()[0] + 1
        b = {"id": i, "no": n, "world": world, "title": title or f"第 {n} 批", "model": (a or {}).get("model"), "effort": (a or {}).get("effort"), "vocab": ask.vocab(db, world)["version"], "words": ask.vocab(db, world), "by": who}
        db.run("INSERT INTO tag_batch VALUES(?,?,?,?)", i, world, dump(b), time.time())
        order = pilot + [r for r in resources if r not in pilot]
        for k, r in enumerate(order):
            db.run("INSERT INTO tag_item VALUES(?,?,?,?,?,?,?)", i, r, k, "pilot" if r in pilot else "rest", "todo", "", None)
    return i


def batch(db, bid):
    b = db.one("SELECT * FROM tag_batch WHERE id=?", bid)
    if not b:
        raise Err("没有这个批次")
    return {**b["body"], "at": b["at"], "approved": db.last(b["world"], f"approve:{bid}"), "items": db.all("SELECT * FROM tag_item WHERE batch=? ORDER BY pos", bid)}


def approve(bid, ok, note=""):
    """教师看过试点后决定是否继续。不认可时，其余条目不会被处理。"""
    with DB() as db:
        b = batch(db, bid)
        P = [x for x in b["items"] if x["phase"] == "pilot"]
        if any(x["status"] == "todo" for x in P):
            raise Err("试点还没有做完")
        if ok:
            for x in P:
                c = x["candidate"] and db.one("SELECT status FROM tag_candidate WHERE id=?", x["candidate"])
                if c and c["status"] == "pending":
                    raise Err(f"试点中的“{library.get(x['resource'])['title']}”还没有处理。请逐条采纳或拒绝后再决定")
        elif not note.strip():
            raise Err("请写明哪里不合适")
        db.note(b["world"], f"approve:{bid}", {"ok": bool(ok), "note": note.strip(), "at": time.time()})


def pending(b, retry):
    """这一次要处理的条目。教师认可之前只有试点。"""
    ok = (b["approved"] or {}).get("ok")
    return [x for x in b["items"] if (x["phase"] == "pilot" or ok) and x["status"] == ("failed" if retry else "todo")]


# ---------------------------------------------------------------- 运行
class Runner:
    def __init__(self, bid, backend=None, limits=None, stop=None):
        with DB() as db:
            self.b = batch(db, bid)
        self.world, self.stop = self.b["world"], stop or threading.Event()
        if self.world == "real" and (backend is None or not backend.simulated):
            a, miss = authorization()
            if miss:
                raise Stop("还不能进行真实标注：" + "；".join(miss))
            if self.b["model"] and (self.b["model"], self.b["effort"]) != (a["model"], a["effort"]):
                raise Stop("批次登记的模型与当前授权不同，请新建一批")
            backend = backend or (gemini.Gemini(a["model"], a["effort"], (a["price_in"], a["price_out"]), 900, ask.SYSTEM) if a.get("provider") == "gemini" else model.Claude(a["model"], a["effort"], 900, ask.SYSTEM))
        if self.world == "sim" and backend and not backend.simulated:
            raise Stop("模拟批次不能调用真实模型")
        self.be = backend or sim.Backend()
        self.L = ledger(self.world, limits)
        self.v = self.b["words"]

    def run(self, retry=False):
        """处理到试点结束、全部完成、额度用尽或收到停止为止。返回处理了几条。"""
        n, lost = 0, 0
        with alone(home(), "标注"):
            for x in pending(self.b, retry):
                if self.stop.is_set():
                    break
                status, why, cand = self.item(x["resource"])
                with DB() as db:
                    db.run("UPDATE tag_item SET status=?,why=?,candidate=? WHERE batch=? AND resource=?", status, why, cand, self.b["id"], x["resource"])
                n += 1
                lost = lost + 1 if why.startswith("没有得到模型的回答") else 0
                if lost == 2:
                    raise Stop("连续两条没有得到模型的回答，先停下。检查网络后可从这里续做。")
        return n

    def item(self, rid):
        """返回 (状态, 原因, 候选编号)。额度用尽时抛 Stop，条目保持未处理。"""
        with DB() as db:
            ex, known = extra(db), db.last(self.world, f"exempt:{rid}")
        if known and known["on"]:
            return "skipped", f"无需标注：{known['why']}", None
        r = library.get(rid)
        try:
            ev = library.evidence(rid, self.world, ex)
        except (Err, OSError, ValueError, KeyError) as e:
            return "skipped", f"待人工归类：证据无法读取（{e if isinstance(e, Err) else type(e).__name__}）", None
        fp = ask.finger(rid, ev, self.v, self.be.model, self.be.effort)
        with DB() as db:
            old = db.one("SELECT id FROM tag_candidate WHERE world=? AND finger=?", self.world, fp)
            db.run("INSERT OR IGNORE INTO tag_evidence VALUES(?,?,?)", ev["sha"], rid, dump(ev))
        if old:
            return "done", "各项条件都没有变，沿用已有候选", old["id"]
        try:
            body = self.make(r, ev)
        except Invalid as e:
            return "failed", f"重写一次后仍不合格：{str(e)[:300]}", None
        except model.Network as e:
            return "failed", f"没有得到模型的回答：{str(e)[:200]}", None
        return "done", "", self.save(rid, fp, ev, body)

    def save(self, rid, fp, ev, body):
        i, want = f"c{uuid.uuid4().hex[:10]}", sha(body)
        with DB() as db:
            db.run("INSERT INTO tag_candidate VALUES(?,?,?,?,?,?,?,?,?,?,?)", i, self.world, rid, self.b["id"], fp, ev["sha"], dump(body), want, "pending", "", time.time())
        with DB() as db:                            # 写完重新读一遍，与模型结果比对
            if sha(db.one("SELECT body FROM tag_candidate WHERE id=?", i)["body"]) != want:
                raise Stop(f"{rid} 写入后读回的内容不一致，已停下")
        return i

    def make(self, r, ev):
        """按依据等级决定问什么。高依据先切块再匹配；中依据整段匹配；低依据只看标题。"""
        base = {"resource_id": r["resource_id"], "level": ev["level"], "basis": ev["kind"], "simulated": bool(ev.get("simulated") or self.be.simulated), "vocab": self.v["version"]}
        if ev["level"] == "低":
            tags, none = self.ask(r, ev, "title", ask.title(r), lambda t: check.title(t, ev))
            return {**base, "blocks": [], "none": none, "tags": number(tags), "new_words": []}
        S = ev["segs"]
        blocks = self.ask(r, ev, "chunk", ask.chunk(r, ev), lambda t: check.chunk(t, ev)) if ev["level"] == "高" else [{"id": "b1", "title": "题干概述", "from": S[0]["id"], "to": S[-1]["id"]}]
        blocks, tags, news = self.ask(r, ev, "match", ask.match(r, ev, blocks, self.v), lambda t: check.match(t, ev, blocks, self.v))
        if ev["level"] == "中":
            tags = [{**t, "doubt": True} if t["field"] != "nodes" else t for t in tags]          # 只有概述，其他标签一律待核
        main = {t["block"] for t in tags if t["field"] == "nodes" and t["role"] == "主要讲"}
        for b in blocks:
            I = ask.inside(ev, b)
            b.update({"s": I[0]["s"], "e": I[-1]["e"]} if ev["unit"] == "秒" else {"page": I[0]["page"], "to_page": I[-1]["page"]} if ev["unit"] == "页" else {})
            b["clip"] = ev["unit"] == "秒" and b["id"] in main and len(blocks) > 1
        return {**base, "blocks": blocks, "none": None, "tags": number(tags), "new_words": news}

    def ask(self, r, ev, step, prompt, judge):
        """一步提问。已得到的合格回答会保存，续做时直接使用。"""
        rid = r["resource_id"]
        key = sha([prompt, self.be.model, self.be.effort])
        with DB() as db:
            old = db.one("SELECT raw FROM tag_call WHERE finger=? AND ok=1 AND step=? ORDER BY id DESC", key, step)
        if old:
            return judge(old["raw"])
        err = ""
        for n in range(1, FIX + 2):
            text, info = self.send(r, ev, step, n, prompt + (f"\n\n上一次的输出有以下问题：\n{err}\n\n请改正后重新输出完整的 JSON 对象。" if err else ""))
            try:
                if info.get("stop") == "max_tokens":
                    raise Invalid("输出过长被截断")
                if info.get("stop") == "blocked":
                    raise Invalid(f"模型中止了输出（{info.get('why')}）")
                out, err = judge(text), ""
            except Invalid as e:
                out, err = None, str(e)[:1500]
            except (KeyError, TypeError, AttributeError, ValueError) as e:
                out, err = None, f"输出格式有误（{type(e).__name__}）"
            with DB() as db:
                db.run("INSERT INTO tag_call(batch,resource,step,finger,ok,raw,errors,info,at) VALUES(?,?,?,?,?,?,?,?,?)", self.b["id"], rid, step, key, int(not err), text, dump(err), dump(info), time.time())
            if not err:
                return out
        raise Invalid(err)

    def send(self, r, ev, step, n, prompt):
        for k in range(NET + 1):
            s = self.L.state()
            if s["usd"] + (s["unknown"] + 1) * RESERVE > s["max_usd"] and s["unknown"]:
                raise Stop(f"有 {s['unknown']} 次调用金额不明，按每次 {RESERVE} 美元预留后已超出上限。请核对后再继续。")
            call = self.L.begin(step, f"{self.b['id']}/{r['resource_id']}", f"第 {n} 次" + (f"，重发 {k}" if k else ""))
            try:
                if self.be.simulated:
                    text, u = self.be.call(r, step, n, prompt, ev, self.v)
                else:
                    text, u = self.be.call(r["resource_id"], n, prompt)
            except (model.Network, Stop) as e:
                self.L.end(call, False, getattr(e, "info", {}).get("usd"), error=str(e)[:300])
                if isinstance(e, Stop) or k == NET:
                    raise
                if not self.be.simulated:
                    time.sleep(10 * 3 ** k)
                continue
            self.L.end(call, True, u["usd"], tokens=u["tokens"], models=u["models"])
            if not self.be.simulated and not any(m == self.be.model or m.startswith(self.be.model + "-") for m in u["models"]):
                raise Stop(f"返回的模型是 {'、'.join(u['models']) or '未知'}，与批准的不一致，已停下")
            return text, u


def number(tags):
    N = ask.nodes()
    for k, t in enumerate(tags, 1):
        t["key"] = f"t{k}"
        if t["field"] == "nodes" and check.norm(re.sub(r"（.*?）", "", N[t["value"]]["name"])) not in check.norm(t["quote"]):
            t["unnamed"] = True         # 摘录里没有直接出现名称，只提醒教师多看一眼
    return tags


# ---------------------------------------------------------------- 页面上的后台运行
NOW = {}


def start(bid, retry=False, backend=None):
    t = NOW.get("thread")
    if t and t.is_alive():
        raise Err("已有一批正在处理")
    R = Runner(bid, backend)
    if not pending(R.b, retry):
        raise Err("没有失败的条目" if retry else "没有可以处理的条目。试点做完后，要先认可才能继续")
    NOW.update(batch=bid, error=None, stop=R.stop)

    def go():
        try:
            R.run(retry)
        except Stop as e:
            NOW["error"] = str(e)
        except Exception as e:
            NOW["error"] = f"处理中断（{type(e).__name__}：{str(e)[:120]}）。已完成的都已保存。"
    NOW["thread"] = threading.Thread(target=go, daemon=True)
    NOW["thread"].start()


def progress():
    t = NOW.get("thread")
    return {"batch": NOW.get("batch"), "running": bool(t and t.is_alive()), "error": NOW.get("error")}
