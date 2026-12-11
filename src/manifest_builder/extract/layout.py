"""텍스트 PDF → 페이지 레이아웃 모델(설계 3-1, 구현 4단계).

pdfplumber로 표(칸)와 단어 좌표를 읽어, 양식 파서가 "라벨이 있는 칸"을 찾을 수 있게 한다.
- 칸(Cell): 표의 한 칸. 텍스트, 줄 목록, 좌표(bbox)
- 표(Table): 행 목록. 행은 칸 목록(병합된 자리는 None으로 열 위치 유지)
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import pdfplumber

logging.getLogger("pdfminer").setLevel(logging.ERROR)

EXTRACTOR_ID = "form_parser"
EXTRACTOR_VERSION = "0.1.0"


def nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s)


@dataclass(frozen=True)
class Cell:
    page: int
    bbox: tuple[Decimal, Decimal, Decimal, Decimal]
    text: str

    @property
    def lines(self) -> list[str]:
        return [ln.strip() for ln in self.text.splitlines() if ln.strip()]


@dataclass
class Page:
    number: int
    width: Decimal
    height: Decimal
    text: str
    tables: list[list[list[Cell | None]]]
    _plumber_page: object = field(repr=False, default=None)

    def cells(self) -> list[Cell]:
        return [c for t in self.tables for row in t for c in row if c is not None]

    def region_text(self, bbox: tuple[Decimal, ...]) -> str:
        """좌표 영역 안의 글자만 다시 읽는다(한 칸에 라벨 두 개가 나란히 있는 양식용)."""
        x0, top, x1, bottom = (float(v) for v in bbox)
        crop = self._plumber_page.within_bbox((x0, top, x1, bottom))  # type: ignore[attr-defined]
        return crop.extract_text() or ""

    def words(self, bbox: tuple[Decimal, ...] | None = None) -> list[dict]:
        p = self._plumber_page
        if bbox is not None:
            p = p.within_bbox(tuple(float(v) for v in bbox))  # type: ignore[attr-defined]
        return p.extract_words()  # type: ignore[attr-defined]


@dataclass
class PdfDoc:
    path: Path
    sha256: str
    pages: list[Page]
    ocr: dict | None = field(default=None, repr=False)   # 스캔본이면 인식 결과(extract/ocr.py). None = 텍스트 PDF

    @property
    def has_text_layer(self) -> bool:
        return self.ocr is None and any(p.text.strip() for p in self.pages)

    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)


def _d(x: float) -> Decimal:
    return Decimal(str(round(x, 2)))


def load_pdf(path: Path) -> PdfDoc:
    raw = path.read_bytes()
    pdf = pdfplumber.open(path)
    pages = []
    for i, pg in enumerate(pdf.pages, start=1):
        tables = []
        for t in pg.find_tables():
            rows = []
            for r in t.rows:
                row: list[Cell | None] = []
                for bb in r.cells:
                    if bb is None:
                        row.append(None)
                        continue
                    txt = nfkc(pg.within_bbox(bb).extract_text() or "")
                    row.append(Cell(i, tuple(_d(v) for v in bb), txt))  # type: ignore[arg-type]
                rows.append(row)
            tables.append(rows)
        pages.append(Page(i, _d(pg.width), _d(pg.height), nfkc(pg.extract_text() or ""), tables, pg))
    return PdfDoc(path, hashlib.sha256(raw).hexdigest(), pages)


# ── 스캔본: OCR 결과 → 같은 레이아웃 모델(설계 3-1-3) ──
def _px(v: int, dpi: int) -> Decimal:
    return (Decimal(v) * 72 / dpi).quantize(Decimal("0.01"))


def _rows_text(items: list[dict]) -> str:
    """OCR 줄(또는 단어)을 화면 순서대로: 세로 위치가 겹치면 같은 줄로 보고 왼쪽부터 공백으로 잇는다."""
    if not items:
        return ""
    hs = sorted(it["box"][3] - it["box"][1] for it in items)
    tol = hs[len(hs) // 2] * 6 // 10
    rows: list[list[dict]] = []
    for it in sorted(items, key=lambda it: ((it["box"][1] + it["box"][3]) // 2, it["box"][0])):
        cy = (it["box"][1] + it["box"][3]) // 2
        if rows and abs(cy - rows[-1][0]["_cy"]) <= tol:
            rows[-1].append({**it, "_cy": cy})
        else:
            rows.append([{**it, "_cy": cy}])
    return "\n".join(" ".join(it["text"] for it in sorted(r, key=lambda it: it["box"][0])) for r in rows)


def _inside(box: list[int], area: list[int] | tuple, pad: int = 4) -> bool:
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    return area[0] - pad <= cx <= area[2] + pad and area[1] - pad <= cy <= area[3] + pad


class OcrWords:
    """pdfplumber 페이지 대신 쓰는 OCR 단어 묶음(within_bbox / extract_words / extract_text만)."""

    def __init__(self, words: list[dict], dpi: int):
        self._words, self._dpi = words, dpi

    def within_bbox(self, bbox: tuple) -> "OcrWords":
        area = [int(Decimal(str(v)) * self._dpi / 72) for v in bbox]
        return OcrWords([w for w in self._words if _inside(w["box"], area, 0)], self._dpi)

    def extract_words(self) -> list[dict]:
        out = []
        for w in sorted(self._words, key=lambda w: (w["box"][1], w["box"][0])):
            x0, top, x1, bottom = (float(_px(v, self._dpi)) for v in w["box"])
            out.append({"text": nfkc(w["text"]), "x0": x0, "x1": x1, "top": top, "bottom": bottom})
        return out

    def extract_text(self) -> str:
        return nfkc(_rows_text(self._words))


def _grid(cells: list[list[int]], idx: list[int], tol: int = 12) -> list[list[int | None]]:
    """칸 목록 → 행·열 격자(pdfplumber Table.rows와 같은 규칙: 행 = 위쪽 좌표가 같은 칸, 열 = 왼쪽 좌표 목록)."""
    def cluster(vals: list[int]) -> list[int]:
        out: list[int] = []
        for v in sorted(vals):
            if not out or v - out[-1] > tol:
                out.append(v)
        return out

    def near(v: int, centers: list[int]) -> int:
        return min(range(len(centers)), key=lambda i: abs(centers[i] - v))

    tops = cluster([cells[k][1] for k in idx])
    xs = cluster([cells[k][0] for k in idx])
    rows: list[list[int | None]] = [[None] * len(xs) for _ in tops]
    for k in idx:
        rows[near(cells[k][1], tops)][near(cells[k][0], xs)] = k
    return rows


def load_scanned(path: Path, sha256: str, data: dict) -> PdfDoc:
    """OCR 결과(extract/ocr.py 캐시 JSON) → PdfDoc. 칸 텍스트는 칸 안에 중심이 있는 OCR 줄을 위→아래, 왼→오른쪽으로 이은 것."""
    dpi = int(data["dpi"])
    pages = []
    for i, pg in enumerate(data["pages"], start=1):
        lines, cells = pg["lines"], pg["cells"]
        objs: list[Cell] = []
        for c in cells:
            txt = nfkc(_rows_text([ln for ln in lines if _inside(ln["box"], c)]))
            objs.append(Cell(i, tuple(_px(v, dpi) for v in c), txt))  # type: ignore[arg-type]
        tables = [[[objs[k] if k is not None else None for k in row] for row in _grid(cells, t)] for t in pg["tables"]]
        words = [w for ln in lines for w in ln["words"]]
        pages.append(Page(i, _px(pg["width_px"], dpi), _px(pg["height_px"], dpi), nfkc(_rows_text(lines)), tables, OcrWords(words, dpi)))
    return PdfDoc(path, sha256, pages, ocr=data)


# ── 칸 찾기 ──────────────────────────────────────────
def find_cell(doc: PdfDoc, label: str) -> Cell | None:
    """첫 줄이 label 정규식으로 시작하는 칸. 여러 개면 문서 순서상 첫 칸."""
    rx = re.compile(nfkc(label), re.I)  # 원문도 NFKC(①→1)로 읽었으므로 라벨도 같게
    for p in doc.pages:
        for c in p.cells():
            if c.lines and rx.match(c.lines[0]):
                return c
    return None


def below_cell(doc: PdfDoc, header_label: str) -> tuple[Cell, Cell | None] | None:
    """머리 행에서 header_label 칸을 찾고, 바로 아래 행의 같은 열 칸을 돌려준다(표 형태 품목·수치 칸)."""
    rx = re.compile(nfkc(header_label), re.I)
    for p in doc.pages:
        for t in p.tables:
            for ri, row in enumerate(t):
                for ci, c in enumerate(row):
                    if c is not None and c.lines and rx.match(" ".join(c.lines)):
                        nxt = t[ri + 1][ci] if ri + 1 < len(t) and ci < len(t[ri + 1]) else None
                        return c, nxt
    return None


def row_cells(doc: PdfDoc, first_label: str) -> list[Cell | None] | None:
    """첫 칸이 first_label로 시작하는 행 전체(예: TOTAL 행)."""
    rx = re.compile(nfkc(first_label), re.I)
    for p in doc.pages:
        for t in p.tables:
            for row in t:
                first = next((c for c in row if c is not None), None)
                if first is not None and first.lines and rx.match(first.lines[0]):
                    return row
    return None
