"""学习路线与首个任务（M2）的数据、记录与服务测试。界面测试见 tests/browser/journey.js。"""
import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from atlas import server
from guide import content, data, log, media, sorts

NEAR = [13, 27, 38, 55, 49, 65, 76, 97]


class Sorts(unittest.TestCase):
    def test_counts(self):
        """LEARN-07"""
        c = sorts.compare(NEAR)
        self.assertEqual([c["near"]["insertion"]["n"], c["near"]["selection"]["n"], c["reverse"]["insertion"], c["reverse"]["selection"]], [8, 28, 35, 28])

    def test_steps_match_counts(self):
        for a in (NEAR, NEAR[::-1], [3, 1, 2], [2, 2, 1], [5]):
            for f in (sorts.insertion, sorts.selection):
                r = f(a)
                self.assertEqual(r["sorted"], sorted(a))
                self.assertEqual(sum(x["n"] for x in r["rows"]), r["n"])
                self.assertEqual([s["n"] for s in r["steps"]], [*range(1, r["n"] + 1), r["n"]])


class Content(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name) / "guide"
        shutil.copytree(content.DIR, self.d)
        p = mock.patch.dict(os.environ, {"KEMAI_ROUTE": ""})
        p.start()
        self.addCleanup(p.stop)

    def edit(self, name, f, to=None):
        x = json.loads((self.d / name).read_text(encoding="utf-8"))
        f(x)
        (self.d / (to or name)).write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")

    def test_shipped(self):
        g = content.load()
        self.assertEqual((len(g["route"]["stages"]), g["route"]["origin"], g["notes"]), (7, "manual", []))
        self.assertEqual([t["task_id"] for t in g["tasks"] if t["open"]], ["nearly-sorted"])
        for t in g["tags"].values():
            self.assertFalse(t["checked"])
        quote = g["case"]["quote"]
        self.assertIn(g["case"]["need"]["from"], quote)
        self.assertNotRegex(json.dumps(g["case"], ensure_ascii=False).replace("不含得分、掌握程度或学习时长", ""), "得分|掌握程度|时长")

    def test_every_route_is_valid(self):
        nodes, tasks = {n["id"] for n in json.loads(data.load())["nodes"]}, content.read(content.DIR / "tasks.json")["tasks"]
        for f in (content.DIR / "routes").glob("*.json"):
            self.assertEqual(content.check_route(content.read(f), tasks, nodes), [], f.name)

    def test_bad_route_falls_back(self):
        """SYS-04：指出位置，继续使用上一版。"""
        def bad(r):
            r["version"] = 2
            r["stages"][2]["node_ids"][1] = "knone"
            r["stages"][0]["task_ids"] = ["nothing"]
        self.edit("routes/demo-v1.json", bad, "routes/demo-v2.json")
        self.edit("current.json", lambda c: c.update(version=2))
        g = content.load(self.d)
        self.assertEqual(g["route"]["version"], 1)
        self.assertRegex("；".join(g["notes"]), r"demo@2：stages\[0\].*task_ids\[0\].*nothing.*stages\[2\].*node_ids\[1\].*knone")

    def test_running_server_keeps_last_good(self):
        self.assertEqual(content.load(self.d)["notes"], [])
        (self.d / "routes/demo-v1.json").write_text("{", encoding="utf-8")
        g = content.load(self.d)
        self.assertEqual((g["route"]["version"], len(g["notes"])), (1, 1))
        content.GOOD.pop(str(self.d))
        with self.assertRaises(data.Invalid) as c:
            content.load(self.d)
        self.assertRegex(str(c.exception), "没有可用的上一版")

    def test_bad_task_and_tag(self):
        self.edit("tasks.json", lambda x: x["tasks"][1].update(anchor_node="kx", watch="wz-ds/none"))
        self.edit("tags.json", lambda x: x["tags"][0]["nodes"][0].update(id="ky"))
        with self.assertRaises(data.Invalid) as c:
            content.load(self.d)
        self.assertRegex(str(c.exception), "anchor_node：没有知识点 kx.*没有资源 wz-ds/none.*没有知识点 ky")

    def test_switch(self):
        with mock.patch.dict(os.environ, {"KEMAI_ROUTE": "test@1"}):
            r = content.load()["route"]
        self.assertEqual((r["origin"], r["start_task"], len(r["stages"])), ("test", None, 3))
        self.assertIn("测试数据", r["origin_label"])


