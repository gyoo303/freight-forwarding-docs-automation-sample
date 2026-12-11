"""추출 결과 ↔ 정답지(_answer_key.json) 비교(KPI '필드 추출 정확도', 설계 1-2).

- 정답지 항목 중 서류에서 읽을 수 없는 것은 NOT_ON_DOC 목록으로만 제외한다(목록 밖 ABSENT는 실패로 센다)
- 숫자는 Decimal 값으로 비교(7260 == 7260.000), 날짜는 ISO 문자열, 문자열은 공백 정리 후 정확 일치
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from .pipeline import CaseExtraction
from .values import Extracted

# 정답지에는 있지만 이 서류에서 읽지 않는 항목: (서류 종류 또는 *, 정답지 경로) → 이유
NOT_ON_DOC: dict[tuple[str, str], str] = {
    ("*", "transport_doc.eta"): "ETA는 서류에 없음. shipment.yaml 입력값(설계 3-1-1)",
    ("HAWB", "transport_doc.package_unit"): "AWB에는 포장종류 칸이 없음. 정답지 값은 P/L 합계 표기",
    ("HAWB", "transport_doc.measurement_cbm"): "AWB에는 용적 칸이 없음. 정답지 값은 P/L 합계(품명란 VOL 0.534 M3는 치수 부피)",
    ("*", "dangerous_goods"): "위험물 상세(UN·등급·EmS)는 CI 비고와 화인에 흩어져 있음. 4단계 범위 밖(6단계 R-SGC-01에서 사용)",
}
TD_FIELDS = {
    "house_no": "house_no", "master_no": "master_no", "shipper": "shipper", "consignee": "consignee", "notify": "notify",
    "vessel_or_flight": "vessel_or_flight", "port_of_loading": "port_of_loading", "port_of_discharge": "port_of_discharge",
    "on_board_date": "on_board_date", "packages": "packages", "package_unit": "package_unit",
    "gross_weight_kg": "gross_weight_kg", "measurement_cbm": "measurement_cbm", "description": "description",
    "dangerous_goods_declared": "dg_declared",
}
CI_FIELDS = {"no": "invoice_no", "date": "invoice_date", "incoterms": "incoterms", "currency": "currency",
             "total_amount": "total_amount", "consignee": "consignee", "origin": "origin"}
CI_ITEM = {"desc": "desc", "hs": "hs", "qty": "qty", "unit": "unit", "unit_price": "unit_price", "amount": "amount"}
PL_FIELDS = {"packages": "packages", "package_unit": "package_unit", "net_weight_kg": "net_weight_kg",
             "gross_weight_kg": "gross_weight_kg", "measurement_cbm": "measurement_cbm"}
FORM_OF = {"HBL_A": "A", "HBL_B": "B", "HAWB": "AWB"}


@dataclass(frozen=True)
class Check:
    path: str
    expected: Any
    got: Any
    status: str          # MATCH | MISMATCH | MISSING(못 읽음) | NOT_ON_DOC
    note: str = ""


def _norm(v: Any) -> Any:
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float, Decimal)):
        return Decimal(str(v)).normalize()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, list):
        return [_norm(x) for x in v]
    return " ".join(str(v).split())


def _cmp(path: str, expected: Any, x: Extracted | None, doc_type: str) -> Check:
    skip = NOT_ON_DOC.get((doc_type, path)) or NOT_ON_DOC.get(("*", path))
    if skip:
        return Check(path, expected, None if x is None else x.value, "NOT_ON_DOC", skip)
    if x is None or x.value is None:
        return Check(path, expected, None, "MISSING", "" if x is None else f"{x.status}: {x.note}")
    return Check(path, expected, x.value, "MATCH" if _norm(expected) == _norm(x.value) else "MISMATCH")


def compare_case(case_dir: Path, ext: CaseExtraction) -> list[Check]:
    ak = json.loads((case_dir / "_answer_key.json").read_text(encoding="utf-8"))
    out: list[Check] = []
    td, ci, pl = ext.transport, ext.docs.get("CI"), ext.docs.get("PL")
    tdt = td.doc_type if td else ak["transport_doc"]["type"]
    out.append(Check("mode", ak["mode"], ("AIR" if tdt == "HAWB" else "SEA") if td else None, "MATCH" if td and ak["mode"] == ("AIR" if tdt == "HAWB" else "SEA") else "MISSING" if not td else "MISMATCH"))
    out.append(_cmp("load_type", ak["load_type"], td.fields.get("load_type") if td else None, tdt))
    t = ak["transport_doc"]
    out.append(Check("transport_doc.type", t["type"], td.doc_type if td else None, "MATCH" if td and td.doc_type == t["type"] else "MISSING" if not td else "MISMATCH"))
    form = FORM_OF.get(td.form_id) if td else None
    if td is not None and td.reader:
        out.append(Check("transport_doc.form", t["form"], None, "NOT_ON_DOC", "에이전트 판독은 양식을 구분하지 않음"))
    else:
        out.append(Check("transport_doc.form", t["form"], form, "MATCH" if form == t["form"] else "MISSING" if not td else "MISMATCH"))
    for k, f in TD_FIELDS.items():
        out.append(_cmp(f"transport_doc.{k}", t[k], td.fields.get(f) if td else None, tdt))
    out.append(_cmp("transport_doc.eta", t.get("eta"), None, tdt))
    got_c = td.containers if td else []
    exp_c = t.get("containers") or []
    out.append(Check("transport_doc.containers[count]", len(exp_c), len(got_c) if td else None,
                     "MISSING" if not td else "MATCH" if len(exp_c) == len(got_c) else "MISMATCH"))
    for i, ec in enumerate(exp_c):
        gc = got_c[i] if i < len(got_c) else {}
        for k in ("no", "seal", "type"):
            out.append(_cmp(f"transport_doc.containers[{i}].{k}", ec[k], gc.get(k), tdt))
    c = ak["commercial_invoice"]
    for k, f in CI_FIELDS.items():
        out.append(_cmp(f"commercial_invoice.{k}", c[k], ci.fields.get(f) if ci else None, "CI"))
    items = ci.items if ci else []
    out.append(Check("commercial_invoice.items[count]", len(c["items"]), len(items) if ci else None,
                     "MISSING" if not ci else "MATCH" if len(c["items"]) == len(items) else "MISMATCH"))
    for i, ei in enumerate(c["items"]):
        gi = items[i] if i < len(items) else {}
        for k, f in CI_ITEM.items():
            out.append(_cmp(f"commercial_invoice.items[{i}].{k}", ei[k], gi.get(f), "CI"))
    p = ak["packing_list"]
    for k, f in PL_FIELDS.items():
        out.append(_cmp(f"packing_list.{k}", p[k], pl.fields.get(f) if pl else None, "PL"))
    out.append(_cmp("dangerous_goods", ak.get("dangerous_goods"), None, tdt))
    return out


def summarize(checks: list[Check]) -> dict[str, int]:
    s = {"MATCH": 0, "MISMATCH": 0, "MISSING": 0, "NOT_ON_DOC": 0}
    for ch in checks:
        s[ch.status] += 1
    return s
