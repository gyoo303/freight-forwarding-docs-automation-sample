"""4단계: 텍스트 PDF 양식 파서(설계 3-1, 3-1-2). 목표 = 정답지와 100% 일치(C01~C04)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from manifest_builder.extract.evaluate import NOT_ON_DOC, compare_case
from manifest_builder.extract.hydrate import build_graph
from manifest_builder.extract.pipeline import extract_case
from manifest_builder.extract.values import flight_date, parse_doc_date, port_code, verify_grounding
from manifest_builder.knowledge.apply import apply_knowledge
from manifest_builder.knowledge.compiler import compile_knowledge

from .conftest import CASE_DIRS

TEXT_CASES = [d for d in CASE_DIRS if d.name[:3] in ("C01", "C02", "C03", "C04")]
SCAN_CASE = next(d for d in CASE_DIRS if d.name[:3] == "C05")
# 스캔본 시험 세트(3-1-6): C01~C04를 스캔본처럼 만든 것(tools/make_scans.py) + C05 변형본(기울기·흐림·잡티)
SCANNED = sorted((Path(__file__).parent / "fixtures" / "scanned").iterdir())
EXPECTED_HITS = yaml.safe_load((Path(__file__).parent / "expected" / "knowledge_hits.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case_dir", TEXT_CASES, ids=lambda d: d.name[:3])
def test_matches_answer_key(extractions, case_dir):
    checks = compare_case(case_dir, extractions[case_dir.name[:3]])
    bad = [c for c in checks if c.status in ("MISMATCH", "MISSING")]
    assert not bad, bad
    assert sum(c.status == "MATCH" for c in checks) >= 40


def test_not_on_doc_list_is_closed():
    # 정답지 비교에서 빼는 항목은 이 목록뿐(목록을 늘리면 테스트도 같이 고쳐야 함)
    assert set(NOT_ON_DOC) == {("*", "transport_doc.eta"), ("HAWB", "transport_doc.package_unit"),
                               ("HAWB", "transport_doc.measurement_cbm"), ("*", "dangerous_goods")}


def test_scanned_case_read_by_agent(extractions):
    """새 5단계: C05 스캔본은 저장된 에이전트 판독(readings/)으로 읽고 정답지와 전부 일치."""
    c05 = extractions["C05"]
    assert not c05.needs_reading and not c05.errors and len(c05.read_docs) == 3
    assert all(d.reader.startswith("agent_reading r1 ") and not d.has_text_layer for d in c05.docs.values())
    checks = compare_case(SCAN_CASE, c05)
    assert [c for c in checks if c.status in ("MISMATCH", "MISSING")] == []


@pytest.mark.parametrize("case_dir", SCANNED, ids=lambda d: d.name[:3] + ("D" if "DEGRADED" in d.name else "S"))
def test_scanned_fixtures_match_answer_key(case_dir):
    """스캔본 시험 세트: 틀린 값 0. 블라인드 판독(서류 1장당 판독 1회, 지침 v1)."""
    ext = extract_case(case_dir)
    assert not ext.needs_reading and not ext.errors and len(ext.read_docs) == 3
    checks = compare_case(case_dir, ext)
    assert [c for c in checks if c.status == "MISMATCH"] == []
    assert [c for c in checks if c.status == "MISSING"] == []


def test_every_value_is_grounded(extractions):
    for cid, ext in extractions.items():
        for doc in ext.docs.values():
            values = list(doc.fields.items()) + [(k, v) for it in doc.items for k, v in it.items()] + \
                     [(k, v) for c in doc.containers for k, v in c.items()]
            for k, v in values:
                if doc.reader and v.status == "UNKNOWN":    # 판독에서 확인 불가로 둔 값은 사유가 있어야 함
                    assert v.note, (cid, doc.doc_type, k, v)
                    continue
                assert v.status in ("EXTRACTED", "DERIVED", "ABSENT"), (cid, doc.doc_type, k, v)
                if v.status in ("EXTRACTED", "DERIVED"):
                    assert v.quote and v.page == 1, (cid, doc.doc_type, k)


def test_extraction_is_deterministic():
    d = TEXT_CASES[0]
    assert repr(extract_case(d)) == repr(extract_case(d))


def test_transshipment_c02(extractions):
    assert extractions["C02"].transport.value("transshipment") == ["SGSIN"]
    assert extractions["C01"].transport.fields["transshipment"].status == "ABSENT"


def test_hawb_specifics(extractions):
    t = extractions["C03"].transport
    assert t.value("master_no") == "999-87654321"          # '999-8765 4321' 공백 제거
    assert t.value("on_board_date") == date(2026, 12, 12)   # '12DEC' + 발행일 연도
    assert t.fields["measurement_cbm"].status == "ABSENT"   # VOL 0.534 M3를 용적으로 쓰지 않음
    assert t.value("gross_weight_kg") == Decimal("86.5")


@pytest.mark.parametrize("case_dir", TEXT_CASES, ids=lambda d: d.name[:3])
def test_graph_from_pdf_gives_same_knowledge_hits(ont, extractions, case_dir):
    kb = compile_knowledge(ontology=ont)
    g = build_graph(case_dir, extractions[case_dir.name[:3]], ont)
    rep = apply_knowledge(g, kb, EXPECTED_HITS["as_of"])
    cid = case_dir.name[:3]
    want = {**EXPECTED_HITS["cases"][cid], **(EXPECTED_HITS.get("pdf_only") or {}).get(cid, {})}
    assert {h.dk_id: [h.effect, h.severity] for h in rep.hits} == want
    # 서류에서 읽은 값(EXTRACTED)은 모두 근거(Evidence)가 있다(KPI 근거 충족률)
    for fv in g.nodes("FieldValue"):
        if fv.status == "EXTRACTED":
            assert g.targets(fv, "SUPPORTED_BY"), fv.key


def test_graph_transshipment_link(ont, extractions):
    g = build_graph(CASE_DIRS[1], extractions["C02"], ont)
    edges = g.edges("TRANSSHIPPED_AT")
    assert [(e.prop("seq"), g.get(e.target).key) for e in edges] == [(1, "UNLOC:SGSIN")]


# ── 단위 ─────────────────────────────────────────────
def test_grounding_rejects_invented_or_mismatched_quote():
    page = "Gross weight\n7,260.000\nKGS\nPort of loading SHANGHAI, CHINA"
    assert verify_grounding("7,260.000 KGS", Decimal("7260"), page) is None
    assert verify_grounding("6,260.000 KGS", Decimal("6260"), page) == "QUOTE_NOT_FOUND"
    assert verify_grounding("7,260.000 KGS", Decimal("6260"), page) == "VALUE_QUOTE_MISMATCH"
    assert verify_grounding("shanghai,   china", "SHANGHAI, CHINA", page) is None   # 대소문자·공백 정규화만


def test_port_code_uses_location_resolver():
    # 상세 표기 변형은 tests/test_locations.py
    assert port_code("SHANGHAI, CHINA", "SEA") == "CNSHA"
    assert port_code("SHANGAI, CHINA", "SEA") is None         # 오타는 추측하지 않음
    assert port_code("FRANKFURT (FRA)", "AIR") == "FRA"


def test_dates():
    assert parse_doc_date("DATE: DEC 08. 2026") == date(2026, 12, 8)
    assert parse_doc_date("08/12/2026") is None
    assert flight_date("12DEC", date(2026, 12, 11)) == date(2026, 12, 12)
    assert flight_date("02JAN", date(2026, 12, 30)) == date(2027, 1, 2)   # 해 넘김


def test_air_codes_must_be_known_airports():
    assert port_code("ZZZ", "AIR") is None                # 공항·도시 코드 목록 밖
    assert port_code("XYZ (QQQ)", "AIR") is None
    assert port_code("ICN", "AIR") == "ICN"


def test_unknown_location_code_does_not_crash(ont, extractions):
    # 버그 수정: 참조 목록에 없는 공항·항구 코드가 들어와도 그래프 생성이 멈추지 않고 연결만 만들지 않는다
    import copy
    from dataclasses import replace
    ext = copy.deepcopy(extractions["C03"])
    t = ext.transport
    t.fields["port_of_loading"] = replace(t.fields["port_of_loading"], value="ZZZ")
    g = build_graph(CASE_DIRS[2], ext, ont)
    s = next(g.nodes("Shipment"))
    assert g.target(s, "LOADED_AT") is None and g.target(s, "DISCHARGED_AT").key == "IATA:ICN"
    ext2 = copy.deepcopy(extractions["C02"])
    ext2.transport.fields["transshipment"] = replace(ext2.transport.fields["transshipment"], value=["XXZZZ"])
    g2 = build_graph(CASE_DIRS[1], ext2, ont)
    assert g2.edges("TRANSSHIPPED_AT") == []
