"""读取 PDF：页面图像与自带文字层。"""
import io
import threading

import pypdfium2 as pdfium

LOCK = threading.Lock()          # pdfium 不是线程安全的


class Pdf:
    def __init__(self, path):
        self.path = str(path)
        self.doc = pdfium.PdfDocument(self.path)

    def __len__(self):
        return len(self.doc)

    def png(self, page, height):
        with LOCK:
            p = self.doc[page - 1]
            im = p.render(scale=height / p.get_height()).to_pil().convert("L")
        b = io.BytesIO()
        im.save(b, "PNG", optimize=True)
        return b.getvalue()

    def text(self, page):
        with LOCK:
            return self.doc[page - 1].get_textpage().get_text_bounded() or ""

    def subset(self, pages, out):
        with LOCK:
            d = pdfium.PdfDocument.new()
            d.import_pages(self.doc, [p - 1 for p in pages])
            d.save(str(out))


def parse_pages(spec, n):
    if not spec:
        return list(range(1, n + 1))
    out = []
    for part in str(spec).split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return [p for p in dict.fromkeys(out) if 1 <= p <= n]
