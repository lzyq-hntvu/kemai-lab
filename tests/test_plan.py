"""双方案规划（M3-A）的测试。全部使用模拟数据或替身，不发起真实调用。界面测试见 tests/browser/research.js。"""
import contextlib
import http.client
import io
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from atlas import server
from guide import content, data
from guide.plan import __main__ as cli
from guide.plan import adopt, check, compare, export, inputs, ledger, model, review, run, sim, web

FZ = inputs.Frozen(1)
USE = {"input_tokens": 100, "output_tokens": 50}
info = lambda usd=0.4, m="fake-1": {"usd": usd, "tokens": USE, "models": [m], "stop": "end_turn"}


class Fake(model.Mock):
    """冒充真实调用：有标价、有模型名，但不联网。"""
    simulated = False
    model, effort = "fake-1", "high"

    def __init__(self, answers=None, usd=0.4, name="fake-1"):
        super().__init__(answers or {r: [json.dumps(o, ensure_ascii=False)] * 2 for r, o in sim.outputs(FZ).items()})
        self.usd, self.name, self.calls = usd, name, []

    def call(self, r, n, prompt):
        self.calls.append((r, n, prompt))
        a = self.answers[r][n - 1]
        if isinstance(a, Exception):
            raise a
        return a, info(self.usd, self.name)


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        p = mock.patch.dict(os.environ, {"KEMAI_PLAN_DIR": str(self.d / "plan"), "KEMAI_ROUTE": ""})
        p.start()
        self.addCleanup(p.stop)
        s = mock.patch.object(run.time, "sleep")
        s.start()
        self.addCleanup(s.stop)

    def real(self, usd=10.0, calls=15, backend=None, xid="t"):
        """按真实实验的规则建立，但调用的是替身。"""
        return run.Experiment.create(xid, backend or Fake(), {"usd": usd, "calls": calls}, seed=7)

    def sealed(self, x, pairs=(1, 2, 3)):
        for k in pairs:
            review.seal(x, "teacher", k, sim.form(x, k, x.criteria(), FZ))


