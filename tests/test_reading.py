"""새 5단계: 에이전트 판독(설계 3-1-6). 판독 형식 검사·저장·재사용·값 변환의 예외 처리."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from manifest_builder import cli
from manifest_builder.extract import reading as R
from manifest_builder.extract.pipeline import extract_case

from .conftest import CASE_DIRS

C05 = next(d for d in CASE_DIRS if d.name[:3] == "C05")
C01 = next(d for d in CASE_DIRS if d.name[:3] == "C01")
HBL_PDF = next(C05.glob("*_HBL_*.pdf"))
W, H = Decimal("612"), Decimal("792")


def _stored(pdf: Path) -> dict:
    import hashlib
    rec = R.load_reading(hashlib.sha256(pdf.read_bytes()).hexdigest())
    assert rec is not None, f"{pdf.name}: readings/에 판독 없음"
    return rec


@pytest.fixture()
def hbl_rec():
    return copy.deepcopy(_stored(HBL_PDF))


def test_stored_readings_pass_validation():
    for p in sorted(R.READINGS_DIR.glob("*.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        assert rec["key"] == p.stem and rec["reading_version"] == R.READING_VERSION and rec["reader"]
        assert R.validate(rec["reading"], rec["doc_type"]) == [], p.name


def test_validate_rejects_bad_shapes(hbl_rec):
    rd = hbl_rec["reading"]
    assert R.validate(rd, "CI")                                  # 파일명 서류 종류와 다름
    bad = copy.deepcopy(rd)
    del bad["fields"]["bl_no"]
    assert any("bl_no: 키 없음" in e for e in R.validate(bad, "HBL"))
    bad = copy.deepcopy(rd)
    bad["fields"]["bl_no"]["bbox"] = [10, 10, 5, 20]
    assert any("bbox" in e for e in R.validate(bad, "HBL"))
    bad = copy.deepcopy(rd)
    bad["fields"]["bl_no"] = {"text": "", "status": "READ", "bbox": [1, 1, 2, 2]}
    assert any("READ인데 text 없음" in e for e in R.validate(bad, "HBL"))
    bad = copy.deepcopy(rd)
    bad["fields"]["made_up"] = {"text": "X", "status": "READ", "bbox": [1, 1, 2, 2]}
    assert any("지침에 없는 키" in e for e in R.validate(bad, "HBL"))


def test_save_rejects_and_keys_by_hash_and_version(tmp_path, hbl_rec):
    with pytest.raises(R.ReadingError, match="형식 오류"):
        R.save_reading(HBL_PDF, hbl_rec["sha256"], "PL", hbl_rec["reading"], "m", tmp_path)
    with pytest.raises(R.ReadingError, match="판독자"):
        R.save_reading(HBL_PDF, hbl_rec["sha256"], "HBL", hbl_rec["reading"], " ", tmp_path)
    p = R.save_reading(HBL_PDF, hbl_rec["sha256"], "HBL", hbl_rec["reading"], "m", tmp_path)
    assert p.name == f"{hbl_rec['sha256'][:16]}-r{R.READING_VERSION}.json"
    assert R.load_reading(hbl_rec["sha256"], tmp_path)["reader"] == "m"
    other = "0" * 64
    assert R.load_reading(other, tmp_path) is None              # 다른 파일의 판독은 쓰지 않음
    # 같은 앞 16자라도 전체 해시가 다르면 거부
    (tmp_path / f"{other[:16]}-r{R.READING_VERSION}.json").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    assert R.load_reading(other, tmp_path) is None


def test_old_instruction_version_means_read_again(tmp_path, monkeypatch, hbl_rec):
    for pdf in C05.glob("*.pdf"):
        rec = _stored(pdf)
        R.save_reading(pdf, rec["sha256"], rec["doc_type"], rec["reading"], rec["reader"], tmp_path)
    assert not extract_case(C05, tmp_path).needs_reading
    monkeypatch.setattr(R, "READING_VERSION", R.READING_VERSION + 1)
    ext = extract_case(C05, tmp_path)
    assert len(ext.needs_reading) == 3 and not ext.docs


def test_missing_reading_stops_before_judgement(tmp_path):
    ext = extract_case(C05, tmp_path)
    assert [t.reason for t in ext.needs_reading] == ["스캔본"] * 3 and ext.transport is None


def test_unreadable_and_bad_numbers_become_unknown(hbl_rec):
    f = hbl_rec["reading"]["fields"]
    f["gross_weight"]["text"] = "4.580,000"                     # 형식이 다른 숫자: 고쳐 읽지 않음
    f["packages_count"]["status"] = "UNREADABLE"
    f["bl_no"]["text"] = "MLLSGN2612-O314"                      # 판독 그대로 받음(서류 대조·규칙이 잡을 일)
    doc = R.to_doc(hbl_rec, HBL_PDF, W, H, False)
    gw, pk = doc.fields["gross_weight_kg"], doc.fields["packages"]
    assert gw.status == "UNKNOWN" and gw.value is None and "숫자 형식" in gw.note
    assert pk.status == "UNKNOWN" and "판독 불가" in pk.note
    assert doc.fields["house_no"].value == "MLLSGN2612-O314"


@pytest.mark.parametrize("text,kind,ok", [("4,580.000", "MEASURE", True), ("4580", "MEASURE", True), ("45,80.0", "MEASURE", False),
                                          ("450", "COUNT", True), ("450.0", "COUNT", False), ("60,120.00", "AMOUNT", True),
                                          ("60,120.0", "AMOUNT", False), ("8.6000", "PRICE", True), ("8.6", "PRICE", False)])
def test_number_formats(text, kind, ok):
    import re
    assert bool(re.fullmatch(R.FORMATS[kind][0], text)) is ok


def test_reading_of_text_pdf_is_grounded_against_text_layer(tmp_path, monkeypatch):
    """처음 보는 양식의 텍스트 PDF도 판독 경로. 이때 판독 값은 텍스트 레이어와 대조해 지어낸 값을 막는다."""
    from manifest_builder.extract import pipeline as P
    from manifest_builder.extract.forms import UnknownForm

    def unknown(_pdf):
        raise UnknownForm("test")

    monkeypatch.setattr(P, "parse_document", unknown)
    ext = extract_case(C01, tmp_path)
    assert {t.reason for t in ext.needs_reading} == {"처음 보는 양식"}
    pdf = next(C01.glob("*_HBL_*.pdf"))
    t = next(t for t in ext.needs_reading if t.file == pdf.name)
    rd = copy.deepcopy(_stored(HBL_PDF)["reading"])            # C05 판독을 C01 파일에 넣으면 값이 텍스트 레이어에 없음
    R.save_reading(pdf, t.sha256, "HBL", rd, "test", tmp_path)
    doc = extract_case(C01, tmp_path).docs["HBL"]
    assert doc.reader and doc.fields["house_no"].status == "UNKNOWN" and "근거 검사 실패" in doc.fields["house_no"].note


def test_cli_submit_reading(tmp_path, monkeypatch, capsys, hbl_rec):
    monkeypatch.setattr(R, "READINGS_DIR", tmp_path / "readings")
    j = tmp_path / "a.json"
    j.write_text("{not json", encoding="utf-8")
    assert cli.main(["submit-reading", str(HBL_PDF), str(j), "--reader", "m"]) == 1
    j.write_text(json.dumps(hbl_rec["reading"]), encoding="utf-8")
    assert cli.main(["submit-reading", str(next(C05.glob("*_PL_*.pdf"))), str(j), "--reader", "m"]) == 1
    assert cli.main(["submit-reading", str(HBL_PDF), str(j), "--reader", "m"]) == 0
    assert (tmp_path / "readings" / f"{hbl_rec['sha256'][:16]}-r{R.READING_VERSION}.json").exists()
