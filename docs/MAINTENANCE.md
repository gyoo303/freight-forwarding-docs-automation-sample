# 유지보수 매뉴얼

`manifest-builder`(수입 하우스 적하목록 작성·검증)를 운영하면서 바꿔야 할 일이 생겼을 때 보는 문서. 작업마다 **언제 · 무엇을 고치고 · 무엇으로 확인하는지**를 적는다.

- 설계: `docs/DESIGN_PLAN.md` / 결정 경위: `docs/DECISION_LOG.md` / 에이전트 절차: `.agents/skills/manifest-builder/SKILL.md`
- 결정을 바꾸면 `DECISION_LOG.md`에 새 항목을 추가하고 이전 항목을 `대체됨(→ 새 ID)`으로 표시한다(지우지 않음)

## 0. 공통

```bash
export PATH=$HOME/.local/bin:$PATH; unset VIRTUAL_ENV     # 셸에 따라 필요
uv sync                                                    # 의존성
```

### 고친 뒤 항상 하는 점검 (릴리스 전 체크리스트)

| 순서 | 명령 | 통과 기준 |
|---|---|---|
| 1 | `uv run pytest` | 전부 통과(100회 시험 `repro100`은 기본 제외) |
| 2 | `uv run manifest check` | 오류 없음. "원문에서 찾지 못한 근거: 없음", 스냅샷 해시 불일치 없음 |
| 3 | `uv run manifest eval-extract` / `uv run manifest eval-extract tests/fixtures/scanned` | 틀림 0, 확인 불가 0(현재 텍스트 5건·스캔 시험 세트 5건) |
| 4 | `uv run manifest repro --n 100 --procs 10 --out runs/repro/repro_100.json` | 10개 케이스 모두 100회 같은 값, 민감도 검사 통과(약 2분) |
| 5 | `uv run python -m manifest_builder.skill_refs --check` | 참고 문서가 원본과 같음(다르면 `--check` 없이 실행해 다시 만들기) |

판단 결과 해시(`result_hash`)가 바뀌었다면 **왜 바뀌었는지 설명할 수 있어야** 한다(규칙·카드·스냅샷 변경). 설명할 수 없으면 커밋하지 않는다. 기대 결과는 `tests/expected/`(findings.yaml, knowledge_hits.yaml, manifest_entries.yaml)에 있고, 의도한 변경이면 이 파일을 함께 고친다.

### 환경 변수

| 변수 | 용도 | 기본 |
|---|---|---|
| `MANIFEST_INBOX` | `intake`가 케이스 폴더를 만드는 곳 | `inbox/`(git 제외) |
| `MANIFEST_READINGS` | 에이전트 판독 저장 위치 | `readings/`(커밋) |
| `MANIFEST_SUPPLEMENT_READING` | 보충 판독 켜기·끄기(`0`/`false`면 끔, `config/company.yaml supplement_reading`보다 우선) | 켜짐 |
| `MANIFEST_KNOWLEDGE` | 지식 카드 폴더(시험용 복사본) | `.agents/skills/manifest-builder/domain-knowledge/` |
| `.env`의 API 키 | 참조 데이터 갱신(법제처 `LAW_OPEN_API_OC`, UNI-PASS) | 판단 실행에는 필요 없음. 이름은 `.env.example` |

## 1. 법정 규칙 추가·변경

언제: 고시 해석이 바뀌었거나, 새 검사가 필요할 때(사내 기준이면 규칙이 아니라 지식 카드, 6장).

1. `src/manifest_builder/rules/catalog.yaml`에 1줄 블록: `rule_id`, `title`, `cites`(스냅샷에 있는 조항), `cite_status`, `modes`, `severity`, `status`, `owner`, `logic_ref`, `answers`
2. `src/manifest_builder/rules/impl.py`에 판단 함수 1개 + `@implements("<rule_id>")`. 순수 함수(현재 시각·파일·네트워크 사용 금지, 숫자는 `Decimal`)
3. 인용 조항이 스냅샷에 없으면 `reference_data/scripts/build_legal_snapshot.py`의 `EXTRA_LOCATORS` 또는 catalog `cites`로 넣고 `build` 다시 실행(2장)
4. 테스트 1개(`tests/test_rules.py`): 위반·충족 각각. 샘플 판단이 달라지면 `tests/expected/findings.yaml` 갱신
5. `uv run python -m manifest_builder.skill_refs`(규칙 대응표 다시 만들기) → 0장 체크리스트

