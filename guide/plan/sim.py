"""模拟数据：手写的规划样例与评阅样例，只用来走通全流程。

它们不是任何模型的输出，也不代表对两种方案的预期。样例有意让各维度的结果方向不一，
包含相当、相反、证据不足、重写一次、关系编号有误等情况，以便检查界面和规则。
"""
import json

from . import inputs, model, review, run

W, K = "wz-ds/ep", "bk/"
# 名称 → (标题, 理由, 任务, 完成标志, 知识点名称, 资源, 顺序主张)
S = {
    "cost": ("先会看快慢", "隔了二三十年，先把怎样数操作次数捡回来，后面比较各种方法都用得上", "数一数两段小程序各执行多少次，写出数量级", "能说明为什么数据多一倍，时间不一定只多一倍", "问题规模 语句频度 时间复杂度 平均时间复杂度 最坏情况下的时间复杂度 空间复杂度", [W + "7", W + "8", K + "1.4.3"], "比较方法之前，先要有比较的尺子"),
    "store": ("顺序表与链表", "数据怎样存放，决定了插入、删除和查找各要花多少功夫", "同一组数据分别用两种方式存放，比较插入一个元素要动几处", "能说出什么时候宜用顺序表，什么时候宜用链表", "线性表的顺序存储结构 顺序表的随机存取特性 顺序表的插入 顺序表插入与删除的平均移动次数 单链表 单链表的插入", [W + "13", W + "19", W + "23", W + "32"], "后面的方法大多在这两种存放方式上进行"),
    "store2": ("一组数怎样存放", "想捡起整门课，从最常见的存放方式入手最省力", "画出一个顺序表和一个单链表，各插入一个数", "能讲清移动元素和改指针的区别", "数据的逻辑结构 数据的存储结构 线性表的顺序存储结构 顺序表的插入 单链表 单链表的插入 链表的头结点", [W + "3", W + "19", W + "30", K + "2.2"], "它是其他内容的起点"),
    "three": ("三种简单排序", "你已经看懂一些动画，从这里接上最顺手", "用十张纸牌分别做直接插入、起泡和简单选择", "能不看提示说出每一趟在做什么", "排序 直接插入排序 起泡排序 简单选择排序 排序方法的稳定性", [W + "159", W + "160", W + "163", W + "166"], "从看得懂的地方开始，容易接上"),
    "near": ("数据接近有序时怎么选", "你说没有把握的，正是换一种数据还该不该用同一种方法", "同一批数据，一份接近有序，一份倒过来，数两种方法的比较次数", "能根据数据特点选一种，并说出理由", "直接插入排序 简单选择排序 平均时间复杂度 最坏情况下的时间复杂度", [W + "160", W + "166"], "先有两种方法在手，才谈得上选择"),
    "fast": ("更快的几种排序", "数据多起来以后，简单的方法会很慢，需要换做法", "跟着动画走一遍快速排序和归并排序，记下各用了多少额外空间", "能说出这几种方法快在哪里，各有什么代价", "快速排序 一趟快速排序（一次划分） 归并排序 2-路归并排序 堆排序", [W + "164", W + "165", W + "171", W + "167"], "知道简单方法慢在哪里，再看改进"),
    "rec": ("递归是怎样进行的", "快速排序和树的遍历都要用它，先补上", "手工跟踪一个递归函数，画出栈的变化", "能说出最多同时有几层没有返回", "栈 递归函数 递归工作栈 递归运行的层次", [W + "49", W + "58", K + "3.3"], "后面几段都要靠它"),
    "heap": ("从完全二叉树到堆", "堆排序不另占空间，最坏情况也不慢，值得单独弄懂", "把八个数建成一个堆，再取出最大的三个", "能在数组里找到一个结点的孩子", "完全二叉树 完全二叉树结点编号与双亲、孩子的关系（性质5） 堆（完全二叉树形式的元素序列） 堆的筛选 建初始堆 堆排序", [W + "82", W + "83", W + "167", W + "169"], "堆要按完全二叉树来看"),
    "pick": ("把各种排序放在一起选", "回答你问的：什么时候选哪一种", "给出五个场景，各选一种排序并写出一句理由", "每个理由都提到数据多少、是否接近有序、空间或稳定性中的一项", "内部排序方法的比较与选择 排序方法的稳定性 空间复杂度", [W + "173", K + "10.7"], "各种方法都见过以后再比较"),
    "find": ("查找：从逐个找到折半", "查找和排序常常一起用，也同样有怎么选的问题", "在一百个有序的数里找一个数，分别数两种办法比较几次", "能说出折半查找对数据有什么要求", "顺序查找 折半查找 有序表（按关键字有序的查找表） 平均查找长度", [W + "138", W + "140", K + "9.1.2"], "有了有序的数据，才能折半"),
    "tree": ("二叉树与二叉排序树", "树是这门课的第二大块，和查找接得上", "用十个数建一棵二叉排序树，写出中序遍历的结果", "能说明为什么中序遍历得到有序的结果", "二叉树 二叉链表 二叉树的先序遍历 二叉树的中序遍历 二叉排序树 二叉排序树的查找", [W + "78", W + "86", W + "144", W + "145"], "查找的思路可以搬到树上"),
    "graph": ("图与两种走法", "图把前面的存放方式、栈和队列都用上了，适合用来收尾", "在校园地图上分别用两种走法走一遍", "能说出两种走法各用什么记住没走的地方", "图的邻接矩阵 图的邻接表 图的深度优先搜索 图的广度优先搜索 队列", [W + "112", W + "116", W + "122", W + "125"], "前面的内容都备齐了"),
    "hash": ("直接算出位置的查找", "不靠逐个比较也能找到，和前面的办法对照着看", "用除留余数法把十个数放进表里，处理两次冲突", "能说出冲突多了会怎样", "哈希表 哈希函数 哈希冲突 除留余数法 链地址法", [W + "153", W + "154", W + "157"], "先知道靠比较的查找，再看不靠比较的"),
    "static": ("静态链表与表插入排序", "表插入排序要在静态链表上进行，先把它看懂", "用数组和游标画出一个静态链表，插入两个数", "能说出游标起什么作用", "静态链表 静态链表的游标 循环链表 表插入排序", [K + "2.3.1", K + "10.2.2"], "表插入排序用它来存放记录"),
    "whole": ("回看整门课", "把学过的几块连起来，看清这门课在讲什么", "画一张图，标出线性表、树、图各解决什么问题", "能用自己的话把课程讲给别人听", "数据结构 线性结构 树形结构 图状结构 算法", [W + "2", K + "1.1"], "学过几块以后再看全貌，更有体会"),
}
# 运行 → (阶段次序, 起点, 缺少的内容)；B 组另附所引用的关系
R = {
    "A1": ("three near cost store fast pick find tree", 1, ["没有适合边看动画边练习的比较题"]),
    "B1": ("cost store three near rec fast heap pick", 1, ["没有把几种排序放在一起比较的动画"]),
    "A2": ("cost three near fast pick find tree graph", 2, ["缺少按场景选择方法的练习"]),
    "B2": ("cost store static three rec fast pick", 1, ["静态链表没有对应的单独视频"]),
    "A3": ("store2 three cost near find tree whole", 2, ["没有针对隔了很多年重学的人的导读"]),
    "B3": ("three cost rec fast heap pick find hash", 1, []),
}
E = {
    "B1": {"cost": ["r686", "r687"], "store": ["r1888"], "near": ["r1711"], "rec": ["r900"], "fast": ["r1955", "r9999"], "heap": ["r1208", "r1945"], "pick": ["r1928", "r1950", "r1971"]},
    "B2": {"cost": ["r686", "r688"], "store": ["r1888"], "static": ["r798", "r828"], "rec": ["r900", "r901"], "fast": ["r1922"], "pick": ["r1900", "r1974"]},
    "B3": {"three": ["r1879"], "cost": ["r687"], "rec": ["r900"], "fast": ["r1922", "r1933"], "heap": ["r1208"], "pick": ["r1971"], "find": ["r1713"]},
}
NOTE = {"B1": {"near": "同一种方法，数据不同时快慢不同"}, "B3": {"three": "从已经看懂的部分接上"}}
# 模拟评阅：每个维度三对的方向（A、B、=、?）与证据
DIM = {"course": ("=A=", "两份都有主线，补课的先后不同"), "choose": ("AA=", "先动手比较，再归纳条件"), "basics": ("BB=", "共同基础中的存储和递归安排得更早"), "extra": ("ABA", "有一段与两个目标关系不大"), "order": ("B=?", "理由能与教材相应页对上"), "resource": ("===", "资源与任务对得上")}
EFFECT = {"B1": [("r1888", "有帮助", "插入时要移动元素，先讲这一点确实有用"), ("r1208", "有帮助", "堆的下标关系来自这里"), ("r1711", "说不准", "与这一段的安排关系不大")], "B2": [("r798", "造成绕行", "为表插入排序单独安排一段，对两个目标帮助不大")]}


