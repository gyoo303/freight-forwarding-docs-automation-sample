"""스캔본(OCR) 값 안전장치(8단계 계획 D, D-2026-12-10-53).

OCR은 글자를 고쳐 쓰지 않는다. 대신 의심스러운 값은 버리고(UNKNOWN) 사람이 입력하게 한다.
1. 숫자 형식: 칸 종류별로 정해진 형식만 받는다. '12.000 PCS'(12인지 12,000인지 모름), '4,580,000 KGS'(4,580.000의 오인식일 수 있음)는 확인 불가
2. 서류 간 대조: 운송서류와 P/L의 포장 수·총중량·용적이 같아야 하고, CI는 수량 × 단가 = 금액, 금액 합 = 합계여야 한다
   대조할 상대 값이 없으면 OCR 값 하나만으로는 쓰지 않는다
3. 신뢰도: OCR 점수 0.90 미만인 줄이나 단어가 들어간 값은 쓰지 않는다
   (줄 점수는 높아도 단어 하나만 낮을 수 있음. 예: 변형본에서 '100%'→'10OS' 줄 0.956, 단어 0.80)

텍스트 PDF(OCR 아님)에는 적용하지 않는다(글자를 잘못 읽을 일이 없으므로).
"""

from __future__ import annotations

import re
from dataclasses import replace
from decimal import Decimal
from typing import Any

from .values import Extracted, ExtractedDoc, _gnorm, to_decimal

MIN_SCORE = Decimal("0.90")
_TH = r"(?:\d{1,3}(?:,\d{3})+|\d+)"          # 천 단위 쉼표는 3자리 묶음만
FORMATS: dict[str, tuple[str, str]] = {
    "COUNT": (rf"{_TH}", "정수(소수점 없음)"),
    "MEASURE": (rf"{_TH}\.\d{{1,3}}", "소수부 1~3자리"),
    "AMOUNT": (rf"{_TH}\.\d{{2}}", "소수 2자리"),
    "PRICE": (rf"{_TH}\.\d{{2,4}}", "소수 2~4자리"),
}
FIELD_KIND = {"packages": "COUNT", "gross_weight_kg": "MEASURE", "net_weight_kg": "MEASURE",
              "measurement_cbm": "MEASURE", "total_amount": "AMOUNT"}
ITEM_KIND = {"qty": "COUNT", "unit_price": "PRICE", "amount": "AMOUNT"}
CROSS_FIELDS = ("packages", "gross_weight_kg", "measurement_cbm")


def _drop(x: Extracted, note: str, candidates: tuple[str, ...] = ()) -> Extracted:
    return replace(x, value=None, status="UNKNOWN", note=f"[OCR] {note}" + (f"; {x.note}" if x.note else ""),
                   candidates=candidates or x.candidates)


def _live(x: Extracted | None) -> bool:
    return x is not None and x.status in ("EXTRACTED", "DERIVED") and x.value is not None


# ── 1. 숫자 형식 ─────────────────────────────────────
def number_format_ok(x: Extracted, kind: str) -> bool:
    rx, _ = FORMATS[kind]
    toks = re.findall(r"\d[\d,.]*\d|\d", x.quote)
    return any(re.fullmatch(rx, t) and to_decimal(t) == Decimal(x.value) for t in toks)


def _check_number(x: Extracted, kind: str) -> Extracted:
    if not _live(x) or number_format_ok(x, kind):
        return x
    return _drop(x, f"숫자 형식이 맞지 않음('{x.quote}', 기대 형식: {FORMATS[kind][1]}). 오인식일 수 있어 쓰지 않음")


# ── 3. 신뢰도 ────────────────────────────────────────
def low_score_lines(ocr: dict) -> list[tuple[int, dict]]:
    """점수가 기준 미만인 줄과 단어(단어는 줄 점수가 높아도 따로 본다)."""
    out = []
    for i, pg in enumerate(ocr["pages"], start=1):
        for ln in pg["lines"]:
            if Decimal(ln["score"]) < MIN_SCORE:
                out.append((i, ln))
            out.extend((i, w) for w in ln.get("words", []) if "score" in w and Decimal(w["score"]) < MIN_SCORE)
    return out


