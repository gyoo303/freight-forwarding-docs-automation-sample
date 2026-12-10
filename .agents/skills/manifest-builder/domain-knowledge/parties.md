# 당사자(송하인·수하인·통지처)

## DK-PTY-001 법인격 표기 통일

```yaml
id: DK-PTY-001
title: 법인격 표기 통일
type: alias
status: active
relation_to_law: SUPPLEMENT
refines: [R-PARTY-01]
scope: {}
data:
  target: party_legal_form
  map:
    "CO LTD": ["CO., LTD.", "CO., LTD", "CO.,LTD.", "CO.,LTD", "CO LTD", "COMPANY LIMITED", "CO. LIMITED"]
    "INC": ["INC.", "INC", "INCORPORATED"]
    "GMBH": ["GMBH", "G.M.B.H."]
    "JSC": ["JOINT STOCK COMPANY", "JSC", "J.S.C."]
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: 사내 서류 대조 관행
```

같은 회사인데 서류마다 법인격 표기나 마침표가 다른 경우가 흔하다. 비교 전에 이 표에 따라 통일하고, 그 뒤에도 다르면 R-PARTY-01이 불일치로 잡는다.

- 샘플 C03: HAWB "SEOUL PRECISION METROLOGY CO., LTD" vs CI "SEOUL PRECISION METROLOGY CO., LTD." → 둘 다 "... CO LTD" → 같은 주체(오류 아님)
- 상호 본체(예: METROLOGY vs METROLOGIES)가 다르면 이 카드로는 같아지지 않는다. 의도된 동작이다.