class Inputs(unittest.TestCase):
    A, B = FZ.prompt("A"), FZ.prompt("B")

    def test_scale_and_same_common_part(self):
        """PLAN-03：共同部分逐字相同，B 只在末尾多出关系。"""
        self.assertTrue(self.B.startswith(self.A))
        self.assertEqual(self.B[len(self.A):], FZ.extra)
        self.assertEqual((len(FZ.nodes), len(FZ.edges), len(FZ.resources)), (711, 1733, 320))
        self.assertEqual(len(re.findall(r"^r\d+ ", FZ.extra, re.M)), 1733)

    def test_a_has_no_relations(self):
        """PLAN-03"""
        self.assertNotRegex(self.A, r"\br\d+\b|→|先修|图谱|课程关系|间接|有异议|仲裁")
        G = json.loads(data.GRAPH.read_text(encoding="utf-8"))
        for k in ("上级知识点", "学习目标", "主题模块", "推荐语", "适合环节"):
            self.assertNotIn(k, self.A)
        long = [e["reason"] for e in G["edges"] if len(e.get("reason") or "") > 12]
        self.assertGreater(len(long), 1000)
        self.assertEqual([t for t in long if t in self.B], [])

    def test_no_demo_route(self):
        """PLAN-04：不含七段的名称、目标、任务文字，也不含练习题与推荐语。"""
        g, T = json.loads((content.DIR / "routes/demo-v1.json").read_text(encoding="utf-8")), content.read(content.DIR / "tasks.json")["tasks"]
        words = [s[k] for s in g["stages"] for k in ("title", "goal", "task", "done_sign") if s.get(k)] + [t[k] for t in T for k in ("title", "ask", "note", "watch_question", "use") if t.get(k)] + [r["so"] for r in g["reasons"]]
        names = {n["name"] for n in FZ.nodes.values()} | {r["title"] for r in FZ.resources.values()}
        self.assertGreater(len(words), 40)
        self.assertEqual([w for w in words if w not in names and w in self.B], [])
        self.assertNotRegex(self.B.replace(FZ.extra, ""), "示范|人工编排|热身|接近有序|七段|从排序开始")

    def test_excluded_edges(self):
        G = json.loads(data.GRAPH.read_text(encoding="utf-8"))
        S = {e["id"]: e for e in G["edges"]}
        self.assertTrue(all(S[i]["status"] == "accepted" and S[i]["type"] in inputs.TYPES for i in FZ.edges))
        self.assertEqual((sum(e["indirect"] for e in FZ.edges.values()), sum(e["disputed"] for e in FZ.edges.values())), (80, 176))

    def test_frozen_matches_course_data(self):
        """冻结的快照能由现有课程数据原样重算。"""
        R = json.loads((inputs.BASE / "resources.json").read_text(encoding="utf-8"))
        s = inputs.snapshot(json.loads(data.GRAPH.read_text(encoding="utf-8")), content.read(content.DIR / "case.json"), R["resources"] if isinstance(R, dict) else R)
        self.assertEqual(inputs.manifest(s), FZ.manifest)

    def test_resources_cover_course(self):
        """PLAN-14"""
        R = FZ.s["resources.json"]
        self.assertEqual({k for r in R for k in r}, {"id", "title", "kind", "chapter", "pages", "seconds"})
        n = lambda k: {c["id"]: sum(r["kind"] == k and r["chapter"] == c["id"] for r in R) for c in FZ.s["chapters.json"]}
        self.assertTrue(all(n("教材小节").values()))
        self.assertEqual((sum(n("教材小节").values()), sum(n("视频").values())), (147, 173))
        self.assertEqual(sorted(int(c) for c, v in n("视频").items() if not v), [8, 11, 12])
        self.assertIn("以下各章没有视频", self.A)

    def test_change_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            shutil.copytree(inputs.BASE / "input-1", Path(t) / "input-1")
            f = Path(t) / "input-1/case.json"
            f.write_text(f.read_text(encoding="utf-8").replace("排序", "查找", 1), encoding="utf-8")
            with self.assertRaisesRegex(data.Invalid, "case.json 与冻结时不符"):
                inputs.Frozen(1, t)
            with self.assertRaisesRegex(data.Invalid, "已冻结"):
                inputs.freeze(FZ.s, Path(t) / "input-1")

    def test_cycle(self):
        self.assertEqual(inputs.cycle([("a", "b"), ("b", "c"), ("c", "a")]), ["a", "b", "c", "a"])
        self.assertIsNone(inputs.cycle([("a", "b"), ("b", "c"), ("a", "c")]))

    def test_checklists(self):
        """清单中的编号与页码有效，且不出自图谱关系的字段。"""
        c = review.criteria()
        self.assertEqual((len(c["common"]), len(c["task"]), len(c["dimensions"])), (7, 13, 6))
        for x in c["common"] + c["task"]:
            self.assertTrue(set(x["nodes"]) | set(x.get("task_nodes", [])) <= set(FZ.nodes), x["id"])
            self.assertTrue(x["pages"])
            self.assertNotIn("edge", json.dumps(x))


class Check(unittest.TestCase):
    O = sim.outputs(FZ)

    def bad(self, f, r="B1"):
        x = json.loads(json.dumps(self.O[r]))
        f(x)
        with self.assertRaises(check.Invalid) as e:
            check.structure(json.dumps(x), FZ)
        return str(e.exception)

    def test_structure(self):
        self.assertIn("没有这个知识点：knone", self.bad(lambda x: x["stages"][0]["node_ids"].append("knone")))
        self.assertIn("没有这个资源", self.bad(lambda x: x["stages"][0]["resource_ids"].append("bk/99")))
        self.assertIn("start_stage", self.bad(lambda x: x.update(start_stage=0)))
        self.assertIn("reason", self.bad(lambda x: x["stages"][1].pop("reason")))
        self.assertIn("order_basis", self.bad(lambda x: x["stages"][1].update(order_basis=[])))

    def test_edges_are_quality_only(self):
        """PLAN-10：关系编号错误不影响通过，记为质量问题。"""
        o = check.structure(json.dumps(self.O["B1"]), FZ)
        K = [(q["kind"], q["text"]) for q in check.quality(o, "B", FZ)]
        self.assertIn(("关系编号", "r9999 不存在"), K)
        self.assertTrue(any(k == "关系方向" for k, _ in K))
        o["stages"][0]["order_basis"][0]["edge_ids"] = ["r686"]
        self.assertTrue(any("没有提供关系" in q["text"] for q in check.quality(o, "A", FZ)))

    def test_telling_words(self):
        o = json.loads(json.dumps(self.O["A1"]))
        o["stages"][0]["reason"] = "根据知识图谱，先学它"
        self.assertTrue(any(q["kind"] == "措辞" for q in check.quality(o, "A", FZ)))

    def test_uses_direction(self):
        """“甲用到乙”意味着乙在前。"""
        e = {"type": "uses", "from": "a", "to": "b"}
        self.assertEqual((check.edge_state(e, {"a": 1, "b": 0}), check.edge_state(e, {"a": 0, "b": 1}), check.edge_state(e, {"a": 0})), ("方向一致", "方向相反", "缺一端"))


