"""工作区：一本教材一个目录。每个阶段只读上游产物、只写自己的产物，因此可中断、可单独重跑。"""
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

from . import __version__, config

STAGES = ["pages", "layout", "book", "plan", "extract", "audit", "resolve", "relate", "assemble"]
LABEL = {"pages": "逐页转写", "layout": "第二路解析与核对", "book": "章节结构与内容块", "plan": "主题模块划分",
         "extract": "分模块抽取", "audit": "查漏与纠错", "resolve": "全书消歧合并", "relate": "关系构建与核验", "assemble": "组装与校验"}


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else str(b).encode()).hexdigest()


class Workspace:
    def __init__(self, root):
        self.root = Path(root)

    # ---- 建立与配置
    @classmethod
    def create(cls, root, pdf, overrides=None):
        w = cls(root)
        w.root.mkdir(parents=True, exist_ok=True)
        dst = w.root / "source.pdf"
        data = Path(pdf).read_bytes()
        if dst.exists() and sha(dst.read_bytes()) != sha(data):
            raise SystemExit(f"{root} 已用于另一份 PDF，请换一个工作区目录")
        if not dst.exists():
            shutil.copyfile(pdf, dst)
        if not (w.root / "build.json").exists():
            w.write("build.json", {"source": {"name": Path(pdf).name, "sha256": sha(data), "bytes": len(data)}, "created": now(), "config": overrides or {}})
        return w

    @property
    def build(self):
        return self.read("build.json")

    @property
    def cfg(self):
        return config.merged(self.build.get("config"))

    def set(self, items):
        b = self.build
        for it in items or []:
            k, v = it.split("=", 1)
            try:
                v = json.loads(v)
            except ValueError:
                pass
            d = b["config"]
            *ps, last = k.split(".")
            chk = config.DEFAULT
            for p in ps:
                d, chk = d.setdefault(p, {}), chk.get(p, {})
            if last not in chk:
                raise SystemExit(f"没有这个参数：{k}")
            d[last] = v
        self.write("build.json", b)

    # ---- 文件
    def p(self, rel):
        return self.root / rel

    def read(self, rel, default=None):
        f = self.p(rel)
        if not f.exists():
            if default is not None:
                return default
            raise FileNotFoundError(f"缺少 {rel}，请先运行产生它的阶段")
        return json.loads(f.read_text(encoding="utf-8"))

    def write(self, rel, obj):
        f = self.p(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        t = f.with_name(f.name + ".tmp")
        t.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(t, f)

    # ---- 阶段状态
    def state(self):
        return self.read("state.json", {"stages": {}})

    def mark(self, stage, **kw):
        s = self.state()
        s["stages"].setdefault(stage, {}).update(kw)
        self.write("state.json", s)

    def event(self, stage, msg, **kw):
        with open(self.p("progress.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": now(), "stage": stage, "msg": msg, **kw}, ensure_ascii=False) + "\n")
        print(f"[{LABEL.get(stage, stage)}] {msg}", flush=True)

    def corrections(self, kind):
        """人工修正：corrections.jsonl 只追加，按阶段重放，重新生成时不会丢失。"""
        f = self.p("corrections.jsonl")
        return [r for r in (json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()) if r["kind"] == kind] if f.exists() else []

    def correct(self, kind, **data):
        with open(self.p("corrections.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": now(), "kind": kind, **data}, ensure_ascii=False) + "\n")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


VERSION = __version__
