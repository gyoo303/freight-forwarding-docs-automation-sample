"""법정 규칙 13개 판단 함수(설계 2-3, 3-2). 메타데이터(근거·심각도·범위)는 catalog.yaml, 여기는 판단만.

각 함수는 RuleContext를 받아 Finding 목록을 돌려준다. 충족·판단 불가도 Finding으로 남긴다(근거 충족률).
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from functools import lru_cache
from typing import Any

import yaml

from ..knowledge.apply import has_word, normalize_party
from . import checks as C
from .engine import RuleContext, RuleFinding, _v
from .legal import LEGAL_DIR, load_snapshot_meta
from .registry import implements

_TOKEN = re.compile(r"[A-Z0-9]+(?:-[A-Z0-9]+)*")


def _fmt(d: date | None) -> str:
    return d.isoformat() if d else "미상"


# ── R-CORR-01 정정신청 기한 ──────────────────────────
@implements("R-CORR-01")
def compute_correction_deadline(ctx: RuleContext) -> list[RuleFinding]:
    td, pl = ctx.tdoc, ctx.pl
    reasons = []
    if td is not None and pl is not None:
        if td.gross_kg is not None and pl.gross_kg is not None:  # type: ignore[attr-defined]
            r = C.weight_diff_ratio(td.gross_kg, pl.gross_kg)  # type: ignore[attr-defined]
            if r is not None and r > Decimal("0.10"):
                reasons.append(f"총중량 차이 {C.pct(r)}")
        if td.packages is not None and pl.packages is not None and td.packages != pl.packages:  # type: ignore[attr-defined]
            reasons.append(f"포장개수 {td.packages} 대 {pl.packages}")  # type: ignore[attr-defined]
    if not reasons:
        return [ctx.finding("R-CORR-01", "NOT_APPLICABLE", "정정이 필요해 보이는 차이 없음")]
    eta = ctx.eta()
    due = C.correction_deadline(ctx.mode, eta)
    art = "제12조제3항제3호" if ctx.mode == "SEA" else "제25조제3항제2호"
    basis = f"{art}: 그 밖의 사유는 입항일부터 60일 이내(입항일 = ETA {_fmt(eta)})"
    ctx.deadline("R-CORR-01", "CORRECT", basis, due, True, False,
                 "하선(하기)결과·반입 이상보고 대상이면 보고서 제출일부터 15일(제1호)")
    if due is None:
        return [ctx.finding("R-CORR-01", "UNDETERMINED", f"정정 사유({', '.join(reasons)})가 있으나 ETA가 없어 정정 기한 계산 불가")]
    return [ctx.finding("R-CORR-01", "SATISFIED", f"적하목록 제출 후 정정한다면 {due.isoformat()}까지({', '.join(reasons)}). 제출 전이면 바로잡아 제출")]


# ── R-DESC-01 품명 ──────────────────────────────────
# 별표 1 일반사항 6이 금지하는 네 가지: 의미 없는 문자만 / 광의어만 / 상표명만 / 부지약관 문구만.
# 광의어 목록은 원문에 없어 vocabulary 카드(DK-DESC-001, SUPPLEMENT)를 쓴다. 상표명은 판단 수단이 없어 보지 않는다.
_STC = re.compile(r"\b(SAID TO CONTAIN|STC|SHIPPER'?S LOAD,?\s*(AND\s*)?COUNT|SLAC)\b")


def core_words(desc: str, broad: set[str]) -> list[str]:
    """CI 품목명의 핵심 단어: ' FOR ' 뒤(용도 표시)를 뺀 부분의 4자 이상 영문 단어. 모델번호·광의어 제외(D-2026-12-10-17)."""
    core = re.split(r"\sFOR\s", (desc or "").upper(), maxsplit=1)[0]
    return [t for t in dict.fromkeys(_TOKEN.findall(core))
            if len(t) >= 4 and not any(ch.isdigit() for ch in t) and t not in broad]


@implements("R-DESC-01")
def check_description_specificity(ctx: RuleContext) -> list[RuleFinding]:
    head = getattr(ctx.tdoc, "description_head", None) if ctx.tdoc else None
    ev = ctx.ev((ctx.tdoc, "description_head"))
    if not head:
        return [ctx.finding("R-DESC-01", "UNDETERMINED", "운송서류 품명을 읽지 못해 판단 불가")]
    up = head.upper()
    if not re.search(r"[A-Z]{2,}", up):
        return [ctx.finding("R-DESC-01", "VIOLATION", f"품명 '{head}': 의미 없는 문자·숫자만 있음(별표 1 일반사항 6)", evidence=ev,
                            action="CI 품목명 기준으로 품명 작성")]
    if _STC.search(up) and not re.search(r"[A-Z]{2,}", _STC.sub(" ", up).replace("CONTAINER", "")):
        return [ctx.finding("R-DESC-01", "VIOLATION", f"품명 '{head}': 부지약관 문구만 있음(별표 1 일반사항 6)", evidence=ev,
                            action="CI 품목명 기준으로 품명 작성")]
    broad = ctx.kb.broad_words()
    used = sorted(w for w in broad if has_word(head, w))
    if not used:
        return [ctx.finding("R-DESC-01", "SATISFIED", f"품명 '{head}': 광의어 없음" + ("" if broad else "(광의어 목록 카드 없음)"), evidence=ev)]
    words = [w for li in ctx.lines() for w in core_words(li.description or "", broad)]  # type: ignore[attr-defined]
    if not words:
        return [ctx.finding("R-DESC-01", "UNDETERMINED", f"품명 '{head}'에 광의어({', '.join(used)})가 있으나 CI 품목이 없어 대조 불가", evidence=ev)]
    hit = [w for w in dict.fromkeys(words) if has_word(head, w)]
    if hit:
        return [ctx.finding("R-DESC-01", "SATISFIED", f"품명 '{head}': 광의어({', '.join(used)})와 함께 CI 품목 단어({', '.join(hit[:5])})가 있음", evidence=ev)]
    return [ctx.finding("R-DESC-01", "VIOLATION",
                        f"품명 '{head}': 광의어({', '.join(used)}) 외에 CI 품목({', '.join(list(dict.fromkeys(words))[:6])})을 알 수 있는 단어가 없음(별표 1 일반사항 6, 광의어 목록 DK-DESC-001)",
                        evidence=ev, action="CI 품목명 기준으로 구체적인 품명으로 적하목록 작성, 필요하면 해외 파트너에 B/L 품명 정정 요청")]


# ── R-DL 제출 기한 ──────────────────────────────────
def _submit(ctx: RuleContext, rule_id: str) -> list[RuleFinding]:
    country = ctx.pol_country()
    region, why = C.region_of(ctx.mode, country)
    out: list[RuleFinding] = []
    if ctx.g.targets(ctx.shipment, "TRANSSHIPPED_AT"):
        out.append(ctx.finding(rule_id, "UNDETERMINED", "환적 건: 원래 적재항 기준으로 기한을 계산함. 기한 기준 항구 확인 필요(D-2026-12-10-20)"))
    if region is None:
        return out + [ctx.finding(rule_id, "UNDETERMINED", f"제출 기한 판단 불가: {why}")]
    calcs = C.submit_deadlines(ctx.mode, region, ctx.loaded_on(), ctx.eta())
    for c in calcs:
        ctx.deadline(rule_id, "SUBMIT", c.basis, c.due, c.is_estimate, c.warning_basis, c.note)
    warn = next(c for c in calcs if c.warning_basis)
    ref = "; ".join(f"참고: {c.basis} → {_fmt(c.due)}" for c in calcs if not c.warning_basis)
    tail = f" ({ref})" if ref else ""
    label = "근거리" if region == "NEAR" else "일반"
    if warn.due is None:
        return out + [ctx.finding(rule_id, "UNDETERMINED", f"{why}({label}). {warn.basis}: {warn.note or '기준일 없음'}{tail}")]
    days = (warn.due - ctx.as_of).days
    if days < 0:
        return out + [ctx.finding(rule_id, "VIOLATION", f"제출 기한 경과({warn.due.isoformat()}, {label} 지역, {warn.basis}). 제출 여부 확인{tail}",
                                  action="적하목록 제출 여부 확인. 미제출이면 즉시 제출하고 지연 사유 기록")]
    state = "오늘 마감" if days == 0 else f"{days}일 남음"
    return out + [ctx.finding(rule_id, "SATISFIED", f"제출 기한 {warn.due.isoformat()}({state}, {label} 지역, {warn.basis}){tail}")]


@implements("R-DL-SEA-01")
def compute_submit_deadline_sea(ctx: RuleContext) -> list[RuleFinding]:
    return _submit(ctx, "R-DL-SEA-01")


@implements("R-DL-AIR-01")
def compute_submit_deadline_air(ctx: RuleContext) -> list[RuleFinding]:
    return _submit(ctx, "R-DL-AIR-01")


# ── R-ID 번호 ──────────────────────────────────────
@implements("R-ID-AWB-01")
def validate_awb_no(ctx: RuleContext) -> list[RuleFinding]:
    no = getattr(ctx.tdoc, "master_no", None) if ctx.tdoc else None
    ev = ctx.ev((ctx.tdoc, "master_no"))
    if not no:
        return [ctx.finding("R-ID-AWB-01", "UNDETERMINED", "MAWB 번호를 읽지 못해 판단 불가")]
    ok, msg = C.validate_awb_no(no)
    if ok:
        return [ctx.finding("R-ID-AWB-01", "SATISFIED", msg, evidence=ev)]
    return [ctx.finding("R-ID-AWB-01", "VIOLATION", msg, evidence=ev, action="항공사·콘솔사에 MAWB 번호 확인")]


@implements("R-ID-CNTR-01")
def validate_container_no(ctx: RuleContext) -> list[RuleFinding]:
    nos = sorted(c.container_no for c in ctx.g.targets(ctx.shipment, "STUFFED_IN"))  # type: ignore[attr-defined]
    if not nos:
        return [ctx.finding("R-ID-CNTR-01", "UNDETERMINED", "컨테이너 번호가 없어 판단 불가")]
    res = [C.validate_container_no(n) for n in nos]
    bad = [m for ok, m in res if not ok]
    if bad:
        return [ctx.finding("R-ID-CNTR-01", "VIOLATION", "; ".join(bad), action="선사·포워더에 컨테이너 번호 확인")]
    return [ctx.finding("R-ID-CNTR-01", "SATISFIED", "; ".join(m for _, m in res))]


# ── R-META-01 고시 현행 ─────────────────────────────
@implements("R-META-01")
def check_ruleset_freshness(ctx: RuleContext) -> list[RuleFinding]:
    meta = load_snapshot_meta()[0]
    n = meta["notice"]
    src = ctx.registry.sources["KCS-2026-53"]
    problems = []
    if str(n["number"]) != str(src["number"]):
        problems.append(f"스냅샷 고시 {n['number']} ≠ 카탈로그 {src['number']}")
    if str(n["effective_from"]) != str(src["effective_from"]):
        problems.append(f"시행일 {n['effective_from']} ≠ 카탈로그 {src['effective_from']}")
    bad_hash = [k for k, r in ctx.records.items() if not r.hash_ok()]
    if bad_hash:
        problems.append(f"스냅샷 해시 불일치 {bad_hash}")
    if ctx.as_of < date.fromisoformat(str(n["effective_from"])):
        problems.append(f"기준일 {ctx.as_of}이 시행일 {n['effective_from']} 이전")
    if problems:
        return [ctx.finding("R-META-01", "VIOLATION", "; ".join(problems), action="법령 스냅샷 갱신(RefreshLegalSource) 후 재실행")]
    return [ctx.finding("R-META-01", "SATISFIED", f"{n['number']}(시행 {n['effective_from']}) 스냅샷 {len(meta['records'])}건 해시 일치")]


# ── R-PARTY-01 당사자 ──────────────────────────────
_TO_ORDER = re.compile(r"^\s*TO\s+(THE\s+)?ORDER\b", re.I)


@implements("R-PARTY-01")
def normalize_party_rule(ctx: RuleContext) -> list[RuleFinding]:
    alias = ctx.kb.alias_map("party_legal_form")
    out: list[RuleFinding] = []
    td_con = ctx.party(ctx.tdoc, "consignee")
    if td_con and _TO_ORDER.match(td_con):
        out.append(ctx.finding("R-PARTY-01", "VIOLATION", f"지시식 수하인('{td_con}'): 실제 수하인·통지처 확인 필요(D-2026-12-10-10)",
                               evidence=ctx.ev((ctx.tdoc, "consignee")), action="통지처와 실제 수입자 확인"))
    notify = ctx.party(ctx.tdoc, "notify")
    if ctx.tdoc is not None and not notify:
        out.append(ctx.finding("R-PARTY-01", "UNDETERMINED", "운송서류 통지처가 비어 있음(적하목록 통지처는 필수)"))
    compared, cev = [], []
    for role in ("consignee", "shipper"):
        a, b = ctx.party(ctx.tdoc, role), ctx.party(ctx.ci, role)
        if not a or not b or (role == "consignee" and _TO_ORDER.match(a)):
            continue
        na, nb = normalize_party(a, alias), normalize_party(b, alias)
        ev = ctx.ev((ctx.tdoc, role), (ctx.ci, role))
        if na != nb:
            out.append(ctx.finding("R-PARTY-01", "VIOLATION",
                                   f"{'수하인' if role == 'consignee' else '송하인'} 불일치: {ctx.doc_name(ctx.tdoc)} '{a}' / CI '{b}'(정리 후 '{na}' / '{nb}')",
                                   evidence=ev, action="같은 주체인지 확인하고 다르면 서류 정정 요청"))
        else:
            compared.append(f"{'수하인' if role == 'consignee' else '송하인'} 일치('{a}' = '{b}', 정리 후 '{na}')")
            cev.extend(ev)
    if not compared and not out:
        return [ctx.finding("R-PARTY-01", "UNDETERMINED", "비교할 당사자명이 없음")]
    if compared:
        out.append(ctx.finding("R-PARTY-01", "SATISFIED", "; ".join(compared), evidence=tuple(cev)))
    return out


# ── R-PKG 포장 ─────────────────────────────────────
@implements("R-PKG-01")
def check_package_consistency(ctx: RuleContext) -> list[RuleFinding]:
    td, pl = ctx.tdoc, ctx.pl
    vals: list[tuple[str, int]] = []
    if td is not None and td.packages is not None:  # type: ignore[attr-defined]
        vals.append((ctx.doc_name(td), td.packages))  # type: ignore[attr-defined]
    if pl is not None and pl.packages is not None:  # type: ignore[attr-defined]
        vals.append(("P/L", pl.packages))  # type: ignore[attr-defined]
    n, rng = C.marks_count(getattr(pl, "marks", None) if pl else None)
    if n is not None:
        vals.append((f"화인({rng})", n))
    ev = ctx.ev((td, "packages"), (pl, "packages"), (pl, "marks"))
    if len(vals) < 2:
        return [ctx.finding("R-PKG-01", "UNDETERMINED", "포장개수를 비교할 서류 값이 둘 이상 없음", evidence=ev)]
    text = ", ".join(f"{k} {v}" for k, v in vals)
    if len({v for _, v in vals}) > 1:
        return [ctx.finding("R-PKG-01", "VIOLATION", f"포장개수 불일치: {text}", evidence=ev,
                            action="분할선적·누락 여부 확인 후 적하목록 포장개수 확정(필요하면 B/L 정정)")]
    return [ctx.finding("R-PKG-01", "SATISFIED", f"포장개수 일치: {text}", evidence=ev)]


@implements("R-PKG-02")
def select_manifest_package_unit(ctx: RuleContext) -> list[RuleFinding]:
    active = ctx.kb.alias_map("package_type_code")
    trial = ctx.kb.alias_map("package_type_code", ("experimental",))
    from ..knowledge.compiler import norm_token

    units = [(ctx.doc_name(d), getattr(d, "package_unit", None)) for d in (ctx.tdoc, ctx.pl) if d is not None]
    units = [(k, u) for k, u in units if u]
    if not units:
        return [ctx.finding("R-PKG-02", "UNDETERMINED", "포장단위를 읽지 못해 판단 불가")]
    codes, unknown = {}, []
    for k, u in units:
        hit = active.get(norm_token(u))
        if hit:
            codes[f"{k} {u}"] = (hit[0], hit[1])
        else:
            cand = trial.get(norm_token(u))
            unknown.append(f"{k} '{u}'" + (f"(후보 {cand[0]}: 시험 카드 {cand[1]}, 확정 아님)" if cand else ""))
    if unknown:
        return [ctx.finding("R-PKG-02", "UNDETERMINED", f"포장종류 부호 미확정: {', '.join(unknown)}. 관세청 포장종류 부호 확인 필요")]
    distinct = sorted({c for c, _ in codes.values()})
    if len(distinct) > 1:
        return [ctx.finding("R-PKG-02", "UNDETERMINED", f"서류마다 포장종류가 다름({', '.join(f'{k} → {c}' for k, (c, _) in codes.items())}). "
                                                        "2종 이상이면 총중량이 많은 쪽을 적어야 하나 종류별 중량이 없음")]
    via = sorted({dk for _, dk in codes.values()})
    return [ctx.finding("R-PKG-02", "SATISFIED", f"적하목록 포장종류 부호 {distinct[0]}({', '.join(codes)}; 카드 {', '.join(via)})")]


# ── R-SGC-01 특수화물코드 ───────────────────────────
def dg_texts(ctx: RuleContext) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(운송서류 외 원문, 운송서류 원문). 운송서류 화인은 dg_declared 판단에서 제외(설계 2-1)."""
    other = [(f"CI 품목 {li.line_no}", li.description or "") for li in ctx.lines()]  # type: ignore[attr-defined]
    for d in ctx.g.nodes("DangerousGoods"):
        other.append(("위험물 분류", f"UN{str(d.un_no).removeprefix('UN')} CLASS {d.imdg_class}"))  # type: ignore[attr-defined]
    if ctx.pl is not None and getattr(ctx.pl, "marks", None):
        other.append(("P/L 화인", ctx.pl.marks))  # type: ignore[attr-defined]
    td = [(f"{ctx.doc_name(ctx.tdoc)} 품명란", getattr(ctx.tdoc, "description", None) or "")] if ctx.tdoc else []
    return other, td