규칙을 없앨 때는 지우지 않고 `status: DEPRECATED`(과거 실행 재현).

## 2. 고시 개정 (법령 스냅샷 갱신, RefreshLegalSource)

언제: 월 1회, 또는 관세청 고시 개정 공지 시. 지금 근거는 관세청고시 제2026-53호(시행 2026-08-28).

```bash
python3 reference_data/scripts/build_legal_snapshot.py fetch    # 법제처 OPEN API 원본 → reference_data/raw/law/ (LAW_OPEN_API_OC 필요)
python3 reference_data/scripts/build_legal_snapshot.py build    # 원본 → reference_data/legal/KCS-2026-53.yaml (네트워크 불필요, 같은 원본이면 같은 결과)
git diff reference_data/legal/                                  # 조항 원문 변화 검토
```
- 원문이 바뀐 조항을 인용하는 규칙(`catalog.yaml`의 `cites`)을 모두 다시 읽는다. 뜻이 바뀌었으면 1장 절차로 규칙 수정
- 고시 번호·시행일이 바뀌면 `catalog.yaml`의 `sources.KCS-2026-53`(번호·시행일)도 바꾼다. 둘이 다르면 `R-META-01`이 ERROR로 모든 건의 승인을 막는다(의도된 안전장치)
- 별지 서식 칸이 바뀌면 `reference_data/legal/manifest_field_specs.yaml` 수정(인용 `quote`는 스냅샷 원문에 그대로 있어야 테스트 통과) → `skill_refs`로 칸 요약 다시 만들기
- `R-META-01`은 번호·시행일·해시 일치만 본다. **새 개정이 나왔는지는 자동으로 알 수 없으므로** 정기 `fetch`가 필요하다
- 미해결 해석(부칙 경과조치 등)은 `DECISION_LOG.md` "추가 확인이 필요한 사항" 표에서 관리

## 3. 참조 데이터 갱신

| 데이터 | 갱신 방법 | 주기 |
|---|---|---|
| 항만·공항(UN/LOCODE, 국토부 세계공항) | 원본을 `reference_data/raw/unlocode/<버전>/`, `raw/molit_airports/<기준일>/`에 넣고 `SOURCE.md`에 출처·sha256 → `python3 reference_data/scripts/build_location_refs.py <UNLOCODE 버전> <공항 기준일>` | UN/LOCODE 연 2회 발행 시 |
| IATA 도시 코드 | `reference_data/codes/iata_city_codes.csv` 수기(스크립트가 검증) | 필요 시 |
| 포장종류 부호 | `reference_data/codes/package_types.csv` 수기. UNI-PASS 통계부호 API(`statsSgnTp=PCK_KCD`, `UNIPASS_STATS_CODE_KEY`)로 34건과 같은지 확인 | 연 1회 |
| 해외 파트너 | `reference_data/partners.yaml`(`match`는 발행자명 앞부분, 퍼지 매칭 없음) | 거래처 추가 시 |
| 회사 정보 | `config/company.yaml`(포워더 상호·영문부호 4자리). 샘플은 가상 값 | 도입 시 1회 |

UN/LOCODE 원본은 라이선스상 git에서 제외(`SOURCE.md`만 커밋), 국토부 원본은 커밋. 갱신 후 0장 체크리스트(장소 해석 결과가 바뀌면 판단 해시도 바뀜).

## 4. 새 거래처 양식

언제: 처음 보는 양식의 서류가 오기 시작할 때.

1. **우선 아무것도 고치지 않는다.** 처음 보는 텍스트 PDF는 `intake`가 제목으로 종류를 정하고, `run`이 판독을 요청한다(에이전트 판독 경로). 이것으로 처리된다
2. 같은 양식이 자주 오면(판독 비용·시간을 줄이고 싶으면) 양식 파서를 추가한다:
   - `src/manifest_builder/extract/forms.py`의 `FORMS`에 `"<종류>_<이름>": (판별 함수, 파서 함수)`. 판별 문구는 다른 양식과 겹치지 않게(겹치면 `detect_form`이 양식을 정하지 못함). 키 앞부분이 종류가 된다(`HBL_C` → HBL, `intake`가 자동 인식)
   - 파서는 값마다 원문 근거(`Extracted.of(값, 칸, 원문)`)를 남긴다. 근거 검사를 통과하지 못한 값은 확인 불가
   - 정답지(`_answer_key.json`)가 있는 시험 케이스를 만들고 `eval-extract` 100% 확인
   - 거래처를 `reference_data/partners.yaml`에 추가(`form_type`), 읽는 위치 메모는 지식 카드 `parser_hint`(`partners.md`)