def _check_score(x: Extracted, low: list[tuple[int, dict]], dpi: int) -> Extracted:
    if not _live(x) or not x.quote:
        return x
    q = _gnorm(x.quote)
    for page, ln in low:
        if x.page is not None and page != x.page:
            continue
        if x.bbox is not None:
            area = [int(Decimal(v) * dpi / 72) for v in x.bbox]
            cx, cy = (ln["box"][0] + ln["box"][2]) // 2, (ln["box"][1] + ln["box"][3]) // 2
            if not (area[0] <= cx <= area[2] and area[1] <= cy <= area[3]):
                continue
        t = _gnorm(ln["text"])
        hit = (t in q.split()) if "words" not in ln else (t and (t in q or q in t))   # 단어는 낱말 단위로만 맞춘다
        if t and hit:
            return _drop(x, f"OCR 신뢰도 낮음({ln['score']} < {MIN_SCORE}, '{ln['text']}')")
    return x


def apply_doc_checks(doc: ExtractedDoc, ocr: dict) -> ExtractedDoc:
    """서류 하나 안에서 하는 검사(1, 3)."""
    low, dpi = low_score_lines(ocr), int(ocr["dpi"])
    doc.fields = {k: _check_score(_check_number(v, FIELD_KIND[k]) if k in FIELD_KIND else v, low, dpi) for k, v in doc.fields.items()}
    doc.items = [{k: _check_score(_check_number(v, ITEM_KIND[k]) if k in ITEM_KIND else v, low, dpi) for k, v in it.items()} for it in doc.items]
    doc.containers = [{k: _check_score(v, low, dpi) for k, v in c.items()} for c in doc.containers]
    return doc


# ── 2. 서류 간 대조 ───────────────────────────────────
def _fmt(v: Any) -> str:
    return format(Decimal(v), "f") if isinstance(v, (int, Decimal)) else str(v)


def cross_check(docs: dict[str, ExtractedDoc]) -> None:
    """운송서류 ↔ P/L, CI 내부 계산. OCR 서류가 낀 경우에만 적용."""
    td = docs.get("HBL") or docs.get("HAWB")
    pl = docs.get("PL")
    if td is not None and (td.ocr or (pl is not None and pl.ocr)):
        for k in CROSS_FIELDS:
            a = td.fields.get(k)
            b = pl.fields.get(k) if pl is not None else None
            if a is None or a.status == "ABSENT":
                continue
            if _live(a) and _live(b):
                if Decimal(a.value) == Decimal(b.value):
                    note = f"[OCR] 서류 간 대조 일치({td.doc_type} = PL {_fmt(a.value)})"
                    td.fields[k] = replace(a, note=f"{note}; {a.note}" if a.note else note)
                    pl.fields[k] = replace(b, note=f"{note}; {b.note}" if b.note else note)
                else:
                    cand = (_fmt(a.value), _fmt(b.value))
                    msg = f"서류 간 값이 다름({td.doc_type} '{a.quote}' / PL '{b.quote}'). 오인식인지 실제 불일치인지 사람 확인"
                    td.fields[k] = _drop(a, msg, cand)
                    pl.fields[k] = _drop(b, msg, cand)
                continue
            # 한쪽만 읽힘: OCR 값 하나만으로는 쓰지 않는다
            for owner, x in ((td, a), (pl, b)):
                if owner is not None and owner.ocr and _live(x):
                    other = "PL" if owner is td else td.doc_type
                    owner.fields[k] = _drop(x, f"대조할 {other} 값이 없어 OCR 값 하나만으로는 쓰지 않음")
    ci = docs.get("CI")
    if ci is not None and ci.ocr:
        _ci_arithmetic(ci)


def _ci_arithmetic(ci: ExtractedDoc) -> None:
    ok_amounts: list[Decimal] = []
    all_ok = True
    for it in ci.items:
        q, p, a = it.get("qty"), it.get("unit_price"), it.get("amount")
        if _live(q) and _live(p) and _live(a) and Decimal(q.value) * Decimal(p.value) == Decimal(a.value):
            ok_amounts.append(Decimal(a.value))
            continue
        all_ok = False
        msg = "품목 계산 대조 실패(수량 × 단가 ≠ 금액 또는 값 없음)"
        for k in ("qty", "unit_price", "amount"):
            if _live(it.get(k)):
                it[k] = _drop(it[k], msg)
    t = ci.fields.get("total_amount")
    if _live(t) and not (all_ok and ok_amounts and sum(ok_amounts) == Decimal(t.value)):
        ci.fields["total_amount"] = _drop(t, "합계 대조 실패(품목 금액 합 ≠ 합계 또는 품목 값 없음)")
