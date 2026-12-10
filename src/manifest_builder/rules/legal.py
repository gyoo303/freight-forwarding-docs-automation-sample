"""2단계: 법령 스냅샷·표준 근거 로더(설계 2-3 LegalSource, 3-2).

규칙 판단 코드는 이 모듈로만 근거 원문을 읽는다. 원문 파일은 reference_data/legal/ 에 있다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
LEGAL_DIR = ROOT / "reference_data" / "legal"
SNAPSHOT_FILES = ("KCS-2026-53.yaml",)
STANDARDS_FILE = "standards.yaml"
REGION_FILE = "region_groups.yaml"
IMDG_FILE = "imdg_classes.yaml"


@dataclass(frozen=True)
class LegalRecord:
    source_id: str
    kind: str
    title: str
    article: str
    text: str
    snapshot_sha256: str | None = None

    def hash_ok(self) -> bool:
        if self.snapshot_sha256 is None:  # 표준 요약(수기)은 해시 없음
            return True
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest() == self.snapshot_sha256


def _yaml(name: str, legal_dir: Path) -> dict:
    return yaml.safe_load((legal_dir / name).read_text(encoding="utf-8"))


def load_snapshot_meta(legal_dir: Path = LEGAL_DIR) -> list[dict]:
    return [_yaml(f, legal_dir) for f in SNAPSHOT_FILES]


def load_legal_records(legal_dir: Path = LEGAL_DIR) -> dict[str, LegalRecord]:
    out: dict[str, LegalRecord] = {}
    for doc in load_snapshot_meta(legal_dir):
        for r in doc["records"]:
            out[r["source_id"]] = LegalRecord(r["source_id"], r["kind"], r["title"], r["article"], r["text_snapshot"], r["snapshot_sha256"])
    for r in _yaml(STANDARDS_FILE, legal_dir)["records"]:
        out[r["source_id"]] = LegalRecord(r["source_id"], "STANDARD", r["title"], "", r["method"])
    return out


def load_region_groups(legal_dir: Path = LEGAL_DIR) -> dict:
    return _yaml(REGION_FILE, legal_dir)


def near_groups(country: str, legal_dir: Path = LEGAL_DIR) -> set[str]:
    """국가 코드가 속한 근거리 그룹. 원문에 명시된 나라만(열린 목록 '등'은 넓히지 않음)."""
    groups = load_region_groups(legal_dir)["groups"]
    hit = {g for g, v in groups.items() if any(m["country"] == country for m in v["members"])}
    for g, v in groups.items():
        if v.get("includes_group") in hit:
            hit.add(g)
    return hit


def load_imdg(legal_dir: Path = LEGAL_DIR) -> dict:
    return _yaml(IMDG_FILE, legal_dir)


def needs_human_region_check(country: str, legal_dir: Path = LEGAL_DIR) -> bool:
    """원문에 범위 정의가 없어 자동 판정하지 않는 지역(예: 러시아 극동지역). 참이면 사람 확인 Finding을 낸다."""
    groups = load_region_groups(legal_dir)["groups"]
    return any(m["country"] == country and m.get("needs_human_check") for g in groups.values() for m in g["members"])