class Service(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = Path(t.name)
        self.db = self.t / "g.db"
        p = mock.patch.dict(os.environ, {"KEMAI_GUIDE_DB": str(self.db), "KEMAI_VIDEOS": str(self.t / "v"), "KEMAI_ROUTE": ""})
        p.start()
        self.addCleanup(p.stop)
        with mock.patch.object(server, "full_data", return_value=False):
            self.s, _ = server.serve(0)
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def req(self, path, body=None, **h):
        port = self.s.server_address[1]
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        c.request("GET" if body is None else "POST", "/guide/" + path, None if body is None else json.dumps(body), {"Host": f"127.0.0.1:{port}", **({} if body is None else {"Content-Type": "application/json"}), **{k.replace("_", "-"): v for k, v in h.items()}})
        r = c.getresponse()
        x = r.status, r.read(), dict(r.getheaders())
        c.close()
        return x

    def add(self, s, kind, task="nearly-sorted", **d):
        c, b, _ = self.req("api/event", {"session_id": s, "kind": kind, "task_id": task, "data": d})
        return c, json.loads(b)

    def test_reading_writes_nothing(self):
        for u in ("", "api/guide", "api/env", "api/sessions", "api/map"):
            self.assertEqual(self.req(u)[0], 200)
        self.assertFalse(self.db.exists())

    def test_two_sessions(self):
        """SYS-03：第二场从空开始，第一场仍在。"""
        a = json.loads(self.req("api/session", {})[1])
        self.assertEqual((a["no"], a["route"], a["tag_baseline"], a["events"]), (1, "demo@1", "m2-1", []))
        i = a["session_id"]
        self.add(i, "start")
        self.assertEqual(self.add(i, "reason", text="先写")[0], 400)
        self.assertFalse(self.add(i, "answer", choice="B", ok=True)[1]["events"][-1]["data"]["ok"])
        self.assertTrue(self.add(i, "answer", choice="A")[1]["events"][-1]["data"]["ok"])
        self.assertEqual(self.add(i, "reason", text="  ")[0], 400)
        self.assertEqual(self.add(i, "reason", text=" 理由 ")[1]["events"][-1]["data"], {"text": "理由"})
        b = json.loads(self.req("api/session", {})[1])
        self.assertEqual((b["no"], b["events"]), (2, []))
        L = json.loads(self.req("api/sessions")[1])
        self.assertEqual([(s["no"], len(s["events"])) for s in L], [(2, 0), (1, 4)])

    def test_rejects(self):
        i = json.loads(self.req("api/session", {})[1])["session_id"]
        self.assertEqual(self.add(i, "start", "stability")[1]["error"], "这个任务暂未开放")
        for k, t, d in (("start", "nope", {}), ("erase", "nearly-sorted", {}), ("answer", "nearly-sorted", {"choice": "Z"})):
            self.assertEqual(self.add(i, k, t, **d)[0], 400)
        self.assertEqual(self.add("none", "start")[0], 400)
        self.assertEqual(self.req("api/event", [1])[0], 400)
        self.assertEqual(self.req("api/session", {}, Content_Type="text/plain")[0], 400)
        self.assertEqual(self.req("api/session", {}, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.req("api/session", {}, Host="evil.example")[0], 403)

    def test_video_ranges(self):
        """LEARN-09"""
        u, d = "media/wz-ds/ep160", self.t / "v"
        self.assertEqual(self.req(u)[0], 404)
        d.mkdir()
        x = bytes(range(256)) * 8
        (d / "160.直接插入排序.mp4").write_bytes(x)
        (d / "1600.mp4").write_bytes(b"no")
        self.assertEqual(json.loads(self.req("api/env")[1])["videos"], ["wz-ds/ep160"])
        c, b, h = self.req(u)
        self.assertEqual((c, b, h["Accept-Ranges"]), (200, x, "bytes"))
        for r, a, z in (("bytes=100-199", 100, 199), ("bytes=2000-", 2000, 2047), ("bytes=-48", 2000, 2047), ("bytes=0-99999", 0, 2047)):
            c, b, h = self.req(u, Range=r)
            self.assertEqual((c, b, h["Content-Range"]), (206, x[a:z + 1], f"bytes {a}-{z}/2048"))
        for r in ("bytes=5000-", "bytes=9-2", "bytes=-", "x"):
            self.assertEqual(self.req(u, Range=r)[0], 416)
        self.assertEqual(self.req("media/../../run.py")[0], 404)
        (d / "P160 另一份.mp4").write_bytes(b"x")
        self.assertIsNone(media.find(content.read(content.DIR / "resources.json")["resources"][0]))

    def test_personal_records_are_separate(self):
        self.assertNotIn("learn.db", log.path())


if __name__ == "__main__":
    unittest.main()
