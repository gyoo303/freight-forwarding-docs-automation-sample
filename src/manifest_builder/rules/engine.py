"""규칙 실행기(설계 3-2, 3-6-5). 법정 규칙 13개 + 지식 카드 → 건별 판단 결과.

- 실행 순서: rule_id 정렬(레지스트리), 카드는 카드 ID 정렬. 같은 입력이면 같은 결과(result_hash로 확인)
- Finding은 카탈로그에 있는 규칙이고 근거 조항이 모두 법령 스냅샷에 있을 때만 만든다(근거 강제)
- 규칙 함수는 카탈로그 심각도보다 높은 심각도를 낼 수 없다. 카드는 Finding을 더할 뿐 법정 Finding을 지우거나 낮추지 못한다
- 입력값이 확인 불가면 UNDETERMINED(INFO). 참·거짓을 추측하지 않는다
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum
from typing import Any

from ..knowledge.apply import CaseContext, apply_knowledge
from ..knowledge.compiler import KnowledgeBase
from ..model.graph import OntologyGraph
from ..model.loader import OntologyObject
from .legal import load_legal_records, load_snapshot_meta
from .registry import RuleRegistry, load_registry

SEV_ORDER = {"INFO": 0, "WARN": 1, "ERROR": 2}
OUTCOMES = {"VIOLATION", "SATISFIED", "NOT_APPLICABLE", "UNDETERMINED"}


class FindingError(ValueError):
    pass


def _v(x: Any) -> Any:
    return x.value if isinstance(x, Enum) else x


@dataclass(frozen=True)
class RuleFinding:
    source: str                          # rule_id 또는 dk_id
    kind: str                            # RULE | KNOWLEDGE
    outcome: str
    severity: str
    message: str
    cites: tuple[str, ...] = ()          # 법정 근거 조항(RULE) / 카드가 보강하는 규칙(KNOWLEDGE)
    evidence: tuple[tuple[str, str, str], ...] = ()   # (doc_id, 필드, 원문 인용)
    suggested_action: str = ""

    @property
    def is_issue(self) -> bool:
        """사람이 봐야 하는 결과: 위반(WARN·ERROR) 또는 판단 불가."""
        return (self.outcome == "VIOLATION" and self.severity != "INFO") or self.outcome == "UNDETERMINED"


@dataclass(frozen=True)
class DeadlineOut:
    rule_id: str
    kind: str                            # SUBMIT | CORRECT
    basis: str
    due: date | None
    is_estimate: bool
    warning_basis: bool
    note: str = ""


@dataclass
class ValidationResult:
    shipment_id: str
    mode: str
    as_of: date
    ruleset: dict[str, str]
    knowledge_hash: str
    findings: list[RuleFinding] = field(default_factory=list)
    deadlines: list[DeadlineOut] = field(default_factory=list)
    approvals: list[dict[str, Any]] = field(default_factory=list)      # policy 카드 승인 조건
    notes: list[dict[str, str]] = field(default_factory=list)          # note 카드(담당자 참고)
    knowledge_applied: list[dict[str, Any]] = field(default_factory=list)   # alias·parser_hint
    not_applied_drafts: list[str] = field(default_factory=list)

    @property
    def overall_severity(self) -> str:
        sev = [f.severity for f in self.findings if f.outcome in ("VIOLATION", "UNDETERMINED")]
        return max(sev, key=SEV_ORDER.__getitem__) if sev else "INFO"

    @property
    def review_reasons(self) -> list[str]:
        out = [f"{f.source} {f.severity}: {f.message}" for f in self.findings if f.is_issue]
        out += [f"{a['dk_id']} 승인 조건: {a['message']}" for a in self.approvals if a["enforce"]]
        return out

    @property
    def needs_review(self) -> bool:
        """CQ13: 사람 확인이 필요한가(자동 확정 불가)."""
        return bool(self.review_reasons)

    def issues(self) -> dict[str, list[tuple[str, str]]]:
        """규칙·카드별 사람이 볼 결과 [(outcome, severity)]. 기대값 비교용."""
        out: dict[str, list[tuple[str, str]]] = {}
        for f in self.findings:
            if f.outcome == "VIOLATION" or f.outcome == "UNDETERMINED":
                out.setdefault(f.source, []).append((f.outcome, f.severity))
        return {k: sorted(v) for k, v in sorted(out.items())}

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.update(overall_severity=self.overall_severity, needs_review=self.needs_review, review_reasons=self.review_reasons)
        return _jsonable(d)

    @property
    def result_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, date):
        return x.isoformat()
    return str(x) if hasattr(x, "as_tuple") else x   # Decimal → 문자열


class RuleContext(CaseContext):
    """규칙 함수가 받는 문맥. 그래프 1건 + 지식 + 기준일 + 레지스트리 + 법령 스냅샷."""

    def __init__(self, g: OntologyGraph, kb: KnowledgeBase, as_of: date, registry: RuleRegistry):
        super().__init__(g, kb)
        self.as_of, self.registry = as_of, registry
        self.records = load_legal_records()
        self.deadlines: list[DeadlineOut] = []
        self.mode = str(_v(self.shipment.mode))  # type: ignore[attr-defined]

    # ── 값 ──
    def conveyance(self) -> OntologyObject | None:
        return self.g.target(self.shipment, "CARRIED_BY")

    def eta(self) -> date | None:
        c = self.conveyance()
        return c.eta if c else None  # type: ignore[attr-defined]

    def loaded_on(self) -> date | None:
        if self.tdoc is None:
            return None
        return getattr(self.tdoc, "on_board_date", None) or getattr(self.tdoc, "flight_date", None)

    def party(self, doc: OntologyObject | None, role: str) -> str | None:
        if doc is None:
            return None
        p = self.g.target(doc, "PARTY_ROLE", role=role)
        return p.name if p else None  # type: ignore[attr-defined]

    def doc_name(self, doc: OntologyObject | None) -> str:
        return str(_v(doc.doc_type)) if doc is not None else "?"  # type: ignore[attr-defined]

    def quote(self, doc: OntologyObject | None, fieldname: str) -> tuple[str, str, str] | None:
        """그래프의 FieldValue → Evidence 원문 인용. 정답지로 만든 그래프처럼 근거가 없으면 None."""
        if doc is None:
            return None
        for fv in self.g.targets(doc, "HAS_FIELD"):
            if fv.field == fieldname:  # type: ignore[attr-defined]
                ev = self.g.target(fv, "SUPPORTED_BY")
                if ev is not None:
                    return (doc.key, fieldname, ev.text_span)  # type: ignore[attr-defined]
        return None

    def ev(self, *pairs: tuple[OntologyObject | None, str]) -> tuple[tuple[str, str, str], ...]:
        return tuple(q for d, f in pairs if (q := self.quote(d, f)) is not None)

    # ── Finding ──
    def finding(self, rule_id: str, outcome: str, message: str, *, severity: str | None = None,
                evidence: tuple[tuple[str, str, str], ...] = (), action: str = "") -> RuleFinding:
        try:
            entry = self.registry.get(rule_id)
        except KeyError as exc:
            raise FindingError(f"카탈로그에 없는 규칙으로 Finding을 만들 수 없음: {rule_id}") from exc
        cites = tuple(entry.rule.cites)  # type: ignore[attr-defined]
        missing = [c for c in cites if c not in self.records]
        if missing:
            raise FindingError(f"{rule_id}: 근거 조항이 법령 스냅샷에 없음 {missing}")
        if outcome not in OUTCOMES:
            raise FindingError(f"{rule_id}: 없는 outcome {outcome}")
        cap = str(_v(entry.rule.severity))  # type: ignore[attr-defined]
        sev = severity or (cap if outcome == "VIOLATION" else "INFO")
        if SEV_ORDER[sev] > SEV_ORDER[cap]:
            raise FindingError(f"{rule_id}: 카탈로그 심각도({cap})보다 높은 {sev}")
        return RuleFinding(rule_id, "RULE", outcome, sev, message, cites, evidence, action)

    def deadline(self, rule_id: str, kind: str, basis: str, due: date | None, is_estimate: bool,
                 warning_basis: bool, note: str = "") -> None:
        self.deadlines.append(DeadlineOut(rule_id, kind, basis, due, is_estimate, warning_basis, note))


def _ruleset() -> dict[str, str]:
    meta = load_snapshot_meta()[0]
    n = meta["notice"]
    h = hashlib.sha256("\n".join(sorted(r["snapshot_sha256"] for r in meta["records"])).encode()).hexdigest()
    return {"notice": str(n["number"]), "effective_from": str(n["effective_from"]), "snapshot_hash": h}


def run_validation(g: OntologyGraph, kb: KnowledgeBase, as_of: date, registry: RuleRegistry | None = None) -> ValidationResult:
    reg = registry or load_registry(ontology=g.ont)
    ctx = RuleContext(g, kb, as_of, reg)
    res = ValidationResult(ctx.shipment.key, ctx.mode, as_of, _ruleset(), kb.knowledge_hash)
    for e in reg.ordered():
        rule = e.rule
        if str(_v(rule.status)) != "ACTIVE":  # type: ignore[attr-defined]
            continue
        if ctx.mode not in {str(_v(m)) for m in rule.modes}:  # type: ignore[attr-defined]
            continue
        if e.fn is None:
            raise FindingError(f"{e.rule_id}: 판단 함수가 연결되지 않음(@implements)")
        out = e.fn(ctx)
        if not out:
            raise FindingError(f"{e.rule_id}: 결과가 없음(충족·판단 불가도 Finding으로 남겨야 함)")
        res.findings.extend(out)
    res.deadlines = list(ctx.deadlines)

    rep = apply_knowledge(g, kb, as_of)
    res.not_applied_drafts = rep.not_applied_drafts
    for h in rep.hits:
        if h.effect == "FINDING":
            outcome = "VIOLATION" if h.outcome == "TRUE" else "UNDETERMINED"
            res.findings.append(RuleFinding(h.dk_id, "KNOWLEDGE", outcome, h.severity or "INFO", h.message, h.refines))
        elif h.effect == "POLICY":
            res.approvals.append({"dk_id": h.dk_id, "enforce": h.enforce, "message": h.message,
                                  "outcome": h.outcome, "detail": [list(x) for x in h.detail]})
        elif h.effect == "NOTE":
            res.notes.append({"dk_id": h.dk_id, "message": h.message})
        else:
            res.knowledge_applied.append({"dk_id": h.dk_id, "effect": h.effect, "status": h.status,
                                          "detail": [list(x) for x in h.detail], "message": h.message})
    return res


def record_findings(g: OntologyGraph, res: ValidationResult, kb: KnowledgeBase, registry: RuleRegistry | None = None) -> None:
    """판단 결과를 그래프에 기록(Finding·Deadline + 근거 링크). 한 그래프에 한 번만."""
    reg = registry or load_registry(ontology=g.ont)
    (s,) = list(g.nodes("Shipment"))
    if g.targets(s, "HAS_FINDING"):
        raise FindingError(f"{s.key}: 이미 판단 결과가 기록된 그래프")

    def node(type_name: str, obj: OntologyObject) -> OntologyObject:
        found = [n for n in g.nodes(type_name) if n.key == obj.key]
        return found[0] if found else g.add(obj)

    for i, f in enumerate(res.findings, start=1):
        fo = g.new("Finding", finding_id=f"{s.key}/F{i:03d}/{f.source}", rule_id=f.source if f.kind == "RULE" else None,
                   outcome=f.outcome, severity=f.severity, message=f.message, suggested_action=f.suggested_action or None, status="OPEN")
        g.link("HAS_FINDING", s, fo)
        if f.kind == "RULE":
            r = node("Rule", reg.get(f.source).rule)
            g.link("VIOLATES" if f.outcome == "VIOLATION" else "SATISFIES", fo, r)
        else:
            g.link("CITES_KNOWLEDGE", fo, node("DomainKnowledge", kb.cards[f.source].obj))
    for i, d in enumerate(res.deadlines, start=1):
        do = g.new("Deadline", deadline_id=f"{s.key}/D{i:02d}", kind=d.kind,
                   due_at=f"{d.due.isoformat()}T00:00:00" if d.due else None, basis_rule=d.rule_id,
                   is_estimate=d.is_estimate, note=f"{d.basis}{'; ' + d.note if d.note else ''}{'; 경고 기준' if d.warning_basis else ''}")
        g.link("HAS_DEADLINE", s, do)
