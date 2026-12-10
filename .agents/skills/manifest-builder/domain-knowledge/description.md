# 품명

별표 1 일반사항 6: 품명은 실제 물품을 충분히 식별할 수 있도록 영어로 정확히 적고, 광의의 의미를 가지는 단어만 적거나 상표명만 적거나 부지약관 문구만 적지 않는다. 법정 규칙 R-DESC-01이 이를 검사하고, 아래 카드는 "광의어"가 무엇인지와 사내 판정 방식을 정한다.

## DK-DESC-001 품명 광의어 목록

```yaml
id: DK-DESC-001
title: 품명 광의어 목록
type: vocabulary
status: active
relation_to_law: SUPPLEMENT
refines: [R-DESC-01]
scope: {}
data:
  words:
    - PARTS
    - GOODS
    - GENERAL CARGO
    - MERCHANDISE
    - ACCESSORIES
    - MATERIALS
    - EQUIPMENT
    - PRODUCTS
    - ITEMS
    - SAMPLES
    - FAK
    - SAID TO CONTAIN
    - STC
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: 별표 1 일반사항 6, 사내 반려 사례
```

목록의 단어가 들어 있다고 무조건 문제는 아니다. 예: "CENTRIFUGAL PUMPS AND SPARE PARTS"는 PARTS가 있지만 PUMPS라는 구체 품명이 같이 있다. 판정은 DK-DESC-002가 한다.

## DK-DESC-002 품명 첫 줄이 광의어뿐이면 경고

```yaml
id: DK-DESC-002
title: 품명 첫 줄이 광의어뿐이면 경고
type: check
status: active
relation_to_law: STRICTER
refines: [R-DESC-01]
scope: {}
when: "contains_any(transport_doc.description_head, vocab(\"DK-DESC-001\")) and not mentions_any_line_item(transport_doc.description_head)"
then:
  severity: WARN
  message: "운송서류 품명 첫 줄이 광의어 위주이고 CI 품목명과 겹치는 단어가 없습니다. 적하목록 품명은 CI 품목 기준으로 구체적으로 적으세요."
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: '별표 1 일반사항 6, 마스터 기재요령 "품명"(일반적인 품명을 먼저 기재)'
```

적하목록 품명은 "일반적인 품명을 먼저" 적으므로 첫 줄을 기준으로 본다. 둘째 줄 괄호 안에 구체 품명이 있어도 첫 줄이 "E-BIKE PARTS"면 경고한다(샘플 C04).

- C02 "CENTRIFUGAL PUMPS AND SPARE PARTS": PUMPS가 CI 품목과 겹침 → 경고 없음
- C03 "PRECISION MEASURING INSTRUMENT PARTS": MEASURING이 CI 품목과 겹침 → 경고 없음
- C04 "E-BIKE PARTS": CI 품목(LITHIUM-ION BATTERY PACK, BATTERY CHARGER)과 겹치는 단어 없음 → WARN
