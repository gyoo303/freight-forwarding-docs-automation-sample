"""1단계: 규칙 카탈로그 13개와 레지스트리(설계 2-3, 3-2)."""

from __future__ import annotations

import pytest

from manifest_builder.rules import registry as reg_mod
from manifest_builder.rules.registry import CatalogError, implements, load_registry

DESIGN_RULES = [
    "R-CORR-01", "R-DESC-01", "R-DL-AIR-01", "R-DL-SEA-01", "R-ID-AWB-01", "R-ID-CNTR-01", "R-META-01",
    "R-PARTY-01", "R-PKG-01", "R-PKG-02", "R-SGC-01", "R-SPEC-01", "R-WT-01",
]
# 설계 2-3 Functions 표의 결정론 함수 이름
DESIGN_FUNCTIONS = {
    "normalize_party", "resolve_region", "compute_submit_deadline", "check_weight_tolerance",
    "check_package_consistency", "select_manifest_package_unit", "check_description_specificity",
    "derive_special_goods_code", "validate_container_no", "validate_awb_no", "check_field_spec",
    "compute_correction_deadline", "check_ruleset_freshness",
}


@pytest.fixture(scope="module")
def reg(ont):
    return load_registry(ontology=ont)


def test_thirteen_rules_in_fixed_order(reg):
    assert reg.ids() == DESIGN_RULES  # rule_id 정렬 = 실행 순서


def test_logic_refs_are_design_functions(reg):
    assert {e.rule.logic_ref for e in reg.entries} <= DESIGN_FUNCTIONS


def test_every_cq_has_an_owner(reg):
    cov = reg.cq_coverage()
    assert all(cov[cq] for cq in cov), {cq: v for cq, v in cov.items() if not v}


def test_every_rule_has_implementation(reg):
    # 1단계에서는 13개 모두 미구현, 6단계(rules/impl.py)에서 모두 연결
    assert reg.unimplemented() == []
    assert all(e.fn.__module__ == "manifest_builder.rules.impl" for e in reg.entries)


def test_cites_point_to_declared_sources(reg):
    assert all(c.split(":")[0] in reg.sources for c in reg.all_cites())
    # 2단계 스냅샷이 없으면 모든 근거가 미해결로 나온다 → 2단계 완료 기준
    assert set(reg.unresolved_cites(set())) == set(DESIGN_RULES)
    # 2단계에서 원문 위치를 모두 확정. 고시에 근거가 없는 2개는 STANDARD_ONLY
    assert reg.to_verify() == []
    assert reg.standard_only() == ["R-ID-AWB-01", "R-ID-CNTR-01"]


def test_implements_binds_and_rejects_unknown(ont, monkeypatch):
    monkeypatch.setattr(reg_mod, "_IMPLEMENTATIONS", {})

    @implements("R-WT-01")
    def weight(_s):
        return []

    r = load_registry(ontology=ont)
    assert r.get("R-WT-01").fn is weight and "R-WT-01" not in r.unimplemented()

    implements("R-XX-99")(lambda _s: [])
    with pytest.raises(CatalogError, match="R-XX-99"):
        load_registry(ontology=ont)


def test_bad_catalog_is_rejected(ont, tmp_path):
    text = reg_mod.CATALOG_PATH.read_text(encoding="utf-8")
    bad = text.replace('cites: ["KCS-2026-53:art8(1)"]', 'cites: ["KCS-2099-1:art8(1)"]').replace("severity: INFO", "severity: LOW", 1)
    p = tmp_path / "catalog.yaml"
    p.write_text(bad, encoding="utf-8")
    with pytest.raises(CatalogError) as exc:
        load_registry(p, ontology=ont)
    msg = "\n".join(exc.value.problems)
    assert "KCS-2099-1" in msg and "R-CORR-01" in msg
