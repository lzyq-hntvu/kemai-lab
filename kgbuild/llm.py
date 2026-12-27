"""模型调用：统一接口、内容寻址缓存、失败重试、预算控制、逐次记录。

缓存键由模型、系统提示、提示词、图像与盐共同决定。中断后重跑只会补未完成的调用；
改动一条提示词，只会使用到它的调用失效。
"""
import base64
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .ws import now, sha

PROMPTS = Path(__file__).parent / "prompts"


class Budget(RuntimeError):
    pass


class Invalid(ValueError):
    """模型输出不符合约定；信息会附回给模型重试。"""


def prompt(name, **kw):
    t = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    for k, v in kw.items():
        t = t.replace("{{" + k + "}}", str(v))
    left = re.findall(r"\{\{(\w+)\}\}", t)
    if left:
        raise KeyError(f"提示词 {name} 缺少变量 {left}")
    return t


def parse_json(t):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t.strip())
    a, b = min((i for i in (t.find("{"), t.find("[")) if i >= 0), default=-1), max(t.rfind("}"), t.rfind("]"))
    if a < 0:
        raise Invalid("输出中没有 JSON")
    s = t[a:b + 1]
    try:
        return json.loads(s, strict=False)
    except ValueError:
        s2 = re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", s)          # LaTeX 反斜杠未转义
        s2 = re.sub(r",\s*([}\]])", r"\1", s2)
        try:
            return json.loads(s2, strict=False)
        except ValueError as e:
            raise Invalid(f"JSON 无法解析：{e}") from None


