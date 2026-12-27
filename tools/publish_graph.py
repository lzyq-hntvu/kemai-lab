"""把流水线工作区整理成可以入库的只读图谱。

  python tools/publish_graph.py builds/osm data/demo/osm              公开许可的教材：保留引文
  python tools/publish_graph.py builds/ds-c data/demo/ds-c --no-quotes  受版权保护的教材：去掉全部原文，只留页码与位置

不包含 PDF、整书转写、模型输入输出；调用记录去掉完整模型编号与报错文字。
"""
import json
import sys
from pathlib import Path


def main(src, dst, quotes=True):
    s, d = Path(src), Path(dst)
    R = lambda f: json.loads((s / f).read_text(encoding="utf-8"))

    def W(f, x):
        p = d / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf-8")
    g, b = R("graph.json"), R("build.json")
    g["readonly"] = True                                  # 没有中间产物，只能查看
    if not quotes:
        for x in [*g["nodes"], *g["edges"]]:
            for q in [*x.get("sources", []), *x.get("facts", [])]:
                q["quote"] = ""
        g["source"]["name"] = g["title"]
    b["source"]["name"], b["published"] = g["source"]["name"], {"quotes": quotes}
    W("graph.json", g)
    W("build.json", b)
    for f in ("state.json", "plan/modules.json", "relate/unresolved.json"):
        W(f, R(f))
    if (s / "evaluation/result.json").exists():
        e = R("evaluation/result.json")
        if not quotes:
            e["panel"].pop("rows", None)
        W("evaluation/result.json", e)
    if quotes:
        use = {q["block"] for x in [*g["nodes"], *g["edges"]] for q in [*x.get("sources", []), *x.get("facts", [])]}
        W("book/blocks.json", [x for x in R("book/blocks.json") if x["id"] in use])
        W("book/book.json", R("book/book.json"))
    with open(d / "calls.jsonl", "w", encoding="utf-8") as o:
        for line in open(s / "calls.jsonl", encoding="utf-8"):
            r = json.loads(line)
            r.pop("resolved", None)
            r.pop("error", None)
            o.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("已写入", d, f"{sum(f.stat().st_size for f in d.rglob('*') if f.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) != 2:
        sys.exit(__doc__)
    main(*a, quotes="--no-quotes" not in sys.argv)
