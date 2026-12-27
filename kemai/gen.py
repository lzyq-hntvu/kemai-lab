"""教材 → 知识图谱：溯源、可解释的规则抽取、先修推断、同名误绑审计、可选大模型抽取。

星光建课专家由大模型生成图谱，其提示词与算法不可见。本模块不还原它，而是：
  1) 对真实产物做溯源；2) 用一套完全透明的规则跑同一段教材，与真实产物对照，看出哪些工作规则能做、哪些必须靠理解。
"""
import functools
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict

from . import corpus
from .config import DERIVED, I, N, R
from .db import Trace

CJ = r"\u4e00-\u9fff"
TERM = rf"[{CJ}A-Za-z0-9+\-\*]{{2,16}}?"
EDGE = r"[\s，。；：、（）()“”\"'《》,.;:?!]"
RULES = {
    "en": ("中英对照", "「术语(English)」", re.compile(rf"([{CJ}\-\+A-Z]{{2,12}})\s*[（(]\s*([A-Z][A-Za-z\\_\-\s']{{2,40}})[）)]")),
    "call": ("命名句", "「称为 / 叫做 / 称作 X」", re.compile(rf"(?:称之为|称为|叫做|称作|称它为|称其为|简称为?)\s*(?:一个|一棵|该图的|图的)?[“\"]?({TERM})[”\"]?(?={EDGE}|$)")),
    "be": ("定义句", "「X 是 … 的 …」且位于段首", re.compile(rf"^(?:\s*\(?\d\)?\s*)?([{CJ}A-Za-z\-\+]{{2,12}}?)(?:\s*[（(][^）)]*[）)])?\s*(?:是指|就是|是)(?=.{{6,}})")),
    "quote": ("引号强调", "「“X”」", re.compile(rf"“([{CJ}A-Za-z\-\+]{{2,10}})”")),
    "code": ("算法函数", "代码段中的函数定义名", re.compile(r"(?:^|\n)\s*(?:Status|void|int|Boolean|[A-Z]\w+)\s+\*?&?\s*([A-Z][A-Za-z_]{2,30})\s*\(")),
}
STOP = set("这个 一个 这种 其中 例如 因此 显然 由此 如下 所示 以上 这里 我们 它们 此时 前者 后者 目的 结果 过程 方法 问题 算法 说明 注意 真 假 数据 如果 就是 只是 可以 仍然 上述 下面 首先 首元 分析 当前 任意 每个 其他 通常 所有 若干 前面 后面 本节 该算法 这就是 也就 否则 对于 目前 主要 相当 一次".split())
HEAD_BAD = re.compile(r"^(?:这|其|此|该|若|当|则|而|但|即|从|由|在|对|和|与|或|将|把|为|以|所|有|无论|因|如|可|也|又|再|仅|只|我|它|他|每|各|任|某|设|令|用|并|且|都|就|不|没|两者|一般|假|按|使|被|向)")
TAIL_BAD = re.compile(r"(?:的|了|着|和|与|或|是|为|在|而|就|都|也|时|中|上|下|则)$")


def core(s):
    s = re.sub(r"[（(].*?[）)]", "", s)
    return re.sub(r"[\s\\_]+", "", s).lower()


def alias(s):
    """名称本身及括号中的英文别名。"""
    out = {core(s)}
    out |= {core(x) for x in re.findall(r"[（(]([A-Za-z][\w\s\-]{1,})[）)]", s)}
    return {x for x in out if len(x) >= 2}


