"""1단계: 그래프가 links.yaml의 타입·기수성·속성 규칙을 강제하는지."""

from __future__ import annotations

import pytest

from manifest_builder.model.graph import GraphError, OntologyGraph


@pytest.fixture()
def g(ont):
    return OntologyGraph(ont)


def _ship(g, sid="S1"):
    return g.new("Shipment", shipment_id=sid, mode="SEA", load_type="FCL", direction="INBOUND", status="RECEIVED")


def _bl(g, did="D1"):
    return g.new("HouseBL", doc_id=did, doc_type="HBL", file_name=f"{did}.pdf", file_sha256="0")


def test_subtype_is_accepted_and_wrong_type_rejected(g):
    s, bl = _ship(g), _bl(g)
    g.link("HAS_DOCUMENT", s, bl)  # 도착 타입 Document → 하위 HouseBL 허용
    with pytest.raises(GraphError, match="도착 타입"):
        g.link("LOADED_AT", s, bl)


def test_one_to_many_target_has_single_source(g):
    s1, s2, bl = _ship(g, "S1"), _ship(g, "S2"), _bl(g)
    g.link("HAS_DOCUMENT", s1, bl)
    with pytest.raises(GraphError, match="1:N"):
        g.link("HAS_DOCUMENT", s2, bl)


def test_many_to_one_source_has_single_target(g):
    s = _ship(g)
    a = g.new("Location", location_id="UNLOC:CNSHA", kind="AIRPORT", name="Shanghai", country="CN")
    b = g.new("Location", location_id="UNLOC:CNSGH", kind="SEAPORT", name="Shanghai", country="CN")
    g.link("LOADED_AT", s, a)
    with pytest.raises(GraphError, match="N:1"):
        g.link("LOADED_AT", s, b)


def test_attempts_capped_at_two(g):
    fv = g.new("FieldValue", field_value_id="D1.gross_kg", field="gross_kg", status="UNKNOWN")
    for i in (1, 2, 3):
        at = g.new("ExtractionAttempt", attempt_id=f"A{i}", attempt_no=i, method="LLM", grounded=False)
        if i < 3:
            g.link("HAS_ATTEMPT", fv, at)
        else:
            with pytest.raises(GraphError, match="최대 2"):
                g.link("HAS_ATTEMPT", fv, at)


def test_party_role_unique_per_role(g):
    bl = _bl(g)
    p1 = g.new("Party", party_id="P1", name="A CO LTD")
    p2 = g.new("Party", party_id="P2", name="B CO LTD")
    g.link("PARTY_ROLE", bl, p1, role="consignee")
    g.link("PARTY_ROLE", bl, p2, role="notify")
    with pytest.raises(GraphError, match="role=consignee"):
        g.link("PARTY_ROLE", bl, p2, role="consignee")
    with pytest.raises(Exception):
        g.link("PARTY_ROLE", bl, p1, role="buyer")  # 열거형 밖
    assert g.target(bl, "PARTY_ROLE", role="consignee") is p1


def test_unknown_link_and_unregistered_node(g, ont):
    s = _ship(g)
    with pytest.raises(GraphError, match="없는 링크"):
        g.link("OWNS", s, s)
    loose = ont.new("Container", container_no="HGLU4812069")
    with pytest.raises(GraphError, match="추가되지 않은"):
        g.link("STUFFED_IN", s, loose)
    with pytest.raises(GraphError, match="이미 있는 객체"):
        _ship(g)
