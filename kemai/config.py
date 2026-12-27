"""路径与常量。全部使用标准库，不依赖第三方包。"""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"
RESULTS = ROOT / "results"
WEB = ROOT / "web"
VAR = Path(os.environ.get("KEMAI_VAR", ROOT / "var"))

XLSX_PG = RAW / "xlsx" / "数据结构（C语言版）_问题图谱_小雅导入模板.xlsx"
XLSX_CG = RAW / "xlsx" / "数据结构（C语言版）_能力图谱_小雅导入模板.xlsx"
XLSX_QB = RAW / "xlsx" / "数据结构（C语言版）_课程题库_QB20261223-DDD4_v1_20261223.xlsx"

# 三类实现标记（贯穿后端追踪与前端徽标）
R = "复现"   # 原系统行为复现：有实测证据
I = "推断"   # 推断性实现：基于现有证据的可能实现
N = "创新"   # 自主创新实现
