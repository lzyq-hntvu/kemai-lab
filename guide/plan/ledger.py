"""调用台账与额度。规划与标注各记一本，互不占用；只追加，调用前先落笔。"""
import json
import time
from pathlib import Path


class Stop(RuntimeError):
    """停在可以续做的位置。"""


class Ledger:
    def __init__(self, path, usd=10.0, calls=15, reserve=1.5):
        self.path, self.usd, self.calls, self.reserve = Path(path), usd, calls, reserve
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def rows(self):
        return [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()] if self.path.exists() else []

    def _add(self, r):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()

    def state(self):
        """calls 包含失败、重试和中途断掉的调用。usd 只含已知金额；unknown 是金额不明的次数。"""
        begin, end = {}, {}
        for r in self.rows():
            (begin if r["kind"] == "begin" else end)[r["call"]] = r
        known = [e["usd"] for e in end.values() if e.get("usd") is not None]
        by = {}
        for c, e in end.items():
            if e.get("usd"):                        # 被拒绝的调用是 0 元，不能据此把预留降为 0
                k = begin[c]["what"]
                by[k] = max(by.get(k, 0), e["usd"])
        return {"calls": len(begin), "max_calls": self.calls, "usd": round(sum(known), 5), "max_usd": self.usd, "unknown": len(begin) - len(known), "open": sorted(set(begin) - set(end)), "highest": by}

    def begin(self, what, run_id, tag):
        """额度不足以再付一次同类调用时停止，不发起调用。"""
        s = self.state()
        if s["calls"] >= self.calls:
            raise Stop(f"已到调用次数上限 {self.calls} 次（重试也计入）。记录已保存，调高上限后可从这里续做。")
        need = s["highest"].get(what, self.reserve)
        if s["usd"] + need > self.usd:
            raise Stop(f"剩余额度不够再调用一次：已用 {s['usd']:.2f} 美元，预留 {need:.2f} 美元，上限 {self.usd:.2f} 美元（均按标价）。记录已保存，可从这里续做。")
        call = s["calls"] + 1
        self._add({"kind": "begin", "call": call, "what": what, "run": run_id, "tag": tag, "at": time.time(), "reserved": need})
        return call

    def end(self, call, ok, usd=None, **kw):
        self._add({"kind": "end", "call": call, "ok": ok, "usd": usd, "at": time.time(), **kw})
