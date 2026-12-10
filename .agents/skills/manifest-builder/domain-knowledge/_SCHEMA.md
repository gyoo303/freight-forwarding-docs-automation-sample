# 지식 카드 작성 규격

이 문서는 현업 담당자가 사내 도메인 지식을 "지식 카드"로 적는 방법이다. 카드는 코드 수정 없이 이 폴더의 `.md` 파일만 고쳐서 추가·변경한다. 스킬은 실행할 때마다 이 폴더 전체를 컴파일하며, 규격에 맞지 않는 카드가 하나라도 있으면 **실행이 중단된다**.

## 1. 카드 모양

카드 1장 = 제목 줄 + `yaml` 블록 1개 + 자유 서술.

~~~markdown
## DK-XXX-000 카드 제목(한 줄 요약)

```yaml
id: DK-XXX-000
title: 카드 제목
type: check              # check | policy | alias | vocabulary | parser_hint | note
status: draft            # draft | experimental | active | retired
relation_to_law: STRICTER   # STRICTER(법보다 엄격) | SUPPLEMENT(법에 없는 사내 기준) | NOTE(참고)
refines: [R-WT-01]       # 보강하는 법정 규칙 ID(없으면 [])
scope:                   # 적용 범위(생략한 키는 "전체"). 키: mode, load_type, direction, partner_id, pol_country
  mode: [SEA, AIR]
when: "..."              # check, policy에만. 3장의 조건식 문법
then: { ... }            # check, policy에만. 4장
data: { ... }            # alias, vocabulary, parser_hint에만
author: 작성자 이름(부서)
approved_by: 승인자 이름(직책)   # status가 active면 필수
approved_at: 2026-12-10          # status가 active면 필수
effective_from: 2026-12-10
effective_to: null
source: 이 지식이 나온 근거(사례 번호, 메일, 회의록 등)
```

왜 이 기준이 필요한지, 언제 예외가 생기는지 사람 말로 적는다.
이 부분은 판단에 쓰이지 않고, 리포트와 담당자 설명에 그대로 인용된다.
~~~

- 제목 줄의 ID와 `id` 값은 같아야 한다.
- ID 형식: `DK-<주제>-<3자리 번호>` (주제 예: WT 중량, PKG 포장, DESC 품명, DG 위험물, PTY 당사자, PRT 파트너, RGN 지역, LOC 장소)
- 한 번 쓴 ID는 재사용하지 않는다. 폐기할 때는 삭제하지 말고 `status: retired`로 바꾼다.

## 2. 유형(type)

| type | 언제 쓰나 | 필수 키 | 판단에 사용 |
|---|---|---|---|
| `check` | "이런 경우 경고/오류로 잡아라" | `when`, `then` | 예 |
| `policy` | "이런 건은 누가 승인해야 한다 / 이걸 확인해야 승인된다" | `when`, `then` | 예(Action 승인 조건) |
| `alias` | "이 표기들은 같은 뜻이다" | `data.map` | 예(정규화) |
| `vocabulary` | 단어 목록(예: 품명으로 쓰면 안 되는 광의어) | `data.words` | 예(다른 카드에서 `vocab()`로 사용) |
| `parser_hint` | "이 파트너 양식은 이 값이 여기 있다" | `data` | 추출에만 |
| `note` | 코드로 옮기기 어려운 노하우 | 없음 | **아니오**(리포트 "담당자 참고"에만) |

## 3. 조건식(`when`) 문법

파이썬과 비슷하지만 아래 요소만 쓸 수 있다. 그 외(변수 대입, 임의 함수 호출, 속성 접근 `__x__` 등)는 컴파일 오류다.

- 비교: `==` `!=` `>` `>=` `<` `<=` / 논리: `and` `or` `not` / 포함: `in`
- 값: 숫자, 문자열(`"..."`), 목록(`["A", "B"]`), `None`
- 필드(아래 표에 있는 것만)
- 함수(아래 표에 있는 것만)

### 사용할 수 있는 필드

| 필드 | 뜻 |
|---|---|
| `shipment.mode` | `SEA` / `AIR` |
| `shipment.load_type` | `FCL` / `LCL` / `CONSOL` |
| `shipment.pol_country` | 적재항 국가코드(ISO 2자리) |
| `shipment.partner_id` | 운송서류 발행 파트너 ID |
| `transport_doc.gross_kg` / `.packages` / `.package_unit` | HBL·HAWB 총중량, 포장개수, 포장단위(정규화 전 표기) |
| `transport_doc.description` | HBL·HAWB 품명란 전체 |
| `transport_doc.description_head` | 품명란 첫 줄(적하목록 품명의 기준) |
| `transport_doc.dg_declared` | 품명란·비고란에 UN번호 또는 IMDG Class 표기가 있는지(화인에만 있으면 거짓) |
| `transport_doc.consignee_name` | HBL·HAWB 수하인명 |
| `packing_list.gross_kg` / `.packages` / `.package_unit` | P/L 합계 |
| `invoice.consignee_name` | CI 수하인명 |
| `line.description` / `line.hs_code` / `line.package_unit` | `any_line(...)` 안에서만. CI·P/L 품목 한 줄 |

