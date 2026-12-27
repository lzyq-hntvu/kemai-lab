"""图谱流水线测试：全程离线，用假模型走完整条流水线。python -m unittest tests.test_kgbuild"""
import ast
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kgbuild import export, llm as L, view  # noqa: E402
from kgbuild.stages import audit, book, extract, layout, pages, relate, resolve  # noqa: E402
from kgbuild.text import find_quote, name_key  # noqa: E402

try:
    import pypdfium2  # noqa: F401
    from PIL import Image
except ImportError:
    Image = None

PAGES = ["""@@page printed=none kind=toc
@@toc
第1章 进程 | 1
1.1 进程的概念 | 1
\\*\\*1.2 进程调度 | 2
第2章 死锁 | 3
附录 名词索引 | 4""", """@@page printed=1 kind=body
@@heading level=1
第1章 进程
@@heading level=2
1.1 进程的概念
@@definition
**进程**是程序的一次执行过程，是系统进行资源分配的基本单位。
@@para
进程在执行中会经历就绪、运行和阻塞三种状态，""", """@@page printed=2 kind=body
@@para cont=1
状态之间的转换由操作系统控制。
@@heading level=2
1.2 进程调度
@@definition
**进程调度**按照一定的算法从就绪队列中选取一个进程，把处理机分配给它。""", """@@page printed=3 kind=body
@@heading level=1
第2章 死锁
@@definition
**死锁**是指多个进程因竞争资源而造成的一种互相等待的僵局。
@@theorem
**银行家算法**在分配前检查系统是否仍处于安全状态。""", """@@page printed=4 kind=index
@@index
进程（process） | 1
暗藏术语（held out） | 3"""]


def node(k, name, typ, block, quote, needs=(), parent=None):
    return {"key": k, "name": name, "type": typ, "aliases": [], "en": "", "parent": parent, "definition": name + "的定义", "basis": "textbook", "evidence": [{"block": block, "quote": quote, "role": "definition"}], "objective": "说明" + name, "level": "core", "facts": [], "needs": list(needs)}


class Fake(L.LLM):
    """按提示词种类返回固定答案，并记下全部提示词。"""
    seen, live = [], 0

    def _live(self, model, role, system, text, images, tag, key, f, attempt):
        Fake.seen.append(text)
        Fake.live += 1
        out = self.answer(role, text, tag)
        out = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps({"output": out}), encoding="utf-8")
        self._rec({"at": "", "role": role, "tag": tag, "model": model, "key": key[:8], "ok": True, "sec": 0, "in": 1, "out": 1, "usd": .01})
        return out

    def answer(self, role, t, tag):
        if role == "transcribe":
            return PAGES[int(re.search(r"\d+", tag)[0]) - 1]
        if role == "plan":
            return {"title": "操作系统", "subject": "计算机", "audience": "", "goal": "理解操作系统", "modules": [{"title": "进程与调度", "sections": ["1.1", "1.2"], "aim": "说明进程"}, {"title": "死锁", "sections": ["2"], "aim": "说明死锁"}]}
        if tag.startswith("抽取 m01"):
            bad = [] if "上一次输出不合要求" in t else [{"block": "p2-3", "quote": "这句话教材里根本没有出现过", "role": "statement"}] * 2
            a = node("n1", "进程", "concept", "p2-3", "程序的一次执行过程")
            a["evidence"] += bad
            return {"nodes": [a, node("n2", "进程调度", "algorithm", "p9-9", "按照一定的算法从就绪队列中选取一个进程", ["进程"])], "relations": [{"from": "n2", "type": "uses", "to": "n1", "reason": "调度的对象是进程", "basis": "inferred"}]}
        if tag.startswith("抽取 m02"):
            return {"nodes": [node("n1", "死锁", "concept", "p4-2", "多个进程因竞争资源而造成的一种互相等待的僵局", ["进程"]), node("n2", "进程", "concept", "p4-2", "多个进程因竞争资源")], "relations": []}
        if role == "audit":
            g = re.findall(r"^(g\d+)｜.*?｜(.*?)｜块 (\S+)$", t, re.M)
            add = [node("a1", "银行家算法", "algorithm", b, "在分配前检查系统是否仍处于安全状态", ["死锁"]) for i, x, b in g if x == "银行家算法"]
            return {"add": add, "alias": [], "skip": [{"item": i, "reason": "测试"} for i, x, b in g if x != "银行家算法"], "fix": []}
        if tag == "别名排查":
            return []
        if tag == "消歧":
            return [{"id": q, "verdict": "same" if "“进程”" in a and "“进程”" in b else "different", "why": "", "name_a": "", "name_b": ""} for q, a, b in re.findall(r"^(q\d+)\n  A (.*)\n  B (.*)$", t, re.M)]
        if tag.startswith("关系"):
            I = {n: k for k, n in re.findall(r"(m\d\d[\w-]+)｜([^｜；\n]+)", t.split("【全书知识点索引】")[1].split("【其他章节")[0])}
            r = lambda a, y, b: {"from": I[a], "type": y, "to": I[b], "reason": "测试", "basis": "inferred"}
            return {"relations": [r("进程", "prerequisite", "死锁"), r("死锁", "prerequisite", "银行家算法"), r("银行家算法", "prerequisite", "进程"), r("进程", "prerequisite", "银行家算法")], "unresolved": []}
        if tag == "盲审":
            ok = {("进程", "死锁"), ("死锁", "银行家算法"), ("进程", "银行家算法")}
            out = []
            for i, b, a in re.findall(r"^(r\d+)　学习「(.*?)」之前，必须先理解「(.*?)」", t, re.M):
                out.append({"id": i, "answer": "yes" if (a, b) in ok else "reverse" if (b, a) in ok else "no"})
            return out + [{"id": i, "answer": "yes"} for i in re.findall(r"^(r\d+)　「", t, re.M)]
        if tag == "仲裁":
            return [{"id": i, "verdict": "keep"} for i in re.findall(r"^(r\d+)$", t, re.M)]
        raise AssertionError((role, tag))


