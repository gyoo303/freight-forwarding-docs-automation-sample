# 위험물

특수화물코드: 위험물품이면 IMDG 위험물 코드, 동물검역 QA, 식물검역 QP, 보온/보냉 RF, 해당 없으면 NO(별지 제1호서식 기재요령 "특수화물코드", 하우스 서식도 이를 따름). 법정 규칙 R-SGC-01이 코드를 도출하고, 아래 카드는 위험물 누락을 더 빨리, 더 엄격하게 잡기 위한 사내 기준이다.

## DK-DG-001 리튬배터리 품목인데 운송서류에 위험물 표기 없음

```yaml
id: DK-DG-001
title: 리튬배터리 품목인데 운송서류에 위험물 표기 없음
type: check
status: active
relation_to_law: STRICTER
refines: [R-SGC-01]
scope: {}
when: "any_line(hs_startswith(line.hs_code, [\"8507.60\"]) or contains_any(line.description, [\"LITHIUM\", \"UN3480\", \"UN3481\", \"UN3090\", \"UN3091\"])) and not transport_doc.dg_declared"
then:
  severity: ERROR
  message: "CI/P/L에 리튬배터리(UN3480 등)가 있는데 운송서류 품명란에 위험물 표기가 없습니다. 파트너에 DG 신고 여부와 정정 B/L을 요청하고, 특수화물코드를 확인하세요."
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: (예시) 사내 사고 사례. 리튬배터리 미신고 건
```

화인(Marks)에만 UN번호가 찍혀 있고 품명란에 위험물 표기가 없으면 "표기 없음"으로 본다(샘플 C04). 화인은 선사 위험물 신고를 대신하지 않는다.

HS 8507.60(리튬이온 축전지)은 품명이 모호해도 잡히도록 HS 기준을 같이 쓴다. 충전기(8504.40)처럼 배터리가 들어 있지 않은 품목은 대상이 아니다.

## DK-DG-002 위험물 건은 수입팀장 승인 + 서류 확인 필수

```yaml
id: DK-DG-002
title: 위험물 건은 수입팀장 승인 + 서류 확인 필수
type: policy
status: active
relation_to_law: SUPPLEMENT
refines: []
scope: {}
when: "transport_doc.dg_declared or any_line(contains_any(line.description, [\"UN3480\", \"UN3481\", \"UN3090\", \"UN3091\", \"CLASS 9\", \"IMDG\"]))"
then:
  require_role: IMPORT_TEAM_LEAD
  require_checklist:
    - "SDS(MSDS) 수령 확인"
    - "리튬배터리면 UN38.3 시험요약서 수령 확인"
    - "선사 DG 신고(Master 기준) 접수 확인"
  message: "위험물 건은 수입팀장 승인과 체크리스트 확인 후에만 승인할 수 있습니다."
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: (예시) 사내 위험물 취급 지침
```

판단이 아니라 승인 절차에 관한 카드다. 조건에 맞는 건은 `ApproveManifest`를 실행할 때 승인자 역할이 수입팀장인지, 체크리스트가 모두 체크됐는지를 시스템이 확인한다.
