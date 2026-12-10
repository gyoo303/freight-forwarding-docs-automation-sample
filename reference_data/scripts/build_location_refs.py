"""장소 참조 목록 생성(D-2026-12-10-31). 같은 입력이면 항상 같은 출력.

입력
- raw/unlocode/<UNLOCODE>/UNLOCODE CodeListPart*.csv   (git 제외, SOURCE.md에 sha256)
- raw/molit_airports/<MOLIT>/국토교통부_세계공항_정보_<MOLIT>.csv  (CP949, 커밋)
- codes/iata_city_codes.csv (수기 도시 코드 목록. 이 스크립트가 검증만 함)
출력(reference_data/codes/)
- country_names.csv      국가명(정리한 표기) → ISO 2자리. UN/LOCODE 국가 행 + 공항 자료 국가명 + 서류 별칭
- airports.csv           공항(IATA·ICAO·이름·도시·국가코드, 중복 표시)
- airports_excluded.csv  형식 오류로 뺀 행(원본 값을 고치지 않음)
- locations_unlocode.csv UN/LOCODE 중 항만 또는 공항 기능이 있는 항목

사용: python3 reference_data/scripts/build_location_refs.py [UNLOCODE 버전] [공항 기준일]   (기본 2025-1 20251231)
"""
import collections, csv, glob, os, re, sys, unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UNV = sys.argv[1] if len(sys.argv) > 1 else "2025-1"
MOLIT = sys.argv[2] if len(sys.argv) > 2 else "20251231"
CODES = os.path.join(ROOT, "reference_data", "codes")
RAW_UN = os.path.join(ROOT, "reference_data", "raw", "unlocode", UNV)
RAW_AP = os.path.join(ROOT, "reference_data", "raw", "molit_airports", MOLIT, f"국토교통부_세계공항_정보_{MOLIT}.csv")


