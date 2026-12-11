<!-- 자동 생성 파일: 손으로 고치지 말 것. 원본 `src/manifest_builder/rules/catalog.yaml` → `uv run python -m manifest_builder.skill_refs` -->


# 법정 규칙 대응표

판단 규칙과 근거 조항. 규칙 하나 = 판단 함수 하나(`rules/*.py`의 `@implements`). 심각도: ERROR 제출 전 반드시 해결, WARN 확인 권장, INFO 참고.

## 근거 문서

| ID | 종류 | 제목 |
|---|---|---|
| `KCS-2026-53` | NOTICE | 보세화물 입출항 하선 하기 및 적재에 관한 고시 (관세청고시 제2026-53호, 시행 2026-08-28) |
| `KCS-2026-53-ANNEX1` | ANNEX | 같은 고시 별표 1(적재화물목록 작성 일반사항) |
| `KCS-2026-53-FORM1` | FORM_GUIDE | 같은 고시 별지 제1호서식 기재요령(마스터 적재화물목록) |
| `KCS-2026-53-FORM2` | FORM_GUIDE | 같은 고시 별지 제2호서식 기재요령(해상 혼재화물적재화물목록) |
| `KCS-2026-53-FORM6` | FORM_GUIDE | 같은 고시 별지 제6호서식 기재요령(항공 혼재화물적재화물목록) |
| `ISO-6346` | STANDARD | ISO 6346 Freight containers - Coding, identification and marking(체크디짓 계산) |
| `IATA-RES600A` | STANDARD | IATA Resolution 600a Air Waybill(MAWB 일련번호 mod 7 체크디짓) |

## 규칙 13개

| 규칙 | 내용 | 운송 | 심각도 | 근거 | 근거 상태 | 상태 | 담당 |
|---|---|---|---|---|---|---|---|
| `R-CORR-01` | 적하목록 정정신청 기한 | SEA·AIR | INFO | 고시 제12조제3항<br>고시 제25조제3항 | 조항 확인 | ACTIVE | 미정 |
| `R-DESC-01` | 품명은 실제 물품을 식별할 수 있게(광의어·상표명·부지약관만 기재 금지) | SEA·AIR | WARN | 고시 별표1 일반사항 6<br>별지 제1호 기재요령 항목 '품명' | 조항 확인 | ACTIVE | 미정 |
| `R-DL-AIR-01` | 항공 적하목록 제출 기한(근거리 지역 구분) | AIR | WARN | 고시 제21조제1항 | 조항 확인 | ACTIVE | 미정 |
| `R-DL-SEA-01` | 해상 적하목록 제출 기한(근거리 지역 구분) | SEA | WARN | 고시 제8조제1항 | 조항 확인 | ACTIVE | 미정 |
| `R-ID-AWB-01` | MAWB 번호 체크디짓(일련번호 7자리 mod 7) | AIR | ERROR | IATA Res. 600a awb-check-digit | 국제 표준만(법정 의무 아님) | ACTIVE | 미정 |
| `R-ID-CNTR-01` | 컨테이너 번호 체크디짓(ISO 6346) | SEA | ERROR | ISO 6346 check-digit<br>별지 제1호 기재요령 항목 '컨테이너번호' | 국제 표준만(법정 의무 아님) | ACTIVE | 미정 |
| `R-META-01` | 판단에 쓴 고시가 현행인지(고시번호·시행일·스냅샷 해시) | SEA·AIR | ERROR | 고시 기본정보 | 조항 확인 | ACTIVE | 미정 |
| `R-PARTY-01` | 서류 간 당사자(송하인·수하인·통지처) 일치 | SEA·AIR | WARN | 고시 제49조제3항<br>별지 제2호 기재요령 항목 '수하인'<br>별지 제2호 기재요령 항목 '통지처'<br>별지 제2호 기재요령 항목 '송하인'<br>별지 제6호 기재요령 항목 '수하인'<br>별지 제6호 기재요령 항목 '송하인' | 조항 확인 | ACTIVE | 미정 |
| `R-PKG-01` | 운송서류·P/L·화인의 포장개수 일치 | SEA·AIR | ERROR | 고시 제5조제1호<br>고시 제49조제3항<br>별지 제1호 기재요령 항목 '포장개수'<br>별지 제2호 기재요령 항목 '포장개수' | 조항 확인 | ACTIVE | 미정 |
| `R-PKG-02` | 적하목록 포장단위 선택(2종 이상이면 총중량이 많은 쪽, 관세청 포장종류 부호) | SEA | WARN | 별지 제1호 기재요령 항목 '포장개수'<br>별지 제2호 기재요령 항목 '포장개수' | 조항 확인 | ACTIVE | 미정 |
| `R-SGC-01` | 특수화물코드 도출(위험물 IMDG, 검역 QA/QP, 보냉 RF, 해당 없음 NO) | SEA | ERROR | 별지 제1호 기재요령 항목 '특수화물코드' | 조항 확인 | ACTIVE | 미정 |
| `R-SPEC-01` | 별지 서식 항목의 필수 여부·TYPE·SIZE | SEA·AIR | ERROR | 고시 별표1 일반사항 4(작성기준 설명)<br>별지 제2호 기재요령 기재요령 전체<br>별지 제6호 기재요령 기재요령 전체 | 조항 확인 | ACTIVE | 미정 |
| `R-WT-01` | 포장단위 물품 중량 과부족 10% 초과(정정생략 범위 밖) | SEA·AIR | ERROR | 고시 제13조제1항제4호<br>고시 제26조제1항제3호 | 조항 확인 | ACTIVE | 미정 |

## 판단 정책 메모

- `R-DL-AIR-01`: 환적 건(TRANSSHIPPED_AT 있음)은 원래 적재항(B/L Port of Loading) 기준으로 기한을 계산하고, "환적 건, 기한 기준 항구 확인 필요" INFO를 함께 낸다. 원문에 환적 건의 기준 항구 규정이 없음(D-2026-12-10-20)
- `R-DL-SEA-01`: 환적 건(TRANSSHIPPED_AT 있음)은 원래 적재항(B/L Port of Loading) 기준으로 기한을 계산하고, "환적 건, 기한 기준 항구 확인 필요" INFO를 함께 낸다. 원문에 환적 건의 기준 항구 규정이 없음(D-2026-12-10-20)
- `R-PARTY-01`: 근거는 제49조제3항(적재물품과 부합되게 작성)과 서식의 수하인·송하인·통지처 칸뿐이다. 일치 의무를 직접 정한 조항은 없다(D-2026-12-10-08)
- `R-PARTY-01`: 수하인이 지시식("TO ORDER", "TO ORDER OF ...")이면 WARN. 서류 간 수하인이 달라 보이는 게 정상일 수 있지만, 사람이 잘못 적었을 가능성도 열어 둔다. 통지처가 비어 있으면 함께 알린다(별지 제2호 기재요령, D-2026-12-10-10)

## 법정 규칙이 아닌 장치로 답하는 질문

- CQ10: FieldValue·Evidence(SUPPORTED_BY)
- CQ13: Finding 심각도 집계 + 근거 충족 여부(ApproveManifest 조건)
- CQ14: DomainKnowledge(CITES_KNOWLEDGE)
- CQ15: ExtractionAttempt(HAS_ATTEMPT)
