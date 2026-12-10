"""3단계: 지식 카드 파서·컴파일러·조건식 해석기(설계 3-6, _SCHEMA.md)."""

from __future__ import annotations

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from manifest_builder.knowledge.apply import CaseContext, apply_knowledge, normalize_party
from manifest_builder.knowledge.cards import KNOWLEDGE_DIR
from manifest_builder.knowledge.compiler import KnowledgeError, compile_knowledge
from manifest_builder.knowledge.expr import FIELDS, UNKNOWN, ExprError, compile_expr

EXPECTED = yaml.safe_load((Path(__file__).parent / "expected" / "knowledge_hits.yaml").read_text(encoding="utf-8"))
AS_OF = EXPECTED["as_of"]


@pytest.fixture(scope="module")
def kb(ont):
    return compile_knowledge(ontology=ont)


# ── 컴파일 ───────────────────────────────────────────
def test_twelve_cards_compile(kb):
    status = [c.status for c in kb.ordered()]
    assert len(kb.cards) == 15   # 7단계 DK-PTY-002(줄여 쓰기 약어표) 추가
    assert (status.count("active"), status.count("experimental"), status.count("draft")) == (12, 2, 1)


def test_example_approvers_are_warned_not_rejected(kb):
    # 결정 D-2026-12-10-15: 예시 승인자는 통과시키되 경고
    example = [w for w in kb.warnings if "예시" in w.message]
    practice = [w for w in kb.warnings if "관행 코드" in w.message]   # DK-LOC-001: CNSHA·CNNGB는 공식 목록상 공항
    assert len(example) == 12 and len(practice) == 2 and len(kb.warnings) == 14


def test_knowledge_hash_is_stable(ont, kb):
    assert compile_knowledge(ontology=ont).knowledge_hash == kb.knowledge_hash


def test_index_lists_every_card(kb):
    index = (KNOWLEDGE_DIR / "INDEX.md").read_text(encoding="utf-8")
    for c in kb.ordered():
        assert f"| {c.dk_id} |" in index and f"| {c.status} |" in index.split(f"| {c.dk_id} |")[1].split("\n")[0]


def test_fields_exist_in_ontology(ont):
    for path, (types, prop) in FIELDS.items():
        assert all(prop in ont.objects[t].properties for t in types), path


# 망가뜨린 카드 → 컴파일 거부(카드 ID와 파일:줄이 메시지에 나와야 함)
BROKEN = [
    ("weight.md", "status: active", "status: active\nsuppress: true", "DK-WT-001", "규격에 없는 키"),
    ("weight.md", "approved_by: (예시) 수입팀장\n", "", "DK-WT-001", "approved_by"),
    ("weight.md", "severity: WARN", "severity: LOW", "DK-WT-001", "INFO/WARN/ERROR"),
    ("weight.md", "> 0.05", "> __import__('os')", "DK-WT-001", "허용되지 않은 함수"),
    ("weight.md", "packing_list.gross_kg)", "packing_list.net_weight)", "DK-WT-001", "사용할 수 없는 필드"),
    ("weight.md", "refines: [R-WT-01]", "refines: [R-WT-99]", "DK-WT-001", "없는 법정 규칙"),
    ("weight.md", "id: DK-WT-001", "id: DK-WT-009", "DK-WT-009", "제목 줄 ID"),
    ("weight.md", "  mode: [SEA, AIR]", "  mode: [SEA, RAIL]", "DK-WT-001", "없는 값"),
    ("weight.md", "  mode: [SEA, AIR]", "  partner_id: [NOBODY]", "DK-WT-001", "없는 값"),
    ("packaging.md", "CT: [CT, CTN, CTNS, CARTON, CARTONS]", "PX: [CT, CTN, CTNS, CARTON, CARTONS]", "DK-PKG-001", "포장종류 부호에 없는 값"),
    ("packaging.md", "CS: [CASE, CASES, WOODEN CASE, WOODEN CASES]", "CS: [CASE, CASES, WOODEN CASE, WOODEN CASES, CTNS]", "DK-PKG-003", "alias 충돌"),
    ("dangerous_goods.md", "any_line(hs_startswith(line.hs_code", "(hs_startswith(line.hs_code", "DK-DG-001", "any_line(...) 안에서만"),
    ("description.md", "id: DK-DESC-001\ntitle: 품명 광의어 목록\ntype: vocabulary\nstatus: active", "id: DK-DESC-001\ntitle: 품명 광의어 목록\ntype: vocabulary\nstatus: draft", "DK-DESC-002", "active만"),
]


