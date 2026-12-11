"""텍스트 PDF 케이스 → 스캔본처럼 만든 이미지 PDF 케이스(판독 경로 시험용, 3-1-6).

사무실 복합기 스캔을 흉내낸다: 200dpi, 약간 기울어짐, 흐림, 잡음, 회색 바탕, JPEG 압축. 같은 입력이면 같은 결과(시드 고정).
사용: uv run python tools/make_scans.py samples/C01_* ... --out tests/fixtures/scanned
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import zlib
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter

DPI = 200
FIXED = time.gmtime(1797033600)         # PDF 날짜 고정(같은 입력 → 같은 파일)


def scan_page(pdf: Path) -> Image.Image:
    seed = zlib.crc32(pdf.name.encode())
    rng = np.random.default_rng(seed)
    doc = pdfium.PdfDocument(str(pdf))
    img = doc[0].render(scale=DPI / 72).to_pil().convert("L")
    doc.close()
    angle = float(rng.uniform(0.3, 0.8)) * (1 if seed % 2 else -1)
    img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(0.7))
    a = np.asarray(img, dtype=np.float32)
    a = a * 0.86 + 22                                   # 회색 바탕·흐린 잉크
    a += rng.normal(0, 9, a.shape)                      # 잡음
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L")
    buf = BytesIO()
    out.save(buf, format="JPEG", quality=60)
    return Image.open(BytesIO(buf.getvalue()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    for c in map(Path, a.cases):
        od = Path(a.out) / f"{c.name}_SCAN"
        od.mkdir(parents=True, exist_ok=True)
        for f in ("_answer_key.json", "shipment.yaml"):
            if (c / f).exists():
                shutil.copy(c / f, od / f)
        for pdf in sorted(c.glob("*.pdf")):
            dst = od / f"{pdf.stem}_SCAN.pdf"
            scan_page(pdf).save(dst, format="PDF", resolution=DPI, creationDate=FIXED, modDate=FIXED)
            print(dst, hashlib.sha256(dst.read_bytes()).hexdigest()[:16])


if __name__ == "__main__":
    main()
