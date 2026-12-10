# 해외 파트너별 지식

## DK-PRT-001 MINGHAI 양식 A 읽는 위치

```yaml
id: DK-PRT-001
title: MINGHAI 양식 A 읽는 위치
type: parser_hint
status: experimental
relation_to_law: NOTE
refines: []
scope:
  partner_id: [MINGHAI]
data:
  partner_match: ["MINGHAI INTERNATIONAL LOGISTICS"]
  form: A
  fields:
    house_no: { label: "B/L No.", position: "라벨 오른쪽 같은 줄" }
    master_no: { label: "MBL NO.:", position: "라벨 오른쪽 같은 줄" }
    gross_kg: { label: "Gross weight", position: "열 아래 첫 숫자, 다음 줄에 KGS" }
    packages: { label: "Number and kind of packages", position: "열 아래 숫자 + 다음 줄 포장단위" }
    description_head: { label: "Description of goods", position: "열 아래 첫 줄" }
author: (예시) 설계 담당
approved_by: null
approved_at: null
effective_from: 2026-12-10
effective_to: null
source: 샘플 C01·C04 운송서류
```

양식 파서가 위치를 찾지 못할 때 LLM 추출에 함께 전달하는 힌트다. 판단에는 쓰이지 않는다. 이 카드가 바뀌면 추출 스냅샷 키가 바뀌어 해당 파트너 서류는 다시 추출된다.

## DK-PRT-002 ELBE CONSOLIDATION LCL 포장수량 불일치 시 분할선적 먼저 확인

```yaml
id: DK-PRT-002
title: ELBE CONSOLIDATION LCL 포장수량 불일치 시 분할선적 먼저 확인
type: note
status: active
relation_to_law: NOTE
refines: [R-PKG-01]
scope:
  partner_id: [ELBE]
  load_type: [LCL]
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: (예시) 과거 거래 경험
```

이 파트너의 LCL 건은 CFS 적입 마감에 맞추느라 일부 케이스만 먼저 싣고 나머지를 다음 항차로 넘기는 경우가 있다. HBL과 P/L의 포장수량이 다르면 오기로 단정하지 말고, 먼저 분할선적(part shipment) 여부와 잔량 B/L 번호를 문의한다.

note 카드라 판단(Finding)은 바꾸지 않는다. R-PKG-01의 불일치 표시는 그대로 두고, 리포트 "담당자 참고"에 이 문단이 붙는다(샘플 C02).
