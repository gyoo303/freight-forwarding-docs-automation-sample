"""스킬 참고 문서 생성(사람·에이전트용 요약). 원본 YAML에서 만들므로 손으로 고치지 않는다.

- references/rule_catalog.md    ← src/manifest_builder/rules/catalog.yaml
- references/field_spec_form2.md ← reference_data/legal/manifest_field_specs.yaml FORM2(해상)
- references/field_spec_form6.md ← 같은 파일 FORM6(항공)

사용: uv run python -m manifest_builder.skill_refs          # 다시 만들기
      uv run python -m manifest_builder.skill_refs --check  # 원본과 어긋났는지 확인(테스트도 같은 검사)
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "src" / "manifest_builder" / "rules" / "catalog.yaml"
SPECS = ROOT / "reference_data" / "legal" / "manifest_field_specs.yaml"
LEGAL = ROOT / "reference_data" / "legal" / "KCS-2026-53.yaml"
REF_DIR = ROOT / ".agents" / "skills" / "manifest-builder" / "references"
HEADER = "<!-- 자동 생성 파일: 손으로 고치지 말 것. 원본 {src} → `uv run python -m manifest_builder.skill_refs` -->\n\n"

SOURCE_SHORT = {
    "KCS-2026-53": "고시",
    "KCS-2026-53-ANNEX1": "고시 별표1",
    "KCS-2026-53-FORM1": "별지 제1호 기재요령",
    "KCS-2026-53-FORM2": "별지 제2호 기재요령",
    "KCS-2026-53-FORM6": "별지 제6호 기재요령",
    "ISO-6346": "ISO 6346",
    "IATA-RES600A": "IATA Res. 600a",
}
CITE_STATUS = {"CONFIRMED": "조항 확인", "TO_VERIFY": "위치 확인 필요", "STANDARD_ONLY": "국제 표준만(법정 의무 아님)"}
CONDITION = {"M": "필수", "C": "조건부", "O": "선택"}
SOURCE = {"DOC": "서류", "DERIVED": "서류에서 계산", "COMPANY": "회사 설정", "SHIPMENT": "shipment.yaml·선사", "AUTO": "자동 부여",
          "NONE": "비워 둠"}


@lru_cache(maxsize=1)
def _articles() -> dict[str, str]:
    """법령 스냅샷의 조항 이름(source_id → '제13조제1항제4호'). 조항 표기는 스냅샷이 원본."""
    data = yaml.safe_load(LEGAL.read_text(encoding="utf-8"))
    recs = data.get("records", data) if isinstance(data, dict) else data
    return {r["source_id"]: r["article"] for r in recs if isinstance(r, dict) and r.get("article")}


def cite_text(cite: str) -> str:
    """'KCS-2026-53:art13(1)4' → '고시 제13조제1항제4호'(스냅샷 article). 스냅샷에 없으면 위치 표기 그대로."""
    src, _, loc = cite.partition(":")
    name = SOURCE_SHORT.get(src, src)
    if cite in _articles():
        art = _articles()[cite]
        return art if art.startswith(name) else f"{name} {art}"
    if m := re.fullmatch(r"general(\d+)", loc):
        return f"{name} 일반사항 {m.group(1)}"
    if loc == "all":
        return f"{name} 전체 항목"
    if loc == "header":
        return f"{name} 머리(고시번호·시행일)"
    return f"{name} {loc}"


def _esc(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def rule_catalog_md() -> str:
    c = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    L = [HEADER.format(src="`src/manifest_builder/rules/catalog.yaml`"), "# 법정 규칙 대응표\n",
         ("판단 규칙과 근거 조항. 규칙 하나 = 판단 함수 하나(`rules/*.py`의 `@implements`). 심각도: ERROR 제출 전 반드시 해결, "
         "WARN 확인 권장, INFO 참고.\n"), "## 근거 문서\n", "| ID | 종류 | 제목 |", "|---|---|---|"]
    for sid, s in c["sources"].items():
        L.append(f"| `{sid}` | {s['kind']} | {_esc(s['title'])}{' (' + s['number'] + ', 시행 ' + str(s['effective_from']) + ')' if s.get('number') else ''} |")
    L += ["", f"## 규칙 {len(c['rules'])}개\n", "| 규칙 | 내용 | 운송 | 심각도 | 근거 | 근거 상태 | 상태 | 담당 |", "|---|---|---|---|---|---|---|---|"]
    for r in sorted(c["rules"], key=lambda r: r["rule_id"]):
        L.append(f"| `{r['rule_id']}` | {_esc(r['title'])} | {'·'.join(r['modes'])} | {r['severity']} | "
                 f"{'<br>'.join(_esc(cite_text(x)) for x in r['cites'])} | {CITE_STATUS.get(r['cite_status'], r['cite_status'])} | "
                 f"{r['status']} | {r['owner']} |")
    notes = [(r["rule_id"], n) for r in sorted(c["rules"], key=lambda r: r["rule_id"]) for n in (r.get("notes") or [])]
    if notes:
        L += ["", "## 판단 정책 메모\n"] + [f"- `{rid}`: {_esc(n)}" for rid, n in notes]
    L += ["", "## 법정 규칙이 아닌 장치로 답하는 질문\n"] + [f"- {k}: {_esc(v)}" for k, v in c.get("cq_other_mechanisms", {}).items()]
    return "\n".join(L) + "\n"


def field_spec_md(form: str) -> str:
    s = yaml.safe_load(SPECS.read_text(encoding="utf-8"))[form]
    L = [HEADER.format(src=f"`reference_data/legal/manifest_field_specs.yaml` {form}"), f"# {s['title']} 칸 요약\n",
         (f"근거: {cite_text(s['cite'])}. TYPE은 A 영문, N 숫자, AN 영숫자, `..`은 가변 길이(최대 SIZE). "
         "값이 오는 곳이 '서류'인 칸만 서류에서 읽고, 나머지는 계산·설정·사람 입력이다.\n"),
         "| 번호 | 칸 | 키 | TYPE | SIZE | 필수 | 값이 오는 곳 | 비고 |", "|---|---|---|---|---|---|---|---|"]
    for col in s["columns"]:
        note = []
        if col.get("decimals"):
            note.append(f"소수 {col['decimals']}자리")
        if col.get("size_table"):
            note.append(f"표 SIZE {col['size_table']}, 본문 {col['size']}")
        if col.get("date"):
            note.append("날짜 YYMMDD")
        if col.get("shorten"):
            note.append("넘치면 줄여 쓰기(DK-PTY-002)")
        if col.get("multi"):
            note.append("컨테이너마다")
        if col.get("field"):
            note.append(f"서류 값 미리 검사(`{col['field']}`)")
        L.append(f"| {col['item_no']} | {_esc(col['name'])} | `{col['key']}` | {col['type']} | {col['size']} | "
                 f"{CONDITION.get(col['condition'], col['condition'])} | {SOURCE.get(col['source'], col['source'])} | {'; '.join(note)} |")
    return "\n".join(L) + "\n"


def build() -> dict[Path, str]:
    return {REF_DIR / "rule_catalog.md": rule_catalog_md(),
            REF_DIR / "field_spec_form2.md": field_spec_md("FORM2"),
            REF_DIR / "field_spec_form6.md": field_spec_md("FORM6")}


def stale() -> list[Path]:
    return [p for p, t in build().items() if not p.exists() or p.read_text(encoding="utf-8") != t]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--check" in argv:
        bad = stale()
        for p in bad:
            print(f"원본과 다름: {p.relative_to(ROOT)} (다시 만들기: uv run python -m manifest_builder.skill_refs)")
        return 1 if bad else 0
    for p, t in build().items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(t, encoding="utf-8")
        print(f"작성: {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
