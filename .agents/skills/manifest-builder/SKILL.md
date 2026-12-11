---
name: manifest-builder
description: 포워더 수입 선적서류(House B/L·HAWB, Commercial Invoice, Packing List)를 받아 하우스 적하목록(해상 별지 제2호, 항공 별지 제6호) 초안을 만들고 관세청고시 제2026-53호 기준으로 검증한다. 사용자가 새 건 서류를 채팅에 첨부하거나 폴더를 알려 주며 적하목록 작성·검증·서류 대조를 요청할 때 사용한다.
---

# 하우스 적하목록 작성·검증 (manifest-builder)

수입 하우스 적하목록 1건 = 선적서류 1세트(운송서류 1장 + CI + P/L). 프로그램 `manifest`가 서류를 읽고 판단하며, 에이전트는 **입력 정리, 판독(스캔본), 결과 설명, 사람 확인 요청**을 맡는다.

**경로 기준**: `domain-knowledge/`, `references/`는 이 스킬 폴더(`.agents/skills/manifest-builder/`) 기준이다. `inbox/`, `runs/`, `readings/`, `samples/`, `docs/`는 저장소 루트 기준이다. 위치를 바꾸려면 `MANIFEST_INBOX`(입력 폴더), `MANIFEST_READINGS`(판독 저장), `run --runs-dir`·`reading-tasks --out`(결과·작업 폴더)을 쓴다. `runs/`는 git에서 제외된 산출물 폴더다.

범위 밖: 수출(출항) 적하목록, 전자 제출, MRN·MSN 부여(선사 소관). 이런 요청이면 범위 밖이라고 답한다.

## 에이전트 규칙

해도 되는 일
- `manifest intake`·`run`·`reading-tasks`·`submit-reading`·`extract` 실행, 리포트 읽고 요약
- 사람이 답한 값을 그 사람 이름으로 `confirm`·`override`에 넣기(사람이 값·사유를 말한 경우만)
- 지식 카드 초안을 `domain-knowledge/_drafts/`에 쓰기

하면 안 되는 일
- `approve`·`export`를 스스로 실행하지 않는다. 승인은 사람이 한다. 사람이 명시적으로 지시하고 본인 이름·역할을 준 경우에만 그 이름으로 실행한다
- 판단을 직접 내리거나 바꾸지 않는다(위반을 "괜찮아 보인다"고 넘기지 않는다). 판단은 프로그램과 사람이 한다
- 서류 값을 다른 서류에 맞춰 고치지 않는다. 판독은 보이는 그대로
- `readings/`, `samples/`, `domain-knowledge/`(초안 폴더 제외), `reference_data/` 파일을 손으로 고치지 않는다
- 서류 종류를 추측으로 정하지 않는다. 이미지에서 제목이 안 보이면 사람에게 묻는다

## 0. 준비 (매번)

```bash
cd <저장소>                      # freight-forwarding-docs-automation-sample
export PATH=$HOME/.local/bin:$PATH; unset VIRTUAL_ENV
uv run manifest check            # 온톨로지·규칙·법령 스냅샷·지식 카드 점검. 실패하면 멈추고 오류를 보고
```
그리고 `.agents/skills/manifest-builder/domain-knowledge/INDEX.md`를 읽는다(어떤 사내 카드가 적용되는지 알아야 결과를 설명할 수 있음).

## 1. 입력 받기 (`manifest intake`)

거래처가 보낸 파일 이름에는 규칙이 없다. `intake`가 **내용으로** 서류 종류를 정해 `inbox/<케이스>/`에 규칙 이름(`C06_HBL_...pdf`)으로 복사하고, 원본은 `_originals/`, 기록은 `intake.json`에 남긴다.

**파일 위치 확인**
- 채팅에 첨부한 경우: 첨부 파일이 저장된 로컬 경로를 쓴다. 경로를 알 수 없거나 파일이 이미지로만 보이면 "PDF가 있는 폴더 경로를 알려 달라"고 요청한다
- 폴더를 알려 준 경우: 그 폴더(바로 아래 파일만 읽음)
- 서류는 PDF만 받는다. 서류가 이미지·압축 파일로만 왔으면 PDF로 받아 달라고 요청한다
- 폴더에 메일 본문(`.txt`, `.eml`) 같은 PDF 아닌 파일이 있으면 `intake`가 건너뛴다. 서류가 아니라 ETA·건 정보의 출처로 읽는다