def derive_special_goods_code(ctx: RuleContext) -> tuple[str | None, str, list[C.DgSignal]]:
    other, td = dg_texts(ctx)
    sig = C.dg_signals(other + td)
    code, why = C.special_goods_code(sig)
    return code, why, sig


@implements("R-SGC-01")
def special_goods_rule(ctx: RuleContext) -> list[RuleFinding]:
    code, why, sig = derive_special_goods_code(ctx)
    declared = getattr(ctx.tdoc, "dg_declared", None) if ctx.tdoc else None
    scope = "검역(QA/QP)·보냉(RF)은 서류에 판단 근거가 없어 자동 판단 범위 밖(D-2026-12-10-37)"
    ev = ctx.ev((ctx.tdoc, "dg_declared"), (ctx.tdoc, "description"), (ctx.pl, "marks"), *((li, "desc") for li in ctx.lines()))
    if code is None:
        return [ctx.finding("R-SGC-01", "UNDETERMINED", f"특수화물코드 판단 불가: {why}. {scope}")]
    if code == "NO":
        return [ctx.finding("R-SGC-01", "SATISFIED", f"특수화물코드 NO(위험물 표기 없음). {scope}")]
    where = sorted({s.source for s in sig})
    if declared is False:
        return [ctx.finding("R-SGC-01", "VIOLATION",
                            f"{', '.join(where)}에 위험물({why})인데 {ctx.doc_name(ctx.tdoc)} 품명란·비고란에 위험물 표기 없음. 적하목록 특수화물코드 {code}",
                            evidence=ev, action="위험물 신고 여부 확인, B/L 위험물 표기 정정 요청, 특수화물코드 기재")]
    if declared is None:
        return [ctx.finding("R-SGC-01", "UNDETERMINED", f"위험물({why})이나 운송서류 위험물 표기 여부를 읽지 못함. 특수화물코드 {code}")]
    return [ctx.finding("R-SGC-01", "SATISFIED", f"특수화물코드 {code}({why}), 운송서류에도 위험물 표기 있음. {scope}", evidence=ev)]


