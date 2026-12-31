"""生成体验版。产品代码原样装入，由浏览器里的 Python（Pyodide）运行。

  python tools/experience/build.py sim  输出目录 Pyodide目录   # 模拟练习：一组网页文件
  python tools/experience/build.py real 输出.html Pyodide目录  # 真实试点：单个网页，含私有材料，不得入库或公开

Pyodide目录是 npm 包 pyodide 解开后的目录。real 需要 esbuild（环境变量 ESBUILD 指向其命令）。
"""
import base64
import gzip
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE, ROOT = Path(__file__).parent, Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
APP = ["guide/**/*.py", "guide/plan/prompts/*", "guide/tag/skill/**/*", "kgbuild/*.py", "data/demo/ds-c/graph.json", "data/guide/**/*"]
SKIP = ("_pyrepl", "ensurepip", "idlelib", "lib2to3", "multiprocessing", "pydoc_data", "tkinter", "turtledemo", "unittest", "venv", "wsgiref", "xmlrpc", "curses", "dbm", "test")
TEXT = {
    "sim": {"TITLE": "课脉 M4 体验版", "NAME": "课脉 · 模拟练习", "KEEP": "",
            "ABOUT": "课脉的可操作体验版，包含课程知识地图、学习路线、教师标注复核和学生学习任务。可以在学生端与教师端之间切换，旁边有逐步操作导览。标签与原文都是手写的模拟数据，数据结构课程，教学软件演示。"},
    "real": {"TITLE": "课脉 真实试点复核", "NAME": "课脉 · 真实试点", "KEEP": '<button id="keep">保存复核记录</button>', "ABOUT": "课脉四条真实试点的复核页。"},
}


def app():
    out = {}
    for g in APP:
        for f in sorted(ROOT.glob(g)):
            if f.is_file() and "__pycache__" not in f.parts:
                out[f.relative_to(ROOT).as_posix()] = f.read_text(encoding="utf-8")
    return out


def private():
    """真实试点所需的最少材料：20 条资源各自的原文，和一份试点记录的副本。不含整本教材与提示词输入。"""
    from guide.tag import library
    out, R = {}, library.library()[1].values()
    P, keep = json.loads((ROOT / "data/derived/paras.json").read_text(encoding="utf-8")), []
    for r in R:
        if r["medium"] == "book":
            a = next(i for i, x in enumerate(P) if x["h"] in (1, 2, 3) and re.match(re.escape(r["section"]) + r"\s*\D", x["text"]) and int(x["page"]) == r["pages"][0])
            b = next((i for i in range(a + 1, len(P)) if P[i]["h"] in (1, 2, 3)), len(P))
            keep += P[a:b]
    out["data/derived/paras.json"] = json.dumps(keep, ensure_ascii=False)
    d = ROOT / "data/raw/transcripts"
    for f in [d / "index.json", *(d / x for x in json.loads((d / "index.json").read_text(encoding="utf-8")).values())]:
        out[f"data/raw/transcripts/{f.name}"] = f.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as t:
        src, new = sqlite3.connect(f"file:{(ROOT / 'data/study/index.db').as_posix()}?mode=ro", uri=True), sqlite3.connect(f"{t}/i.db")
        new.executescript("CREATE TABLE exam(id TEXT,stem TEXT);CREATE TABLE ep(id INTEGER,bv TEXT);CREATE TABLE tr(ep INTEGER,s REAL,e REAL,text TEXT);")
        for r in R:
            if r["medium"] == "exam":
                new.executemany("INSERT INTO exam VALUES(?,?)", src.execute("SELECT id,stem FROM exam WHERE id=?", (library.stem(r["resource_id"]),)))
            if r["parent_id"]:
                a, b = r["segment"]
                E = src.execute("SELECT id,bv FROM ep WHERE bv=?", (r["bvid"],)).fetchall()
                new.executemany("INSERT INTO ep VALUES(?,?)", E)
                for i, _ in E:
                    new.executemany("INSERT INTO tr VALUES(?,?,?,?)", src.execute("SELECT ep,s,e,text FROM tr WHERE ep=? AND s>=? AND e<=?", (i, a - .01, b + .01)))
        new.commit()
        new.close()
        g = sqlite3.connect(f"{t}/g.db")
        sqlite3.connect(f"file:{(ROOT / 'var/guide.db').as_posix()}?mode=ro", uri=True).backup(g)
        g.close()
        for k, p in (("data/study/index.db", "i.db"), ("var/guide.db", "g.db")):
            out[k] = {"b64": base64.b64encode(Path(t, p).read_bytes()).decode()}
    # 用量台账与额度只供页面显示。体验版设了 KEMAI_TAG_LOCK，也没有密钥，不能调用模型
    for n in ("ledger-tag.jsonl", "authorization.json"):
        out[f"var/guide-tag/{n}"] = (ROOT / "var/guide-tag" / n).read_text(encoding="utf-8")
    return out