class Run(Base):
    def test_one_side_only(self):
        """PLAN-02"""
        x, b = self.real(), Fake()
        x.run(b, only="A1")
        self.assertFalse((x.dir / "runs/B1").exists())
        old = {p: p.read_bytes() for p in (x.dir / "runs/A1").rglob("*") if p.is_file()}
        x.run(b, only="B1")
        self.assertEqual(old, {p: p.read_bytes() for p in (x.dir / "runs/A1").rglob("*") if p.is_file()})
        self.assertEqual([c[2] for c in b.calls], [FZ.prompt("A"), FZ.prompt("B")])
        a, c = x.load("A1"), x.load("B1")
        self.assertEqual(a["input"]["shared_input_sha256"], c["input"]["shared_input_sha256"])
        self.assertNotIn("relations.json", a["input"]["files"])

    def test_marks_not_in_prompt(self):
        x, b = self.real(), Fake()
        x.run(b, rest=True)
        self.assertEqual(len(set(c[2] for c in b.calls)), 2)
        self.assertFalse([m for m in x.x["marks"].values() if any(m in c[2] for c in b.calls)])

    def test_first_pair_then_rest(self):
        x, b = self.real(), Fake()
        s = x.run(b)
        self.assertEqual([r for r, v in s["runs"].items() if v == "ok"], x.x["pairs"][0]["order"])
        self.assertEqual(x.forecast(), {"left": 4, "usd": 1.6})
        x.run(b, rest=True)
        self.assertEqual([c[0] for c in b.calls], [r for p in x.x["pairs"] for r in p["order"]])
        n = len(b.calls)
        x.run(b, rest=True)
        self.assertEqual(len(b.calls), n)

    def test_order_is_random_and_written_first(self):
        O = {json.dumps([p["order"] for p in run.Experiment.create(f"s{i}", model.Mock({}), {"usd": 1, "calls": 1}).x["pairs"]]) for i in range(12)}
        self.assertGreater(len(O), 2)
        with self.assertRaisesRegex(data.Invalid, "已存在"):
            run.Experiment.create("s1", model.Mock({}), {"usd": 1, "calls": 1})

    def test_tampering(self):
        """PLAN-05"""
        x = self.real()
        x.run(Fake(), rest=True)
        self.sealed(x)
        review.reveal(x)
        for name in ("output.json", "attempts/1.json", "prompt.txt", "meta.json", "seal.json"):
            f = x.dir / "runs/A1" / name
            self.assertFalse(f.stat().st_mode & stat.S_IWUSR)
            old = f.read_bytes()
            f.chmod(0o600)
            f.write_bytes(old.replace(b"1", b"2", 1))
            code, r = web.handle("GET", "report", "x=t")
            self.assertEqual(code, 409, name)
            self.assertIn("拒绝展示", r["error"])
            f.write_bytes(old)
        f = x.dir / "runs/A1/extra.txt"
        f.write_text("x")
        self.assertEqual(web.handle("GET", "report", "x=t")[0], 409)
        f.unlink()
        self.assertEqual(web.handle("GET", "report", "x=t")[0], 200)

    def test_same_retry_rule(self):
        """PLAN-10：两组遇到错误编号各重写一次；关系编号有误时不重写。"""
        O = {r: json.dumps(o) for r, o in sim.outputs(FZ).items()}
        wrong = {r: json.dumps({**json.loads(O[r]), "start_stage": 99}) for r in O}
        x, b = self.real(), Fake({**{r: [wrong[r], O[r]] for r in ("A1", "B1")}, "A2": [wrong["A2"]] * 2, "B2": [wrong["B2"]] * 2, "A3": [O["A3"]], "B3": [O["B1"]]})
        s = x.run(b, rest=True)
        n = {r: sum(c[0] == r for c in b.calls) for r in O}
        self.assertEqual(n, {"A1": 2, "B1": 2, "A2": 2, "B2": 2, "A3": 1, "B3": 1})
        self.assertEqual((s["runs"]["A2"], s["runs"]["B2"], x.valid()), ("invalid", "invalid", [1, 3]))
        v = x.load("A2")
        self.assertIsNone(v["output"])
        self.assertTrue(all("start_stage" in a["error"] for a in v["attempts"]))
        again = [c[2] for c in b.calls if c[0] in ("A1", "B1") and c[1] == 2]
        tail = {p.split("# 上一次输出不合要求")[1] for p in again}
        self.assertEqual(len({re.sub(r"\d+", "", t) for t in tail}), 1)

    def test_network(self):
        O = {r: [json.dumps(o)] for r, o in sim.outputs(FZ).items()}

        class Down(Fake):
            def call(self, r, n, p):
                if len(self.calls) < self.cut:
                    self.calls.append((r, n, p))
                    raise model.Network("断线")
                return super().call(r, n, p)
        x, b = self.real(), Down(O)
        b.cut = 2
        x.run(b, only="A1")
        self.assertEqual((x.load("A1")["meta"]["network_retries"], x.ledger().state()["calls"], x.ledger().state()["unknown"]), (2, 3, 2))
        b.cut = 99
        with self.assertRaisesRegex(ledger.Stop, "续做"):
            x.run(b, only="B1")
        self.assertEqual((x.status()["runs"]["B1"], x.ledger().state()["calls"]), ("todo", 6))
        b.cut = 0
        self.assertEqual(x.run(b, only="B1")["runs"]["B1"], "ok")

    def test_resume_keeps_saved_attempt(self):
        """第一次输出已保存、第二次前中断：续做时不重新发第一次。"""
        O = json.dumps(sim.outputs(FZ)["A1"])
        x, b = self.real(calls=1), Fake({"A1": ["{}", O]})
        with self.assertRaisesRegex(ledger.Stop, "次数上限"):
            x.run(b, only="A1")
        x.limits = {"usd": 10, "calls": 5}
        x.run(b, only="A1")
        self.assertEqual([c[1] for c in b.calls], [1, 2])
        self.assertEqual(x.load("A1")["meta"]["reused_attempts"], 1)

    def test_crash_while_finishing(self):
        x, b, real = self.real(), Fake(), run.once

        def cut(p, v):
            if p.name == "seal.json":
                raise KeyboardInterrupt
            real(p, v)
        with mock.patch.object(run, "once", cut), self.assertRaises(KeyboardInterrupt):
            x.run(b, only="A1")
        x.run(b, only="A1")
        self.assertEqual(len(b.calls), 1)
        self.assertEqual(x.load("A1")["meta"]["status"], "ok")

    def test_model_changed(self):
        x = self.real()
        with self.assertRaisesRegex(ledger.Stop, "已暂停"):
            x.run(Fake(name="other-2"), only="A1")
        with self.assertRaisesRegex(ledger.Stop, "由负责人决定"):
            x.run(Fake(), only="A1")

    def test_one_program_at_a_time(self):
        x = self.real()
        with run.alone(), self.assertRaisesRegex(ledger.Stop, "另一个程序"):
            x.run(Fake(), only="A1")

    def test_no_mixing(self):
        x = self.real()
        with self.assertRaisesRegex(ledger.Stop, "不能混用"):
            x.run(sim.Backend(sim.answers(FZ)))
        x.x["effort"] = "low"
        with self.assertRaisesRegex(ledger.Stop, "思考强度"):
            x.run(Fake())

    def test_showcase_rule(self):
        """最先完整的一对中的 B；没有时依次取 B1、B2、B3。"""
        O, bad = {r: [json.dumps(o)] * 2 for r, o in sim.outputs(FZ).items()}, ["{}", "{}"]
        for k, (fail, want) in enumerate(((["A1"], "B2"), (["A1", "A2", "A3", "B1"], "B2"), (["B1", "B2", "B3"], None), ([], "B1"))):
            x = self.real(xid=f"c{k}", calls=99, usd=99)
            x.run(Fake({**O, **{r: bad for r in fail}}), rest=True)
            self.assertEqual(x.showcase()[0], want)


