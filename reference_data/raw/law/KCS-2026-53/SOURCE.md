# 관세청고시 제2026-53호 원본

이 폴더의 XML·fetch_meta.json은 git에 올리지 않는다(`.gitignore`의 `reference_data/raw/**`). 이 파일만 커밋해서 출처와 무결성을 남긴다.

- 자료: 보세화물 입출항 하선 하기 및 적재에 관한 고시(관세청고시 제2026-53호, 발령 2026-08-25, 시행 2026-08-28)
- 행정규칙일련번호: 2100000284290
- 받는 곳: 법제처 국가법령정보 OPEN API `https://www.law.go.kr/DRF/lawService.do?target=admrul&type=XML&ID=2100000284290` (`LAW_OPEN_API_OC` 필요)
- 받은 시각: 2026-12-10T16:42:09+09:00
- 저장 파일에 인증값(OC)이 들어 있지 않은지 스크립트가 확인한 뒤 저장한다

| 파일 | 크기 | sha256 |
|---|---|---|
| `admrul_2100000284290.xml` | 542,151 bytes | `792a0d774800903fe982ac83c044904db95ca2769a63980d615c748de965bd8c` |

## 가공본

1. `uv run python reference_data/scripts/build_legal_snapshot.py fetch` (원본 갱신, 키 필요)
2. `uv run python reference_data/scripts/build_legal_snapshot.py build` → `reference_data/legal/KCS-2026-53.yaml`

원본이 바뀌면(고시 개정) build가 고시 번호 불일치로 멈춘다. 그때는 규칙 카탈로그의 source_id부터 새 고시로 바꾸고 다시 만든다(설계 3-2 RefreshLegalSource).
