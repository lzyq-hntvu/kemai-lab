"""私有数据资产的登记、导入与校验。

  python tools/assets.py verify            核对本机已有的资产
  python tools/assets.py import <目录或zip>   从 v1.1 交付包或备份目录导入，按 SHA-256 识别，不看文件名
  python tools/assets.py register          维护者使用：重新生成 data/ASSETS.json
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "data" / "ASSETS.json"
KINDS = [("data/raw/knowledge_graph_GRAPH.json", "星光知识图谱导出", "v1.0 全部功能；与自主图谱的比较"), ("data/raw/problem_graph", "问题图谱", "v1.0"), ("data/raw/ability_graph", "能力图谱", "v1.0"), ("data/raw/readback/", "原平台回读记录", "v1.0 证据"),
         ("data/raw/textbook/", "教材解析稿（受版权保护）", "v1.0、v1.1 的教材检索"), ("data/raw/pptx/", "课件", "v1.0"), ("data/raw/xlsx/", "平台导入模板与题库", "v1.0"), ("data/derived/paras.json", "教材分段（受版权保护）", "v1.0、v1.1"), ("data/study/index.db", "视频字幕、弹幕与个人播放记录索引", "v1.1 学习台")]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def register():
    out = []
    for f in sorted((ROOT / "data").rglob("*")):
        r = f.relative_to(ROOT).as_posix()
        k = next((k for k in KINDS if r.startswith(k[0])), None)
        if f.is_file() and k:
            b = f.read_bytes()
            out.append({"path": r, "bytes": len(b), "sha256": digest(b), "content": k[1], "needed_by": k[2]})
    LIST.write_text(json.dumps({"note": "不入库的私有资产清单。文件本身另行保管，用 tools/assets.py 导入与校验。", "source": "课脉学习台_v1.1.zip（SHA-256 24f0daf8af756cb9ae0ff84f85859ecc8774dae2d80a454bb633a7186eabaac3）", "files": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"已登记 {len(out)} 个文件，{sum(x['bytes'] for x in out) / 1e6:.1f} MB")


def verify():
    F = json.loads(LIST.read_text(encoding="utf-8"))["files"]
    lost = [x["path"] for x in F if not (ROOT / x["path"]).exists()]
    bad = [x["path"] for x in F if x["path"] not in lost and digest((ROOT / x["path"]).read_bytes()) != x["sha256"]]
    print(f"登记 {len(F)} 个，一致 {len(F) - len(lost) - len(bad)} 个，缺少 {len(lost)} 个，内容不同 {len(bad)} 个")
    for x in bad:
        print("  内容不同：", x)
    if lost:
        print("  缺少的文件可用 python tools/assets.py import <v1.1 交付包> 导入" if len(lost) > 3 else "  缺少：" + "、".join(lost))
    return not (lost or bad)


def load(src):
    want = {x["sha256"]: x["path"] for x in json.loads(LIST.read_text(encoding="utf-8"))["files"]}
    src, n = Path(src), 0

    def items():
        if src.is_dir():
            for f in src.rglob("*"):
                if f.is_file():
                    yield f.read_bytes()
        else:
            with zipfile.ZipFile(src) as z:
                for i in z.infolist():
                    if not i.is_dir():
                        yield z.read(i)
    for b in items():
        p = want.get(digest(b))
        if p:
            f = ROOT / p
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(b)
                n += 1
    print(f"新导入 {n} 个文件")
    return verify()


if __name__ == "__main__":
    a = sys.argv[1:] or ["verify"]
    if a[0] == "register":
        register()
    elif a[0] == "import" and len(a) == 2:
        sys.exit(not load(a[1]))
    elif a[0] == "verify":
        sys.exit(not verify())
    else:
        sys.exit(__doc__)
