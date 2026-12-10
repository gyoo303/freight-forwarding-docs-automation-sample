"""컴파일된 지식 카드를 선적 그래프 1건에 적용한다(설계 2-3 apply_knowledge, 3-6-5).

여기서 만드는 KnowledgeHit 은 판단 재료다. 법정 Finding 과 합치는 것은 6단계(규칙 구현)에서 한다.
- check  : when 참 → 카드 심각도 그대로(experimental 은 INFO). UNKNOWN → INFO "판단 불가"
- policy : when 참 → 승인 조건 추가(experimental 은 enforce=False, 경고만)
- alias  : active 는 표기를 표준값으로 바꿈. experimental 은 바꾸지 않고 "후보"만 남김(D-2026-12-10-13)
- parser_hint : scope 가 맞으면 추출 힌트로 표시(판단에 쓰지 않음)
- note   : scope 가 맞으면 리포트 "담당자 참고"
- draft, retired, 유효기간 밖 카드는 적용하지 않음
"""

from __future__ import annotations

import re
import unicodedata
from enum import Enum
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from ..model.graph import OntologyGraph
from ..model.loader import OntologyObject
from .compiler import PARTNERS_YAML, Card, KnowledgeBase, norm_token
from .expr import UNKNOWN

TRANSPORT_TYPES = ("HBL", "HAWB")
_TOKEN = re.compile(r"[A-Z0-9]+(?:-[A-Z0-9]+)*")


@dataclass(frozen=True)
class KnowledgeHit:
    dk_id: str
    type: str
    status: str
    effect: str                     # FINDING | POLICY | ALIAS_APPLIED | ALIAS_CANDIDATE | PARSER_HINT | NOTE
    outcome: str                    # TRUE | UNDETERMINED | APPLIED
    severity: str | None = None
    enforce: bool = True
    message: str = ""
    refines: tuple[str, ...] = ()
    detail: tuple[tuple[str, str], ...] = ()


@dataclass
class KnowledgeReport:
    shipment_id: str
    knowledge_hash: str
    as_of: date
    hits: list[KnowledgeHit] = field(default_factory=list)
    not_applied_drafts: list[str] = field(default_factory=list)

    def ids(self) -> list[str]:
        return sorted({h.dk_id for h in self.hits})

    def hit(self, dk_id: str) -> KnowledgeHit:
        (h,) = [x for x in self.hits if x.dk_id == dk_id]
        return h


def _upper(text: str) -> str:
    return unicodedata.normalize("NFKC", text).upper()


def has_word(text: str, word: str) -> bool:
    """단어 단위 포함(앞뒤가 영문·숫자가 아니어야 함). 여러 단어 구절도 가능."""
    w = re.escape(_upper(word).strip()).replace(r"\ ", r"\s+")
    return re.search(rf"(?<![A-Z0-9]){w}(?![A-Z0-9])", _upper(text)) is not None


