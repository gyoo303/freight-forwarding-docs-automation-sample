"""지식 카드 컴파일러(설계 3-6-4 "반드시 참고" 강제 장치 1).

카드 하나라도 규격에 맞지 않으면 KnowledgeError(카드 ID·파일·줄 번호 목록)를 낸다. 건너뛰는 옵션은 없다.
"""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Any

import yaml

from ..model.loader import Ontology, OntologyObject, default_ontology
from ..rules.registry import RuleRegistry, load_registry
from .cards import KNOWLEDGE_DIR, ROOT, RawCard, read_cards
from .expr import CompiledExpr, ExprError, compile_expr

PACKAGE_TYPES_CSV = ROOT / "reference_data" / "codes" / "package_types.csv"
PARTNERS_YAML = ROOT / "reference_data" / "partners.yaml"

_ID = re.compile(r"^DK-[A-Z]+-\d{3}$")
_KEYS_REQUIRED = ["id", "title", "type", "status", "relation_to_law", "refines", "scope", "author", "effective_from"]
_KEYS_ALLOWED = set(_KEYS_REQUIRED) | {"when", "then", "data", "approved_by", "approved_at", "effective_to", "source"}
_THEN_KEYS = {"check": {"severity", "message"}, "policy": {"require_role", "require_checklist", "message"}}
_SCOPE_KEYS = {"mode", "load_type", "direction", "partner_id", "pol_country"}
_ALIAS_TARGETS = {"package_type_code", "party_legal_form", "location_code", "name_abbreviation"}
EXAMPLE_MARK = "(예시)"


@dataclass
class Problem:
    dk_id: str
    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.dk_id} ({self.file}:{self.line}) {self.message}"


class KnowledgeError(ValueError):
    def __init__(self, problems: list[Problem]):
        self.problems = problems
        super().__init__("지식 카드 컴파일 실패(실행 중단):\n- " + "\n- ".join(map(str, problems)))


def _val(v: Any) -> str:
    return str(v.value) if isinstance(v, Enum) else str(v)


@dataclass
class Card:
    dk_id: str
    obj: OntologyObject            # 온톨로지 DomainKnowledge 로 검증된 값
    raw: RawCard
    when: CompiledExpr | None

    @property
    def type(self) -> str:
        return _val(self.obj.type)  # type: ignore[attr-defined]

    @property
    def status(self) -> str:
        return _val(self.obj.status)  # type: ignore[attr-defined]

    @property
    def scope(self) -> dict[str, list[str]]:
        return self.obj.scope or {}  # type: ignore[attr-defined]

    @property
    def then(self) -> dict[str, Any]:
        return self.obj.then or {}  # type: ignore[attr-defined]

    @property
    def data(self) -> dict[str, Any]:
        return self.obj.data or {}  # type: ignore[attr-defined]

    @property
    def refines(self) -> list[str]:
        return self.raw.data.get("refines") or []  # type: ignore[union-attr]

    def in_effect(self, as_of: date) -> bool:
        start, end = self.obj.effective_from, self.obj.effective_to  # type: ignore[attr-defined]
        return (start is None or start <= as_of) and (end is None or as_of <= end)


@dataclass
class KnowledgeBase:
    cards: dict[str, Card]
    knowledge_hash: str
    warnings: list[Problem] = field(default_factory=list)

    def ordered(self) -> list[Card]:
        return [self.cards[k] for k in sorted(self.cards)]

    def by_status(self, *status: str) -> list[Card]:
        return [c for c in self.ordered() if c.status in status]

    def vocab(self, dk_id: str) -> list[str]:
        return list(self.cards[dk_id].data.get("words") or [])

    def broad_words(self) -> set[str]:
        """active vocabulary 카드의 단어 전체(mentions_any_line_item 에서 제외할 광의어)."""
        return {w.upper() for c in self.by_status("active") if c.type == "vocabulary" for w in c.data.get("words") or []}

    def alias_map(self, target: str, statuses: tuple[str, ...] = ("active",)) -> dict[str, tuple[str, str]]:
        """정규화한 표기 → (표준값, 카드 ID)."""
        out: dict[str, tuple[str, str]] = {}
        for c in self.by_status(*statuses):
            if c.type == "alias" and c.data.get("target") == target:
                for canon, variants in (c.data.get("map") or {}).items():
                    for v in [canon, *variants]:
                        out[norm_token(v)] = (canon, c.dk_id)
        return out


