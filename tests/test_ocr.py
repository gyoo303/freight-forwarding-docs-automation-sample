"""8단계: 스캔본 OCR 경로(설계 3-1-3). 엔진·캐시·안전장치."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from manifest_builder.extract import ocr
from manifest_builder.extract.ocr_checks import _ci_arithmetic, cross_check, number_format_ok
from manifest_builder.extract.pipeline import extract_case
from manifest_builder.extract.values import Extracted, ExtractedDoc

from .conftest import CASE_DIRS

C05 = next(d for d in CASE_DIRS if d.name[:3] == "C05")


def _x(v, quote):
    return Extracted(v, "EXTRACTED", quote, 1)


# ── 엔진·캐시 ───────────────────────────────────────
def test_cache_key_has_engine_version_model_dpi_preprocess():
    k = ocr.cache_key("ab" * 32)
    assert k == f"{'ab' * 8}-rapidocr-3.10.1-PP-OCRv6_small-300dpi-p{ocr.PREPROCESS_VERSION}"


def test_committed_cache_covers_c05_and_records_engine():
    files = sorted(ocr.CACHE_DIR.glob("*.json"))
    assert len(files) >= 3
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        assert (d["engine"], d["engine_version"], d["model"], d["dpi"]) == ("rapidocr", "3.10.1", "PP-OCRv6_small", 300)
        assert f.name == f"{d['key']}.json"


def test_cache_only_run_needs_no_engine(monkeypatch):
    """캐시가 있으면 OCR 엔진 없이도 같은 결과(Mac이 아닌 곳·엔진 미설치 PC에서도 재현, 계획 B)."""
    def boom():
        raise ocr.OcrUnavailable("엔진 사용 금지(시험)")
    monkeypatch.setattr(ocr, "_engine", boom)
    a = extract_case(C05)
    assert not a.needs_ocr and len(a.ocr_docs) == 3
    assert repr(a) == repr(extract_case(C05))


def test_no_cache_and_no_engine_leaves_needs_ocr(monkeypatch, tmp_path):
    def boom():
        raise ocr.OcrUnavailable("엔진 없음(시험)")
    monkeypatch.setattr(ocr, "_engine", boom)
    monkeypatch.setattr(ocr, "CACHE_DIR", tmp_path)
    e = extract_case(C05)
    assert len(e.needs_ocr) == 3 and not e.docs and all("엔진 없음" in x for x in e.errors)


# ── 1. 숫자 형식 ─────────────────────────────────────
@pytest.mark.parametrize("value,quote,kind,ok", [
    (12000, "12,000 PCS", "COUNT", True),
    (12, "12.000 PCS", "COUNT", False),                    # 12인지 12,000인지 모름
    (Decimal("4580.000"), "4,580.000 KGS", "MEASURE", True),
    (Decimal("4580000"), "4,580,000 KGS", "MEASURE", False),  # 소수점이 쉼표로
    (Decimal("86.5"), "86.5 K", "MEASURE", True),           # 항공 소수 1자리
    (Decimal("60120.00"), "USD 60,120.00", "AMOUNT", True),
    (Decimal("34200.00"), "USD 34.200.00", "AMOUNT", False),
    (Decimal("2.85"), "USD 2.85", "PRICE", True),
    (Decimal("1234"), "1,2,34", "COUNT", False),            # 쉼표 묶음이 3자리가 아님
])
def test_number_format(value, quote, kind, ok):
    assert number_format_ok(_x(value, quote), kind) is ok


# ── 2. 서류 간 대조 ───────────────────────────────────
def _doc(t, ocr_name="rapidocr"):
    return ExtractedDoc(t, t, f"{t}.pdf", "0", False, ocr_name)


def test_cross_check_mismatch_makes_both_unknown():
    td, pl = _doc("HBL"), _doc("PL")
    td.fields["gross_weight_kg"] = _x(Decimal("4580.000"), "4,580.000")
    pl.fields["gross_weight_kg"] = _x(Decimal("2580.000"), "2,580.000")     # 숫자 하나 오인식
    cross_check({"HBL": td, "PL": pl})
    for d in (td, pl):
        x = d.fields["gross_weight_kg"]
        assert x.status == "UNKNOWN" and x.candidates == ("4580.000", "2580.000")


def test_cross_check_needs_partner_value():
    td, pl = _doc("HBL"), _doc("PL")
    td.fields["packages"] = _x(450, "450 CTNS")
    pl.fields["packages"] = Extracted.unknown("못 읽음")
    cross_check({"HBL": td, "PL": pl})
    assert td.fields["packages"].status == "UNKNOWN" and "대조할 PL 값이 없어" in td.fields["packages"].note


def test_cross_check_not_applied_to_text_pdfs():
    td, pl = _doc("HBL", ""), _doc("PL", "")
    td.fields["packages"] = _x(450, "450")
    pl.fields["packages"] = _x(451, "451")
    cross_check({"HBL": td, "PL": pl})
    assert td.fields["packages"].value == 450        # 텍스트 PDF 불일치는 판단 규칙(R-PKG-01)이 잡는다


def test_ci_arithmetic():
    ci = _doc("CI")
    ci.items = [{"qty": _x(Decimal("12000"), "12,000"), "unit_price": _x(Decimal("2.85"), "2.85"), "amount": _x(Decimal("34200.00"), "34,200.00")},
                {"qty": _x(Decimal("9600"), "9,600"), "unit_price": _x(Decimal("2.70"), "2.70"), "amount": _x(Decimal("25920.00"), "25,920.00")}]
    ci.fields["total_amount"] = _x(Decimal("60120.00"), "60,120.00")
    _ci_arithmetic(ci)
    assert ci.fields["total_amount"].value == Decimal("60120.00")
    ci.items[1]["qty"] = _x(Decimal("8600"), "8,600")
    _ci_arithmetic(ci)
    assert ci.items[1]["qty"].status == "UNKNOWN" and ci.fields["total_amount"].status == "UNKNOWN"
    assert ci.items[0]["qty"].value == Decimal("12000")


# ── 3. 신뢰도 ────────────────────────────────────────
def test_c05_low_score_word_drops_value(extractions):
    """'100%' 단어 점수 0.8926 < 0.90 → CI 품명은 확인 불가(줄 점수는 0.99라도)."""
    it = extractions["C05"].docs["CI"].items[0]
    assert it["desc"].status == "UNKNOWN" and "0.8926" in it["desc"].note
    assert it["hs"].value == "6109.10" and it["qty"].value == Decimal("12000")
