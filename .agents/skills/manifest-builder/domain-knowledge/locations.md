# 장소(항구·공항) 표기

적하목록의 적재항·양륙항 칸은 해상은 UN/LOCODE, 항공은 IATA 공항 코드로 적는다. 서류에 이름만 적혀 있으면 프로그램이 공식 목록(`reference_data/codes/locations_unlocode.csv`, `airports.csv`)에서 **이름 + 나라 + 종류로 하나로 정해질 때만** 코드로 바꾼다. 하나로 정해지지 않는 이름, 공식 목록과 업계 관행이 다른 코드만 아래 카드로 적는다.

- 카드에 적은 표기는 띄어쓰기·기호·대소문자, `PORT`·`TERMINAL`·`AIRPORT` 같은 단어를 무시하고 비교한다(`SHANGHAI PORT` = `Shanghai`).
- 서류에 나라가 함께 적혀 있는데 카드 코드의 나라와 다르면 카드를 쓰지 않고 확인 불가로 둔다.
- `scope.mode`는 `SEA` 또는 `AIR` 하나만 쓴다. 코드는 공식 목록에 있어야 한다(없으면 `manifest check` 실패).
- 비슷한 이름(오타 등)은 카드로도 자동 변환하지 않는다. 자주 나오는 오타는 표기를 그대로 카드에 추가한다.

## DK-LOC-001 상하이·닝보 해상 건은 B/L 관행 코드 사용

```yaml
id: DK-LOC-001
title: 상하이·닝보 해상 건은 B/L 관행 코드 사용
type: alias
status: active
relation_to_law: SUPPLEMENT
refines: []
scope:
  mode: [SEA]
data:
  target: location_code
  map:
    CNSHA: [SHANGHAI]
    CNNGB: [NINGBO]
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: 샘플 C01·C04 B/L 표기, UN/LOCODE 2025-1 대조(D-2026-12-10-32). 실무 확인 대기
```

UN/LOCODE 2025-1에서 CNSHA는 상하이 훙차오 공항, CNNGB는 닝보 리서 공항이다(항만 기능 없음). 항만 코드는 상하이 CNSGH·CNSHG, 닝보 CNNBO·CNNBG로 여럿이라 이름만으로는 하나로 정해지지 않는다. 선사·포워더 B/L은 CNSHA·CNNGB를 항만으로 관행 사용하므로 그대로 따른다. 서류에 `CNSHA`가 코드로 직접 적힌 경우에도 이 카드가 있어야 항만으로 인정된다.

기한 판정은 적재항의 나라(CN)만 쓰므로 어느 코드를 고르든 결과가 같다. 적하목록 적재항 칸에 실제로 어떤 코드를 적는지는 실무자 확인 목록에 있다.

## DK-LOC-002 프랑크푸르트 이름 표기 → FRA (항공)

```yaml
id: DK-LOC-002
title: 프랑크푸르트 이름 표기 → FRA (항공)
type: alias
status: active
relation_to_law: SUPPLEMENT
refines: []
scope:
  mode: [AIR]
data:
  target: location_code
  map:
    FRA: [FRANKFURT AM MAIN, FRANKFURT/MAIN, FRANKFURT MAIN, FRANKFURT RHEIN-MAIN]
author: (예시) 수입팀 실무 담당자
approved_by: (예시) 수입팀장
approved_at: 2026-12-10
effective_from: 2026-12-10
effective_to: null
source: 항공 서류 표기 예시(D-2026-12-10-32)
```

공항 목록의 이름은 `Frankfurt Airport`라서 `FRANKFURT`는 목록에서 바로 찾지만 `FRANKFURT AM MAIN`처럼 도시 정식 이름으로 적으면 찾지 못한다. 같은 도시의 프랑크푸르트-하 공항(HHN)은 별도 공항이므로 이 카드에 넣지 않는다.
