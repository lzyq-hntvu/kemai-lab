# 课脉

面向计算机专业成人学习者与教师的课程知识图谱研究软件。当前版本 **v1.2.0**。

| 部分 | 地址 | 作用 |
|---|---|---|
| 学习台（v1.1） | `/` | 从一道不会的真题出发，定位视频讲解、核对教材、验证并续学 |
| 图谱工坊（v1.2） | `/kg/` | 从教材 PDF 自动建图；浏览、溯源、审核、评价、两套图谱比较 |
| 实验台（v1.0） | `/lab/` | 复现并分析“星光建图谱 → 小雅用图谱”的机制 |

## 启动

需要 Python 3.10 以上。

```bash
python run.py
```

刚克隆的仓库没有私有数据，会进入演示模式：图谱工坊中可以直接浏览两份自动生成的图谱，不调用任何模型。严蔚敏教材的那份去掉了原文，只保留页码和位置。

导入完整数据后，三个部分都可使用：

```bash
python tools/assets.py import 课脉学习台_v1.1.zip
```

数据的内容、来源与存放见 [data/README.md](data/README.md)。

## 用自己的教材建图

```bash
pip install -r kgbuild/requirements.txt
```

```bash
python -m kgbuild run builds/my-book --pdf 教材.pdf
```

需要一个大模型后端，说明见 [使用与维护](docs/v1.2/05_使用与维护.md)。

## 测试

```bash
python -m unittest discover -s tests -t .
```

没有私有数据时，依赖它的两组测试会标为跳过。

## 文档

| 想了解 | 看 |
|---|---|
| 当前进度、已知问题、下一步 | [docs/PROGRESS.md](docs/PROGRESS.md) |
| 建图流水线的架构与核心技术 | [docs/v1.2/01](docs/v1.2/01_架构与核心技术.md) |
| 从星光借鉴了什么，哪些是推断和创新 | [docs/v1.2/02](docs/v1.2/02_借鉴与创新.md) |
| 研究发现 | [docs/v1.2/03](docs/v1.2/03_研究发现.md) |
| 质量评价与实验 | [docs/v1.2/04](docs/v1.2/04_质量评价与实验.md) |
| 与星光图谱的对比 | [docs/v1.2/06](docs/v1.2/06_两套图谱对比报告.md) |
| 时间、调用量与成本 | [docs/v1.2/07](docs/v1.2/07_运行时间与成本.md) |
| 学习台：使用与设计 | [docs/v1.1](docs/v1.1/01_第一次真实学习指南.md) |
| 实验台：说明与研究文档 | [docs/v1.0](docs/v1.0/README.md) |
| 版本变化 | [CHANGELOG.md](CHANGELOG.md) |
| 参与开发（人或智能体） | [AGENTS.md](AGENTS.md) |

## 使用范围

仓库为私有。教材文字、平台课程数据和个人学习记录不入库，也不应公开分发。服务只监听本机。
