"""추출 결과 → 온톨로지 그래프(설계 3-1 Hydration). 값마다 FieldValue + Evidence(원문 인용·쪽·좌표)를 붙인다."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import yaml

from ..knowledge.apply import load_partners, resolve_partner
from ..model.graph import OntologyGraph
from ..model.loader import Ontology, OntologyObject, default_ontology
from .layout import EXTRACTOR_ID, EXTRACTOR_VERSION
from .pipeline import CaseExtraction
from .values import ROOT, Extracted, ExtractedDoc, load_airports

UNLOCODE_CSV = ROOT / "reference_data" / "codes" / "un_locode_subset.csv"

_TD_PROPS = ["house_no", "master_no", "packages", "package_unit", "gross_kg", "description", "description_head", "dg_declared"]
_FIELD_ALIAS = {"gross_kg": "gross_weight_kg"}


def _fv(g: OntologyGraph, owner: OntologyObject, name: str, x: Extracted, doc_id: str) -> None:
    status = {"EXTRACTED": "EXTRACTED", "DERIVED": "DERIVED"}.get(x.status, "UNKNOWN")
    value = x.value if not hasattr(x.value, "isoformat") else x.value.isoformat()
    fv = g.new("FieldValue", field_value_id=f"{owner.node_id}.{name}", field=name, value=value, status=status)
    g.link("HAS_FIELD", owner, fv)
    if x.quote and x.page is not None:
        ev = g.new("Evidence", evidence_id=f"{fv.key}#1", doc_id=doc_id, page=x.page, text_span=x.quote,
                   bbox=[str(v) for v in x.bbox] if x.bbox else None, extractor_id=EXTRACTOR_ID, extractor_version=EXTRACTOR_VERSION)
        g.link("SUPPORTED_BY", fv, ev)


def _location(g: OntologyGraph, code: str) -> OntologyObject | None:
    """코드 → Location. 참조 목록에 없는 코드면 None(멈추지 않고 연결을 만들지 않음 → 기한 판정은 '확인 불가')."""
    if len(code) == 5:
        with UNLOCODE_CSV.open(encoding="utf-8") as fh:
            row = {r["locode"]: r for r in csv.DictReader(fh)}.get(code)
        if row is None:
            return None
        lid = f"UNLOC:{code}"
        kind = "SEAPORT" if row["is_seaport"] == "Y" else "AIRPORT" if row["is_airport"] == "Y" else "CITY"
        values = dict(location_id=lid, kind=kind, un_locode=code, iata_code=row["iata"] or None, name=row["name_ascii"], country=row["country"])
    else:
        ap = load_airports().get(code)
        if ap is None:
            return None
        lid = f"IATA:{code}"
        values = dict(location_id=lid, kind="AIRPORT", iata_code=code, name=ap["name"], country=ap["country"])
    found = [n for n in g.nodes("Location") if n.key == lid]
    loc = found[0] if found else g.new("Location", **values)
    if not g.target(loc, "IN_COUNTRY"):
        cc = [n for n in g.nodes("Country") if n.key == loc.country]  # type: ignore[attr-defined]
        g.link("IN_COUNTRY", loc, cc[0] if cc else g.new("Country", country_code=loc.country))  # type: ignore[attr-defined]
    return loc


def _doc(g: OntologyGraph, cid: str, d: ExtractedDoc, type_name: str, **props: Any) -> OntologyObject:
    return g.new(type_name, doc_id=f"{cid}-{d.doc_type}", doc_type=d.doc_type, file_name=d.file_name,
                 file_sha256=d.file_sha256, page_count=1, has_text_layer=d.has_text_layer, **props)


def build_graph(case_dir: Path, ext: CaseExtraction, ontology: Ontology | None = None) -> OntologyGraph:
    ont = ontology or default_ontology()
    g = OntologyGraph(ont)
    cid = ext.case_id
    td = ext.transport
    if td is None:
        raise ValueError(f"{cid}: 운송서류를 읽지 못해 그래프를 만들 수 없음")
    mode = "AIR" if td.doc_type == "HAWB" else "SEA"
    s = g.new("Shipment", shipment_id=cid, mode=mode, load_type=td.value("load_type"), direction="INBOUND", status="EXTRACTED")
    ship_yaml = yaml.safe_load((case_dir / "shipment.yaml").read_text(encoding="utf-8")) if (case_dir / "shipment.yaml").exists() else {}
    ship_yaml = ship_yaml or {}

    props = {p: td.value(_FIELD_ALIAS.get(p, p)) for p in _TD_PROPS}
    props["gross_kg"] = str(props["gross_kg"]) if props["gross_kg"] is not None else None
    if mode == "SEA":
        props["measurement_cbm"] = str(td.value("measurement_cbm")) if td.value("measurement_cbm") is not None else None
        tdoc = _doc(g, cid, td, "HouseBL", on_board_date=td.value("on_board_date"), **props)
        vessel, _, voy = (td.value("vessel_or_flight") or "").rpartition(" ")
        conv = g.new("Voyage", conveyance_id=f"{cid}-VOY", vessel_name=vessel or None, voyage_no=voy or None,
                     eta=ship_yaml.get("eta"), eta_source=ship_yaml.get("eta_source"), eta_checked_at=ship_yaml.get("eta_checked_at"))
    else:
        tdoc = _doc(g, cid, td, "HouseAWB", flight_date=td.value("on_board_date"), **props)
        fl = (td.value("vessel_or_flight") or "").split("/")[0] or None
        conv = g.new("Flight", conveyance_id=f"{cid}-FLT", flight_no=fl, flight_date=td.value("on_board_date"),
                     eta=ship_yaml.get("eta"), eta_source=ship_yaml.get("eta_source"), eta_checked_at=ship_yaml.get("eta_checked_at"))
    g.link("HAS_DOCUMENT", s, tdoc)
    g.link("CARRIED_BY", s, conv)
    for name, x in sorted(td.fields.items()):
        _fv(g, tdoc, name, x, tdoc.key)

    pid = resolve_partner(td.value("issuer"))
    if pid:
        p = next(x for x in load_partners() if x["partner_id"] == pid)
        g.link("ISSUED_BY", tdoc, g.new("Partner", partner_id=pid, name=p["name"], country=p["country"], form_type=p["form_type"]))

    for role in ("shipper", "consignee", "notify"):
        if td.value(role):
            g.link("PARTY_ROLE", tdoc, g.new("Party", party_id=f"{tdoc.key}/{role}", name=td.value(role)), role=role)

    for c in td.containers:
        no = c["no"].value
        if no:
            g.link("STUFFED_IN", s, g.new("Container", container_no=no, seal_no=c["seal"].value, size_type=c["type"].value))

    for key, link in (("port_of_loading", "LOADED_AT"), ("port_of_discharge", "DISCHARGED_AT")):
        loc = _location(g, td.value(key)) if td.value(key) else None
        if loc is not None:
            g.link(link, s, loc)
    for i, code in enumerate(td.value("transshipment") or [], start=1):
        loc = _location(g, code)
        if loc is not None:
            g.link("TRANSSHIPPED_AT", s, loc, seq=i)

    ci = ext.docs.get("CI")
    if ci:
        cio = _doc(g, cid, ci, "CommercialInvoice", invoice_no=ci.value("invoice_no"), invoice_date=ci.value("invoice_date"),
                   incoterms=ci.value("incoterms"), currency=ci.value("currency"),
                   total_amount=str(ci.value("total_amount")) if ci.value("total_amount") is not None else None,
                   origin_country=ci.value("origin"))
        g.link("HAS_DOCUMENT", s, cio)
        for name, x in sorted(ci.fields.items()):
            _fv(g, cio, name, x, cio.key)
        if ci.value("consignee"):
            g.link("PARTY_ROLE", cio, g.new("Party", party_id=f"{cio.key}/consignee", name=ci.value("consignee")), role="consignee")
        for i, it in enumerate(ci.items, start=1):
            dec = {k: (str(it[k].value) if it[k].value is not None else None) for k in ("qty", "unit_price", "amount")}
            li = g.new("LineItem", line_id=f"{cio.key}#{i}", line_no=i, description=it["desc"].value, hs_code=it["hs"].value,
                       unit=it["unit"].value, **dec)
            g.link("HAS_LINE", cio, li)
            for name, x in sorted(it.items()):
                _fv(g, li, name, x, cio.key)

    pl = ext.docs.get("PL")
    if pl:
        dec = {k: (str(pl.value(f)) if pl.value(f) is not None else None)
               for k, f in (("net_kg", "net_weight_kg"), ("gross_kg", "gross_weight_kg"), ("measurement_cbm", "measurement_cbm"))}
        plo = _doc(g, cid, pl, "PackingList", packages=pl.value("packages"), package_unit=pl.value("package_unit"), **dec)
        g.link("HAS_DOCUMENT", s, plo)
        for name, x in sorted(pl.fields.items()):
            _fv(g, plo, name, x, plo.key)
    return g
