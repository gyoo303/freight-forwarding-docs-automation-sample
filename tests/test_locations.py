"""항구·공항 표기 해석(D-2026-12-10-31~33). 유사도 추측 없이 정해진 순서로만 코드를 정한다."""

from __future__ import annotations

import csv
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from manifest_builder.extract import locations as L
from manifest_builder.extract.forms import _air_cross_check
from manifest_builder.extract.layout import load_pdf
from manifest_builder.extract.locations import resolve
from manifest_builder.extract.values import Extracted
from manifest_builder.knowledge.cards import KNOWLEDGE_DIR
from manifest_builder.knowledge.compiler import KnowledgeError, compile_knowledge

ROOT = Path(__file__).resolve().parents[1]
C03_HAWB = next((ROOT / "samples").glob("C03_*/C03_HAWB_*.pdf"))


# ── 표기 변형 ───────────────────────────────────────
@pytest.mark.parametrize("text, mode, code, kind, country, dk", [
    # 해상: 사내 카드(B/L 관행 코드)
    ("SHANGHAI, CHINA", "SEA", "CNSHA", "SEAPORT", "CN", "DK-LOC-001"),
    ("SHANGHAI,CN", "SEA", "CNSHA", "SEAPORT", "CN", "DK-LOC-001"),
    ("SHANGHAI PORT", "SEA", "CNSHA", "SEAPORT", "CN", "DK-LOC-001"),
    ("Shanghai, P.R. China", "SEA", "CNSHA", "SEAPORT", "CN", "DK-LOC-001"),
    ("NINGBO, CHINA", "SEA", "CNNGB", "SEAPORT", "CN", "DK-LOC-001"),
    ("CNSHA", "SEA", "CNSHA", "SEAPORT", "CN", "DK-LOC-001"),          # 공식 목록상 공항 코드지만 카드가 관행 코드로 인정
    # 해상: 공식 목록에서 하나로 확정
    ("CNSGH", "SEA", "CNSGH", "SEAPORT", "CN", None),
    ("HAMBURG", "SEA", "DEHAM", "SEAPORT", "DE", None),
    ("HAMBURG, DE", "SEA", "DEHAM", "SEAPORT", "DE", None),
    ("HAMBURG, GERMANY", "SEA", "DEHAM", "SEAPORT", "DE", None),
    ("HAMBURG GERMANY", "SEA", "DEHAM", "SEAPORT", "DE", None),
    ("PORT OF HAMBURG", "SEA", "DEHAM", "SEAPORT", "DE", None),
    ("HO CHI MINH (CAT LAI), VIETNAM", "SEA", "VNCLI", "SEAPORT", "VN", None),   # 괄호 안 터미널명 우선
    ("CAT LAI", "SEA", "VNCLI", "SEAPORT", "VN", None),
    ("CÁT LÁI, VIET NAM", "SEA", "VNCLI", "SEAPORT", "VN", None),                  # 발음부호
    ("BUSAN, KOREA", "SEA", "KRPUS", "SEAPORT", "KR", None),
    ("BUSAN, SOUTH KOREA", "SEA", "KRPUS", "SEAPORT", "KR", None),
    ("INCHEON, KOREA", "SEA", "KRINC", "SEAPORT", "KR", None),
    ("SINGAPORE", "SEA", "SGSIN", "SEAPORT", "SG", None),
    # 항공: 코드
    ("FRANKFURT (FRA)", "AIR", "FRA", "AIRPORT", "DE", None),
    ("FRA", "AIR", "FRA", "AIRPORT", "DE", None),
    ("EDDF", "AIR", "FRA", "AIRPORT", "DE", None),                        # ICAO → IATA
    ("RKSI", "AIR", "ICN", "AIRPORT", "KR", None),
    ("SEOUL INCHEON (ICN)", "AIR", "ICN", "AIRPORT", "KR", None),
    ("SEOUL (SEL)", "AIR", "SEL", "CITY", "KR", None),                    # 도시 코드
    ("NYC", "AIR", "NYC", "CITY", "US", None),                            # 고시 작성 예
    # 항공: 이름
    ("FRANKFURT", "AIR", "FRA", "AIRPORT", "DE", None),
    ("FRANKFURT INTL AIRPORT", "AIR", "FRA", "AIRPORT", "DE", None),
    ("FRANKFURT AM MAIN", "AIR", "FRA", "AIRPORT", "DE", "DK-LOC-002"),
    ("FRANKFURT/MAIN, GERMANY", "AIR", "FRA", "AIRPORT", "DE", "DK-LOC-002"),
    ("TOKYO NARITA", "AIR", "NRT", "AIRPORT", "JP", None),
    ("HO CHI MINH", "AIR", "SGN", "AIRPORT", "VN", None),                 # 원본 도시명 'HoChiMinh'(공백 없음)
])
def test_resolved(text, mode, code, kind, country, dk):
    r = resolve(text, mode)
    assert (r.code, r.kind, r.country, r.dk_id) == (code, kind, country, dk), r.how


