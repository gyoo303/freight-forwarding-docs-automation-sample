"""케이스 폴더 → 서류별 추출 결과(설계 3-1-2 '양식 파서' + 3-1-6 '에이전트 판독').

- 텍스트 PDF + 등록된 양식: 양식 파서(결정론)
- 스캔본 또는 처음 보는 양식: 저장된 에이전트 판독(readings/)을 서류 값으로 바꾼다. 판독이 없으면 needs_reading
- 보충 판독(D-2026-12-10-77): 양식 파서가 필수 값(SUPPLEMENT_FIELDS)을 못 읽으면(UNKNOWN, 후보 없음) 같은 서류를 판독에 넘기고,
  판독 값으로 그 칸만 채운다. 파서가 읽은 값은 그대로 두고, 판독 값과 다르면 불일치로 남긴다
- 모든 값은 근거 검사를 통과해야 EXTRACTED로 남는다. 텍스트 PDF는 텍스트 레이어와, 스캔본은 판독 원문과 대조
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

import yaml

from . import reading as R
from .forms import UnknownForm, parse_document
from .layout import EXTRACTOR_ID, EXTRACTOR_VERSION, PdfDoc, load_pdf
from .values import Extracted, ExtractedDoc, verify_grounding

DOC_TYPES = ("HBL", "HAWB", "CI", "PL")
ROOT = Path(__file__).resolve().parents[3]
COMPANY_YAML = ROOT / "config" / "company.yaml"

# 보충 판독 대상: 적하목록 필수(M) 칸이나 판단 규칙에 쓰이는 서류 값(D-2026-12-10-77).
# 주소·전화(조건부 칸), 계산 값(load_type·transshipment), 품목·컨테이너 표는 대상이 아니다
SUPPLEMENT_FIELDS: dict[str, tuple[str, ...]] = {
    "HBL": ("house_no", "master_no", "shipper", "consignee", "notify", "vessel_or_flight", "port_of_loading",
            "port_of_discharge", "on_board_date", "packages", "package_unit", "gross_weight_kg", "measurement_cbm",
            "description", "description_head"),
    "HAWB": ("house_no", "master_no", "shipper", "consignee", "vessel_or_flight", "port_of_loading", "port_of_discharge",
             "on_board_date", "packages", "gross_weight_kg", "description", "description_head"),
    "CI": ("invoice_no", "shipper", "consignee"),
    "PL": ("consignee", "packages", "package_unit", "gross_weight_kg", "marks"),
}
DEPENDENT = {"description": ("dg_declared",)}      # 판독으로 채운 값에서 계산되는 값도 함께 가져온다


def supplement_enabled(path: Path = COMPANY_YAML) -> bool:
    """config/company.yaml supplement_reading(기본 true). false면 텍스트 PDF는 판독에 넘기지 않는다(이미지 반출 정책, D-2026-12-10-60)."""
    env = os.environ.get("MANIFEST_SUPPLEMENT_READING")
    if env is not None:
        return env.strip().lower() not in ("0", "false", "no", "off")
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    return bool((cfg or {}).get("supplement_reading", True))


def missing_fields(doc: ExtractedDoc) -> list[str]:
    """보충 판독이 필요한 칸: 대상 칸인데 파서가 못 읽음(UNKNOWN)이고 사람이 고를 후보도 없음."""
    return [k for k in SUPPLEMENT_FIELDS.get(doc.doc_type, ())
            if (x := doc.fields.get(k)) is not None and x.status == "UNKNOWN" and not x.candidates]


@dataclass(frozen=True)
class ReadingTask:
    """에이전트가 판독해야 할 서류."""
    file: str
    sha256: str
    doc_type: str
    reason: str          # 스캔본 | 처음 보는 양식 | 보충 판독(...)


@dataclass
class CaseExtraction:
    case_id: str
    docs: dict[str, ExtractedDoc] = field(default_factory=dict)
    needs_reading: list[ReadingTask] = field(default_factory=list)
    read_docs: list[str] = field(default_factory=list)        # 파일명(에이전트 판독으로 읽은 서류)
    supplemented: dict[str, list[str]] = field(default_factory=dict)   # 서류 종류 → 보충 판독으로 채운 칸
    errors: list[str] = field(default_factory=list)
    extractor: str = f"{EXTRACTOR_ID}/{EXTRACTOR_VERSION}"

    @property
    def transport(self) -> ExtractedDoc | None:
        return self.docs.get("HBL") or self.docs.get("HAWB")


def _source_text(pdf: PdfDoc) -> str:
    # 근거 대조 원문 = 페이지 텍스트 + 표 칸 텍스트(여러 줄 칸이 페이지 텍스트에서는 다른 열과 섞이기 때문)
    return "\n".join([pdf.text()] + [c.text for p in pdf.pages for c in p.cells()])


def _ground(x: Extracted, src: str) -> Extracted:
    if x.status != "EXTRACTED":
        return x
    reason = verify_grounding(x.quote, x.value, src)
    return x if reason is None else replace(x, value=None, status="UNKNOWN", note=f"근거 검사 실패: {reason}")


def ground_all(doc: ExtractedDoc, src: str) -> ExtractedDoc:
    doc.fields = {k: _ground(v, src) for k, v in doc.fields.items()}
    doc.items = [{k: _ground(v, src) for k, v in it.items()} for it in doc.items]
    doc.containers = [{k: _ground(v, src) for k, v in c.items()} for c in doc.containers]
    return doc


def _supplement(doc: ExtractedDoc, rd: ExtractedDoc, missing: list[str], src: str, rsrc: str) -> list[str]:
    """파서 결과(doc)의 빈 칸만 판독 결과(rd)로 채운다. 판독 값은 텍스트 레이어와 먼저 대조하고,
    텍스트 레이어에 없으면(도장 이미지 등) 판독 원문과 대조한 뒤 그 사실을 note에 남긴다.
    채운 칸은 doc.supplement[칸] = 판독자, 파서 값과 판독 값이 다른 칸은 doc.disagreements에 기록."""
    filled = []
    for k in missing + [d for m in missing for d in DEPENDENT.get(m, ())]:
        x = rd.fields.get(k)
        if x is None or x.status not in ("EXTRACTED", "DERIVED") or k in filled:
            continue
        g = _ground(x, src)
        if g.status == "UNKNOWN" and g.note.startswith("근거 검사 실패: QUOTE_NOT_FOUND"):
            g = _ground(x, rsrc)
            if g.status != "UNKNOWN":
                g = replace(g, note=(g.note + "; " if g.note else "") + "텍스트 레이어에 없는 값(이미지 영역에서 판독)")
        if g.status == "UNKNOWN":
            continue
        why = doc.fields[k].note if k in doc.fields else ""
        doc.fields[k] = replace(g, note=f"[보충 판독] 양식 파서가 못 읽음({why or '값 없음'})" + (f"; {g.note}" if g.note else ""))
        doc.supplement[k] = rd.reader
        filled.append(k)
    for k in SUPPLEMENT_FIELDS.get(doc.doc_type, ()):    # 파서가 읽은 칸은 그대로. 판독과 다르면 기록(파서 점검 대상)
        a, b = doc.fields.get(k), rd.fields.get(k)
        if k in filled or a is None or b is None or a.value is None or b.value is None:
            continue
        if str(a.value).strip().upper() != str(b.value).strip().upper():
            doc.disagreements[k] = (str(a.value), str(b.value), rd.reader)
    return filled


def extract_case(case_dir: Path, readings_dir: Path | None = None) -> CaseExtraction:
    cid = case_dir.name[:3]
    out = CaseExtraction(cid)
    supplement = supplement_enabled()
    for pdf_path in sorted(case_dir.glob("*.pdf")):
        dtype = pdf_path.name.split("_")[1] if pdf_path.name.count("_") >= 2 else ""
        if dtype not in DOC_TYPES:
            out.errors.append(f"{pdf_path.name}: 파일명에서 서류 종류를 알 수 없음")
            continue
        pdf = load_pdf(pdf_path)
        reason = None
        if pdf.has_text_layer:
            try:
                doc = parse_document(pdf)
            except UnknownForm:
                reason = "처음 보는 양식"
            else:
                if doc.doc_type != dtype:
                    out.errors.append(f"{pdf_path.name}: 파일명({dtype})과 양식({doc.form_id})이 다름")
                    continue
                src = _source_text(pdf)
                doc = ground_all(doc, src)
                missing = missing_fields(doc) if supplement else []
                if missing:
                    rec = R.load_reading(pdf.sha256, readings_dir)
                    if rec is None or rec.get("doc_type") != dtype:
                        out.needs_reading.append(ReadingTask(pdf_path.name, pdf.sha256, dtype,
                                                             f"보충 판독(양식 파서가 못 읽은 값: {', '.join(missing)})"))
                        continue
                    pg = pdf.pages[0]
                    rd = R.to_doc(rec, pdf_path, Decimal(pg.width), Decimal(pg.height), True)
                    if _supplement(doc, rd, missing, src, R.reading_text(rec)):
                        out.supplemented[dtype] = sorted(doc.supplement)
                out.docs[dtype] = doc
                continue
        else:
            reason = "스캔본"
        rec = R.load_reading(pdf.sha256, readings_dir)
        if rec is None or rec.get("doc_type") != dtype:
            out.needs_reading.append(ReadingTask(pdf_path.name, pdf.sha256, dtype, reason))
            continue
        pg = pdf.pages[0]
        doc = R.to_doc(rec, pdf_path, Decimal(pg.width), Decimal(pg.height), pdf.has_text_layer)
        src = _source_text(pdf) if pdf.has_text_layer else R.reading_text(rec)   # 텍스트 PDF는 텍스트 레이어와 대조(지어낸 값 차단)
        out.docs[dtype] = ground_all(doc, src)
        out.read_docs.append(pdf_path.name)
    return out