class Budget(Base):
    def test_usd(self):
        """SYS-07：标价上限极低时停止，不发起调用，提高后可续做。"""
        x, b = self.real(usd=0.1), Fake()
        with self.assertRaisesRegex(ledger.Stop, "剩余额度不够"):
            x.run(b)
        self.assertEqual((len(b.calls), x.ledger().state()["calls"]), (0, 0))
        x.limits = {"usd": 10, "calls": 15}
        x.run(b)
        self.assertEqual(x.valid(), [1])

    def test_never_over(self):
        """按同类最高用量预留，任何时候都不越过上限。"""
        x, b = self.real(usd=2.0), Fake(usd=0.7)
        with self.assertRaises(ledger.Stop):
            x.run(b, rest=True)
        self.assertLessEqual(x.ledger().state()["usd"], 2.0)

    def test_calls_include_retries(self):
        O = json.dumps(sim.outputs(FZ)["A1"])
        x = self.real(calls=2)
        x.run(Fake({"A1": ["{}", O]}), only="A1")
        self.assertEqual(x.ledger().state()["calls"], 2)
        with self.assertRaisesRegex(ledger.Stop, "重试也计入"):
            x.run(Fake(), only="B1")

    def test_unknown_price(self):
        """无法计价时为未知，不记为 0，仍按次数控制。"""
        x = self.real(calls=2)
        x.run(Fake(usd=None))
        s = x.ledger().state()
        self.assertEqual((s["unknown"], s["usd"], x.load("A1")["meta"]["usd_list_price"], x.forecast()["usd"]), (2, 0, None, None))
        with self.assertRaisesRegex(ledger.Stop, "次数上限"):
            x.run(Fake(usd=None), rest=True)

    def test_separate_books(self):
        """规划用完不影响标注的台账。"""
        x = self.real(calls=1)
        x.run(Fake(), only="A1")
        with self.assertRaises(ledger.Stop):
            x.ledger().begin("A", "t", "")
        self.assertEqual(ledger.Ledger(run.root() / "ledger-tag.jsonl", 10, 100).begin("tag", "t", ""), 1)
        sim.make("run")
        self.assertEqual(x.ledger().state()["calls"], 1)


