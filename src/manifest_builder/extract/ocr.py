"""스캔본 글자 인식(8단계, 설계 3-1-3).

흐름: PDF 페이지 → 300dpi 회색 이미지 → 기울기 보정 → 표 선으로 칸 찾기 → RapidOCR 글자 인식 → 결과 저장(캐시)

- 엔진은 RapidOCR 하나(PP-OCRv6 small, 버전 고정). 오프라인 동작, 운영체제 무관(D-2026-12-10-51)
- 이미지에서 얻는 것(기울기, 칸 좌표, 줄·단어·점수)은 모두 캐시 JSON 한 파일에 저장한다
  → 캐시가 있으면 이미지 처리·OCR 없이 같은 결과(다른 PC·OS에서도 같음, D-2026-12-10-52)
- 캐시 키 = 파일 해시 + 엔진·버전·모델 + 해상도 + 전처리 버전. 하나라도 바뀌면 다시 읽는다
- 숫자는 float를 쓰지 않는다: 좌표는 정수 픽셀, 점수·각도는 소수 문자열
"""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ENGINE = "rapidocr"
ENGINE_VERSION = "3.10.1"
MODEL = "PP-OCRv6_small"
MODEL_FILES = ("PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx", "ch_ppocr_mobile_v2.0_cls_mobile.onnx")
DPI = 300
PREPROCESS_VERSION = "2"        # 기울기 보정·표 선 검출·저장 형식이 바뀌면 올린다(캐시 무효화). 2 = 단어 점수 저장
CACHE_DIR = Path(os.environ.get("MANIFEST_OCR_CACHE", ROOT / "ocr_cache"))


class OcrUnavailable(RuntimeError):
    """캐시가 없고 OCR 엔진도 쓸 수 없음(설치 안 됨·버전 다름)."""


def cache_key(sha256: str) -> str:
    return f"{sha256[:16]}-{ENGINE}-{ENGINE_VERSION}-{MODEL}-{DPI}dpi-p{PREPROCESS_VERSION}"


def cache_path(sha256: str, cache_dir: Path | None = None) -> Path:
    return (cache_dir or CACHE_DIR) / f"{cache_key(sha256)}.json"


def recognize(pdf_path: Path, sha256: str, cache_dir: Path | None = None) -> dict[str, Any]:
    """스캔 PDF의 인식 결과. 캐시가 있으면 그대로, 없으면 인식 후 저장."""
    p = cache_path(sha256, cache_dir)
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("key") == cache_key(sha256):
            return data
    data = {"key": cache_key(sha256), "file": pdf_path.name, "sha256": sha256, "engine": ENGINE,
            "engine_version": ENGINE_VERSION, "model": MODEL, "dpi": DPI, "preprocess_version": PREPROCESS_VERSION,
            "pages": [_recognize_page(img) for img in _render(pdf_path)]}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return data


# ── 이미지 처리(캐시가 없을 때만) ──────────────────────
_ENGINE_OBJ = None


def _engine():
    global _ENGINE_OBJ
    if _ENGINE_OBJ is not None:
        return _ENGINE_OBJ
    try:
        import importlib.metadata as md

        from rapidocr import RapidOCR
    except ImportError as exc:  # pragma: no cover
        raise OcrUnavailable(f"RapidOCR가 설치되지 않음: {exc}") from exc
    ver = md.version("rapidocr")
    if ver != ENGINE_VERSION:
        raise OcrUnavailable(f"RapidOCR 버전이 다름(설치 {ver}, 고정 {ENGINE_VERSION}). 버전을 맞추거나 ENGINE_VERSION과 캐시를 갱신")
    import rapidocr

    mdir = Path(rapidocr.__file__).parent / "models"
    missing = [f for f in MODEL_FILES if not (mdir / f).exists()]
    if missing:
        raise OcrUnavailable(f"RapidOCR 모델 파일 없음: {missing}")
    _ENGINE_OBJ = RapidOCR(params={"Global.log_level": "error"})
    return _ENGINE_OBJ


def _render(pdf_path: Path):
    import numpy as np
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        for pg in pdf.pages:
            img = pg.to_image(resolution=DPI).original.convert("L")
            yield np.array(img)


def _line_masks(gray, h_len: int, v_len: int):
    import cv2

    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    h = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (h_len, 1)))
    v = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, v_len)))
    return h, v