@functools.lru_cache(None)
def book_index():
    """教材附录 A 名词索引：独立于星光的专家词表。"""
    out = {}
    for p in corpus.paras()[3894:]:
        t = p["text"].strip()
        if re.match(r"附录\s*B", t) or "函数索引" in t or "//" in t:
            break
        if "名词索引" in t:
            continue
        m = re.match(r"^(.*?[\u4e00-\u9fffA-Za-z\)])\s*((?:\d{1,3})(?:\s*[,，]\s*\d{1,3})*)$", t.split("\n")[0])
        if not m or "画" in m.group(1):
            continue
        name = m.group(1).strip()
        en = re.findall(r"[（(]([A-Za-z][^（）()]*)[）)]", name)
        zh = re.sub(r"\s*[（(][A-Za-z][^（）()]*[）)]", "", name).strip()
        zh = re.sub(r"^[（(](.*?)[）)]", r"\1", zh)
        if len(zh) >= 2:
            out[zh] = {"en": en[0] if en else "", "pages": [int(x) for x in re.findall(r"\d+", m.group(2))]}
    return out


def index_coverage():
    """用名词索引检验图谱的知识点覆盖。"""
    al = set().union(*[alias(k) for k in corpus.kg_flat()])
    hit, near, miss = [], [], []
    for t in book_index():
        c = core(t)
        if c in al:
            hit.append(t)
        elif any(c in a or (len(a) >= 3 and a in c) for a in al):
            near.append(t)
        else:
            miss.append(t)
    return {"total": len(book_index()), "exact": len(hit), "near": near, "miss": miss}


# ---------------------------------------------------------------- 溯源
def provenance(name, pad=1):
    F, ps = corpus.kg_flat(), corpus.paras()
    if name not in F:
        raise ValueError(f"节点不存在：{name}")
    k = F[name]
    tr = Trace("知识点从哪里来")
    tr.add(R, f"层级：{' > '.join(k['path'] + [name])}（深度 {k['depth']}）", "knowledge_graph_GRAPH.json")
    src = []
    for s in k["sources"]:
        i = s["para"] - 1
        q = corpus.norm(s["quote"])[:18]
        real = next((j for j in (i, i + 1, i - 1) if 0 <= j < len(ps) and q in corpus.norm(ps[j]["text"])), i)
        sec = corpus.section_of(real + 1, 3)
        src.append({"para": s["para"], "actual": real + 1, "quote": s["quote"], "page": ps[real]["page"], "section": sec and sec["title"],
                    "context": [{"para": j + 1, "text": ps[j]["text"], "hit": j == real} for j in range(max(0, real - pad), min(len(ps), real + pad + 1))]})
    if src:
        tr.add(R, f"携带 {len(src)} 条教材引文，段号换算为原书第 {'、'.join(dict.fromkeys(s['page'] for s in src))} 页", "sources[].para/quote")
        off = [s for s in src if s["para"] != s["actual"]]
        if off:
            tr.add(R, f"其中 {len(off)} 条段号与实际段落相差 1", "本项目复核")
    else:
        tr.add(R, "没有教材引文" + ("；星光标记为推断生成（inferred）" if k["inferred"] else ""), "inferred")
    txt = "".join(c["text"] for s in src for c in s["context"] if c["hit"])
    same = corpus.norm(re.sub(r"（.*?）", "", name)) in corpus.norm(txt)
    if src:
        tr.add(N, "名称" + ("原样出现在引文段落中：属于「摘取」" if same else "没有原样出现在引文段落中：属于「概括」，由模型归纳命名"), "")
    ed = [{"dir": "出" if a == name else "入", "type": e, "name": b if a == name else a, "far": F[a]["chapter"] != F[b]["chapter"]} for a, e, b in corpus.sem() if name in (a, b)]
    uses = {"problems": [{"name": p["name"], "level": p["level"]} for p in corpus.problems().values() if name in p["knowledge"]],
            "abilities": [{"name": n["name"], "primary": x["primary"]} for n in corpus.cg()["nodes"] for x in n["knowledge"] if x["name"] == name]}
    return {"node": {x: k[x] for x in ("name", "depth", "path", "desc", "objective", "inferred", "children")}, "literal": same if src else None, "sources": src, "edges": ed, "uses": uses, "trace": tr.out()}