# ── R-SPEC-01 서식 칸 ──────────────────────────────
@lru_cache(maxsize=1)
def field_specs() -> dict[str, Any]:
    return yaml.safe_load((LEGAL_DIR / "manifest_field_specs.yaml").read_text(encoding="utf-8"))


def spec_values(ctx: RuleContext) -> dict[str, Any]:
    td = ctx.tdoc
    code = derive_special_goods_code(ctx)[0] if ctx.mode == "SEA" else None
    return {
        "house_no": getattr(td, "house_no", None), "consignee_name": ctx.party(td, "consignee"),
        "notify_name": ctx.party(td, "notify"), "shipper_name": ctx.party(td, "shipper"),
        "description": getattr(td, "description_head", None), "packages": getattr(td, "packages", None),
        "gross_kg": getattr(td, "gross_kg", None), "special_goods_code": code, "loaded_on": ctx.loaded_on(),
    }


@implements("R-SPEC-01")
def check_field_spec(ctx: RuleContext) -> list[RuleFinding]:
    form = "FORM2" if ctx.mode == "SEA" else "FORM6"
    vals = spec_values(ctx)
    out: list[RuleFinding] = []
    items = [c for c in field_specs()[form]["columns"] if c.get("field")]
    for it in items:
        v = vals[it["field"]]
        label = f"별지 {form[-1]}호 {it['item_no']}. {it['name']}"
        if v is None or (isinstance(v, str) and not v.strip()):
            if it["condition"] == "M":
                out.append(ctx.finding("R-SPEC-01", "VIOLATION", f"{label}: 필수(M) 칸 값이 없음", action="서류에서 값 확인 후 입력"))
            continue
        if it.get("date"):
            continue
        n = C.spec_length(v, it["type"])
        if n > it["size"]:
            out.append(ctx.finding("R-SPEC-01", "VIOLATION", f"{label}: {n}자로 {it['type']}{it['size']}자를 넘음('{v}'). 적하목록 기재 시 줄여 써야 함(줄여 쓰기는 출력 단계, DK-PTY-002)",
                                   severity="INFO"))
        elif n > it.get("size_table", n):
            out.append(ctx.finding("R-SPEC-01", "VIOLATION", f"{label}: {n}자로 표의 SIZE {it['size_table']}자를 넘음(작성요령 본문은 {it['size']}자리 이내, D-2026-12-10-45)",
                                   severity="INFO"))
    if not out:
        out.append(ctx.finding("R-SPEC-01", "SATISFIED", f"별지 {form[-1]}호 검사 칸 {len(items)}개: 필수 값 있음, 자릿수 이내"))
    return out


