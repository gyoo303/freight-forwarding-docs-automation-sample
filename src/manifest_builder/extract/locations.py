"""항구·공항 표기 해석(D-2026-12-10-31~33). 유사도 추측 없이 정해진 순서로만 코드를 정한다.

해석 순서(해상·항공 공통)
1. 서류에 코드가 직접 있으면(괄호 안 또는 칸 전체) 참조 목록으로 검증한다.
   - 해상 5자리 UN/LOCODE: 항만 기능이 있어야 인정. 항만이 아니면 사내 장소 카드가 관행 코드로 인정한 경우만(CNSHA 등)
   - 항공 3자리 IATA: 공항 목록(국토교통부 세계공항 정보). 공항이 아니면 도시 코드 목록(SEL 등) → 종류 CITY
   - 항공 4자리 ICAO: 공항 목록에서 IATA로 바꿈. IATA가 없으면 국가만 확정
   - 중복 코드: 같은 나라 안의 중복이면 국가만 확정, 나라가 다르면 확인 불가(후보 표시)
2. 표기 정리: 발음부호 제거, 대문자, 기호 → 공백, PORT·PT·TERMINAL·AIRPORT·INTL 등 제거, 끝의 나라명 → 국가코드
3. 사내 장소 카드(alias, target location_code)에 있으면 그 코드
4. 이름 + 국가 + 종류(해상 항만 / 항공 공항)로 찾아 코드가 하나일 때만. 괄호 안 터미널명이 있으면 먼저 찾음
5. 그 밖에는 확인 불가(code=None). 후보가 있으면 candidates, 나라가 하나로 정해지면 country
기한 판정은 국가만 쓰므로, 코드가 확인 불가여도 country가 있으면 판정할 수 있다.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
CODES = ROOT / "reference_data" / "codes"
UNLOCODE_INDEX = CODES / "locations_unlocode.csv"
AIRPORTS_CSV = CODES / "airports.csv"
CITY_CODES_CSV = CODES / "iata_city_codes.csv"
COUNTRY_NAMES_CSV = CODES / "country_names.csv"

ALIAS_TARGET = "location_code"
NOISE_WORDS = {"PORT", "PT", "SEAPORT", "TERMINAL", "AIRPORT", "APT", "INTL", "INTERNATIONAL"}


@dataclass(frozen=True)
class Resolution:
    code: str | None                 # 해상 UN/LOCODE 5자리, 항공 IATA 3자리(도시면 도시 코드)
    kind: str | None                 # SEAPORT | AIRPORT | CITY
    country: str | None              # 코드가 없어도 나라가 하나로 정해지면 채움
    how: str                         # 사람이 읽을 해석 경로 또는 실패 사유
    candidates: tuple[str, ...] = ()
    dk_id: str | None = None         # 사내 장소 카드로 정해졌으면 카드 ID
    icao: str | None = None


# ── 표기 정리 ───────────────────────────────────────
def norm_name(s: str) -> str:
    """발음부호 제거, 대문자, 영숫자 외 공백, THE 제거. reference_data/scripts/build_location_refs.py 와 같은 규칙."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).upper().replace("&", " AND ").replace("'", "")
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    s = re.sub(r"\bTHE\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def name_key(s: str) -> str:
    """지명 비교 키: norm_name + 'PORT OF' 및 PORT·TERMINAL·AIRPORT 같은 단어 제거 + 공백 제거('HoChiMinh' 대응)."""
    words = norm_name(s)
    words = re.sub(r"^PORT OF\b", "", words)
    return "".join(w for w in words.split() if w not in NOISE_WORDS)


# ── 참조 목록 ───────────────────────────────────────
def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@lru_cache(maxsize=1)
def _un_rows() -> list[dict[str, str]]:
    return _read(UNLOCODE_INDEX)


@lru_cache(maxsize=1)
def unlocode() -> dict[str, dict[str, str]]:
    """코드 → 첫 행. 벨기에·핀란드 등은 한 코드에 두 언어 이름 행이 있음(이름 찾기에는 둘 다 씀)."""
    out: dict[str, dict[str, str]] = {}
    for r in _un_rows():
        out.setdefault(r["locode"], r)
    return out


@lru_cache(maxsize=1)
def _un_by_name() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in _un_rows():
        if r["is_seaport"] == "Y":
            codes = out.setdefault(name_key(r["name_ascii"]), [])
            if r["locode"] not in codes:
                codes.append(r["locode"])
    return out


@lru_cache(maxsize=1)
def airports() -> list[dict[str, str]]:
    return _read(AIRPORTS_CSV)


@lru_cache(maxsize=1)
def _ap_index() -> tuple[dict[str, list[dict[str, str]]], dict[str, list[dict[str, str]]], dict[str, list[dict[str, str]]]]:
    by_iata: dict[str, list[dict[str, str]]] = {}
    by_icao: dict[str, list[dict[str, str]]] = {}
    by_name: dict[str, list[dict[str, str]]] = {}
    for a in airports():
        if a["iata"]:
            by_iata.setdefault(a["iata"], []).append(a)
        if a["icao"]:
            by_icao.setdefault(a["icao"], []).append(a)
        for k in {name_key(a["city"]), name_key(a["name"])}:
            if k:
                by_name.setdefault(k, []).append(a)
    return by_iata, by_icao, by_name


def airport(iata: str) -> dict[str, str] | None:
    """중복 없는 IATA 코드만 돌려준다."""
    rows = _ap_index()[0].get(iata, [])
    return rows[0] if len(rows) == 1 else None


@lru_cache(maxsize=1)
def city_codes() -> dict[str, dict[str, str]]:
    return {r["city_code"]: r for r in _read(CITY_CODES_CSV)}


@lru_cache(maxsize=1)
def _countries() -> dict[str, str]:
    return {r["name"]: r["country"] for r in _read(COUNTRY_NAMES_CSV)}


def country_of(text: str) -> str | None:
    return _countries().get(norm_name(text))


def code_country(code: str, mode: str) -> str | None:
    """참조 목록 기준 코드의 나라. 모르는 코드면 None."""
    if mode == "SEA":
        r = unlocode().get(code)
        return r["country"] if r else None
    a = airport(code)
    if a:
        return a["country"]
    c = city_codes().get(code)
    return c["country"] if c else None


# ── 사내 장소 카드 ──────────────────────────────────
@lru_cache(maxsize=1)
def card_aliases() -> dict[str, dict[str, tuple[str, str]]]:
    """active 장소 카드 → {mode: {정리한 표기: (코드, 카드 ID)}}. experimental 카드는 값을 바꾸지 않으므로 넣지 않음(D-2026-12-10-13)."""
    from ..knowledge.compiler import compile_knowledge   # 순환 import 방지

    return aliases_from_cards(compile_knowledge().by_status("active"))


def aliases_from_cards(cards: list[Any]) -> dict[str, dict[str, tuple[str, str]]]:
    out: dict[str, dict[str, tuple[str, str]]] = {"SEA": {}, "AIR": {}}
    for c in cards:
        if c.type != "alias" or c.data.get("target") != ALIAS_TARGET:
            continue
        for mode in c.scope.get("mode") or []:
            for canon, variants in (c.data.get("map") or {}).items():
                for v in variants:
                    out[str(mode)].setdefault(name_key(v), (canon, c.dk_id))
    return out


# ── 해석 ───────────────────────────────────────────
def _fits(code: str, mode: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{2}[A-Z2-9]{3}", code)) if mode == "SEA" else bool(re.fullmatch(r"[A-Z0-9]{3,4}", code))


def _many(rows: list[dict[str, str]], label: str, what: str) -> Resolution:
    countries = sorted({a["country"] for a in rows})
    cands = tuple(sorted(f"{a['iata'] or a['icao']}({a['country']}, {a['name']})" for a in rows))
    if len(countries) == 1:
        return Resolution(None, None, countries[0], f"{what} '{label}'가 같은 나라 공항 {len(rows)}곳에 해당해 공항은 확인 불가(국가만 확정)", cands)
    return Resolution(None, None, None, f"{what} '{label}'가 여러 나라 공항에 해당해 확인 불가", cands)


def _airport_res(a: dict[str, str], how: str) -> Resolution:
    if not a["iata"]:
        return Resolution(None, None, a["country"], f"{how} → IATA 코드 없는 공항({a['name']}). 적하목록은 IATA 코드를 쓰므로 국가만 확정",
                          (f"{a['icao']}({a['country']}, {a['name']})",))
    return Resolution(a["iata"], "AIRPORT", a["country"], how, icao=a["icao"] or None)


def _by_code(code: str, mode: str, aliases: dict[str, tuple[str, str]]) -> Resolution | None:
    """서류에 적힌 코드를 참조 목록으로 검증. 목록에 없는 코드면 None."""
    if mode == "SEA":
        r = unlocode().get(code)
        if r is None:
            return None
        if r["is_seaport"] == "Y":
            return Resolution(code, "SEAPORT", r["country"], "서류의 UN/LOCODE(항만 확인)")
        practice = sorted({dk for canon, dk in aliases.values() if canon == code})
        if practice:
            return Resolution(code, "SEAPORT", r["country"], f"서류의 UN/LOCODE. 공식 목록상 항만 기능 없음({r['name_ascii']}), 사내 카드 {practice[0]}가 관행 코드로 인정", dk_id=practice[0])
        return Resolution(None, None, r["country"], f"UN/LOCODE {code}는 공식 목록상 항만이 아님({r['name_ascii']}). 관행 코드로 쓰려면 사내 장소 카드 필요", (code,))
    by_iata, by_icao, _ = _ap_index()
    if len(code) == 3:
        rows = by_iata.get(code, [])
        if len(rows) == 1:
            return _airport_res(rows[0], "서류의 IATA 공항 코드(공항 목록 확인)")
        if rows:
            return _many(rows, code, "IATA 코드")
        c = city_codes().get(code)
        if c:
            return Resolution(code, "CITY", c["country"], f"IATA 도시 코드({c['name']}: {c['airports']}). 공항은 특정되지 않음, 국가만 판정에 사용",
                              tuple(c["airports"].split()))
        return None
    rows = by_icao.get(code, [])
    if len(rows) == 1:
        return _airport_res(rows[0], "서류의 ICAO 코드 → IATA(공항 목록)")
    if rows:
        return _many(rows, code, "ICAO 코드")
    return None


def _split(raw: str) -> tuple[str, str, str | None]:
    """'HO CHI MINH (CAT LAI), VIETNAM' → ('HO CHI MINH', 'CAT LAI', 'VN'). 나라명은 쉼표 뒤 또는 끝 단어(앞에 지명이 남을 때만)."""
    rest, cc = raw, None
    if "," in raw:
        head, _, tail = raw.rpartition(",")
        if country_of(tail) and head.strip():
            rest, cc = head, country_of(tail)
    if cc is None:
        words = rest.split()
        for n in (3, 2, 1):
            if len(words) > n and country_of(" ".join(words[-n:])):
                rest, cc = " ".join(words[:-n]), country_of(" ".join(words[-n:]))
                break
    m = re.search(r"\(([^)]*)\)", rest)
    sub = m.group(1) if m else ""
    main = re.sub(r"\([^)]*\)", " ", rest)
    return main, sub, cc


def _name_hits(k: str, mode: str, cc: str | None) -> list[tuple[str, str, dict[str, str] | None]]:
    """(코드 또는 표시명, 나라, 공항 행)."""
    if mode == "SEA":
        return [(c, unlocode()[c]["country"], None) for c in _un_by_name().get(k, []) if cc in (None, unlocode()[c]["country"])]
    return [(a["iata"] or a["icao"], a["country"], a) for a in _ap_index()[2].get(k, []) if cc in (None, a["country"])]


def resolve(text: str | None, mode: str, aliases: dict[str, tuple[str, str]] | None = None) -> Resolution:
    """서류 표기 → Resolution. aliases를 주지 않으면 active 사내 장소 카드를 쓴다."""
    if not text or not text.strip():
        return Resolution(None, None, None, "장소 표기 없음")
    al = card_aliases()[mode] if aliases is None else aliases
    raw = unicodedata.normalize("NFKC", text).upper().strip()

    # 1. 코드 직접 기재
    m = re.search(r"\(\s*([A-Z0-9]{3,5})\s*\)\s*$", raw)
    if m and _fits(m.group(1), mode) and not (mode == "SEA" and " " in m.group(1)):
        r = _by_code(m.group(1), mode, al)
        if r is not None:
            return r
        if mode == "AIR":
            return Resolution(None, None, None, f"코드 '{m.group(1)}'가 공항 목록·도시 코드 목록에 없음")
    whole_code = _by_code(raw, mode, al) if _fits(raw, mode) else None

    # 2~4. 이름
    main, sub, cc = _split(raw)
    keys = [k for k in (name_key(f"{main} {sub}"), name_key(sub), name_key(main)) if k]
    for k in dict.fromkeys(keys):
        hit = al.get(k)
        if hit:
            canon, dk = hit
            ccode = code_country(canon, mode)
            if cc and ccode and cc != ccode:
                return Resolution(None, None, None, f"사내 카드 {dk}는 '{k}'를 {canon}({ccode})로 보지만 서류의 나라는 {cc}", (canon,))
            kind = "SEAPORT" if mode == "SEA" else ("CITY" if canon in city_codes() else "AIRPORT")
            a = airport(canon) if mode == "AIR" else None
            return Resolution(canon, kind, ccode, f"사내 장소 카드 {dk}", dk_id=dk, icao=(a["icao"] or None) if a else None)
    name_res: Resolution | None = None
    for k in dict.fromkeys(k for k in (name_key(sub), name_key(main)) if k):
        hits = _name_hits(k, mode, cc)
        if not hits:
            continue
        codes = sorted({h[0] for h in hits})
        where = "UN/LOCODE 항만" if mode == "SEA" else "공항 목록"
        if len(codes) == 1:
            h = hits[0]
            name_res = (Resolution(h[0], "SEAPORT", h[1], f"이름 '{k}'{' + 국가 ' + cc if cc else ''} → {where}에서 하나로 확정")
                        if mode == "SEA" else _airport_res(h[2], f"이름 '{k}'{' + 국가 ' + cc if cc else ''} → 공항 목록에서 하나로 확정"))
        else:
            countries = sorted({h[1] for h in hits})
            name_res = Resolution(None, None, countries[0] if len(countries) == 1 else None,
                                  f"이름 '{k}'가 {where}에 {len(codes)}곳 → 확인 불가", tuple(f"{h[0]}({h[1]})" for h in sorted(set((h[0], h[1]) for h in hits))))
        break

    if whole_code is not None:
        if name_res is not None and name_res.code != whole_code.code:
            return Resolution(None, None, None, f"'{raw}'가 코드로도 이름으로도 읽혀 확인 불가",
                              tuple(sorted({f"{whole_code.code}(코드)", f"{name_res.code or '?'}(이름)"})))
        return whole_code
    if name_res is not None:
        return name_res
    return Resolution(None, None, cc, f"'{raw}'에 해당하는 {'항만' if mode == 'SEA' else '공항'}을 참조 목록·사내 카드에서 찾지 못함(비슷한 이름으로 추측하지 않음)")


def awb_header_airport(page_text: str) -> str | None:
    """AWB 맨 위 줄 '999 FRA 8765 4321'의 출발 공항 코드(IATA 600a)."""
    m = re.match(r"\s*\d{3}\s+([A-Z]{3})\s+\d{4}\s*\d{4}\b", page_text)
    return m.group(1) if m else None
