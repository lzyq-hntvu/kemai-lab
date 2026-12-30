"""三对运行：预先随机定序、逐次串行、保存每次尝试、断点续做、写后只读。

目录（默认 var/guide/plan，可用 KEMAI_PLAN_DIR 改到别处）：
  ledger-plan.jsonl                           规划的调用台账（模拟实验各记各的，不占额度）
  <实验>/experiment.json                      运行前写定的规程，之后不改
  <实验>/events.jsonl                         只追加：完成、暂停、封存、揭示……
  <实验>/runs/<A1…B3>/                        meta.json input.json prompt.txt attempts/ output.json seal.json
"""
import contextlib
import json
import os
import random
import re
import secrets
import stat
import time
from pathlib import Path

from kgbuild.llm import Invalid

from .. import data
from . import check, inputs, model
from .ledger import Ledger, Stop

NET, FIX = 2, 1         # 每次尝试最多重发 2 次；结构不合格最多重写 1 次


def root():
    return Path(os.environ.get("KEMAI_PLAN_DIR") or data.ROOT / "var/guide/plan")


@contextlib.contextmanager
def alone(d=None, what="规划"):
    """同一时间只允许一个程序发起调用。进程结束后系统自动放开，不会留下死锁。"""
    d = d or root()
    d.mkdir(parents=True, exist_ok=True)
    f = open(d / "run.lock", "a+")
    try:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop(f"另一个程序正在运行{what}，请等它结束") from None
        yield
    finally:
        f.close()


def once(p, x):
    """只写一次，随后设为只读。"""
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "x", encoding="utf-8", newline="\n") as f:
        f.write(x if isinstance(x, str) else inputs.dump(x))
    p.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


class Tampered(data.Invalid):
    pass


