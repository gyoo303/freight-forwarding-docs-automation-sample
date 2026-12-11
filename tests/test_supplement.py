"""보충 판독(D-2026-12-10-77)과 기울어진 도장 글자 분리(D-2026-12-10-78).

- C07: 선적 도장(기울어진 글자)이 'FREIGHT COLLECT' 줄과 겹친 텍스트 PDF. 양식 파서가 도장을 따로 읽어야 함(판독 불필요)
- C08: 수취식 B/L(발행 12-09) + 선적 도장이 이미지(텍스트 레이어에 없음). 양식 파서가 적재일을 못 읽음 → 보충 판독으로 채움
"""

from __future__ import annotations

import copy
import hashlib
from datetime import date
from pathlib import Path

import pytest

from manifest_builder.actions.workflow import ReadingNeeded, run_case
from manifest_builder.extract import reading as R
from manifest_builder.extract.evaluate import compare_case, summarize
from manifest_builder.extract.layout import load_pdf
from manifest_builder.extract.pipeline import (
    SUPPLEMENT_FIELDS,
    extract_case,
    missing_fields,
)

from .conftest import CASE_DIRS

FIX = Path(__file__).parent / "fixtures" / "supplement"
C07 = next(FIX.glob("C07_*"))
C08 = next(FIX.glob("C08_*"))
C08_HBL = next(C08.glob("*_HBL_*.pdf"))


def _c08_reading() -> dict:
    rec = R.load_reading(hashlib.sha256(C08_HBL.read_bytes()).hexdigest())
    assert rec is not None, "readings/에 C08 HBL 판독 없음"
    return copy.deepcopy(rec["reading"])


# ── 도장 글자 분리(양식 파서) ─────────────────────────
def test_rotated_stamp_is_kept_out_of_cell_text():
    pdf = load_pdf(next(C07.glob("*_HBL_*.pdf")))
    cell = next(c for c in pdf.pages[0].cells() if "FREIGHT COLLECT" in c.lines)
    assert cell.stamps == ("SHIPPED ON BOARD", "DEC 10. 2026")
    assert not any("ON BOARD" in ln for ln in cell.lines)


def test_c07_parser_reads_stamp_date_without_reading(tmp_path):
    ext = extract_case(C07, tmp_path)               # 빈 판독 폴더: 판독 없이 끝나야 함
    assert not ext.needs_reading
    hbl = ext.docs["HBL"]
    assert hbl.fields["on_board_date"].value == date(2026, 12, 10) and hbl.fields["on_board_date"].status == "EXTRACTED"
    assert "ON BOARD" not in hbl.fields["description"].value and not hbl.supplement
    s = summarize(compare_case(C07, ext))
    assert s["MISMATCH"] == 0 and s["MISSING"] == 0


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda p: p.name[:3])
def test_existing_samples_need_no_supplement(case):
    ext = extract_case(case)
    assert all(not missing_fields(d) for d in ext.docs.values())
    assert not ext.supplemented


# ── 보충 판독 ─────────────────────────────────────────
def test_supplement_requested_when_parser_misses_required_value(tmp_path, monkeypatch):
    from manifest_builder.actions import workflow as W

    ext = extract_case(C08, tmp_path)               # 빈 판독 폴더
    assert [(t.doc_type, t.reason) for t in ext.needs_reading] == [("HBL", "보충 판독(양식 파서가 못 읽은 값: on_board_date)")]
    assert "HBL" not in ext.docs and {"CI", "PL"} <= set(ext.docs)
    monkeypatch.setattr(W, "extract_case", lambda d: extract_case(d, tmp_path))
    with pytest.raises(ReadingNeeded, match="보충 판독"):     # 판단 전에 멈춤
        run_case(C08, date(2026, 12, 11), tmp_path / "runs")