3. 0장 체크리스트

## 5. 에이전트 판독

### 판독 지침 바꾸기
언제: 판독 결과에서 같은 유형의 착오가 반복될 때. 후보 목록은 `DECISION_LOG.md` D-2026-12-10-76(bbox 산출법, AWB routing, CI vessel 칸, P/L 치수 줄).

1. `.agents/skills/manifest-builder/references/reading_instructions.md` 수정, 제목의 버전 번호를 올린다
2. `src/manifest_builder/extract/reading.py`의 `READING_VERSION`을 같은 번호로. 키 목록을 바꿨으면 같은 파일의 `KEYS`와 값 변환(`to_doc`)도
3. 이전 버전 판독은 더 이상 쓰이지 않는다(`readings/<해시>-r<버전>.json`). **샘플·시험 세트 판독을 모두 다시 한다**: 케이스마다 `manifest reading-tasks <케이스>` → 서류 1장당 판독 에이전트 1개(이미지와 지침만, 서류 종류·다른 서류 주지 않음) → `manifest submit-reading`
4. `eval-extract`(텍스트·스캔 세트) 틀림 0 확인 → 0장 체크리스트 → 새 판독 파일 커밋. 이전 버전 판독 파일은 지워도 된다(과거 실행 재현이 필요하면 남김)

### 보충 판독이 자주 나올 때 (양식 파서 고치기)
리포트 머리에 `AI 보충 판독` 줄이나 `파서·판독 불일치` 줄이 나오면 양식 파서가 그 양식의 값을 놓친 것이다(D-2026-12-10-77). 판독으로 채워졌어도 그대로 두지 않는다.
1. 그 서류로 `forms.py` 파서를 고친다(예: D-2026-12-10-78 도장 겹침). 파서가 값을 읽으면 보충 판독은 더 이상 요청되지 않는다(저장된 판독은 남아도 쓰이지 않음)
2. 같은 모양의 시험 PDF를 `tests/fixtures/`에 넣고 테스트 추가 → `eval-extract` 틀림 0 확인
3. 대상 칸 목록 `pipeline.SUPPLEMENT_FIELDS`를 바꾸면 결정 기록에 남긴다(대상 칸 이름은 파서 출력 키와 같아야 함, `test_supplement_fields_exist_in_parser_output`)

### 판독 모델 바꾸기 (재측정)
지침은 그대로, 판독 모델만 바꿀 때. 기존 판독을 덮어쓰지 않도록 빈 폴더에서 측정한다.
```bash
export MANIFEST_READINGS=$(mktemp -d)                 # 빈 판독 폴더
for c in tests/fixtures/scanned/* samples/C05_*; do uv run manifest reading-tasks $c --out /tmp/rt/$(basename $c); done
# 각 tasks.json의 서류를 새 모델로 판독 → manifest submit-reading <pdf> <answer.json> --reader <새 모델>
uv run manifest eval-extract tests/fixtures/scanned && uv run manifest eval-extract
```
기준(2026-12-11, claude-opus-5-5, 지침 v1): 스캔 시험 세트 5건 + C05 원본 모두 틀림 0·확인 불가 0. 결과를 `DESIGN_PLAN.md` 3-1-6과 `DECISION_LOG.md`에 기록한 뒤 바꾼다. 결과가 나쁘면 바꾸지 않는다.

### 스캔 시험 세트 다시 만들기
```bash
uv run python tools/make_scans.py samples/C0[1-4]_* --out tests/fixtures/scanned
```
같은 입력이면 바이트까지 같은 PDF가 나온다(시드·날짜 고정). 설정을 바꿔 PDF가 달라지면 파일 해시가 바뀌므로 판독을 다시 해야 한다.

### 보안
판독할 때 서류 페이지 이미지가 판독 모델 회사로 전송된다. 실제 회사 서류에 쓰기 전에 도입처 보안·개인정보 정책 확인(D-2026-12-10-60, 아직 미확인).

## 6. 사내 지식 카드 (현업이 코드 수정 없이)

카드 = `.agents/skills/manifest-builder/domain-knowledge/*.md`의 `## DK-...` 블록. 형식은 같은 폴더 `_SCHEMA.md`, 목록은 `INDEX.md`.