@unittest.skipUnless(Image, "需要 pypdfium2 与 pillow")
class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib

        from kgbuild import cli
        cls.d = Path(tempfile.mkdtemp())
        im = [Image.new("L", (200, 280), 250 - i) for i in range(5)]
        im[0].save(cls.d / "b.pdf", save_all=True, append_images=im[1:])
        cls.cli, cls.old = cli, cli.LLM
        cli.LLM = Fake
        cli.main(["run", str(cls.d / "w/os"), "--pdf", str(cls.d / "b.pdf"), "--set", "digitize.second=none", "backend.parallel=2"])
        cls.ws = view.Workspace(cls.d / "w/os")
        cls.g = cls.ws.read("graph.json")
        cls.first = Fake.live
        importlib.invalidate_caches()

    @classmethod
    def tearDownClass(cls):
        cls.cli.LLM = cls.old

    def test_structure(self):
        b = self.ws.read("book/book.json")
        self.assertEqual([s["id"] for s in b["sections"]], ["1", "1.1", "1.2", "2"])
        self.assertTrue(b["sections"][2]["optional"])
        self.assertEqual(b["page_offset"], 1)
        x = next(b for b in self.ws.read("book/blocks.json") if "三种状态" in b["text"])
        self.assertIn("由操作系统控制", x["text"])
        self.assertEqual([s["pdf"] for s in x["spans"]], [2, 3])

    def test_graph(self):
        N = {n["name"]: n for n in self.g["nodes"]}
        self.assertEqual(set(N), {"进程", "进程调度", "死锁", "银行家算法"})
        self.assertEqual(N["进程"]["also_in"], ["m02"])                         # 两处的“进程”合并
        self.assertEqual(N["银行家算法"]["history"]["added_by"], "audit")      # 查漏补出
        self.assertEqual(N["进程调度"]["sources"][0]["block"], "p3-3")          # 错误的块编号被改正
        self.assertTrue(all(n["sources"] for n in N.values()))
        self.assertEqual(self.g["checks"]["problems"], [])

    def test_cycle_and_direct(self):
        N = {n["id"]: n["name"] for n in self.g["nodes"]}
        P = {(N[e["from"]], N[e["to"]]): e for e in self.g["edges"] if e["type"] == "prerequisite"}
        self.assertEqual(P["银行家算法", "进程"]["status"], "disputed")          # 环上最弱的一条
        self.assertEqual(P["进程", "死锁"]["status"], "accepted")
        self.assertFalse(P["进程", "银行家算法"]["direct"])                      # 可由另外两条推出

    def test_index_is_held_out(self):
        self.assertIn("暗藏术语", self.ws.p("book/withheld.json").read_text(encoding="utf-8"))
        self.assertFalse([t for t in Fake.seen if "暗藏术语" in t])

    def test_resume_costs_nothing(self):
        n = Fake.live
        self.cli.main(["run", str(self.ws.root), "--force"])
        self.assertEqual(Fake.live, n)

    def test_budget_stops(self):
        b = self.ws.build
        r = Path(tempfile.mkdtemp()) / "x"
        with self.assertRaises(SystemExit) as e:
            self.cli.main(["run", str(r), "--pdf", str(self.d / "b.pdf"), "--set", "backend.budget_usd=0", "digitize.second=none"])
        self.assertIn("预算", str(e.exception))
        self.assertEqual(b, self.ws.build)

    def test_corrections_freeze_export(self):
        H = lambda p, d: json.loads(view.handle(self.d / "w", "POST", "api/" + p, json.dumps({"ws": "os", **d}).encode())[2])
        m = H("freeze", {})
        self.assertTrue(H("correct", {"kind": "node", "op": "edit", "name": "死锁", "set": {"definition": "人工改写"}})["ok"])
        g = self.ws.read("graph.json")
        self.assertEqual(next(n for n in g["nodes"] if n["name"] == "死锁")["definition"], "人工改写")
        self.cli.main(["run", str(self.ws.root), "--force"])                   # 重新生成后修正仍在
        self.assertEqual(next(n for n in self.ws.read("graph.json")["nodes"] if n["name"] == "死锁")["definition"], "人工改写")
        rel, bad, _ = export.verify(self.ws)
        self.assertEqual((rel["release"], bad), (m["release"], []))
        self.assertEqual(self.ws.read("releases/r1/graph.json")["generated"]["corrections"], 0)
        c = export.compat(self.g)
        flat = lambda L: [y for x in L for y in [x["nodeName"], *flat(x["children"])]]
        self.assertTrue({"进程", "死锁", "银行家算法"} <= set(flat(c["nodeList"])))
        self.assertEqual({s["edgeName"] for s in c["spoList"]}, {"先修", "相关"})
        self.assertEqual(len(export.export(self.ws)), 4)

    def test_view_is_contained(self):
        for p in ("../../etc/passwd", "%2e%2e/llm.py", "api/graph?ws=../x", "export/os/..%2fbuild.json"):
            self.assertGreaterEqual(view.handle(self.d / "w", "GET", p)[0], 400, p)
        self.assertEqual(view.handle(self.d / "w", "GET", "page/os/2.png")[1], "image/png")
        self.assertEqual(view.handle(self.d / "w", "GET", "")[0], 200)


