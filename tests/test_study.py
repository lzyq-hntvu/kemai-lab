"""学习台测试：python -m unittest tests.test_study"""
import itertools
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

from pathlib import Path as _P

if not (_P(__file__).resolve().parents[1] / "data/raw/knowledge_graph_GRAPH.json").exists():
    raise unittest.SkipTest("缺少私有数据资产，见 data/README.md")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KEMAI_VAR", tempfile.mkdtemp())
from kemai import server as V1  # noqa: E402
from study import api as A, btree as B, find as F, log  # noqa: E402

Q = A.QID


def setUpModule():
    V1.boot()


def brute(n, m):
    """与引擎无关的另一种算法：生成所有整数形态后逐条按定义筛选。"""
    lo = -(-m // 2) - 1

    def gen(n, d):
        yield (n, ())
        if d:
            for k in range(1, n):
                for cut in itertools.combinations(range(1, n - k), k):
                    ps = [b - a for a, b in zip((0,) + cut, cut + (n - k,))]
                    for c in itertools.product(*[list(gen(x, d - 1)) for x in ps]):
                        yield (k, c)

    def ok(s, root):
        return (1 if root else lo) <= s[0] <= m - 1 and all(ok(c, False) for c in s[1])

    def deps(s):
        return {1} if not s[1] else {1 + d for c in s[1] for d in deps(c)}
    return {s for s in gen(n, 3) if ok(s, True) and len(deps(s)) == 1}


class Engine(unittest.TestCase):
    def test_q8(self):
        self.assertEqual(len(B.shapes(7, 4)), 9)
        self.assertEqual(set(B.shapes(7, 4)), brute(7, 4))

    def test_against_brute(self):
        for n, m in [(5, 3), (6, 3), (7, 3), (6, 4), (8, 4), (7, 5), (8, 5), (8, 6)]:
            self.assertEqual(set(B.shapes(n, m)), brute(n, m), (n, m))

    def test_tweaks_and_diagnosis(self):
        T = {t["id"]: t["n"] for t in B.tweaks(7, 4)}
        self.assertEqual((T["one_h"], T["root_lo"], T["insert"], T["flat"], T["keys_m"]), (8, 7, 4, 5, 11))
        self.assertEqual([w["kc"] for w in B.diagnose(7, 4, 8)["why"]], ["height"])
        self.assertTrue(B.diagnose(7, 4, 9)["ok"])
        self.assertEqual(B.diagnose(7, 4, 10)["why"], [])

    def test_insertion_matches_permutations(self):
        for left in (True, False):
            S = set()
            for p in itertools.permutations(range(1, 7)):
                t = None
                for k in p:
                    t = B.insert(t, k, 4, left)
                S.add(B.shape_of(t))
            self.assertEqual(S, set(B.by_insertion(6, 4, left)))

    def test_reachability_claims(self):
        self.assertEqual(len(B.by_insertion(7, 4)), 4)
        S = set(B.by_insertion(7, 4)).union(*(B.by_deletion(7, 4, x) for x in (1, 2, 3)))
        self.assertEqual(S, set(B.shapes(7, 4)))
        three = [n for n in range(7, 11) if any(B.height(s) == 3 for l in (True, False) for s in B.by_insertion(n, 4, l))]
        self.assertEqual(three, [10])

    def test_real_exam(self):
        self.assertEqual(max(map(B.nodes, B.shapes(15, 4))), 15)
        self.assertEqual((B.min_keys(2, 5), B.min_keys(5, 3)), (5, 31))
        self.assertEqual(max(B.nodes(s) for n in range(7, 25) for s in B.shapes(n, 3) if B.height(s) == 3 and sum(c[0] for c in s[1]) == 4), 11)

    def test_check_and_variants(self):
        self.assertEqual({b["kc"] for b in B.check((1, ((4, ()), (2, ()))), 7, 4)}, {"order"})
        self.assertIn("level", {b["kc"] for b in B.check((1, ((1, ((1, ()), (1, ()))), (3, ()))), 7, 4)})
        for kind in ("count", "height", "min", "legal", "reach"):
            for s in range(25):
                v = B.variant(kind, s)
                self.assertTrue(v["why"] and v["stem"])
                if kind == "legal":
                    self.assertIn(v["answer"], dict(v["options"]))
                    self.assertLessEqual(len(B.check(v["tree"], B.keys(v["tree"]), v["m"])), 1)


class Data(unittest.TestCase):
    def test_quotes_exist(self):
        for c in A.Q8["clips"]:
            e = F.ep_at(c["bv"], c["p"])
            self.assertLessEqual(c["b"], e["dur"] + 2)
            self.assertIn(c["quote"], "".join(r["text"] for r in F.q("SELECT text FROM tr WHERE ep=? AND e>? AND s<? ORDER BY s", e["id"], c["a"], c["b"])))
        P = F.paras()
        for k in A.Q8["kcs"]:
            for b in k["book"]:
                self.assertEqual(P[b["para"]]["text"], b["text"])

    def test_v1_untouched(self):
        import hashlib
        for f, x in json.loads((ROOT / "data/study/v1_manifest.json").read_text()).items():
            self.assertEqual(hashlib.sha256((ROOT / f).read_bytes()).hexdigest(), x, f)

    def test_no_sender_identity(self):
        cols = {r["name"] for r in F.q("PRAGMA table_info(dm)")}
        self.assertEqual(cols, {"ep", "s", "text"})

    def test_search(self):
        r = V1.API["s_find"](q="一个结点只有一个关键字还算4阶B树吗")
        self.assertIn("一个节点只含有一个关键字，那它还是4阶B数嘛？", [a["text"] for a in r["asks"]])
        self.assertTrue(r["rows"] and r["book"])
        self.assertIn("B-树", V1.API["s_find"](q="B树")["kg"])
        self.assertEqual(V1.API["s_find"](q="%_'\"; DROP")["rows"] is not None, True)
        with self.assertRaises(ValueError):
            V1.API["s_find"](q="x")


class Learning(unittest.TestCase):
    def setUp(self):
        log.con().execute("DELETE FROM event")
        log.con().commit()
        self.f = lambda n, **k: V1.API["s_" + n](**k)

    def ev(self):
        return A.ev8(log.events())

    def test_unknown_stays_unknown(self):
        ev = self.ev()
        self.assertEqual(ev["enum"]["name"], "未知")
        self.assertLessEqual(max(x["level"] for x in ev.values()), 1)          # 播放记录最多算接触过

    def test_wrong_answer_does_not_leak(self):
        r = self.f("answer", choice="B", conf="sure")
        self.assertFalse(r["ok"])
        self.assertNotIn("9", json.dumps(r, ensure_ascii=False))
        self.assertEqual([n["kc"] for n in r["nudge"]], ["height"])

    def test_guess_and_choice(self):
        self.f("answer", choice="C", conf="guess")
        self.assertEqual(self.ev()["enum"]["level"], 0)
        self.f("answer", choice="C", conf="sure")
        self.assertEqual(self.ev()["enum"]["level"], 3)

    def tree(self, s):
        return {"k": s[0], "c": [self.tree(c) for c in s[1]]}

    def build_all(self):
        for s in B.shapes(7, 4):
            self.assertTrue(self.f("build", tree=self.tree(s)).get("new"))

    def test_build_independent_then_later(self):
        self.assertEqual(self.f("build", tree={"k": 1, "c": [{"k": 3}, {"k": 2}]})["bad"][0]["kc"], "enum")
        self.assertFalse(self.f("build_done")["ok"])
        self.build_all()
        self.assertTrue(self.f("build", tree=self.tree(B.shapes(7, 4)[0]))["dup"])
        self.assertTrue(self.f("build_done")["ok"])
        self.assertEqual(self.ev()["enum"]["level"], 4)
        self.assertEqual(self.f("home")["due"][0]["id"], Q)
        # 同一天换题做对：不升到“隔天”
        A.OPEN["count-6-4"] = {**B.variant("count", 1), "id": "count-6-4", "n": 6, "m": 4, "answer": 5}
        self.f("variant_answer", id="count-6-4", value="5")
        self.assertEqual(self.ev()["enum"]["level"], 4)
        # 三天前独立做对，今天换题做对
        log.con().execute("UPDATE event SET at=at-?", (3 * log.DAY,))
        A.OPEN["count-8-4"] = {**B.variant("count", 1), "id": "count-8-4", "n": 8, "m": 4, "answer": 15}
        self.f("variant_answer", id="count-8-4", value=15)
        self.assertEqual(self.ev()["enum"]["level"], 5)

    def test_hint_lowers_evidence(self):
        self.f("build_hint", step=1)
        self.build_all()
        self.assertTrue(self.f("build_done")["hinted"])
        self.assertEqual(self.ev()["enum"]["level"], 3)

    def test_clip_flow(self):
        r = self.f("clips", goal="solve")["rows"]
        self.assertTrue(all(c["spoil"] < 2 for c in r))
        self.assertEqual(r[0]["spoil"], 0)
        self.assertNotEqual([c["id"] for c in r[:3]], [c["id"] for c in self.f("clips", goal="why", kcs=["level"])["rows"][:3]])
        self.assertTrue(any(c["spoil"] == 2 for c in self.f("clips", goal="check", spoil=True)["rows"]))
        c = r[0]
        d = {"bv": c["bv"], "p": c["p"], "t": c["a"], "teacher": c["teacher"], "kcs": c["kc"], "label": "x"}
        self.f("event", kind="clip_open", data=d, task=Q)
        self.assertEqual(self.f("home")["pending"]["bv"], c["bv"])
        self.f("event", kind="clip_back", data={**d, "result": "yes"}, task=Q)
        self.assertIsNone(self.f("home")["pending"])
        self.assertEqual(self.ev()[c["kc"][0]]["level"], 1)                    # 看过只算接触过
        self.assertNotEqual(self.f("clips", goal="solve")["rows"][0]["id"], c["id"])

    def test_answer_shown_then_repeated(self):
        self.f("variant_answer", id="2014-Q009", value=9)                      # 答错后已显示答案
        self.f("variant_answer", id="2014-Q009", value=15)
        self.assertEqual(self.ev()["lower"]["level"], 3)

    def test_every_point_can_be_proven(self):
        can = {k for kind in ("count", "height", "min", "legal", "reach") for s in range(20) for k in B.variant(kind, s)["kcs"]}
        self.assertEqual(can, set(A.KC))
        p = self.f("profile")["kcs"]
        self.assertEqual([k["name"] for k in p], [k["name"] for k in A.Q8["kcs"]])

    def test_cannot_forge_answer(self):
        for k in ("answer", "build", "nope"):
            with self.assertRaises(ValueError):
                self.f("event", kind=k, data={"correct": True})

    def test_questions_void_export(self):
        i = self.f("event", kind="question", data={"text": "疑问甲"}, task=Q)["id"]
        self.assertEqual(self.f("home")["open"][0]["text"], "疑问甲")
        self.f("event", kind="resolve", data={"ref": i, "how": "看教材"}, task=Q)
        self.assertEqual(self.f("home")["open"], [])
        x = self.f("export")
        log.con().execute("DELETE FROM event")
        self.assertEqual(self.f("load", data=x)["added"], 2)
        self.assertEqual(self.f("load", data=x)["added"], 0)
        with self.assertRaises(ValueError):
            self.f("load", data={"events": []})
        self.f("event", kind="void", data={"ref": i})
        self.assertEqual([n for n in self.f("profile")["notes"] if n["id"] == i], [])
        self.assertEqual(len(log.events(raw=True)), 3)                         # 撤回不删除原记录

    def test_handoff_respects_state(self):
        t = self.f("handoff", purpose="anim")["text"]
        self.assertNotIn("3,1,1", t)
        self.assertNotIn("答案是 9", t)
        self.f("event", kind="hint", data={"what": "known"}, task=Q)
        self.assertIn("2｜3,1,1", self.f("handoff", purpose="anim")["text"])

    def test_kg_extension(self):
        k = self.f("kg")
        self.assertGreater(len(k["path"]), 10)
        self.assertIsNone(k["no_contain"])
        n0 = V1.LAB.val("SELECT COUNT(*) FROM node")
        k = self.f("ext_save", name="B-树的形态计数")
        self.assertEqual(k["path2"], ["B-树", "B-树的形态计数", "二叉树的相似"])
        self.f("ext_save", name="B-树的形态计数", why="改过")
        x = next(x for x in self.f("kg")["ext"] if x["name"] == "B-树的形态计数")
        self.assertEqual((x["why"], len(x["rev"])), ("改过", 2))
        self.assertEqual(V1.LAB.val("SELECT COUNT(*) FROM node"), n0)
        with self.assertRaises(ValueError):
            self.f("ext_save", name="新", rel=[["相关", "不存在的点"]])

    def test_every_exam_opens(self):
        R = self.f("exams")["rows"]
        self.assertEqual(len(R), 220)
        for x in R[::9]:
            self.assertEqual(self.f("task", id=x["id"])["exam"]["id"], x["id"])
        self.assertNotIn('"answer":', json.dumps(self.f("task", id="2018-Q009")["exam"]))

    def test_frontend_calls_exist(self):
        js = (ROOT / "web/study/app.js").read_text(encoding="utf-8")
        for n in set(re.findall(r"[^\w]api\('(\w+)'", js)):
            self.assertIn("s_" + n, V1.API)


if __name__ == "__main__":
    unittest.main()
