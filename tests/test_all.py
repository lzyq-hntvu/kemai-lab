"""python -m unittest -v。断言分两类：与真实回读一致（复现）；自主实现的行为约束。"""
import http.server
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from pathlib import Path as _P

if not (_P(__file__).resolve().parents[1] / "data/raw/knowledge_graph_GRAPH.json").exists():
    raise unittest.SkipTest("缺少私有数据资产，见 data/README.md")

os.environ["KEMAI_VAR"] = tempfile.mkdtemp(prefix="kemai-test-")
for k in ("KEMAI_LLM_BASE", "KEMAI_LLM_MODEL", "KEMAI_LLM_KEY"):
    os.environ.pop(k, None)

from kemai import audit, bridge, corpus, experiments as ex, gen, impact, runtime as rt, seed, server, tags, xlsx  # noqa: E402
from kemai.db import Lab  # noqa: E402

ASIS, FULL = seed.asis()[0], seed.full()[0]


class 复现与真实回读一致(unittest.TestCase):
    def test_知识图谱节点与边(self):
        d = corpus.readback("gb-data.json")["data"]
        real = {n["nodeName"]: (n["level"], n["sort"]) for n in d["nodeList"]}
        mine = {n["name"]: (n["level"], n["sort"]) for n in ASIS.q("SELECT * FROM node WHERE graph_id=?", ASIS.gid(1))}
        self.assertEqual(real, mine)
        idn = {n["nodeId"]: n["nodeName"] for n in d["nodeList"]}
        re_ = {(idn[e["outNodeId"]], e["edgeEnName"], idn[e["inNodeId"]]) for e in d["spoList"]}
        me = {(r["a"], r["en"], r["b"]) for r in ASIS.q("SELECT o.name a,e.en,i.name b FROM edge e JOIN node o ON o.node_id=e.out_id JOIN node i ON i.node_id=e.in_id WHERE e.graph_id=?", ASIS.gid(1))}
        self.assertEqual(re_, me)

    def test_第七章问题图谱(self):
        T = corpus.readback("pg-tree-final.json")["data"]
        n = {x["nodeId"]: x for x in T["nodeList"]}
        real = {(n[e["outNodeId"]]["nodeName"], e["edgeEnName"], n[e["inNodeId"]]["nodeName"]) for e in T["linkList"]}
        mine = {(r["a"], r["en"], r["b"]) for r in ASIS.q("SELECT o.name a,e.en,i.name b FROM edge e JOIN node o ON o.node_id=e.out_id JOIN node i ON i.node_id=e.in_id WHERE e.graph_id=?", ASIS.gid(2))}
        self.assertEqual(real, mine)
        kp = {x["nodeName"]: x["nodeProperty"][0]["businessNum"] for x in T["nodeList"] if x["level"] == 2}
        self.assertEqual(kp, {p["name"]: len(p["knowledge"]) for p in bridge.read_pg(ASIS)["problems"]})

    def test_覆盖导入残留标签(self):
        r = dict(map(tuple, audit.run("orphan")[0]["rows"]))
        self.assertEqual((r["原平台界面残留名称数"], r["多出"]), (8, 0))
        self.assertTrue(r["重放后孤儿名称与界面一致"].startswith("8/8"))

    def test_六层级被拒绝且零写入(self):
        c = ASIS.clone()
        a = c.counts()
        r = bridge.import_pg(c, corpus.pg_test("neg1-6levels.xlsx"))
        self.assertFalse(r["ok"])
        self.assertEqual(r["message"], "层级最多为5级")
        self.assertEqual(a, c.counts())

    def test_静默丢弃仍提示成功(self):
        c = Lab()
        bridge.write_kg(c, corpus.kg())
        r = bridge.import_pg(c, corpus.pg_test("neg2-bad-kp.xlsx"))
        self.assertEqual((r["message"], r["hidden"]), ("导入成功", True))

    def test_邻居接口(self):
        d = corpus.readback("gb-data.json")["data"]
        idn = {n["nodeId"]: n["nodeName"] for n in d["nodeList"]}
        N = ASIS.names(1)
        for v in corpus.readback("api_outvertexs_samples.json").values():
            self.assertEqual({idn[x["id"]] for x in v["res"]}, {x["name"] for x in rt.neighbors(ASIS, N[idn[v["vid"]]])})

    def test_档位边界(self):
        self.assertEqual([rt.grade(x) for x in (None, -1, 0, 9.9, 10, 49.9, 50, 89.9, 90, 100)], ["未检测", "未检测", "不了解", "不了解", "了解", "了解", "掌握", "掌握", "精通", "精通"])


