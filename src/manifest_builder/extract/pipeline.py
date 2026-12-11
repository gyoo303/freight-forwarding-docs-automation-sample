"""케이스 폴더 → 서류별 추출 결과(설계 3-1-2 '양식 파서' + 3-1-6 '에이전트 판독').

- 텍스트 PDF + 등록된 양식: 양식 파서(결정론)
- 스캔본 또는 처음 보는 양식: 저장된 에이전트 판독(readings/)을 서류 값으로 바꾼다. 판독이 없으면 needs_reading
- 모든 값은 근거 검사를 통과해야 EXTRACTED로 남는다. 텍스트 PDF는 텍스트 레이어와, 스캔본은 판독 원문과 대조
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

from . import reading as R
from .forms import UnknownForm, parse_document
from .layout import EXTRACTOR_ID, EXTRACTOR_VERSION, PdfDoc, load_pdf
from .values import Extracted, ExtractedDoc, verify_grounding

DOC_TYPES = ("HBL", "HAWB", "CI", "PL")


@dataclass(frozen=True)
class ReadingTask:
    """에이전트가 판독해야 할 서류."""
    file: str
    sha256: str
    doc_type: str
    reason: str          # 스캔본 | 처음 보는 양식


@dataclass
class CaseExtraction:
    case_id: str
    docs: dict[str, ExtractedDoc] = field(default_factory=dict)
    needs_reading: list[ReadingTask] = field(default_factory=list)
    read_docs: list[str] = field(default_factory=list)        # 파일명(에이전트 판독으로 읽은 서류)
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


def extract_case(case_dir: Path, readings_dir: Path | None = None) -> CaseExtraction:
    cid = case_dir.name[:3]
    out = CaseExtraction(cid)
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
                out.docs[dtype] = ground_all(doc, _source_text(pdf))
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
