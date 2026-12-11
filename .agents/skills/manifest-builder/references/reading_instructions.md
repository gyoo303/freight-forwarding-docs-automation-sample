# 서류 판독 지침 (버전 1)

스킬 실행 에이전트가 스캔본이나 처음 보는 양식의 서류 1장을 읽어 값을 옮겨 적을 때 따르는 지침이다.
`manifest`는 이 지침 버전(`READING_VERSION = 1`, `src/manifest_builder/extract/reading.py`)과 같은 판독만 받는다. 지침을 바꾸면 버전을 올린다.

## 규칙(반드시)
1. **서류 1장만** 본다. 같은 건의 다른 서류(B/L, CI, P/L)를 함께 보거나 떠올려 값을 맞추지 않는다. 서류 사이의 차이는 프로그램이 찾는다.
2. 이미지에 **보이는 그대로** 옮겨 적는다. 철자·숫자·구두점(쉼표, 마침표, 하이픈, 따옴표)·대소문자를 고치지 않는다. 오타나 틀린 번호처럼 보여도 그대로 둔다.
3. 추측하거나 계산해서 채우지 않는다. 다른 칸 값으로 보충하지 않는다(예: 합계를 품목에서 계산하지 않음).
4. 값에 칸 라벨은 넣지 않는다(예: `TEL: +82-2-542-0000` → `+82-2-542-0000`, `SEAL VN5518374` → `VN5518374`). 값 자체에 붙은 통화·단위는 각각 해당 키에 나눠 적는다.
5. 수량·중량 칸에는 **숫자만**, 단위는 `*_unit` 키에 적는다. 한 칸에 단위가 여러 개면(예: `8 SETS / 120 PCS`) 숫자 키와 단위 키에 같은 순서로 줄을 나눠 적는다(`"8\n120"`, `"SETS\nPCS"`).
6. 글자가 흐리거나 확실하지 않으면 `"status": "UNREADABLE"`로 두고 `text`에는 보이는 부분만(모르는 글자는 `?`). 확실하지 않은 값을 READ로 내지 않는다.
7. 서류에 그 항목이 없으면 `"status": "NOT_ON_DOC"`, `text`는 빈 문자열.
8. 값마다 위치 `bbox`: 페이지 전체 기준 0~1000 정규화 좌표 `[왼쪽, 위, 오른쪽, 아래]`. 값 글자만 감싼다(라벨 제외). 여러 줄 값은 전체를 감싼다.
9. 결과는 JSON 하나. 설명 문장은 JSON 밖에 쓰지 않는다.

## 값 객체
`{"text": "...", "status": "READ" | "UNREADABLE" | "NOT_ON_DOC", "bbox": [x0, y0, x1, y1]}`
여러 줄 값은 줄을 `\n`으로 잇는다.

## JSON 구조
```
{
  "doc_type": "BILL_OF_LADING" | "AIR_WAYBILL" | "COMMERCIAL_INVOICE" | "PACKING_LIST" | "OTHER",
  "title_text": 값 객체(서류 제목 문구),
  "fields": { 항목키: 값 객체, ... },
  "items": [ { 항목키: 값 객체, ... } ],        # 품목 표의 행(CI·P/L). 없으면 []
  "containers": [ { "container_no": 값, "seal_no": 값, "size_type": 값 } ],   # 없으면 []
  "reader_notes": "읽기 어려웠던 곳 메모(짧게)"
}
```
아래 목록의 키는 모두 넣는다(없으면 NOT_ON_DOC).

## 서류 종류별 키
- BILL_OF_LADING: bl_no, master_bl_no, issuer_name(B/L을 발행한 회사 상호), shipper_name, shipper_address, shipper_phone, consignee_name, consignee_address, consignee_phone, notify_party(상호 또는 SAME AS … 문구), notify_address, notify_phone, vessel_voyage, place_of_receipt, port_of_loading, port_of_discharge, place_of_delivery, type_of_move, transshipment, on_board_date, packages_count, packages_unit, goods_description(품명 칸 전체 줄), gross_weight, gross_weight_unit, measurement, measurement_unit, marks, issue_place, issue_date
- AIR_WAYBILL: awb_no(맨 위 운송장 번호 줄), hawb_no, mawb_no, issuer_name(발행 대리점 상호), shipper_name, shipper_address, shipper_phone, consignee_name, consignee_address, consignee_phone, notify_party, airport_of_departure, airport_of_destination, routing, flight_date(편명/날짜 칸 그대로), packages_count, gross_weight, gross_weight_unit, chargeable_weight, goods_description(품명 칸 전체 줄), issue_date, issue_place
- COMMERCIAL_INVOICE: invoice_no, invoice_date, shipper_name, consignee_name, notify_party, marks, terms_of_delivery, country_of_origin, vessel, total_quantity, total_quantity_unit, total_amount, total_currency
  - items: description(스타일 줄 포함, HS 줄 제외), hs_code, quantity, quantity_unit, unit_price, currency, amount
- PACKING_LIST: invoice_no, invoice_date, shipper_name, consignee_name, vessel, departure_date, container_no, seal_no, marks, total_quantity, total_quantity_unit, total_packages, total_packages_unit, total_net_weight, total_gross_weight, total_measurement
  - items: description, pkg_no, quantity, quantity_unit, packages, packages_unit, net_weight, gross_weight, measurement
