"""规划输入：由课程数据生成快照、拼成提示词、冻结并核对。

共同部分是 A 与 B 逐字相同的一段；B 只在末尾多出课程关系。
"""
import json
import re
from pathlib import Path

from .. import data

BASE = data.ROOT / "data/guide/plan"
PROMPTS = Path(__file__).parent / "prompts"
FILES = ("case.json", "chapters.json", "catalogue.json", "resources.json", "relations.json")
SHARED = FILES[:4]
TYPES = {"prerequisite": "先修", "uses": "用到", "contrasts": "对比"}
SYSTEM = "你是课程学习路径的编排者。按要求输出一个 JSON 对象。"
VERSION = "plan-1"


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=1) + "\n"


def sha(x):
    return data.sha(x if isinstance(x, bytes) else x.encode())


def clean(t):
    return re.sub(r"\s+", " ", re.sub(r"[\\$^{}]", "", t)).strip()


def snapshot(graph, case, resources):
    """从课程数据取出允许进入输入的字段。没有列在这里的字段一律不会进入提示词。"""
    ch = {m["id"]: m["chapter"] for m in graph["modules"]}
    # 教材中的先后：章、页、页内第几块
    first = lambda n: (int(ch[n["module"]]), *([int(x) for x in re.findall(r"\d+", n["sources"][0]["block"])[:2]] if n["sources"] else [9999]), n["id"])
    E = [e for e in graph["edges"] if e["status"] == "accepted" and e["type"] in TYPES]
    P = [(e["from"], e["to"]) for e in E if e["type"] == "prerequisite"]
    if loop := cycle(P):
        raise data.Invalid(["先修关系有环，已停止：" + " → ".join(loop)])
    return {
        "case.json": {"case_id": case["case_id"], "version": case["version"], "quote": case["quote"], "background": case["background"], "preferences": case["preferences"]},
        "chapters.json": [{"id": c["id"], "title": c["title"]} for c in graph["chapters"]],
        "catalogue.json": [{"id": n["id"], "name": n["name"], "chapter": ch[n["module"]]} for n in sorted(graph["nodes"], key=first)],
        "resources.json": [{k: r[k] for k in ("id", "title", "kind", "chapter", "pages", "seconds")} for r in resources],
        "relations.json": [{"id": e["id"], "type": e["type"], "from": e["from"], "to": e["to"], "indirect": e["type"] == "prerequisite" and not e["direct"], "disputed": e["check"]["by"] == "arbitrated"} for e in sorted(E, key=lambda e: (list(TYPES).index(e["type"]), int(e["id"][1:])))],
    }


def cycle(P):
    G, state = {}, {}
    for a, b in P:
        G.setdefault(a, []).append(b)
    for root in G:
        if root in state:
            continue
        stack, path = [(root, iter(G[root]))], [root]
        state[root] = 1
        while stack:
            x, it = stack[-1]
            y = next(it, None)
            if y is None:
                state[x] = 2
                stack.pop()
                path.pop()
            elif state.get(y) == 1:
                return path[path.index(y):] + [y]
            elif y not in state:
                state[y] = 1
                path.append(y)
                stack.append((y, iter(G.get(y, []))))
    return None