class LLM:
    def __init__(self, ws):
        self.ws, self.cfg = ws, ws.cfg
        self.b = self.cfg["backend"]
        self.dir = ws.p("cache/llm")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.log = ws.p("calls.jsonl")
        self.lock = threading.Lock()
        self._lang, self.used = None, set()
        self.spent = sum(r.get("usd", 0) for r in self.calls())
        self.cwd = tempfile.mkdtemp(prefix="kgbuild-")            # 空目录，避免命令行工具读入任何项目文件

    def calls(self):
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines() if x.strip()] if self.log.exists() else []

    def language(self):
        """中文教材不加说明；其他语种要求沿用教材语言。config.language 可指定，如 "中文"。"""
        if self._lang is None:
            t = "".join(b["text"] for b in self.ws.read("book/blocks.json", [])[:200])
            zh = not t or sum("\u4e00" <= c <= "\u9fff" for c in t) > len(t) * .2
            want = self.cfg["language"] or ("" if zh else "与教材正文相同的语言")
            self._lang = f" 除 JSON 键名和规定的枚举值外，所有文字用{want}书写；引文始终逐字照抄原文。" if want else ""
        return self._lang

    # ---- 单次
    def ask(self, role, text, system="", images=(), check=None, tag="", salt=""):
        """返回 check(输出文本) 的结果；check 抛 Invalid 时把错误告诉模型再试。"""
        model, err, last = self.cfg["models"][role], "", None
        if role != "transcribe":
            system += self.language()
        for n in range(self.b["retries"] + 1):
            t = text + (f"\n\n上一次输出不合要求：{err}\n请改正后重新输出完整结果。" if err else "")
            key = sha(json.dumps([model, system, t, [sha(i) for i in images], self.cfg["salt"], salt, n], ensure_ascii=False))
            f = self.dir / key[:2] / f"{key}.json"
            self.used.add(key[:16])
            if f.exists():
                out = json.loads(f.read_text(encoding="utf-8"))["output"]
            else:
                if self.spent >= self.b["budget_usd"]:
                    raise Budget(f"已达到预算上限 {self.b['budget_usd']} 美元（按标价）。调高 backend.budget_usd 后可从断点继续。")
                out = self._live(model, role, system, t, images, tag, key, f, n)
            try:
                return check(out) if check else out
            except Invalid as e:
                err = last = str(e)[:600]
        raise Invalid(f"{tag}：重试后仍不合要求：{last}")

    def _live(self, model, role, system, text, images, tag, key, f, attempt):
        if self.b["kind"] == "replay":
            raise RuntimeError(f"回放模式下没有这次调用的存档（{tag or role}）。输入或提示词已改变，请配置真实模型后再运行。")
        fn, wait = {"claude-cli": self._cli, "openai": self._openai}[self.b["kind"]], 5
        for i in range(self.b["retries"] + 1):
            t0 = time.time()
            try:
                out, u = fn(model, system, text, images)
                break
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
                self._rec(dict(at=now(), role=role, tag=tag, model=model, key=key[:16], ok=False, error=str(e)[:300], sec=round(time.time() - t0, 1)))
                if re.search(r"hit your .*limit|insufficient_quota", str(e)):
                    raise Budget(f"模型服务的用量上限已到：{str(e)[:120]}。恢复后重跑同一命令即可续做。") from None
                if i == self.b["retries"]:
                    raise RuntimeError(f"模型调用失败（{tag or role}）：{str(e)[:300]}") from None
                time.sleep(wait)
                wait *= 3
        f.parent.mkdir(exist_ok=True)
        rec = dict(at=now(), role=role, tag=tag, model=model, key=key[:16], ok=True, attempt=attempt, sec=round(time.time() - t0, 1), **u)
        tmp = f.with_suffix(f".{threading.get_ident()}")
        tmp.write_text(json.dumps({"meta": rec, "system": system, "prompt": text, "images": [sha(i) for i in images], "output": out}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, f)
        self._rec(rec)
        return out

    def _rec(self, r):
        with self.lock:
            self.spent += r.get("usd", 0)
            with open(self.log, "a", encoding="utf-8") as g:
                g.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ---- 后端
    def _cli(self, model, system, text, images):
        c = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(i).decode()}} for i in images]
        msg = {"type": "user", "message": {"role": "user", "content": c + [{"type": "text", "text": text}]}}
        r = subprocess.run(["claude", "-p", "--model", model, "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "", "--system-prompt", system or "按要求完成任务。",
                            "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"],
                           input=json.dumps(msg), capture_output=True, text=True, encoding="utf-8", cwd=self.cwd, timeout=self.b["timeout"])
        j = next((x for x in (json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")) if x.get("type") == "result"), None)
        if not j or j.get("is_error") or not j.get("result"):
            raise RuntimeError((j or {}).get("result") or r.stderr[-300:] or "没有返回结果")
        if j.get("stop_reason") == "max_tokens":
            raise RuntimeError("输出过长被截断")
        u = j["usage"]
        return j["result"], {"in": u["input_tokens"] + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0), "out": u["output_tokens"], "usd": round(j.get("total_cost_usd", 0), 5), "resolved": ",".join(j.get("modelUsage", {}))}

    def _openai(self, model, system, text, images):
        base, key = os.environ.get(self.b["base_url_env"]), os.environ.get(self.b["api_key_env"], "")
        if not base:
            raise RuntimeError(f"未设置环境变量 {self.b['base_url_env']}")
        c = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(i).decode()}} for i in images] + [{"type": "text", "text": text}]
        body = {"model": model, "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": c if images else text}]}
        q = urllib.request.Request(base.rstrip("/") + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            j = json.load(urllib.request.urlopen(q, timeout=self.b["timeout"]))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"HTTP {e.code}：{e.read()[:200].decode(errors='replace')}") from None
        ch, u = j["choices"][0], j.get("usage") or {}
        if ch.get("finish_reason") == "length":
            raise RuntimeError("输出过长被截断")
        return ch["message"]["content"], {"in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0), "usd": 0, "resolved": j.get("model", model)}

    # ---- 并行
    def map(self, stage, items, fn, label=str):
        """并行执行；个别失败不影响其余，最后统一报告，重跑时只补失败项。"""
        out, bad, t0, n = {}, [], time.time(), 0
        with ThreadPoolExecutor(self.b["parallel"]) as ex:
            fs = {ex.submit(fn, x): (i, x) for i, x in enumerate(items)}
            for f in as_completed(fs):
                i, x = fs[f]
                n += 1
                try:
                    out[i] = f.result()
                except Budget:
                    for g in fs:
                        g.cancel()
                    raise
                except Exception as e:  # noqa: BLE001 —— 记录后继续
                    bad.append((label(x), str(e)[:300]))
                self.ws.mark(stage, done=n, total=len(items))
                if n % max(1, len(items) // 10) == 0:
                    self.ws.event(stage, f"{n}/{len(items)}，用时 {time.time() - t0:.0f} 秒，累计 {self.spent:.2f} 美元（标价）")
        if bad:
            self.ws.mark(stage, failures=bad)
            raise RuntimeError(f"{len(bad)} 项失败，修正后重跑本阶段即可续做。首个：{bad[0]}")
        return [out[i] for i in range(len(items))]
