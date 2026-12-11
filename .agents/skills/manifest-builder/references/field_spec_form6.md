<!-- 자동 생성 파일: 손으로 고치지 말 것. 원본 `reference_data/legal/manifest_field_specs.yaml` FORM6 → `uv run python -m manifest_builder.skill_refs` -->


# 별지 제6호서식 하우스적재화물목록(항공입항) 칸 요약

근거: 별지 제6호 기재요령 기재요령 전체. TYPE은 A 영문, N 숫자, AN 영숫자, `..`은 가변 길이(최대 SIZE). 값이 오는 곳이 '서류'인 칸만 서류에서 읽고, 나머지는 계산·설정·사람 입력이다.

| 번호 | 칸 | 키 | TYPE | SIZE | 필수 | 값이 오는 곳 | 비고 |
|---|---|---|---|---|---|---|---|
| 1 | 적재화물목록관리번호 | `mrn` | AN | 11 | 필수 | shipment.yaml·선사 |  |
| 2 | 항공사명(부호) | `carrier_code` | AN.. | 2 | 필수 | 서류에서 계산 |  |
| 3 | 국내화물운송주선업자 상호 | `forwarder_name` | AN.. | 25 | 필수 | 회사 설정 |  |
| 3 | 국내화물운송주선업자 부호 | `forwarder_code` | AN | 4 | 필수 | 회사 설정 |  |
| 4 | 항공편명 | `flight_no` | AN.. | 7 | 필수 | 서류 |  |
| 5 | 도착항 입항일자 | `arrival_date` | N | 6 | 필수 | shipment.yaml·선사 | 날짜 YYMMDD |
| 6 | Master AWB 일련번호 | `msn` | N | 4 | 필수 | shipment.yaml·선사 |  |
| 7 | House AWB 일련번호 | `hsn` | N | 4 | 필수 | 자동 부여 |  |
| 8 | 화물구분 | `cargo_class` | A | 1 | 필수 | 서류에서 계산 |  |
| 9 | 항공화물운송장 번호 | `house_no` | AN.. | 20 | 필수 | 서류 | 서류 값 미리 검사(`house_no`) |
| 10 | 전자상거래 | `ecommerce` | AN | 1 | 조건부 | 비워 둠 |  |
| 11 | 화물고유식별번호 | `ucr` | AN.. | 35 | 조건부 | 비워 둠 |  |
| 12 | 송하인 상호 | `shipper_name` | AN.. | 35 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002); 서류 값 미리 검사(`shipper_name`) |
| 12 | 송하인 주소 | `shipper_address` | AN.. | 105 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002) |
| 12 | 송하인 전화번호 | `shipper_phone` | AN.. | 25 | 조건부 | 서류 |  |
| 13 | 수하인 상호 | `consignee_name` | AN.. | 35 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002); 서류 값 미리 검사(`consignee_name`) |
| 13 | 수하인 주소 | `consignee_address` | AN.. | 105 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002) |
| 13 | 수하인 전화번호 | `consignee_phone` | AN.. | 25 | 조건부 | 서류 |  |
| 13 | 통지처 상호 | `notify_name` | AN.. | 35 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002) |
| 13 | 통지처 주소 | `notify_address` | AN.. | 105 | 조건부 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002) |
| 14 | 품명 | `description` | AN.. | 200 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002); 서류 값 미리 검사(`description`) |
| 14 | HS6단위 | `hs6` | AN | 6 | 조건부 | 서류에서 계산 |  |
| 15 | 포장개수 | `packages` | N.. | 8 | 필수 | 서류 | 서류 값 미리 검사(`packages`) |
| 16 | 총중량(kg) | `gross_kg` | N.. | 11 | 필수 | 서류 | 소수 3자리; 서류 값 미리 검사(`gross_kg`) |
| 17 | 적재항 출발일자 | `loaded_on` | N | 6 | 필수 | 서류 | 날짜 YYMMDD; 서류 값 미리 검사(`loaded_on`) |
