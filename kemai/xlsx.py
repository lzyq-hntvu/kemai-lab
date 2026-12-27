"""极简 xlsx 读写（zipfile + ElementTree）。

不读取 docProps/custom.xml，因此天然不受星光导出文件 custom.xml 缺少 xmlns:vt 声明的影响。
"""
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_UNZIPPED = 60 * 1024 * 1024


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def _text(el):
    # 忽略拼音注音 rPh，仅拼接正文 run
    return "".join(t.text or "" for c in el for t in
                   ([c] if c.tag == M + "t" else c.findall(M + "t") if c.tag == M + "r" else []))


def read(src):
    """返回 (sheet 名, 行列表)。src 为路径或 bytes；只读首个工作表。行内空单元格为 None。"""
    z = zipfile.ZipFile(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src)
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
        raise ValueError("xlsx 解压后体积过大")
    names = set(z.namelist())
    ss = []
    if "xl/sharedStrings.xml" in names:
        ss = [_text(si) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(M + "si")]
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    sh = wb.find(M + "sheets")[0]
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    target = rels[sh.get(RID)].lstrip("/")
    if not target.startswith("xl/"):
        target = "xl/" + target
    rows = []
    for r in ET.fromstring(z.read(target)).iter(M + "row"):
        idx = int(r.get("r", len(rows) + 1))
        while len(rows) < idx:
            rows.append([])
        cells = rows[idx - 1]
        for c in r.findall(M + "c"):
            k = _col(c.get("r")) if c.get("r") else len(cells)
            v, t = c.find(M + "v"), c.get("t")
            if t == "inlineStr":
                val = _text(c.find(M + "is")) if c.find(M + "is") is not None else None
            elif v is None or v.text is None:
                val = None
            else:
                val = ss[int(v.text)] if t == "s" else v.text
            while len(cells) <= k:
                cells.append(None)
            cells[k] = val if val != "" else None
    return sh.get("name"), rows


def _name(i):
    s, i = "", i + 1
    while i:
        i, m = divmod(i - 1, 26)
        s = chr(65 + m) + s
    return s


_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


def write(rows, sheet="Sheet1"):
    """把二维列表写为 xlsx，返回 bytes（全部以内联字符串写入）。"""
    body = []
    for i, r in enumerate(rows, 1):
        cs = "".join(f'<c r="{_name(j)}{i}" t="inlineStr"><is><t xml:space="preserve">{escape(_BAD.sub("", str(v)))}</t></is></c>'
                     for j, v in enumerate(r) if v not in (None, ""))
        body.append(f'<row r="{i}">{cs}</row>')
    H = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    P = "http://schemas.openxmlformats.org/"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'{H}<Types xmlns="{P}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr("_rels/.rels", f'{H}<Relationships xmlns="{P}package/2006/relationships"><Relationship Id="rId1" Type="{P}officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'{H}<workbook xmlns="{P}spreadsheetml/2006/main" xmlns:r="{P}officeDocument/2006/relationships"><sheets><sheet name="{escape(sheet)}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f'{H}<Relationships xmlns="{P}package/2006/relationships"><Relationship Id="rId1" Type="{P}officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'{H}<worksheet xmlns="{P}spreadsheetml/2006/main"><sheetData>{"".join(body)}</sheetData></worksheet>')
    return buf.getvalue()