def naming_stats():
    """全图统计：知识点名称是摘取还是概括。"""
    ps, out = corpus.paras(), defaultdict(lambda: [0, 0, 0])
    for k in corpus.kg_flat().values():
        o = out[k["depth"]]
        if not k["sources"]:
            o[2] += 1
            continue
        t = "".join(corpus.norm(ps[j]["text"]) for s in k["sources"] for j in range(max(0, s["para"] - 2), min(len(ps), s["para"] + 1)))
        o[0 if corpus.norm(re.sub(r"（.*?）", "", k["name"])) in t else 1] += 1
    return {d: {"摘取": v[0], "概括": v[1], "无引文": v[2]} for d, v in sorted(out.items())}


# ---------------------------------------------------------------- 规则抽取
def sections():
    return [dict(s, i=i, nodes=len(gold(s))) for i, s in enumerate(corpus.sections())]


def gold(sec):
    """真实图谱中首条引文落在该教材区间的知识点（深度 ≥2）。"""
    return [k for k in corpus.kg_flat().values() if k["depth"] >= 2 and k["sources"] and sec["start"] <= k["sources"][0]["para"] <= sec["end"]]


def _clean(t):
    t = re.sub(r"\\_", "_", t).strip(" “”\"'")
    if not t or t in STOP or len(core(t)) < 2 or HEAD_BAD.match(t) or TAIL_BAD.search(t):
        return None
    return t


def rule_extract(ps, rules, min_hits=1):
    """ps: [(段号, 文本)]。返回候选及全部命中证据。"""
    C, drop = {}, []
    for i, t in ps:
        code = bool(re.search(r"[;{}]\s*(?://|\n|$)", t)) and t.count(";") >= 2
        for r in rules:
            if code != (r == "code"):
                continue
            for m in RULES[r][2].finditer(t):
                w = _clean(m.group(1))
                q = t[max(0, m.start() - 12):m.end() + 24].replace("\n", " ")
                if not w:
                    drop.append({"text": m.group(1), "rule": r, "para": i})
                    continue
                c = C.setdefault(core(w), {"name": w, "en": "", "hits": []})
                if r == "en" and not c["en"]:
                    c["en"] = m.group(2).replace("\\_", " ").strip()
                c["hits"].append({"rule": r, "para": i, "quote": q})
    return [c for c in C.values() if len(c["hits"]) >= min_hits], drop


def same(a, b):
    """宽松匹配：任一别名相等 = 精确；包含且长度比 ≥0.5 = 近似。"""
    A, B = alias(a), alias(b)
    if A & B:
        return 2
    return int(any((x in y or y in x) and min(len(x), len(y)) / max(len(x), len(y)) >= .5 for x in A for y in B))


def score(names, G):
    """与真实图谱、名词索引对照。"""
    hit = {g["name"]: 0 for g in G}
    of = {}
    for c in names:
        best = max(((same(c, g["name"]), g["name"]) for g in G), default=(0, None))
        of[c] = best if best[0] else (0, None)
        if best[0]:
            hit[best[1]] = max(hit[best[1]], best[0])
        for g in G:
            hit[g["name"]] = max(hit[g["name"]], same(c, g["name"]))
    n, m = len(names), len(G)
    f = lambda a, b: round(100 * a / b, 1) if b else 0
    return {"of": of, "hit": hit, "n": n, "gold": m,
            "precision": f(sum(v[0] == 2 for v in of.values()), n), "recall": f(sum(v == 2 for v in hit.values()), m),
            "precisionLoose": f(sum(v[0] > 0 for v in of.values()), n), "recallLoose": f(sum(v > 0 for v in hit.values()), m)}