def outputs(fz):
    """把样例换成与真实输出相同的格式。"""
    N = {n["name"]: i for i, n in fz.nodes.items()}
    out = {}
    for r, (order, start, gaps) in R.items():
        L = []
        for k in order.split():
            title, why, task, done, nodes, res, claim = S[k]
            names, ids, t = nodes.split(" "), [], ""
            for w in names:                      # 知识点名称本身可能含空格
                t = f"{t} {w}".strip()
                if t in N:
                    ids.append(N[t])
                    t = ""
            assert not t, t
            L.append({"title": title, "reason": why, "task": task, "done_sign": done, "node_ids": ids, "resource_ids": res, "order_basis": [{"claim": NOTE.get(r, {}).get(k, claim), "edge_ids": E.get(r, {}).get(k, [])}]})
        out[r] = {"stages": L, "start_stage": start, "gaps": gaps}
    return out


def answers(fz):
    """每次运行依次返回的内容。A2、B3 的第一次输出含有不存在的编号，用来检查两组的重写规则相同。"""
    O = outputs(fz)
    A = {r: [json.dumps(o, ensure_ascii=False, indent=1)] for r, o in O.items()}
    for r, f, bad in (("A2", "node_ids", "k0000000000"), ("B3", "resource_ids", "wz-ds/ep999")):
        x = json.loads(A[r][0])
        x["stages"][1][f] = [*x["stages"][1][f], bad]
        A[r].insert(0, json.dumps(x, ensure_ascii=False, indent=1))
    A["B1"].insert(0, model.Network("模拟：连接中断"))
    return A


