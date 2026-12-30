"""用 Google Gemini 接口标注。只用标准库；每次调用独立，不联网检索，不使用工具。

密钥只从环境变量 GEMINI_API_KEY 读取，不写入文件、台账或错误信息。云端由网络代理代填时，可以不设。
接口不返回金额，按授权时登记的单价计算；缓存折扣不计，因此只会算多，不会算少。
"""
import json
import os
import urllib.error
import urllib.request

from ..plan.ledger import Stop
from ..plan.model import Network

BASE = "https://generativelanguage.googleapis.com/v1beta/models/"
LEVELS = ("minimal", "low", "medium", "high", "xhigh")


def fail(kind, say, usd=None):
    e = kind(say)
    e.info = {"usd": usd}
    return e


class Gemini:
    simulated = False

    def __init__(self, model, effort, price, timeout=900, system=None):
        self.model, self.effort, self.price, self.timeout, self.system = model.removeprefix("models/"), effort, price, timeout, system
        if effort not in LEVELS:
            raise Stop(f"思考强度只能是 {'、'.join(LEVELS)}")

    def call(self, run_id, attempt, prompt):
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "store": False,           # 不写入项目的请求日志
                "generationConfig": {"responseMimeType": "application/json", "thinkingConfig": {"thinkingLevel": self.effort.upper()}}}
        if self.system:
            body["systemInstruction"] = {"parts": [{"text": self.system}]}
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        q = urllib.request.Request(f"{BASE}{self.model}:generateContent", json.dumps(body).encode(), {"Content-Type": "application/json", **({"x-goog-api-key": key} if key else {})})
        try:
            with urllib.request.urlopen(q, timeout=self.timeout) as r:
                x = json.loads(r.read())
        except urllib.error.HTTPError as e:
            say = self.reason(e, key)
            if e.code == 429:
                raise fail(Network, f"请求过于频繁或额度不足：{say}", 0) from None
            if e.code < 500:                       # 密钥、地区、型号或参数有误，重发也不会成功
                raise fail(Stop, f"Gemini 拒绝了请求（{e.code}）：{say}。没有产生费用。", 0) from None
            raise fail(Network, f"服务暂时不可用（{e.code}）：{say}") from None
        except (OSError, ValueError) as e:         # 含超时：可能已经计费，金额记为不明
            raise fail(Network, f"{type(e).__name__}：{str(e)[:160]}") from None
        return self.read(x)

    @staticmethod
    def reason(e, key):
        try:
            t = json.loads(e.read())["error"]["message"]
        except (OSError, ValueError, KeyError, TypeError):
            t = e.reason
        t = str(t)[:200]
        return t.replace(key, "（密钥）") if key else t

    def read(self, x):
        u, C = x.get("usageMetadata") or {}, x.get("candidates") or [{}]
        n = lambda k: int(u.get(k) or 0)
        usd = (n("promptTokenCount") * self.price[0] + (n("candidatesTokenCount") + n("thoughtsTokenCount")) * self.price[1]) / 1e6 if u else None
        end = C[0].get("finishReason") or (x.get("promptFeedback") or {}).get("blockReason") or "没有返回结果"
        text = "".join(p.get("text", "") for p in (C[0].get("content") or {}).get("parts") or [] if not p.get("thought"))
        info = {"usd": usd, "tokens": {"input_tokens": n("promptTokenCount"), "output_tokens": n("candidatesTokenCount"), "thinking_tokens": n("thoughtsTokenCount")}, "models": [str(x.get("modelVersion") or "").removeprefix("models/")],
                "stop": "max_tokens" if end == "MAX_TOKENS" else "end_turn" if end == "STOP" else "blocked", "why": end}
        return text, info