def extract(section=None, text=None, rules=None, min_hits=1):
    """对教材某节（或用户自己粘贴的文本）运行规则抽取，并与星光真实结果比较。"""
    rules = [r for r in (rules or list(RULES)) if r in RULES]
    tr = Trace("规则式知识点抽取")
    if text and text.strip():
        ps, sec, G = [(i, t) for i, t in enumerate(re.split(r"\n\s*\n|\n", text[:60000]), 1) if t.strip()], None, []
        tr.add(N, f"输入为用户文本，共 {len(ps)} 段；无真实图谱可对照", "")
    else:
        S = corpus.sections()
        if section is None or not 0 <= int(section) < len(S):
            raise ValueError("请选择教材章节")
        sec = S[int(section)]
        ps = [(i, corpus.paras()[i - 1]["text"]) for i in range(sec["start"], sec["end"] + 1) if corpus.paras()[i - 1]["text"].strip()]
        G = gold(sec)
        tr.add(N, f"读取「{sec['title']}」第 {sec['start']}–{sec['end']} 段，非空 {len(ps)} 段", "教材 docx")
    cand, drop = rule_extract(ps, rules, int(min_hits))
    cnt = {r: len({core(c["name"]) for c in cand for h in c["hits"] if h["rule"] == r}) for r in rules}
    tr.add(N, "逐段匹配规则：" + "；".join(f"{RULES[r][0]} {cnt[r]} 个" for r in rules), "")
    tr.add(N, f"过滤指代词、虚词边界等 {len(drop)} 处；合并同名后得到 {len(cand)} 个候选", "")
    sc = score([c["name"] for c in cand], G) if G else None
    idx = {core(k) for k in book_index()}
    for c in cand:
        c["index"] = core(c["name"]) in idx
        if sc:
            c["match"], c["gold"] = sc["of"][c["name"]]
    out = {"section": sec, "candidates": cand, "dropped": drop[:60], "rules": {r: RULES[r][:2] for r in RULES}, "paras": [{"para": i, "text": t} for i, t in ps[:400]]}
    if sc:
        miss = [{"name": g["name"], "literal": corpus.norm(re.sub(r"（.*?）", "", g["name"])) in corpus.norm("".join(t for _, t in ps)), "hit": sc["hit"][g["name"]], "para": g["sources"][0]["para"]} for g in G]
        nm = [x for x in miss if not x["hit"]]
        out["metrics"] = {k: v for k, v in sc.items() if k not in ("of", "hit")}
        out["gold"] = miss
        tr.add(N, f"对照星光在本节的 {len(G)} 个知识点：精确召回 {sc['recall']}%，含近似 {sc['recallLoose']}%；候选中 {sc['precision']}% 精确对应", "")
        tr.add(N, f"未召回 {len(nm)} 个，其中 {sum(not x['literal'] for x in nm)} 个名称在原文中根本不存在——它们是归纳出来的，任何摘取规则都做不到", "")
    out["trace"] = tr.out()
    return out


@functools.lru_cache(None)
def extract_all():
    """全书逐节运行，得到规则抽取的总体基准。"""
    out = []
    for i, s in enumerate(corpus.sections()):
        if s["level"] == 1:
            r = extract(i)
            nm = [g for g in r["gold"] if not g["hit"]]
            out.append({"chapter": s["title"], **r["metrics"], "missed": len(nm), "abstract": sum(not g["literal"] for g in nm)})
    return out


# ---------------------------------------------------------------- 先修推断
@functools.lru_cache(None)
def _nodes():
    F = corpus.kg_flat()
    return {k: dict(v, first=min((s["para"] for s in v["sources"]), default=None)) for k, v in F.items()}


