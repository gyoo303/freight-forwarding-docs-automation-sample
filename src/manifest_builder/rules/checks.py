"""규칙 판단에 쓰는 순수 함수(설계 2-3 Functions). 그래프를 모르고 값만 받는다. 모두 결정론, 금액·중량은 Decimal."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .legal import load_imdg, near_groups, needs_human_region_check


# ── 번호 체크디짓 ────────────────────────────────────
def validate_awb_no(no: str) -> tuple[bool | None, str]:
    """MAWB 번호 = 항공사 3자리 + 일련번호 7자리 + 체크디짓 1자리(일련번호 mod 7). 형식이 아니면 (False, 사유)."""
    m = re.fullmatch(r"(\d{3})-?\s*(\d{7})(\d)", re.sub(r"\s+", "", no or ""))
    if not m:
        return False, f"MAWB 번호 형식(3자리-8자리 숫자)이 아님: {no!r}"
    want = int(m.group(2)) % 7
    if int(m.group(3)) != want:
        return False, f"MAWB {no}: 일련번호 {m.group(2)} mod 7 = {want}인데 체크디짓이 {m.group(3)} (올바른 번호 {m.group(1)}-{m.group(2)}{want})"
    return True, f"MAWB {no}: 체크디짓 {want} 일치"


def _iso6346_values() -> dict[str, int]:
    out, n = {}, 10
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if n % 11 == 0:          # 11의 배수(11, 22, 33)는 건너뜀
            n += 1
        out[ch] = n
        n += 1
    return out


_ISO = _iso6346_values()


def validate_container_no(no: str) -> tuple[bool, str]:
    """ISO 6346: 소유자 3자리 + 장비 구분(U/J/Z) + 일련번호 6자리 + 체크디짓."""
    c = (no or "").replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{3}[UJZ]\d{7}", c):
        return False, f"컨테이너 번호 형식(영문 4자리 + 숫자 7자리)이 아님: {no!r}"
    total = sum((_ISO[ch] if ch.isalpha() else int(ch)) * (2 ** i) for i, ch in enumerate(c[:10]))
    want = total % 11 % 10
    if int(c[10]) != want:
        return False, f"컨테이너 {c}: 체크디짓이 {c[10]}인데 계산값은 {want}"
    return True, f"컨테이너 {c}: 체크디짓 {want} 일치"


# ── 중량·포장 ───────────────────────────────────────
def weight_diff_ratio(bl: Decimal, pl: Decimal) -> Decimal | None:
    """|운송서류 - P/L| / P/L. P/L이 0이면 None."""
    bl, pl = Decimal(bl), Decimal(pl)
    return None if pl == 0 else abs(bl - pl) / pl


def pct(x: Decimal) -> str:
    return f"{(x * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"


_MARKS_RANGE = re.compile(r"\b(?:C/NO|C/N|CASE NO|CTN NO|CARTON NO|PKG NO|NO)\.?\s*(\d+)\s*-\s*(\d+)\b", re.I)


def marks_count(marks: str | None) -> tuple[int | None, str]:
    """화인의 번호 범위(예: 'CASE NO. 1-14') → 개수 14. 범위가 없거나 둘 이상이면 None."""
    hits = _MARKS_RANGE.findall(marks or "")
    if len(hits) != 1:
        return None, ""
    a, b = map(int, hits[0])
    return (b - a + 1 if b >= a else None), _MARKS_RANGE.search(marks or "").group(0)  # type: ignore[union-attr]


# ── 위험물(특수화물코드) ─────────────────────────────
_UN = re.compile(r"\bUN\s?(\d{4})\b")
_CLASS = re.compile(r"\b(?:CLASS|CL\.?|IMO|IMDG)\s*([1-9](?:\.[1-6])?)\b")


@dataclass(frozen=True)
class DgSignal:
    source: str          # 어느 서류·칸에서 봤는지
    un: str | None
    imdg_class: str | None
    text: str


def dg_signals(texts: list[tuple[str, str]]) -> list[DgSignal]:
    """(출처, 원문) 목록에서 UN 번호·IMDG 등급 표기를 찾는다. 등급이 없으면 샘플 UN 번호 표에서 찾는다(없으면 None)."""
    imdg = load_imdg()
    un_class = {u["un"]: u["class"] for u in imdg["un_numbers"]}
    valid = {c["code"] for c in imdg["classes"]}
    out = []
    for src, t in texts:
        up = (t or "").upper()
        uns = _UN.findall(up)
        cls = [c for c in _CLASS.findall(up) if c in valid]
        if not uns and not cls:
            continue
        for un in uns or [None]:
            c = cls[0] if cls else (un_class.get(un) if un else None)
            out.append(DgSignal(src, f"UN{un}" if un else None, c, t))
    return out


def special_goods_code(signals: list[DgSignal]) -> tuple[str | None, str]:
    """위험물 표기 → 특수화물코드(IMDG 등급). 없으면 'NO'. 등급이 서로 다르면 쉼표로 모두(D-2026-12-10-07). 등급을 모르면 None."""
    if not signals:
        return "NO", "위험물 표기 없음"
    classes = sorted({s.imdg_class for s in signals if s.imdg_class})
    if not classes:
        return None, f"UN 번호 {sorted({s.un for s in signals if s.un})}의 IMDG 등급을 표기·참조표에서 찾지 못함"
    return ",".join(classes), f"{', '.join(sorted({s.un for s in signals if s.un}) or ['UN 번호 없음'])} → 등급 {', '.join(classes)}"


# ── 기한 ───────────────────────────────────────────
@dataclass(frozen=True)
class DeadlineCalc:
    basis: str               # 사람이 읽을 기준
    due: date | None
    is_estimate: bool
    warning_basis: bool      # 경고 판정에 쓰는 기한인지(D-2026-12-10-35)
    note: str = ""


def region_of(mode: str, country: str | None) -> tuple[str | None, str]:
    """('NEAR' | 'DEFAULT' | None(판단 불가), 설명)."""
    if not country:
        return None, "적재 국가를 확인하지 못함"
    if needs_human_region_check(country):
        return None, f"{country}: 원문에 근거리 범위 정의가 없는 지역(러시아 극동 등). 사람 확인(D-2026-12-10-09)"
    group = "SEA_NEAR" if mode == "SEA" else "AIR_NEAR"
    return ("NEAR", f"{country}: {group}") if group in near_groups(country) else ("DEFAULT", f"{country}: 근거리 지역 아님")


def submit_deadlines(mode: str, region: str, loaded_on: date | None, eta: date | None) -> list[DeadlineCalc]:
    """제출 기한(날짜 단위). 시각을 모르므로 'N시간 전'은 24시간 = 1일, 24시간 미만은 같은 날로 본다(D-2026-12-10-35).
    해상: ① 고시 본문(제8조①, 적재일 기준 추정) ② 부칙 경과조치(입항 기준) → ②를 경고 기준으로.
    항공: 제21조①(근거리 출항 전 / 그 외 입항 4시간 전) 하나."""
    out: list[DeadlineCalc] = []
    if mode == "SEA":
        if region == "NEAR":
            out.append(DeadlineCalc("고시 본문 제8조제1항 단서: 적재항 출항 전(출항일 = 적재일로 추정)", loaded_on, True, False))
            out.append(DeadlineCalc("부칙 경과조치: 근거리는 선박 입항 시까지(입항일 당일, 시각 미상)", eta, False, True,
                                    "" if eta else "ETA 필요"))
        else:
            out.append(DeadlineCalc("고시 본문 제8조제1항: 적재 24시간 전(적재일 기준 추정)",
                                    loaded_on - timedelta(days=1) if loaded_on else None, True, False))
            out.append(DeadlineCalc("부칙 경과조치: 선박 입항 24시간 전", eta - timedelta(days=1) if eta else None, False, True,
                                    "" if eta else "ETA 필요"))
    else:
        if region == "NEAR":
            out.append(DeadlineCalc("제21조제1항 단서: 적재항에서 항공기 출항 전(운항일)", loaded_on, True, True))
        else:
            out.append(DeadlineCalc("제21조제1항: 항공기 입항 4시간 전(입항일 당일, 시각 미상)", eta, False, True,
                                    "" if eta else "ETA 필요"))
    return out


def correction_deadline(mode: str, arrival: date | None) -> date | None:
    """정정신청 기한(그 밖의 사유): 해상 제12조제3항제3호·항공 제25조제3항제2호, 입항일부터 60일 이내."""
    return arrival + timedelta(days=60) if arrival else None


# ── 서식 칸 ────────────────────────────────────────
def spec_length(value: object, data_type: str) -> int:
    """서식 SIZE와 비교할 길이. N(숫자)은 숫자 자릿수(쉼표·소수점 제외), 그 밖은 글자 수."""
    s = value.isoformat() if isinstance(value, date) else str(value)
    return len(re.sub(r"\D", "", s)) if data_type.startswith("N") else len(s)