class Real(Base):
    """真实调用的入口：默认锁定；命令行的拼法用替身检查。"""
    def test_locked(self):
        self.assertFalse((inputs.BASE / "authorization.json").exists())
        a, miss = model.allowed()
        self.assertEqual((a, len(miss)), (None, 2))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock.patch.object(model.subprocess, "run", side_effect=AssertionError("不应调用")):
            self.assertEqual(cli.main(["create", "real-1"]), 1)
        self.assertIn("还不能进行真实调用", err.getvalue())

    def test_changed_after_confirm(self):
        b = self.d / "base"
        shutil.copytree(inputs.BASE, b)
        (b / "criteria-1.confirmed.json").write_text(json.dumps({"sha256": inputs.sha((b / "criteria-1.json").read_bytes())}))
        (b / "authorization.json").write_text(json.dumps({"model": "m", "effort": "high", "usd": 10, "calls": 15, "by": "x"}))
        with mock.patch.dict(os.environ, {"KEMAI_PLAN_LOCK": ""}):
            self.assertEqual(model.allowed(b)[1], [])
            f = b / "criteria-1.json"
            f.write_bytes(f.read_bytes() + b"\n")
            self.assertRegex(model.allowed(b)[1][0], "又有改动")
        with mock.patch.dict(os.environ, {"KEMAI_PLAN_LOCK": "1"}):
            self.assertRegex(model.allowed(b)[1][-1], "KEMAI_PLAN_LOCK")

    def test_command(self):
        res = {"type": "result", "result": "{}", "total_cost_usd": 0.5, "usage": {**USE, "x": 1}, "modelUsage": {"m-1": {}}, "stop_reason": "end_turn"}
        with mock.patch.object(model.subprocess, "run", return_value=mock.Mock(stdout="提示\n" + json.dumps(res), stderr="")) as m:
            self.assertEqual(model.Claude("m-1", "high").call("A1", 1, "正文"), ("{}", {"usd": 0.5, "tokens": USE, "models": ["m-1"], "stop": "end_turn"}))
        cmd, kw = m.call_args[0][0], m.call_args[1]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertNotIn("--fallback-model", cmd)
        self.assertEqual(json.loads(kw["input"])["message"]["content"][0]["text"], "正文")
        self.assertNotIn("A1", " ".join(cmd) + kw["input"])
        for r, kind in (({**res, "is_error": True, "result": "You've hit your limit"}, ledger.Stop), ({**res, "result": ""}, model.Network), (None, model.Network)):
            with mock.patch.object(model.subprocess, "run", return_value=mock.Mock(stdout=json.dumps(r) if r else "", stderr="x")), self.assertRaises(kind):
                model.Claude("m-1", "high").call("A1", 1, "")


