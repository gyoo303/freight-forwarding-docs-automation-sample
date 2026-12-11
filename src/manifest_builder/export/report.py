"""검증 리포트(설계 3-4): Markdown + 같은 내용의 HTML(브라우저로 바로 열기). 결정론: 같은 입력이면 같은 글.

내용: 결론, 기한, 사람이 볼 판단 결과(조항 원문 + 서류 근거), 충족 목록, 적용된 사내 카드, 담당자 참고,
적하목록 칸 확인 필요·줄여 쓴 칸, 못 읽은 값, 실행 정보(해시).
"""

from __future__ import annotations

import html
import re
from typing import Any

import markdown

from ..knowledge.compiler import KnowledgeBase
from ..model.graph import OntologyGraph
from ..rules.engine import ValidationResult, _v
from ..rules.legal import load_legal_records
from .entry import ManifestEntry
from .xlsx import STATUS_KO

OUTCOME_KO = {"VIOLATION": "위반", "UNDETERMINED": "판단 불가", "SATISFIED": "충족", "NOT_APPLICABLE": "해당 없음"}
STATE_KO = {"RECEIVED": "접수", "EXTRACTED": "추출 완료", "VALIDATED": "검증 통과", "NEEDS_REVIEW": "사람 확인 필요",
            "APPROVED": "승인", "EXPORTED": "제출용 출력 완료"}
QUOTE_MAX = 500


def _c(x: Any) -> str:
    """표 칸 안전 문자열."""
    s = "" if x is None else str(x)
    return s.replace("|", "\\|").replace("\n", "<br>")


def _md_line(ln: str) -> str:
    """원문 줄이 Markdown 문법으로 읽히지 않게(예: '17. 품명' → 번호 목록)."""
    ln = re.sub(r"^(\s*)(\d+)\.", r"\1\2\\.", ln)
    return re.sub(r"^(\s*)([-*+#>])", r"\1\\\2", ln)


def _law(cite: str) -> str:
    r = load_legal_records().get(cite)
    if r is None:
        return f"`{cite}`"
    text = r.text.strip()
    cut = len(text) > QUOTE_MAX
    body = text[:QUOTE_MAX].rstrip() + (" …(원문 일부, 전체는 법령 스냅샷)" if cut else "")
    return f"`{cite}` {r.title} {r.article}\n\n" + "\n".join(f"> {_md_line(ln)}  " if ln.strip() else ">" for ln in body.splitlines())