**정할 것**
- 케이스 번호 `--case`: 영문 대문자·숫자 3자리. `ls inbox/`로 쓰인 번호를 보고 다음 번호(예: C06)
- 설명 `--label`(선택): 알면 `SEA-FCL_CNSHA-KRPUS`처럼 운송 방식·구간. 모르면 생략
- ETA `--eta YYYY-MM-DD --eta-source PRE_ALERT|CARRIER_TRACKING|TERMINAL_SCHEDULE|MANUAL`: Pre-alert 메일이나 사용자에게 확인. 모르면 생략하고 "ETA가 없어 제출 기한을 판정하지 못함"을 보고에 넣는다
  - 출처끼리 다르면(사용자 말과 메일 본문 등) 사용자에게 묻는다. 물을 수 없으면 **이른 날짜**(기한이 빠른 쪽)로 실행하고, 두 값과 출처를 보고 맨 앞에 적는다
- 한 번에 받은 파일이 여러 건(House B/L 2장 이상)이면 건별로 나눠 따로 intake한다. 어느 파일이 어느 건인지 모르면 사람에게 묻는다

```bash
uv run manifest intake <파일 또는 폴더...> --case C06 [--label ...] [--eta 2026-12-20 --eta-source PRE_ALERT] --by <모델 이름>
```

**결과별 처리**
| 결과 | 할 일 |
|---|---|
| 종료 0, 폴더 생성 | 다음 단계로. `주의:` 줄(PDF 아닌 파일 건너뜀, CI·P/L 없음, 여러 페이지, ETA 없음)은 보고에 넣는다 |
| 종료 3, "종류를 정하지 못한 서류" | 스캔본 등. 출력된 PNG를 직접 열어 **제목 문구**(BILL OF LADING / AIR WAYBILL / COMMERCIAL INVOICE / PACKING LIST)를 보고 같은 명령에 `--type '<원래 파일 이름>=HBL|HAWB|CI|PL'`을 붙여 다시 실행. 파일 이름은 받은 그대로(확장자 포함, 공백 있으면 따옴표). 포워더가 발행한 House B/L → `HBL`, House Air Waybill(포워더·대리점 발행 항공 운송장) → `HAWB`. 항공사 발행 Master AWB만 있거나, 제목이 안 보이거나, 두 서류가 합쳐져 있으면 사람에게 묻는다. 종류 판단에는 제목·양식만 보고 값은 읽지 않는다 |
| "--type ...이 내용 판별과 다름" | 지정이 틀렸다. 이미지를 다시 보고, 그래도 다르면 사람에게 확인 |
| "같은 종류 서류가 2개 이상" | 정정본·중복일 수 있다. 최종본이 무엇인지 사람에게 묻는다 |
| "운송서류가 정확히 1장" | B/L·AWB가 없거나 둘 다 있음. 사람에게 운송서류를 요청 |
| "이미 있고 내용이 다름" / "다른 폴더가 이미 씀" | 다른 케이스 번호를 쓴다(기존 폴더는 건드리지 않음) |

## 2. 실행

```bash
uv run manifest run inbox/<케이스> --as-of <기준일 YYYY-MM-DD>
```
- 기준일은 오늘(사용자가 다른 날을 말하면 그 날). 기한 판정과 카드 유효기간에 쓴다
- "판독이 필요한 서류 N개 … 판단을 시작하지 않았습니다"가 나오면 3단계, 아니면 4단계
- 사유가 `보충 판독(양식 파서가 못 읽은 값: …)`인 서류는 텍스트 PDF인데 양식 파서가 필수 값을 못 읽은 경우다(D-2026-12-10-77). 3단계 그대로 진행한다. **에이전트가 PDF를 직접 열어 값을 찾고 `confirm`으로 넣지 않는다**(confirm은 사람이 말한 값만)

## 3. 판독 (스캔본·처음 보는 양식·보충 판독)

```bash
uv run manifest reading-tasks inbox/<케이스>       # 페이지 PNG + runs/reading_tasks/<케이스>/tasks.json
```
`tasks.json`의 서류마다 **판독 에이전트 1개**를 따로 띄운다(서브에이전트 가능하면 병렬).
- 판독 에이전트에게 주는 것: `page_image` 경로, 지침 `references/reading_instructions.md` 전문, 결과를 쓸 `answer` 경로. **이것만** 준다
- 주지 않는 것: 서류 종류, 파일 이름, 같은 건의 다른 서류, 정답·예상 값. 판독자가 지침의 `doc_type`을 스스로 적어야 `intake`의 종류 판단을 독립적으로 다시 확인할 수 있다
- 서브에이전트를 띄울 수 없으면 직접 읽되, 서류 1장씩 이미지와 지침만 보고 읽고 그 서류의 JSON을 다 쓴 뒤 다음 서류로 넘어간다(다른 서류 값으로 맞추지 않음). 보고에 "판독자 분리 없이 읽음"을 적는다
- 판독 결과를 제출:
```bash
uv run manifest submit-reading inbox/<케이스>/<파일>.pdf <answer.json> --reader <판독한 모델 이름>
```
| 제출 결과 | 할 일 |
|---|---|
| 저장됨 | 모든 서류 제출 후 2단계 `run`을 다시 실행 |
| `doc_type이 '...'(파일명 서류 종류 ...)` | 판독자가 본 종류와 intake 종류가 다르다. 고치지 말고 멈춰서 사람에게 보고(파일 이름·이미지 경로·두 종류) |
| 형식 오류(키 없음, bbox 등) | 같은 판독 에이전트에게 오류 문장을 주고 1번만 다시 쓰게 한다. 또 실패하면 사람에게 보고 |

