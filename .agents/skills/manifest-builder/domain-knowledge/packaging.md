# 포장단위

적하목록 포장개수란에는 관세청 통계부호표의 포장종류 부호(2자리)를 적는다(별지 제2호서식 기재요령 "포장개수"). 부호 목록은 `reference_data/codes/package_types.csv`(34개). 아래 카드는 서류에 흔히 나오는 영문 표기를 그 부호로 옮기는 사내 매핑이다.

## DK-PKG-001 카톤·크레이트 표기 → 포장종류 부호

```yaml
id: DK-PKG-001
title: 카톤·크레이트 표기 → 포장종류 부호
type: alias
status: active
relation_to_law: SUPPLEMENT
refines: [R-PKG-02]
scope: {}
data:
  target: package_type_code
  map:
    CT: [CT, CTN, CTNS, CARTON, CARTONS]
    CR: [CRATE, CRATES]
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: 관세청 포장종류코드 설명(CT = 판지로 만든 상자, CR = Wooden Box·Wooden Case 대체 용기)
```

카톤은 판지 상자라 CT로 확정한다. CRATE는 부호 설명이 "Wooden Box, Wooden Case 대체 용기"여서 CR로 매핑한다.

## DK-PKG-003 WOODEN CASE 표기 → CS (시험 적용)

```yaml
id: DK-PKG-003
title: WOODEN CASE 표기 → CS (시험 적용)
type: alias
status: experimental
relation_to_law: SUPPLEMENT
refines: [R-PKG-02]
scope: {}
data:
  target: package_type_code
  map:
    CS: [CASE, CASES, WOODEN CASE, WOODEN CASES]
author: (예시) 수입팀 실무 담당자
approved_by: null
approved_at: null
effective_from: 2026-12-10
effective_to: null
source: 관세청 포장종류코드 설명(CS = 그릇, 상자, 케이스). CR 설명에도 Wooden Case가 언급되어 확인 필요
```

나무 케이스를 CS(케이스)로 볼지 CR(나무상자 대체 용기)로 볼지 부호 설명만으로는 갈린다. 실무자 확인 전까지 experimental로 두며, 적용 결과는 INFO로만 표시된다. 확인되면 map을 고치고 active로 올린다.

## DK-PKG-002 팔레트 표기 매핑 (미정)

```yaml
id: DK-PKG-002
title: 팔레트 표기 매핑 (미정)
type: alias
status: draft
relation_to_law: SUPPLEMENT
refines: [R-PKG-02]
scope: {}
data:
  target: package_type_code
  map: {}            # 미정. 후보: GT(기타 개수를 헤아릴 수 있는 물품) 또는 팔레트 위 내포장 단위로 기재
author: (예시) 설계 담당
approved_by: null
approved_at: null
effective_from: null
effective_to: null
source: 설계 계획서 5장 "팔레트 포장단위 매핑"
```

관세청 포장종류코드 34건에 팔레트(PALLET, PLT) 부호가 없다. 팔레트로 표기된 서류가 오면 지금은 매핑되지 않아 사람 확인 대상이 된다. 실무 관행이 정해지면 이 카드만 채우면 된다.