@pytest.mark.parametrize("text, mode, country, cands", [
    ("SHANGAI", "SEA", None, ()),                                        # 오타: 추측하지 않음
    ("SHANGHAI, JAPAN", "SEA", None, ("CNSHA",)),                        # 카드 코드의 나라와 서류의 나라가 다름
    ("KRICN", "SEA", "KR", ("KRICN",)),                                  # 공식 목록상 공항, 관행 카드 없음
    ("SEOUL", "AIR", "KR", ("GMP(KR)", "ICN(KR)")),                      # 같은 나라 공항 2곳 → 국가만
    ("ISB", "AIR", "PK", ("ISB(PK, Islamabad Benazir Bhutto International Airport)", "ISB(PK, Islamabad International Airport)")),
    ("ANI", "AIR", None, ("ANI(NG, Chinua Achebe International Airport Umueri)", "ANI(US, Aniak Airport)")),
    ("LFSB", "AIR", None, ("BSL(CH, EuroAirport Basel/Mulhouse/Freiburg Swiss)", "MLH(FR, EuroAirport Basel/Mulhouse/Freiburg French)")),
    ("SKMP", "AIR", None, ()),                                           # 원본 오류 행은 제외됨
    ("XYZ (QQQ)", "AIR", None, ()),
    ("", "SEA", None, ()),
])
def test_unresolved(text, mode, country, cands):
    r = resolve(text, mode)
    assert r.code is None and r.country == country and r.candidates == cands, r.how


def test_shanghai_without_card_is_ambiguous():
    # 카드가 없으면 공식 목록의 상하이 항만 2곳(CNSGH, CNSHG) 중 하나로 정하지 않는다
    r = resolve("SHANGHAI, CHINA", "SEA", aliases={})
    assert r.code is None and r.country == "CN" and r.candidates == ("CNSGH(CN)", "CNSHG(CN)")
    assert resolve("CNSHA", "SEA", aliases={}).code is None


def test_icao_without_iata_gives_country_only():
    row = next(a for a in L.airports() if not a["iata"] and a["icao"] and a["dup_icao"] != "Y")
    r = resolve(row["icao"], "AIR")
    assert r.code is None and r.country == row["country"] and "IATA 코드 없는" in r.how


def test_deterministic():
    texts = [("SHANGHAI, CHINA", "SEA"), ("SEOUL", "AIR"), ("LFSB", "AIR"), ("HO CHI MINH (CAT LAI), VIETNAM", "SEA")]
    first = [resolve(t, m) for t, m in texts]
    assert all([resolve(t, m) for t, m in texts] == first for _ in range(100))


# ── 참조 목록 ───────────────────────────────────────
def test_reference_lists():
    assert len(L.unlocode()) == 24766                     # 행 24,880(두 언어 이름 행 포함)
    assert len(L.airports()) == 5466
    assert L.airport("FRA")["icao"] == "EDDF" and L.airport("ANI") is None       # 중복 코드는 하나로 돌려주지 않음
    with (ROOT / "reference_data/codes/airports_excluded.csv").open(encoding="utf-8") as fh:
        assert any(r["영문공항명"] == "San Bernardo de Mompox Airport" for r in csv.DictReader(fh))
    for c in L.city_codes().values():                                             # 도시 코드는 공항 코드와 겹치지 않음
        assert L.airport(c["city_code"]) is None and all(L.airport(a) for a in c["airports"].split())
    assert L.country_of("United States") == L.country_of("United States of America") == L.country_of("U.S.A.") == "US"
    assert L.country_of("Viet Nam") == L.country_of("VIETNAM") == "VN" and L.country_of("KOREA") == "KR"


# ── 항공 교차 확인 ───────────────────────────────────
def _air_fields(pol: str, pod: str) -> dict[str, Extracted]:
    return {"port_of_loading": Extracted(pol, "DERIVED", pol, 1), "port_of_discharge": Extracted(pod, "DERIVED", pod, 1)}


