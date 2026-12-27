# 数据资产

仓库只存代码、文档和可公开的小型数据。教材、平台导出、课件、个人播放记录等另行保管，清单见 [ASSETS.json](ASSETS.json)（路径、大小、SHA-256、内容、用途）。

| 位置 | 内容 | 是否入库 |
|---|---|---|
| `demo/osm/` | 公开教材《Operating Systems and Middleware》（CC BY-SA 3.0）两章的示例图谱 | 是 |
| `demo/ds-c/` | 严蔚敏教材自主图谱 r2，去掉全部原文，只留页码与位置 | 是 |
| `study/q8.json`、`derived/open_questions.json` | v1.1 精读题、v1.0 开放问题 | 是 |
| `raw/` | 星光图谱导出、教材解析稿、课件、平台模板与回读记录 | 否 |
| `derived/paras.json` | 教材分段正文 | 否 |
| `study/index.db` | 视频字幕、弹幕与个人播放记录索引 | 否 |
| `../builds/` | 流水线工作区：教材 PDF、整书转写、模型调用记录、图谱 | 否 |
| `../var/` | 个人学习记录与沙箱 | 否 |

## 导入

持有 v1.1 交付包（`课脉学习台_v1.1.zip`）时：

```bash
python tools/assets.py import 课脉学习台_v1.1.zip
```

导入按 SHA-256 识别文件，与文件名和目录无关；已存在的文件不会被覆盖。随时可以核对：

```bash
python tools/assets.py verify
```

v1.2 的严蔚敏教材图谱在 `课脉_v1.2_图谱工作区.zip` 中，解压到仓库的 `builds/` 目录即可（含教材 PDF、转写、调用存档与 r1、r2 冻结版本，以及只读的星光图谱）。要在星光图谱中也能看原页，再运行一次：

```bash
python -m atlas.compare import builds/ds-c
```

## 没有这些数据时

`python run.py` 自动进入演示模式，图谱工坊可以完整使用示例图谱；测试中依赖私有数据的部分会标为跳过。
