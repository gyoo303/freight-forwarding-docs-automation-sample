# 중량

## DK-WT-001 HBL과 P/L 총중량 차이 5% 초과 시 사전 확인

```yaml
id: DK-WT-001
title: HBL과 P/L 총중량 차이 5% 초과 시 사전 확인
type: check
status: active
relation_to_law: STRICTER
refines: [R-WT-01]
scope:
  mode: [SEA, AIR]
when: "weight_diff_ratio(transport_doc.gross_kg, packing_list.gross_kg) > 0.05"
then:
  severity: WARN
  message: "HBL/P/L 총중량 차이가 5%를 넘습니다. 적하목록 제출 전에 해외 파트너에 실제 중량을 확인하세요."
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: (예시) 사내 회의 결정. 정정신청 사례 검토
```

법정 정정생략 기준은 포장단위 물품 중량 과부족 10% 이내다(고시 제13조제1항제4호, 제26조제1항제3호). 10%를 넘으면 법정 규칙 R-WT-01이 ERROR로 잡는다.

사내 기준은 그보다 엄격하게 5%부터 파트너에 먼저 확인한다. 입항 후 하선 결과에서 10%를 넘는 것으로 드러나면 정정신청이 필요해지므로, 5~10% 구간에서 미리 확인해 두면 정정 부담을 줄일 수 있다.

- 5% 이하: 카드 미적용
- 5% 초과 ~ 10% 이하: 이 카드가 WARN
- 10% 초과: R-WT-01 ERROR + 이 카드 WARN 둘 다 표시