def norm_name(s: str) -> str:
    """국가명·지명 비교용: 발음부호 제거, 대문자, 영숫자 외는 공백, '(THE)'·', THE' 제거. src/manifest_builder/extract/locations.py 와 같은 규칙."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).upper().replace("&", " AND ").replace("'", "")
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    s = re.sub(r"\bTHE\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# 공항 자료 국가명 중 UN/LOCODE 공식 이름과 글자가 다른 것(사람이 대응을 확인함)
MOLIT_COUNTRY = {
    "Bolivia": "BO", "Bonaire": "BQ", "British Virgin Islands": "VG", "Brunei": "BN", "Cabo Verde": "CV",
    "Cote d'Ivoire": "CI", "Curacao": "CW", "Czech Republic": "CZ", "Democratic Republic of the Congo": "CD",
    "Falkland Islands": "FK", "Iran": "IR", "Kosovo": "XK", "Laos": "LA", "Marshall Islands": "MH",
    "Micronesia": "FM", "Moldova": "MD", "North Korea": "KP", "Northern Mariana Islands": "MP", "Philippines": "PH",
    "Republic of the Congo": "CG", "Reunion": "RE", "Russian Federation": "RU", "Saint Barthelemy": "BL",
    "Saint Helena": "SH", "Saint Martin": "MF", "Sint Maarten": "SX", "South Korea": "KR", "Sudan": "SD",
    "Syria": "SY", "Taiwan": "TW", "Tanzania": "TZ", "Turkiye": "TR", "Turks and Caicos Islands": "TC",
    "United Arab Emirates": "AE", "United States": "US", "United States of America": "US", "Venezuela": "VE", "Virgin Islands (US)": "VI",
    "Wallis and Futuna Islands": "WF",
}
# 무역 서류에 흔한 국가 별칭. KOREA는 수입국이 한국인 서류 관행상 KR로 본다
DOC_ALIASES = {
    "KOREA": "KR", "REPUBLIC OF KOREA": "KR", "KOREA REPUBLIC": "KR", "S KOREA": "KR", "ROK": "KR",
    "VIETNAM": "VN", "VIET NAM": "VN", "USA": "US", "U S A": "US", "UNITED STATES": "US", "AMERICA": "US",
    "UK": "GB", "U K": "GB", "GREAT BRITAIN": "GB", "ENGLAND": "GB", "CHINA": "CN", "P R CHINA": "CN", "PR CHINA": "CN",
    "PRC": "CN", "PEOPLES REPUBLIC OF CHINA": "CN", "GERMANY": "DE", "HOLLAND": "NL", "NETHERLANDS": "NL",
    "RUSSIA": "RU", "TURKEY": "TR", "UAE": "AE", "U A E": "AE", "TAIWAN": "TW", "HONG KONG": "HK", "JAPAN": "JP",
    "SINGAPORE": "SG", "THAILAND": "TH", "INDONESIA": "ID", "MALAYSIA": "MY", "INDIA": "IN",
}


def main() -> None:
    # ── UN/LOCODE ──
    un_rows, un_country = [], {}
    files = sorted(glob.glob(os.path.join(RAW_UN, "UNLOCODE CodeListPart*.csv")))
    if not files:
        sys.exit(f"UN/LOCODE 원본 없음: {RAW_UN}")
    for f in files:
        with open(f, encoding="utf-8", newline="") as fh:
            for r in csv.reader(fh):
                if len(r) < 11:
                    continue
                if not r[2] and r[3].startswith("."):
                    un_country[r[1]] = r[3][1:]
                elif r[2] and r[0] != "X":       # X = 삭제 표시 행
                    un_rows.append(r)
    # ── 국가명 표 ──
    names: dict[str, tuple[str, str]] = {}

    def add(name: str, cc: str, src: str) -> None:
        k = norm_name(name)
        if k in names and names[k][0] != cc:
            sys.exit(f"국가명 충돌: '{name}' → {names[k][0]}({names[k][1]}) / {cc}({src})")
        names.setdefault(k, (cc, src))

    for cc, n in sorted(un_country.items()):
        add(n, cc, "UNLOCODE")
        add(cc, cc, "ISO2")
    with open(RAW_AP, encoding="cp949", newline="") as fh:
        ap_rows = list(csv.reader(fh))[1:]
    for n, cc in sorted(MOLIT_COUNTRY.items()):
        add(n, cc, "MOLIT")
    for n, cc in sorted(DOC_ALIASES.items()):
        add(n, cc, "ALIAS")
    unmapped = sorted({r[5] for r in ap_rows if norm_name(r[5]) not in names})
    if unmapped:
        sys.exit(f"ISO 코드에 대응하지 않은 공항 자료 국가명: {unmapped}")
    with open(os.path.join(CODES, "country_names.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["name", "country", "source"])
        for k in sorted(names):
            w.writerow([k, *names[k]])

    # ── 공항 ──
    na = lambda v: "" if v.strip().lower() == "n/a" else v.strip()
    good, bad = [], []
    for r in ap_rows:
        iata, icao = na(r[2]), na(r[3])
        if (iata and not re.fullmatch(r"[A-Z0-9]{3}", iata)) or (icao and not re.fullmatch(r"[A-Z0-9]{4}", icao)) or not (iata or icao):
            bad.append(r)
            continue
        good.append(dict(iata=iata, icao=icao, name=r[0].strip(), name_ko=r[1].strip(), city=r[7].strip(),
                         city_ko=r[8].strip(), country=names[norm_name(r[5])][0]))
    ci = collections.Counter(a["iata"] for a in good if a["iata"])
    co = collections.Counter(a["icao"] for a in good if a["icao"])
    good.sort(key=lambda a: (a["iata"] or "~", a["icao"], a["name"]))
    cols = ["iata", "icao", "name", "name_ko", "city", "city_ko", "country", "dup_iata", "dup_icao"]
    with open(os.path.join(CODES, "airports.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(cols)
        for a in good:
            w.writerow([a[c] for c in cols[:7]] + ["Y" if a["iata"] and ci[a["iata"]] > 1 else "",
                                                   "Y" if a["icao"] and co[a["icao"]] > 1 else ""])
    with open(os.path.join(CODES, "airports_excluded.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["영문공항명", "공항코드1(IATA)", "공항코드2(ICAO)", "영문국가명", "사유"])
        for r in bad:
            why = ("IATA·ICAO 둘 다 없음(코드로 식별 불가)" if not (na(r[2]) or na(r[3]))
                   else "코드 형식 오류(IATA 3자리·ICAO 4자리가 아님). 원본 값을 고치지 않고 제외")
            w.writerow([r[0], r[2], r[3], r[5], why])

    # ── 도시 코드 검증 ──
    iatas = {a["iata"] for a in good if a["iata"]}
    with open(os.path.join(CODES, "iata_city_codes.csv"), encoding="utf-8") as fh:
        for c in csv.DictReader(fh):
            if c["city_code"] in iatas:
                sys.exit(f"도시 코드 {c['city_code']}가 공항 코드와 겹침(공항으로 해석되므로 목록에서 빼야 함)")
            missing = [x for x in c["airports"].split() if x not in iatas]
            if missing:
                sys.exit(f"도시 코드 {c['city_code']}의 소속 공항이 공항 목록에 없음: {missing}")
            if c["country"] not in un_country:
                sys.exit(f"도시 코드 {c['city_code']}의 국가코드 오류: {c['country']}")

    # ── UN/LOCODE 항만·공항 ──
    out = []
    for r in un_rows:
        fn = r[6]
        port, air = fn[:1] == "1", fn[3:4] == "4"
        if port or air:
            out.append([r[1] + r[2], r[1], r[3], r[4], r[5], "Y" if port else "N", "Y" if air else "N", r[9], r[7]])
    out.sort()
    with open(os.path.join(CODES, "locations_unlocode.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["locode", "country", "name", "name_ascii", "subdivision", "is_seaport", "is_airport", "iata", "status"])
        w.writerows(out)
    print(f"country_names {len(names)} / airports {len(good)} (제외 {len(bad)}, IATA 중복 {sum(v > 1 for v in ci.values())}, "
          f"ICAO 중복 {sum(v > 1 for v in co.values())}) / locations_unlocode {len(out)} "
          f"(항만 {sum(1 for x in out if x[5] == 'Y')}, 공항 {sum(1 for x in out if x[6] == 'Y')})")


if __name__ == "__main__":
    main()