class Experiment:
    def __init__(self, xid):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", xid or ""):
            raise data.Invalid(["实验编号只能用小写字母、数字和连字符"])
        self.id, self.dir = xid, root() / xid
        if not (self.dir / "experiment.json").is_file():
            raise data.Invalid([f"没有实验 {xid}"])
        self.x = inputs.read(self.dir / "experiment.json")
        self.simulated = self.x["simulated"]
        self.limits = self.x["limits"]          # 真实运行时换成当前授权的额度，便于调高后续做

    # ---------------------------------------------------------------- 建立
    @classmethod
    def create(cls, xid, backend, limits, title="", version=1, pairs=3, seed=None, base=None):
        fz, crit = inputs.Frozen(version, base), Path(base or inputs.BASE) / "criteria-1.json"
        d, seed = root() / xid, secrets.randbits(32) if seed is None else seed
        if (d / "experiment.json").exists():
            raise data.Invalid([f"实验 {xid} 已存在"])
        rnd = random.Random(seed)
        P = [{"pair": k, "order": rnd.sample([f"A{k}", f"B{k}"], 2)} for k in range(1, pairs + 1)]
        blind = [{"pair": k, **dict(zip("XY", rnd.sample([f"A{k}", f"B{k}"], 2)))} for k in range(1, pairs + 1)]
        c = inputs.read(crit)
        once(d / "experiment.json", {
            "id": xid, "title": title, "simulated": backend.simulated, "created_at": time.time(), "input_version": version, "input_manifest_sha256": fz.sha,
            "criteria": {"version": c["version"], "sha256": inputs.sha(crit.read_bytes()), "status": "confirmed" if (crit.with_name("criteria-1.confirmed.json")).is_file() else "draft"},
            "model": backend.model, "effort": backend.effort, "seed": seed, "pairs": P, "limits": limits,
            "marks": {r: secrets.token_hex(4) for p in P for r in p["order"]},          # 只用来区分本地记录，不写入提示词
            "rules": {"网络重试": NET, "结构重试": FIX, "代表结果": "最先两份都通过校验的一对中方案 B 的结果；没有一对完整时依次取 B1、B2、B3 中第一份通过校验的"}})
        once(d / "criteria.json", crit.read_text(encoding="utf-8"))          # 评阅始终使用建立实验时的那一份
        once(d / "blind.json", {"pairs": blind})
        x = cls(xid)
        x.event("created")
        return x

    def frozen(self, base=None):
        f = inputs.Frozen(self.x["input_version"], base)
        if f.sha != self.x["input_manifest_sha256"]:
            raise data.Invalid(["冻结的输入与建立实验时不同"])
        return f

    def criteria(self):
        b = (self.dir / "criteria.json").read_bytes()
        if inputs.sha(b) != self.x["criteria"]["sha256"]:
            raise Tampered([f"{self.id}：评价标准与建立实验时不符，拒绝使用"])
        return json.loads(b)

    # ---------------------------------------------------------------- 事件
    def event(self, kind, **kw):
        with open(self.dir / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": kind, "at": time.time(), **kw}, ensure_ascii=False) + "\n")

    def events(self, *kinds):
        p = self.dir / "events.jsonl"
        E = [json.loads(t) for t in p.read_text(encoding="utf-8").splitlines() if t.strip()] if p.exists() else []
        return [e for e in E if not kinds or e["kind"] in kinds]

    def paused(self):
        return next(iter(self.events("paused")), None)

    def ledger(self):
        L = self.limits
        return Ledger(self.dir / "ledger.jsonl" if self.simulated else root() / "ledger-plan.jsonl", L["usd"], L["calls"])

    # ---------------------------------------------------------------- 运行
    def run(self, backend, only=None, rest=False, fz=None):
        """默认只跑第一对，便于按实际用量推算；rest=True 时跑其余各对。only 指定单独一次。"""
        if backend.simulated != self.simulated:
            raise Stop("模拟实验与真实实验不能混用同一条记录")
        if not self.simulated and (backend.model, backend.effort) != (self.x["model"], self.x["effort"]):
            raise Stop("模型或思考强度与建立实验时不同")
        if p := self.paused():
            raise Stop(f"实验已暂停：{p['why']}。是否重新开始由负责人决定。")
        todo = [only] if only else [r for p in self.x["pairs"][:None if rest else 1] for r in p["order"]]
        if only and only not in self.x["marks"]:
            raise data.Invalid([f"没有运行编号 {only}"])
        fz = fz or self.frozen()
        with alone():
            for r in todo:
                if r not in {e["run"] for e in self.events("run")}:
                    self.one(r, backend, fz)
        return self.status()

    def one(self, r, backend, fz):
        d, cond = self.dir / "runs" / r, r[0]
        pair = next(p for p in self.x["pairs"] if r in p["order"])
        prompt = fz.prompt(cond)
        if not (d / "prompt.txt").exists():
            once(d / "prompt.txt", prompt)
            once(d / "input.json", {"prompt_version": fz.manifest["prompt_version"], "prompt_sha256": inputs.sha(prompt), "system_sha256": inputs.sha(inputs.SYSTEM), "shared_input_sha256": fz.manifest["shared_input_sha256"],
                                    "files": {f: fz.manifest["files"][f] for f in (inputs.FILES if cond == "B" else inputs.SHARED)}})
        elif inputs.sha((d / "prompt.txt").read_bytes()) != inputs.sha(prompt):
            raise Tampered([f"{r}：提示词与上次不同，不能续做"])
        out, err, A, reused = None, "", [], 0
        for n in range(1, FIX + 2):
            f = d / "attempts" / f"{n}.json"
            reused += f.exists()
            if not f.exists():
                once(f, self.send(r, n, prompt + (f"\n\n# 上一次输出不合要求\n\n{err}\n\n请改正后重新输出完整的 JSON 对象。" if err else ""), backend, fz))
            a = inputs.read(f)
            A.append(a)
            self.same_model(r, a, backend)
            if not a["error"]:
                out = check.structure(a["output"], fz)
                break
            err = a["error"]
        for f in ("output.json", "meta.json", "seal.json"):          # 上次恰在收尾时中断：由保存的各次尝试重新生成
            if (d / f).exists():
                (d / f).chmod(stat.S_IREAD | stat.S_IWRITE)
                (d / f).unlink()
        if out:
            once(d / "output.json", out)
        usd = [a["usd"] for a in A]
        once(d / "meta.json", {"run_id": r, "condition": cond, "pair": pair["pair"], "turn": pair["order"].index(r) + 1, "mark": self.x["marks"][r], "simulated": self.simulated, "status": "ok" if out else "invalid",
                               "requested_model": self.x["model"], "resolved_models": A[-1]["models"], "effort": self.x["effort"], "via": "模拟样例" if self.simulated else "Claude 命令行，每次重新发起",
                               "started_at": A[0]["at"], "finished_at": A[-1]["at"] + A[-1]["seconds"], "seconds": round(sum(a["seconds"] for a in A), 1), "attempts": len(A), "reused_attempts": reused, "network_retries": sum(a["network_retries"] for a in A),
                               "tokens": {k: sum(a["tokens"].get(k, 0) for a in A) for k in model.USAGE} if any(a["tokens"] for a in A) else None, "usd_list_price": None if None in usd else round(sum(usd), 5), "usd_paid": None,
                               "quality": check.quality(out, cond, fz) if out else []})
        S = {str(p.relative_to(d)).replace("\\", "/"): inputs.sha(p.read_bytes()) for p in sorted(d.rglob("*")) if p.is_file()}
        S.pop("seal.json", None)
        once(d / "seal.json", S)
        self.event("run", run=r, status="ok" if out else "invalid", seal=inputs.sha((d / "seal.json").read_bytes()))

    def send(self, r, n, prompt, backend, fz):
        """一次尝试：最多重发 NET 次，直到得到输出。每次都先记账。中断后续做时，已发生的次数仍在台账中。"""
        L = self.ledger()
        for k in range(NET + 1):
            call, t0 = L.begin(r[0], f"{self.id}/{r}", f"attempt {n}" + (f" resend {k}" if k else "")), time.time()
            try:
                text, u = backend.call(r, n, prompt)
            except (model.Network, Stop) as e:
                L.end(call, False, getattr(e, "info", {}).get("usd"), error=str(e)[:300])
                if isinstance(e, Stop):
                    raise
                if k == NET:
                    raise Stop(f"{r}：连续 {NET + 1} 次没有得到输出（{str(e)[:120]}）。记录已保存，恢复后用同一命令续做。") from None
                if not backend.simulated:
                    time.sleep(10 * 3 ** k)
                continue
            err = ""
            try:
                check.structure(text, fz)
            except Invalid as e:
                err = str(e)[:1500]
            if not err and u.get("stop") == "max_tokens":
                err = "输出过长被截断"
            L.end(call, True, u["usd"], tokens=u["tokens"], models=u["models"])
            return {"attempt": n, "at": t0, "seconds": round(time.time() - t0, 1), "network_retries": k, "cached": False, "prompt_sha256": inputs.sha(prompt), "output": text, "output_sha256": inputs.sha(text), "error": err, "usd": u["usd"], "tokens": u["tokens"], "models": u["models"], "stop": u.get("stop")}

    def same_model(self, r, a, backend):
        """返回的模型与约定的、与先前各次的都须一致。"""
        first = next((e["models"] for e in self.events("model")), None)
        if first is None:
            self.event("model", models=a["models"], run=r)
        if not a["models"] or a["models"] != (first or a["models"]) or not self.simulated and not any(m == self.x["model"] or m.startswith(self.x["model"] + "-") for m in a["models"]):
            why = f"{r} 返回的模型是 {'、'.join(a['models']) or '未知'}，与约定的 {'、'.join(first or [self.x['model']])} 不一致"
            self.event("paused", why=why)
            raise Stop(f"已暂停：{why}。由负责人核算额度后决定是否重跑。")

    # ---------------------------------------------------------------- 读取
    def load(self, r):
        """逐个核对校验值，不符就拒绝。未完成时返回 None。"""
        d = self.dir / "runs" / r
        done = next((e for e in self.events("run") if e["run"] == r), None)
        if not done:
            return None
        try:
            raw = (d / "seal.json").read_bytes()
        except OSError:
            raise Tampered([f"{r}：校验清单缺失，拒绝展示"]) from None
        bad = [] if inputs.sha(raw) == done["seal"] else [f"{r}：校验清单被改动，拒绝展示"]
        S = json.loads(raw)
        have = {str(p.relative_to(d)).replace("\\", "/") for p in d.rglob("*") if p.is_file()} - {"seal.json"}
        bad += [f"{r}/{f}：与保存时不符，拒绝展示" for f, s in S.items() if f not in have or inputs.sha((d / f).read_bytes()) != s] + [f"{r}/{f}：不属于原始记录" for f in sorted(have - set(S))]
        if bad:
            raise Tampered(bad)
        m = inputs.read(d / "meta.json")
        return {"meta": m, "input": inputs.read(d / "input.json"), "output": inputs.read(d / "output.json") if m["status"] == "ok" else None, "attempts": [inputs.read(d / f) for f in sorted(S) if f.startswith("attempts/")]}

    def status(self):
        done = {e["run"]: e["status"] for e in self.events("run")}
        return {"runs": {r: done.get(r, "todo") for r in self.x["marks"]}, "paused": (self.paused() or {}).get("why"), "budget": self.ledger().state(), "complete": len(done) == len(self.x["marks"])}

    def valid(self):
        s = self.status()["runs"]
        return [p["pair"] for p in self.x["pairs"] if all(s[r] == "ok" for r in p["order"])]

    def showcase(self):
        """现场展示取哪一份。规则写在 experiment.json 中，与结果好坏无关。"""
        s = self.status()["runs"]
        if v := self.valid():
            return f"B{v[0]}", f"第 {v[0]} 对是最先两份都通过校验的一对，展示其中方案 B 的一份"
        r = next((r for r in (f"B{p['pair']}" for p in self.x["pairs"]) if s[r] == "ok"), None)
        return (r, "没有一对完整，依次取 B 组中第一份通过校验的") if r else (None, "没有通过校验的结果，取消这一环节")

    def forecast(self):
        """按已完成的运行推算剩余用量。"""
        M = [self.load(r)["meta"] for r, s in self.status()["runs"].items() if s != "todo"]
        use, left = {c: [m["usd_list_price"] for m in M if m["condition"] == c] for c in "AB"}, [r for r, s in self.status()["runs"].items() if s == "todo"]
        if any(None in v for v in use.values()) or any(not use[r[0]] for r in left):
            return {"left": len(left), "usd": None}
        return {"left": len(left), "usd": round(sum(max(use[r[0]]) for r in left), 2)}


def listing():
    return [Experiment(p.parent.name) for p in sorted(root().glob("*/experiment.json"), key=lambda p: (inputs.read(p)["created_at"], p.parent.name))]
