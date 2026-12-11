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
EXTRACTOR_VERSION = "0.2.0"     # 0.2.0: 기울어진 글자(도장)를 칸 본문과 분리(D-2026-12-10-78)


def nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s)


@dataclass(frozen=True)
class Cell:
    page: int
    bbox: tuple[Decimal, Decimal, Decimal, Decimal]
    text: str
    stamps: tuple[str, ...] = ()    # 칸 안의 기울어진 글자(도장) 줄. 본문(text)과 섞지 않는다(D-2026-12-10-78)

    @property
    def lines(self) -> list[str]:
        return [ln.strip() for ln in self.text.splitlines() if ln.strip()]


def _rotated(ch: dict) -> bool:
    """글자 변환 행렬에 회전 성분이 있으면 기울어진 글자(도장·스탬프)."""
    m = ch.get("matrix") or (1, 0, 0, 1, 0, 0)
    return abs(m[1]) > 1e-3 or abs(m[2]) > 1e-3


def _rotated_lines(chars: list[dict]) -> list[str]:
    """기울어진 글자를 글자 방향 기준으로 줄 묶음(위 → 아래, 왼쪽 → 오른쪽)."""
    rows: list[list[tuple[float, float, dict]]] = []
    for ch in chars:
        a, b = ch["matrix"][0], ch["matrix"][1]
        norm = (a * a + b * b) ** 0.5 or 1.0
        x, y = ch["matrix"][4], ch["matrix"][5]                 # 글자 원점(PDF 좌표, y 위쪽)
        t, n = (a * x + b * y) / norm, (-b * x + a * y) / norm   # 글자 방향 / 수직 방향
        tol = max(float(ch.get("size") or 8) * 0.5, 1.0)
        for r in rows:
            if abs(r[0][1] - n) <= tol:
                r.append((t, n, ch))
                break
        else:
            rows.append([(t, n, ch)])
    out = []
    for r in sorted(rows, key=lambda r: -r[0][1]):
        r.sort(key=lambda z: z[0])
        s, prev = "", None
        for t, _, ch in r:
            if prev is not None and t - prev > float(ch.get("size") or 8) * 0.9 and not s.endswith(" ") and ch["text"] != " ":
                s += " "
            s += ch["text"]
            prev = t
        if s.strip():
            out.append(nfkc(re.sub(r"\s+", " ", s).strip()))
    return out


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

    @property
    def has_text_layer(self) -> bool:
        return any(p.text.strip() for p in self.pages)

    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)


def _d(x: float) -> Decimal:
    return Decimal(str(round(x, 2)))


def load_pdf(path: Path) -> PdfDoc:
    """칸 본문은 똑바른 글자만 읽는다. 기울어진 글자(도장)가 본문 줄과 겹치면 한 줄로 섞이기 때문(C07 'FREIGHT SCHOILPLPEECDT ON BOARD').
    도장 글자는 칸별 stamps 줄과 페이지 텍스트 끝에 따로 붙인다(근거 검사 원문에 포함)."""
    raw = path.read_bytes()
    pdf = pdfplumber.open(path)
    pages = []
    for i, pg in enumerate(pdf.pages, start=1):
        rot = [c for c in pg.chars if _rotated(c)]
        body = pg.filter(lambda o: o.get("object_type") != "char" or not _rotated(o)) if rot else pg
        tables = []
        for t in pg.find_tables():
            rows = []
            for r in t.rows:
                row: list[Cell | None] = []
                for bb in r.cells:
                    if bb is None:
                        row.append(None)
                        continue
                    txt = nfkc(body.within_bbox(bb).extract_text() or "")
                    inside = [c for c in rot if bb[0] <= (c["x0"] + c["x1"]) / 2 <= bb[2] and bb[1] <= (c["top"] + c["bottom"]) / 2 <= bb[3]]
                    row.append(Cell(i, tuple(_d(v) for v in bb), txt, tuple(_rotated_lines(inside))))  # type: ignore[arg-type]
                rows.append(row)
            tables.append(rows)
        text = nfkc(body.extract_text() or "")
        if rot:
            text += "\n" + "\n".join(_rotated_lines(rot))
        pages.append(Page(i, _d(pg.width), _d(pg.height), text, tables, body))
    return PdfDoc(path, hashlib.sha256(raw).hexdigest(), pages)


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
