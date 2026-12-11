"""양식별 파서(라벨 앵커 기반, 결정론). 설계 3-1 "양식 파서 우선".

양식 5종: HBL_A(FIATA형), HBL_B(선사 Combined Transport형), HAWB(IATA 600a), CI_KITA, PL_KITA.
규칙
- 값은 라벨이 있는 칸(또는 머리 행 아래 칸)에서만 읽는다. 페이지 전체 텍스트를 훑어 "비슷한 것"을 찾지 않는다
- 못 읽으면 UNKNOWN(추측 금지). 양식에 원래 없는 항목은 ABSENT
- 모든 값에 원문 인용(quote)과 칸 좌표를 붙인다 → verify_grounding 으로 검사
"""

from __future__ import annotations

import re
from dataclasses import replace
from decimal import Decimal
from typing import Callable

from .layout import Cell, Page, PdfDoc, below_cell, find_cell, row_cells
from .locations import awb_header_airport, resolve
from .party import is_legal_end, is_legal_only, looks_like_address, party_contact, party_name
from .values import (
    Extracted, ExtractedDoc, flight_date, norm_space, parse_doc_date, to_decimal, to_int,
)

CONTAINER_RX = re.compile(r"\b([A-Z]{4}\d{7})\b")
LEGAL_FORM_RX = re.compile(r"\b(CO\.?,?\s*LTD\.?|GMBH|INC\.?|LIMITED|LTD\.?|JSC|JOINT STOCK COMPANY|CORP\.?)\s*$", re.I)
# 운송서류 품명란에서 품명이 아닌 줄(운임 조건, 운송 형태, 적재 표시, 컨테이너 요약)
_DESC_STOP = re.compile(r'^"?FREIGHT (COLLECT|PREPAID)"?$|^(CY|CFS)/(CY|CFS)$|^(SHIPPED|LADEN) ON BOARD|^DIMS\b|^VOL\b', re.I)
_DESC_SKIP_HEAD = re.compile(r"^\d+\s+X\s+", re.I)
# CI·PL(KITA형) 칸 라벨 앞 동그라미 번호(①→NFKC '1'). 스캔 판독·다른 양식에서는 번호가 빠지기도 해서 번호는 없어도 되게 한다.
# 값이 아니라 칸을 찾는 표지라 틀린 값이 생기지 않는다(라벨 글자는 그대로 맞아야 함, D-2026-12-10-54)
TOTAL_RX = r"TOTAL\s*:?\s*$"     # 합계 행 첫 칸. 스캔본은 ':'를 놓치기도 함(D-2026-12-10-54)
NO_TS_RX = re.compile(r"N/?A|NIL|NONE|-+", re.I)
_N = r"(?:\d{1,2}\s*)?"
DG_RX = re.compile(r"\bUN\s?\d{4}\b|\bCLASS\s?[1-9](\.\d)?\b|\bIMDG\b|\bDANGEROUS GOODS\b", re.I)


# ── 공통 도우미 ──────────────────────────────────────
def _after_label(c: Cell | None, n: int = 1) -> tuple[str | None, str]:
    """라벨 줄 다음 n번째 줄(1 = 바로 아래)."""
    if c is None or len(c.lines) <= n:
        return None, ""
    return c.lines[n], c.lines[n]


def _field_line(c: Cell | None, rx: str) -> tuple[str | None, str]:
    """칸 안에서 'LABEL: 값' 형식 줄을 찾는다."""
    if c is None:
        return None, ""
    for ln in c.lines:
        m = re.search(rx, ln, re.I)
        if m:
            return m.group(1).strip(), ln
    return None, ""


def _text(c: Cell | None, line_value: tuple[str | None, str], note: str = "") -> Extracted:
    v, q = line_value
    return Extracted.of(norm_space(v) if v else None, c, q, note)


