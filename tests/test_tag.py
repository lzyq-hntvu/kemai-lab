"""资源标注。各条对应 SPEC V0.9.2 第 6.9 节；全部使用手写样例，不调用模型。"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from guide import content, log
from guide.plan import model
from guide.plan.ledger import Stop
from guide.tag import ask, check, gemini, library, report, review, run, sim, web
from guide.tag.store import DB, Err
from kgbuild.llm import Invalid

EP, OTHER, LATE = "wz-ds/ep160", "wz-ds/ep138", "wz-ds/ep166"
INS, STABLE = "k5eb5a4816d", "k900f4542e3"
TEN = [EP, OTHER, "wz-ds/ep140", "wz-ds/ep153", "ysm/10.1", "ysm/10.2.1", "ysm/10.2.3", "ysm/10.3", "408/2020-Q011", "wz-ds/ep108"]
PIL = ["wz-ds/ep140", "ysm/10.2.1", "408/2020-Q011", "wz-ds/ep108"]


class Net(sim.Backend):
    """指定的资源一直连不上。"""
    def __init__(self, dead):
        super().__init__()
        self.dead = dead

    def call(self, r, *a, **k):
        if r["resource_id"] in self.dead:
            self.log.append((r["resource_id"], a[0], a[1]))
            raise model.Network("断线")
        return super().call(r, *a, **k)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        p = mock.patch.dict(os.environ, {"KEMAI_GUIDE_DB": f"{self.d}/g.db", "KEMAI_RAW": f"{self.d}/data", "KEMAI_TAG_LOCK": "1", "KEMAI_PLAN_DIR": f"{self.d}/plan"})
        p.start()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(p.stop)

    def go(self, L, pilot=None, be=None, all_=True, world="sim"):
        i = run.create(world, L, pilot or L[:3])
        be = be or sim.Backend()
        run.Runner(i, be).run()
        if all_ and len(L) > 5:
            self.clear(i)
            run.approve(i, True)
            run.Runner(i, be).run()
        return i, be

    def clear(self, i):
        """逐条采纳试点。"""
        for x in self.head(i)["items"]:
            if x["phase"] == "pilot" and x["audit"] == "待核":
                review.accept("sim", x["resource_id"])

    def head(self, i):
        with DB() as db:
            return report.head(db, i)

    def session(self):
        s = log.new(content.route_key(), "m2-1")["session_id"]
        review.snapshot(s)
        return s

    def res(self, rid, w="sim"):
        return next(x for x in report.resources(w) if x["resource_id"] == rid)

    def tag(self, rid, field, value, block=None, w="sim"):
        return next(t for t in web.desk(w, rid)["body"]["tags"] if (t["field"], t["value"]) == (field, value) and (block is None or t["block"] == block))


class Checks(Base):
    def ev(self, rid=EP):
        r = library.get(rid)
        ev = library.evidence(rid, "sim")
        with DB() as db:
            v = ask.vocab(db, "sim")
        B = check.chunk(sim.answer(r, "chunk", ev, v), ev)
        return r, ev, v, B, json.loads(sim.answer(r, "match", ev, v))

    def bad(self, x, ev, B, v, say):
        with self.assertRaises(Invalid) as e:
            check.match(json.dumps(x, ensure_ascii=False), ev, B, v)
        self.assertIn(say, str(e.exception))

    def test_tag05_quotes(self):
        r, ev, v, B, x = self.ev()
        check.match(json.dumps(x), ev, B, v)
        y = json.loads(json.dumps(x))
        y["blocks"][1]["nodes"][0]["quote"] = y["blocks"][1]["nodes"][0]["quote"].replace("左手", "右手")       # 改错一字
        self.bad(y, ev, B, v, "不在")
        y = json.loads(json.dumps(x))
        y["blocks"][1]["nodes"][0]["quote"] = "再从后往前边比边移"                                              # 同一讲另一处的原句
        self.bad(y, ev, B, v, "不在")
        y["blocks"][1]["nodes"][0]["segs"] = x["blocks"][4]["nodes"][0]["segs"]                               # 连编号一起改到块外
        self.bad(y, ev, B, v, "不在这一块内")
        y = json.loads(json.dumps(x))
        y["blocks"][1]["nodes"][0]["quote"] = "把 新摸的牌，插到左手合适的位置。"                                  # 空格与标点不计
        check.match(json.dumps(y), ev, B, v)

    def test_match_rules(self):
        r, ev, v, B, x = self.ev()
        for f, say in ((lambda b: b["nodes"].clear(), "没有在 none 中写明原因"), (lambda b: b["nodes"][0].update(id="k000"), "目录中没有"), (lambda b: b["nodes"].append(b["nodes"][0]), "重复"),
                       (lambda b: b["topics"].append({**b["nodes"][0], "value": "趣味"}), "不在词表"), (lambda b: b["nodes"][0].update(role="涉及"), "role")):
            y = json.loads(json.dumps(x))
            f(y["blocks"][1])
            self.bad(y, ev, B, v, say)
        y = json.loads(json.dumps(x))
        y["way"] = [{**y["fit"][0], "value": "动画演示"}]
        self.bad(y, ev, B, v, "只看文字判断不了")
        y = json.loads(json.dumps(x))
        y["blocks"].pop()
        self.bad(y, ev, B, v, "缺少 b6")

    def test_tag13_blocks_cover_everything(self):
        r, ev, v, B, _ = self.ev(OTHER)
        ids = [s["id"] for s in ev["segs"]]
        self.assertEqual((B[0]["from"], B[-1]["to"]), (ids[0], ids[-1]))
        x = json.loads(sim.answer(r, "chunk", ev, v))
        for f in (lambda b: b.pop(), lambda b: b.pop(1), lambda b: b[1].update({"from": b[0]["to"]}), lambda b: b[0].update(to="ep138-s9999")):
            y = json.loads(json.dumps(x))
            f(y["blocks"])
            with self.assertRaises(Invalid):
                check.chunk(json.dumps(y), ev)
        i, _ = self.go([OTHER])
        body = web.desk("sim", OTHER)["body"]
        for b in body["blocks"]:
            self.assertTrue(b["none"] or any(t["block"] == b["id"] and t["field"] == "nodes" for t in body["tags"]))

    def test_prompt_is_complete_and_clean(self):
        r, ev, v, B, _ = self.ev()
        p = ask.match(r, ev, B, v)
        self.assertEqual(len(ask.nodes()), 711)
        self.assertTrue(all(i in p for i in ask.nodes()))
        self.assertTrue(all(s["text"] in p for s in ev["segs"]))
        self.assertNotIn("{{", p + ask.chunk(r, ev) + ask.title(r))


class Flow(Base):
    def test_tag01_only_published_reaches_student(self):
        s = self.session()
        self.go([EP])
        see = lambda: content.load(session=s)["tags"][EP]
        self.assertEqual((see()["version"], see()["editor"]), (1, "人工初始设定"))
        with self.assertRaises(Err):
            review.publish("sim", EP, "session")            # 未采纳不能发布
        review.accept("sim", EP)
        self.assertEqual(see()["version"], 1)
        review.publish("sim", EP, "session")
        self.assertEqual(see()["version"], 2)
        self.assertIn("比较次数", see()["topics"])
        t = self.tag(EP, "topics", "比较次数")
        review.edit("sim", EP, {"op": "remove", "key": t["key"]}, "没有展开讲")
        self.assertIn("比较次数", see()["topics"])                # 改草稿不影响学生端
        review.accept("sim", EP)
        review.publish("sim", EP, "session")
        self.assertEqual(see()["version"], 3)
        self.assertNotIn("比较次数", see()["topics"])
        self.assertTrue(see()["simulated"])

    def test_tag02_filters(self):
        s = self.session()
        self.assertEqual(self.res(OTHER)["filters"], ["未标"])
        self.go([EP, LATE, "misc/platform-help"])
        self.assertEqual(self.res(EP)["filters"], ["待核"])
        self.assertIn("缺项", self.res("misc/platform-help")["filters"])
        review.exempt("sim", "misc/platform-help", True, "平台说明，不是教学内容")
        self.assertEqual(self.res("misc/platform-help")["filters"], ["无需标注"])
        review.accept("sim", EP)
        review.publish("sim", EP, "session")
        self.assertEqual(self.res(EP)["filters"], ["已确认"])
        self.assertNotIn("内容已更新", self.res(LATE)["filters"])
        self.assertIsNone(self.res(LATE)["version"])             # 从未发布过
        web.handle("POST", "late", "", b'{"w":"sim"}')
        self.assertEqual(self.res(LATE)["filters"], ["待核", "内容已更新"])
        self.assertEqual(self.res(LATE)["level"], "高")
        self.go([LATE])
        self.assertNotIn("内容已更新", self.res(LATE)["filters"])
        i, be = self.go(["misc/platform-help"])                   # 无需标注的不再调用
        self.assertEqual((be.log, self.head(i)["result"]["跳过"]), ([], 1))

    def test_tag03_retry_only_failures(self):
        two = ["ysm/10.1", "ysm/10.3"]
        i, be = self.go(TEN, PIL, sim.Backend({x: 2 for x in two}))
        self.assertEqual({k: v for k, v in self.head(i)["result"].items()}, {"成功": 8, "失败": 2, "跳过": 0, "未处理": 0})
        self.assertTrue(all("仍不合格" in x["why"] for x in self.head(i)["items"] if x["status"] == "失败"))
        with DB() as db:
            old = {x["id"]: x["sha"] for x in db.all("SELECT id,sha FROM tag_candidate")}
        be = sim.Backend()
        self.assertEqual(run.Runner(i, be).run(retry=True), 2)
        self.assertEqual({x[0] for x in be.log}, set(two))
        self.assertEqual(self.head(i)["result"]["成功"], 10)
        with DB() as db:
            now = {x["id"]: x["sha"] for x in db.all("SELECT id,sha FROM tag_candidate")}
        self.assertEqual({k: now[k] for k in old}, old)

    def test_structure_retry_once(self):
        i, be = self.go([EP], be=sim.Backend({EP: 1}))
        self.assertEqual(self.head(i)["result"]["成功"], 1)
        self.assertEqual([x[1:] for x in be.log], [("chunk", 1), ("chunk", 2), ("match", 1)])

    def test_network_errors(self):
        be = Net([OTHER])
        i, _ = self.go([OTHER, EP], be=be)
        self.assertEqual(len([x for x in be.log if x[0] == OTHER]), 3)       # 首次加两次重发
        self.assertEqual((self.head(i)["result"]["失败"], self.head(i)["result"]["成功"]), (1, 1))
        i = run.create("sim", ["ysm/10.1", "ysm/10.3", "ysm/10.7"], None)
        with self.assertRaises(Stop):
            run.Runner(i, Net(["ysm/10.1", "ysm/10.3"])).run()
        self.assertEqual(self.head(i)["result"]["未处理"], 1)

    def test_tag04_rerun_keeps_teacher_work(self):
        s = self.session()
        self.go([EP])
        review.accept("sim", EP)
        review.publish("sim", EP, "session")
        review.edit("sim", EP, {"op": "remove", "key": self.tag(EP, "nodes", STABLE)["key"]}, "只提了一句")
        d0, live = web.desk("sim", EP)["body"], content.load(session=s)["tags"][EP]
        report.set_vocab("sim", {"op": "add", "field": "topics", "value": "边界处理", "means": "讲怎样避免越界"})
        self.go([EP])
        x = web.desk("sim", EP)
        self.assertEqual((x["body"], x["newer"]), (d0, True))
        self.assertEqual(content.load(session=s)["tags"][EP], live)
        review.renew("sim", EP)
        self.assertTrue(self.tag(EP, "topics", "边界处理"))
        self.assertTrue(any(h["kind"] == "renew" and h["body"]["from"] == d0 for h in web.desk("sim", EP)["history"]))

    def test_tag05_teacher_can_reject_and_must_cite(self):
        self.go([EP])
        with self.assertRaises(Err):
            review.reject("sim", EP, " ")
        review.reject("sim", EP, "这句话不支持这个标签")
        x = web.desk("sim", EP)
        self.assertEqual((x["status"], x["reject_why"], x["body"]), ("已拒绝", "这句话不支持这个标签", None))
        self.go([OTHER])
        add = lambda **k: review.edit("sim", OTHER, {"op": "add", "block": None, "field": "topics", "value": "适用条件", **k}, "补充")
        for k in ({}, {"segs": ["ep138-s9999"]}, {"segs": ["ep138-s0001"], "quote": "原文里没有的话"}, {"watched": 99999}, {"watched": True}):
            with self.assertRaises(Err, msg=k):
                add(**k)
        add(segs=["ep138-s0002"])
        self.assertEqual(self.tag(OTHER, "topics", "适用条件")["by"], "教师")
        review.edit("sim", OTHER, {"op": "add", "block": None, "field": "way", "value": "板书推导", "watched": 300}, "看过视频")
        with self.assertRaises(Err):
            review.edit("sim", OTHER, {"op": "add", "block": None, "field": "way", "value": "动画演示", "segs": ["ep138-s0002"]}, "补充")

    def test_tag06_title_only(self):
        self.go([LATE])
        x = web.desk("sim", LATE)["body"]
        self.assertEqual({t["field"] for t in x["tags"]}, {"nodes"})
        self.assertFalse(any(k in t for t in x["tags"] for k in ("s", "e", "page")))
        self.assertEqual((x["level"], x["basis"], x["blocks"]), ("低", "标题", []))
        ev = library.title(library.get(LATE))
        with self.assertRaises(Invalid):
            check.title('{"nodes":[{"id":"k3d795ec20f","quote":"简单选择排序"}],"topics":["逐趟过程"],"none":null}', ev)
        with self.assertRaises(Err):                             # 教师也不能只凭标题写讲解主题
            review.edit("sim", LATE, {"op": "add", "block": None, "field": "topics", "value": "比较次数", "segs": ["ep166-title"]}, "补充")

    def test_tag07_no_match(self):
        self.go(["misc/platform-help"])
        x = web.desk("sim", "misc/platform-help")["body"]
        self.assertEqual(x["tags"], [])
        self.assertTrue(all("无关" in b["none"] for b in x["blocks"]))
        self.assertEqual(check.title('{"nodes":[],"none":"讲的是平台使用"}', library.evidence("misc/platform-help")), ([], "讲的是平台使用"))

    def test_tag08_clips(self):
        s = self.session()
        self.go([EP])
        ev, x = library.evidence(EP, "sim"), web.desk("sim", EP)["body"]
        T = {g["id"]: g for g in ev["segs"]}
        for b in x["blocks"]:
            self.assertEqual((b["s"], b["e"]), (T[b["from"]]["s"], T[b["to"]]["e"]))
        self.assertFalse(x["blocks"][0]["clip"])                 # 开场没有知识点，不作片段
        review.edit("sim", EP, {"op": "clip", "block": "b4", "value": False})
        review.accept("sim", EP)
        review.publish("sim", EP, "session")
        g = content.load(session=s)
        C = [r for r in g["resources"] if r.get("parent_id") == EP]
        self.assertEqual([c["resource_id"][-2:] for c in C], ["b2", "b3", "b5"])
        self.assertTrue(all(c["kind"] == "视频片段" and c["resource_id"] in g["tags"] and c["bvid"] == library.get(EP)["bvid"] for c in C))
        self.assertEqual(C[0]["segment"], [x["blocks"][1]["s"], x["blocks"][1]["e"]])
        self.assertNotEqual(g["tags"][C[0]["resource_id"]]["topics"], g["tags"][EP]["topics"])

    def test_bounds(self):
        self.go([EP])
        ev, x = library.evidence(EP, "sim"), web.desk("sim", EP)["body"]
        with self.assertRaises(Err):                             # 会让标签的出处落到块外
            review.edit("sim", EP, {"op": "bounds", "block": "b3", "from": "ep160-s0004"})
        self.assertEqual(web.desk("sim", EP)["body"], x)
        d = review.edit("sim", EP, {"op": "bounds", "block": "b2", "from": "ep160-s0003"})
        self.assertEqual((d["blocks"][0]["to"], d["blocks"][1]["s"]), ("ep160-s0002", ev["segs"][2]["s"]))

    def test_tag09_five_actions(self):
        s = self.session()
        self.go([EP, OTHER, "408/2020-Q011", "wz-ds/ep108"])
        R = {x["resource_id"]: x["ok"] for x in review.bulk("sim", [EP, OTHER, "408/2020-Q011", "wz-ds/ep108"])}
        self.assertEqual(R, {EP: True, OTHER: True, "408/2020-Q011": False, "wz-ds/ep108": False})
        a = review.publish("sim", EP, "session")
        review.edit("sim", EP, {"op": "replace", "key": self.tag(EP, "nodes", STABLE)["key"], "role": "主要讲"}, "讲得比较完整")
        review.accept("sim", EP)
        b = review.publish("sim", EP, "session")
        self.assertNotEqual(a, b)
        review.restore("sim", EP, a, "session")
        self.assertEqual(content.load(session=s)["tags"][EP]["version"], 2)
        review.restore("sim", EP, "real|wz-ds/ep160|1", "session")
        self.assertEqual(content.load(session=s)["tags"][EP]["editor"], "人工初始设定")
        review.reject("sim", OTHER, "先不用")
        H = web.desk("sim", EP)["history"]
        self.assertEqual([h["kind"] for h in H], ["restore", "restore", "publish", "accept", "edit", "publish", "accept"])
        e = next(h for h in H if h["kind"] == "edit")
        self.assertEqual((e["body"]["old"]["role"], e["body"]["new"]["role"], e["why"]), ("提到", "主要讲", "讲得比较完整"))
        self.assertEqual([v["version"] for v in web.desk("sim", EP)["versions"]], [3, 2, 1])
        with self.assertRaises(Err):
            review.edit("sim", EP, {"op": "remove", "key": "t1"}, "")          # 修改须写原因

    def test_bulk_skips_changed_or_edited(self):
        self.go([EP, OTHER])
        review.edit("sim", EP, {"op": "title", "block": "b2", "value": "扑克牌的比方"})
        self.assertFalse(review.bulk("sim", [EP])[0]["ok"])
        with mock.patch.object(sim, "evidence", lambda r, extra=(): None):       # 原文变了
            self.assertFalse(review.bulk("sim", [OTHER])[0]["ok"])

    def test_tag10_withdraw(self):
        s = self.session()
        review.restore("sim", EP, None, "session")
        self.assertNotIn(EP, content.load(session=s)["tags"])
        self.assertIn(EP, content.load()["tags"])

    def test_exam_not_shown_to_students(self):
        s = self.session()
        self.go(["408/2020-Q011"])
        self.assertTrue(any(t.get("doubt") for t in web.desk("sim", "408/2020-Q011")["body"]["tags"]))
        review.accept("sim", "408/2020-Q011")
        review.publish("sim", "408/2020-Q011", "session")
        self.assertNotIn("408/2020-Q011", content.load(session=s)["tags"])

    def test_tag11_resume(self):
        i = run.create("sim", TEN[:5], None)
        be = sim.Backend()
        R = run.Runner(i, be)
        make = R.make
        n = [0]

        def cut(r, ev):
            n[0] += 1
            if n[0] == 3:
                be2 = R.ask(r, ev, "chunk", ask.chunk(r, ev), lambda t: check.chunk(t, ev))      # 第三条做完第一步后断开
                raise KeyboardInterrupt
            return make(r, ev)
        with mock.patch.object(R, "make", cut), self.assertRaises(KeyboardInterrupt):
            R.run()
        self.assertEqual(self.head(i)["result"]["成功"], 2)
        be = sim.Backend()
        run.Runner(i, be).run()
        self.assertNotIn(TEN[0], {x[0] for x in be.log})
        self.assertEqual([x[1] for x in be.log if x[0] == TEN[2]], ["match"])       # 已完成的步骤也不重做
        self.assertEqual(self.head(i)["result"]["成功"], 5)

    def test_same_conditions_reuse(self):
        self.go([EP])
        i, be = self.go([EP])
        self.assertEqual(be.log, [])
        self.assertIn("沿用", self.head(i)["items"][0]["why"])

    def test_tag12_vocab(self):
        i, be = self.go([EP, OTHER])
        n = len(be.log)
        S = report.suggestions("sim")
        self.assertEqual(([x["value"] for x in S], len(S[0]["from"])), (["边界处理"], 2))
        report.set_vocab("sim", {"op": "add", "field": "topics", "value": "边界处理", "means": "讲怎样避免越界"})
        self.assertEqual((len(be.log), report.suggestions("sim")), (n, []))
        with DB() as db:
            self.assertEqual((ask.vocab(db, "sim")["version"], ask.vocab(db, "real")["version"]), (2, 1))
        j, _ = self.go([EP, OTHER])
        C = {x["resource_id"]: x for x in report.compare(j)}
        self.assertEqual(([x["value"] for x in C[EP]["added"]], C[EP]["removed"]), (["边界处理"], []))
        self.assertGreater(len(C[EP]["same"]), 5)
        self.assertFalse(any(x["before"] for x in report.compare(i)))
        for x in ({"op": "add", "value": "边界处理", "means": "x"}, {"op": "add", "value": "新词", "means": ""}, {"op": "remove", "value": "没有"}):
            with self.assertRaises(Err):
                report.set_vocab("sim", {"field": "topics", **x})

    def test_tag14_pilot_first(self):
        i, be = self.go(TEN, PIL, all_=False)
        self.assertEqual({x[0] for x in be.log}, set(PIL))
        self.assertEqual(run.Runner(i, be).run(), 0)
        with self.assertRaises(Err):
            run.approve(i, True)                                 # 试点还没有逐条处理
        self.clear(i)
        with self.assertRaises(Err):
            run.approve(i, False)
        run.approve(i, False, "主题太宽")
        self.assertEqual(run.Runner(i, be).run(), 0)
        run.approve(i, True)
        self.assertEqual(run.Runner(i, be).run(), 6)
        for p in (PIL[:2], PIL + [EP, OTHER], ["ysm/10.7", *PIL[:2]]):
            with self.assertRaises(Err):
                run.create("sim", TEN, p)

    def test_tag15_account(self):
        i, _ = self.go(TEN, PIL, sim.Backend({"ysm/10.1": 2}))
        review.edit("sim", EP, {"op": "remove", "key": self.tag(EP, "nodes", STABLE)["key"]}, "只提了一句")
        review.accept("sim", EP)
        review.reject("sim", OTHER, "不合适")
        a = report.account(i)
        self.assertEqual((sum(a["result"].values()), sum(a["audit"].values()), a["sums_ok"]), (10, 9, True))
        self.assertEqual(a["audit"], {"待核": 3, "已采纳": 4, "修改后采纳": 1, "已拒绝": 1})
        self.assertEqual((sum(a["levels"].values()), sum(a["spread"].values()), a["readback"]["ok"]), (9, 9, True))
        t = report.table(i)
        self.assertIn("失败", t)
        self.assertNotIn("准确率", t)
        with DB() as db:
            db.run("UPDATE tag_candidate SET body=replace(body,'主要讲','提到') WHERE resource=?", EP)
        a = report.account(i)
        self.assertFalse(a["readback"]["ok"])
        self.assertIn("直接插入排序", a["readback"]["problems"][0])

    def test_changed_version_not_shown(self):
        s = self.session()
        self.go([EP])
        review.accept("sim", EP)
        review.publish("sim", EP, "session")
        with DB() as db:
            db.run("UPDATE tag_version SET body=replace(body,'逐趟过程','稳定性')")
        g = content.load(session=s)
        self.assertNotIn(EP, g["tags"])
        self.assertTrue(any("与发布时不同" in n for n in g["notes"]))


class Session(Base):
    def test_sys03_two_rounds(self):
        formal = content.load()["tags"]
        a = self.session()
        self.go([EP])
        review.accept("sim", EP)
        review.publish("sim", EP, "session")
        first = content.load(session=a)["tags"]
        b = self.session()
        self.assertEqual(content.load(session=b)["tags"], formal)                 # 回到演示起点
        review.publish("sim", EP, "session")
        self.assertEqual(content.load(session=a)["tags"], first)                  # 上一场仍可查看
        self.assertEqual(content.load()["tags"], formal)

    def test_formal_release(self):
        review.edit("real", EP, {"op": "add", "block": None, "field": "nodes", "value": INS, "role": "主要讲", "segs": ["ep160-title"], "quote": "直接插入排序"}, "人工标注")
        review.edit("real", EP, {"op": "add", "block": None, "field": "topics", "value": "比较次数", "watched": 1220}, "看过视频")
        review.accept("real", EP)
        with self.assertRaises(Err):
            review.publish("real", EP, "session")                # 还没有场次
        a = self.session()
        k = review.publish("real", EP, "formal")
        self.assertEqual(content.load(session=a)["tags"][EP]["version"], 1)       # 已开的场次不受影响
        self.assertEqual(content.load(session=self.session())["tags"][EP]["version"], 2)
        self.assertEqual(review.publish("real", EP, "session"), k)                # 同一份稿子不另起版本
        self.go([EP])
        review.accept("sim", EP)
        with self.assertRaises(Err):
            review.publish("sim", EP, "formal")
        f = Path(self.d) / "published.json"
        with mock.patch.object(review, "PUBLISHED", f):
            self.assertEqual(review.export(), 1)
            with mock.patch.dict(os.environ, {"KEMAI_GUIDE_DB": f"{self.d}/new.db"}):          # 另一台没有记录的电脑
                self.assertEqual(content.load()["tags"][EP]["topics"], ["比较次数"])

    def test_old_session_without_snapshot(self):
        s = log.new(content.route_key(), "m2-1")["session_id"]
        self.assertEqual(content.load(session=s)["tags"][EP]["version"], 1)


class Money(Base):
    def auth(self, **k):
        run.home().mkdir(parents=True, exist_ok=True)
        (run.home() / "authorization.json").write_text(json.dumps({"model": "m-1", "effort": "medium", "usd": 5, "calls": 50, "by": "测试", **k}), encoding="utf-8")

    def test_real_calls_are_locked(self):
        i = run.create("real", [EP], None)
        with mock.patch("subprocess.run") as r:
            with self.assertRaises(Stop):
                run.Runner(i)
            self.auth()
            with self.assertRaises(Stop):                        # 有授权，但本机上了锁
                run.Runner(i)
            j = run.create("sim", [EP], None)
            with self.assertRaises(Stop):
                run.Runner(j, model.Claude("m-1", "medium"))
            r.assert_not_called()
        self.assertFalse(web.state("real")["can_run"])

    def test_sys07_limits(self):
        i = run.create("sim", TEN[:4], None)
        with self.assertRaises(Stop):
            run.Runner(i, limits={"usd": 10, "calls": 3}).run()
        h = self.head(i)
        self.assertEqual((h["result"]["成功"], h["result"]["未处理"]), (1, 3))
        class Paid(sim.Backend):
            def call(self, *a, **k):
                t, u = super().call(*a, **k)
                return t, {**u, "usd": .3}
        with self.assertRaises(Stop):
            run.Runner(i, Paid(), limits={"usd": .5, "calls": 99}).run()
        self.assertGreater(self.head(i)["result"]["未处理"], 0)
        run.Runner(i, Paid(), limits={"usd": 10, "calls": 99}).run()
        self.assertEqual(self.head(i)["result"]["成功"], 4)

    def test_retries_count_and_unknown_cost(self):
        class Dear(sim.Backend):
            def call(self, *a, **k):
                t, u = super().call(*a, **k)
                return t, {**u, "usd": None}
        i = run.create("sim", [EP], None)
        run.Runner(i, Dear({EP: 1})).run()
        c = report.account(i)["cost"]
        self.assertEqual(c, {"calls": 3, "usd": 0, "unknown": 3})
        with self.assertRaises(Stop):                            # 金额不明的不当作 0
            run.Runner(run.create("sim", [OTHER], None), Dear(), limits={"usd": 1.6, "calls": 99}).run()
        self.assertFalse((Path(self.d) / "plan").exists())       # 不占用规划的台账

    def gem(self, *R):
        """替身：依次返回写定的内容或错误，不联网。"""
        import io, urllib.error
        out = []
        for x in R:
            if isinstance(x, tuple):
                out.append(urllib.error.HTTPError("u", x[0], "x", {}, io.BytesIO(json.dumps({"error": {"message": x[1]}}).encode())))
            elif isinstance(x, Exception):
                out.append(x)
            else:
                m = mock.MagicMock()
                m.__enter__.return_value.read.return_value = json.dumps(x).encode()
                out.append(m)
        self.auth(provider="gemini", price_in=2, price_out=10)
        os.environ.pop("KEMAI_TAG_LOCK", None)
        os.environ["GEMINI_API_KEY"] = "secret-k"
        self.addCleanup(os.environ.pop, "GEMINI_API_KEY", None)
        return mock.patch("urllib.request.urlopen", side_effect=out)

    @staticmethod
    def said(t='{"nodes":[],"none":"标题没有说到"}', m="m-1", end="stop"):
        return {"choices": [{"message": {"content": t}, "finish_reason": end}], "model": "models/" + m, "usage": {"prompt_tokens": 10000, "completion_tokens": 100, "total_tokens": 11000}}

    def test_gemini_call_and_cost(self):
        with self.gem(self.said(end="content_filter", t=""), self.said()) as u:
            i = run.create("real", ["wz-ds/ep108"], None)
            run.Runner(i).run()
        q = u.call_args[0][0]
        b = json.loads(q.data)
        self.assertEqual((b["model"], b["reasoning_effort"], "tools" in b), ("m-1", "medium", False))
        self.assertEqual(b["messages"][0], {"role": "system", "content": ask.SYSTEM})
        self.assertIn("content_filter", b["messages"][1]["content"])          # 中止后重写一次，并说明原因
        self.assertNotIn("secret-k", q.full_url)
        self.assertEqual(self.head(i)["result"]["成功"], 1)
        self.assertEqual(report.account(i)["cost"], {"calls": 2, "usd": .06, "unknown": 0})      # 思考也按输出计价
        self.assertFalse(any(b"secret-k" in f.read_bytes() for f in Path(self.d).rglob("*") if f.is_file()))

    def test_gemini_refusal_stops_at_once(self):
        for say in ("API key secret-k not valid", "User location is not supported"):
            with self.gem((400, say)) as u, self.assertRaises(Stop) as e:
                run.Runner(run.create("real", ["wz-ds/ep108"], None)).run()
            self.assertEqual(u.call_count, 1)
            self.assertNotIn("secret-k", str(e.exception))
        self.assertEqual(run.ledger("real").state()["highest"], {})          # 预留金额不因零费用而归零

    def test_gemini_retries_and_mismatch(self):
        with self.gem((429, "slow"), TimeoutError("t"), self.said()), mock.patch("time.sleep"):
            i = run.create("real", ["wz-ds/ep108"], None)
            run.Runner(i).run()
        self.assertEqual((self.head(i)["result"]["成功"], report.account(i)["cost"]["unknown"]), (1, 1))     # 超时可能已计费
        with self.gem(self.said(m="m-2")), self.assertRaises(Stop):
            run.Runner(run.create("real", ["wz-ds/ep053"], None)).run()

    def test_gemini_needs_prices(self):
        self.auth(provider="gemini")
        self.assertTrue(any("单价" in x for x in run.authorization()[1]))

    def test_model_mismatch_stops(self):
        self.auth()
        i = run.create("real", ["wz-ds/ep108"], None)
        out = {"type": "result", "result": '{"nodes":[],"none":"x"}', "usage": {"input_tokens": 1}, "total_cost_usd": .01, "modelUsage": {"m-2": {}}}
        os.environ.pop("KEMAI_TAG_LOCK")
        with mock.patch("subprocess.run", return_value=mock.Mock(stdout=json.dumps(out), stderr="")) as r, self.assertRaises(Stop):
            run.Runner(i).run()
        self.assertIn(ask.SYSTEM, r.call_args[0][0])
        self.assertEqual(self.head(i)["result"]["未处理"], 1)


class Files(Base):
    def test_import(self):
        p = Path(self.d) / "a.srt"
        p.write_text("1\n00:00:00,000 --> 00:00:04,500\n折半查找每次先看中间\n\n2\n00:00:04,500 --> 00:00:09,000\n表要先排好序\n", encoding="utf-8")
        self.assertEqual(library.evidence("wz-ds/ep140")["kind"], "标题")
        a = library.bring("wz-ds/ep140", p, "某工具 1.0")
        self.assertEqual([(s["id"], s["s"], s["e"]) for s in a["segs"]], [("ep140-s0001", 0, 4.5), ("ep140-s0002", 4.5, 9)])
        self.assertEqual(library.evidence("wz-ds/ep140")["sha"], a["sha"])
        self.assertNotIn("wz-ds/ep140", [x["resource_id"] for x in library.missing()])
        j = Path(self.d) / "b.json"
        j.write_text(json.dumps({"engine": "e", "segments": [{"start": 0, "end": 3, "text": "新的转写"}]}), encoding="utf-8")
        b = library.bring("wz-ds/ep140", j)
        self.assertEqual((library.evidence("wz-ds/ep140")["sha"], len(list(library.transcripts().glob("ep140-*")))), (b["sha"], 2))      # 旧的保留
        for t in ('{"text":"只有整篇文字"}', '{"segments":[{"start":0,"end":99999,"text":"x"}]}', "不是文件"):
            j.write_text(t, encoding="utf-8")
            with self.assertRaises(Err):
                library.bring("wz-ds/ep140", j)
        f = library.transcripts() / f"ep140-{b['sha'][:10]}.json"
        f.write_text(f.read_text(encoding="utf-8").replace("新的", "旧的"), encoding="utf-8")
        with self.assertRaises(Err):
            library.evidence("wz-ds/ep140")

    def test_library(self):
        first, L = library.library()
        self.assertEqual((len(L), sum(r["medium"] != "other" for r in L.values()), len(first)), (21, 20, 4))
        s = Path(library.BASE / "library.json").read_text(encoding="utf-8")
        self.assertNotIn("stem", s)
        for rid, r in L.items():
            self.assertTrue(library.evidence(rid, "sim")["segs"], rid)

    def test_skill_example(self):
        x = json.loads((Path(ask.__file__).parent / "skill/example-1.json").read_text(encoding="utf-8"))
        ev = {"unit": "秒", "segs": x["text"]}
        B = check.chunk(json.dumps(x["chunk"]), ev)
        v = json.loads((Path(ask.__file__).parent / "skill/vocab-1.json").read_text(encoding="utf-8"))
        out, tags, _ = check.match(json.dumps(x["match"]), ev, B, v)
        self.assertEqual((len(out), out[2]["none"] is not None, len(tags)), (3, True, 6))

    def test_every_sample_passes_the_same_checks(self):
        i, _ = self.go(list(library.library()[1]), library.library()[0])
        self.assertEqual(self.head(i)["result"]["成功"], 21)


class Web(Base):
    def test_api(self):
        P = lambda p, **b: web.handle("POST", p, "", json.dumps({"w": "sim", **b}).encode())
        self.assertEqual(web.handle("GET", "state", "w=x")[0], 409)
        c, x = web.handle("GET", "state", "w=real")
        self.assertEqual((c, x["can_run"], len(x["missing"])), (200, False, 17))         # 测试目录里没有任何私有材料
        self.assertEqual(P("batch", resources=[EP], start=False)[0], 200)
        i = web.handle("GET", "state", "w=sim")[1]["batches"][0]["id"]
        run.Runner(i).run()
        self.assertEqual(web.handle("GET", "desk", f"w=sim&r={EP}")[0], 200)
        self.assertEqual(P("accept", r=EP)[0], 200)
        self.assertEqual(P("publish", r=EP, scope="session")[0], 409)
        self.assertEqual(P("nope")[0], 404)
        self.assertEqual(P("edit", r=EP, op="x")[0], 400)
        self.assertEqual(web.handle("POST", "batch", "", json.dumps({"w": "real", "resources": [EP], "start": True}).encode())[0], 409)


if __name__ == "__main__":
    unittest.main()
