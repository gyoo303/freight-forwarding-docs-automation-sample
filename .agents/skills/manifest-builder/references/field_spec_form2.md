<!-- 자동 생성 파일: 손으로 고치지 말 것. 원본 `reference_data/legal/manifest_field_specs.yaml` FORM2 → `uv run python -m manifest_builder.skill_refs` -->


# 별지 제2호서식 하우스적재화물목록(해상입항) 칸 요약

근거: 별지 제2호 기재요령 기재요령 전체. TYPE은 A 영문, N 숫자, AN 영숫자, `..`은 가변 길이(최대 SIZE). 값이 오는 곳이 '서류'인 칸만 서류에서 읽고, 나머지는 계산·설정·사람 입력이다.

| 번호 | 칸 | 키 | TYPE | SIZE | 필수 | 값이 오는 곳 | 비고 |
|---|---|---|---|---|---|---|---|
| 1 | 적재화물목록관리번호 | `mrn` | AN | 11 | 필수 | shipment.yaml·선사 |  |
| 2 | 선박회사명(부호) | `carrier_code` | AN | 4 | 필수 | shipment.yaml·선사 |  |
| 3 | 국내화물운송주선업자 상호 | `forwarder_name` | AN.. | 25 | 필수 | 회사 설정 |  |
| 3 | 국내화물운송주선업자 부호 | `forwarder_code` | AN | 4 | 조건부 | 회사 설정 |  |
| 4 | 선박명 | `vessel_name` | AN.. | 30 | 필수 | 서류 |  |
| 5 | 도착항 입항일자 | `arrival_date` | N | 6 | 필수 | shipment.yaml·선사 | 날짜 YYMMDD |
| 6 | Master B/L 일련번호 | `msn` | N | 4 | 필수 | shipment.yaml·선사 |  |
| 7 | House B/L 일련번호 | `hsn` | N | 4 | 필수 | 자동 부여 |  |
| 8 | 화물구분 | `cargo_class` | A | 1 | 필수 | 서류에서 계산 |  |
| 8 | 화물속성 | `cargo_attr` | N | 1 | 조건부 | 비워 둠 |  |
| 9 | 선하증권번호 | `house_no` | AN.. | 20 | 필수 | 서류 | 표 SIZE 16, 본문 20; 서류 값 미리 검사(`house_no`) |
| 10 | 전자상거래 | `ecommerce` | AN | 1 | 조건부 | 비워 둠 |  |
| 11 | 화물고유식별번호 | `ucr` | AN.. | 35 | 조건부 | 비워 둠 |  |
| 12 | 수하인 상호 | `consignee_name` | AN.. | 35 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002); 서류 값 미리 검사(`consignee_name`) |
| 12 | 수하인 주소 | `consignee_address` | AN.. | 105 | 조건부 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002) |
| 12 | 수하인 전화번호 | `consignee_phone` | AN.. | 25 | 조건부 | 서류 |  |
| 12 | 수하인 사업자등록번호 | `consignee_brn` | AN | 10 | 조건부 | 비워 둠 |  |
| 12 | 통지처 상호 | `notify_name` | AN.. | 35 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002); 서류 값 미리 검사(`notify_name`) |
| 12 | 통지처 주소 | `notify_address` | AN.. | 105 | 조건부 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002) |
| 12 | 통지처 전화번호 | `notify_phone` | AN.. | 25 | 조건부 | 서류 |  |
| 12 | 송하인 상호 | `shipper_name` | AN.. | 35 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002); 서류 값 미리 검사(`shipper_name`) |
| 12 | 송하인 주소 | `shipper_address` | AN.. | 105 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002) |
| 12 | 송하인 전화번호 | `shipper_phone` | AN.. | 25 | 조건부 | 서류 |  |
| 13 | 컨테이너번호 | `container_no` | AN.. | 11 | 조건부 | 서류 | 컨테이너마다 |
| 13 | 컨테이너 규격 | `container_type` | AN | 4 | 조건부 | 서류 | 컨테이너마다 |
| 13 | 봉인번호 | `seal_no` | AN.. | 10 | 조건부 | 서류 | 컨테이너마다 |
| 14 | 품명 | `description` | AN.. | 200 | 필수 | 서류 | 넘치면 줄여 쓰기(DK-PTY-002); 서류 값 미리 검사(`description`) |
| 14 | HS6단위 | `hs6` | AN | 6 | 조건부 | 서류에서 계산 |  |
| 15 | 포장개수 | `packages` | N.. | 8 | 필수 | 서류 | 서류 값 미리 검사(`packages`) |
| 15 | 포장종류 | `package_code` | A | 2 | 필수 | 서류에서 계산 |  |
| 16 | 총중량(kgs) | `gross_kg` | N.. | 14 | 필수 | 서류 | 소수 3자리; 서류 값 미리 검사(`gross_kg`) |
| 16 | 총용적(CBM) | `measurement_cbm` | N.. | 12 | 필수 | 서류 | 소수 3자리 |
| 17 | 특수화물코드 | `special_goods_code` | AN.. | 4 | 필수 | 서류에서 계산 | 서류 값 미리 검사(`special_goods_code`) |
| 18 | 적재항 출항일자 | `loaded_on` | N | 6 | 필수 | 서류 | 날짜 YYMMDD; 서류 값 미리 검사(`loaded_on`) |
| 19 | 공동혼재화물 | `coload_code` | AN | 4 | 조건부 | 비워 둠 |  |