class Review(Base):
    def test_blind_desk(self):
        """PLAN-09：评阅接口不含方案、运行编号、关系编号、模型与用量。"""
        x = sim.make("run")
        code, r = web.handle("GET", "review", f"x={x.id}&role=teacher")
        self.assertEqual(code, 200)
        t = json.dumps(r["pairs"], ensure_ascii=False)
        self.assertNotRegex(t, r"\br\d{2,}\b|\"[AB][123]\"|condition|edge_ids|usd|token|model|方案|图谱")
        self.assertNotRegex(json.dumps({k: v for k, v in r.items() if k != "criteria"}, ensure_ascii=False), r"\"[AB][123]\"|seed|blind")
        code, r = web.handle("GET", "report", f"x={x.id}")
        self.assertTrue(r["locked"])
        self.assertFalse({"runs", "pairs", "compare", "summary", "showcase"} & set(r))
        for p, q in (("suggest", f"x={x.id}&run=B1"),):
            self.assertEqual(web.handle("GET", p, q)[0], 409)

    def test_seal_and_reveal(self):
        """PLAN-09：封存两对不能揭示；封存后不可修改。"""
        x = sim.make("run")
        self.sealed(x, (1, 2))
        with self.assertRaisesRegex(review.Err, "还没有封存第 3 对"):
            review.reveal(x)
        with self.assertRaisesRegex(review.Err, "已经封存"):
            review.draft(x, "teacher", 1, {})
        with self.assertRaisesRegex(review.Err, "还没有判断"):
            review.seal(x, "teacher", 3, {"dims": {}})
        self.sealed(x, (3,))
        review.reveal(x)
        with self.assertRaisesRegex(review.Err, "不能再补评"):
            review.seal(x, "owner", 1, sim.form(x, 1, x.criteria(), FZ))
        review.seal(x, "aux", 1, sim.form(x, 1, x.criteria(), FZ))
        self.assertTrue(review.summary(x)["roles"]["aux"]["after_reveal"])
        f = x.dir / "review/teacher-1.json"
        f.chmod(0o600)
        f.write_text(f.read_text(encoding="utf-8").replace("较好", "相当", 1), encoding="utf-8")
        self.assertEqual(web.handle("GET", "report", f"x={x.id}")[0], 409)

    def test_turn_back(self):
        """X、Y 转回 A、B 后与填写时一致。"""
        x = sim.make()
        S = review.summary(x)["roles"]["teacher"]
        got = {d["id"]: "".join(d["pairs"][k]["judge"] for k in (1, 2, 3)) for d in S["dims"]}
        self.assertEqual(got, {k: v[0] for k, v in sim.DIM.items()})
        o = x.load("A1")["output"]
        self.assertEqual({i: v["A"] == "有" for i, v in S["basics"][1].items()}, {i: bool(v) for i, v in compare.basics(o, x.criteria())["common"].items()})

    def test_verdict(self):
        for m, n, want in (("AA=", 3, "倾向于 A"), ("BB?", 3, "倾向于 B"), ("AAB", 3, "没有一致的方向"), ("===", 3, "两对以上相当"), ("A==", 3, "两对以上相当"), ("AB=", 3, "没有一致的方向"), ("A??", 3, "证据不足"), ("AA", 2, "倾向于 A"), ("A", 1, "证据不足"), ("", 0, "证据不足")):
            self.assertEqual(review.verdict(list(m), n), want, m)
        flip = {"倾向于 A": "倾向于 B", "倾向于 B": "倾向于 A"}
        for m in ("AA=", "AAB", "A==", "BB?", "A??", "B=?"):          # 规则对两种方案对称
            v = review.verdict(list(m), 3)
            self.assertEqual(review.verdict(list(m.translate(str.maketrans("AB", "BA"))), 3), flip.get(v, v))

    def test_incomplete_pair(self):
        O = {r: [json.dumps(o)] * 2 for r, o in sim.outputs(FZ).items()}
        x = self.real()
        x.run(Fake({**O, "A2": ["{}", "{}"]}), rest=True)
        self.assertEqual([p["complete"] for p in review.desk(x, FZ, "teacher")["pairs"]], [True, False, True])
        self.sealed(x, (1, 3))
        review.reveal(x)
        r = compare.report(x, FZ)
        self.assertEqual((r["valid"], sorted(r["compare"])), ([1, 3], [1, 3]))

    def test_report(self):
        """PLAN-01"""
        x = sim.make()
        r = compare.report(x, FZ)
        self.assertEqual(len({v["input"]["shared_input_sha256"] for v in r["runs"].values()}), 1)
        self.assertEqual(len(r["runs"]["A2"]["attempts"]), 2)
        c = r["compare"][1]
        self.assertTrue({"A 的先后相反", "A 没有引用，也这样安排", "B 自己没有照做"} <= set(c["traced"]))
        self.assertEqual([e["id"] for e in c["cited"] if not e["exists"]], ["r9999"])
        self.assertEqual(c["shared"]["nodes"] + len(c["shared"]["only_a"]), c["shared"]["a"])
        PA, PB = check.place(x.load("A1")["output"]), check.place(x.load("B1")["output"])
        for f in c["flips"]:                    # 每一条都是真的先后相反
            self.assertTrue(f["a"][0] < f["a"][1] and f["b"][0] < f["b"][1])
            self.assertTrue(all(PA[u] + 1 == f["a"][0] and PB[u] + 1 == f["b"][1] for u in f["a_first"]))
            self.assertTrue(all(PA[v] + 1 == f["a"][1] and PB[v] + 1 == f["b"][0] for v in f["a_later"]))

    def test_remarks_do_not_touch_output(self):
        x = sim.make()
        old = (x.dir / "runs/B1/output.json").read_bytes()
        self.assertEqual(web.handle("POST", "remark", "", json.dumps({"x": x.id, "run": "B1", "stage": 1, "text": "页码应为 P16"}).encode())[0], 200)
        self.assertEqual(compare.report(x, FZ)["remarks"][0]["text"], "页码应为 P16")
        self.assertEqual(old, (x.dir / "runs/B1/output.json").read_bytes())
        self.assertEqual(web.handle("POST", "effect", "", json.dumps({"x": x.id, "run": "A1", "edge": "r686", "effect": "有帮助"}).encode())[0], 409)