def _issuer(c: Cell | None) -> Extracted:
    """발행자 칸에서 법인격 표기로 끝나는 첫 줄 = 발행 회사명."""
    if c is None:
        return Extracted.unknown("발행자 칸 없음")
    for i, ln in enumerate(c.lines):
        if LEGAL_FORM_RX.search(ln) and not ln.upper().startswith(("ISSUED", "NEGOTIABLE")):
            prev = c.lines[i - 1] if i > 0 else ""
            # 접힌 상호의 둘째 줄('(SHANGHAI) CO., LTD.' 또는 'CO., LTD.'만)이면 앞줄과 합친다
            if prev and (ln.startswith("(") or is_legal_only(ln)) \
                    and not is_legal_end(prev) and not looks_like_address(prev) and not prev.upper().startswith(("ISSUED", "NEGOTIABLE", "BILL OF")):
                name = norm_space(prev + " " + ln)
                return Extracted.of(name, c, name, "2줄 결합(발행자명)")
            return Extracted.of(norm_space(ln), c, ln)
    return Extracted.of(None, c, "", "법인격 표기가 있는 회사명 줄을 찾지 못함")


def _split_value(page: Page, c: Cell, right_label: str) -> tuple[str, str]:
    """한 칸에 라벨 두 개가 나란히 있는 경우(예: '(14) 선박 (15) 적재항') 값 줄을 두 라벨로 나눈다.

    값 줄의 단어를 큰 간격(글자 높이의 1.5배 초과)으로 덩어리 짓고, 덩어리 시작 x가 어느 라벨 시작에 더 가까운지로 나눈다.
    (스캔본은 값이 오른쪽 라벨보다 약간 왼쪽에서 시작하기도 해서, 라벨 사이 한 점으로 자르면 틀린다)
    """
    words = page.words(c.bbox)
    label_word = next((w for w in words if w["text"] == right_label), None)
    if label_word is None:
        return "", ""
    same_line = [w for w in words if abs(w["top"] - label_word["top"]) < 2]
    label_bottom = max(w["bottom"] for w in same_line)
    left_x0 = min(w["x0"] for w in same_line)
    vals = sorted((w for w in words if w["top"] > label_bottom + 0.5), key=lambda w: (round(w["top"]), w["x0"]))
    rows: list[list[dict]] = []
    for w in vals:
        if rows and abs(w["top"] - rows[-1][0]["top"]) < 3:
            rows[-1].append(w)
        else:
            rows.append([w])
    left, right = [], []
    for r in rows:
        r.sort(key=lambda w: w["x0"])
        groups: list[list[dict]] = [[r[0]]]
        for w in r[1:]:
            prev = groups[-1][-1]
            gap_limit = (prev["bottom"] - prev["top"]) * 1.5
            if w["x0"] - prev["x1"] > gap_limit:
                groups.append([w])
            else:
                groups[-1].append(w)
        for g in groups:
            x0 = g[0]["x0"]
            (right if abs(x0 - label_word["x0"]) < abs(x0 - left_x0) else left).extend(x["text"] for x in g)
    return " ".join(left), " ".join(right)


def _goods(doc: PdfDoc, header: str) -> Cell | None:
    hit = below_cell(doc, header)
    return hit[1] if hit else None


def _description(c: Cell | None) -> tuple[Extracted, Extracted]:
    if c is None:
        return Extracted.unknown("품명 칸 없음"), Extracted.unknown("품명 칸 없음")
    lines = list(c.lines)
    if lines and _DESC_SKIP_HEAD.match(lines[0]):
        lines = lines[1:]
    out = []
    for ln in lines:
        if _DESC_STOP.search(ln):
            break
        out.append(ln)
    if not out:
        return Extracted.of(None, c, ""), Extracted.of(None, c, "")
    full = " ".join(out)
    return Extracted.of(full, c, full), Extracted.of(out[0], c, out[0])


def _dg_declared(desc: Extracted, c: Cell | None) -> Extracted:
    """품명란에 UN번호·IMDG Class 표기가 있는지(화인 칸은 보지 않음, 설계 2-1)."""
    if desc.status != "EXTRACTED":
        return Extracted.unknown("품명을 읽지 못해 판단 불가")
    hit = DG_RX.search(desc.value)
    return Extracted.of(bool(hit), c, hit.group(0) if hit else desc.value, status="DERIVED")


def _qty_unit(c: Cell | None) -> tuple[Extracted, Extracted]:
    """'186\\nCTNS' / '12\\nWOODEN\\nCASES' → (186, 'CTNS')."""
    if c is None or not c.lines:
        return Extracted.unknown("포장개수 칸 없음"), Extracted.unknown("포장개수 칸 없음")
    n = to_int(c.lines[0])
    unit = norm_space(" ".join(c.lines[1:])) or None
    q = norm_space(" ".join(c.lines))
    return Extracted.of(n, c, q), Extracted.of(unit, c, q)