def render_markdown(g: OntologyGraph, res: ValidationResult, kb: KnowledgeBase, e: ManifestEntry, *, state: str,
                    trace: dict[str, Any], overrides: dict[str, dict[str, str]] | None = None,
                    approval: dict[str, Any] | None = None, evidence: list[dict[str, Any]] | None = None) -> str:
    overrides = overrides or {}
    issues = [f for f in res.findings if f.is_issue]
    open_issues = [f for f in issues if f.source not in overrides]
    errors = [f for f in open_issues if f.severity == "ERROR" and f.outcome == "VIOLATION"]
    todo = e.by_status("INPUT", "CHECK")
    L: list[str] = []
    L.append(f"# 적하목록 검증 리포트: {e.case_id}")
    L.append("")
    L.append(f"- 서식: {e.form_title}")
    L.append(f"- 기준일: {res.as_of.isoformat()}  ·  상태: {STATE_KO.get(state, state)}  ·  종합 심각도: **{res.overall_severity}**")
    L.append(f"- 운송서류: {e.info.get('transport_doc', '')} House {e.cell('house_no').value or '?'} / Master {e.info.get('master_no', '?')}"
             f"  ·  {e.info.get('port_of_loading', '?')} → {e.info.get('port_of_discharge', '?')}")
    if e.info.get("read_docs"):
        L.append(f"- AI 판독({e.info.get('readers', '')}): {e.info['read_docs']}. 스캔본·처음 보는 양식이라 에이전트가 페이지를 읽었고, "
                 "이 서류에서 읽은 값은 출처에 '(AI 판독)'으로 표시. 숫자 형식이 맞지 않거나 판독 불가로 답한 값은 확인 불가로 두었습니다. "
                 "아래 '판독 근거' 표의 이미지로 원본과 대조하세요")
    if e.info.get("supplemented"):
        L.append(f"- AI 보충 판독({e.info.get('supplement_readers', '')}): {e.info['supplemented']}. 텍스트 PDF 양식 파서가 못 읽은 필수 값만 "
                 "에이전트 판독으로 채웠습니다(출처 '(AI 보충 판독)'). 아래 '판독 근거' 이미지로 원본과 대조하세요. 양식 파서 개선 대상")
    if e.info.get("disagreements"):
        L.append(f"- 파서·판독 불일치(파서 값 사용): {e.info['disagreements']}. 어느 쪽이 맞는지 원본으로 확인하세요(양식 파서 점검 대상)")
    L.append("")
    L.append("## 결론")
    L.append("")
    policy = any(a["enforce"] for a in res.approvals)
    if approval:
        L.append(f"**승인됨**: {approval['by']}({approval['role']}), 적하목록 값 해시 `{approval['entry_hash'][:8]}`. "
                 f"판단 결과 {len(issues)}건 중 {len(issues) - len(open_issues)}건은 사람이 처리(아래 표시)." + (" 제출용 엑셀 출력 완료." if state == "EXPORTED" else ""))
    elif errors or todo or open_issues or policy:
        L.append(f"**제출 전 사람 확인 필요.** 미해결 오류 {len(errors)}건, 처리 안 된 판단 결과 {len(open_issues)}건(전체 {len(issues)}건), "
                 f"적하목록 입력·확인 필요 칸 {len(todo)}개" + (", 승인 조건 있음" if policy else "") + ".")
    else:
        L.append("**자동 판단으로는 문제 없음.** 담당자 승인 후 제출용으로 내보낼 수 있습니다.")
    L.append("")
    if issues:
        L.append("| 결과 | 심각도 | 출처 | 내용 |")
        L.append("|---|---|---|---|")
        for f in issues:
            src = f"{f.source}" + (" (사내 카드)" if f.kind == "KNOWLEDGE" else "")
            ov = overrides.get(f.source)
            mark = f" **[위험 감수: {ov['by']}, {ov['reason_code']}]**" if ov else ""
            L.append(f"| {OUTCOME_KO[f.outcome]} | {f.severity} | {_c(src)} | {_c(f.message)}{mark} |")
        L.append("")
    for a in res.approvals:
        L.append(f"- 승인 조건({a['dk_id']}{'' if a['enforce'] else ', 시험 적용: 경고만'}): {a['message']}")
        for k, v in a["detail"]:
            L.append(f"    - {'필요 역할' if k == 'require_role' else '확인 항목'}: {v}")
    if res.approvals:
        L.append("")

    L.append("## 기한")
    L.append("")
    L.append("| 구분 | 기한 | 기준 | 경고 기준 | 추정 |")
    L.append("|---|---|---|---|---|")
    for d in res.deadlines:
        L.append(f"| {'제출' if d.kind == 'SUBMIT' else '정정'} | {d.due.isoformat() if d.due else '계산 불가'} | {_c(d.basis + ('; ' + d.note if d.note else ''))} "
                 f"| {'예' if d.warning_basis else ''} | {'예' if d.is_estimate else ''} |")
    L.append("")
    L.append("시각을 모르므로 날짜 단위로 계산했습니다(24시간 = 1일, D-2026-12-10-35). 경고는 부칙 경과조치(입항 기준) 기한으로 합니다.")
    L.append("")

    L.append("## 판단 근거(사람이 볼 결과)")
    L.append("")
    if not issues:
        L.append("없음")
        L.append("")
    for i, f in enumerate(issues, start=1):
        L.append(f"### {i}. {f.source} {OUTCOME_KO[f.outcome]} ({f.severity})")
        L.append("")
        L.append(f.message)
        L.append("")
        if f.suggested_action:
            L.append(f"- 할 일: {f.suggested_action}")
        if f.evidence:
            L.append("- 서류 근거:")
            for doc, fld, quote in f.evidence:
                L.append(f"    - `{doc}` {fld}: \"{quote}\"")
        if f.kind == "RULE":
            L.append("- 법령 근거:")
            L.append("")
            for cite in f.cites:
                L.append(_law(cite))
                L.append("")
        else:
            card = kb.cards.get(f.source)
            if card:
                L.append(f"- 사내 카드: {card.obj.title} (작성 {card.obj.author}, 상태 {card.status}, 보강 규칙 {', '.join(f.cites) or '-'})")  # type: ignore[attr-defined]
        L.append("")

    L.append("## 충족·해당 없음")
    L.append("")
    L.append("| 규칙 | 결과 | 내용 |")
    L.append("|---|---|---|")
    for f in res.findings:
        if not f.is_issue:
            L.append(f"| {f.source} | {OUTCOME_KO[f.outcome]}{'(INFO)' if f.outcome == 'VIOLATION' else ''} | {_c(f.message)} |")
    L.append("")

    L.append("## 적용된 사내 지식 카드")
    L.append("")
    used: dict[str, str] = {}
    for f in res.findings:
        if f.kind == "KNOWLEDGE":
            used.setdefault(f.source, f"판단 결과 {f.severity}")
    for a in res.knowledge_applied:
        used.setdefault(a["dk_id"], {"ALIAS_APPLIED": "표기 통일", "ALIAS_CANDIDATE": "후보만 표시(시험)", "PARSER_HINT": "읽기 위치 힌트"}.get(a["effect"], a["effect"]))
    for a in res.approvals:
        used.setdefault(a["dk_id"], "승인 조건")
    for n in res.notes:
        used.setdefault(n["dk_id"], "담당자 참고")
    for c in e.cells:
        for dk in c.cards:
            used.setdefault(dk, "적하목록 줄여 쓰기")
    if used:
        L.append("| ID | 제목 | 작성자 | 상태 | 쓰인 곳 |")
        L.append("|---|---|---|---|---|")
        for dk in sorted(used):
            card = kb.cards[dk]
            L.append(f"| {dk} | {_c(card.obj.title)} | {_c(card.obj.author)} | {card.status} | {used[dk]} |")  # type: ignore[attr-defined]
    else:
        L.append("없음")
    L.append("")
    if res.not_applied_drafts:
        L.append(f"초안(draft)이라 적용하지 않은 카드: {', '.join(res.not_applied_drafts)}")
        L.append("")
    if res.notes:
        L.append("## 담당자 참고")
        L.append("")
        for n in res.notes:
            L.append(f"**{n['dk_id']}** {kb.cards[n['dk_id']].obj.title}")  # type: ignore[attr-defined]
            L.append("")
            L.append(n["message"])
            L.append("")

    L.append("## 적하목록 칸")
    L.append("")
    L.append(f"입력·확인이 필요한 칸 {len(todo)}개. 엑셀에서 노랑(입력 필요)·주황(확인 필요)으로 표시됩니다.")
    L.append("")
    if todo:
        L.append("| 항목 | 칸 | 상태 | 현재 값 | 사유 |")
        L.append("|---|---|---|---|---|")
        for c in todo:
            L.append(f"| {c.item_no} | {_c(c.name)} | {STATUS_KO[c.status]} | {_c(c.value or '')} | {_c(c.note)}{_c(' / 관련 ' + ', '.join(c.refs)) if c.refs else ''} |")
        L.append("")
    changed = [c for c in e.cells if c.status not in ("CONFIRMED", "ACCEPTED") and (c.cards or "→" in c.note)]
    if changed:
        L.append("값을 바꿔 적은 칸(줄여 쓰기·통지처·규격 표기):")
        L.append("")
        for c in changed:
            L.append(f"- {c.item_no}. {c.name}: {c.note}")
        L.append("")
    done = [c for c in e.cells if c.status in ("CONFIRMED", "ACCEPTED")]
    if done:
        L.append("사람이 확인한 칸:")
        L.append("")
        for c in done:
            L.append(f"- {c.item_no}. {c.name} = `{c.value}` ({c.note})")
        L.append("")

    unknown = [fv for fv in g.nodes("FieldValue") if str(_v(fv.status)) == "UNKNOWN"]  # type: ignore[attr-defined]
    L.append("## 서류에서 못 읽은 값")
    L.append("")
    L.append("없음" if not unknown else "\n".join(f"- `{fv.field_value_id}`" for fv in sorted(unknown, key=lambda x: x.key)))  # type: ignore[attr-defined]
    L.append("")

    if evidence:
        L.append("## 판독 근거")
        L.append("")
        L.append("AI 판독 값과 원본 이미지(판독 위치 주변). 값이 이미지와 다르면 confirm으로 고쳐 입력하세요.")
        L.append("")
        L.append("| 서류 | 항목 | 판독 값 | 상태 | 원본 |")
        L.append("|---|---|---|---|---|")
        for r in evidence:
            val = str(r["quote"] if r["value"] is None else r["value"]).replace("|", "/").replace("\n", " ")
            L.append(f"| {r['doc']} | {r['field']} | {val} | {_STATUS_EV.get(r['status'], r['status'])} | ![{r['field']}]({r['image']}) |")
        L.append("")

    L.append("## 실행 정보")
    L.append("")
    L.append(f"- 규칙셋: {res.ruleset['notice']} (시행 {res.ruleset['effective_from']}), 스냅샷 해시 `{res.ruleset['snapshot_hash'][:12]}`")
    L.append(f"- 지식 카드 해시 `{res.knowledge_hash[:12]}`  ·  판단 결과 해시 `{res.result_hash[:12]}`  ·  적하목록 값 해시 `{e.content_hash[:12]}`")
    for name, h in sorted(trace.get("inputs", {}).items()):
        L.append(f"- 입력 `{name}` `{h[:12]}`")
    L.append("")
    return "\n".join(L)


_STATUS_EV = {"EXTRACTED": "읽음", "DERIVED": "변환", "UNKNOWN": "확인 불가"}

CSS = """
body{font-family:-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;line-height:1.55;color:#222}
h1{border-bottom:2px solid #333;padding-bottom:.3rem}h2{margin-top:2rem;border-bottom:1px solid #ccc}
table{border-collapse:collapse;width:100%;margin:.5rem 0;font-size:.92rem}th,td{border:1px solid #ccc;padding:.35rem .5rem;vertical-align:top;word-break:keep-all}
th{background:#f3f3f3}blockquote{margin:.3rem 0 .6rem;padding:.3rem .8rem;border-left:4px solid #999;background:#fafafa;color:#444;font-size:.9rem}
code{background:#f3f3f3;padding:0 .2rem}td img{max-width:420px;border:1px solid #ddd}
"""


def render_html(md_text: str, title: str) -> str:
    body = markdown.markdown(md_text, extensions=["tables"], output_format="html")
    return (f"<!doctype html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n<title>{html.escape(title)}</title>\n"
            f"<style>{CSS}</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n")