# ── R-WT-01 중량 ───────────────────────────────────
@implements("R-WT-01")
def check_weight_tolerance(ctx: RuleContext) -> list[RuleFinding]:
    td, pl = ctx.tdoc, ctx.pl
    a = getattr(td, "gross_kg", None) if td else None
    b = getattr(pl, "gross_kg", None) if pl else None
    ev = ctx.ev((td, "gross_weight_kg"), (pl, "gross_weight_kg"))
    if a is None or b is None:
        return [ctx.finding("R-WT-01", "UNDETERMINED", "운송서류 또는 P/L 총중량을 읽지 못해 판단 불가", evidence=ev)]
    r = C.weight_diff_ratio(a, b)
    if r is None:
        return [ctx.finding("R-WT-01", "UNDETERMINED", "P/L 총중량이 0이라 차이율 계산 불가", evidence=ev)]
    text = f"{ctx.doc_name(td)} {a}kg / P/L {b}kg, 차이 {C.pct(r)}"
    if r > Decimal("0.10"):
        return [ctx.finding("R-WT-01", "VIOLATION", f"총중량 과부족 10% 초과({text}). 정정생략 범위 밖", evidence=ev,
                            action="실제 중량 확인 후 맞는 값으로 적하목록 작성(제출 후라면 정정신청)")]
    return [ctx.finding("R-WT-01", "SATISFIED", f"총중량 차이 10% 이내({text})", evidence=ev)]