def load_partners(path: Path = PARTNERS_YAML) -> list[dict[str, Any]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["partners"]


def resolve_partner(issuer_name: str | None, partners: list[dict[str, Any]] | None = None) -> str | None:
    """서류 발행자명 → partner_id. 접두 일치만(퍼지 매칭 없음). 못 찾으면 None."""
    if not issuer_name:
        return None
    name = norm_token(issuer_name)
    hits = [p["partner_id"] for p in (partners or load_partners()) if any(name.startswith(norm_token(m)) for m in p["match"])]
    return hits[0] if len(hits) == 1 else None


class CaseContext:
    """조건식 해석기에 필드 값과 함수를 제공한다. 그래프 1건(Shipment 1개)을 대상으로 한다."""

    def __init__(self, g: OntologyGraph, kb: KnowledgeBase):
        self.g, self.kb = g, kb
        (self.shipment,) = list(g.nodes("Shipment"))
        docs = g.targets(self.shipment, "HAS_DOCUMENT")
        self.tdoc = self._one(docs, TRANSPORT_TYPES)
        self.pl = self._one(docs, ("PL",))
        self.ci = self._one(docs, ("CI",))
        self._lines = sorted(g.targets(self.ci, "HAS_LINE"), key=lambda x: x.line_no) if self.ci else []  # type: ignore[attr-defined]
        self._party_alias = kb.alias_map("party_legal_form")

    @staticmethod
    def _one(docs: list[OntologyObject], types: tuple[str, ...]) -> OntologyObject | None:
        found = [d for d in docs if d.doc_type in types]  # type: ignore[attr-defined]
        return found[0] if len(found) == 1 else None

    def _consignee(self, doc: OntologyObject | None) -> str | None:
        if doc is None:
            return None
        p = self.g.target(doc, "PARTY_ROLE", role="consignee")
        return p.name if p else None  # type: ignore[attr-defined]

    def partner_id(self) -> str | None:
        p = self.g.target(self.tdoc, "ISSUED_BY") if self.tdoc else None
        return p.partner_id if p else None  # type: ignore[attr-defined]

    def pol_country(self) -> str | None:
        loc = self.g.target(self.shipment, "LOADED_AT")
        if loc:
            return loc.country  # type: ignore[attr-defined]
        c = self.g.target(self.shipment, "LOADED_IN_COUNTRY")   # 적재항 코드는 확인 불가, 나라만 확정
        return c.country_code if c else None  # type: ignore[attr-defined]

    # ── EvalContext ──
    def lines(self) -> list[Any]:
        return self._lines

    def field(self, path: str, line: Any | None) -> Any:
        root, attr = path.split(".", 1)
        if root == "line":
            return getattr(line, attr, None)
        if root == "shipment":
            if attr == "pol_country":
                return self.pol_country()
            if attr == "partner_id":
                return self.partner_id()
            v = getattr(self.shipment, attr, None)
            return v.value if isinstance(v, Enum) else v
        if root == "transport_doc":
            return self._consignee(self.tdoc) if attr == "consignee_name" else getattr(self.tdoc, attr, None)
        if root == "packing_list":
            return getattr(self.pl, attr, None)
        if root == "invoice":
            return self._consignee(self.ci) if attr == "consignee_name" else getattr(self.ci, attr, None)
        raise KeyError(path)

    def call(self, name: str, args: list[Any]) -> Any:
        if name == "vocab":
            return self.kb.vocab(args[0])
        if any(a is UNKNOWN for a in args):
            return UNKNOWN
        return getattr(self, f"fn_{name}")(*args)

    # ── 허용 함수(_SCHEMA.md 3장) ──
    @staticmethod
    def fn_weight_diff_ratio(a: Decimal, b: Decimal) -> Any:
        a, b = Decimal(a), Decimal(b)
        return UNKNOWN if b == 0 else abs(a - b) / b

    @staticmethod
    def fn_contains_any(text: str, words: list[str]) -> bool:
        return any(has_word(text, w) for w in words)

    @staticmethod
    def fn_contains_word(text: str, word: str) -> bool:
        return has_word(text, word)

    @staticmethod
    def fn_hs_startswith(hs: str, prefixes: list[str]) -> bool:
        h = re.sub(r"[.\s]", "", str(hs))
        return any(h.startswith(re.sub(r"[.\s]", "", str(p))) for p in prefixes)

    def fn_normalized(self, text: str) -> str:
        return normalize_party(text, self._party_alias)

    def fn_mentions_any_line_item(self, text: str) -> bool:
        """CI 품목명의 핵심 단어가 text에 하나라도 있으면 참.
        핵심 단어 = 품목명에서 ' FOR ' 뒤(용도 표시)를 뺀 부분의 4자 이상 영문 단어. 숫자가 섞인 모델번호와 광의어(active vocabulary)는 제외.
        """
        broad = self.kb.broad_words()
        for li in self._lines:
            desc = _upper(li.description or "")  # type: ignore[attr-defined]
            core = re.split(r"\sFOR\s", desc, maxsplit=1)[0]
            for tok in _TOKEN.findall(core):
                if len(tok) >= 4 and not any(ch.isdigit() for ch in tok) and tok not in broad and has_word(text, tok):
                    return True
        return False


def normalize_party(text: str, alias: dict[str, tuple[str, str]]) -> str:
    """대문자화·NFKC·구두점(.,) 제거·공백 정리 후 법인격 표기를 alias 표준값으로 통일(긴 표기부터)."""
    s = norm_token(_upper(text))
    for variant in sorted(alias, key=lambda v: (-len(v), v)):
        canon = alias[variant][0]
        s = re.sub(rf"(?<![A-Z0-9]){re.escape(variant)}(?![A-Z0-9])", canon, s)
    return re.sub(r"\s+", " ", s).strip()


def _plain(v: Any) -> str:
    return str(v.value) if isinstance(v, Enum) else str(v)


def _scope_ok(card: Card, ctx: CaseContext) -> Any:
    for k, allowed in card.scope.items():
        v = ctx.field(f"shipment.{k}", None)
        if v is None:
            return UNKNOWN
        if _plain(v) not in set(map(str, allowed)):
            return False
    return True


def apply_knowledge(g: OntologyGraph, kb: KnowledgeBase, as_of: date) -> KnowledgeReport:
    ctx = CaseContext(g, kb)
    rep = KnowledgeReport(ctx.shipment.key, kb.knowledge_hash, as_of)
    rep.not_applied_drafts = [c.dk_id for c in kb.by_status("draft")]
    for c in kb.by_status("active", "experimental"):
        if not c.in_effect(as_of):
            continue
        scope = _scope_ok(c, ctx)
        exp = c.status == "experimental"
        base = dict(dk_id=c.dk_id, type=c.type, status=c.status, refines=tuple(c.refines))
        if scope is UNKNOWN:
            # 적용 범위를 판단할 값이 없음(예: 파트너 미확인) → 참/거짓을 추측하지 않고 알림
            if c.type in ("check", "policy"):
                rep.hits.append(KnowledgeHit(**base, effect="FINDING", outcome="UNDETERMINED", severity="INFO",
                                             message="적용 범위를 판단할 값이 없어 이 카드를 적용하지 못했습니다"))
            continue
        if scope is False:
            continue
        if c.type == "check":
            r = c.when.evaluate(ctx)  # type: ignore[union-attr]
            if r is True:
                sev = "INFO" if exp else c.then["severity"]
                rep.hits.append(KnowledgeHit(**base, effect="FINDING", outcome="TRUE", severity=sev, message=c.then["message"]))
            elif r is UNKNOWN:
                rep.hits.append(KnowledgeHit(**base, effect="FINDING", outcome="UNDETERMINED", severity="INFO",
                                             message="조건에 필요한 값이 서류에서 확인되지 않아 판단하지 못했습니다"))
        elif c.type == "policy":
            r = c.when.evaluate(ctx)  # type: ignore[union-attr]
            if r is True or r is UNKNOWN:
                # 승인 조건은 값이 불확실하면 보수적으로 건다(policy 는 엄격한 쪽)
                detail = [("require_role", c.then.get("require_role") or "")]
                detail += [("checklist", x) for x in c.then.get("require_checklist") or []]
                rep.hits.append(KnowledgeHit(**base, effect="POLICY", outcome="TRUE" if r is True else "UNDETERMINED",
                                             enforce=not exp, message=c.then["message"], detail=tuple(detail)))
        elif c.type == "alias":
            detail = _alias_detail(c, ctx, g)
            if detail:
                rep.hits.append(KnowledgeHit(**base, effect="ALIAS_CANDIDATE" if exp else "ALIAS_APPLIED", outcome="APPLIED",
                                             severity="INFO" if exp else None, detail=tuple(detail),
                                             message="시험 적용 카드라 표준값으로 바꾸지 않고 후보로만 표시합니다" if exp else ""))
        elif c.type == "parser_hint":
            rep.hits.append(KnowledgeHit(**base, effect="PARSER_HINT", outcome="APPLIED"))
        elif c.type == "note":
            rep.hits.append(KnowledgeHit(**base, effect="NOTE", outcome="APPLIED", message=c.raw.prose))
    rep.hits.sort(key=lambda h: h.dk_id)
    return rep


def _alias_detail(c: Card, ctx: CaseContext, g: OntologyGraph) -> list[tuple[str, str]]:
    target = c.data["target"]
    variants = {norm_token(v): canon for canon, vs in c.data["map"].items() for v in [canon, *vs]}
    out: set[tuple[str, str]] = set()
    if target == "package_type_code":
        for doc in (ctx.tdoc, ctx.pl):
            unit = getattr(doc, "package_unit", None) if doc else None
            if unit and norm_token(unit) in variants:
                out.add((unit, variants[norm_token(unit)]))
    elif target == "location_code":
        # 운송서류 장소 칸의 원문(근거 인용)을 이 카드만으로 다시 해석해 카드가 코드를 정했는지 본다
        from ..extract.locations import aliases_from_cards, resolve

        mode = _plain(ctx.shipment.mode)  # type: ignore[attr-defined]
        al = aliases_from_cards([c]).get(mode, {})
        for fv in g.targets(ctx.tdoc, "HAS_FIELD") if ctx.tdoc else []:
            if fv.field not in ("port_of_loading", "port_of_discharge", "transshipment"):  # type: ignore[attr-defined]
                continue
            ev = g.target(fv, "SUPPORTED_BY")
            for text in (ev.text_span.splitlines() if ev else []):  # type: ignore[attr-defined]
                r = resolve(text, mode, aliases=al)
                if r.dk_id == c.dk_id:
                    out.add((text, r.code or ""))
    elif target == "party_legal_form":
        for p in g.nodes("Party"):
            name = norm_token(p.name)  # type: ignore[attr-defined]
            for v, canon in variants.items():
                if re.search(rf"(?<![A-Z0-9]){re.escape(v)}(?![A-Z0-9])", name):
                    out.add((v, canon))
    return sorted(out)