class Adopt(Base):
    def setUp(self):
        super().setUp()
        self.x = sim.make()

    def publish(self, r, edits=(), **kw):
        g = web.get("suggest", {"x": self.x.id, "run": r})
        for m in g["mapping"]:
            m.update(kw.get("mapping", {}).get(m["stage"], {}))
        return adopt.publish(self.x, r, g["mapping"], list(edits), FZ, "教师")

    def test_every_suggestion_can_be_published(self):
        for r in sim.R:
            v = self.publish(r)
            self.assertEqual(len({s["anchor_node"] for s in v["stages"]}), len(v["stages"]), r)

    def test_edits(self):
        """PLAN-06"""
        f = self.x.dir / "runs/B1/output.json"
        old, o = f.read_bytes(), self.x.load("B1")["output"]
        E = [{"kind": "修改", "stage": 1, "field": "title", "old": o["stages"][0]["title"], "new": "先学会数次数", "reason": "更具体"}, {"kind": "删除", "stage": 2, "old": "", "new": None, "reason": "偏题"}, {"kind": "移动", "stage": 5, "old": 4, "new": 2, "reason": "提前"}]
        v = self.publish("B1", E)
        self.assertEqual([s["source_stage"] for s in v["stages"]], [1, 5, 3, 4, 6, 7, 8])
        self.assertEqual(v["stages"][0]["title"], "先学会数次数")
        self.assertEqual(old, f.read_bytes())
        r = web.report(self.x.id)["routes"][0]["edits"]
        self.assertEqual([(e["old"], e["new"], e["reason"], e["by"]) for e in r][0], ("先会看快慢", "先学会数次数", "更具体", "教师"))
        for e, say in (({**E[0], "old": "别的"}, "原值与记录不符"), ({**E[0], "reason": " "}, "写明理由"), ({**E[0], "field": "order_basis"}, "不能改这个字段")):
            with self.assertRaisesRegex(adopt.Err, say):
                self.publish("B1", [e])

    def test_versions_kept(self):
        self.assertEqual([self.publish("B1")["version"], self.publish("B1")["version"]], [1, 2])
        self.assertEqual(adopt.versions(f"plan-{self.x.id}-b1"), [1, 2])

    def test_select(self):
        """PLAN-07、PLAN-12、PLAN-13"""
        self.assertEqual(content.load()["route"]["origin"], "manual")
        a, b = self.publish("A2"), self.publish("B1")
        adopt.select(f"{a['route_id']}@1")
        g = content.load()["route"]
        self.assertEqual((g["origin"], g["start_task"], g["simulated"]), ("test", "nearly-sorted", True))
        self.assertIn("模拟数据", g["origin_label"])
        adopt.select(f"{b['route_id']}@1")
        self.assertIsNone(content.load()["route"]["start_task"])
        with self.assertRaises(adopt.Err):
            adopt.select("../../x@1")
        adopt.select(None)
        self.assertEqual(content.load()["route"]["origin_label"], "人工编排的示范路线")

    def test_mapping_rules(self):
        with self.assertRaisesRegex(adopt.Err, "选定位置"):
            self.publish("B1", mapping={1: {"anchor_node": "k5eb5a4816d"}})
        with self.assertRaisesRegex(adopt.Err, "编号会重叠"):
            g = web.get("suggest", {"x": self.x.id, "run": "A2"})["mapping"]
            self.publish("A2", mapping={3: {"anchor_node": g[1]["anchor_node"]}})
        with self.assertRaisesRegex(adopt.Err, "已用于别的阶段"):
            self.publish("A2", mapping={k: {"task_ids": ["nearly-sorted"]} for k in (2, 3)})