def _check_location(r: RawCard, d: dict[str, Any], canon: str, variants: Any, bad: Any, warnings: list[Problem]) -> None:
    """장소 카드: scope.mode는 SEA 또는 AIR 하나, 코드는 참조 목록에 있어야 함(D-2026-12-10-32)."""
    from ..extract import locations as L

    modes = (d.get("scope") or {}).get("mode") or []
    if len(modes) != 1 or modes[0] not in ("SEA", "AIR"):
        bad(r, "scope", "장소 카드(location_code)는 scope.mode에 SEA 또는 AIR 하나만")
        return
    if not variants:
        bad(r, "data", f"{canon}: 표기 목록이 비어 있습니다")
    if modes[0] == "SEA":
        row = L.unlocode().get(canon)
        if row is None:
            bad(r, "data", f"UN/LOCODE 항만·공항 목록에 없는 코드: {canon}(reference_data/codes/locations_unlocode.csv)")
        elif row["is_seaport"] != "Y":
            warnings.append(Problem(str(d.get("id")), r.file, r.line_of("data"),
                                    f"{canon}은 공식 목록상 항만이 아님({row['name_ascii']}). 관행 코드로 인정하는 카드입니다"))
    elif L.airport(canon) is None and canon not in L.city_codes():
        bad(r, "data", f"공항 목록(중복 없는 IATA)·도시 코드 목록에 없는 코드: {canon}")


