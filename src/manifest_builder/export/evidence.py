"""AI 판독 값의 근거 이미지(3-1-6). 판독 위치(bbox)로 원본 페이지를 잘라 run 폴더에 저장한다.
사람이 값과 원본 이미지를 나란히 보고 확인하도록 리포트·엑셀 '판독 근거'에 넣는다."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..extract.pages import EVIDENCE_DPI, crop_bbox, render_page
from ..model.graph import OntologyGraph

DOC_KO = {"HBL": "House B/L", "HAWB": "House AWB", "CI": "상업송장", "PL": "포장명세서"}


def evidence_rows(g: OntologyGraph, case_dir: Path) -> list[dict[str, Any]]:
    docs = {d.key: d for t in ("HouseBL", "HouseAWB", "CommercialInvoice", "PackingList") for d in g.nodes(t)}
    rows = []
    for ev in g.nodes("Evidence"):
        if ev.extractor_id != "agent_reading" or not ev.bbox:
            continue
        fv = g.sources(ev, "SUPPORTED_BY")[0]
        owner = g.sources(fv, "HAS_FIELD")[0]
        doc = docs.get(ev.doc_id)
        if doc is None:
            continue
        dt = getattr(doc.doc_type, "value", doc.doc_type)
        line = owner.line_no if owner.__ontology_type__ == "LineItem" else None
        label = f"{fv.field}" + (f" (품목 {line})" if line else "")
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{dt}_{'L' + str(line) + '_' if line else ''}{fv.field}") + ".png"
        rows.append({"doc_type": dt, "doc": DOC_KO.get(dt, dt),
                     "file": doc.file_name, "field": label, "value": fv.value, "status": fv.status,
                     "quote": ev.text_span, "bbox": ev.bbox, "image": f"evidence/{name}",
                     "reader": ev.extractor_version, "pdf": case_dir / doc.file_name})
    rows.sort(key=lambda r: (["HBL", "HAWB", "CI", "PL"].index(r["doc_type"]), r["image"]))
    return rows


def write_evidence_images(rows: list[dict[str, Any]], run_dir: Path) -> None:
    pages: dict[Path, Any] = {}
    for r in rows:
        if r["pdf"] not in pages:
            pages[r["pdf"]] = render_page(r["pdf"], EVIDENCE_DPI)
        out = run_dir / r["image"]
        out.parent.mkdir(parents=True, exist_ok=True)
        crop_bbox(pages[r["pdf"]], r["bbox"]).save(out, format="PNG")