class Units(unittest.TestCase):
    def test_quote(self):
        B = [("a", "树的**结点**包含一个数据元素，及若干指向其子树的分支。"), ("b", "时间复杂度为 $O(n^2)$。")]
        self.assertEqual(find_quote("结点包含一个数据元素,及若干", B)[:2], ("a", "exact"))
        self.assertEqual(find_quote("时间复杂度为 O(n^2)", B)[0], "b")
        self.assertIsNone(find_quote("结点必须包含两个以上的关键字才合法", B))

    def test_bad_quotes_are_never_kept_as_textbook(self):
        n = node("n1", "甲", "concept", "p1-1", "原文没有的一句话说明")
        d = extract.tidy({"nodes": [n]}, [{"id": "p1-1", "text": "完全不同的内容在这里"}])
        self.assertEqual((d["nodes"][0]["basis"], d["nodes"][0]["evidence"]), ("inferred", []))

    def test_numbering(self):
        self.assertEqual(book.number("**8.5　无用单元收集")[0], "8.5")
        self.assertEqual(book.number("第十二章 文件")[:2], ("12", "文件"))
        self.assertEqual(book.number("Chapter 3 Scheduling")[:2], ("3", "Scheduling"))
        self.assertIsNone(book.number("2. B-树查找分析")[0])

    def test_scc(self):
        self.assertEqual(relate.scc([(1, 2), (2, 3), (3, 1), (3, 4)]), [{1, 2, 3}])
        self.assertEqual(relate.scc([(1, 2), (2, 3)]), [])

    def test_transcript_errors(self):
        with self.assertRaises(L.Invalid):
            pages.parse("没有页头")
        self.assertEqual(pages.parse("@@page printed=·12· kind=body\n@@para\n甲")["printed"], 12)

    def test_layout_compare(self):
        pg = {"blocks": [{"type": "para", "text": "进程是程序的一次执行过程，是资源分配的基本单位。"}]}
        raw = {"blocks": [{"label": "text", "bbox": [0, 0, 1, .2], "text": "进程是程序的一次执行过程，是资源分配的基本单位。"}, {"label": "text", "bbox": [0, .5, 1, .6], "text": "这一段被主转写遗漏了，应当出现在清单里。"}]}
        c = layout.compare(pg, raw, "")
        self.assertEqual(c["boxes"], [[0, 0, 1, .2]])
        self.assertEqual(len(c["missing"]), 1)

    def test_name_key(self):
        self.assertEqual(name_key("B-树（多路平衡）"), name_key("B 树"))


class Independence(unittest.TestCase):
    """生成流水线不得接触课脉已有的图谱与课程数据。"""
    def test_imports(self):
        for f in (ROOT / "kgbuild").rglob("*.py"):
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else []
                self.assertFalse([x for x in names if x.split(".")[0] in ("kemai", "study", "atlas")], f.name)

    def test_no_course_data_paths(self):
        for f in (ROOT / "kgbuild").rglob("*.py"):
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"data/(raw|derived|study)|946|xiaoya|小雅", f.name)

    def test_prompts_have_no_course_terms(self):
        T = ("链表", "二叉", "广义表", "哈希", "散列", "排序", "栈", "图的", "遍历", "查找表", "408", "真题")
        for f in (ROOT / "kgbuild/prompts").glob("*.md"):
            t = f.read_text(encoding="utf-8")
            self.assertFalse([x for x in T if x in t], f.name)

    def test_withheld_only_read_by_evaluation(self):
        self.assertEqual([f.name for f in sorted((ROOT / "kgbuild").rglob("*.py")) if "withheld" in f.read_text(encoding="utf-8")], ["evaluate.py", "book.py"])


if __name__ == "__main__":
    unittest.main()