def infer_prereq(chapter=None, basis="desc", scope="sibling", order=True):
    """规则：若 A 的名称出现在 B 的定义（或引文）中，且 A 在教材中先出现，则推断 A 先修于 B。"""
    F = _nodes()
    V = [k for k, v in F.items() if v["depth"] >= 2 and (not chapter or v["chapter"] == chapter)]
    true = {(a, b) for a, e, b in corpus.sem() if e == "先修" and a in F and (not chapter or F[b]["chapter"] == chapter)}
    grp = defaultdict(list)
    for k in V:
        grp[{"sibling": F[k]["parent"], "module": F[k]["module"], "chapter": F[k]["chapter"]}[scope]].append(k)
    pred = {}
    for L in grp.values():
        for b in L:
            B = F[b]
            txt = B["desc"] if basis == "desc" else "".join(s["quote"] for s in B["sources"])
            for a in L:
                A = F[a]
                if a == b or a in B["path"] or b in A["path"]:
                    continue
                c = core(a)
                if len(c) < 2 or c not in core(txt) or c in core(b) and scope != "sibling":
                    continue
                if order and (A["first"] or 0, A["order"]) > (B["first"] or 10 ** 9, B["order"]):
                    continue
                pred[(a, b)] = txt[max(0, txt.find(c) - 15):txt.find(c) + 25]
    hit = set(pred) & true
    rev = {(a, b) for a, b in pred if (b, a) in true}
    f = lambda a, b: round(100 * a / b, 1) if b else 0
    tr = Trace("先修关系推断")
    tr.add(N, f"候选范围：{ {'sibling': '同一父节点', 'module': '同一模块', 'chapter': '同一章'}[scope] }内的知识点对", "")
    tr.add(N, f"名称出现在{'定义' if basis == 'desc' else '引文'}中{'，且先出现者为先修' if order else ''} → 推断 {len(pred)} 条", "")
    tr.add(N, f"与真实 {len(true)} 条先修边相同 {len(hit)} 条：查准 {f(len(hit), len(pred))}%，查全 {f(len(hit), len(true))}%；方向相反 {len(rev)} 条", "")
    return {"pred": [{"from": a, "to": b, "why": w, "true": (a, b) in true, "reversed": (a, b) in rev} for (a, b), w in pred.items()],
            "missed": [{"from": a, "to": b} for a, b in sorted(true - hit)][:200], "n": len(pred), "true": len(true), "hit": len(hit), "reversed": len(rev),
            "precision": f(len(hit), len(pred)), "recall": f(len(hit), len(true)), "trace": tr.out()}


# ---------------------------------------------------------------- 同名误绑审计
def crosslinks():
    """列出跨章语义边，并给出局部候选：端点名称在对端所在章是否另有更贴切的节点。"""
    F = corpus.kg_flat()
    # 人工复核结论（依据两端定义与引文逐条阅读），与自动线索分开呈现
    bad = {("完全二叉树", "顺序存储结构"): "应指「二叉树的顺序存储」，却连到第二章前的通用概念", ("顺序存储结构", "二叉链表"): "同上", ("完全二叉树结点的编号关系", "顺序存储结构"): "同上"}
    out = []
    for a, e, b in corpus.sem():
        A, B = F[a], F[b]
        if A["chapter"] == B["chapter"]:
            continue
        loc = []
        for x, y in ((A, B), (B, A)):
            c = core(x["name"])
            par = F.get(y["parent"], y)
            txt = par["desc"] + y["desc"]
            if c in core(txt):
                loc.append(f"「{x['name']}」在「{par['name']}」的上下文中也被提到")
        verdict = bad.get((a, b)) or bad.get((b, a))
        if not verdict and a == "树" and e == "先修":
            verdict = "第一章的「树」是对弈问题的格局树示例，不是树的定义"
        out.append({"from": a, "to": b, "type": e, "fromChapter": A["chapter"], "toChapter": B["chapter"], "fromDesc": A["desc"], "toDesc": B["desc"], "clue": loc, "verdict": verdict or None})
    return sorted(out, key=lambda x: x["verdict"] is None)


# ---------------------------------------------------------------- 大模型（可选）
PROMPT = """你是课程知识工程师。请只依据下面的教材片段抽取知识点。
输出 JSON 数组，每项为 {"name": 知识点名称, "description": 定义, "para": 依据的段号, "quote": 段内原文片段, "prereq": [本次结果中的先修知识点名称]}。
要求：quote 必须逐字来自对应段落；不要输出 JSON 以外的内容。

教材片段：
"""


