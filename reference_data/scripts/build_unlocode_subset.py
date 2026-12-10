"""UN/LOCODE 원본(reference_data/raw/unlocode/<version>/)에서 사용 항만·공항만 뽑아
reference_data/codes/un_locode_subset.csv 를 만든다. 같은 입력이면 항상 같은 출력.

사용: python3 reference_data/scripts/build_unlocode_subset.py [version]   (기본 2025-1)
"""
import csv, glob, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VERSION = sys.argv[1] if len(sys.argv) > 1 else "2025-1"
RAW = os.path.join(ROOT, "reference_data", "raw", "unlocode", VERSION)
OUT = os.path.join(ROOT, "reference_data", "codes", "un_locode_subset.csv")

# 코드 → (용도, 메모). 용도: SAMPLE(샘플 서류에 등장), PORT_ALT(공식 항만 코드), KR_PORT(국내 주요 항만)
WANTED = {
    "CNSHA": ("SAMPLE", "샘플 C01 적재항. 2025-1 기준 공식 의미는 상하이 훙차오 공항(기능 4만). 업계 B/L은 상하이항으로 관행 사용 → CNSGH/CNSHG 참고. 해상 건 처리 방식은 설계 5장 미정"),
    "CNNGB": ("SAMPLE", "샘플 C04 적재항. 2025-1 기준 공식 의미는 닝보 리서 공항(기능 4만). 업계 B/L은 닝보항으로 관행 사용 → CNNBO/CNNBG 참고. 해상 건 처리 방식은 설계 5장 미정"),
    "DEHAM": ("SAMPLE", "샘플 C02 적재항"),
    "VNCLI": ("SAMPLE", "샘플 C05 적재항(호치민 캇라이 터미널)"),
    "KRPUS": ("SAMPLE", "샘플 C01·C02·C04·C05 양하항"),
    "KRINC": ("SAMPLE", "인천항. 샘플 정답지의 양하항 표기"),
    "DEFRA": ("SAMPLE", "샘플 C03 출발지 도시(항공 서류는 IATA FRA 사용)"),
    "KRICN": ("SAMPLE", "샘플 C03 도착 공항(인천국제공항, 항공 서류는 IATA ICN 사용)"),
    "SGSIN": ("SAMPLE", "샘플 C02 환적항(싱가포르)"),
    "CNSGH": ("PORT_ALT", "상하이(도시, 항만 기능 포함)"),
    "CNSHG": ("PORT_ALT", "상하이항(Shanghai Pt)"),
    "CNNBO": ("PORT_ALT", "닝보(도시, 항만 기능 포함)"),
    "CNNBG": ("PORT_ALT", "닝보항(Ningbo Pt)"),
    "VNSGN": ("PORT_ALT", "호치민시(도시)"),
    "KRKAN": ("KR_PORT", "광양"),
    "KRPTK": ("KR_PORT", "평택"),
    "KRUSN": ("KR_PORT", "울산"),
    "KRKPO": ("KR_PORT", "포항"),
}

rows = {}
for f in sorted(glob.glob(os.path.join(RAW, "UNLOCODE CodeListPart*.csv"))):
    with open(f, encoding="utf-8", newline="") as fh:
        for r in csv.reader(fh):
            if len(r) >= 11 and r[2]:
                rows[r[1] + r[2]] = r

missing = [c for c in WANTED if c not in rows]
if missing:
    sys.exit(f"원본에 없는 코드: {missing}")

cols = ["locode", "country", "location", "name", "name_ascii", "subdivision", "function",
        "is_seaport", "is_airport", "status", "date", "iata", "coordinates", "usage", "note", "source_version"]
with open(OUT, "w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(cols)
    for code in sorted(WANTED):
        r = rows[code]
        fn = r[6]
        w.writerow([code, r[1], r[2], r[3], r[4], r[5], fn,
                    "Y" if fn[:1] == "1" else "N", "Y" if fn[3:4] == "4" else "N",
                    r[7], r[8], r[9], r[10], WANTED[code][0], WANTED[code][1], VERSION])
print(f"{len(WANTED)} rows -> {os.path.relpath(OUT, ROOT)}")
