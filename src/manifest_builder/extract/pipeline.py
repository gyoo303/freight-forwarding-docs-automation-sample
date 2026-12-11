"""케이스 폴더 → 서류별 추출 결과(설계 3-1-2의 '양식 파서' 단계).

- 텍스트 레이어가 없는 스캔본은 글자 인식(OCR) 후 같은 양식 파서로 읽는다(8단계, extract/ocr.py)
  OCR 값에는 안전장치(숫자 형식·신뢰도·서류 간 대조, extract/ocr_checks.py)를 더 건다
  OCR 엔진을 쓸 수 없고 캐시도 없으면 needs_ocr로 남긴다
- 양식 파서 값도 근거 검사를 통과해야 EXTRACTED로 남는다. 실패하면 UNKNOWN + 사유
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from . import ocr as ocr_engine
from .forms import UnknownForm, parse_document
from .layout import EXTRACTOR_ID, EXTRACTOR_VERSION, PdfDoc, load_pdf, load_scanned
from .ocr_checks import apply_doc_checks, cross_check
from .values import Extracted, ExtractedDoc, verify_grounding

DOC_TYPES = ("HBL", "HAWB", "CI", "PL")


@dataclass
class CaseExtraction:
    case_id: str
    docs: dict[str, ExtractedDoc] = field(default_factory=dict)
    needs_ocr: list[str] = field(default_factory=list)       # 파일명(OCR을 못 한 스캔본)
    ocr_docs: list[str] = field(default_factory=list)        # 파일명(OCR로 읽은 스캔본)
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


def extract_case(case_dir: Path) -> CaseExtraction:
    cid = case_dir.name[:3]
    out = CaseExtraction(cid)
    for pdf_path in sorted(case_dir.glob("*.pdf")):
        dtype = pdf_path.name.split("_")[1] if pdf_path.name.count("_") >= 2 else ""
        if dtype not in DOC_TYPES:
            out.errors.append(f"{pdf_path.name}: 파일명에서 서류 종류를 알 수 없음")
            continue
        pdf = load_pdf(pdf_path)
        if not pdf.has_text_layer:
            try:
                pdf = load_scanned(pdf_path, pdf.sha256, ocr_engine.recognize(pdf_path, pdf.sha256))
            except ocr_engine.OcrUnavailable as exc:
                out.needs_ocr.append(pdf_path.name)
                out.errors.append(f"{pdf_path.name}: {exc}")
                continue
            out.ocr_docs.append(pdf_path.name)
        try:
            doc = parse_document(pdf)
        except UnknownForm as exc:
            out.errors.append(str(exc))
            continue
        if doc.doc_type != dtype:
            out.errors.append(f"{pdf_path.name}: 파일명({dtype})과 양식({doc.form_id})이 다름")
            continue
        doc = ground_all(doc, _source_text(pdf))
        if pdf.ocr is not None:
            doc.ocr = f"{pdf.ocr['engine']} {pdf.ocr['engine_version']} {pdf.ocr['model']}"
            doc = apply_doc_checks(doc, pdf.ocr)
        out.docs[dtype] = doc
    cross_check(out.docs)
    return out