필드 값이 서류에서 확인되지 않아 `UNKNOWN`이면 그 카드는 참/거짓을 추측하지 않고 "판단 불가(INFO)"로 표시된다.

### 사용할 수 있는 함수

| 함수 | 결과 |
|---|---|
| `weight_diff_ratio(a, b)` | `abs(a-b)/b` (소수) |
| `any_line(조건)` | 품목 중 하나라도 조건을 만족하면 참. 조건 안에서 `line.*` 사용 |
| `contains_any(text, 목록)` | text에 목록의 단어가 하나라도 **단어 단위로** 있으면 참 |
| `contains_word(text, 단어)` | text에 그 단어가 단어 단위로 있으면 참 |
| `hs_startswith(hs, 목록)` | HS코드가 목록의 접두어 중 하나로 시작하면 참(점·공백 무시) |
| `vocab("DK-ID")` | 해당 vocabulary 카드의 단어 목록 |
| `normalized(text)` | 대문자화·공백 정리·법인격 표기 통일(alias 카드 반영) |
| `mentions_any_line_item(text)` | CI 품목명의 핵심 단어 중 하나라도 text에 있으면 참. 핵심 단어 = 품목명에서 ` FOR ` 뒤(용도 표시)를 뺀 부분의 4자 이상 영문 단어. 숫자가 섞인 모델번호와 광의어(active vocabulary 카드의 단어)는 제외 |

## 4. 결과(`then`)

| 키 | 쓰는 유형 | 값 |
|---|---|---|
| `severity` | check | `INFO` / `WARN` / `ERROR` |
| `message` | check, policy | 담당자에게 보일 문장 |
| `require_role` | policy | 승인 가능한 역할(예: `IMPORT_TEAM_LEAD`) |
| `require_checklist` | policy | 승인 전에 사람이 체크해야 할 항목 목록 |

## 5. 하면 안 되는 것 (컴파일 단계에서 거부)

- 법정 규칙보다 **느슨한** 기준: 법정 수치보다 관대한 수치(예: "중량 15%까지 허용"), 법정 Finding의 심각도를 낮추는 효과
  - 카드의 `severity`가 `refines` 대상 규칙보다 낮은 것 자체는 허용한다. 카드 Finding은 법정 Finding을 바꾸지 않고 **따로 추가**되기 때문이다. 예: DK-WT-001(WARN)은 법정 기준(10%, ERROR)이 침묵하는 5~10% 구간에 경고를 더하고, 10% 초과 건은 법정 ERROR가 그대로 남는다
- Finding을 지우거나 숨기는 효과. 그런 `type`은 없다. 건별 예외는 리포트에서 사람이 `OverrideFinding`(사유 필수)으로 처리한다.
- `active`인데 `approved_by`·`approved_at`이 비어 있음(승인자가 `(예시)`로 시작하면 통과하되 `manifest check`에서 경고)
- `alias`가 참조코드에 없는 값으로 매핑(예: 포장단위는 `reference_data/codes/package_types.csv`의 34개 부호만)
- 장소 alias(`data.target: location_code`)의 `scope.mode`가 `SEA`·`AIR` 하나가 아니거나, 코드가 공식 목록(해상 `locations_unlocode.csv`, 항공 `airports.csv`의 중복 없는 IATA 또는 `iata_city_codes.csv`)에 없음
- 같은 표기를 서로 다른 값으로 매핑하는 alias 두 장

## 6. 상태(status)

| 상태 | 효과 |
|---|---|
| `draft` | 적용 안 함. 리포트 부록 "미적용 초안"에만 표시 |
| `experimental` | 시험 적용. 결과는 무조건 `INFO`, policy는 경고만, alias는 값을 바꾸지 않고 "후보"로만 표시, parser_hint는 추출 힌트로 사용 |
| `active` | 적힌 그대로 적용 |
| `retired` | 적용 안 함. 과거 실행 재현을 위해 파일에 남겨 둠 |

상태를 `experimental`·`active`로 올리는 것은 카드 Owner(사람)만 한다. 에이전트는 `_drafts/` 폴더에 `draft` 카드만 만들 수 있다.

## 7. 카드 추가 체크리스트

1. 같은 내용의 카드가 이미 있는지 `INDEX.md`에서 확인
2. 법령으로 이미 정해진 내용이면 카드가 아니라 법정 규칙(R-*)으로 처리되는지 확인. 카드는 법보다 엄격하게 하거나 법에 없는 사내 기준만
3. `draft`로 작성 → 샘플로 실행해 리포트 확인 → `experimental` → 문제 없으면 승인자 서명 후 `active`
4. `INDEX.md` 표에 한 줄 추가