def page(mode, boot):
    s = (HERE / "page.html").read_text(encoding="utf-8")
    for k, v in {**TEXT[mode], "BOOT": boot}.items():
        s = s.replace("{{" + k + "}}", v)
    return s


def tag(who, mode, offline, body=None):
    a = f'data-who="{who}" data-world="{mode}"' + (' data-offline="1"' if offline else "")
    return f"<script {a}>{body}</script>" if body else f'<script {a} src="../frame.js"></script>'


def stdlib(py):
    z = zipfile.ZipFile(py / "python_stdlib.zip")
    return {n: z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".py") and n.split("/")[0] not in SKIP}


def sim(out, py):
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    (out / "guide").mkdir(parents=True)
    for n in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "pyodide-lock.json"):
        shutil.copy(py / n, out / n)
    dump = lambda n, x: (out / n).write_text(json.dumps(x, ensure_ascii=False, indent=0), encoding="utf-8")
    dump("stdlib.json", stdlib(py))
    files = app()
    files["videos/BV17t411v7Sh.mp4"] = ""          # 让产品认出“本机有这一讲”，画面由外壳提供
    dump("app.json", files)
    for f in (ROOT / "guide/web").iterdir():
        if f.name.startswith("research"):
            continue
        s = f.read_text(encoding="utf-8")
        if f.suffix == ".html":
            s = s.replace("</title>", "</title>\n" + tag("teacher" if f.name == "teacher.html" else "student", "sim", False), 1)
        (out / "guide" / ("student.html" if f.name == "index.html" else f.name)).write_text(s, encoding="utf-8")
    for n in ("frame.js", "host.js", "shim.py", "zip.js"):
        shutil.copy(HERE / n, out / n)
    shutil.copy(HERE / "guide-sim.js", out / "guide.js")
    shutil.copy(Path(os.environ["CLIP"]), out / "clip.mp4")
    (out / "index.html").write_text(page("sim", '<script type="module" src="boot.js"></script>'), encoding="utf-8")
    (out / "shim.py").rename(out / "shim.txt")
    shutil.copy(HERE / "boot.js", out / "boot.js")


def real(out, py):
    es = os.environ["ESBUILD"]
    pack = lambda b: base64.b64encode(gzip.compress(b, 9)).decode()
    web, D = ROOT / "guide/web", {}
    for who, f, js in (("student", "index.html", "app.js"), ("teacher", "teacher.html", "teacher.js")):
        code = subprocess.run([es, "--bundle", "--format=iife", "--loader=js"], input=f"import {{ start }} from './{js}'; start();", cwd=web, capture_output=True, text=True, check=True).stdout.replace("</script", "<\\/script")
        s = (web / f).read_text(encoding="utf-8")
        s = re.sub(r'<link rel="stylesheet" href="([^"]+)">', lambda m: f"<style>{(web / m[1]).read_text(encoding='utf-8')}</style>", s)
        s = s.replace("</title>", "</title>\n" + tag(who, "real", True, (HERE / "frame.js").read_text(encoding="utf-8")), 1)
        D[who] = pack(re.sub(r'<script type="module">.*?</script>', lambda m: f"<script>{code}</script>", s, flags=re.S).encode())
    D |= {"asm": pack((py / "pyodide.asm.mjs").read_bytes()), "wasm": pack((py / "pyodide.asm.wasm").read_bytes()), "std": pack((py / "python_stdlib.zip").read_bytes()), "lock": pack((py / "pyodide-lock.json").read_bytes()),
          "app": pack(json.dumps({**app(), **private()}, ensure_ascii=False).encode()), "shim": pack((HERE / "shim.py").read_bytes())}
    with tempfile.TemporaryDirectory() as t:
        for n in ("host.js", "boot-offline.js"):
            shutil.copy(HERE / n, t)
        shutil.copy(HERE / "guide-real.js", Path(t, "guide.js"))
        shutil.copy(py / "pyodide.mjs", t)
        code = subprocess.run([es, "boot-offline.js", "--bundle", "--format=esm", "--external:node:*", "--external:ws", "--log-level=error"], cwd=t, capture_output=True, text=True, check=True).stdout.replace("</script", "<\\/script")
    data = "".join(f'<script type="text/plain" id="d-{k}">{v}</script>\n' for k, v in D.items())
    Path(out).write_text(page("real", data + f'<script type="module">{code}</script>'), encoding="utf-8")


if __name__ == "__main__":
    {"sim": sim, "real": real}[sys.argv[1]](sys.argv[2], Path(sys.argv[3]))
