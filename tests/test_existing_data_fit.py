"""1단계: 이미 있는 데이터(샘플 정답지 5건, 지식 카드 14장, 참조코드)가 온톨로지에 그대로 들어가는지.

여기서 실패하면 온톨로지가 현실 데이터를 못 담는다는 뜻이므로 2단계로 넘어가기 전에 고친다.
"""

from __future__ import annotations

import csv
import re

import yaml

from manifest_builder.model.graph import OntologyGraph
from manifest_builder.rules.registry import load_registry

from .conftest import ROOT

CARD_DIR = ROOT / ".agents/skills/manifest-builder/domain-knowledge"


def test_all_five_cases_hydrate(case_graphs):
    assert sorted(case_graphs) == ["C01", "C02", "C03", "C04", "C05"]
    for cid, g in case_graphs.items():
        s = next(g.nodes("Shipment"))
        docs = g.targets(s, "HAS_DOCUMENT")
        assert {d.doc_type.value for d in docs} in ({"HBL", "CI", "PL"}, {"HAWB", "CI", "PL"}), cid
        assert g.target(s, "LOADED_AT") and g.target(s, "DISCHARGED_AT") and g.target(s, "CARRIED_BY"), cid
        tdoc = next(d for d in docs if d.doc_type.value in ("HBL", "HAWB"))
        assert g.target(tdoc, "PARTY_ROLE", role="consignee"), cid
        conv = g.target(s, "CARRIED_BY")
        assert conv.eta is not None and conv.eta_source.value == "MANUAL", cid  # shipment.yaml(3-1-1)


def test_case_specific_structure(case_graphs):
    c03 = case_graphs["C03"]
    s = next(c03.nodes("Shipment"))
    assert s.mode.value == "AIR" and c03.target(s, "CARRIED_BY").__ontology_type__ == "Flight"
    assert c03.target(s, "LOADED_AT").node_id == "Location:IATA:FRA"
    assert not c03.targets(s, "STUFFED_IN")  # 항공은 컨테이너 없음

    c04 = case_graphs["C04"]
    dg = next(c04.nodes("DangerousGoods"))
    assert dg.un_no == "UN3480" and len(c04.sources(dg, "CLASSIFIED_AS")) >= 1
    hbl = next(d for d in c04.nodes("HouseBL"))
    assert hbl.dg_declared is False  # C04의 핵심 오류가 구조로 표현됨

    c01 = case_graphs["C01"]
    bl, pl = next(c01.nodes("HouseBL")), next(c01.nodes("PackingList"))
    assert (bl.gross_kg - pl.gross_kg) / pl.gross_kg > 0.10  # R-WT-01 입력이 Decimal로 계산 가능


def _cards():
    for f in sorted(CARD_DIR.glob("*.md")):
        if f.name.startswith("_") or f.name == "INDEX.md":
            continue
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r"^## (DK-[A-Z]+-\d{3}) .*?\n```yaml\n(.*?)```", text, re.S | re.M):
            line_no = text[: m.start()].count("\n") + 1
            yield f, line_no, yaml.safe_load(m.group(2))


def test_knowledge_cards_fit_domainknowledge_and_refine_real_rules(ont):
    reg = load_registry(ontology=ont)
    g = OntologyGraph(ont)
    rules = {e.rule_id: g.add(e.rule) for e in reg.ordered()}
    count = 0
    for f, line_no, d in _cards():
        dk = g.new(
            "DomainKnowledge",
            dk_id=d["id"], title=d["title"], type=d["type"], status=d["status"],
            relation_to_law=d["relation_to_law"], scope=d.get("scope") or {}, when=d.get("when"),
            then=d.get("then"), data=d.get("data"), author=d["author"], approved_by=d.get("approved_by"),
            approved_at=d.get("approved_at"), effective_from=d.get("effective_from"),
            effective_to=d.get("effective_to"), source=d.get("source"), source_file=f.name, line_no=line_no,
        )
        for rid in d.get("refines") or []:
            assert rid in rules, f"{d['id']}가 없는 규칙 {rid}를 보강함"
            g.link("REFINES", dk, rules[rid])
        count += 1
    assert count == 15


def test_reference_codes_fit(ont):
    with (ROOT / "reference_data/codes/package_types.csv").open(encoding="utf-8") as fh:
        pts = [ont.new("PackageType", code=r["code"], name_ko=r["name_ko"]) for r in csv.DictReader(fh)]
    assert len(pts) == 34
    from manifest_builder.extract import locations as L

    for code, r in L.unlocode().items():
        kind = "SEAPORT" if r["is_seaport"] == "Y" else "AIRPORT"
        ont.new("Location", location_id=f"UNLOC:{code}", kind=kind, un_locode=code,
                iata_code=r["iata"] or None, name=r["name_ascii"], country=r["country"])
    for a in L.airports():
        if a["iata"]:
            ont.new("Location", location_id=f"IATA:{a['iata']}", kind="AIRPORT", iata_code=a["iata"],
                    icao_code=a["icao"] or None, name=a["name"], country=a["country"])
    for c in L.city_codes().values():
        ont.new("Location", location_id=f"CITY:{c['city_code']}", kind="CITY", iata_code=c["city_code"], name=c["name"], country=c["country"])
