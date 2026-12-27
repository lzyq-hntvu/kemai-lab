"""默认参数。每个工作区的 build.json 可覆盖任意一项；命令行 --set a.b=值 会写回 build.json。"""
import copy

DEFAULT = {
    "title": "",                       # 留空则由流水线从封面和目录判断
    "language": "",                    # 图谱文字所用语言；留空则与教材一致
    "pages": None,                     # 只处理部分物理页，如 "1-60"；None 为整本
    "render": {"height": 1560},        # 送入模型的页面高度（像素）
    "backend": {
        "kind": "claude-cli",          # claude-cli | openai | replay
        "base_url_env": "KG_BASE_URL",  # openai：兼容 chat/completions 的服务地址
        "api_key_env": "KG_API_KEY",
        "parallel": 8,
        "timeout": 900,
        "retries": 3,
        "budget_usd": 80,              # 按标价累计，到达即停；可续跑
    },
    "models": {                        # 各环节可用不同模型
        "transcribe": "sonnet",
        "plan": "opus",
        "extract": "opus",
        "audit": "opus",
        "resolve": "opus",
        "relate": "opus",
        "verify": "sonnet",            # 复核者刻意与生成者不同
        "judge": "sonnet",
    },
    "digitize": {
        "primary": "llm",              # llm：逐页转写；paddle：只用云端版面解析（更省，但无黑体与图意）
        "second": "paddle",            # 第二路独立解析，用于核对与坐标；none 为不用
        "paddle_model": "PaddleOCR-VL-1.6",
        "paddle_url": "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs",
        "paddle_token_env": "PADDLEOCR_TOKEN",
        "chunk_pages": 30,             # 小块提交，失败只重做一小段
        "paddle_wait": 3000,
        "min_agreement": 0.90,         # 两路一致度低于此值的页进入复核清单
    },
    "plan": {"target_chars": 9000, "max_chars": 16000},
    "extract": {"quote_max": 160},
    "resolve": {"min_similarity": 0.5},
    "relate": {"verify_batch": 20},
    "salt": "",                        # 改动它可强制得到一组新的模型输出（用于稳定性实验）
}


def merged(user):
    def go(a, b):
        for k, v in b.items():
            a[k] = go(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
        return a
    return go(copy.deepcopy(DEFAULT), user or {})