def _measure(c: Cell | None, unit_rx: str) -> Extracted:
    if c is None or not c.lines:
        return Extracted.unknown("칸 없음")
    joined = " ".join(c.lines)
    m = re.match(rf"([\d,]+(?:\.\d+)?)\s*(?:{unit_rx})?\s*$", joined, re.I)
    return Extracted.of(to_decimal(m.group(1)) if m else None, c, joined)


def _containers(c: Cell | None, form: str) -> list[dict[str, Extracted]]:
    if c is None:
        return []
    out = []
    lines = c.lines
    for i, ln in enumerate(lines):
        m = CONTAINER_RX.match(ln)
        if not m:
            continue
        no = m.group(1)
        if form == "HBL_A":  # 'HGLU4812069/CN7731205' + '1 X 40'HC'
            seal = ln.split("/", 1)[1].strip() if "/" in ln else None
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            tm = re.match(r"\d+\s+X\s+(.+)$", nxt)
            ctype, tq = (tm.group(1).strip(), nxt) if tm else (None, "")
        else:  # HBL_B: 'ECSU2077145' / 'SEAL DE0418832' / "40'HC (CONSOL)"
            sm = re.match(r"SEAL\s+(\S+)", lines[i + 1]) if i + 1 < len(lines) else None
            seal = sm.group(1) if sm else None
            nxt = lines[i + 2] if i + 2 < len(lines) else ""
            ctype, tq = (nxt, nxt) if re.match(r"\d{2}'", nxt) else (None, "")
        out.append({
            "no": Extracted.of(no, c, ln),
            "seal": Extracted.of(seal, c, ln if form == "HBL_A" else (lines[i + 1] if i + 1 < len(lines) else "")),
            "type": Extracted.of(ctype, c, tq),
        })
    return out


def _load_type_from_move(c: Cell | None, line: str | None) -> Extracted:
    """운송 형태 → 적재 형태. CY/CY = FCL, CFS/CFS = LCL. 그 밖의 조합은 판단하지 않음(D-2026-12-10-23)."""
    if line is None:
        return Extracted.unknown("운송 형태(CY/CFS) 표기를 찾지 못함")
    v = {"CY/CY": "FCL", "CFS/CFS": "LCL"}.get(line.replace(" ", "").upper())
    return Extracted.of(v, c, line, "" if v else f"운송 형태 '{line}'로 FCL/LCL을 정하지 않음", status="DERIVED")


# ── 운송서류 ─────────────────────────────────────────
def _party(f: dict, key: str, c: Cell | None) -> None:
    """운송서류 당사자 칸: 상호 + 주소·전화번호(적하목록 12번 칸)."""
    f[key] = party_name(c)
    f[f"{key}_address"], f[f"{key}_phone"] = party_contact(c)


def parse_hbl_a(doc: PdfDoc) -> ExtractedDoc:
    out = _new(doc, "HBL", "HBL_A")
    f = out.fields
    top = find_cell(doc, r"B/L No\.")
    f["house_no"] = _text(top, _field_line(top, r"^B/L No\.\s*(\S+)"))
    f["master_no"] = _text(top, _field_line(top, r"MBL NO\.?:\s*(\S+)"))
    f["issuer"] = _issuer(top)
    for key, label in (("shipper", r"Shipper$"), ("consignee", r"Consignee"), ("notify", r"Notify")):
        _party(f, key, find_cell(doc, label))
    c = find_cell(doc, r"Ocean vessel")
    f["vessel_or_flight"] = _text(c, _after_label(c))
    _ports(f, doc, find_cell(doc, r"Port of loading"), find_cell(doc, r"Port of discharge"), "SEA")
    f["transshipment"] = Extracted.absent("양식 A에는 환적항 칸이 없음")
    c = find_cell(doc, r"Shipped on board")
    v, q = _field_line(c, r"DATE:\s*(.+)$")
    f["on_board_date"] = Extracted.of(parse_doc_date(v) if v else None, c, q)
    _goods_fields(out, doc, r"Container No\./Seal No\.", r"Number and kind", r"Description of goods", r"Gross weight", r"Measurement", "HBL_A")
    desc_cell = _goods(doc, r"Description of goods")
    mv = next((ln for ln in (desc_cell.lines if desc_cell else []) if re.fullmatch(r"(CY|CFS)/(CY|CFS)", ln)), None)
    f["load_type"] = _load_type_from_move(desc_cell, mv)
    return out


