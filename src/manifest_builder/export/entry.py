"""판단이 끝난 그래프 → 하우스 적하목록 1건(별지 제2호·제6호 칸 값). 칸마다 출처·원문 인용·상태를 남긴다(설계 3-4, v1.0).

칸 상태
  OK        값이 있고 자릿수·형식 통과
  EMPTY     조건부(C) 칸인데 서류·설정에 값이 없어 비워 둠(정상)
  INPUT     서류에 없는 값(선사·회사 제공). 사람이 입력(manifest confirm)
  CHECK     값은 있으나 판단 결과(위반·판단 불가)와 연결되거나, 줄여도 자릿수 초과·형식 오류. 사람이 확인
  CONFIRMED 사람이 확인·입력한 값(ConfirmField)
  ACCEPTED  연결된 판단 결과를 사람이 위험 감수로 넘김(OverrideFinding)

값은 서류(B/L·AWB) 그대로 쓴다. 위반이 있어도 값을 고치지 않고 CHECK로 표시만 한다(D-2026-12-10-46).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import yaml

from ..knowledge.compiler import KnowledgeBase, norm_token
from ..model.graph import OntologyGraph
from ..rules import checks as C
from ..rules.engine import RuleContext, ValidationResult, _v
from ..rules.impl import derive_special_goods_code, field_specs
from ..rules.registry import load_registry
from .shorten import shorten

ROOT = Path(__file__).resolve().parents[3]
COMPANY_YAML = ROOT / "config" / "company.yaml"
_SAME_AS = re.compile(r"^\s*SAME\s+AS\s+(CONSIGNEE|ABOVE)\b", re.I)

# 판단 결과 → 영향받는 칸(규칙 ID 기준. 카드는 refines로 이어 받음)
RULE_CELLS: dict[str, tuple[str, ...]] = {
    "R-WT-01": ("gross_kg",),
    "R-PKG-01": ("packages",),
    "R-PKG-02": ("package_code",),
    "R-SGC-01": ("special_goods_code",),
    "R-DESC-01": ("description",),
    "R-PARTY-01": ("consignee_name", "shipper_name", "notify_name"),
    "R-ID-CNTR-01": ("container_no",),
}


@dataclass(frozen=True)
class OutCell:
    key: str
    item_no: str
    name: str
    type: str
    size: int
    condition: str
    source: str
    value: str | None
    status: str
    origin: str = ""                       # 값이 온 곳(사람용)
    quote: str = ""                        # 서류 원문 인용
    note: str = ""                         # 변환·줄임·확인 사유
    refs: tuple[str, ...] = ()             # 관련 판단 결과(규칙·카드 ID)
    cards: tuple[str, ...] = ()            # 값 만들 때 쓴 카드(줄여 쓰기 등)


@dataclass
class ManifestEntry:
    case_id: str
    form: str                              # FORM2 | FORM6
    form_title: str
    cells: list[OutCell] = field(default_factory=list)
    info: dict[str, str] = field(default_factory=dict)    # 서식 칸은 아니지만 리포트·근거 시트에 보일 값(Master 번호 등)

    def cell(self, key: str) -> OutCell:
        return next(c for c in self.cells if c.key == key)

    def by_status(self, *status: str) -> list[OutCell]:
        return [c for c in self.cells if c.status in status]

    @property
    def ready(self) -> bool:
        """제출용으로 내보낼 수 있는가: INPUT·CHECK 칸 0."""
        return not self.by_status("INPUT", "CHECK")

    def to_dict(self) -> dict[str, Any]:
        return {"case_id": self.case_id, "form": self.form, "info": dict(sorted(self.info.items())),
                "cells": [asdict(c) for c in self.cells]}

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


# 적하목록 칸 → 운송서류 값(보충 판독 출처 표시용). {role}은 칸 키 앞부분(consignee/shipper/notify)
_SUPP_SOURCE = {"house_no": "house_no", "vessel_name": "vessel_or_flight", "flight_no": "vessel_or_flight",
                "consignee_name": "{role}", "shipper_name": "{role}", "notify_name": "{role}",
                "description": "description_head", "packages": "packages", "package_code": "package_unit",
                "gross_kg": "gross_weight_kg", "measurement_cbm": "measurement_cbm", "loaded_on": "on_board_date"}


def _ai_field(g: OntologyGraph, doc: Any, fieldname: str) -> bool:
    for fv in g.targets(doc, "HAS_FIELD"):
        if fv.field == fieldname:  # type: ignore[attr-defined]
            ev = g.target(fv, "SUPPORTED_BY")
            return ev is not None and ev.extractor_id == "agent_reading"  # type: ignore[attr-defined]
    return False


def load_company(path: Path = COMPANY_YAML) -> dict[str, str]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def _yymmdd(d: Any) -> str | None:
    if d is None:
        return None
    d = date.fromisoformat(str(d)) if not isinstance(d, date) else d
    return d.strftime("%y%m%d")


def _dec(x: Any, places: int) -> str | None:
    if x is None:
        return None
    return str(Decimal(str(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def _type_ok(value: str, typ: str) -> bool:
    if typ.startswith("N"):
        return re.fullmatch(r"\d+(\.\d+)?", value) is not None
    if typ.startswith("A") and not typ.startswith("AN"):
        return re.fullmatch(r"[A-Z]+", value) is not None
    return True


def build_entry(g: OntologyGraph, res: ValidationResult, kb: KnowledgeBase, ship: dict[str, Any] | None = None,
                company: dict[str, str] | None = None, confirmations: dict[str, dict[str, str]] | None = None,
                overrides: dict[str, dict[str, str]] | None = None) -> ManifestEntry:
    """confirmations: 칸 key → {value, by, reason}(ConfirmField). overrides: 판단 결과 ID → {by, reason_code, comment}(OverrideFinding)."""
    ship = ship or {}
    company = load_company() if company is None else company
    confirmations = confirmations or {}
    overrides = overrides or {}
    ctx = RuleContext(g, kb, res.as_of, load_registry(ontology=g.ont))
    form = "FORM2" if ctx.mode == "SEA" else "FORM6"
    spec = field_specs()[form]
    td, pl = ctx.tdoc, ctx.pl
    abbrev = kb.alias_map("name_abbreviation")
    raw: dict[str, tuple[Any, str, str, str]] = {}      # key → (값, 출처, 원문, 메모)

    def q(doc: Any, f: str) -> str:
        x = ctx.quote(doc, f)
        return x[2] if x else ""

    def party(role: str) -> Any:
        return g.target(td, "PARTY_ROLE", role=role) if td is not None else None

    dn = ctx.doc_name(td)
    # 에이전트 판독으로 읽은 서류는 출처에 '(AI 판독)' 표시(3-1-6, D-2026-12-10-62). 승인 조건에는 넣지 않는다
    docs = [d for d in (td, ctx.ci, ctx.pl) if d is not None]
    read_docs = [ctx.doc_name(d) for d in docs if getattr(d, "reader", None)]
    readers = sorted({str(d.reader).split(" ", 2)[-1] for d in docs if getattr(d, "reader", None)})
    if ctx.doc_name(td) in read_docs:
        dn = f"{dn}(AI 판독)"
    # 1~8 운항·관리 정보
    raw["mrn"] = (ship.get("mrn"), "shipment.yaml mrn(선사 제공)", "", "")
    raw["msn"] = (ship.get("msn"), "shipment.yaml msn(선사 제공)", "", "")
    raw["hsn"] = ("0001", "자동 부여", "", "Master별 House 일련번호. 이 건은 Master 안의 첫 House로 부여(여러 House 묶음 출력은 범위 밖)")
    raw["forwarder_name"] = (company.get("forwarder_name"), "config/company.yaml", "", "")
    raw["forwarder_code"] = (company.get("forwarder_code"), "config/company.yaml", "", "")
    conv = ctx.conveyance()
    eta = ctx.eta()
    raw["arrival_date"] = (_yymmdd(eta), f"shipment.yaml eta({_v(getattr(conv, 'eta_source', None)) or '출처 미상'})", "",
                           "ETA(예정일). 실제 입항일이 다르면 고쳐야 함" if eta else "")
    if form == "FORM2":
        raw["carrier_code"] = (ship.get("carrier_code"), "shipment.yaml carrier_code(선사 부호)", "", "")
        raw["vessel_name"] = (getattr(conv, "vessel_name", None), f"{dn} 선명·항차", q(td, "vessel_or_flight"), "항차는 별지 제2호 칸이 아님")
    else:
        fl = getattr(conv, "flight_no", None)
        m = re.match(r"^([A-Z0-9]{2})\d", fl or "")
        raw["carrier_code"] = (m.group(1) if m else None, f"{dn} 편명 앞 2자리", q(td, "vessel_or_flight"), "")
        raw["flight_no"] = (fl, f"{dn} 편명", q(td, "vessel_or_flight"), "")
    pod = g.target(ctx.shipment, "DISCHARGED_AT")
    kr = pod is not None and getattr(pod, "country", None) == "KR"
    raw["cargo_class"] = ("I" if kr else None, "양하항이 국내 → 수입화물 I", "", "" if kr else "양하항이 국내가 아니거나 확인 불가(환적 T 여부 확인)")
    # 9~12 House 번호·당사자
    raw["house_no"] = (getattr(td, "house_no", None), f"{dn} House 번호", q(td, "house_no"), "")
    for role in ("consignee", "shipper", "notify"):
        p = party(role)
        name = getattr(p, "name", None)
        addr, phone = getattr(p, "address", None), getattr(p, "phone", None)
        note, quote_name = "", q(td, role)
        if role == "notify" and name and _SAME_AS.match(name):
            c = party("consignee")
            if form == "FORM2":
                note = f"서류 '{name}' → 수하인 내용으로 기재(D-2026-12-10-41)"
                name, addr, phone = getattr(c, "name", None), getattr(c, "address", None), getattr(c, "phone", None)
            else:
                note = "별지 제6호 작성요령: 통지처와 수하인이 같으면 'SAME AS ABOVE' 기재, 이하 생략 가능"
                name, addr, phone = "SAME AS ABOVE", None, None
        raw[f"{role}_name"] = (name, f"{dn} {role}", quote_name, note)
        hint = "서류에 주소 없음. 기재요령: 정보가 없으면 국가명/도시명 기재" if role == "shipper" and not addr else ""
        raw[f"{role}_address"] = (addr, f"{dn} {role} 주소", q(td, f"{role}_address"), hint)
        raw[f"{role}_phone"] = (phone, f"{dn} {role} 전화", q(td, f"{role}_phone"), "")
    # 13 컨테이너
    cons = sorted(g.targets(ctx.shipment, "STUFFED_IN"), key=lambda c: c.container_no)  # type: ignore[attr-defined]
    multi = "컨테이너 여러 개: 회사 시스템 입력 방식 확인" if len(cons) > 1 else ""
    raw["container_no"] = (" / ".join(c.container_no for c in cons) or None, f"{dn} 컨테이너", "", multi)  # type: ignore[attr-defined]
    types = [re.sub(r"\s*\(.*\)$", "", (c.size_type or "")).replace("'", "").strip() for c in cons]  # type: ignore[attr-defined]
    raw["container_type"] = (" / ".join(t for t in types if t) or None, f"{dn} 컨테이너 규격",
                             " / ".join(c.size_type or "" for c in cons),  # type: ignore[attr-defined]
                             "; ".join(f"'{c.size_type}' → '{t}'(따옴표·괄호 표기 제거)" for c, t in zip(cons, types) if c.size_type != t))  # type: ignore[attr-defined]
    raw["seal_no"] = (" / ".join(c.seal_no for c in cons if c.seal_no) or None, f"{dn} 봉인번호", "", multi)  # type: ignore[attr-defined]
    # 14 품명·HS
    raw["description"] = (getattr(td, "description_head", None), f"{dn} 품명 첫 줄", q(td, "description_head"),
                          "적하목록 품명은 일반적인 품명을 먼저 기재(첫 줄)")
    hs = sorted({re.sub(r"\D", "", li.hs_code or "")[:6] for li in ctx.lines() if li.hs_code})  # type: ignore[attr-defined]
    hs = [h for h in hs if len(h) == 6]
    if len(hs) == 1:
        raw["hs6"] = (hs[0], "CI" + ("(AI 판독)" if "CI" in read_docs else "") + " 품목 HS 6단위(모두 같음)", "", "")
    else:
        raw["hs6"] = (None, "CI 품목 HS", "", f"CI 품목 HS 6단위가 {len(hs)}종({', '.join(hs)}): 조건부 칸이라 비워 두고 확인 필요(D-2026-12-10-44)" if hs else "")
    # 15~16 수량
    raw["packages"] = (str(td.packages) if getattr(td, "packages", None) is not None else None, f"{dn} 포장개수", q(td, "packages"), "")  # type: ignore[union-attr]
    unit = getattr(td, "package_unit", None)
    hit = kb.alias_map("package_type_code").get(norm_token(unit)) if unit else None
    raw["package_code"] = (hit[0] if hit else None, f"{dn} 포장단위 '{unit}' → 포장종류 부호" + (f"({hit[1]})" if hit else ""),
                           q(td, "package_unit"), "" if hit else f"'{unit}'의 포장종류 부호 미확정")
    raw["gross_kg"] = (_dec(getattr(td, "gross_kg", None), 3), f"{dn} 총중량", q(td, "gross_weight_kg"), "소수 셋째 자리까지")
    cbm = getattr(td, "measurement_cbm", None)
    raw["measurement_cbm"] = (_dec(cbm, 3), f"{dn} 용적", q(td, "measurement_cbm"), "소수 셋째 자리까지")
    # 17~18
    if form == "FORM2":
        code, why, _ = derive_special_goods_code(ctx)
        raw["special_goods_code"] = (code, "위험물 표기에서 도출(R-SGC-01)", "", why + ". 검역·보냉은 자동 판단 범위 밖(D-2026-12-10-37)")
    raw["loaded_on"] = (_yymmdd(ctx.loaded_on()), f"{dn} 적재일(on board)" if form == "FORM2" else f"{dn} 운항일",
                        q(td, "on_board_date"), "")

    # 보충 판독으로 채운 서류 값은 출처에 '(AI 보충 판독)' 표시(D-2026-12-10-77). 서류 전체를 판독한 경우는 위 '(AI 판독)'
    supp: list[str] = []
    for key, fname in _SUPP_SOURCE.items():
        if key in raw and td is not None and not getattr(td, "reader", None) and _ai_field(g, td, fname.format(role=key.split("_")[0])):
            v, src, quote, note = raw[key]
            raw[key] = (v, f"{src}(AI 보충 판독)", quote, note)
    for d in docs:
        if getattr(d, "reader", None):
            continue
        for fv in g.targets(d, "HAS_FIELD"):
            ev = g.target(fv, "SUPPORTED_BY")
            if ev is not None and ev.extractor_id == "agent_reading":  # type: ignore[attr-defined]
                supp.append(f"{ctx.doc_name(d)} {fv.field}")  # type: ignore[attr-defined]
    supp_readers = sorted({str(ev.extractor_version).split(" ", 2)[-1] for d in docs if not getattr(d, "reader", None)
                           for fv in g.targets(d, "HAS_FIELD") if (ev := g.target(fv, "SUPPORTED_BY")) is not None
                           and ev.extractor_id == "agent_reading"})  # type: ignore[attr-defined]
    disagree = []
    for d in docs:
        for fv in g.targets(d, "HAS_FIELD"):
            att = sorted(g.targets(fv, "HAS_ATTEMPT"), key=lambda a: a.attempt_no)  # type: ignore[attr-defined]
            if len(att) == 2 and att[0].grounded:  # type: ignore[attr-defined]
                disagree.append(f"{ctx.doc_name(d)} {fv.field}: 파서 '{att[0].quote}' / 판독 '{att[1].quote}'")  # type: ignore[attr-defined]

    # 판단 결과 → 칸
    linked: dict[str, list[str]] = {}
    for f in res.findings:
        if not f.is_issue:
            continue
        rules = [f.source] if f.kind == "RULE" else list(f.cites)
        for r in rules:
            for k in RULE_CELLS.get(r, ()):
                linked.setdefault(k, []).append(f.source)

    out: list[OutCell] = []
    for col in spec["columns"]:
        k = col["key"]
        val, origin, quote, note = raw.get(k, (None, "", "", ""))
        val = None if val is None or str(val).strip() == "" else str(val)
        base = dict(key=k, item_no=col["item_no"], name=col["name"], type=col["type"], size=int(col["size"]),
                    condition=col["condition"], source=col["source"], origin=origin, quote=quote)
        notes = [note] if note else []
        cards: tuple[str, ...] = ()
        status = "OK"
        if val is not None and col.get("shorten"):
            sh = shorten(val, int(col["size"]), abbrev)
            if sh.steps:
                notes.append(f"줄여 쓰기 '{val}' → '{sh.value}': " + "; ".join(sh.steps))
            val, cards = sh.value, sh.cards
            if not sh.ok:
                status = "CHECK"
        if val is None:
            if col["condition"] == "M":
                status = "INPUT" if col["source"] in ("SHIPMENT", "COMPANY") else "CHECK"
                notes.append("필수(M) 칸 값 없음" + (": 선사·회사 제공 값 입력 필요" if status == "INPUT" else ""))
            elif note and ("확인" in note):
                status = "CHECK"
            else:
                status = "EMPTY"
        else:
            n = C.spec_length(val, col["type"])
            if n > int(col["size"]):
                status = "CHECK"
                if not any("줄여도" in x for x in notes):
                    notes.append(f"{n}자로 {col['type']}{col['size']} 초과")
            elif n > int(col.get("size_table", n)):
                notes.append(f"{n}자: 표의 SIZE {col['size_table']} 초과, 작성요령 본문 {col['size']}자리 이내(D-2026-12-10-45)")
            if not _type_ok(val, col["type"]):
                status = "CHECK"
                notes.append(f"형식 {col['type']}에 맞지 않음")
            if multi and col.get("multi"):
                status = "CHECK"
        refs = tuple(dict.fromkeys(linked.get(k, [])))
        if refs and status in ("OK", "EMPTY"):
            status = "CHECK"
        open_refs = [r for r in refs if r not in overrides]
        if refs and not open_refs and status == "CHECK" and not any(("초과" in x or "형식" in x) for x in notes):
            status = "ACCEPTED"
            notes.append("판단 결과를 위험 감수로 넘김: " + ", ".join(f"{r}({overrides[r]['by']}, {overrides[r]['reason_code']})" for r in refs))
        if k in confirmations:
            cf = confirmations[k]
            notes.append(f"사람 확인: '{val or '(빈칸)'}' → '{cf['value'] or '(빈칸)'}' ({cf['by']}" + (f": {cf['reason']}" if cf.get("reason") else "") + ")")
            val = cf["value"] or None
            status = "CONFIRMED"
            if val is not None and C.spec_length(val, col["type"]) > int(col["size"]):
                status = "CHECK"
                notes.append(f"확인한 값도 {col['size']}자 초과")
        out.append(OutCell(**base, value=val, status=status, note="; ".join(notes), refs=refs, cards=cards))

    info = {"master_no": str(getattr(td, "master_no", "") or ""), "transport_doc": dn,
            "voyage_no": str(getattr(conv, "voyage_no", "") or "") if form == "FORM2" else "",
            "port_of_loading": getattr(g.target(ctx.shipment, "LOADED_AT"), "un_locode", None) or getattr(g.target(ctx.shipment, "LOADED_AT"), "iata_code", None) or "",
            "port_of_discharge": getattr(pod, "un_locode", None) or getattr(pod, "iata_code", None) or "",
            "read_docs": ", ".join(read_docs), "readers": ", ".join(readers),
            "supplemented": ", ".join(sorted(supp)), "supplement_readers": ", ".join(supp_readers),
            "disagreements": " | ".join(sorted(disagree))}
    return ManifestEntry(ctx.shipment.key, form, spec["title"], out, {k: v for k, v in info.items() if v})


def summary_row(e: ManifestEntry) -> list[tuple[str, str]]:
    """합계(서식 '※ 합계'): 하우스 1건 출력이라 Master·House 1건."""
    def num(k: str) -> str:
        try:
            v = e.cell(k).value
        except StopIteration:
            return ""
        return v or ""
    rows = [("Master 총개수", "1"), ("House 총개수", "1")]
    if e.form == "FORM2":
        cn = e.cell("container_no").value
        rows.append(("컨테이너 총개수", str(len(cn.split(" / "))) if cn else "0"))
    rows += [("물품 총중량", num("gross_kg"))]
    if e.form == "FORM2":
        rows.append(("물품 총용적", num("measurement_cbm")))
    rows.append(("물품 총포장개수", num("packages")))
    return rows


def with_status(e: ManifestEntry, key: str, **kw: Any) -> ManifestEntry:
    return replace(e, cells=[replace(c, **kw) if c.key == key else c for c in e.cells])
