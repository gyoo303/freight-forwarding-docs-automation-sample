"""적하목록 입력용 엑셀(설계 3-4). 시트 3개: 별지 칸(+합계) / 칸별 근거 / 확인 필요.

- 값은 모두 문자열 셀(앞자리 0, 소수 셋째 자리 보존)
- 승인 전은 "검토용 초안(제출 불가)" 표시, 승인 후 내보내기만 "제출용"
- 파일 바이트는 저장 시각 때문에 매번 다르므로 동일성은 ManifestEntry.content_hash로 본다
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..rules.engine import ValidationResult
from ..rules.impl import field_specs
from .entry import ManifestEntry, summary_row

MAPPING_DIR = Path(__file__).parent / "mappings"
FILL = {
    "INPUT": PatternFill("solid", fgColor="FFF2CC"),     # 노랑: 입력 필요
    "CHECK": PatternFill("solid", fgColor="F8CBAD"),     # 주황: 확인 필요
    "CONFIRMED": PatternFill("solid", fgColor="DDEBF7"),
    "ACCEPTED": PatternFill("solid", fgColor="DDEBF7"),
    "EMPTY": PatternFill("solid", fgColor="F2F2F2"),
}
STATUS_KO = {"OK": "정상", "EMPTY": "빈칸(조건부)", "INPUT": "입력 필요", "CHECK": "확인 필요", "CONFIRMED": "사람 확인", "ACCEPTED": "위험 감수"}


class MappingError(ValueError):
    pass


@lru_cache(maxsize=8)
def load_mapping(name: str = "default") -> dict[str, Any]:
    m = yaml.safe_load((MAPPING_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    for form, spec in field_specs().items():
        keys = {c["key"] for c in spec["columns"]}
        cols = m[form]["columns"]
        unknown = [k for k in cols if k not in keys]
        missing = [c["key"] for c in spec["columns"] if c["condition"] == "M" and c["key"] not in cols]
        dup = sorted({k for k in cols if cols.count(k) > 1})
        if unknown or missing or dup:
            raise MappingError(f"mappings/{name}.yaml {form}: 없는 칸 {unknown}, 빠진 필수 칸 {missing}, 중복 {dup}")
    return m


def write_xlsx(e: ManifestEntry, res: ValidationResult, path: Path, *, final: bool, mapping: str = "default",
               stamp: str = "", evidence: list[dict[str, Any]] | None = None, image_root: Path | None = None) -> Path:
    m = load_mapping(mapping)[e.form]
    cells = {c.key: c for c in e.cells}
    wb = Workbook()
    wb.properties.creator = "manifest-builder"
    wb.properties.created = wb.properties.modified = datetime.combine(res.as_of, datetime.min.time())
    bold = Font(bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")

    ws = wb.active
    ws.title = "별지2호" if e.form == "FORM2" else "별지6호"
    banner = f"제출용 {stamp}".strip() if final else "검토용 초안(승인 전, 제출 불가)"
    ws["A1"] = f"{e.form_title} / {e.case_id} / {banner}"
    ws["A1"].font = Font(bold=True, size=12, color="000000" if final else "C00000")
    ws["A2"] = "색: 노랑 입력 필요, 주황 확인 필요, 파랑 사람 확인·위험 감수, 회색 빈칸(조건부). 셀 메모에 사유"
    for j, k in enumerate(m["columns"], start=1):
        c = cells[k]
        h = ws.cell(row=3, column=j, value=m["headers"].get(k) or f"{c.item_no}. {c.name}")
        h.font, h.alignment = bold, wrap
        v = ws.cell(row=4, column=j, value=c.value)
        v.number_format = "@"
        if c.status in FILL:
            v.fill = FILL[c.status]
        if c.note or c.refs:
            v.comment = Comment(f"[{STATUS_KO[c.status]}] {c.note}" + (f" / 관련: {', '.join(c.refs)}" if c.refs else ""), "manifest-builder")
        ws.column_dimensions[get_column_letter(j)].width = min(max(12, len(c.value or "") + 2), 45)
    ws.row_dimensions[3].height = 45
    ws.cell(row=6, column=1, value="※ 합계").font = bold
    for i, (label, val) in enumerate(summary_row(e), start=7):
        ws.cell(row=i, column=1, value=label)
        ws.cell(row=i, column=2, value=val).number_format = "@"
    ws.cell(row=i + 1, column=1, value="◎ 제출일시")
    ws.cell(row=i + 1, column=2, value="제출 시 입력")

    ev = wb.create_sheet("근거")
    head = ["항목", "칸", "값", "상태", "출처", "원문 인용", "메모", "관련 판단", "사용 카드"]
    ev.append(head)
    for c in e.cells:
        ev.append([c.item_no, c.name, c.value, STATUS_KO[c.status], c.origin, c.quote, c.note, ", ".join(c.refs), ", ".join(c.cards)])
    ev.append([])
    for k, v in sorted(e.info.items()):
        ev.append(["참고", k, v])
    for j, w in enumerate([6, 22, 30, 12, 30, 40, 60, 20, 12], start=1):
        ev.column_dimensions[get_column_letter(j)].width = w
    for row in ev.iter_rows(min_row=1):
        for x in row:
            x.alignment = wrap
    for x in ev[1]:
        x.font = bold

    ck = wb.create_sheet("확인 필요")
    ck.append(["구분", "대상", "내용", "관련"])
    for c in e.by_status("INPUT", "CHECK"):
        ck.append([STATUS_KO[c.status], f"{c.item_no}. {c.name}", c.note, ", ".join(c.refs)])
    for f in res.findings:
        if f.is_issue:
            ck.append([f"{f.outcome} {f.severity}", f.source, f.message, f.suggested_action])
    for a in res.approvals:
        if a["enforce"]:
            ck.append(["승인 조건", a["dk_id"], a["message"], ""])
    for j, w in enumerate([18, 28, 90, 40], start=1):
        ck.column_dimensions[get_column_letter(j)].width = w
    for row in ck.iter_rows(min_row=1):
        for x in row:
            x.alignment = wrap
    for x in ck[1]:
        x.font = bold
    if evidence:
        _evidence_sheet(wb, evidence, image_root or path.parent, bold, wrap)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def _evidence_sheet(wb: Workbook, rows: list[dict[str, Any]], root: Path, bold: Font, wrap: Alignment) -> None:
    """AI 판독 근거: 값 옆에 원본 이미지(판독 위치 주변)를 붙인다(3-1-6)."""
    from openpyxl.drawing.image import Image as XLImage

    ws = wb.create_sheet("판독 근거")
    ws.append(["서류", "파일", "항목", "판독 값", "상태", "판독자", "원본 이미지"])
    for x in ws[1]:
        x.font = bold
    for i, r in enumerate(rows, start=2):
        val = r["quote"] if r["value"] is None else r["value"]
        ws.append([r["doc"], r["file"], r["field"], str(val), {"UNKNOWN": "확인 불가"}.get(r["status"], "읽음"), r["reader"], r["image"]])
        for x in ws[i]:
            x.alignment = wrap
        p = root / r["image"]
        if p.exists():
            img = XLImage(str(p))
            k = min(1.0, 420 / img.width, 90 / img.height)
            img.width, img.height = int(img.width * k), int(img.height * k)
            ws.add_image(img, f"G{i}")
            ws.row_dimensions[i].height = max(30, img.height * 0.75 + 4)
    for j, w in enumerate([12, 30, 22, 40, 10, 34, 60], start=1):
        ws.column_dimensions[get_column_letter(j)].width = w
