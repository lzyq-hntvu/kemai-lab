# 开发约定

写给从未参与过本项目的开发者或智能体。先读 [README](README.md) 与 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 代码分区

| 目录 | 内容 | 能否改动 |
|---|---|---|
| `kemai/`、`web/*.js`、`web/style.css`、`web/index.html` | v1.0 实验台 | **冻结**。哈希登记在 `data/study/v1_manifest.json`，测试会检查 |
| `study/`、`web/study/` | v1.1 学习台 | 可改，保持现有功能与学习记录兼容 |
| `kgbuild/` | 建图流水线，独立的包 | 可改。**不得导入** `kemai`、`study`、`atlas`，不得读取课程数据，不得写某门课程的专用规则 |
| `atlas/` | v1.2 集成：统一服务、与星光图谱比较 | 可改。与星光有关的代码只放在这里 |
| `guide/`、`data/guide/` | 2.0 导学：课程地图、路线、首个任务 | 代码可改；`geo.json` 为冻结坐标，不要手改；路线与标签改动须升版本号并如实写明来源 |
| `guide/tag/`、`data/guide/tag/` | M4 资源标注 | 可改。提示词、词表在 `guide/tag/skill/`；`sim-1.txt` 是手写示例，不得当作真实结果 |
| `data/demo/` | 可入库的只读图谱，由 `tools/publish_graph.py` 生成 | 不要手改 |
| `builds/`、`var/` | 工作区与个人学习记录 | 不入库，不要删除 |

## 不能违反的规则

1. **自主图谱的独立性**：在图谱冻结之前，不得把星光图谱、已有教材解析稿、真题或视频数据用于生成，也不得依据它们调整提示词。书末索引只用于评价。
2. **依据要诚实**：`basis` 为 `textbook` 的内容必须有核对过的引文；推断必须标为推断。不得为了通过检查而放宽核对。
3. **不以规模评价图谱**，报告指标时写明样本数与局限。
4. **隐私与版权**：教材正文、PDF、个人记录、令牌不入库。提交前运行下面的检查。
5. 不强制推送，不覆盖历史版本与原始交付包。

## 常用命令

```bash
python -m unittest discover -s tests -t .
```

```bash
python -m kgbuild status builds/ds-c
```

```bash
python -m kgbuild verify builds/ds-c
```

```bash
python tools/assets.py verify
```

提交前确认没有误加大文件或私有数据：

```bash
git diff --cached --stat
```

## 风格

- 中文文档与界面，措辞平实；代码注释只写“为什么”。
- `kemai`、`study`、`atlas`、`guide` 只用标准库；`kgbuild` 额外需要 `pypdfium2`、`Pillow`。
- 前端为原生 ES module，没有构建步骤。
- **双方案规划**：`data/guide/plan/input-1/` 已冻结，不要改动；修改须用新版本号。不得替教师或负责人执行 `python -m guide.plan confirm`、`authorize`。方案 A 与 B 的共同部分必须逐字相同，示范路线不得进入提示词。
- **资源标注**：不得替负责人或教师执行 `python -m guide.tag authorize`、`approve`。模拟数据不得正式发布或导出。转写只放在 `data/raw/transcripts/`。不得为了通过而放宽出处核对。
- **M3 已冻结**，恢复条件见 `docs/m3/恢复说明.md`；未经负责人要求，不要启动 M3-B。
- 提示词放在 `kgbuild/prompts/`，不写进代码。改动提示词会使缓存失效并产生调用。

## 每个阶段结束时

更新 `docs/PROGRESS.md` 与 `CHANGELOG.md`，运行全部测试，提交并推送，报告分支、提交、版本号、测试结果和未解决问题。