class 转换与标签(unittest.TestCase):
    def test_xlsx往返(self):
        rows = corpus.rows_pg()
        import io
        self.assertEqual([(r + [None] * 5)[:5] for r in xlsx.read(io.BytesIO(bridge.pg_xlsx(rows)))[1][2:]], rows)

    def test_严格模式零写入_修复模式报告(self):
        rows = [["甲", "Q1？", "a", "Q2？", "深度优先搜索,不存在的点"], ["乙", "Q2？", "b", None, "深度优先搜素"]]
        c = Lab()
        bridge.write_kg(c, corpus.kg())
        self.assertFalse(bridge.import_pg(c, rows, "append", "strict")["ok"])
        self.assertEqual(c.counts()["node2"], 0)
        r = bridge.import_pg(c, rows, "append", "repair")
        self.assertEqual((r["ok"], len(r["issues"]), r["kp"], r["gl"]), (True, 2, 2, 1))

    def test_删除与移除不对称(self):
        c = FULL.clone()
        u = c.names(1)["深度优先搜索"]
        q = c.val("SELECT question_id FROM question_label WHERE label_uid=?", u)
        tags.unbind_question(c, q, u)
        self.assertTrue(c.one("SELECT 1 FROM question WHERE id=?", q))
        tags.delete_question(c, q)
        self.assertFalse(c.one("SELECT 1 FROM question WHERE id=?", q))
        self.assertEqual(c.val("SELECT COUNT(*) FROM question_label WHERE question_id=?", q), 0)

    def test_批量上限与页段校验(self):
        with self.assertRaises(ValueError):
            tags.append_labels(FULL.clone(), ["x"] * 201, ["y"])
        c = FULL.clone()
        r = c.one("SELECT * FROM section LIMIT 1")
        tags.save_sections(c, r["resource_id"], r["label_uid"], [(5, 2)])
        self.assertEqual(c.one("SELECT start,end FROM section WHERE resource_id=? AND label_uid=?", r["resource_id"], r["label_uid"]), {"start": 2, "end": 5})
        with self.assertRaises(ValueError):
            tags.save_sections(c, r["resource_id"], r["label_uid"], [(1, 99999)])


class 更新影响(unittest.TestCase):
    def test_改名(self):
        r = {s["name"]: s["total"] for s in impact.compare(FULL, [{"op": "rename", "node": "深度优先搜索", "to": "图的深度优先遍历"}])["strategies"]}
        self.assertNotIn("完好", r["全量替换（旧标签残留）"])
        self.assertGreater(r["同名复用 ID"]["悬空"], 0)
        self.assertEqual(set(r["定义感知映射"]), {"完好"})

    def test_同名换义不得静默继承(self):
        r = {s["name"]: s["total"] for s in impact.compare(FULL, [{"op": "reuse", "node": "深度优先搜索", "to": "把文件按块读入内存并建立索引"}])["strategies"]}
        self.assertGreater(r["同名复用 ID"].get("错挂", 0), 0)
        self.assertEqual(r["定义感知映射"].get("错挂", 0), 0)

    def test_不污染沙箱_且拒绝成环(self):
        a = FULL.counts()
        impact.compare(FULL, [{"op": "delete", "node": "图的遍历"}])
        self.assertEqual(a, FULL.counts())
        with self.assertRaises(ValueError):
            impact.compare(FULL, [{"op": "move", "node": "图的遍历", "to": "深度优先搜索"}])


