# freight-forwarding-docs-automation-sample

포워더 수입 서류(House B/L, AWB, Commercial Invoice, Packing List)를 읽어 적하목록 입력 데이터를 만들고, 관련 고시 기준으로 검증하는 자동화 데모 프로젝트.

- `samples/`: 실무 양식 기반 테스트 입력 서류 5세트 + 정답지 (자세한 내용은 samples/README.md)

## 개발

```bash
uv sync                 # 의존성 설치(.venv)
uv run pytest           # 테스트
uv run manifest check   # 온톨로지·규칙 카탈로그·법령 스냅샷·지식 카드 점검
uv run manifest eval-extract                              # 샘플 PDF 추출 결과를 정답지와 비교
uv run manifest run samples/C04_SEA-FCL_CNNGB-KRINC --as-of 2026-12-11   # 법정 규칙 13개 + 지식 카드 판단(JSON)
uv run manifest extract samples/C01_SEA-FCL_CNSHA-KRPUS   # 케이스 1건 추출(JSON, 값마다 원문 근거)
cp .env_example .env    # 참조 데이터 갱신용 API 키(판단 실행에는 필요 없음)
```

- 온톨로지 정의: `src/manifest_builder/ontology/*.yaml`
- 법정 규칙 카탈로그: `src/manifest_builder/rules/catalog.yaml`
- 설계: `docs/DESIGN_PLAN.md`