def test_supplement_fills_only_missing_fields():
    ext = extract_case(C08)
    hbl = ext.docs["HBL"]
    obd = hbl.fields["on_board_date"]
    assert obd.value == date(2026, 12, 10) and obd.status == "EXTRACTED"
    assert obd.note.startswith("[보충 판독] 양식 파서가 못 읽음") and "텍스트 레이어에 없는 값" in obd.note
    assert set(hbl.supplement) == {"on_board_date"} and hbl.supplement["on_board_date"].startswith("agent_reading r1 ")
    assert hbl.reader == "" and hbl.form_id == "HBL_B"           # 서류는 여전히 양식 파서 결과
    assert ext.supplemented == {"HBL": ["on_board_date"]} and not ext.read_docs
    s = summarize(compare_case(C08, ext))
    assert s["MISMATCH"] == 0 and s["MISSING"] == 0


def test_parser_value_wins_and_disagreement_is_recorded(tmp_path):
    rd = _c08_reading()
    rd["fields"]["gross_weight"]["text"] = "9,921.000"            # 판독이 파서와 다르게 읽은 경우
    R.save_reading(C08_HBL, hashlib.sha256(C08_HBL.read_bytes()).hexdigest(), "HBL", rd, "test-model", tmp_path)
    hbl = extract_case(C08, tmp_path).docs["HBL"]
    assert str(hbl.fields["gross_weight_kg"].value) == "9912.000"   # 파서 값 그대로
    assert hbl.disagreements["gross_weight_kg"][:2] == ("9912.000", "9921.000")


def test_reading_that_cannot_fill_leaves_unknown(tmp_path):
    rd = _c08_reading()
    rd["fields"]["on_board_date"] = {"status": "UNREADABLE", "text": "", "bbox": [400, 480, 600, 540]}
    R.save_reading(C08_HBL, hashlib.sha256(C08_HBL.read_bytes()).hexdigest(), "HBL", rd, "test-model", tmp_path)
    hbl = extract_case(C08, tmp_path).docs["HBL"]
    assert hbl.fields["on_board_date"].status == "UNKNOWN" and not hbl.supplement


def test_supplement_can_be_turned_off(tmp_path, monkeypatch):
    monkeypatch.setenv("MANIFEST_SUPPLEMENT_READING", "false")
    ext = extract_case(C08, tmp_path)
    assert not ext.needs_reading and ext.docs["HBL"].fields["on_board_date"].status == "UNKNOWN"


def test_supplement_fields_exist_in_parser_output():
    """대상 칸 이름이 실제 파서 출력 키와 같아야 함(오타면 보충 판독이 조용히 꺼짐)."""
    ext = extract_case(C08)
    for dt, doc in ext.docs.items():
        assert set(SUPPLEMENT_FIELDS[dt]) <= set(doc.fields), dt


# ── 실행 결과(그래프·적하목록·리포트) ─────────────────
def test_c08_run_marks_ai_supplement(tmp_path):
    cr = run_case(C08, date(2026, 12, 11), tmp_path)
    assert not [f for f in cr.result.findings if f.source == "R-SPEC-01" and f.is_issue and "출항일자" in f.message]
    cell = cr.entry.cell("loaded_on")
    assert cell.value == "261210" and cell.origin.endswith("(AI 보충 판독)")
    assert "on_board_date" in cr.entry.info["supplemented"] and "disagreements" not in cr.entry.info
    att = [(a.attempt_no, str(getattr(a.method, "value", a.method)), a.grounded)
           for fv in cr.graph.nodes("FieldValue") for a in cr.graph.targets(fv, "HAS_ATTEMPT")]
    assert sorted(att) == [(1, "FORM_PARSER", False), (2, "LLM", True)]
    md = (cr.run_dir / "report.md").read_text(encoding="utf-8")
    assert "AI 보충 판독(" in md and "evidence/HBL_on_board_date.png" in md
    assert (cr.run_dir / "evidence" / "HBL_on_board_date.png").exists()


def test_c07_run_catches_planted_errors_only(tmp_path):
    cr = run_case(C07, date(2026, 12, 11), tmp_path)
    issues = {(f.source, f.severity) for f in cr.result.findings if f.is_issue}
    assert ("R-ID-CNTR-01", "ERROR") in issues and ("R-PARTY-01", "WARN") in issues
    assert not [f for f in cr.result.findings if f.source == "R-SPEC-01" and f.is_issue and f.severity == "ERROR"]
    assert cr.entry.cell("loaded_on").value == "261210" and "AI" not in cr.entry.cell("loaded_on").origin
