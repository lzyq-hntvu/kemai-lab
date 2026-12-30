"""课程地图（M1）的数据与服务测试。界面测试见 tests/browser/。"""
import copy
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from atlas import server
from guide import data

GRAPH, GEO, META = (json.loads(p.read_text(encoding="utf-8")) for p in (data.GRAPH, data.GEO, data.META))


class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(data.load())

    def test_real_scale(self):
        d = self.d
        self.assertEqual((len(d["chapters"]), len(d["topics"]), len(d["nodes"]), len(d["edges"])), (12, 45, 711, 2020))
        self.assertFalse({e["id"] for e in d["edges"]} & {e["id"] for e in GRAPH["edges"] if e["status"] != "accepted"})

    def test_frozen_positions(self):
        self.assertEqual(data.sha(data.GEO.read_bytes())[:12], "191c0af737d4")
        for n in self.d["nodes"]:
            self.assertEqual((n["x"], n["y"]), (GEO["pt"][n["id"]]["x"], GEO["pt"][n["id"]]["y"]))

    def test_links_and_bridges(self):
        L = {(l["a"], l["b"]): l for l in self.d["links"]}
        self.assertEqual((len(L), sum(1 for l in L.values() if l["bridge"])), (27, 13))
        self.assertEqual(len(L[2, 5]["edges"]), 15)
        self.assertIsNone(L[2, 5]["bridge"])

    def test_relations_come_from_graph(self):
        G = {e["id"]: e for e in GRAPH["edges"]}
        for e in self.d["edges"]:
            g = G[e["id"]]
            self.assertEqual((e["from"], e["to"], e["type"], e["reason"], e["basis"], e["by"], e["was"]), (g["from"], g["to"], g["type"], g["reason"], g["basis"], g["check"]["by"], g.get("was")))
            self.assertEqual([s["pg"] for s in e["src"]], [s["printed"] for s in g["sources"][:1]])
            self.assertEqual(bool(e["src"]), e["basis"] == "textbook")
        r = next(e for e in self.d["edges"] if e["id"] == "r1887")
        self.assertEqual((r["type"], r["was"], r["by"]), ("is_a", "prerequisite", "arbitrated"))


class Check(unittest.TestCase):
    """MAP-12：两份文件互相校验，有问题就拒绝载入。"""
    def bad(self, graph=None, geo=None):
        return " ".join(data.check(graph or GRAPH, geo or GEO, META["canvas"]))

    def test_clean(self):
        self.assertEqual(self.bad(), "")

    def test_missing_node(self):
        g = copy.deepcopy(GEO)
        del g["pt"]["k5eb5a4816d"]
        self.assertRegex(self.bad(geo=g), "坐标中缺少知识点：k5eb5a4816d")
        g = copy.deepcopy(GRAPH)
        g["nodes"] = [n for n in g["nodes"] if n["id"] != "k5eb5a4816d"]
        self.assertRegex(self.bad(graph=g), "图谱中缺少知识点：k5eb5a4816d")

    def test_dangling_edge(self):
        g = copy.deepcopy(GRAPH)
        g["edges"].append({**g["edges"][0], "id": "r9999", "to": "knone"})
        self.assertRegex(self.bad(graph=g), "不存在的知识点：r9999")
        g = copy.deepcopy(GEO)
        g["edges"].append(["knone", "uses", "k5eb5a4816d"])
        self.assertRegex(self.bad(geo=g), "坐标文件中有关系指向不存在的知识点")

    def test_changed_relation_topic_and_canvas(self):
        g = copy.deepcopy(GRAPH)
        next(e for e in g["edges"] if e["id"] == "r1887")["type"] = "prerequisite"
        self.assertRegex(self.bad(graph=g), "关系不一致")
        g = copy.deepcopy(GEO)
        g["pt"]["k5eb5a4816d"].update(m="m01", x=5000)
        self.assertRegex(self.bad(geo=g), "所属的章或主题不一致.*超出画布")

    def test_load_refuses_changed_file(self):
        with tempfile.TemporaryDirectory() as t:
            g = copy.deepcopy(GEO)
            del g["pt"]["k5eb5a4816d"]
            f = Path(t) / "geo.json"
            f.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(data.Invalid) as c:
                data.load(geo=f)
            self.assertRegex(str(c.exception), "坐标版本不符.*缺少知识点")
            # 仅换行符不同（Windows 检出）不算版本不符
            f.write_bytes(data.GRAPH.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            self.assertEqual(data.load(graph=f), data.load())


class Modes(unittest.TestCase):
    """SYS-08：两种服务模式都能打开；SYS-01：原有入口不变。"""
    def run_mode(self, full):
        with mock.patch.object(server, "full_data", return_value=full):
            s, f = server.serve(0)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def get(path, method="GET", **h):
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=20)
            c.request(method, path, headers={"Host": f"127.0.0.1:{s.server_address[1]}", **h})
            r = c.getresponse()
            x = r.status, r.read(), dict(r.getheaders())
            c.close()
            return x
        return get

    def same(self, get):
        self.assertEqual(get("/guide")[2]["Location"], "/guide/")
        c, b, h = get("/guide/")
        self.assertEqual((c, "课程地图" in b.decode()), (200, True))
        for f in ("app.js", "map.js", "style.css"):
            self.assertEqual(get("/guide/" + f)[0], 200)
        c, b, h = get("/guide/api/map")
        self.assertEqual((c, len(json.loads(b)["nodes"])), (200, 711))
        self.assertEqual(get("/guide/../../run.py")[0], 404)
        self.assertEqual(get("/guide/%2e%2e/server.py")[0], 404)
        self.assertEqual(get("/guide/", "POST")[0], 405)
        self.assertEqual(get("/guide/api/map", Host="evil.example")[0], 403)
        self.assertEqual(get("/kg/")[0], 200)
        self.assertEqual(get("/kg/api/list")[0], 200)

    def test_repo_only(self):
        get = self.run_mode(False)
        self.same(get)
        self.assertEqual(get("/")[2]["Location"], "/kg/")

    @unittest.skipUnless(server.full_data(), "缺少完整课程数据")
    def test_full(self):
        get = self.run_mode(True)
        self.same(get)
        self.assertIn("学习台", get("/")[1].decode())
        self.assertEqual(get("/lab/")[0], 200)

    def test_bad_data_is_reported(self):
        get = self.run_mode(False)
        with mock.patch.object(data, "load", side_effect=data.Invalid(["坐标中缺少知识点：k1"])):
            c, b, _ = get("/guide/api/map")
        self.assertEqual((c, json.loads(b)["problems"]), (409, ["坐标中缺少知识点：k1"]))


if __name__ == "__main__":
    unittest.main()