보충 판독도 같은 방법이다: 판독 에이전트는 어느 칸이 비었는지 모른 채 페이지 전체를 읽는다. 프로그램은 파서가 못 읽은 칸만 판독 값으로 채우고(파서가 읽은 값은 그대로), 판독 값이 파서 값과 다르면 리포트에 "파서·판독 불일치"로 남긴다.

판독 파일은 `readings/<파일해시>-r<지침버전>.json`에 저장되고, 같은 파일은 다시 읽지 않는다(재현성). 판독할 때 페이지 이미지가 판독 모델 회사로 전송된다. 실제 회사 서류면 도입처 보안 정책이 허용하는지 먼저 확인한다(D-2026-12-10-60).

## 4. 결과 보고

`runs/<run_id>/report.md`를 읽고 아래 순서로 짧게 보고한다. 리포트에 없는 판단을 덧붙이지 않는다.

1. 상태·종합 심각도 (예: `NEEDS_REVIEW`, ERROR)
2. 문제 목록: 심각도 높은 순. 규칙·카드 ID, 내용, 근거 조항(`references/rule_catalog.md`), 사내 카드면 카드 ID·note 내용
3. 사람이 입력·확인할 칸: `INPUT`(선사 MRN·MSN 등), `CHECK`(확인 불가 값). 칸 뜻은 `references/field_spec_form2.md`(해상)·`field_spec_form6.md`(항공)
4. 승인 전 처리할 것: `run` 출력의 "승인 전 처리할 것" 목록(미해결 ERROR, 처리 안 된 경고, 입력 필요 칸, 승인자 역할 등)
5. AI 판독을 쓴 서류가 있으면 그 사실과 판독 모델. 보충 판독이면 채운 칸(리포트 머리 `AI 보충 판독` 줄)과 "양식 파서 개선 대상"이라는 점, 파서·판독 불일치가 있으면 그 칸과 두 값
6. 파일 경로: `report.html`, `manifest_draft.xlsx`(검토용 초안, 제출 불가)

판단이 UNDETERMINED(판단 불가)면 이유(예: ETA 없음, 확인 불가 값)를 그대로 전한다.

## 5. 사람 확인 반영

사람이 값이나 결정을 말하면, 그 사람 이름으로 넣는다(에이전트 이름으로 넣지 않는다).
```bash
uv run manifest confirm  runs/<run_id> <칸 키> <값> --by <사람 이름> [--reason ...]
uv run manifest override runs/<run_id> <규칙·카드 ID> --reason-code PARTNER_CONFIRMED|CORRECTED_DOC|SPLIT_SHIPMENT|FALSE_ALARM|OTHER --comment "<사유>" --by <사람 이름> [--dismiss]
```
- 정정 서류를 받았으면 override가 아니라 새 서류로 다시 intake(새 케이스 번호) → run
- 반영 후 상태를 다시 보고한다. 승인·출력은 사람에게 안내만 한다:
```bash
uv run manifest approve runs/<run_id> --by <이름> --role IMPORT_STAFF|IMPORT_TEAM_LEAD
uv run manifest export  runs/<run_id>
```

## 6. 지식 카드 제안 (선택)

같은 확인 요청이 반복되면 `domain-knowledge/_drafts/`에 카드 초안을 쓰고(`_SCHEMA.md` 형식), 카드 Owner에게 검토를 요청한다. 초안은 판단에 쓰이지 않는다. 법정 판단을 완화하는 카드는 컴파일러가 거부한다.

## 참고 문서

- `references/reading_instructions.md`: 판독 지침(판독 에이전트에게 그대로 전달). 지침을 고치면 버전을 올려야 하고 모든 판독을 다시 해야 하므로 에이전트가 고치지 않는다
- `references/rule_catalog.md`: 규칙 13개와 근거 조항(자동 생성)
- `references/field_spec_form2.md`, `references/field_spec_form6.md`: 별지 서식 칸 요약(자동 생성)
- `domain-knowledge/INDEX.md`: 사내 지식 카드 목록과 원칙
- 설계: `docs/DESIGN_PLAN.md`, 결정 기록: `docs/DECISION_LOG.md`, 유지보수: `docs/MAINTENANCE.md`
