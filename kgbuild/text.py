"""文本归一、相似度与引文核对。全部为确定性规则。"""
import difflib
import re
import unicodedata

PUNC = str.maketrans("，。；：（）！？“”‘’【】、—－–～", ",.;:()!?\"\"''[],---~")


def norm(s):
    """用于比对：去掉标记、空白与标点差异，保留字母、数字、汉字和运算符。"""
    s = unicodedata.normalize("NFKC", s or "").translate(PUNC)
    s = re.sub(r"\*\*|\$|\\(?:left|right|quad|,|;|!|\s)|\\(?:text|mathrm|mathbf|mathit|operatorname)\b|[{}\\`]", "", s)
    return re.sub(r"[\s,.;:()!?\"'\[\]~|·・•…_]+", "", s).lower()


def full_key(s):
    """名称的唯一键：保留括号里的限定词，“数据结构（学科）”与“数据结构”不同。"""
    return re.sub(r"[\s\-_·—–－'’\"“”（）()]+", "", unicodedata.normalize("NFKC", s or "")).lower()


def name_key(s):
    """用于找候选：忽略括号里的限定词。"""
    s = re.sub(r"[（(].*?[）)]", "", unicodedata.normalize("NFKC", s or ""))
    return re.sub(r"[\s\-_·—–－'’\"“”]+", "", s).lower()


def grams(s, n=2):
    return {s[i:i + n] for i in range(len(s) - n + 1)} or ({s} if s else set())


def jac(a, b, n=2):
    x, y = grams(a, n), grams(b, n)
    return len(x & y) / len(x | y) if x | y else 0


def ratio(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def find_quote(quote, blocks):
    """在候选块中核对引文。返回 (块编号, 方式, 分数)；找不到返回 None。
    exact：归一后逐字出现；fuzzy：最长匹配覆盖引文的绝大部分（多为公式记法差异）。"""
    q = norm(quote)
    if len(q) < 4:
        return None
    B = [(i, norm(t)) for i, t in blocks]
    for i, t in B:
        if q in t:
            return i, "exact", 1.0
    parts = [p for p in (norm(x) for x in re.split(r"…+|\.{3,}|⋯", quote)) if len(p) >= 4]       # 引文中用省略号跳过了部分内容
    if len(parts) > 1:
        for i, t in B:
            if all(p in t for p in parts):
                return i, "exact", 1.0
    best = None
    for i, t in B:
        m = difflib.SequenceMatcher(None, q, t, autojunk=False)
        c = sum(x.size for x in m.get_matching_blocks() if x.size >= 3) / len(q)
        if c >= .85 and (not best or c > best[2]):
            best = (i, "fuzzy", round(c, 3))
    return best
