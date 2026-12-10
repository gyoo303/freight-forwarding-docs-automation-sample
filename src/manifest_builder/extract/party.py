"""당사자 칸에서 상호 읽기(두 줄로 접힌 상호 처리, D-2026-12-10-29).

당사자 칸은 대부분 '상호 → 주소 → 전화번호' 순서다. 라벨 다음 줄부터 보고,
다음 줄이 상호의 이어짐인지 주소의 시작인지를 아래 신호로 정한다. 판단이 엇갈리면 추측하지 않고 UNKNOWN.

붙이는 신호
  A. 첫 줄은 법인격 표기로 끝나지 않는데, 다음 1~2줄까지 합치면 법인격 표기로 끝남(중간 줄에 주소 특징 없음)
     예) NINGBO VOLTRIDE ENERGY TECHNOLOGY / CO., LTD.   SAIGON GARMENT TEXTILE JOINT STOCK / COMPANY
  B. 첫 줄이 '&', 'AND', '-', ','로 끝나고 다음 줄에 주소 특징 없음
  C. 다음 줄이 지점 표시(… BRANCH / OFFICE / DIVISION)이고 주소 특징 없음
붙이지 않는 신호
  - 첫 줄이 이미 법인격 표기로 끝남(C 제외)
  - 다음 줄에 주소 특징(숫자, 도로·건물 단어, 한국 주소 접미어, 나라명)이 있음
쓰지 않는 방법: 다른 서류(CI 등)의 상호에 맞도록 줄을 붙이는 것. 당사자 불일치 검사를 무력화한다.
"""

from __future__ import annotations

import re

from .layout import Cell
from .values import Extracted, norm_space

LEGAL_END = re.compile(
    r"(\bCO\.?,?\s*LTD\.?|\bCOMPANY(\s+LIMITED)?|\bCORPORATION|\bCORP\.?|\bINC\.?|\bINCORPORATED|\bLIMITED|\bLTD\.?|\bLLC|\bL\.L\.C\.|"
    r"\bGMBH|\bG\.M\.B\.H\.|\bAG|\bKG|\bS\.?A\.?|\bS\.?R\.?L\.?|\bS\.?P\.?A\.?|\bB\.?V\.?|\bN\.?V\.?|\bJSC|\bJ\.S\.C\.|\bPLC|"
    r"\bPTE\.?\s*LTD\.?|\bPVT\.?\s*LTD\.?|\bSDN\.?\s*BHD\.?|\bK\.?K\.?)\s*$",
    re.I,
)
_ADDR_WORDS = re.compile(
    r"\b(ROAD|RD\.?|STREET|ST\.|AVENUE|AVE\.?|BOULEVARD|BLVD|LANE|DRIVE|WAY|HIGHWAY|DISTRICT|PROVINCE|CITY|TOWN|VILLAGE|"
    r"FLOOR|FL\.?|BLDG\.?|BUILDING|TOWER|ROOM|RM\.?|SUITE|UNIT|NO\.|P\.?\s?O\.?\s?BOX|ZONE|INDUSTRIAL|PARK|ESTATE|"
    r"STRASSE|STR\.|PLATZ|WEG|ALLEE|CARGO CITY|AIRPORT)\b"
    r"|-(RO|GIL|GU|SI|DO|DONG|EUP|MYEON|GUN)\b|DAERO|STRASSE\b"
    r"|\b(KOREA|CHINA|JAPAN|GERMANY|VIETNAM|VIET NAM|U\.?S\.?A\.?|SINGAPORE|TAIWAN|HONG KONG|THAILAND|INDIA|FRANCE|ITALY|NETHERLANDS)\b"
    r"|^(TEL|FAX|PHONE|EMAIL|E-MAIL)\b",
    re.I,
)
_CONT_END = re.compile(r"(&|\bAND|-|,)\s*$", re.I)
_BRANCH = re.compile(r"\b(BRANCH|OFFICE|DIVISION)\s*$", re.I)
_PASS_THROUGH = re.compile(r"^(SAME AS|TO ORDER|TO THE ORDER)", re.I)
MANIFEST_NAME_MAX = 35  # 별지 제2호·제6호 수하인 등 상호 AN..35


def is_legal_end(s: str) -> bool:
    return bool(LEGAL_END.search(s.strip()))