def llm_conf():
    k = os.environ.get("KEMAI_LLM_KEY", "")
    return {"base": os.environ.get("KEMAI_LLM_BASE", ""), "model": os.environ.get("KEMAI_LLM_MODEL", ""), "key": bool(k),
            "ready": bool(os.environ.get("KEMAI_LLM_BASE") and os.environ.get("KEMAI_LLM_MODEL"))}


def chat(prompt, replay=True):
    """OpenAI 兼容 chat/completions。返回 (文本, 元信息)。相同模型+提示词默认回放存档，元信息会写明。"""
    c = llm_conf()
    f = DERIVED / "llm" / (hashlib.sha256((c["model"] + "\n" + prompt).encode()).hexdigest()[:20] + ".json")
    if replay and f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        return d["text"], {"mode": "回放", "model": d["model"], "at": d["at"]}
    if not c["ready"]:
        raise ValueError("未配置大模型。请在启动前设置 KEMAI_LLM_BASE、KEMAI_LLM_MODEL（及 KEMAI_LLM_KEY）。其余功能不受影响。")
    h = {"Content-Type": "application/json"}
    if os.environ.get("KEMAI_LLM_KEY"):
        h["Authorization"] = "Bearer " + os.environ["KEMAI_LLM_KEY"]
    req = urllib.request.Request(c["base"].rstrip("/") + "/chat/completions", json.dumps({"model": c["model"], "messages": [{"role": "user", "content": prompt}]}).encode(), h)
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read())
        text = d["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        raise ValueError(f"大模型服务返回 HTTP {e.code}：{e.read()[:200].decode('utf-8', 'replace')}")
    except (OSError, KeyError, IndexError, TypeError, ValueError) as e:
        raise ValueError(f"大模型调用失败：{e}")
    at = time.strftime("%Y-%m-%dT%H:%M:%S")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"model": c["model"], "at": at, "prompt": prompt, "text": text}, ensure_ascii=False, indent=1), encoding="utf-8")
    return text, {"mode": "真实调用", "model": c["model"], "at": at, "seconds": round(time.time() - t, 1)}


def llm_extract(section, replay=True):
    """用真实大模型抽取同一节，并逐条校验引文是否确实存在（防止编造）。"""
    S = corpus.sections()[int(section)]
    ps = [(i, corpus.paras()[i - 1]["text"]) for i in range(S["start"], S["end"] + 1) if corpus.paras()[i - 1]["text"].strip()]
    body, used = "", 0
    for i, t in ps:
        if len(body) > 24000:
            break
        body += f"[{i}] {t}\n"
        used += 1
    text, meta = chat(PROMPT + body, replay)
    m = re.search(r"\[.*\]", text, re.S)
    try:
        items = [x for x in json.loads(m.group(0)) if isinstance(x, dict) and x.get("name")]
    except (AttributeError, ValueError):
        raise ValueError("模型输出不是合法 JSON，原始输出已存档于 data/derived/llm/")
    P = dict(ps)
    for x in items:
        q = corpus.norm(str(x.get("quote") or ""))
        x["quoteOk"] = bool(q) and q in corpus.norm(P.get(x.get("para") if isinstance(x.get("para"), int) else -1, ""))
    G = gold(S)
    sc = score([str(x["name"]) for x in items], G)
    for x in items:
        x["match"], x["gold"] = sc["of"][str(x["name"])]
    ok = sum(x["quoteOk"] for x in items)
    tr = Trace("大模型抽取").add(N, f"{meta['mode']}：模型 {meta['model']}，时间 {meta['at']}", "")
    tr.add(N, f"送入「{S['title']}」{used}/{len(ps)} 段；得到 {len(items)} 个知识点，引文可逐字核对 {ok} 个", "")
    tr.add(N, f"与星光真实结果比较：精确召回 {sc['recall']}%，含近似 {sc['recallLoose']}%", "")
    return {"meta": meta, "items": items, "metrics": {k: v for k, v in sc.items() if k not in ("of", "hit")}, "quoteOk": ok, "trace": tr.out()}