def parse_hbl_b(doc: PdfDoc) -> ExtractedDoc:
    out = _new(doc, "HBL", "HBL_B")
    f = out.fields
    c = find_cell(doc, r"\(5\) Document No")
    f["house_no"] = _text(c, _after_label(c))
    c = find_cell(doc, r"\(5A\)")
    f["master_no"] = _text(c, _after_label(c))
    issuer_cell = next((x for p in doc.pages for x in p.cells() if any("BILL OF LADING" == ln for ln in x.lines)), None)
    f["issuer"] = _issuer(issuer_cell)
    for key, label in (("shipper", r"\(2\) Shipper"), ("consignee", r"\(3\) Consignee"), ("notify", r"\(4\) Notify")):
        _party(f, key, find_cell(doc, label))
    page = doc.pages[0]
    c14 = find_cell(doc, r"\(14\)")
    vessel, pol = _split_value(page, c14, "(15)") if c14 else ("", "")
    f["vessel_or_flight"] = Extracted.of(vessel or None, c14, vessel)
    c16 = find_cell(doc, r"\(16\)")
    pod, _ = _split_value(page, c16, "(17)") if c16 else ("", "")
    f["port_of_loading"] = _port(pol, c14, "SEA")
    f["port_of_discharge"] = _port(pod, c16, "SEA")
    ct = find_cell(doc, r"\(11\) Transshipment")
    names = ct.lines[1:] if ct else []
    if len(names) == 1 and NO_TS_RX.fullmatch(names[0]):     # 'N/A' = 환적 없음(D-2026-12-10-55)
        f["transshipment"] = Extracted.of([], ct, names[0], "환적 없음 표기", status="EXTRACTED")
    elif not names:
        f["transshipment"] = Extracted.of([], ct, "", status="EXTRACTED") if ct else Extracted.unknown("환적 칸 없음")
    else:
        rs = [resolve(n, "SEA") for n in names]
        ok = all(r.code for r in rs)
        notes = "; ".join(f"{n}: {r.how}" for n, r in zip(names, rs))
        x = Extracted.of([r.code for r in rs] if ok else None, ct, "\n".join(names), notes, status="DERIVED")
        f["transshipment"] = x if ok else replace(x, candidates=tuple(c for r in rs if not r.code for c in r.candidates))
    desc_cell = _goods(doc, r"\(20\)")
    obd = None
    if desc_cell:      # 선적 도장(기울어진 글자 줄)을 먼저, 없으면 본문 줄에서 찾는다(D-2026-12-10-78)
        for lines in (list(desc_cell.stamps), desc_cell.lines):
            for i, ln in enumerate(lines):
                if ln.upper().startswith("SHIPPED ON BOARD") and i + 1 < len(lines) and obd is None:
                    obd = (parse_doc_date(lines[i + 1]), lines[i + 1])
    f["on_board_date"] = Extracted.of(obd[0] if obd else None, desc_cell, obd[1] if obd else "", "" if obd else "SHIPPED ON BOARD 표시 없음")
    _goods_fields(out, doc, r"\(18\)", r"\(19\)", r"\(20\)", r"\(21\)", r"\(22\)", "HBL_B")
    c = find_cell(doc, r"\(10\) Type of move")
    f["load_type"] = _load_type_from_move(c, _after_label(c)[0])
    return out


def _port(name: str | None, c: Cell | None, mode: str) -> Extracted:
    """서류의 항구·공항 표기(근거) → 코드(DERIVED). 하나로 정해지지 않으면 UNKNOWN + 후보·나라(extract/locations.py)."""
    if not name:
        return Extracted.of(None, c, "", "항구명 없음")
    r = resolve(name, mode)
    x = Extracted.of(r.code, c, name, r.how, status="DERIVED")
    return replace(x, candidates=r.candidates, country=r.country)


