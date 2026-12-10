# 국토교통부 세계공항 정보 (기준일 2025-12-31)

이 폴더의 원본 CSV는 이용조건상 재배포가 가능해 **원본도 커밋한다**(UN/LOCODE와 다름).

- 자료: 국토교통부_세계공항_정보_20251231 (공공데이터포털 파일데이터)
- 페이지: https://www.data.go.kr/data/3051587/fileData.do
- 제공기관: 국토교통부 항공정책과 / 업데이트 주기: 연간 / 포털 등록 2026-02-25, 수정 2026-02-26, 차기 등록 예정 2027-02-25
- 이용조건: 무료, 이용허락범위 제한 없음 (포털 표기, 2026-12-10 확인)
- 받은 날짜: 2026-12-10 (사용자가 내려받아 배치)
- 형식: **CP949**(UTF-8 아님), 헤더 1줄, 쉼표 구분, 5,498행
- 열: 영문공항명, 한글공항, 공항코드1(IATA), 공항코드2(ICAO), 지역, 영문국가명, 한글국가명, 영문도시명, 한글도시명
- 포털 유의사항: 일부 공항은 폐쇄되었거나 민간 운영이 제한된 경우도 포함될 수 있음

| 파일 | 행 | sha256 |
|---|---|---|
| `국토교통부_세계공항_정보_20251231.csv` | 5,498 | `e1e74c3f4ada56432d8b2746738f1a9a3ebccbecb66e563a5e776a5b037cfc95` |

## 품질 확인 결과(2026-12-10)

- 값 없음은 `n/a`로 표기: IATA 173건, ICAO 736건 → 가공본에서는 빈칸
- 형식 오류 1건: San Bernardo de Mompox Airport(콜롬비아) IATA `SKMP`, ICAO `MMP`(뒤바뀐 것으로 보임) → 고치지 않고 제외(`codes/airports_excluded.csv`, D-2026-12-10-31)
- IATA 중복 19개 코드(예: ANI 미국·나이지리아, ISB 파키스탄 2곳), ICAO 중복 8개 코드(예: LFSB 프랑스·스위스) → 가공본에 중복 표시, 해석 시 하나로 정하지 않음
- 국가는 영문 이름만(ISO 코드 없음). `United States`와 `United States of America` 혼재 → `codes/country_names.csv`로 ISO 코드 대응
- 도시 코드(SEL, TYO, NYC, LON 등) 행 없음 → `codes/iata_city_codes.csv`(수기)

## 가공본

`python3 reference_data/scripts/build_location_refs.py` → `codes/airports.csv`, `codes/airports_excluded.csv`, `codes/country_names.csv`, `codes/locations_unlocode.csv`
