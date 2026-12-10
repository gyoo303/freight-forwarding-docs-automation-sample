"""1단계: 온톨로지 YAML이 설계(2-1, 2-2, 2-4)와 일치하고, 모델이 잘못된 값을 거부하는지."""

from __future__ import annotations

import shutil
from decimal import Decimal

import pytest
from pydantic import ValidationError

from manifest_builder.model.loader import ONTOLOGY_DIR, OntologyError, load_ontology

# 설계 2-1 표의 Object (Voyage/Flight는 공통 부모 Conveyance 추가, Document는 추상)
DESIGN_OBJECTS = {
    "Shipment", "Document", "HouseBL", "HouseAWB", "CommercialInvoice", "PackingList", "LineItem",
    "Party", "Voyage", "Flight", "Location", "Country", "RegionGroup", "Container", "PackageType",
    "Commodity", "DangerousGoods", "Evidence", "LegalSource", "Rule", "ManifestFieldSpec",
    "HouseManifestEntry", "FieldValue", "Finding", "Deadline", "ActionLog", "ExtractionAttempt",
    "DomainKnowledge", "SystemPolicy", "Partner",
}
# 설계 2-2 표의 Link
DESIGN_LINKS = {
    "HAS_DOCUMENT", "HAS_LINE", "PARTY_ROLE", "LOADED_AT", "DISCHARGED_AT", "IN_COUNTRY", "MEMBER_OF",
    "STUFFED_IN", "CLASSIFIED_AS", "SUPPORTED_BY", "CITES", "VIOLATES", "SATISFIES", "DRAFT_OF",
    "SPEC_FOR", "HAS_ATTEMPT", "ISSUED_BY", "CITES_KNOWLEDGE", "CITES_POLICY", "APPLIES_TO", "REFINES",
}
# 설계 2-4 표의 Action
DESIGN_ACTIONS = {
    "IngestDocuments", "ProposeExtraction", "ConfirmField", "RunValidation", "OverrideFinding",
    "ApproveManifest", "ExportManifest", "DraftCorrectionRequest", "RefreshLegalSource",
    "ProposeDomainKnowledge", "ActivateDomainKnowledge", "RetireDomainKnowledge",
}


def test_design_objects_links_actions_present(ont):
    assert DESIGN_OBJECTS <= set(ont.objects)
    assert DESIGN_LINKS <= set(ont.links)
    assert DESIGN_ACTIONS == set(ont.actions)


def test_extra_objects_and_links_are_declared(ont):
    # 설계 표에 없는 것은 공통 부모(Conveyance)와 added_in 표시된 링크뿐이어야 한다
    assert set(ont.objects) - DESIGN_OBJECTS == {"Conveyance"}
    extra_links = set(ont.links) - DESIGN_LINKS
    assert extra_links and all(ont.links[name].added_in for name in extra_links)


def test_inheritance_and_abstract(ont):
    assert ont.is_a("HouseBL", "Document") and ont.is_a("Flight", "Conveyance")
    assert not ont.is_a("PackingList", "HouseBL")
    with pytest.raises(ValidationError):
        ont.new("Document", doc_id="X", doc_type="HBL", file_name="x.pdf", file_sha256="0")
    bl = ont.new("HouseBL", doc_id="X", doc_type="HBL", file_name="x.pdf", file_sha256="0")
    assert bl.node_id == "Document:X"  # 이름공간은 최상위 타입


def test_model_rejects_bad_values(ont):
    base = dict(doc_id="X", doc_type="HBL", file_name="x.pdf", file_sha256="0")
    with pytest.raises(ValidationError):  # 정의되지 않은 속성
        ont.new("HouseBL", **base, eta="2026-12-11")
    with pytest.raises(ValidationError):  # 열거형 밖 값
        ont.new("HouseBL", **{**base, "doc_type": "BL"})
    with pytest.raises(ValidationError):  # decimal에 float 금지(결정론)
        ont.new("HouseBL", **base, gross_kg=59.9)
    with pytest.raises(ValidationError):  # 필수 속성 누락
        ont.new("Shipment", shipment_id="C01", mode="SEA", load_type="FCL", direction="INBOUND")
    bl = ont.new("HouseBL", **base, gross_kg="7260.000")
    assert bl.gross_kg == Decimal("7260.000")


def test_severity_is_ordered(ont):
    sev = ont.enums["Severity"]
    assert ont.rank(sev.INFO) < ont.rank(sev.WARN) < ont.rank(sev.ERROR)
    with pytest.raises(TypeError):
        ont.rank(ont.enums["Mode"].SEA)


def test_broken_yaml_reports_all_problems(tmp_path):
    d = tmp_path / "ontology"
    shutil.copytree(ONTOLOGY_DIR, d)
    text = (d / "objects.yaml").read_text(encoding="utf-8")
    text = text.replace("mode: enum:Mode!", "mode: enum:Modes!").replace("doc_id: str!", "doc_id: string!")
    (d / "objects.yaml").write_text(text, encoding="utf-8")
    links = (d / "links.yaml").read_text(encoding="utf-8").replace('to: Location\n  cardinality: "N:1"', 'to: Place\n  cardinality: "N:1"', 1)
    (d / "links.yaml").write_text(links, encoding="utf-8")
    with pytest.raises(OntologyError) as exc:
        load_ontology(d)
    msg = "\n".join(exc.value.problems)
    assert "enum:Modes" in msg and "string" in msg and "Place" in msg  # 한 번에 모두 보고