def norm_token(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[.,]", " ", s.upper())).strip()


def package_codes(path: Path = PACKAGE_TYPES_CSV) -> set[str]:
    with path.open(encoding="utf-8") as fh:
        return {r["code"] for r in csv.DictReader(fh)}


def partner_ids(path: Path = PARTNERS_YAML) -> set[str]:
    return {p["partner_id"] for p in yaml.safe_load(path.read_text(encoding="utf-8"))["partners"]}


def compile_knowledge(
    directory: Path = KNOWLEDGE_DIR, *, ontology: Ontology | None = None, registry: RuleRegistry | None = None,
) -> KnowledgeBase:
    ont = ontology or default_ontology()
    reg = registry or load_registry(ontology=ont)
    raws = read_cards(directory)
    problems: list[Problem] = []
    warnings: list[Problem] = []
    cards: dict[str, Card] = {}
    pk_codes, partners = package_codes(), partner_ids()
    enum_values = {n: {m.value for m in e} for n, e in ont.enums.items()}

    def bad(r: RawCard, key: str | None, msg: str) -> None:
        dk = (r.data or {}).get("id") or r.heading_id
        problems.append(Problem(str(dk), r.file, r.line_of(key) if key else r.line, msg))

    seen: dict[str, RawCard] = {}
    for r in raws:
        if r.data is None:
            bad(r, None, r.yaml_error or "yaml 없음")
            continue
        d = r.data
        dk = d.get("id")
        if dk != r.heading_id:
            bad(r, "id", f"제목 줄 ID({r.heading_id})와 id 값({dk})이 다릅니다")
        if not isinstance(dk, str) or not _ID.match(dk):
            bad(r, "id", "ID 형식은 DK-<주제>-<3자리 번호>")
            continue
        if dk in seen:
            bad(r, "id", f"ID 중복(처음 정의: {seen[dk].file}:{seen[dk].line})")
            continue
        seen[dk] = r
        missing = [k for k in _KEYS_REQUIRED if k not in d]
        if missing:
            bad(r, None, f"필수 키 없음: {', '.join(missing)}")
            continue
        unknown = sorted(set(d) - _KEYS_ALLOWED)
        if unknown:
            bad(r, unknown[0], f"규격에 없는 키: {', '.join(unknown)}(Finding을 지우거나 숨기는 키는 존재하지 않습니다)")
            continue
        typ, status = d["type"], d["status"]
        if r.in_drafts and status != "draft":
            bad(r, "status", "_drafts/의 카드는 draft만 가능합니다(활성화는 사람이 주제별 파일로 옮겨서)")
        if status == "active":
            if not d.get("approved_by") or not d.get("approved_at"):
                bad(r, "approved_by", "active 카드는 approved_by, approved_at 필수")
            elif str(d["approved_by"]).startswith(EXAMPLE_MARK):
                warnings.append(Problem(dk, r.file, r.line_of("approved_by"), f"승인자가 예시 값입니다: {d['approved_by']}"))
        if d.get("effective_to") and d.get("effective_from") and d["effective_to"] < d["effective_from"]:
            bad(r, "effective_to", "effective_to가 effective_from보다 이릅니다")
        # 온톨로지 DomainKnowledge 로 타입·열거값 검증
        values = {k: d.get(k) for k in ["title", "type", "status", "relation_to_law", "scope", "when", "then", "data",
                                        "author", "approved_by", "approved_at", "effective_from", "effective_to", "source"]}
        values.update(dk_id=dk, source_file=r.file, line_no=r.line, card_sha256=r.section_sha256)
        if values["approved_by"] is not None:
            values["approved_by"] = str(values["approved_by"])
        try:
            obj = ont.new("DomainKnowledge", **values)
        except Exception as exc:  # pydantic ValidationError
            first = str(exc).splitlines()
            bad(r, None, "형식 오류: " + " / ".join(first[1:4]))
            continue
        # refines
        refines = d.get("refines")
        if not isinstance(refines, list):
            bad(r, "refines", "refines는 목록이어야 합니다([] 가능)")
        else:
            for rid in refines:
                try:
                    reg.get(rid)
                except KeyError:
                    bad(r, "refines", f"없는 법정 규칙: {rid}")
        # scope
        scope = d.get("scope") or {}
        if not isinstance(scope, dict):
            bad(r, "scope", "scope는 키-값 형식이어야 합니다")
            scope = {}
        for k, v in scope.items():
            if k not in _SCOPE_KEYS:
                bad(r, "scope", f"scope에 쓸 수 없는 키: {k}(가능: {', '.join(sorted(_SCOPE_KEYS))})")
                continue
            if not isinstance(v, list) or not v:
                bad(r, "scope", f"scope.{k}는 값 목록이어야 합니다")
                continue
            allowed = {"mode": enum_values["Mode"], "load_type": enum_values["LoadType"], "direction": enum_values["Direction"],
                       "partner_id": partners}.get(k)
            if allowed is not None and set(map(str, v)) - allowed:
                bad(r, "scope", f"scope.{k}에 없는 값: {sorted(set(map(str, v)) - allowed)}")
            if k == "pol_country" and any(not re.fullmatch(r"[A-Z]{2}", str(x)) for x in v):
                bad(r, "scope", "scope.pol_country는 ISO 2자리 국가코드")
        # 유형별 키
        when = None
        if typ in ("check", "policy"):
            if not d.get("when") or not d.get("then"):
                bad(r, None, f"{typ} 카드는 when, then 필수")
            else:
                try:
                    when = compile_expr(d["when"])
                except ExprError as exc:
                    bad(r, "when", f"조건식 오류: {exc}")
                then = d["then"]
                if not isinstance(then, dict):
                    bad(r, "then", "then은 키-값 형식이어야 합니다")
                else:
                    extra = set(then) - _THEN_KEYS[typ]
                    if extra:
                        bad(r, "then", f"{typ} 카드 then에 쓸 수 없는 키: {sorted(extra)}")
                    if typ == "check" and then.get("severity") not in enum_values["Severity"]:
                        bad(r, "then", "check 카드 then.severity는 INFO/WARN/ERROR")
                    if typ == "policy" and not (then.get("require_role") or then.get("require_checklist")):
                        bad(r, "then", "policy 카드는 require_role 또는 require_checklist 필요")
                    if "require_checklist" in then and not (isinstance(then["require_checklist"], list) and all(isinstance(x, str) for x in then["require_checklist"])):
                        bad(r, "then", "require_checklist는 문자열 목록")
                    if not then.get("message"):
                        bad(r, "then", "then.message 필수(담당자에게 보일 문장)")
        else:
            for k in ("when", "then"):
                if k in d:
                    bad(r, k, f"{typ} 카드에는 {k}를 쓸 수 없습니다")
        data = d.get("data")
        if typ in ("alias", "vocabulary", "parser_hint") and not isinstance(data, dict):
            bad(r, "data", f"{typ} 카드는 data 필수")
            data = {}
        if typ == "alias":
            target, amap = data.get("target"), data.get("map")
            if target not in _ALIAS_TARGETS:
                bad(r, "data", f"alias data.target은 {sorted(_ALIAS_TARGETS)} 중 하나")
            if not isinstance(amap, dict):
                bad(r, "data", "alias data.map은 키-값 형식")
            else:
                if not amap and status != "draft":
                    bad(r, "data", "매핑이 비어 있는 alias는 draft만 가능")
                for canon, variants in amap.items():
                    if not isinstance(variants, list) or not all(isinstance(v, str) for v in variants):
                        bad(r, "data", f"{canon}: 표기 목록은 문자열 목록")
                    if target == "package_type_code" and canon not in pk_codes:
                        bad(r, "data", f"관세청 포장종류 부호에 없는 값: {canon}(reference_data/codes/package_types.csv)")
                    if target == "location_code":
                        _check_location(r, d, str(canon), variants, bad, warnings)
                    if target == "name_abbreviation":
                        longer = [v for v in variants if len(norm_token(v)) <= len(norm_token(str(canon)))]
                        if longer:
                            bad(r, "data", f"{canon}: 약어가 원래 표기보다 짧지 않음 {longer}(줄여 쓰기 카드)")
        if typ == "vocabulary":
            words = data.get("words")
            if not isinstance(words, list) or not words or not all(isinstance(w, str) for w in words):
                bad(r, "data", "vocabulary data.words는 비어 있지 않은 문자열 목록")
        if typ == "parser_hint" and not isinstance(data.get("fields"), dict):
            bad(r, "data", "parser_hint data.fields 필수")
        cards[dk] = Card(dk, obj, r, when)

    # 카드 사이 검사
    for c in cards.values():
        if c.when:
            for ref in sorted(c.when.vocab_refs):
                v = cards.get(ref)
                if v is None or v.type != "vocabulary":
                    problems.append(Problem(c.dk_id, c.raw.file, c.raw.line_of("when"), f"vocab(\"{ref}\"): vocabulary 카드가 없습니다"))
                elif c.status in ("active", "experimental") and v.status != "active":
                    problems.append(Problem(c.dk_id, c.raw.file, c.raw.line_of("when"), f"vocab(\"{ref}\")가 {v.status} 상태라 쓸 수 없습니다(active만)"))
    # alias 충돌: 적용 대상(active, experimental)끼리 같은 표기를 다른 값으로 매핑 금지
    # 장소 카드는 해상·항공을 따로 본다(같은 표기가 해상 항만·항공 공항으로 다를 수 있음), 표기는 장소 비교 키로
    from ..extract.locations import name_key

    for target, mode in [(t, None) for t in sorted(_ALIAS_TARGETS - {"location_code"})] + [("location_code", "SEA"), ("location_code", "AIR")]:
        seen_map: dict[str, tuple[str, str]] = {}
        for c in sorted(cards.values(), key=lambda x: x.dk_id):
            if c.type != "alias" or c.status not in ("active", "experimental") or c.data.get("target") != target:
                continue
            if mode and mode not in map(str, c.scope.get("mode") or []):
                continue
            for canon, variants in (c.data.get("map") or {}).items():
                for v in ([] if mode else [canon]) + list(variants or []):
                    k = name_key(v) if mode else norm_token(v)
                    if k in seen_map and seen_map[k][0] != canon:
                        problems.append(Problem(c.dk_id, c.raw.file, c.raw.line_of("data"),
                                                f"표기 '{v}'가 {seen_map[k][1]}에서는 {seen_map[k][0]}, 여기서는 {canon}(alias 충돌)"))
                    seen_map.setdefault(k, (canon, c.dk_id))

    if problems:
        raise KnowledgeError(sorted(problems, key=lambda p: (p.file, p.line, p.message)))
    h = hashlib.sha256("\n".join(f"{k}:{cards[k].raw.section_sha256}" for k in sorted(cards)).encode()).hexdigest()
    return KnowledgeBase(cards, h, warnings)
