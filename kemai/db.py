"""运行端（仿小雅）数据模型与 Lab 容器。

关键点：node.node_id 与 label.uid 在写入时取同一个值（原系统实测），但二者分属两张表、
没有外键约束——孤儿标签正是由此产生的，这里刻意保留。
"""
import json
import random
import sqlite3

SCHEMA = """
CREATE TABLE graph(id TEXT PRIMARY KEY, type INT, name TEXT, label_uid TEXT);
CREATE TABLE node(node_id TEXT PRIMARY KEY, graph_id TEXT, name TEXT, level INT, sort INT, parent_id TEXT, node_desc TEXT, logical_id TEXT);
CREATE INDEX i_node ON node(graph_id, name);
CREATE INDEX i_npar ON node(parent_id);
CREATE TABLE edge(spo_id TEXT PRIMARY KEY, graph_id TEXT, out_id TEXT, in_id TEXT, en TEXT, cn TEXT);
CREATE INDEX i_eo ON edge(out_id); CREATE INDEX i_ei ON edge(in_id);
CREATE TABLE node_prop(node_id TEXT, name TEXT, cn TEXT, value TEXT, PRIMARY KEY(node_id, name));
CREATE TABLE node_source(node_id TEXT, para INT, quote TEXT);
CREATE TABLE problem_kp(problem_id TEXT, kp_id TEXT, PRIMARY KEY(problem_id, kp_id));
CREATE TABLE ability_rel(ability_id TEXT, kind TEXT, target_id TEXT, prim INT, PRIMARY KEY(ability_id, kind, target_id));
CREATE TABLE label(uid TEXT PRIMARY KEY, label_uid TEXT, type INT, name TEXT, is_free INT, round TEXT);
CREATE INDEX i_ln ON label(type, name);
CREATE TABLE question(id TEXT PRIMARY KEY, type TEXT, stem TEXT, options TEXT, answer TEXT, analysis TEXT, difficulty INT, score REAL, adapt TEXT, origin TEXT);
CREATE TABLE question_label(question_id TEXT, label_uid TEXT, PRIMARY KEY(question_id, label_uid));
CREATE INDEX i_ql ON question_label(label_uid);
CREATE TABLE resource(id TEXT PRIMARY KEY, name TEXT, type TEXT, pages INT, visible INT, origin TEXT);
CREATE TABLE resource_label(resource_id TEXT, label_uid TEXT, PRIMARY KEY(resource_id, label_uid));
CREATE TABLE section(id INTEGER PRIMARY KEY, resource_id TEXT, label_uid TEXT, start INT, end INT, name TEXT);
CREATE TABLE activity(id TEXT PRIMARY KEY, bucket TEXT, title TEXT, label_uid TEXT, resource_id TEXT, question_ids TEXT, published INT, origin TEXT);
CREATE TABLE student(id TEXT PRIMARY KEY, name TEXT, origin TEXT);
CREATE TABLE attempt(id INTEGER PRIMARY KEY, student TEXT, task TEXT, source TEXT, question_id TEXT, score REAL, day INT);
CREATE INDEX i_at ON attempt(student, question_id);
CREATE TABLE mastery(student TEXT, label_uid TEXT, value REAL, tasks INT, day INT, PRIMARY KEY(student, label_uid));
CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
"""
TABLES = ["graph", "node", "edge", "node_prop", "node_source", "problem_kp", "ability_rel", "label", "question", "question_label",
          "resource", "resource_label", "section", "activity", "student", "attempt", "mastery", "meta"]

# 三个图谱槽位与四类标签类别（ID 取自 gb-list.json / seg_probe.json）
SLOTS = {1: ("33e00dbb02564e0abfa7245b41201d70", "知识图谱", "b28167950d214ee7a389e41a5443f950"),
         2: ("452e46d18923488e9b86c552e360d790", "问题图谱", "2db4750ae4344554bab8bd73bb73d5cf"),
         3: ("2ef5c38959f04ac5a950bc850ecfd3c8", "能力图谱", "fca8110af25445e1811661a32f235d02")}
FREE_UID = "4ecaa4a47c29497fa5ab83f9131d5615"
EN = {"先修": "xx", "相关": "xg", "同义": "ty", "包含": "bh"}


class Lab:
    """一个独立的实验沙箱（文件库或内存库）。"""

    def __init__(self, path=":memory:", seed=20261223):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.rng = random.Random(seed)
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='meta'").fetchone():
            self.db.executescript(SCHEMA)
            for t, (g, n, u) in SLOTS.items():
                self.x("INSERT INTO graph VALUES(?,?,?,?)", g, t, n, u)
            self.set("day", 0)
            self.set("seq", 0)
            self.db.commit()

    def __del__(self):
        if hasattr(self, "db"):
            self.db.close()

    # --- 基础访问 ---
    def x(self, sql, *a):
        return self.db.execute(sql, a)

    def q(self, sql, *a):
        return [dict(r) for r in self.db.execute(sql, a)]

    def one(self, sql, *a):
        r = self.db.execute(sql, a).fetchone()
        return dict(r) if r else None

    def val(self, sql, *a):
        r = self.db.execute(sql, a).fetchone()
        return r[0] if r else None

    def get(self, k, d=None):
        v = self.val("SELECT v FROM meta WHERE k=?", k)
        return d if v is None else json.loads(v)

    def set(self, k, v):
        self.x("INSERT OR REPLACE INTO meta VALUES(?,?)", k, json.dumps(v, ensure_ascii=False))

    def uid(self):
        """32 位十六进制 ID。由种子 + 持久序号决定，保证实验可重复且跨重启不冲突。"""
        n = self.get("seq", 0) + 1
        self.set("seq", n)
        salt = self.get("salt", "kemai")
        return "%032x" % random.Random(f"{salt}-{n}").getrandbits(128)

    def clone(self):
        """复制为内存库，供实验使用，不影响沙箱。"""
        c = Lab()
        self.db.commit()
        self.db.backup(c.db)
        return c

    def restore_from(self, other):
        other.db.commit()
        other.db.backup(self.db)

    def commit(self):
        self.db.commit()

    # --- 常用查询 ---
    def gid(self, t):
        return SLOTS[t][0]

    def node_by_name(self, t, name):
        return self.one("SELECT * FROM node WHERE graph_id=? AND name=?", self.gid(t), name)

    def names(self, t):
        return {r["name"]: r["node_id"] for r in self.q("SELECT name,node_id FROM node WHERE graph_id=? ORDER BY sort DESC", self.gid(t))}

    def counts(self):
        c = {t: self.val(f"SELECT COUNT(*) FROM {t}") for t in TABLES if t != "meta"}
        for t in (1, 2, 3):
            c[f"node{t}"] = self.val("SELECT COUNT(*) FROM node WHERE graph_id=?", self.gid(t))
            c[f"edge{t}"] = self.val("SELECT COUNT(*) FROM edge WHERE graph_id=?", self.gid(t))
        c["orphan"] = self.val("SELECT COUNT(*) FROM label l WHERE is_free=0 AND NOT EXISTS(SELECT 1 FROM node n WHERE n.node_id=l.uid)")
        c["day"] = self.get("day")
        return c


class Trace:
    """机制追踪：记录每一步读了什么、判断了什么、属于哪类实现、依据何在。"""

    def __init__(self, title):
        self.title, self.steps = title, []

    def add(self, kind, text, ev="", data=None):
        self.steps.append({"kind": kind, "text": text, "ev": ev, "data": data})
        return self

    def out(self):
        return {"title": self.title, "steps": self.steps}
