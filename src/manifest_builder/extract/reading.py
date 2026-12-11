"""에이전트 판독(새 5단계, 설계 3-1-6, D-2026-12-10-59~).

스캔본과 처음 보는 양식의 서류는 스킬 실행 에이전트가 페이지 전체를 한 번 읽어 판독 JSON을 낸다.
`manifest`는 AI를 부르지 않는다. 판독을 준비(페이지 이미지·지침)하고, 받은 판독을 검사·저장하고, 서류 값으로 바꾼다.

- 지침: `.agents/skills/manifest-builder/references/reading_instructions.md` (버전 = READING_VERSION)
- 저장: `readings/<파일해시16>-r<버전>.json`(MANIFEST_READINGS로 위치 변경). 같은 파일·같은 지침 버전이면 다시 읽지 않는다(재현성)
- 값 변환: 기존 변환(날짜, 항구 코드, 당사자 상호 길이, 품명 범위)을 그대로 쓰고, 숫자는 칸 종류별 형식이 맞아야 받는다
- 서류 간 대조로 값을 버리지 않는다. 불일치는 판단 규칙이 위반으로 잡는다(D-2026-12-10-61)
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from .locations import awb_header_airport, resolve
from .values import Extracted, ExtractedDoc, flight_date, norm_space, parse_doc_date, to_decimal, to_int

ROOT = Path(__file__).resolve().parents[3]
READING_VERSION = 1
INSTRUCTIONS = ROOT / ".agents" / "skills" / "manifest-builder" / "references" / "reading_instructions.md"
READINGS_DIR = Path(os.environ.get("MANIFEST_READINGS", ROOT / "readings"))
EXTRACTOR_ID = "agent_reading"
FORM_ID = "AGENT_READING"

DOC_TYPE_OF = {"HBL": "BILL_OF_LADING", "HAWB": "AIR_WAYBILL", "CI": "COMMERCIAL_INVOICE", "PL": "PACKING_LIST"}
KEYS: dict[str, dict[str, tuple[str, ...]]] = {
    "BILL_OF_LADING": {"fields": (
        "bl_no", "master_bl_no", "issuer_name", "shipper_name", "shipper_address", "shipper_phone", "consignee_name",
        "consignee_address", "consignee_phone", "notify_party", "notify_address", "notify_phone", "vessel_voyage",
        "place_of_receipt", "port_of_loading", "port_of_discharge", "place_of_delivery", "type_of_move", "transshipment",
        "on_board_date", "packages_count", "packages_unit", "goods_description", "gross_weight", "gross_weight_unit",
        "measurement", "measurement_unit", "marks", "issue_place", "issue_date"), "items": (),
        "containers": ("container_no", "seal_no", "size_type")},
    "AIR_WAYBILL": {"fields": (
        "awb_no", "hawb_no", "mawb_no", "issuer_name", "shipper_name", "shipper_address", "shipper_phone", "consignee_name",
        "consignee_address", "consignee_phone", "notify_party", "airport_of_departure", "airport_of_destination", "routing",
        "flight_date", "packages_count", "gross_weight", "gross_weight_unit", "chargeable_weight", "goods_description",
        "issue_date", "issue_place"), "items": (), "containers": ("container_no", "seal_no", "size_type")},
    "COMMERCIAL_INVOICE": {"fields": (
        "invoice_no", "invoice_date", "shipper_name", "consignee_name", "notify_party", "marks", "terms_of_delivery",
        "country_of_origin", "vessel", "total_quantity", "total_quantity_unit", "total_amount", "total_currency"),
        "items": ("description", "hs_code", "quantity", "quantity_unit", "unit_price", "currency", "amount"),
        "containers": ("container_no", "seal_no", "size_type")},
    "PACKING_LIST": {"fields": (
        "invoice_no", "invoice_date", "shipper_name", "consignee_name", "vessel", "departure_date", "container_no", "seal_no",
        "marks", "total_quantity", "total_quantity_unit", "total_packages", "total_packages_unit", "total_net_weight",
        "total_gross_weight", "total_measurement"),
        "items": ("description", "pkg_no", "quantity", "quantity_unit", "packages", "packages_unit", "net_weight", "gross_weight", "measurement"),
        "containers": ("container_no", "seal_no", "size_type")},
}
STATUSES = ("READ", "UNREADABLE", "NOT_ON_DOC")

# 숫자 형식(칸 종류별). 쉼표는 3자리 묶음만. 형식이 다르면 확인 불가(고쳐 읽지 않음)
_TH = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
FORMATS = {"COUNT": (rf"{_TH}", "정수(소수점 없음)"), "MEASURE": (rf"{_TH}\.\d{{1,3}}|{_TH}", "정수 또는 소수부 1~3자리"),
           "AMOUNT": (rf"{_TH}\.\d{{2}}", "소수 2자리"), "PRICE": (rf"{_TH}\.\d{{2,4}}", "소수 2~4자리")}


class ReadingError(ValueError):
    pass


# ── 저장 ─────────────────────────────────────────────
def reading_key(sha256: str) -> str:
    return f"{sha256[:16]}-r{READING_VERSION}"


def reading_path(sha256: str, readings_dir: Path | None = None) -> Path:
    return (readings_dir or READINGS_DIR) / f"{reading_key(sha256)}.json"


def load_reading(sha256: str, readings_dir: Path | None = None) -> dict[str, Any] | None:
    p = reading_path(sha256, readings_dir)
    if not p.exists():
        return None
    rec = json.loads(p.read_text(encoding="utf-8"))
    if rec.get("key") != reading_key(sha256) or rec.get("sha256") != sha256:
        return None
    return rec


def validate(reading: dict[str, Any], doc_type: str) -> list[str]:
    """판독 JSON 검사. 비어 있으면 통과. doc_type은 파일명 서류 종류(HBL/HAWB/CI/PL)."""
    errs: list[str] = []
    want = DOC_TYPE_OF.get(doc_type)
    if reading.get("doc_type") != want:
        errs.append(f"doc_type이 '{reading.get('doc_type')}'(파일명 서류 종류 {doc_type} → {want} 이어야 함)")
        return errs
    spec = KEYS[want]

    def check(where: str, obj: Any, keys: tuple[str, ...]) -> None:
        if not isinstance(obj, dict):
            errs.append(f"{where}: 객체가 아님")
            return
        for k in keys:
            if k not in obj:
                errs.append(f"{where}.{k}: 키 없음")
        for k, v in obj.items():
            if k not in keys:
                errs.append(f"{where}.{k}: 지침에 없는 키")
                continue
            if not isinstance(v, dict) or v.get("status") not in STATUSES or not isinstance(v.get("text", ""), str):
                errs.append(f"{where}.{k}: 값 객체 형식 오류")
                continue
            if v["status"] != "NOT_ON_DOC":
                b = v.get("bbox")
                if not (isinstance(b, list) and len(b) == 4 and all(isinstance(x, (int, float)) and 0 <= x <= 1000 for x in b)
                        and b[0] < b[2] and b[1] < b[3]):
                    errs.append(f"{where}.{k}: bbox는 0~1000 좌표 [x0,y0,x1,y1]")
            if v["status"] == "READ" and not v.get("text", "").strip():
                errs.append(f"{where}.{k}: READ인데 text 없음")

    check("fields", reading.get("fields"), spec["fields"])
    for i, it in enumerate(reading.get("items") or []):
        check(f"items[{i}]", it, spec["items"])
    for i, c in enumerate(reading.get("containers") or []):
        check(f"containers[{i}]", c, spec["containers"])
    if spec["items"] == () and reading.get("items"):
        errs.append("items: 이 서류 종류에는 품목 표 키가 없음")
    return errs


def save_reading(pdf_path: Path, sha256: str, doc_type: str, reading: dict[str, Any], reader: str,
                 readings_dir: Path | None = None, read_at: str | None = None) -> Path:
    errs = validate(reading, doc_type)
    if errs:
        raise ReadingError(f"{pdf_path.name}: 판독 형식 오류 {len(errs)}건: " + "; ".join(errs[:10]))
    if not reader.strip():
        raise ReadingError("판독자(모델 이름)를 적어야 함")
    rec = {"key": reading_key(sha256), "file": pdf_path.name, "sha256": sha256, "doc_type": doc_type,
           "reading_version": READING_VERSION, "reader": reader.strip(),
           "read_at": read_at or datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"), "reading": reading}
    p = reading_path(sha256, readings_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return p


# ── 판독 → 서류 값 ───────────────────────────────────
class _R:
    """판독 값 하나를 Extracted로 바꾸는 도우미. bbox는 0~1000 → PDF 좌표(pt)."""

    def __init__(self, obj: dict[str, Any], width: Decimal, height: Decimal):
        self.obj, self.w, self.h = obj or {}, width, height

    def raw(self, k: str) -> tuple[str, str, tuple[Decimal, ...] | None]:
        v = self.obj.get(k) or {"status": "NOT_ON_DOC", "text": ""}
        b = v.get("bbox")
        bb = None
        if b and len(b) == 4:
            q = Decimal("0.01")
            bb = (Decimal(str(b[0])) * self.w / 1000, Decimal(str(b[1])) * self.h / 1000,
                  Decimal(str(b[2])) * self.w / 1000, Decimal(str(b[3])) * self.h / 1000)
            bb = tuple(x.quantize(q) for x in bb)
        return v.get("status", "NOT_ON_DOC"), v.get("text", "") or "", bb

    def lines(self, k: str) -> list[str]:
        st, t, _ = self.raw(k)
        return [ln.strip() for ln in t.split("\n") if ln.strip()] if st == "READ" else []

    def make(self, k: str, value: Any, *, note: str = "", status: str = "EXTRACTED", absent_ok: bool = False,
             quote: str | None = None, **extra: Any) -> Extracted:
        st, t, bb = self.raw(k)
        if st == "NOT_ON_DOC":
            return Extracted.absent("판독: 서류에 없음") if absent_ok else Extracted.unknown("판독: 서류에 없다고 답함")
        if st == "UNREADABLE":
            return Extracted(None, "UNKNOWN", t, 1, bb, "판독 불가(에이전트가 흐리거나 확실하지 않다고 답함)")
        if value is None:
            return Extracted(None, "UNKNOWN", quote if quote is not None else t, 1, bb, note or "판독 값을 변환하지 못함", **extra)
        return Extracted(value, status, quote if quote is not None else t, 1, bb, note, **extra)

    def text(self, k: str, absent_ok: bool = False) -> Extracted:
        st, t, _ = self.raw(k)
        return self.make(k, norm_space(t) or None, absent_ok=absent_ok)

    def num(self, k: str, kind: str, conv=to_decimal, absent_ok: bool = False) -> Extracted:
        st, t, _ = self.raw(k)
        v = norm_space(t)
        rx, desc = FORMATS[kind]
        if st == "READ" and not re.fullmatch(rx, v):
            return self.make(k, None, note=f"[판독] 숫자 형식이 맞지 않음('{v}', 기대 형식: {desc}). 고쳐 읽지 않고 확인 불가")
        return self.make(k, conv(v) if st == "READ" else None, absent_ok=absent_ok)

    def date(self, k: str) -> Extracted:
        st, t, _ = self.raw(k)
        d = parse_doc_date(t) if st == "READ" else None
        return self.make(k, d, note="" if d else "날짜 형식을 읽지 못함")

    def port(self, k: str, mode: str) -> Extracted:
        st, t, _ = self.raw(k)
        name = norm_space(t)
        if st != "READ" or not name:
            return self.make(k, None)
        r = resolve(name, mode)
        return self.make(k, r.code, note=r.how, status="DERIVED", candidates=r.candidates, country=r.country)


def _name(r: _R, k: str) -> Extracted:
    from .party import MANIFEST_NAME_MAX

    x = r.text(k)
    if x.value and len(x.value) > MANIFEST_NAME_MAX:
        from dataclasses import replace
        x = replace(x, note=f"{len(x.value)}자: 적하목록 상호 칸(35자)보다 김")
    return x


def _description(r: _R, k: str) -> tuple[Extracted, Extracted]:
    from .forms import _DESC_SKIP_HEAD, _DESC_STOP

    lines = r.lines(k)
    if lines and _DESC_SKIP_HEAD.match(lines[0]):
        lines = lines[1:]
    out = []
    for ln in lines:
        if _DESC_STOP.search(ln):
            break
        out.append(ln)
    full = " ".join(out) or None
    return r.make(k, full, quote=full or ""), r.make(k, out[0] if out else None, quote=out[0] if out else "")


def _dg(desc: Extracted) -> Extracted:
    from .forms import DG_RX

    if desc.status != "EXTRACTED":
        return Extracted.unknown("품명을 읽지 못해 판단 불가")
    hit = DG_RX.search(desc.value)
    return Extracted(bool(hit), "DERIVED", hit.group(0) if hit else desc.value, desc.page, desc.bbox)


def _parties(f: dict[str, Extracted], r: _R, roles: tuple[str, ...]) -> None:
    from .party import _PASS_THROUGH

    for role in roles:
        nk = "notify_party" if role == "notify" else f"{role}_name"
        f[role] = _name(r, nk)
        name = f[role].value or ""
        if role == "notify" and "notify_address" not in r.obj:      # 항공 판독은 통지처 주소 키가 없음
            continue
        if _PASS_THROUGH.match(name):
            f[f"{role}_address"], f[f"{role}_phone"] = Extracted.absent(f"'{name}' 칸: 주소 없음"), Extracted.absent("연락처 없음")
            continue
        f[f"{role}_address"] = r.text(f"{role}_address", absent_ok=True)
        f[f"{role}_phone"] = r.text(f"{role}_phone", absent_ok=True)


_NO_TS = re.compile(r"N/?A|NIL|NONE|-+", re.I)
_CNTR = re.compile(r"[A-Z]{4}\d{7}")


def _containers(reading: dict[str, Any], w: Decimal, h: Decimal) -> list[dict[str, Extracted]]:
    out = []
    for c in reading.get("containers") or []:
        r = _R(c, w, h)
        st, t, _ = r.raw("container_no")
        no = norm_space(t)
        seal = re.sub(r"^SEAL\s*[:.]?\s*", "", norm_space(r.raw("seal_no")[1]), flags=re.I)
        out.append({"no": r.make("container_no", no if _CNTR.fullmatch(no) else None, note="" if _CNTR.fullmatch(no) else "컨테이너 번호 형식이 아님"),
                    "seal": r.make("seal_no", seal or None), "type": r.text("size_type")})
    return out


def to_doc(rec: dict[str, Any], pdf_path: Path, width: Decimal, height: Decimal, has_text_layer: bool) -> ExtractedDoc:
    """저장된 판독 → ExtractedDoc(양식 파서 결과와 같은 키)."""
    dt, reading = rec["doc_type"], rec["reading"]
    doc = ExtractedDoc(dt, FORM_ID, pdf_path.name, rec["sha256"], has_text_layer,
                       reader=f"{EXTRACTOR_ID} r{rec['reading_version']} {rec['reader']}")
    r = _R(reading.get("fields") or {}, width, height)
    f = doc.fields
    if dt == "HBL":
        f["house_no"], f["master_no"], f["issuer"] = r.text("bl_no"), r.text("master_bl_no"), r.text("issuer_name")
        _parties(f, r, ("shipper", "consignee", "notify"))
        f["vessel_or_flight"] = r.text("vessel_voyage")
        f["port_of_loading"], f["port_of_discharge"] = r.port("port_of_loading", "SEA"), r.port("port_of_discharge", "SEA")
        names = r.lines("transshipment")
        if len(names) == 1 and _NO_TS.fullmatch(names[0]):
            f["transshipment"] = r.make("transshipment", [], note="환적 없음 표기")
        elif not names:
            f["transshipment"] = r.make("transshipment", None, absent_ok=True)
        else:
            rs = [resolve(n, "SEA") for n in names]
            ok = all(x.code for x in rs)
            f["transshipment"] = r.make("transshipment", [x.code for x in rs] if ok else None, status="DERIVED",
                                        note="; ".join(f"{n}: {x.how}" for n, x in zip(names, rs)),
                                        candidates=() if ok else tuple(c for x in rs if not x.code for c in x.candidates))
        f["on_board_date"] = r.date("on_board_date")
        f["packages"], f["package_unit"] = r.num("packages_count", "COUNT", to_int), r.text("packages_unit")
        f["description"], f["description_head"] = _description(r, "goods_description")
        f["dg_declared"] = _dg(f["description"])
        f["gross_weight_kg"], f["measurement_cbm"] = r.num("gross_weight", "MEASURE"), r.num("measurement", "MEASURE")
        mv = norm_space(r.raw("type_of_move")[1]).replace(" ", "").upper()
        lt = {"CY/CY": "FCL", "CFS/CFS": "LCL"}.get(mv)
        f["load_type"] = r.make("type_of_move", lt, status="DERIVED",
                                note="" if lt else f"운송 형태 '{mv}'로 FCL/LCL을 정하지 않음(D-2026-12-10-23)")
        doc.containers = _containers(reading, width, height)
    elif dt == "HAWB":
        f["house_no"] = r.text("hawb_no")
        st, t, _ = r.raw("mawb_no")
        f["master_no"] = r.make("mawb_no", re.sub(r"\s+", "", t) or None, note="공백 제거")
        f["notify"] = r.text("notify_party")
        _parties(f, r, ("shipper", "consignee"))
        f["issuer"] = r.text("issuer_name")
        f["port_of_loading"], f["port_of_discharge"] = r.port("airport_of_departure", "AIR"), r.port("airport_of_destination", "AIR")
        hdr = awb_header_airport(r.raw("awb_no")[1])
        pol = f["port_of_loading"]
        if hdr and pol.value and pol.value != hdr:
            from dataclasses import replace
            f["port_of_loading"] = replace(pol, value=None, status="UNKNOWN", candidates=tuple(sorted({pol.value, hdr})),
                                           note=f"공항 칸 {pol.value}와 AWB 번호 줄 출발 공항 {hdr}가 다름(사람 확인)")
        f["transshipment"] = Extracted.absent("항공 하우스는 환적 칸 대신 Routing 칸")
        fl = norm_space(r.raw("flight_date")[1])
        f["vessel_or_flight"] = r.text("flight_date")
        f["issue_date"] = r.date("issue_date")
        issue = f["issue_date"].value
        fd = flight_date(fl.split("/")[1], issue) if "/" in fl and issue else None
        f["on_board_date"] = r.make("flight_date", fd, status="DERIVED", note="운항일(일·월) + 발행일 연도(D-2026-12-10-24)")
        f["packages"] = r.num("packages_count", "COUNT", to_int)
        f["package_unit"] = Extracted.absent("AWB 'No. of Pieces' 칸에는 포장종류가 없음")
        f["gross_weight_kg"] = r.num("gross_weight", "MEASURE")
        f["measurement_cbm"] = Extracted.absent("AWB에는 화물 용적 칸이 없음")
        f["description"], f["description_head"] = _description(r, "goods_description")
        f["dg_declared"] = _dg(f["description"])
        f["load_type"] = Extracted("CONSOL", "DERIVED", "House Air Waybill", 1, None, "House AWB는 혼재화물")
    elif dt == "CI":
        f["invoice_no"], f["invoice_date"] = r.text("invoice_no"), r.date("invoice_date")
        f["shipper"], f["consignee"] = _name(r, "shipper_name"), _name(r, "consignee_name")
        f["incoterms"], f["origin"] = r.text("terms_of_delivery"), r.text("country_of_origin")
        f["currency"], f["total_amount"] = r.text("total_currency"), r.num("total_amount", "AMOUNT")
        for it in reading.get("items") or []:
            ri = _R(it, width, height)
            doc.items.append({"desc": ri.text("description"), "hs": ri.text("hs_code"), "qty": ri.num("quantity", "COUNT"),
                              "unit": ri.text("quantity_unit"), "unit_price": ri.num("unit_price", "PRICE"),
                              "amount": ri.num("amount", "AMOUNT")})
    elif dt == "PL":
        f["consignee"] = _name(r, "consignee_name")
        f["packages"], f["package_unit"] = r.num("total_packages", "COUNT", to_int), r.text("total_packages_unit")
        f["net_weight_kg"] = r.num("total_net_weight", "MEASURE")
        f["gross_weight_kg"] = r.num("total_gross_weight", "MEASURE")
        f["measurement_cbm"] = r.num("total_measurement", "MEASURE")
        f["marks"] = r.text("marks")
    return doc


def reading_text(rec: dict[str, Any]) -> str:
    """근거 검사용 원문(스캔본): 판독 값 전체. 값과 인용이 서로 맞는지만 확인된다."""
    rd = rec["reading"]
    objs = list((rd.get("fields") or {}).values()) + [v for it in rd.get("items") or [] for v in it.values()] + \
        [v for c in rd.get("containers") or [] for v in c.values()]
    return "\n".join(v.get("text", "") for v in objs if isinstance(v, dict))