def render(s):
    """返回 (共同部分, B 的附加部分)。A 的提示词就是共同部分。"""
    C, name = s["case.json"], {n["id"]: n["name"] for n in s["catalogue.json"]}
    head = {c["id"]: f"第 {c['id']} 章 {c['title']}" for c in s["chapters.json"]}
    by = lambda L, c: [x for x in L if x["chapter"] == c]
    mmss = lambda n: f"{n // 60}:{n % 60:02d}"

    def res(c):
        B, V = ([r for r in by(s["resources.json"], c) if r["kind"] == k] for k in ("教材小节", "视频"))
        pg = lambda p: f"P{p[0]}" + (f"–{p[1]}" if p[1] > p[0] else "")
        return "\n".join([f"{head[c]}（教材 {len(B)} 节，视频 {len(V)} 讲）", *(f"{r['id']} {r['title']} 教材 {pg(r['pages'])}" for r in B), *(f"{r['id']} {r['title']} 视频 {mmss(r['seconds'])}" for r in V)])
    none = [head[c] for c in head if not any(r["kind"] == "视频" for r in by(s["resources.json"], c))]
    fill = {
        "case": f"自述：“{C['quote']}”\n背景：{'；'.join(C['background'])}\n偏好：{'；'.join(C['preferences'])}",
        "chapters": "\n".join(head.values()),
        "catalogue": "\n\n".join(head[c] + "\n" + "\n".join(f"{n['id']} {n['name']}" for n in by(s["catalogue.json"], c)) for c in head),
        "resources": "\n\n".join(res(c) for c in head) + (f"\n\n以下各章没有视频：{'、'.join(none)}。" if none else ""),
    }
    arrow = lambda e: "—" if e["type"] == "contrasts" else "→"
    mark = lambda e: "".join(f" {t}" for t, on in (("间接", e["indirect"]), ("有异议", e["disputed"])) if on)
    rel = "\n\n".join(f"{TYPES[t]}\n" + "\n".join(f"{e['id']} {name[e['from']]} {arrow(e)} {name[e['to']]}{mark(e)}" for e in s["relations.json"] if e["type"] == t) for t in TYPES)
    common, extra = ((PROMPTS / f"{VERSION}{x}.md").read_text(encoding="utf-8").replace("\r\n", "\n") for x in ("", "-relations"))
    common = re.sub(r"\{\{(\w+)\}\}", lambda m: fill[m[1]], common)
    return common, extra.replace("{{relations}}", rel)


def freeze(s, d):
    """写入快照与校验值。目录里已有内容时拒绝，改动须用新的版本号。"""
    d = Path(d)
    if (d / "manifest.json").exists():
        raise data.Invalid([f"{d.name} 已冻结，不能覆盖。请使用新的版本号"])
    d.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        (d / f).write_text(dump(s[f]), encoding="utf-8", newline="\n")
    m = manifest(s)
    (d / "manifest.json").write_text(dump(m), encoding="utf-8", newline="\n")
    return m


def manifest(s):
    common, extra = render(s)
    n = lambda k: sum(r["kind"] == k for r in s["resources.json"])
    F = {f: sha(dump(s[f])) for f in FILES}
    return {"prompt_version": VERSION, "files": F, "shared_input_sha256": sha("".join(F[f] for f in SHARED)), "system_sha256": sha(SYSTEM),
            "prompt_sha256": {"A": sha(common), "B": sha(common + extra)}, "chars": {"A": len(common), "B": len(common + extra)},
            "counts": {"章": len(s["chapters.json"]), "知识点": len(s["catalogue.json"]), "教材小节": n("教材小节"), "视频": n("视频"), "关系": len(s["relations.json"]),
                       "间接先修": sum(e["indirect"] for e in s["relations.json"]), "经仲裁": sum(e["disputed"] for e in s["relations.json"])}}


class Frozen:
    """一份冻结的输入。载入时逐项核对校验值，不符就拒绝使用。"""

    def __init__(self, version=1, base=None):
        d = Path(base or BASE) / f"input-{version}"
        self.version, self.dir = version, d
        self.manifest = read(d / "manifest.json")
        self.s = {f: read(d / f) for f in FILES}
        now = manifest(self.s)
        bad = [f"{f} 与冻结时不符" for f in FILES if sha((d / f).read_bytes()) != self.manifest["files"][f]]
        bad += [f"{t}与冻结时不符" for k, t in (("prompt_sha256", "提示词"), ("system_sha256", "系统提示"), ("shared_input_sha256", "共同输入校验值")) if now[k] != self.manifest[k]]
        if bad:
            raise data.Invalid([f"输入 {version}：{b}" for b in bad])
        self.sha = sha((d / "manifest.json").read_bytes())
        self.common, self.extra = render(self.s)
        self.nodes = {n["id"]: n for n in self.s["catalogue.json"]}
        self.resources = {r["id"]: r for r in self.s["resources.json"]}
        self.edges = {e["id"]: e for e in self.s["relations.json"]}

    def prompt(self, condition):
        return self.common + (self.extra if condition == "B" else "")