def is_legal_only(s: str) -> bool:
    """줄 전체가 법인격 표기뿐인지(예: 'CO., LTD.')."""
    return is_legal_end(s) and LEGAL_END.sub("", s.strip()).strip(" ,.") == ""


def looks_like_address(s: str) -> bool:
    return bool(re.search(r"\d", s) or _ADDR_WORDS.search(s))


def decide_name_lines(lines: list[str]) -> tuple[int | None, str]:
    """상호에 쓸 줄 수(1~3)와 이유. None이면 판단 불가."""
    if not lines:
        return None, "상호 줄 없음"
    l1 = lines[0]
    nxt = lines[1:3]
    if _PASS_THROUGH.match(l1) or not nxt:
        return 1, ""
    if is_legal_end(l1):
        if _BRANCH.search(nxt[0]) and not looks_like_address(nxt[0]):
            return 2, "지점 표시 줄 결합"
        return 1, ""
    # A: 1~2줄 더 보아 법인격 표기로 끝나면 결합(중간에 주소 줄이 나오면 중단)
    for k, ln in enumerate(nxt, start=1):
        if looks_like_address(ln):
            break
        if is_legal_end(" ".join(lines[: k + 1])):
            return k + 1, f"{k + 1}줄 결합(법인격 표기로 끝남)"
    # B: 첫 줄이 연결 기호로 끝남
    if _CONT_END.search(l1) and not looks_like_address(nxt[0]):
        return 2, "2줄 결합(첫 줄이 연결 기호로 끝남)"
    # 다음 줄이 주소면 첫 줄만(법인격 표기가 없는 상호도 있음)
    if looks_like_address(nxt[0]):
        return 1, ""
    return None, f"두 줄 상호 여부 판단 불가: '{l1}' / '{nxt[0]}'"


def party_name(c: Cell | None, start: int = 1) -> Extracted:
    """라벨 줄(start 앞) 다음부터 상호를 읽는다."""
    if c is None:
        return Extracted.unknown("당사자 칸 없음")
    lines = c.lines[start:]
    n, why = decide_name_lines(lines)
    if n is None:
        return Extracted(None, "UNKNOWN", " ".join(lines[:2]), c.page, c.bbox, why)
    name = norm_space(" ".join(lines[:n]))
    note = why
    if len(name) > MANIFEST_NAME_MAX:
        note = (note + "; " if note else "") + f"{len(name)}자: 적하목록 상호 칸(35자)보다 김"
    return Extracted.of(name, c, name, note)


_PHONE = re.compile(r"^(TEL|PHONE|FAX)\s*[:.]?\s*(.+)$", re.I)
_CONTACT_STOP = re.compile(r"^(TEL|PHONE|FAX|EMAIL|E-MAIL|ATTN|CONTACT|TAX ID|VAT|USCI)\b", re.I)


def party_contact(c: Cell | None, start: int = 1) -> tuple[Extracted, Extracted]:
    """상호 다음 줄부터 주소(연락처 줄 전까지)와 전화번호(TEL 줄)를 읽는다(별지 제2호 12. 송하인 주소 필수, v1.0).
    상호를 판단하지 못했거나 SAME AS·TO ORDER 칸이면 주소는 읽지 않는다."""
    if c is None:
        return Extracted.unknown("당사자 칸 없음"), Extracted.unknown("당사자 칸 없음")
    lines = c.lines[start:]
    n, _ = decide_name_lines(lines)
    if n is None:
        return Extracted.unknown("상호 줄을 정하지 못해 주소 판단 불가"), Extracted.unknown("상호 줄을 정하지 못함")
    if lines and _PASS_THROUGH.match(lines[0]):
        return Extracted.absent(f"'{lines[0]}' 칸: 주소 없음"), Extracted.absent("연락처 없음")
    rest = lines[n:]
    addr: list[str] = []
    for ln in rest:
        if _CONTACT_STOP.match(ln):
            break
        addr.append(ln)
    tel = next((m for ln in rest if (m := _PHONE.match(ln))), None)
    a = Extracted.of(norm_space(" ".join(addr)) or None, c, "\n".join(addr), "" if addr else "주소 줄 없음")
    p = Extracted.of(tel.group(2).strip() if tel else None, c, tel.group(0) if tel else "", "" if tel else "전화번호 줄 없음")
    if not tel:
        p = Extracted.absent("전화번호 줄 없음")
    return a, p
