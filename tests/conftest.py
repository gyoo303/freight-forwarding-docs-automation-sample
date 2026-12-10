"""공통 픽스처. 샘플 정답지(_answer_key.json)로 온톨로지 그래프를 만들어 "구조가 실제 데이터를 담을 수 있는지" 확인한다.

정답지 → 그래프 변환은 테스트 전용이다. 실제 hydration(서류 → 그래프)은 4~5단계에서 구현한다.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from manifest_builder.knowledge.apply import load_partners, resolve_partner
from manifest_builder.model.graph import OntologyGraph
from manifest_builder.model.loader import Ontology, load_ontology

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
ORIGIN_AGENTS = {
    "C01": "MINGHAI INTERNATIONAL LOGISTICS (SHANGHAI) CO., LTD.",
    "C02": "ELBE CONSOLIDATION SERVICES GMBH",
    "C03": "MAIN AIR CARGO SERVICES GMBH",
    "C04": "MINGHAI INTERNATIONAL LOGISTICS (NINGBO) CO., LTD.",
    "C05": "MEKONG LINK LOGISTICS CO., LTD.",
}
CASE_DIRS = sorted(p for p in SAMPLES.iterdir() if p.is_dir() and (p / "_answer_key.json").exists())


@pytest.fixture(scope="session")
def ont() -> Ontology:
    return load_ontology()


def _dec(v: Any) -> str | None:
    # 정답지 JSON의 float는 문자열로 바꿔서 넣는다(모델은 decimal에 float를 받지 않음)
    return None if v is None else str(v)


def _location(g: OntologyGraph, code: str, mode: str):
    """5자리면 UN/LOCODE 색인, 3자리면 공항 목록(extract/locations.py와 같은 참조 목록)."""
    from manifest_builder.extract import locations as L

    if len(code) == 5:
        row = L.unlocode()[code]
        lid = f"UNLOC:{code}"
        kind = "SEAPORT" if mode == "SEA" or row["is_seaport"] == "Y" else "AIRPORT"
        values = dict(location_id=lid, kind=kind, un_locode=code, iata_code=row["iata"] or None, name=row["name_ascii"], country=row["country"])
    else:
        ap = L.airport(code)
        lid = f"IATA:{code}"
        values = dict(location_id=lid, kind="AIRPORT", iata_code=code, icao_code=ap["icao"] or None, name=ap["name"], country=ap["country"])
    existing = [n for n in g.nodes("Location") if n.key == lid]
    loc = existing[0] if existing else g.new("Location", **values)
    country_code = loc.country
    found = [n for n in g.nodes("Country") if n.key == country_code]
    c = found[0] if found else g.new("Country", country_code=country_code)
    if not g.target(loc, "IN_COUNTRY"):
        g.link("IN_COUNTRY", loc, c)
    return loc


def build_case_graph(ont: Ontology, case_dir: Path) -> OntologyGraph:
    ak = json.loads((case_dir / "_answer_key.json").read_text(encoding="utf-8"))
    ship_yaml = yaml.safe_load((case_dir / "shipment.yaml").read_text(encoding="utf-8")) or {}
    cid = ak["case_id"]
    g = OntologyGraph(ont)
    s = g.new("Shipment", shipment_id=cid, mode=ak["mode"], load_type=ak["load_type"], direction="INBOUND", status="RECEIVED")

    def fake_file(doc_type: str) -> tuple[str, str]:
        files = sorted(case_dir.glob(f"{cid}_{doc_type}_*.pdf"))
        name = files[0].name if files else f"{cid}_{doc_type}.pdf"
        sha = hashlib.sha256(files[0].read_bytes()).hexdigest() if files else "0" * 64
        return name, sha

    td = ak["transport_doc"]
    ttype = td["type"]  # HBL | HAWB
    name, sha = fake_file(ttype)
    common = dict(
        doc_id=f"{cid}-{ttype}", doc_type=ttype, file_name=name, file_sha256=sha,
        house_no=td["house_no"], master_no=td["master_no"], packages=td["packages"],
        package_unit=td["package_unit"], gross_kg=_dec(td["gross_weight_kg"]),
        description=td["description"], description_head=td["description"].split(" (")[0],
        dg_declared=td["dangerous_goods_declared"],
    )
    if ttype == "HBL":
        tdoc = g.new("HouseBL", **common, on_board_date=td["on_board_date"], measurement_cbm=_dec(td["measurement_cbm"]))
        vessel, _, voy = td["vessel_or_flight"].rpartition(" ")
        conv = g.new("Voyage", conveyance_id=f"{cid}-VOY", vessel_name=vessel, voyage_no=voy,
                     eta=ship_yaml.get("eta"), eta_source=ship_yaml.get("eta_source"), eta_checked_at=ship_yaml.get("eta_checked_at"))
    else:
        tdoc = g.new("HouseAWB", **common, flight_date=td["on_board_date"])
        conv = g.new("Flight", conveyance_id=f"{cid}-FLT", flight_no=td["vessel_or_flight"].split("/")[0], flight_date=td["on_board_date"],
                     eta=ship_yaml.get("eta"), eta_source=ship_yaml.get("eta_source"), eta_checked_at=ship_yaml.get("eta_checked_at"))
    g.link("HAS_DOCUMENT", s, tdoc)
    g.link("CARRIED_BY", s, conv)
    # 운송서류 발행자(해외 파트너). 정답지에 없어 생성기(samples/generator/cases.js originAgent) 값을 옮겨 둠
    issuer = ORIGIN_AGENTS.get(cid)
    pid = resolve_partner(issuer)
    if pid:
        pinfo = next(p for p in load_partners() if p["partner_id"] == pid)
        partner = g.new("Partner", partner_id=pid, name=pinfo["name"], country=pinfo["country"], form_type=pinfo["form_type"])
        g.link("ISSUED_BY", tdoc, partner)

    ci_raw = ak["commercial_invoice"]
    name, sha = fake_file("CI")
    ci = g.new("CommercialInvoice", doc_id=f"{cid}-CI", doc_type="CI", file_name=name, file_sha256=sha,
               invoice_no=ci_raw["no"], invoice_date=ci_raw["date"], incoterms=ci_raw["incoterms"],
               currency=ci_raw["currency"], total_amount=_dec(ci_raw["total_amount"]), origin_country=ci_raw["origin"])
    g.link("HAS_DOCUMENT", s, ci)
    for i, it in enumerate(ci_raw["items"], start=1):
        li = g.new("LineItem", line_id=f"{ci.key}#{i}", line_no=i, description=it["desc"], hs_code=it["hs"],
                   qty=_dec(it["qty"]), unit=it["unit"], unit_price=_dec(it["unit_price"]), amount=_dec(it["amount"]))
        g.link("HAS_LINE", ci, li)

    pl_raw = ak["packing_list"]
    name, sha = fake_file("PL")
    pl = g.new("PackingList", doc_id=f"{cid}-PL", doc_type="PL", file_name=name, file_sha256=sha,
               packages=pl_raw["packages"], package_unit=pl_raw["package_unit"], net_kg=_dec(pl_raw["net_weight_kg"]),
               gross_kg=_dec(pl_raw["gross_weight_kg"]), measurement_cbm=_dec(pl_raw["measurement_cbm"]))
    g.link("HAS_DOCUMENT", s, pl)

    for role, nm in (("shipper", td["shipper"]), ("consignee", td["consignee"]), ("notify", td["notify"])):
        p = g.new("Party", party_id=f"{tdoc.key}/{role}", name=nm)
        g.link("PARTY_ROLE", tdoc, p, role=role)
    p = g.new("Party", party_id=f"{ci.key}/consignee", name=ci_raw["consignee"])
    g.link("PARTY_ROLE", ci, p, role="consignee")

    for c in td.get("containers") or []:
        g.link("STUFFED_IN", s, g.new("Container", container_no=c["no"], seal_no=c["seal"], size_type=c["type"]))

    g.link("LOADED_AT", s, _location(g, td["port_of_loading"], ak["mode"]))
    g.link("DISCHARGED_AT", s, _location(g, td["port_of_discharge"], ak["mode"]))

    dg = ak.get("dangerous_goods")
    if dg:
        d = g.new("DangerousGoods", un_no=dg["un"], imdg_class=dg["cls"], packing_group=dg["pg"],
                  proper_shipping_name=dg["psn"], ems=dg["ems"])
        for li in g.targets(ci, "HAS_LINE"):
            if li.hs_code.startswith("8507.60"):
                g.link("CLASSIFIED_AS", li, d)
    return g


@pytest.fixture(scope="session")
def case_graphs(ont: Ontology) -> dict[str, OntologyGraph]:
    return {p.name[:3]: build_case_graph(ont, p) for p in CASE_DIRS}


@pytest.fixture(scope="session")
def extractions():
    """샘플 케이스 PDF 추출 결과(텍스트 PDF 양식 파서)."""
    from manifest_builder.extract.pipeline import extract_case

    return {d.name[:3]: extract_case(d) for d in CASE_DIRS}