@pytest.mark.parametrize("file, old, new, dk, msg", BROKEN, ids=[b[4] for b in BROKEN])
def test_broken_card_is_rejected(ont, tmp_path, file, old, new, dk, msg):
    d = tmp_path / "dk"
    shutil.copytree(KNOWLEDGE_DIR, d)
    text = (d / file).read_text(encoding="utf-8")
    assert text.count(old) >= 1, old
    (d / file).write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(KnowledgeError) as exc:
        compile_knowledge(d, ontology=ont)
    hit = [p for p in exc.value.problems if p.dk_id == dk and msg in p.message]
    assert hit, exc.value.problems
    assert hit[0].file == file and hit[0].line > 0


def test_duplicate_id_and_draft_folder(ont, tmp_path):
    d = tmp_path / "dk"
    shutil.copytree(KNOWLEDGE_DIR, d)
    weight = (d / "weight.md").read_text(encoding="utf-8")
    (d / "_drafts" / "dup.md").write_text(weight, encoding="utf-8")  # 같은 ID + drafts에 active
    with pytest.raises(KnowledgeError) as exc:
        compile_knowledge(d, ontology=ont)
    msgs = " ".join(str(p) for p in exc.value.problems)
    assert "ID 중복" in msgs


def test_drafts_only_draft(ont, tmp_path):
    d = tmp_path / "dk"
    shutil.copytree(KNOWLEDGE_DIR, d)
    card = (d / "weight.md").read_text(encoding="utf-8").replace("DK-WT-001", "DK-WT-002")
    (d / "_drafts" / "new.md").write_text(card, encoding="utf-8")
    with pytest.raises(KnowledgeError, match="draft만 가능"):
        compile_knowledge(d, ontology=ont)
    (d / "_drafts" / "new.md").write_text(card.replace("status: active", "status: draft"), encoding="utf-8")
    kb2 = compile_knowledge(d, ontology=ont)
    assert kb2.cards["DK-WT-002"].status == "draft"


# ── 조건식 ───────────────────────────────────────────
class _Ctx:
    def __init__(self, values, lines=()):
        self.values, self._lines = values, list(lines)

    def field(self, path, line):
        return line.get(path.split(".")[1]) if line is not None else self.values.get(path)

    def lines(self):
        return self._lines

    def call(self, name, args):
        if UNKNOWN in args:
            return UNKNOWN
        return {"contains_word": lambda t, w: w in t.split()}[name](*args)


@pytest.mark.parametrize("src, values, want", [
    ("transport_doc.gross_kg > 0.05", {"transport_doc.gross_kg": Decimal("0.05")}, False),   # Decimal 그대로 비교
    ("transport_doc.gross_kg >= 0.05", {"transport_doc.gross_kg": Decimal("0.050")}, True),
    ("transport_doc.gross_kg > 1", {}, UNKNOWN),                                              # 값 없음 → 추측 안 함
    ("transport_doc.gross_kg > 1 and shipment.mode == 'AIR'", {"shipment.mode": "SEA"}, False),  # Kleene: 거짓이 이김
    ("transport_doc.gross_kg > 1 or shipment.mode == 'SEA'", {"shipment.mode": "SEA"}, True),
    ("not transport_doc.dg_declared", {}, UNKNOWN),
    ("shipment.mode in ['SEA', 'AIR']", {"shipment.mode": "AIR"}, True),
])
def test_three_valued_logic(src, values, want):
    assert compile_expr(src).evaluate(_Ctx(values)) is want


def test_any_line_is_kleene_or():
    e = compile_expr("any_line(contains_word(line.description, 'LITHIUM'))")
    assert e.evaluate(_Ctx({}, [{"description": "BATTERY"}, {"description": None}])) is UNKNOWN
    assert e.evaluate(_Ctx({}, [{"description": None}, {"description": "LITHIUM ION"}])) is True
    assert e.evaluate(_Ctx({}, [])) is False


