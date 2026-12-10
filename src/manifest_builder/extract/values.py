"""추출 값 표현, 값 정규화, 근거 검사(verify_grounding, 설계 3-1-2)."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .layout import Cell, nfkc

ROOT = Path(__file__).resolve().parents[3]
PORT_NAMES_CSV = ROOT / "reference_data" / "codes" / "port_names.csv"
AIRPORTS_CSV = ROOT / "reference_data" / "codes" / "airports.csv"

MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], start=1)}


@dataclass(frozen=True)
class Extracted:
    """값 하나. status: EXTRACTED(서류에서 읽음) / DERIVED(읽은 값에서 계산) / ABSENT(이 서류 양식에 없는 항목) / UNKNOWN(있어야 하는데 못 읽음)"""

    value: Any
    status: str
    quote: str = ""                     # 원문 인용(근거). DERIVED는 계산에 쓴 원문
    page: int | None = None
    bbox: tuple[Decimal, ...] | None = None
    note: str = ""

    @staticmethod
    def of(value: Any, cell: Cell | None, quote: str, note: str = "", status: str = "EXTRACTED") -> "Extracted":
        if value is None:
            return Extracted(None, "UNKNOWN", quote, cell.page if cell else None, cell.bbox if cell else None, note or "값을 읽지 못함")
        return Extracted(value, status, quote, cell.page if cell else None, cell.bbox if cell else None, note)

    @staticmethod
    def absent(note: str) -> "Extracted":
        return Extracted(None, "ABSENT", note=note)

    @staticmethod
    def unknown(note: str) -> "Extracted":
        return Extracted(None, "UNKNOWN", note=note)


@dataclass
class ExtractedDoc:
    doc_type: str                       # HBL | HAWB | CI | PL
    form_id: str                        # HBL_A | HBL_B | HAWB | CI_KITA | PL_KITA
    file_name: str
    file_sha256: str
    has_text_layer: bool
    fields: dict[str, Extracted] = field(default_factory=dict)
    items: list[dict[str, Extracted]] = field(default_factory=list)      # CI 품목
    containers: list[dict[str, Extracted]] = field(default_factory=list)

    def value(self, name: str) -> Any:
        f = self.fields.get(name)
        return None if f is None else f.value


# ── 정규화 ───────────────────────────────────────────
def to_decimal(text: str | None) -> Decimal | None:
    if text is None:
        return None
    t = text.replace(",", "").strip()
    if not re.fullmatch(r"\d+(\.\d+)?", t):
        return None
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def to_int(text: str | None) -> int | None:
    t = (text or "").replace(",", "").strip()
    return int(t) if re.fullmatch(r"\d+", t) else None


def parse_doc_date(text: str) -> date | None:
    """'DEC 08. 2026' / 'DEC 08, 2026' → date. 형식이 다르면 None(추측하지 않음)."""
    m = re.search(r"\b([A-Z]{3})\s+(\d{1,2})[.,]\s*(\d{4})\b", text.upper())
    if not m or m.group(1) not in MONTHS:
        return None
    return date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))


def flight_date(ddmon: str, issue: date) -> date | None:
    """항공 'XS571/12DEC'의 '12DEC' → 연도는 운송장 발행일 기준. 발행일보다 이른 월·일이면 다음 해(D-2026-12-10-24)."""
    m = re.fullmatch(r"(\d{1,2})([A-Z]{3})", ddmon.upper())
    if not m or m.group(2) not in MONTHS:
        return None
    d = date(issue.year, MONTHS[m.group(2)], int(m.group(1)))
    return d if d >= issue else date(issue.year + 1, d.month, d.day)


def load_port_names(path: Path = PORT_NAMES_CSV) -> dict[str, str]:
    with path.open(encoding="utf-8") as fh:
        return {norm_space(r["doc_name"]).upper(): r["locode"] for r in csv.DictReader(fh)}


def load_airports(path: Path = AIRPORTS_CSV) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8") as fh:
        return {r["iata"]: r for r in csv.DictReader(fh)}


def airport_code_in(name: str) -> str | None:
    """공항 칸 표기에서 3자리 코드만 뽑는다(괄호 안 또는 단독). 목록 검증은 하지 않음."""
    m = re.search(r"\(([A-Z]{3})\)\s*$", name.strip())
    return m.group(1) if m else (name.strip() if re.fullmatch(r"[A-Z]{3}", name.strip()) else None)


def port_code(name: str, mode: str) -> str | None:
    """서류 항구명 → 코드. 항공은 3자리 코드가 airports.csv에 있을 때만(SEL 같은 도시 코드·모르는 코드는 None),
    해상은 port_names.csv 정확 일치(없으면 None)."""
    if mode == "AIR":
        code = airport_code_in(name)
        return code if code in load_airports() else None
    return load_port_names().get(norm_space(name).upper())


def norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


# ── 근거 검사(설계 3-1-2) ─────────────────────────────
def _gnorm(s: str) -> str:
    s = nfkc(s).upper()
    s = re.sub(r"[‘’´`]", "'", s)
    s = re.sub(r"[“”]", '"', s)
    s = re.sub(r"[‐-―−]", "-", s)
    return re.sub(r"\s+", " ", s).strip()


def verify_grounding(quote: str, value: Any, page_text: str) -> str | None:
    """None이면 통과. 실패면 사유(QUOTE_NOT_FOUND / VALUE_QUOTE_MISMATCH). 부분 문자열 정확 일치만(퍼지 없음)."""
    q, page = _gnorm(quote), _gnorm(page_text)
    if not q or q not in page:
        return "QUOTE_NOT_FOUND"
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, Decimal)):
        nums = {to_decimal(n) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", q)}
        return None if Decimal(value) in nums else "VALUE_QUOTE_MISMATCH"
    if isinstance(value, date):
        return None
    v = _gnorm(str(value))
    return None if v in q or v.replace(" ", "") in q.replace(" ", "") else "VALUE_QUOTE_MISMATCH"