def _air_cross_check(f: dict, doc: PdfDoc) -> None:
    """항공 교차 확인(D-2026-12-10-33): 출발 공항 = AWB 맨 위 줄 코드, 도착 공항 = Routing 마지막 'to' 코드. 다르면 확인 불가."""
    page = doc.pages[0]
    hdr = awb_header_airport(page.text)
    pol = f["port_of_loading"]
    if hdr:
        if pol.value and pol.value != hdr:
            f["port_of_loading"] = replace(pol, value=None, status="UNKNOWN", candidates=tuple(sorted({pol.value, hdr})),
                                           note=f"공항 칸 {pol.value}와 AWB 번호 줄 출발 공항 {hdr}가 다름(사람 확인)")
        elif pol.value:
            f["port_of_loading"] = replace(pol, note=f"{pol.note}; AWB 번호 줄 출발 공항 {hdr}와 일치")
        else:
            f["port_of_loading"] = replace(pol, note=f"{pol.note}; AWB 번호 줄 출발 공항 코드는 {hdr}",
                                           candidates=tuple(dict.fromkeys([*pol.candidates, hdr])))
    dep = find_cell(doc, r"Airport of Departure")
    if dep is None:
        return
    legs = sorted((x for x in page.cells() if x.lines and x.lines[0].lower() == "to" and x.bbox[1] == dep.bbox[3] and len(x.lines) > 1),
                  key=lambda x: x.bbox[0])
    route = [x.lines[1].split()[0] for x in legs if re.fullmatch(r"[A-Z]{3}", x.lines[1].split()[0])]
    pod = f["port_of_discharge"]
    if route and pod.value and route[-1] != pod.value:
        f["port_of_discharge"] = replace(pod, value=None, status="UNKNOWN", candidates=tuple(sorted({pod.value, route[-1]})),
                                         note=f"공항 칸 {pod.value}와 Routing 마지막 도착 {route[-1]}가 다름(사람 확인)")
    elif route and pod.value:
        via = f", 경유 {'·'.join(route[:-1])}" if len(route) > 1 else ""
        f["port_of_discharge"] = replace(pod, note=f"{pod.note}; Routing 마지막 도착 {route[-1]}와 일치{via}")


def _ports(f: dict, doc: PdfDoc, cl: Cell | None, cd: Cell | None, mode: str) -> None:
    for key, c in (("port_of_loading", cl), ("port_of_discharge", cd)):
        f[key] = _port(_after_label(c)[0], c, mode)


def _goods_fields(out: ExtractedDoc, doc: PdfDoc, cn: str, pk: str, ds: str, gw: str, ms: str, form: str) -> None:
    f = out.fields
    out.containers = _containers(_goods(doc, cn), form)
    f["packages"], f["package_unit"] = _qty_unit(_goods(doc, pk))
    dc = _goods(doc, ds)
    f["description"], f["description_head"] = _description(dc)
    f["dg_declared"] = _dg_declared(f["description"], dc)
    f["gross_weight_kg"] = _measure(_goods(doc, gw), "KGS|KG")
    f["measurement_cbm"] = _measure(_goods(doc, ms), "CBM|M3")


