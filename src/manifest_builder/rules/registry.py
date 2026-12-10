"""법정 규칙 레지스트리.

- 메타데이터: rules/catalog.yaml (사람이 검토하는 단일 원본, ontology의 Rule 모델로 검증)
- 구현: @implements("R-WT-01") 로 함수를 연결
- 실행 순서: rule_id 정렬로 고정(P2 결정론)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml

from ..model.loader import Ontology, OntologyObject, default_ontology

CATALOG_PATH = Path(__file__).resolve().parent / "catalog.yaml"
_RULE_ID = re.compile(r"^R-[A-Z]+(-[A-Z]+)?-\d{2}$")
_CITE = re.compile(r"^(?P<source>[A-Z0-9-]+):(?P<loc>\S+)$")
_CITE_STATUS = {"CONFIRMED", "TO_VERIFY", "STANDARD_ONLY"}
_ALL_CQ = [f"CQ{i}" for i in range(1, 16)]

RuleFn = Callable[..., Any]
_IMPLEMENTATIONS: dict[str, RuleFn] = {}


class CatalogError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("규칙 카탈로그 오류:\n- " + "\n- ".join(problems))


def implements(rule_id: str) -> Callable[[RuleFn], RuleFn]:
    """판단 함수를 카탈로그의 규칙에 연결한다. 카탈로그에 없는 ID는 RuleRegistry 생성 시 오류."""

    def deco(fn: RuleFn) -> RuleFn:
        if rule_id in _IMPLEMENTATIONS and _IMPLEMENTATIONS[rule_id] is not fn:
            raise CatalogError([f"{rule_id}에 구현이 두 개 연결됐습니다"])
        _IMPLEMENTATIONS[rule_id] = fn
        return fn

    return deco


@dataclass
class RuleEntry:
    rule: OntologyObject  # ontology Rule
    cite_status: str
    fn: RuleFn | None = None

    @property
    def rule_id(self) -> str:
        return self.rule.rule_id  # type: ignore[attr-defined]


@dataclass
class RuleRegistry:
    entries: list[RuleEntry]
    sources: dict[str, dict[str, Any]]
    cq_other: dict[str, str] = field(default_factory=dict)

    def ordered(self) -> list[RuleEntry]:
        return sorted(self.entries, key=lambda e: e.rule_id)

    def get(self, rule_id: str) -> RuleEntry:
        for e in self.entries:
            if e.rule_id == rule_id:
                return e
        raise KeyError(rule_id)

    def ids(self) -> list[str]:
        return [e.rule_id for e in self.ordered()]

    def unimplemented(self) -> list[str]:
        return [e.rule_id for e in self.ordered() if e.fn is None]

    def all_cites(self) -> list[str]:
        return sorted({c for e in self.entries for c in e.rule.cites})  # type: ignore[attr-defined]

    def unresolved_cites(self, available_source_ids: set[str]) -> dict[str, list[str]]:
        """2단계 법령 스냅샷에 없는 근거 조항. {rule_id: [cite, ...]}"""
        out: dict[str, list[str]] = {}
        for e in self.ordered():
            missing = [c for c in e.rule.cites if c not in available_source_ids]  # type: ignore[attr-defined]
            if missing:
                out[e.rule_id] = missing
        return out

    def to_verify(self) -> list[str]:
        return [e.rule_id for e in self.ordered() if e.cite_status == "TO_VERIFY"]

    def standard_only(self) -> list[str]:
        """고시에 근거가 없고 국제 표준에만 근거한 규칙"""
        return [e.rule_id for e in self.ordered() if e.cite_status == "STANDARD_ONLY"]

    def cq_coverage(self) -> dict[str, list[str]]:
        cov: dict[str, list[str]] = {cq: [] for cq in _ALL_CQ}
        for e in self.ordered():
            for cq in e.rule.answers or []:  # type: ignore[attr-defined]
                cov[cq].append(e.rule_id)
        for cq, mech in self.cq_other.items():
            cov[cq].append(mech)
        return cov


def load_registry(path: Path | str = CATALOG_PATH, ontology: Ontology | None = None) -> RuleRegistry:
    from . import impl  # noqa: F401  판단 함수 13개를 @implements로 등록(6단계)

    ont = ontology or default_ontology()
    with Path(path).open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    problems: list[str] = []
    sources: dict[str, dict[str, Any]] = raw.get("sources") or {}
    kinds = {m.value for m in ont.enums["LegalSourceKind"]}
    for sid, s in sources.items():
        if (s or {}).get("kind") not in kinds:
            problems.append(f"sources.{sid}: kind는 {sorted(kinds)} 중 하나")

    entries: list[RuleEntry] = []
    seen: set[str] = set()
    for i, r in enumerate(raw.get("rules") or []):
        r = dict(r or {})
        rid = str(r.get("rule_id", f"#{i}"))
        status = r.pop("cite_status", None)
        if status not in _CITE_STATUS:
            problems.append(f"{rid}: cite_status는 CONFIRMED, TO_VERIFY, STANDARD_ONLY 중 하나")
        if not _RULE_ID.match(rid):
            problems.append(f"{rid}: 규칙 ID 형식(R-주제-00)이 아닙니다")
        if rid in seen:
            problems.append(f"{rid}: 중복 ID")
        seen.add(rid)
        for c in r.get("cites") or []:
            m = _CITE.match(str(c))
            if not m:
                problems.append(f"{rid}: 근거 형식이 잘못됨 {c!r}")
            elif m.group("source") not in sources:
                problems.append(f"{rid}: sources에 없는 근거 문서 {m.group('source')}")
        if not r.get("cites"):
            problems.append(f"{rid}: 근거 조항(cites)이 없습니다")
        for cq in r.get("answers") or []:
            if cq not in _ALL_CQ:
                problems.append(f"{rid}: 없는 역량 질문 {cq}")
        try:
            rule = ont.new("Rule", **r)
        except Exception as exc:  # pydantic ValidationError
            problems.append(f"{rid}: Rule 모델 검증 실패: {exc}")
            continue
        entries.append(RuleEntry(rule=rule, cite_status=status or "", fn=None))

    for rid in _IMPLEMENTATIONS:
        if rid not in seen:
            problems.append(f"@implements({rid}): 카탈로그에 없는 규칙")
    if problems:
        raise CatalogError(problems)
    for e in entries:
        e.fn = _IMPLEMENTATIONS.get(e.rule_id)
    return RuleRegistry(entries=entries, sources=sources, cq_other=dict(raw.get("cq_other_mechanisms") or {}))
