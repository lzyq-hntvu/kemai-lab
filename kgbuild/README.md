# kgbuild：从教材 PDF 到课程知识图谱

输入一份教材 PDF，输出带教材依据的课程知识图谱。独立于课脉其余代码，也不读取其数据。

```bash
pip install -r kgbuild/requirements.txt
```

```bash
python -m kgbuild run builds/my-book --pdf 教材.pdf --until plan
```

```bash
python -m kgbuild run builds/my-book
```

```bash
python -m kgbuild view builds
```

第一条命令安装依赖；第二条运行到“主题模块划分”后停下，供人检查；第三条从断点继续到底；第四条打开图谱工坊界面。也可以全部在界面里操作。

完整说明见 [docs/v1.2/05_使用与维护.md](../docs/v1.2/05_使用与维护.md)，设计见 [docs/v1.2/01_架构与核心技术.md](../docs/v1.2/01_架构与核心技术.md)。
