"""模型调用。真实调用只有一种方式，且默认锁定；模拟调用读取仓库中的手写样例。

这里不做任何重试：重试次数由 run.py 按 SPEC 统一计算，并计入台账。
"""
import json
import os
import shutil
import subprocess
import tempfile

from . import inputs
from .ledger import Stop

USAGE = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


class Network(RuntimeError):
    """没有得到输出。"""


class Claude:
    """本机已登录的 Claude 命令行。不设备用模型：中途换模型会使两组不可比。"""
    simulated = False

    def __init__(self, model, effort, timeout=1500, system=None):
        self.model, self.effort, self.timeout, self.system = model, effort, timeout, system or inputs.SYSTEM

    def call(self, run_id, attempt, prompt):
        msg = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": prompt}]}}
        cmd = [shutil.which("claude") or "claude", "-p", "--model", self.model, "--effort", self.effort, "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "",
               "--system-prompt", self.system, "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"]
        try:
            with tempfile.TemporaryDirectory(prefix="kemai-plan-") as d:             # 空目录：不让命令行读到项目文件
                r = subprocess.run(cmd, input=json.dumps(msg), capture_output=True, text=True, encoding="utf-8", cwd=d, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Network(f"{type(e).__name__}：{str(e)[:200]}") from None
        j = next((x for x in (json.loads(t) for t in reversed(r.stdout.splitlines()) if t.startswith("{")) if x.get("type") == "result"), None)
        u = (j or {}).get("usage") or {}
        info = {"usd": (j or {}).get("total_cost_usd"), "tokens": {k: u[k] for k in USAGE if k in u}, "models": sorted((j or {}).get("modelUsage") or {}), "stop": (j or {}).get("stop_reason")}
        if not j or j.get("is_error") or not j.get("result"):
            say = str((j or {}).get("result") or r.stderr[-300:] or "没有返回结果")
            e = Stop(f"模型服务的用量上限已到：{say[:160]}") if "limit" in say and "hit your" in say or "insufficient_quota" in say else Network(say[:300])
            e.info = info
            raise e
        return j["result"], info


class Mock:
    """模拟数据：不联网、不计费。每次尝试的内容由样例写定。"""
    simulated = True
    model, effort = "模拟", "无"

    def __init__(self, answers):
        self.answers = answers

    def call(self, run_id, attempt, prompt):
        a = self.answers[run_id][attempt - 1]
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, tuple) else (a, {"usd": None, "tokens": {}, "models": ["模拟"], "stop": "end_turn"})


def allowed(base=None):
    """真实调用需要的三件事。返回 (授权内容, 缺少的事项)。"""
    b, miss = inputs.BASE if base is None else base, []
    crit = b / "criteria-1.json"
    ok = b / "criteria-1.confirmed.json"
    if not ok.is_file():
        miss.append("评价标准和两份必要基础清单还没有经教师确认")
    elif inputs.read(ok).get("sha256") != inputs.sha(crit.read_bytes()):
        miss.append("评价标准在确认之后又有改动，需要重新确认")
    if not (b / "input-1/manifest.json").is_file():
        miss.append("规划输入还没有冻结")
    f = b / "authorization.json"
    a = inputs.read(f) if f.is_file() else None
    if not a or not all(a.get(k) for k in ("model", "effort", "usd", "calls", "by")):
        miss.append("负责人还没有批准模型与额度")
    if os.environ.get("KEMAI_PLAN_LOCK"):
        miss.append("本机设置了 KEMAI_PLAN_LOCK，不允许真实调用")
    return a, miss
