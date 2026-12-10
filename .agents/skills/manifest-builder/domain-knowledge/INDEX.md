# 사내 도메인 지식 (지식 카드) 목록

이 폴더는 현업이 직접 쓰고 고치는 사내 지식이다. `manifest-builder` 스킬은 실행할 때마다 이 폴더 전체를 컴파일해서 적용하며, 규격 오류가 있으면 실행하지 않는다.

## 적용 원칙

1. **법령이 먼저다.** 카드는 법정 규칙(R-*)보다 엄격하게 하거나 법에 없는 사내 기준을 더할 수만 있다. 법정 판단을 완화하거나 지우는 카드는 컴파일 단계에서 거부된다.
2. **카드도 근거다.** 카드로 생긴 판단은 리포트에 카드 ID, 작성자, 승인자와 함께 표시된다.
3. **사람만 활성화한다.** 에이전트는 `_drafts/`에 초안만 만들 수 있고, `experimental`·`active` 전환은 카드 Owner가 한다.
4. **note 카드는 판단에 쓰지 않는다.** 리포트 "담당자 참고"와 설명에만 쓴다.

## 에이전트가 지켜야 할 것

- 실행 전에 이 파일을 읽고, 실행 결과를 설명할 때 적용된 카드와 해당 `note` 카드를 함께 전달한다.
- 카드와 법령이 충돌해 보이면 법령을 따르고, 충돌을 사용자에게 보고한다.
- 카드를 임의로 수정하거나 상태를 바꾸지 않는다.

## 카드 목록

| ID | 제목 | type | status | 보강 규칙 | 파일 | 샘플 |
|---|---|---|---|---|---|---|
| DK-WT-001 | HBL과 P/L 총중량 차이 5% 초과 시 사전 확인 | check | active | R-WT-01 | weight.md | C01 |
| DK-PKG-001 | 카톤·크레이트 표기 → 포장종류 부호 | alias | active | R-PKG-02 | packaging.md | C01, C03, C04, C05 |
| DK-PKG-002 | 팔레트 표기 매핑 (미정) | alias | draft | R-PKG-02 | packaging.md | - |
| DK-PKG-003 | WOODEN CASE 표기 → CS (시험 적용) | alias | experimental | R-PKG-02 | packaging.md | C02 |
| DK-DESC-001 | 품명 광의어 목록 | vocabulary | active | R-DESC-01 | description.md | (DK-DESC-002에서 사용) |
| DK-DESC-002 | 품명 첫 줄이 광의어뿐이면 경고 | check | active | R-DESC-01 | description.md | C04 |
| DK-DG-001 | 리튬배터리 품목인데 운송서류에 위험물 표기 없음 | check | active | R-SGC-01 | dangerous_goods.md | C04 |
| DK-DG-002 | 위험물 건은 수입팀장 승인 + 서류 확인 필수 | policy | active | - | dangerous_goods.md | C04 |
| DK-PTY-001 | 법인격 표기 통일 | alias | active | R-PARTY-01 | parties.md | C03 |
| DK-PTY-002 | 상호·주소 줄여 쓰기 약어표 | alias | active | R-SPEC-01 | parties.md | C04, C05(적하목록 출력) |
| DK-PRT-001 | MINGHAI 양식 A 읽는 위치 | parser_hint | experimental | - | partners.md | C01, C04 |
| DK-PRT-002 | ELBE LCL 포장수량 불일치 시 분할선적 먼저 확인 | note | active | R-PKG-01 | partners.md | C02 |
| DK-RGN-001 | 베트남 등 동남아 해상 입항은 일반 지역으로 처리 | note | active | R-DL-SEA-01 | region.md | C05 |
| DK-LOC-001 | 상하이·닝보 해상 건은 B/L 관행 코드 사용 | alias | active | - | locations.md | C01, C04 |
| DK-LOC-002 | 프랑크푸르트 이름 표기 → FRA (항공) | alias | active | - | locations.md | - (C03은 서류에 코드가 있어 미적용) |

파일명이 `_`로 시작하는 파일(`_SCHEMA.md` 등)은 컴파일 대상이 아니다. `_drafts/`의 카드는 draft로만 읽는다.

작성자·승인자 이름은 예시 값이다. 실제 도입 시 회사 담당자로 바꾼다. 승인자가 `(예시)`인 카드는 `manifest check`가 경고로 알려 준다.

카드 검사는 `uv run manifest check`로 한다. 규격 오류가 있으면 카드 ID·파일·줄 번호가 출력되고 실패한다.

## 카드 추가·수정

작성 규격과 체크리스트는 [`_SCHEMA.md`](_SCHEMA.md)에 있다. 새 카드를 만들면 이 표에도 한 줄 추가한다.