def parse_hawb(doc: PdfDoc) -> ExtractedDoc:
    out = _new(doc, "HAWB", "HAWB")
    f = out.fields
    page = doc.pages[0]
    m = re.search(r"HAWB NO\.\s*(\S+)", page.text)
    f["house_no"] = Extracted(m.group(1), "EXTRACTED", m.group(0), 1) if m else Extracted.unknown("HAWB NO. 표기 없음")
    acc = find_cell(doc, r"Accounting Information")
    v, q = _field_line(acc, r"MAWB:\s*([\d\- ]+)$")
    f["master_no"] = Extracted.of(re.sub(r"\s+", "", v) if v else None, acc, q, "공백 제거(999-8765 4321 → 999-87654321)")
    f["notify"] = _text(acc, _field_line(acc, r"NOTIFY:\s*(.+)$"))
    for key, label in (("shipper", r"Shipper's Name"), ("consignee", r"Consignee's Name")):
        _party(f, key, find_cell(doc, label))
    f["issuer"] = party_name(find_cell(doc, r"Issuing Carrier's Agent"))
    _ports(f, doc, find_cell(doc, r"Airport of Departure"), find_cell(doc, r"Airport of Destination"), "AIR")
    _air_cross_check(f, doc)
    f["transshipment"] = Extracted.absent("항공 하우스는 환적 칸 대신 Routing 칸. 샘플은 직항")
    c = find_cell(doc, r"Requested Flight/Date")
    fl, fq = _after_label(c)
    f["vessel_or_flight"] = Extracted.of(fl, c, fq)
    ex = find_cell(doc, r".*\bExecuted on") or next((x for p in doc.pages for x in p.cells() if any("Executed on" in ln for ln in x.lines)), None)
    dl = next((ln for ln in (ex.lines if ex else []) if parse_doc_date(ln)), None)
    issue = parse_doc_date(dl) if dl else None
    f["issue_date"] = Extracted.of(issue, ex, dl or "")
    fd = flight_date(fl.split("/")[1], issue) if fl and "/" in fl and issue else None
    f["on_board_date"] = Extracted.of(fd, c, fq, "운항일(일·월) + 발행일 연도(D-2026-12-10-24)", status="DERIVED")
    pcs = _goods(doc, r"No\. of Pieces")
    f["packages"] = Extracted.of(to_int(pcs.lines[0]) if pcs and pcs.lines else None, pcs, pcs.lines[0] if pcs and pcs.lines else "")
    f["package_unit"] = Extracted.absent("AWB 'No. of Pieces' 칸에는 포장종류가 없음")
    f["gross_weight_kg"] = _measure(_goods(doc, r"Gross Weight$"), "K|KG|KGS")
    f["measurement_cbm"] = Extracted.absent("AWB에는 화물 용적 칸이 없음. 품명란 'VOL: … M3'은 치수로 계산한 부피라 용적으로 쓰지 않음")
    dc = _goods(doc, r"Nature and Quantity")
    f["description"], f["description_head"] = _description(dc)
    f["dg_declared"] = _dg_declared(f["description"], dc)
    f["load_type"] = Extracted("CONSOL", "DERIVED", "House Air Waybill", 1, None, "House AWB는 혼재화물")
    return out


# ── CI / PL ──────────────────────────────────────────
def parse_ci(doc: PdfDoc) -> ExtractedDoc:
    out = _new(doc, "CI", "CI_KITA")
    f = out.fields
    c = find_cell(doc, rf"{_N}No\. & date of invoice")
    f["invoice_no"] = _text(c, _after_label(c))
    d, dq = _after_label(c, 2)
    f["invoice_date"] = Extracted.of(parse_doc_date(d) if d else None, c, dq)
    f["shipper"] = party_name(find_cell(doc, rf"{_N}Shipper"))
    f["consignee"] = party_name(find_cell(doc, rf"{_N}For account"))
    rm = find_cell(doc, rf"{_N}Remarks")
    f["incoterms"] = _text(rm, _field_line(rm, r"TERMS OF DELIVERY:\s*(.+)$"))
    f["origin"] = _text(rm, _field_line(rm, r"COUNTRY OF ORIGIN:\s*(.+)$"))
    total = row_cells(doc, TOTAL_RX)
    last = next((x for x in reversed(total or []) if x is not None), None)
    tm = re.fullmatch(r"([A-Z]{3})\s+([\d,]+\.\d{2})", " ".join(last.lines)) if last else None
    f["currency"] = Extracted.of(tm.group(1) if tm else None, last, " ".join(last.lines) if last else "")
    f["total_amount"] = Extracted.of(to_decimal(tm.group(2)) if tm else None, last, " ".join(last.lines) if last else "")
    out.items = _ci_items(doc, f["incoterms"].value)
    return out