def test_air_cross_check_matches_on_c03():
    f = _air_fields("FRA", "ICN")
    _air_cross_check(f, load_pdf(C03_HAWB))
    assert f["port_of_loading"].value == "FRA" and "AWB 번호 줄 출발 공항 FRA와 일치" in f["port_of_loading"].note
    assert f["port_of_discharge"].value == "ICN" and "Routing 마지막 도착 ICN와 일치" in f["port_of_discharge"].note


def test_air_cross_check_mismatch_is_unknown():
    f = _air_fields("MUC", "GMP")                         # AWB 맨 위 줄은 FRA, Routing To는 ICN
    _air_cross_check(f, load_pdf(C03_HAWB))
    assert (f["port_of_loading"].status, f["port_of_loading"].candidates) == ("UNKNOWN", ("FRA", "MUC"))
    assert (f["port_of_discharge"].status, f["port_of_discharge"].candidates) == ("UNKNOWN", ("GMP", "ICN"))


# ── 카드 검사 ───────────────────────────────────────
def _copy_cards(tmp_path: Path) -> Path:
    d = tmp_path / "dk"
    shutil.copytree(KNOWLEDGE_DIR, d)
    return d


@pytest.mark.parametrize("old, new, msg", [
    ("    CNNGB: [NINGBO]", "    CNXXX: [NINGBO]", "UN/LOCODE 항만·공항 목록에 없는 코드: CNXXX"),
    ("  mode: [SEA]\ndata:\n  target: location_code", "  mode: [SEA, AIR]\ndata:\n  target: location_code", "scope.mode에 SEA 또는 AIR 하나만"),
    ("    FRA: [FRANKFURT AM MAIN", "    ANI: [FRANKFURT AM MAIN", "공항 목록(중복 없는 IATA)·도시 코드 목록에 없는 코드: ANI"),
    ("    CNNGB: [NINGBO]", "    CNNGB: [NINGBO]\n    CNSGH: [SHANGHAI]", "alias 충돌"),
])
def test_bad_location_card_is_rejected(ont, tmp_path, old, new, msg):
    d = _copy_cards(tmp_path)
    p = d / "locations.md"
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1
    p.write_text(s.replace(old, new), encoding="utf-8")
    with pytest.raises(KnowledgeError) as exc:
        compile_knowledge(d, ontology=ont)
    assert msg in str(exc.value)


def test_practice_code_card_warns(ont):
    kb = compile_knowledge(ontology=ont)
    w = [x.message for x in kb.warnings if x.dk_id == "DK-LOC-001" and "관행 코드" in x.message]
    assert len(w) == 2 and any("CNSHA" in x for x in w) and any("CNNGB" in x for x in w)


# ── 그래프 ─────────────────────────────────────────
def test_country_only_location_feeds_pol_country(ont, extractions):
    """SEOUL처럼 공항은 못 정해도 나라가 정해지면 LOADED_IN_COUNTRY로 기한 판정에 쓸 수 있다."""
    import copy

    from manifest_builder.extract.hydrate import build_graph
    from manifest_builder.knowledge.apply import CaseContext

    ext = copy.deepcopy(extractions["C03"])
    r = resolve("SEOUL", "AIR")
    ext.transport.fields["port_of_loading"] = replace(ext.transport.fields["port_of_loading"], value=None, status="UNKNOWN",
                                                      country=r.country, candidates=r.candidates)
    g = build_graph(next((ROOT / "samples").glob("C03_*")), ext, ont)
    s = next(g.nodes("Shipment"))
    assert g.target(s, "LOADED_AT") is None and g.target(s, "LOADED_IN_COUNTRY").key == "KR"
    kb = compile_knowledge(ontology=ont)
    assert CaseContext(g, kb).pol_country() == "KR"


def test_city_code_location_in_graph(ont, extractions):
    import copy

    from manifest_builder.extract.hydrate import build_graph

    ext = copy.deepcopy(extractions["C03"])
    ext.transport.fields["port_of_discharge"] = replace(ext.transport.fields["port_of_discharge"], value="SEL")
    g = build_graph(next((ROOT / "samples").glob("C03_*")), ext, ont)
    loc = g.target(next(g.nodes("Shipment")), "DISCHARGED_AT")
    assert (loc.key, loc.kind.value, loc.country) == ("CITY:SEL", "CITY", "KR")
    assert g.target(next(g.nodes("Shipment")), "LOADED_AT").icao_code == "EDDF"
