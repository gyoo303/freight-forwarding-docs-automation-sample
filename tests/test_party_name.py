"""두 줄로 접힌 상호 읽기(D-2026-12-10-29). 샘플 PDF에는 접힌 상호가 없어 칸 텍스트로 검증한다."""

from __future__ import annotations

from decimal import Decimal

import pytest

from manifest_builder.extract.forms import _issuer
from manifest_builder.extract.layout import Cell
from manifest_builder.extract.party import is_legal_only, party_name

BB = (Decimal(0), Decimal(0), Decimal(100), Decimal(50))


def cell(*lines: str) -> Cell:
    return Cell(1, BB, "\n".join(lines))


@pytest.mark.parametrize("lines, want", [
    # 한 줄로 끝나는 상호
    (["Consignee", "DAON INTERIOR CO., LTD.", "3F, 112 SEONGSUIL-RO, SEONGDONG-GU"], "DAON INTERIOR CO., LTD."),
    (["Consignee", "MODU APPAREL", "88, SEONGSU-RO"], "MODU APPAREL"),                  # 법인격 없음 + 다음 줄 주소
    (["Consignee", "MODU APPAREL", "SEONGDONG-GU, SEOUL"], "MODU APPAREL"),             # 숫자 없는 주소
    (["Notify", "SAME AS CONSIGNEE"], "SAME AS CONSIGNEE"),
    (["Consignee", "SEOUL TRADING CO., LTD."], "SEOUL TRADING CO., LTD."),               # 다음 줄 없음
    # 접힌 상호
    (["Shipper", "NINGBO VOLTRIDE ENERGY TECHNOLOGY", "CO., LTD.", "NO. 66 KEJI ROAD"], "NINGBO VOLTRIDE ENERGY TECHNOLOGY CO., LTD."),
    (["Shipper", "SAIGON GARMENT TEXTILE JOINT STOCK", "COMPANY", "12F, 235 NGUYEN VAN CU STREET"], "SAIGON GARMENT TEXTILE JOINT STOCK COMPANY"),
    (["Shipper", "RHEIN MESSTECHNIK UND KALIBRIER", "GMBH", "INDUSTRIESTRASSE 27"], "RHEIN MESSTECHNIK UND KALIBRIER GMBH"),
    (["Shipper", "ASIA PACIFIC PRECISION ENGINEERING", "AND MACHINERY MANUFACTURING", "CO., LTD.", "NO. 1 ROAD"],
     "ASIA PACIFIC PRECISION ENGINEERING AND MACHINERY MANUFACTURING CO., LTD."),        # 3줄
    (["Consignee", "KIM & LEE TRADING &", "PARTNERS", "SEOUL, KOREA"], "KIM & LEE TRADING & PARTNERS"),  # 연결 기호
    (["Consignee", "HANBIT GLOBAL LOGISTICS CO., LTD.", "BUSAN BRANCH", "1, JUNGANG-DAERO"], "HANBIT GLOBAL LOGISTICS CO., LTD. BUSAN BRANCH"),
])
def test_party_name(lines, want):
    x = party_name(cell(*lines))
    assert (x.value, x.status) == (want, "EXTRACTED")
    if len(want) > 35:
        assert "35자" in x.note


def test_ambiguous_is_unknown_not_guessed():
    x = party_name(cell("Consignee", "HANBIT GLOBAL", "LOGISTICS GROUP", "SEOUL"))
    assert x.value is None and x.status == "UNKNOWN" and "판단 불가" in x.note


def test_address_line_is_never_joined():
    # 주소 줄이 끼면 그 뒤에 법인격 표기가 있어도 붙이지 않는다
    x = party_name(cell("Shipper", "NINGBO VOLTRIDE", "NO. 66 KEJI ROAD", "CO., LTD."))
    assert x.value == "NINGBO VOLTRIDE"


def test_issuer_wrapped():
    c = cell("B/L No. MHSHA26120418", "MINGHAI", "MULTIMODAL TRANSPORT BILL OF LADING",
             "MINGHAI INTERNATIONAL LOGISTICS", "(SHANGHAI) CO., LTD.", "RM 1806, 399 SICHUAN MIDDLE ROAD")
    assert _issuer(c).value == "MINGHAI INTERNATIONAL LOGISTICS (SHANGHAI) CO., LTD."


def test_legal_only():
    assert is_legal_only("CO., LTD.") and is_legal_only("GMBH") and not is_legal_only("DAON CO., LTD.")


def test_joined_name_passes_grounding():
    from manifest_builder.extract.values import verify_grounding
    name = "NINGBO VOLTRIDE ENERGY TECHNOLOGY CO., LTD."
    assert verify_grounding(name, name, "Shipper\nNINGBO VOLTRIDE ENERGY TECHNOLOGY\nCO., LTD.\nNO. 66 KEJI ROAD") is None