class Export(Base):
    def test_whitelist(self):
        x = sim.make()
        with self.assertRaisesRegex(data.Invalid, "不能导出为正式"):
            export.write(x)
        r = json.loads(export.write(x, self.d / "out").read_text(encoding="utf-8"))
        t = json.dumps(r, ensure_ascii=False)
        for w in ("prompt.txt", "模拟评阅，内容仅用于检查流程", FZ.common[200:260], "\"seed\"", "\"marks\"", "\"attempt\""):
            self.assertNotIn(w, t)
        self.assertTrue(all(set(v) == {"meta", "input", "output"} and set(v["meta"]) == set(export.META) for v in r["runs"].values()))
        y = sim.make("run")
        with self.assertRaisesRegex(data.Invalid, "还没有揭示"):
            export.write(y, self.d / "out")
        b = self.d / "base"
        shutil.copytree(inputs.BASE, b)
        export.write(x, b / "results")
        with mock.patch.object(inputs, "BASE", b), mock.patch.dict(os.environ, {"KEMAI_PLAN_DIR": str(self.d / "none")}):
            code, z = web.handle("GET", "report", f"x={x.id}")
        self.assertEqual((code, z["summary_only"]), (200, True))


class Service(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"KEMAI_GUIDE_DB": str(self.d / "g.db")})
        p.start()
        self.addCleanup(p.stop)
        with mock.patch.object(server, "full_data", return_value=False):
            self.s, _ = server.serve(0)
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def ask(self, method, path, body=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_address[1], timeout=20)
        c.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json", **({"Host": host} if host else {})})
        r = c.getresponse()
        x = r.status, r.read()
        c.close()
        return x

    def test_http(self):
        self.assertEqual(self.ask("GET", "/guide/research.html")[0], 200)
        self.assertEqual(self.ask("POST", "/guide/api/plan/simulate", {"upto": "run"})[0], 200)
        self.assertEqual(self.ask("GET", "/guide/api/plan/nothing")[0], 404)
        self.assertEqual(self.ask("GET", "/guide/api/plan/report?x=../../etc")[0], 409)
        for m, p in (("GET", "state"), ("GET", "report?x=sim-1"), ("POST", "simulate"), ("POST", "reveal")):
            self.assertEqual(self.ask(m, "/guide/api/plan/" + p, {} if m == "POST" else None, "evil.example")[0], 403, p)