def _ci_items(doc: PdfDoc, incoterms: str | None) -> list[dict[str, Extracted]]:
    dc, qc, pc, ac = (_goods(doc, h) for h in (rf"{_N}Description", rf"{_N}Quantity", rf"{_N}Unit price", rf"{_N}Amount"))
    if dc is None:
        return []
    lines = list(dc.lines)
    if incoterms and lines and norm_space(lines[0]) == incoterms:  # 품목 위 가격조건 줄
        lines = lines[1:]
    items, buf = [], []
    for ln in lines:
        m = re.match(r"HS CODE:\s*(\S+)", ln)
        if m:
            desc = " ".join(buf)
            items.append({"desc": Extracted.of(desc or None, dc, desc), "hs": Extracted.of(m.group(1), dc, ln)})
            buf = []
        else:
            buf.append(ln)
    qty = qc.lines if qc else []
    price = pc.lines if pc else []
    amt = ac.lines if ac else []
    for i, it in enumerate(items):
        qm = re.fullmatch(r"([\d,]+(?:\.\d+)?)\s+([A-Z]+)", qty[i]) if i < len(qty) else None
        pm = re.fullmatch(r"[A-Z]{3}\s+([\d,]+\.\d+)", price[i]) if i < len(price) else None
        am = re.fullmatch(r"[A-Z]{3}\s+([\d,]+\.\d+)", amt[i]) if i < len(amt) else None
        it["qty"] = Extracted.of(to_decimal(qm.group(1)) if qm else None, qc, qty[i] if i < len(qty) else "")
        it["unit"] = Extracted.of(qm.group(2) if qm else None, qc, qty[i] if i < len(qty) else "")
        it["unit_price"] = Extracted.of(to_decimal(pm.group(1)) if pm else None, pc, price[i] if i < len(price) else "")
        it["amount"] = Extracted.of(to_decimal(am.group(1)) if am else None, ac, amt[i] if i < len(amt) else "")
    return items


def _under(header: Cell, row: list[Cell | None]) -> Cell | None:
    """머리 칸과 x 범위가 겹치는 행의 칸(합계 행처럼 칸 병합이 다른 경우)."""
    hx0, hx1 = header.bbox[0], header.bbox[2]
    mid = (hx0 + hx1) / 2
    for c in row:
        if c is not None and c.bbox[0] <= mid <= c.bbox[2]:
            return c
    return None


def parse_pl(doc: PdfDoc) -> ExtractedDoc:
    out = _new(doc, "PL", "PL_KITA")
    f = out.fields
    f["consignee"] = party_name(find_cell(doc, rf"{_N}Consignee"))
    total = row_cells(doc, TOTAL_RX) or []
    for key, header in (("packages", rf"{_N}Packages"), ("net_weight_kg", rf"{_N}Net weight"),
                        ("gross_weight_kg", rf"{_N}Gross"), ("measurement_cbm", rf"{_N}Measurement")):
        hit = below_cell(doc, header)
        cell = _under(hit[0], total) if hit else None
        if key == "packages":
            f["packages"], f["package_unit"] = _qty_unit(cell)
        else:
            f[key] = _measure(cell, "KGS|CBM")
    mk = _goods(doc, rf"{_N}Shipping marks")
    marks = " ".join(mk.lines) if mk and mk.lines else None
    f["marks"] = Extracted.of(marks, mk, marks or "", "" if marks else "화인 칸 없음")   # 포장개수 대조용(R-PKG-01, D-2026-12-10-38)
    return out


# ── 판별 ─────────────────────────────────────────────
FORMS: dict[str, tuple[Callable[[PdfDoc], bool], Callable[[PdfDoc], ExtractedDoc]]] = {
    "HBL_A": (lambda d: "MULTIMODAL TRANSPORT BILL OF LADING" in d.text(), parse_hbl_a),
    "HBL_B": (lambda d: "FOR COMBINED TRANSPORT OR PORT TO PORT SHIPMENT" in d.text(), parse_hbl_b),
    "HAWB": (lambda d: "House Air Waybill" in d.text(), parse_hawb),
    "CI_KITA": (lambda d: d.text().lstrip().startswith("COMMERCIAL INVOICE"), parse_ci),
    "PL_KITA": (lambda d: d.text().lstrip().startswith("PACKING LIST"), parse_pl),
}


class UnknownForm(ValueError):
    pass


def detect_form(doc: PdfDoc) -> str:
    hits = [k for k, (test, _) in FORMS.items() if test(doc)]
    if len(hits) != 1:
        raise UnknownForm(f"{doc.path.name}: 양식을 하나로 정하지 못함({hits or '해당 없음'})")
    return hits[0]


def _new(doc: PdfDoc, doc_type: str, form_id: str) -> ExtractedDoc:
    return ExtractedDoc(doc_type, form_id, doc.path.name, doc.sha256, doc.has_text_layer)


def parse_document(doc: PdfDoc) -> ExtractedDoc:
    return FORMS[detect_form(doc)][1](doc)


__all__ = ["parse_document", "detect_form", "UnknownForm", "FORMS", "Decimal"]