def _skew_deg(gray) -> Decimal:
    """긴 가로 선들의 기울기 중앙값(도). 선이 없으면 0."""
    import cv2
    import numpy as np

    w = gray.shape[1]
    h, _ = _line_masks(gray, max(w // 50, 20), max(gray.shape[0] // 50, 20))
    n, lab, st, _ = cv2.connectedComponentsWithStats(h, connectivity=8)
    angles = []
    for i in range(1, n):
        if st[i, cv2.CC_STAT_WIDTH] < w // 4:
            continue
        ys, xs = np.nonzero(lab == i)
        slope = np.polyfit(xs.astype(np.float64), ys.astype(np.float64), 1)[0]
        angles.append(float(np.degrees(np.arctan(slope))))
    if not angles:
        return Decimal("0")
    return Decimal(str(round(float(np.median(angles)), 2)))


def _deskew(gray, deg: Decimal):
    import cv2

    if abs(deg) < Decimal("0.05"):
        return gray
    hh, ww = gray.shape
    m = cv2.getRotationMatrix2D((ww / 2, hh / 2), float(deg), 1.0)
    return cv2.warpAffine(gray, m, (ww, hh), flags=cv2.INTER_LINEAR, borderValue=255)


def _cells_and_tables(gray) -> tuple[list[list[int]], list[list[int]]]:
    """표 선으로 둘러싸인 영역 = 칸. 선끼리 이어진 덩어리 = 표. 다른 칸 안에 들어 있는 칸(도장 테두리 등)은 버린다."""
    import cv2
    import numpy as np

    hh, ww = gray.shape
    h, v = _line_masks(gray, max(ww // 25, 20), max(hh // 50, 20))
    grid = cv2.dilate(cv2.bitwise_or(h, v), np.ones((5, 5), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.bitwise_not(grid), connectivity=4)
    boxes = []
    for i in range(1, n):
        x, y, w, hgt = (int(st[i, k]) for k in (cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP, cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT))
        if x <= 0 or y <= 0 or x + w >= ww or y + hgt >= hh:      # 바깥 여백
            continue
        if w < 40 or hgt < 25:
            continue
        boxes.append([x, y, x + w, y + hgt])
    cells = [b for b in boxes if not any(o is not b and o[0] <= b[0] and o[1] <= b[1] and o[2] >= b[2] and o[3] >= b[3] for o in boxes)]
    tn, _, tst, _ = cv2.connectedComponentsWithStats(grid, connectivity=8)
    tables = []
    for i in range(1, tn):
        x0, y0 = int(tst[i, cv2.CC_STAT_LEFT]), int(tst[i, cv2.CC_STAT_TOP])
        x1, y1 = x0 + int(tst[i, cv2.CC_STAT_WIDTH]), y0 + int(tst[i, cv2.CC_STAT_HEIGHT])
        idx = [k for k, c in enumerate(cells) if x0 <= c[0] and y0 <= c[1] and c[2] <= x1 and c[3] <= y1]
        if idx:
            tables.append(idx)
    cells_sorted = sorted(range(len(cells)), key=lambda k: (cells[k][1], cells[k][0]))
    remap = {old: new for new, old in enumerate(cells_sorted)}
    tables = sorted(([remap[k] for k in t] for t in tables), key=lambda t: min(t))
    return [cells[k] for k in cells_sorted], [sorted(t) for t in tables]


def _box(pts) -> list[int]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys)))]


def _recognize_page(gray) -> dict[str, Any]:
    import numpy as np

    deg = _skew_deg(gray)
    img = _deskew(gray, deg)
    cells, tables = _cells_and_tables(img)
    r = _engine()(np.stack([img] * 3, axis=-1), return_word_box=True)
    lines = []
    for txt, score, box, words in zip(r.txts or (), r.scores or (), r.boxes if r.boxes is not None else (), r.word_results or ()):
        lines.append({"text": txt, "score": f"{float(score):.4f}", "box": _box(box),
                      "words": [{"text": w[0], "score": f"{float(w[1]):.4f}", "box": _box(w[2])} for w in words]})
    lines.sort(key=lambda ln: (ln["box"][1], ln["box"][0]))
    return {"width_px": int(img.shape[1]), "height_px": int(img.shape[0]), "skew_deg": str(deg),
            "cells": cells, "tables": tables, "lines": lines}