class 教学运行(unittest.TestCase):
    def setUp(self):
        self.c = FULL.clone()
        self.u = self.c.names(1)["堆排序算法"]

    def test_有标签无活动则入口为空(self):
        r = rt.click_node(self.c, self.u)
        self.assertIsNone(r["entry"])
        self.assertGreater(r["labelQuestions"], 0)
        rt.publish(self.c, self.u)
        self.assertIsNotNone(rt.click_node(self.c, self.u)["entry"])

    def test_次日才更新_窗口与口径(self):
        q = rt.draw(self.c, self.u, 1)[0]
        for s in (0, 1, 1, 1):
            rt.submit(self.c, "s1", [(q, s)])
        self.assertNotIn(self.u, rt.mastery(self.c, "s1"))
        rt.next_day(self.c)
        self.assertEqual(rt.mastery(self.c, "s1")[self.u], 100)
        rt.submit(self.c, "s1", [(q, 0)], "自主练习")
        rt.next_day(self.c)
        self.assertEqual(rt.mastery(self.c, "s1")[self.u], 100)
        rt.next_day(self.c, count_self=True)
        self.assertLess(rt.mastery(self.c, "s1")[self.u], 100)

    def test_先修回溯(self):
        for p, _ in rt.prereq(self.c, self.u):
            self.c.x("INSERT INTO mastery VALUES('s1',?,95,1,1)", p)
        p = self.c.names(1)["大顶堆"]
        self.c.x("UPDATE mastery SET value=20 WHERE label_uid=?", p)
        self.c.x("INSERT INTO mastery VALUES('s1',?,10,1,1)", self.u)
        self.assertEqual(rt.diagnose(self.c, "s1", self.u)["suggest"], "大顶堆")

    def test_组卷不重复_扩展不减少(self):
        cs = [{"uid": self.c.names(1)[n], "n": 4} for n in ("最小生成树", "深度优先搜索", "图的遍历")]
        a, b = rt.smart_paper(self.c, cs), rt.smart_paper(self.c, cs, "subtree")
        ids = [i["id"] for p in b["parts"] for i in p["items"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(b["got"], a["got"])


class 证据与抽取(unittest.TestCase):
    def test_复核数字(self):
        r = {a["key"]: dict(map(tuple, a["rows"])) for a in audit.run()}
        self.assertTrue(r["children"]["children 在 Excel「关联问题」列中的比例"].startswith("246/246"))
        self.assertTrue(r["children"]["第七章：原始分解关系与真实回读 gl 边一致"].startswith("25/25"))
        self.assertEqual(r["coverage"]["重算结果"], "283/877 = 0.3227")
        self.assertTrue(r["sort"]["「同父先连续编号，再逐个下钻」吻合"].startswith("946/946"))
        self.assertTrue(r["quote"]["两者合计"].startswith("1159/1159"))

    def test_抽取随输入变化(self):
        a = gen.extract(text="栈(Stack)是限定仅在表尾进行插入或删除操作的线性表。")
        self.assertIn("栈", "".join(c["name"] for c in a["candidates"]) or "栈")
        b = gen.extract(text="红黑树(Red Black Tree)是一种自平衡的二叉查找树。")
        self.assertIn("红黑树", [c["name"] for c in b["candidates"]])
        self.assertNotEqual([c["name"] for c in a["candidates"]], [c["name"] for c in b["candidates"]])

    def test_实验可重复(self):
        for k in ("X3", "X6", "X7"):
            p = {"students": 20} if k != "X3" else {}
            a, b = (ex.run(None, k, p, save=False) for _ in range(2))
            self.assertEqual(json.dumps(a["tables"], ensure_ascii=False), json.dumps(b["tables"], ensure_ascii=False), k)
        self.assertNotEqual(a["tables"], ex.run(None, "X7", {"students": 20, "seed": 2}, save=False)["tables"])


class 服务(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = server.serve(0)
        cls.p = cls.s.server_address[1]
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def call(self, name, body=None, headers=None, method="POST"):
        r = urllib.request.Request(f"http://127.0.0.1:{self.p}/{name}", json.dumps(body or {}).encode() if method == "POST" else None, headers or {"Content-Type": "application/json"}, method=method)
        try:
            with urllib.request.urlopen(r) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_基本与防护(self):
        self.assertEqual(self.call("", method="GET")[0], 200)
        self.assertEqual(self.call("../run.py", method="GET")[0], 404)
        self.assertEqual(self.call("%2e%2e/run.py", method="GET")[0], 404)
        self.assertEqual(json.loads(self.call("api/state")[1])["counts"]["node1"], 946)
        self.assertEqual(self.call("api/state", headers={"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.call("api/state", headers={"Content-Type": "application/json", "Host": "evil.example"})[0], 403)
        self.assertEqual(self.call("api/none")[0], 404)
        self.assertEqual(self.call("api/tree", {"nope": 1})[0], 400)
        self.assertEqual(self.call("api/snapshot", {"name": "../x"})[0], 400)
        self.assertEqual(self.call("api/bridge_rows", {"b64": "AAAA"})[0], 400)

    def test_大模型适配器_模拟服务(self):
        """用本机模拟服务检验请求格式、引文核对与回放标记；不代表真实模型效果。"""
        got = []

        class M(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                got.append((self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                t = json.dumps([{"name": "深度优先搜索", "description": "d", "para": 2325, "quote": "深度优先搜索可从图中某个顶点 v 出发"}, {"name": "编造点", "para": 2325, "quote": "教材里没有这句话"}], ensure_ascii=False)
                b = json.dumps({"choices": [{"message": {"content": "```json\n" + t + "\n```"}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
        m = http.server.HTTPServer(("127.0.0.1", 0), M)
        threading.Thread(target=m.serve_forever, daemon=True).start()
        sec = next(i for i, s in enumerate(corpus.sections()) if s["title"].startswith("7.3"))
        self.assertEqual(self.call("api/gen_llm", {"section": sec})[0], 400)       # 未配置时给出说明
        from pathlib import Path
        old, gen.DERIVED = gen.DERIVED, Path(tempfile.mkdtemp())
        os.environ.update(KEMAI_LLM_BASE=f"http://127.0.0.1:{m.server_port}/v1", KEMAI_LLM_MODEL="mock", KEMAI_LLM_KEY="k")
        try:
            a, b = gen.llm_extract(sec), gen.llm_extract(sec)
        finally:
            gen.DERIVED = old
            for k in ("KEMAI_LLM_BASE", "KEMAI_LLM_MODEL", "KEMAI_LLM_KEY"):
                os.environ.pop(k)
            m.shutdown()
            m.server_close()
        self.assertEqual((a["meta"]["mode"], b["meta"]["mode"], len(got)), ("真实调用", "回放", 1))
        self.assertEqual(got[0][:2], ("/v1/chat/completions", "Bearer k"))
        self.assertEqual([x["quoteOk"] for x in a["items"]], [True, False])


if __name__ == "__main__":
    unittest.main()
