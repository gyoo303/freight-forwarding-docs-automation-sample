"""6단계: 법정 규칙 13개 판단 + 사내 카드 결과 합치기(설계 3-2, 4-1)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from manifest_builder.extract.hydrate import build_graph
from manifest_builder.knowledge.compiler import compile_knowledge
from manifest_builder.rules import checks as C
from manifest_builder.rules.engine import FindingError, RuleContext, run_validation, record_findings
from manifest_builder.rules.impl import field_specs
from manifest_builder.rules.legal import load_legal_records
from manifest_builder.rules.registry import load_registry

from .conftest import CASE_DIRS, build_case_graph

EXP = yaml.safe_load((Path(__file__).parent / "expected" / "findings.yaml").read_text(encoding="utf-8"))
AS_OF = date.fromisoformat(EXP["as_of"])
PDF_CASES = ["C01", "C02", "C03", "C04", "C05"]   # 모두 서류 PDF 추출 그래프(C05는 스캔본, 에이전트 판독)
DIRS = {d.name[:3]: d for d in CASE_DIRS}


@pytest.fixture(scope="module")
def kb(ont):
    return compile_knowledge(ontology=ont)


@pytest.fixture(scope="module")
def reg(ont):
    return load_registry(ontology=ont)


@pytest.fixture(scope="module")
def results(ont, kb, reg, extractions):
    """케이스별 판단 결과: 서류 PDF 추출 그래프(C05는 에이전트 판독)."""
    out = {}
    for c, d in DIRS.items():
        g = build_graph(d, extractions[c]) if c in PDF_CASES else build_case_graph(ont, d)
        out[c] = run_validation(g, kb, AS_OF, reg)
    return out


def _issues(res):
    return {k: [list(x) for x in v] for k, v in res.issues().items()}


# ── 등록·카탈로그 ───────────────────────────────────
def test_all_thirteen_rules_implemented(reg):
    assert reg.unimplemented() == []


# ── 기대 결과 ───────────────────────────────────────
@pytest.mark.parametrize("case", sorted(DIRS))
def test_findings_match_expected(results, case):
    assert _issues(results[case]) == EXP["cases"][case]


@pytest.mark.parametrize("case", sorted(DIRS))
def test_planted_errors_detected_by_law_rules(results, case):
    """5/5: 샘플에 심은 오류는 법정 규칙만으로 잡힌다(카드 없이도)."""
    want = set(EXP["planted"][case])
    got = {f.source for f in results[case].findings if f.kind == "RULE" and f.outcome == "VIOLATION" and f.severity != "INFO"}
    assert got == want


def test_no_false_alarm_on_clean_case(results):
    """오탐 0(결정 C): 오류 없는 C05에서 WARN·ERROR 0건. C03 수하인 마침표 차이도 경고 없음."""
    assert [f for f in results["C05"].findings if f.severity in ("WARN", "ERROR")] == []
    assert not [f for f in results["C03"].findings if f.source == "R-PARTY-01" and f.outcome == "VIOLATION"]


@pytest.mark.parametrize("case", PDF_CASES)
def test_answer_key_graph_gives_same_result(ont, kb, reg, results, case):
    """PDF 그래프와 정답지 그래프의 판단 결과가 같다(정답지에 칸이 없는 정보는 제외)."""
    ak = run_validation(build_case_graph(ont, DIRS[case]), kb, AS_OF, reg)
    omit = set(EXP["answer_key_omits"].get(case, []))
    pdf = {k: v for k, v in _issues(results[case]).items() if k not in omit}
    assert _issues(ak) == pdf


@pytest.mark.parametrize("case", sorted(DIRS))
def test_submit_deadline_warning_basis(results, case):
    warn = [d for d in results[case].deadlines if d.kind == "SUBMIT" and d.warning_basis]
    assert len(warn) == 1 and warn[0].due.isoformat() == EXP["deadlines"][case]


def test_deadline_passes_after_due(ont, kb, reg, extractions):
    """기한 경과 → WARN(결정 A). C01 기한 12-11, 기준일 12-12."""
    res = run_validation(build_graph(DIRS["C01"], extractions["C01"]), kb, date(2026, 12, 12), reg)
    (f,) = [f for f in res.findings if f.source == "R-DL-SEA-01"]
    assert (f.outcome, f.severity) == ("VIOLATION", "WARN")


def test_every_finding_cites_snapshot(results):
    recs = load_legal_records()
    for r in results.values():
        for f in r.findings:
            if f.kind == "RULE":
                assert f.cites and all(c in recs for c in f.cites)


def test_planted_findings_quote_documents(results):
    """PDF 케이스의 심은 오류 Finding은 서류 원문 인용을 가진다(근거 추적)."""
    for case in PDF_CASES:
        for f in results[case].findings:
            if f.source in EXP["planted"][case] and f.outcome == "VIOLATION":
                assert f.evidence, (case, f.source)


# ── 결정론 ─────────────────────────────────────────
def test_hundred_runs_same_hash(ont, kb, reg, extractions):
    g = build_graph(DIRS["C04"], extractions["C04"])
    first = run_validation(g, kb, AS_OF, reg).result_hash
    assert all(run_validation(g, kb, AS_OF, reg).result_hash == first for _ in range(100))


def test_result_hash_differs_by_case(results):
    assert len({r.result_hash for r in results.values()}) == len(results)


# ── 근거 강제·심각도 ─────────────────────────────────
def test_finding_requires_catalog_rule_and_cap(ont, kb, reg, case_graphs):
    ctx = RuleContext(case_graphs["C05"], kb, AS_OF, reg)
    with pytest.raises(FindingError, match="카탈로그에 없는"):
        ctx.finding("R-XX-99", "VIOLATION", "x")
    with pytest.raises(FindingError, match="높은"):
        ctx.finding("R-DESC-01", "VIOLATION", "x", severity="ERROR")   # 카탈로그 WARN
    with pytest.raises(FindingError, match="outcome"):
        ctx.finding("R-WT-01", "MAYBE", "x")


def test_missing_cite_in_snapshot_is_rejected(ont, kb, reg, case_graphs):
    ctx = RuleContext(case_graphs["C05"], kb, AS_OF, reg)
    ctx.records = {k: v for k, v in ctx.records.items() if not k.startswith("KCS-2026-53:art13")}
    with pytest.raises(FindingError, match="스냅샷에 없음"):
        ctx.finding("R-WT-01", "SATISFIED", "x")


def test_cards_cannot_lower_law_findings(results):
    """카드는 Finding을 더할 뿐. 법정 Finding의 심각도는 카드가 있어도 그대로(C01 R-WT-01 ERROR, 카드 WARN)."""
    c01 = {f.source: f for f in results["C01"].findings if f.outcome == "VIOLATION"}
    assert c01["R-WT-01"].severity == "ERROR" and c01["DK-WT-001"].severity == "WARN"
    assert results["C01"].overall_severity == "ERROR"


def test_dg_policy_requires_review(results):
    assert results["C04"].needs_review and any(a["dk_id"] == "DK-DG-002" and a["enforce"] for a in results["C04"].approvals)
    # C05: 판독으로 CI 품명을 읽어 리튬 여부 판단 가능 → 사람 확인 불필요(D-2026-12-10-57 대체)
    assert not results["C05"].needs_review


def test_record_findings_into_graph(ont, kb, reg, extractions):
    g = build_graph(DIRS["C04"], extractions["C04"])
    res = run_validation(g, kb, AS_OF, reg)
    record_findings(g, res, kb, reg)
    (s,) = list(g.nodes("Shipment"))
    fs = g.targets(s, "HAS_FINDING")
    assert len(fs) == len(res.findings) and len(g.targets(s, "HAS_DEADLINE")) == len(res.deadlines)
    sgc = [f for f in fs if f.rule_id == "R-SGC-01"]
    assert sgc and g.target(sgc[0], "VIOLATES").rule_id == "R-SGC-01"
    with pytest.raises(FindingError, match="이미"):
        record_findings(g, res, kb, reg)


# ── 순수 함수 ───────────────────────────────────────
@pytest.mark.parametrize("no,ok", [("999-87654321", False), ("999-87654324", True), ("180-12345675", True), ("12-3", False)])
def test_awb_check_digit(no, ok):
    assert C.validate_awb_no(no)[0] is ok


@pytest.mark.parametrize("no,ok", [("HGLU4812069", True), ("ECSU2077145", True), ("YSLU3309180", True), ("PORU5618429", True),
                                   ("CSQU3054383", True), ("CSQU3054384", False), ("HGLU481206", False)])
def test_container_check_digit(no, ok):
    assert C.validate_container_no(no)[0] is ok


def test_weight_ratio_is_decimal_and_boundary():
    assert C.weight_diff_ratio(Decimal("1100"), Decimal("1000")) == Decimal("0.1")   # 정확히 10%는 허용 범위
    assert C.pct(C.weight_diff_ratio(Decimal("7260"), Decimal("6260"))) == "16.0%"


@pytest.mark.parametrize("marks,n", [("DAON SEOUL C/NO. 1-186 MADE IN CHINA", 186), ("KUMSUNG BUSAN CASE NO. 1-14", 14),
                                     ("NO MARKS", None), ("C/NO. 1-5 C/NO. 6-10", None), (None, None)])
def test_marks_range(marks, n):
    assert C.marks_count(marks)[0] == n


def test_special_goods_code():
    sig = C.dg_signals([("CI", "LITHIUM-ION BATTERY PACK UN3480"), ("PL", "UN3480 CLASS 9")])
    assert C.special_goods_code(sig)[0] == "9"
    assert C.special_goods_code([])[0] == "NO"
    assert C.special_goods_code(C.dg_signals([("CI", "UN9999 SOMETHING")]))[0] is None   # 등급 모름 → 판단 불가


def test_region_and_deadlines():
    assert C.region_of("SEA", "CN")[0] == "NEAR" and C.region_of("SEA", "VN")[0] == "DEFAULT"
    assert C.region_of("AIR", "VN")[0] == "NEAR"
    assert C.region_of("SEA", "RU")[0] is None          # 러시아: 사람 확인
    assert C.region_of("SEA", None)[0] is None
    d = C.submit_deadlines("SEA", "DEFAULT", date(2026, 12, 6), date(2026, 12, 13))
    assert [(x.due, x.warning_basis) for x in d] == [(date(2026, 12, 5), False), (date(2026, 12, 12), True)]
    assert C.correction_deadline("SEA", date(2026, 12, 11)) == date(2027, 2, 9)


def test_spec_quotes_exist_in_snapshot():
    recs = load_legal_records()
    for form, spec in field_specs().items():
        text = recs[spec["cite"]].text
        for it in spec["columns"]:
            assert it["quote"] in text, (form, it["quote"])


def test_spec_length_counts_digits_only_for_numbers():
    assert C.spec_length(Decimal("7260.000"), "N..") == 7 and C.spec_length("AB C", "AN..") == 4


SCANNED = sorted((Path(__file__).parent / "fixtures" / "scanned").iterdir())


@pytest.mark.parametrize("case_dir", SCANNED, ids=lambda d: d.name[:3] + ("D" if "DEGRADED" in d.name else "S"))
def test_scanned_cases_give_same_findings(kb, reg, case_dir):
    """스캔본(판독 경로)도 텍스트 PDF와 같은 판단: 심은 오류 5/5, 오탐 0(C02 12 대 14는 판단 불가로 숨지 않고 위반)."""
    from manifest_builder.extract.pipeline import extract_case

    case = case_dir.name[:3]
    res = run_validation(build_graph(case_dir, extract_case(case_dir)), kb, AS_OF, reg)
    assert _issues(res) == {k: v for k, v in EXP["cases"][case].items()}
    viol = {f.source for f in res.findings if f.outcome == "VIOLATION"}
    assert set(EXP["planted"][case]) <= viol