- **쓰기**: `_SCHEMA.md` 7장 체크리스트. `draft`로 작성 → 샘플로 `manifest run`해 리포트 확인 → `experimental`(결과는 INFO로만) → 승인자 서명 후 `active`. `INDEX.md` 표에 1줄
- **할 수 없는 것**: 법정 판단을 완화·삭제(규칙 끄기, 판단 숨기기). 그런 키가 카드 규격에 없어 컴파일러가 거부한다. 법이 틀렸다고 생각되면 1장(규칙)으로
- **컴파일 오류 읽기**: `uv run manifest check`가 `카드ID (파일:줄) 사유`로 보여 준다. 오류가 하나라도 있으면 **모든 실행이 멈춘다**(지식 필수 적용, 설계 3-6-4, 건너뛰는 옵션 없음). 흔한 사유: `필수 키 없음`, `규격에 없는 키`(판단을 지우거나 숨기는 키는 존재하지 않음), `조건식 오류`(허용 함수·필드 밖), `active 카드는 approved_by, approved_at 필수`, `없는 법정 규칙`(refines), `_drafts/의 카드는 draft만`, 장소 카드의 `목록에 없는 코드`
- **에이전트 제안**: 에이전트는 `_drafts/`에 `draft`만 쓴다. 검토·승격은 카드 Owner
- **폐기**: 지우지 않고 `status: retired`(과거 실행 재현)
- **검토 주기**: 분기 1회 전체. 승인자가 `(예시)`인 카드는 `manifest check`가 경고(도입 시 실제 담당자로)
- 카드를 바꾸면 판단 해시가 바뀐다(정상). 샘플 기대값이 바뀌면 `tests/expected/knowledge_hits.yaml` 갱신

## 7. 출력 엑셀 칸 바꾸기

회사 적하목록 시스템의 열 순서·이름이 별지 서식과 다를 때.
- `src/manifest_builder/export/mappings/default.yaml`의 `columns`(순서) · `headers`(열 제목). 칸 키는 `reference_data/legal/manifest_field_specs.yaml`의 `key`. 필수(M) 칸을 빼거나 없는 키를 쓰면 로드할 때 거부
- 현재 명령은 `default` 매핑만 쓴다(다른 이름의 매핑을 고르는 CLI 옵션 없음). 회사용으로 바꿀 때는 `default.yaml`을 고친다
- 매핑 파일 해시는 run 입력에 들어가므로 바꾸면 새 실행이 된다. 엑셀 파일은 같은 입력이면 바이트까지 같다(D-2026-12-10-69)

## 8. 입력 받기 (`manifest intake`)

- 제목 문구 목록: `src/manifest_builder/intake.py`의 `TITLE_PATTERNS`. 거래처 서류 제목이 인식되지 않아 매번 `--type`이 필요하면 문구를 추가한다(다른 종류와 겹치지 않게. "INVOICE"·"B/L" 단독은 다른 서류 칸 이름에도 나와 쓰지 않음) → `tests/test_intake.py`의 `test_title_type`에 예시 추가
- 한 건에 같은 종류 2장, 여러 서류가 묶인 PDF, 이미지 파일은 지원하지 않는다(D-2026-12-10-73). 실무에서 자주 생기면 설계부터 바꾼다
- `inbox/`의 케이스 폴더는 실제 서류다. 보관 기간·삭제 정책은 회사 정책을 따른다(저장소에는 올리지 않음)

## 9. 되돌리기

- 이전 OCR 방식(RapidOCR): 태그 `ocr-rapidocr-v1`(`git checkout ocr-rapidocr-v1`). 판독 방식과 섞어 쓰지 않는다
- 실행 기록: `runs/<run_id>/action_log.jsonl`은 추가만 된다. 사람 확인이 진행 중인 실행은 `run`이 덮어쓰지 않는다(다시 하려면 폴더를 옮긴 뒤 `run`)

## 10. 담당 (미정, 도입 시 지정)

| 대상 | 담당 | 할 일 |
|---|---|---|
| 법정 규칙 | 실무 책임자(예: 수입팀장) | 내용 승인, 상태 전환 |
| 법령 스냅샷·참조 데이터 | 유지보수 담당 | 2·3장 정기 갱신 |
| 지식 카드 | 카드별 Owner, 승인자(예: 수입팀장) | 6장 |
| 출력 매핑 | 시스템 담당 | 7장 |
| 판독 지침·모델 | 유지보수 담당 | 5장 재측정 |
| 실행 기록(ActionLog) | 감사 | 삭제 금지 |

`catalog.yaml`의 `owner`는 지금 전부 `미정`이다.