class Backend(model.Mock):
    """B1 先断一次线，随后正常。"""

    def __init__(self, answers):
        super().__init__(answers)
        self.cut = isinstance(answers["B1"][0], Exception)
        self.answers = {r: [a for a in L if not isinstance(a, Exception)] for r, L in answers.items()}

    def call(self, run_id, attempt, prompt):
        if run_id == "B1" and self.cut:
            self.cut = False
            raise model.Network("模拟：连接中断")
        return super().call(run_id, attempt, prompt)


def form(x, k, crit, fz):
    """一份填好的模拟评阅，已转成 X、Y。"""
    B = review.blind(x)[k]
    side = {B[s][0]: s for s in "XY"}
    say = {"A": f"{side['A']} 较好", "B": f"{side['B']} 较好", "=": "相当", "?": "证据不足"}
    O, out = outputs(fz), {"dims": {}, "basics": {}, "tasks": {}, "guess": ("X 用了图谱", "Y 用了图谱", "看不出")[(k + (B["X"][0] == "B")) % 3], "note": "模拟评阅，内容仅用于检查流程"}
    from .compare import basics
    for d, (m, t) in DIM.items():
        out["dims"][d] = {"judge": say[m[k - 1]], **{s: f"第 {1 + (k + n) % 5} 段：{t}" for n, s in enumerate("XY")}}
    H = {s: basics(O[B[s]], crit) for s in "XY"}
    for c in crit["common"]:
        out["basics"][c["id"]] = {s: "有" if H[s]["common"][c["id"]] else "漏了" for s in "XY"}
    for c in crit["task"]:
        out["tasks"][c["id"]] = {s: "不适用" if not H[s]["task"][c["id"]]["chosen"] else "有" if H[s]["task"][c["id"]]["base"] else "用到时补看" for s in "XY"}
    return out


def make(upto="revealed", xid=None):
    """建立一套模拟实验。upto：run 只运行，revealed 连同评阅和揭示。"""
    fz = inputs.Frozen(1)
    n = 1 + max([int(p.name.split("-")[1]) for p in run.root().glob("sim-*") if p.name.split("-")[1].isdigit()], default=0)
    x = run.Experiment.create(xid or f"sim-{n}", model.Mock({}), {"usd": 10.0, "calls": 15}, title="模拟数据：流程演练" if upto == "revealed" else "模拟数据：待评阅", seed=20261230 + n)
    x.run(Backend(answers(fz)), rest=True, fz=fz)
    if upto == "revealed":
        crit = x.criteria()
        for k in x.valid():
            review.seal(x, "teacher", k, form(x, k, crit, fz))
        review.reveal(x)
        for r, L in EFFECT.items():
            for e in L:
                review.contribute(x, r, *e)
    return x
