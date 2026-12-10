# UN/LOCODE 2025-1 원본

이 폴더의 CSV는 git에 올리지 않는다(`.gitignore`). 이 파일만 커밋해서 출처와 무결성을 남긴다.

- 자료: UN/LOCODE by Country version 2025-1 (UNECE, 발행 2026-01-15)
- 다운로드 페이지: https://unece.org/trade/cefact/UNLOCODE-Download
- 받은 날짜: 2026-12-10 (사용자가 브라우저로 내려받아 압축 해제)
- 이용 조건: 확인 완료(2026-12-10)
- 형식: UTF-8, 헤더 없음, 쉼표 구분
- 열 순서: Change, Country, Location, Name, NameWoDiacritics, Subdivision, Function, Status, Date, IATA, Coordinates, Remarks
- Function 8자리: 1 항만, 2 철도, 3 도로, 4 공항, 5 우편, 6 다중운송, 7 고정운송(파이프라인 등), B 국경통과

| 파일 | 줄 수 | sha256 |
|---|---|---|
| `SubdivisionCodes.csv` | 4676 | `3ec327f6b3294817375d00ae75234434dc62684c428ca953e08e1d778fefcb11` |
| `UNLOCODE CodeListPart1.csv` | 54839 | `a578f1caa76850f0d46ff7dab71bed53be84f8a0b0b3b6157e7de6d169ba37f2` |
| `UNLOCODE CodeListPart2.csv` | 27697 | `b63c997fd42acfffbc8b3d8dd4ad6d97182dd8a0f123f6fa29bad41219b68dcc` |
| `UNLOCODE CodeListPart3.csv` | 33997 | `65898aef20602d63b5394af4ebb2ddb1f0d0ad2ee0841c07040046b111a9371d` |

## 가공본

`python3 reference_data/scripts/build_location_refs.py 2025-1` → `reference_data/codes/locations_unlocode.csv`(항만·공항 기능 항목, v0.8). 같은 스크립트가 국가명 표·공항 목록도 만든다

원본을 새 버전으로 바꾸면 폴더를 새로 만들고(예: `raw/unlocode/2026-1/`) 이 파일을 같은 형식으로 작성한 뒤 스크립트를 버전을 넣어 다시 실행한다.