@pytest.mark.parametrize("src", [
    "open('x')", "transport_doc.__class__", "(lambda: 1)()", "x := 1", "transport_doc.gross_kg + 1 > 2",
    "shipment", "vocab(shipment.mode)", "weight_diff_ratio(a=1, b=2)", "any_line(any_line(line.hs_code == '1'))",
    "[x for x in 'ab']", "transport_doc.gross_kg > -1",
])
def test_disallowed_syntax(src):
    with pytest.raises(ExprError):
        compile_expr(src)


# ── 적용 ─────────────────────────────────────────────
@pytest.mark.parametrize("case", sorted(EXPECTED["cases"]))
def test_applied_cards_match_expected(kb, case_graphs, case):
    rep = apply_knowledge(case_graphs[case], kb, AS_OF)
    got = {h.dk_id: [h.effect, h.severity] for h in rep.hits}
    assert got == EXPECTED["cases"][case]
    assert rep.not_applied_drafts == ["DK-PKG-002"]


def test_apply_is_deterministic(kb, case_graphs):
    first = [apply_knowledge(case_graphs["C04"], kb, AS_OF) for _ in range(100)]
    assert all(r.hits == first[0].hits for r in first)


def test_experimental_alias_does_not_change_value(kb, case_graphs):
    h = apply_knowledge(case_graphs["C02"], kb, AS_OF).hit("DK-PKG-003")
    assert h.effect == "ALIAS_CANDIDATE" and h.severity == "INFO" and ("WOODEN CASES", "CS") in h.detail
    assert "WOODEN CASES" not in {k for k in kb.alias_map("package_type_code")}  # 실제 매핑표에는 없음


def test_dg_policy_requires_team_lead(kb, case_graphs):
    h = apply_knowledge(case_graphs["C04"], kb, AS_OF).hit("DK-DG-002")
    assert h.enforce and ("require_role", "IMPORT_TEAM_LEAD") in h.detail


def test_dg_card_also_applies_to_air(kb):
    # 결정 D-2026-12-10-12: 사내 카드는 해상·항공 모두(법정 R-SGC-01은 해상만)
    assert "scope" not in kb.cards["DK-DG-001"].raw.data or not kb.cards["DK-DG-001"].scope.get("mode")


def test_unknown_value_is_undetermined(kb, case_graphs, ont):
    import copy
    g = copy.deepcopy(case_graphs["C01"])
    pl = next(n for n in g.nodes("PackingList"))
    pl.gross_kg = None
    h = apply_knowledge(g, kb, AS_OF).hit("DK-WT-001")
    assert (h.outcome, h.severity) == ("UNDETERMINED", "INFO")


def test_expired_card_not_applied(kb, case_graphs):
    assert "DK-WT-001" not in apply_knowledge(case_graphs["C01"], kb, date(2026, 12, 1)).ids()  # 시행 전


def test_party_normalization_c03(kb, case_graphs):
    ctx = CaseContext(case_graphs["C03"], kb)
    a, b = ctx.field("transport_doc.consignee_name", None), ctx.field("invoice.consignee_name", None)
    assert a != b and ctx.fn_normalized(a) == ctx.fn_normalized(b) == "SEOUL PRECISION METROLOGY CO LTD"
    alias = kb.alias_map("party_legal_form")
    assert normalize_party("SEOUL PRECISION METROLOGIES CO., LTD.", alias) != ctx.fn_normalized(b)


def test_description_core_words(kb, case_graphs):
    # C04: "E-BIKE PARTS"는 CI 품목 'FOR E-BIKE'(용도)와만 겹침 → 핵심 단어 아님 → 경고
    ctx4 = CaseContext(case_graphs["C04"], kb)
    assert not ctx4.fn_mentions_any_line_item("E-BIKE PARTS")
    # C03: "PRECISION MEASURING INSTRUMENT PARTS"는 CI 품목의 MEASURING과 겹침 → 경고 안 함
    ctx3 = CaseContext(case_graphs["C03"], kb)
    assert ctx3.fn_mentions_any_line_item("PRECISION MEASURING INSTRUMENT PARTS")
