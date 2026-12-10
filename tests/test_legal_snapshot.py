"""2단계: 법령 스냅샷·참조 데이터(설계 3-2). 완료 기준 = 규칙 근거가 전부 원문 스냅샷에서 확인됨."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from manifest_builder.rules.legal import (
    LEGAL_DIR, ROOT, load_imdg, load_legal_records, load_region_groups, load_snapshot_meta, near_groups,
    needs_human_region_check,
)
from manifest_builder.rules.registry import load_registry

RAW = ROOT / "reference_data" / "raw" / "law" / "KCS-2026-53"
SAMPLES = ROOT / "samples"


@pytest.fixture(scope="module")
def records():
    return load_legal_records()


@pytest.fixture(scope="module")
def reg(ont):
    return load_registry(ontology=ont)


def test_every_cite_resolves_to_snapshot(reg, records):
    assert reg.unresolved_cites(set(records)) == {}


def test_snapshot_text_hashes(records):
    assert all(r.hash_ok() for r in records.values()), [k for k, r in records.items() if not r.hash_ok()]


def test_snapshot_metadata():
    (meta,) = load_snapshot_meta()
    assert meta["notice"]["number"] == "관세청고시 제2026-53호"
    assert meta["notice"]["effective_from"] == "2026-08-28"
    assert meta["notice"]["admrul_serial"] == "2100000284290"


@pytest.mark.skipif(not (RAW / "fetch_meta.json").exists(), reason="원본 XML은 git에 없음(fetch 후 확인)")
def test_raw_matches_snapshot_and_rebuild_is_identical(tmp_path, monkeypatch):
    meta = json.loads((RAW / "fetch_meta.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((RAW / meta["file"]).read_bytes()).hexdigest() == meta["sha256"]
    (snap,) = load_snapshot_meta()
    assert snap["raw_sha256"] == meta["sha256"]
    # 같은 원본으로 다시 만들면 바이트 단위로 같아야 한다(결정론)
    import importlib.util
    spec = importlib.util.spec_from_file_location("bls", ROOT / "reference_data/scripts/build_legal_snapshot.py")
    bls = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bls)  # type: ignore[union-attr]
    out = tmp_path / "snap.yaml"
    monkeypatch.setattr(bls, "OUT", out)
    bls.build()
    assert out.read_bytes() == (LEGAL_DIR / "KCS-2026-53.yaml").read_bytes()


@pytest.mark.parametrize("sid, must", [
    ("KCS-2026-53:art8(1)", ["24시간 전", "중국ㆍ일본ㆍ대만ㆍ홍콩ㆍ러시아 극동지역 등", "4시간 전"]),
    ("KCS-2026-53:art21(1)", ["4시간 전", "베트남", "30분 전"]),
    ("KCS-2026-53:art12(3)", ["15일 이내", "60일 이내"]),
    ("KCS-2026-53:art13(1)4", ["10% 이내", "포장상태에 이상이 없는"]),
    ("KCS-2026-53:art26(1)3", ["10% 이내"]),
    ("KCS-2026-53:art49(3)", ["부합되게"]),
    ("KCS-2026-53:art5.1", ["포장화물: 포장단위"]),
    ("KCS-2026-53-ANNEX1:general6", ["광의의 의미를 가지는 단어만", "식별할 수 없도록"]),
    ("KCS-2026-53-FORM1:특수화물코드", ["IMDG", "QA", "QP", "RF", "NO"]),
    ("KCS-2026-53-FORM1:포장개수", ["포장종류 부호", "총중량이 많"]),
    ("KCS-2026-53-FORM1:컨테이너번호", ["11자리이내"]),
    ("KCS-2026-53-FORM2:수하인", ["To Order"]),
])
def test_key_phrases_in_snapshot(records, sid, must):
    text = records[sid].text
    assert all(m in text for m in must), [m for m in must if m not in text]


def test_air_house_form_has_no_special_goods_or_package_kind(records, reg):
    # 별지 제6호에는 특수화물코드·포장종류 부호 칸이 없다 → 해당 규칙은 SEA만
    air = records["KCS-2026-53-FORM6:all"].text
    assert "특수화물" not in air and "포장종류" not in air
    assert reg.get("R-SGC-01").rule.modes == ["SEA"] and reg.get("R-PKG-02").rule.modes == ["SEA"]


def test_region_groups_follow_notice(records):
    groups = load_region_groups()["groups"]
    for g in groups.values():
        text = records[g["cite"]].text
        for m in g["members"]:
            assert m["name"].split()[0] in text, m  # 원문에 없는 나라를 넣지 않는다
    assert groups["SEA_NEAR"]["open_ended"] is True


@pytest.mark.parametrize("country, sea_near, air_near", [
    ("CN", True, True), ("VN", False, True), ("DE", False, False), ("RU", True, True), ("MO", False, True),
])
def test_near_region(country, sea_near, air_near):
    g = near_groups(country)
    assert ("SEA_NEAR" in g, "AIR_NEAR" in g) == (sea_near, air_near)


def test_russia_far_east_needs_human_check():
    # 러시아 극동지역은 범위 정의가 없어 사람이 확인(D-2026-12-10-09). 다른 나라는 자동 판정
    assert needs_human_region_check("RU")
    assert not any(needs_human_region_check(c) for c in ["CN", "JP", "VN", "DE"])


def test_party_rule_is_warn_with_to_order_policy(reg):
    # D-2026-12-10-08, -10: 원문에 직접 근거가 없어 WARN, 지시식 수하인도 WARN
    rule = reg.get("R-PARTY-01").rule
    assert rule.severity == "WARN"
    assert any("TO ORDER" in n and "WARN" in n for n in rule.notes)


def test_special_goods_code_separator_is_provisional():
    d = load_imdg()
    assert d["field"]["separator"] == ","
    assert any("D-2026-12-10-07" in q for q in d["open_questions"])


def test_samples_regions():
    # C01·C04 중국 해상 = 근거리, C02 독일·C05 베트남 해상 = 일반(DK-RGN-001), C03 독일 항공 = 일반
    want = {"C01": True, "C02": False, "C03": False, "C04": True, "C05": False}
    for case, near in want.items():
        (f,) = SAMPLES.glob(f"{case}_*/_answer_key.json")
        doc = json.loads(f.read_text(encoding="utf-8"))
        pol = doc["transport_doc"]["port_of_loading"]
        country = pol[:2] if doc["mode"] == "SEA" else {"FRA": "DE"}[pol]
        group = "SEA_NEAR" if doc["mode"] == "SEA" else "AIR_NEAR"
        assert (group in near_groups(country)) is near, case


def test_imdg_reference():
    d = load_imdg()
    codes = [c["code"] for c in d["classes"]]
    assert len(codes) == len(set(codes)) == 20
    assert all(str(Decimal(c)) == c for c in codes)  # 문자열 숫자, float 아님
    assert {u["class"] for u in d["un_numbers"]} <= set(codes)
    assert set(d["non_dg_codes"]) == {"QA", "QP", "RF"} and d["field"]["none_value"] == "NO"


def _iso6346(no: str) -> bool:
    vals = {ch: v for ch, v in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", [v for v in range(10, 39) if v % 11])}
    total = sum((vals[c] if c.isalpha() else int(c)) * 2**i for i, c in enumerate(no[:10]))
    return total % 11 % 10 == int(no[10])


def _awb(no: str) -> bool:
    serial = no.replace("-", "")[3:]
    return int(serial[:7]) % 7 == int(serial[7])


def test_standards_methods_match_samples():
    # 공개 예시 + 샘플 정답지로 standards.yaml 요약이 맞는지 확인(계산 구현은 6단계에서 별도)
    assert _iso6346("CSQU3054383") and _awb("000-12345675")
    for f in sorted(SAMPLES.glob("C0*/_answer_key.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))["transport_doc"]
        for c in doc.get("containers", []):
            assert _iso6346(c["no"]), (f.parent.name, c["no"])
    c03 = json.loads(next(SAMPLES.glob("C03_*/_answer_key.json")).read_text(encoding="utf-8"))
    assert not _awb(c03["transport_doc"]["master_no"])  # C03은 의도적 체크디짓 오류


def test_standards_file_has_no_copied_text():
    d = yaml.safe_load((LEGAL_DIR / "standards.yaml").read_text(encoding="utf-8"))
    assert {r["source_id"] for r in d["records"]} == {"ISO-6346:check-digit", "IATA-RES600A:awb-check-digit"}
    assert all(len(r["method"]) < 400 for r in d["records"])  # 요약만
