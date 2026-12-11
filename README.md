# freight-forwarding-docs-automation-sample

포워더 수입 서류(House B/L, AWB, Commercial Invoice, Packing List)를 읽어 적하목록 입력 데이터를 만들고, 관련 고시 기준으로 검증하는 자동화 데모 프로젝트.

- `samples/`: 실무 양식 기반 테스트 입력 서류 5세트 + 정답지 (자세한 내용은 samples/README.md)

## 개발

```bash
uv sync                 # 의존성 설치(.venv)
uv run pytest           # 테스트
uv run manifest repro --n 100 --procs 10 --out runs/repro/repro_100.json   # 재현성 검사(P3): 케이스 10개 × 100번 해시 동일 + 입력을 바꾸면 해시가 바뀌는지(민감도)
uv run manifest check   # 온톨로지·규칙 카탈로그·법령 스냅샷·지식 카드 점검
uv run manifest eval-extract                              # 샘플 PDF 추출 결과를 정답지와 비교
uv run manifest intake ~/Downloads/prealert --case C06 --eta 2026-12-20 --eta-source PRE_ALERT   # 받은 서류 → inbox/C06/(내용으로 종류 판별, 원본 보관). 스캔본은 --type 파일=종류
uv run manifest reading-tasks inbox/C06   # 스캔본·처음 보는 양식: 판독용 페이지 이미지·작업 목록
uv run manifest submit-reading inbox/C06/C06_CI_SCAN0002.pdf answer.json --reader <모델>   # 에이전트 판독 저장
uv run manifest run samples/C04_SEA-FCL_CNNGB-KRINC --as-of 2026-12-11   # 판단 + 초안 엑셀·리포트(md, html) → runs/<run_id>/
uv run manifest confirm runs/<run_id> mrn 26YSLN0418i --by 김담당          # 칸 값 입력(사람)
uv run manifest override runs/<run_id> R-SGC-01 --reason-code CORRECTED_DOC --comment "정정 B/L 수령" --by 김담당
uv run manifest approve runs/<run_id> --by 박팀장 --role IMPORT_TEAM_LEAD   # 승인(사람, 위험물 건은 팀장)
uv run manifest export runs/<run_id>                                       # 제출용 엑셀
uv run manifest extract samples/C01_SEA-FCL_CNSHA-KRPUS   # 케이스 1건 추출(JSON, 값마다 원문 근거)
cp .env.example .env    # 참조 데이터 갱신용 API 키(판단 실행에는 필요 없음)
```

- 온톨로지 정의: `src/manifest_builder/ontology/*.yaml`
- 법정 규칙 카탈로그: `src/manifest_builder/rules/catalog.yaml`
- 에이전트 작업 절차: `.agents/skills/manifest-builder/SKILL.md` (참고 문서는 `uv run python -m manifest_builder.skill_refs`로 생성)
- 유지보수(규칙·고시 개정·참조 데이터·양식·판독 지침·지식 카드·출력 칸, 릴리스 전 점검): `docs/MAINTENANCE.md`
- 설계: `docs/DESIGN_PLAN.md`
