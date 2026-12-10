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

## DK-PTY-002 상호·주소 줄여 쓰기 약어표

```yaml
id: DK-PTY-002
title: 상호·주소 줄여 쓰기 약어표
type: alias
status: active
relation_to_law: SUPPLEMENT
refines: [R-SPEC-01]
scope: {}
data:
  target: name_abbreviation
  map:
    "JSC": ["JOINT STOCK COMPANY"]
    "CO LTD": ["COMPANY LIMITED"]
    "CORP": ["CORPORATION"]
    "INTL": ["INTERNATIONAL"]
    "TECH": ["TECHNOLOGY", "TECHNOLOGIES"]
    "MFG": ["MANUFACTURING"]
    "ENG": ["ENGINEERING"]
    "IND": ["INDUSTRIAL", "INDUSTRIES"]
    "ELEC": ["ELECTRONICS"]
    "LOGIS": ["LOGISTICS"]
    "DIST": ["DISTRICT"]
    "RD": ["ROAD"]
    "ST": ["STREET"]
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: 사내 적하목록 작성 관행(상호 35자, 주소 105자 초과 시)
```

적하목록 상호 칸은 35자, 주소 칸은 105자까지다(별지 제2호·제6호). 서류의 상호가 더 길면 줄여 써야 하는데, 줄이는 방법은 고시에 없다. 그래서 줄이는 순서를 고정한다(D-2026-12-10-42).

1. 마침표·쉼표를 빼고 공백을 하나로 정리
2. 이 표의 약어를 긴 표기부터 하나씩 바꾸고, 칸에 들어가면 멈춘다(필요한 만큼만 줄임)
3. 그래도 넘으면 **잘라내지 않고** "확인 필요"로 넘긴다. 사람이 줄인 값을 정해 입력한다(`manifest confirm`)

- 샘플 C04: NINGBO VOLTRIDE ENERGY TECHNOLOGY CO., LTD.(43자) → 1단계 40자 → TECHNOLOGY → TECH, 34자
- 샘플 C05: SAIGON GARMENT TEXTILE JOINT STOCK COMPANY(42자) → JOINT STOCK COMPANY → JSC, 26자

약어를 추가할 때는 원래 표기보다 짧아야 한다(컴파일러가 검사). 회사 이름 고유 부분(예: VOLTRIDE)은 이 표에 넣지 않는다.
