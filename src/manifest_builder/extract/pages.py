"""PDF 페이지 이미지(판독 작업용)와 근거 이미지 잘라내기(3-1-6)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium

TASK_DPI = 200          # 판독 작업용 페이지 이미지
EVIDENCE_DPI = 150      # 리포트·엑셀 근거 이미지
MARGIN_PT = 12          # 근거 이미지 여백(값 주변 글자까지 보이게)


def render_page(pdf_path: Path, dpi: int, page_no: int = 1):
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        return doc[page_no - 1].render(scale=dpi / 72).to_pil().convert("RGB")
    finally:
        doc.close()


def save_page_png(pdf_path: Path, out: Path, dpi: int = TASK_DPI) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    render_page(pdf_path, dpi).save(out, format="PNG")
    return out


def crop_bbox(page_img, bbox_pt: tuple[Decimal, ...] | list, dpi: int = EVIDENCE_DPI):
    s = dpi / 72
    x0, y0, x1, y1 = (float(v) for v in bbox_pt)
    w, h = page_img.size
    box = (max(0, int((x0 - MARGIN_PT) * s)), max(0, int((y0 - MARGIN_PT) * s)),
           min(w, int((x1 + MARGIN_PT) * s) + 1), min(h, int((y1 + MARGIN_PT) * s) + 1))
    return page_img.crop(box)
