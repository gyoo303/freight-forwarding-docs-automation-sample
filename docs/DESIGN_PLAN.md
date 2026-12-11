# 수입 하우스 적하목록 자동 작성·검증 스킬: 구조설계 계획서

- 문서 상태: 구현 1~9단계 완료(5단계는 에이전트 판독, 8단계 OCR은 대체), v1.3 (2026-12-11)
- v1.3 변경(2026-12-11): 구현 9단계. 100회 재현성 시험(3-5, D-68~70), 입력 받기 `manifest intake`(3-1 표, 3-1-7 신설, D-71~73), SKILL.md·참고 문서 자동 생성(D-74·75)·실행 시험(D-76), `docs/MAINTENANCE.md`. 1-2 KPI 표(측정 결과, LLM 재실행 비율 해당 없음), 0장 P3·P7 주석, 3-5, 4-1 파일 구조를 실제와 맞춤, 6장
- v1.2 변경(2026-12-11): 스캔본 OCR을 빼고 에이전트 페이지 판독으로 교체(새 5단계). 3-1 스캔 PDF 행, 3-1-2 머리 설명, 3-1-6 전체, 3-4-1, 5장 근거 매칭 항목, 6장 진행. 결정 D-2026-12-10-59~67(D-51·52·53·56·57·58 대체)
- v1.1 변경(2026-12-10): 구현 8단계(스캔본 OCR 경로). 3-1 스캔 PDF 행 변경(RapidOCR), 3-1-6 신설, 3-1-4·3-4-1 C05 문구 갱신, 5장 근거 매칭 항목 측정 결과, 6장 진행 상태. 결정 D-2026-12-10-51~58
- v1.0 변경(2026-12-10): 구현 7단계(적하목록 칸 값·줄여 쓰기·엑셀·리포트 Markdown/HTML·Action 흐름). 3-4-1 신설, 2-4 ConfirmField 대상을 적하목록 칸으로 확장, 4-1 파일 구조 갱신, 6장 진행 상태. 결정 D-2026-12-10-41~50
- v0.9 변경(2026-12-10): 구현 6단계(법정 규칙 13개 판단 함수, 실행기, 카드 결과 합치기, `manifest run`). 3-2-2 신설, 2-3 제출 기한 경고 기준을 경과조치 기준으로 변경(5장 같이), 6장 진행 상태. 결정 D-2026-12-10-34~40
- v0.8 변경(2026-12-10): 항구·공항 표기 해석(3-1-5 신설). 공항 목록을 국토교통부 세계공항 정보로 교체(ICAO 지원), UN/LOCODE 항만·공항 색인, 도시 코드, 국가명 표, 장소 지식 카드(DK-LOC), `Location.icao_code`·`LOADED_IN_COUNTRY` 추가(2-1, 2-2), 5장 UN/LOCODE 항목 갱신
- v0.7.1 변경(2026-12-10): 두 줄로 접힌 상호 처리(3-1-4)
- v0.7 변경(2026-12-10): 환적항 링크 `TRANSSHIPPED_AT` 추가(2-2), 구현 4단계(텍스트 PDF 양식 파서·근거 검사·정답지 비교·그래프 생성) 결과 3-1-4 신설, 6장 진행 상태
- v0.6 변경(2026-12-10): 구현 3단계(지식 카드 파서·컴파일러·조건식 해석기·적용) 결과 반영. 3-6-4 완화 금지 문장을 `_SCHEMA.md`와 일치하도록 정정, 3-6-7 구현 메모 신설, 1-2 KPI에 "케이스별 적용 카드 일치" 추가, 6장 진행 상태
- v0.5.1 변경(2026-12-10): R-PARTY-01 ERROR → WARN 정정, 지시식 수하인 WARN, 러시아 극동 사람 확인, 특수화물코드 구분자 쉼표(임시). 결정 경위는 `docs/DECISION_LOG.md`(신설)에 시간순 기록
- v0.5 변경(2026-12-10): 구현 2단계(법령 스냅샷·참조 데이터) 결과 반영. 3-2 근거 상태 `STANDARD_ONLY` 추가, 3-2-1 법령 스냅샷 신설, R-PARTY-01 심각도 ERROR 확정(v0.5.1에서 WARN으로 정정), R-SGC-01·R-PKG-02 해상 한정, 규칙 담당자 미정, 5장·6장 갱신
- v0.4 변경(2026-12-10): 구현 1단계(온톨로지 YAML·로더·그래프·규칙 카탈로그) 결과 반영. 2-2에 링크 7개 추가, 3-2 규칙 메타데이터 위치 변경, 6장 진행 상태
- v0.3 변경(2026-12-10): 외부 API와 키 관리(3-1-3), UN/LOCODE subset 확보
- v0.2 변경: (1) LLM 추출 근거 불일치 시 값 단위 1회 재실행(3-1-2), (2) 사내 도메인 지식 카드 체계(3-6). 관련 변경은 0~6장에 반영
- 방법론: 유스케이스 중심 반복 설계(Use-case Driven Iterative Design), 실무 도입 및 설계 4단계 절차
- 온톨로지 패턴: 팔란티어식 운영 온톨로지를 경량화한 "미니 팔란티어" (시맨틱: Object/Link, 키네틱: Function/Action)
- 구현 형태: Aside 프로젝트 스킬(`.agents/skills/manifest-builder/`) + Python 패키지

---

## 0. 설계 원칙 (4단계 전체에 적용)

| # | 원칙 | 구현 방식 |
|---|---|---|
| P1 | **LLM은 읽기만, 판단은 코드가 한다** | LLM/OCR은 서류에서 값을 뽑는 `extract` 단계에만 사용. 공제·기한·일치·형식 판단은 전부 결정론적 Python 함수 |
| P2 | **근거 없는 값·판단 금지** | 모든 필드 값은 `Evidence`(문서·페이지·원문 텍스트)를, 모든 판단(`Finding`)은 근거 출처 3종 중 하나를 반드시 가진다: `LegalSource`(법령·고시·국제표준 조항 원문 스냅샷), `DomainKnowledge`(승인된 사내 지식 카드), `SystemPolicy`(예: 추출 근거 미확인). 없으면 값은 `UNKNOWN`, 판단은 생성 불가 |
| P3 | **100번 실행해도 같은 결과** | (1) 추출 결과는 `문서 SHA-256 + 추출기 버전` 키로 스냅샷 저장 후 재사용, (2) 판단 계층은 순수 함수, (3) 현재 시각 대신 `as_of` 기준일을 입력으로 받음, (4) 금액·중량은 `Decimal`, 출력은 정렬·정규화 후 해시 *(v1.2~: 추출 스냅샷은 판독 파일 `readings/<파일해시>-r<지침버전>`과 양식 파서 결정론으로 대체. v1.3: `manifest repro`로 증명)* |
| P4 | **규칙은 버전이 있는 데이터다** | 규칙마다 근거 조항, 고시 번호, 시행일, 상태(Experimental/Active/Deprecated)를 가진다. 법령 원문이 바뀌면 해당 규칙은 자동 확정 불가로 전환 |
| P5 | **상태 변경은 Action으로만** | 에이전트·사람 모두 정의된 Action으로만 데이터를 바꾸고, 모든 Action은 ActionLog에 append-only로 남는다 |
| P6 | **CQ에 필요 없는 것은 만들지 않는다** | 스키마의 범위는 1단계 역량 질문(CQ)이 결정한다 |
| P7 | **LLM 오류는 한 번 더 기회를 주되, 두 번은 안 믿는다** | 근거 문자열이 원문에 없거나 값과 근거가 어긋나면 해당 값만 1회 재요청. 두 번째도 실패하면 `UNKNOWN`. 시도 이력은 스냅샷에 포함되어 재현성을 해치지 않는다(3-1-2) *(v1.2~: LLM 직접 호출 없음. 판독 형식 오류는 같은 판독자에게 1회만 다시 쓰게 하고, 또 실패하면 사람에게 보고(SKILL.md 3단계). 확실하지 않은 값은 판독자가 UNREADABLE로 답함)* |
| P8 | **법령 > 사내 지식, 사내 지식은 기준 강화만** | 현업 도메인 지식은 사람이 쓰는 마크다운 카드로 관리하고, 스킬 실행 첫 단계에서 반드시 컴파일·적용한다(실패 시 실행 중단). 카드는 검사 추가·심각도 상향·사람 확인 요구만 가능하며 법정 판단을 완화·삭제할 수 없다(3-6) |

---

## 1단계. 유스케이스 스코핑 및 핵심 질문(CQ) 정의

### 1-1. 비즈니스 병목(유스케이스)

> 해외 파트너가 보낸 Pre-alert 서류(House B/L 또는 House AWB, Commercial Invoice, Packing List)를 읽어 **수입 하우스 적재화물목록(적하목록) 입력 데이터**를 만들고, 제출 전에 관련 고시 기준으로 오류·누락·기한을 검증한다.

- 왜 이 업무인가
  - 하우스적재화물목록의 작성책임자는 화물운송주선업자(포워더)다 (보세화물 입출항 하선 하기 및 적재에 관한 고시 제2조제3호나목).
  - 제출 기한이 짧다: 해상은 적재 24시간 전(근거리는 적재항 출항 전), 항공은 입항 4시간 전(근거리는 출항 전) (고시 제8조, 제21조).
  - 틀리면 정정신청(고시 제12조·제25조) 또는 과태료(관세법 제277조) 리스크가 생긴다.
  - 공고의 직무 "해상/항공 수출입서류 시스템 입력"과 정확히 겹친다.

- 범위(In)
  - 수입(입항) 하우스 적하목록: 해상 별지 제2호서식, 항공 별지 제6호서식 항목
  - 입력: PDF(텍스트형, 스캔형) 3종 서류 세트 + 케이스별 `shipment.yaml`(서류에 없는 운항정보: ETA와 그 출처·확인 시각. 3-1-1 참조)
  - 출력: 적하목록 입력용 엑셀/CSV, 검증 리포트(근거 패키지), 실행 추적 로그
- 범위(Out)
  - 마스터 적하목록, 출항 적하목록(고시 제43조, 근거리 범위가 다름)
  - 관세청 전자문서 실제 전송(적하목록 제출·정정은 중계사업자 프로그램 경유. 관세청 적하목록 길라잡이 Q9, 현행 여부는 확인 필요)
  - MRN, MSN 실번호 부여(선사·세관 시스템 소관. 입력 칸만 두고 "선사 제공 필요"로 표시). HSN은 포워더가 부여하는 번호이므로 범위 안에 두고 자동 채번(5장 참조)

### 1-2. 목표 KPI (데모 기준, 정답지로 측정)

| KPI | 목표 | 측정 방법 |
|---|---|---|
| 필드 추출 정확도(텍스트 PDF) | 100% | `samples/*/_answer_key.json`과 필드별 비교 |
| 필드 추출 정확도(스캔 PDF) | 틀림 0 *(v1.3 기준선: 스캔 시험 세트 5건 + C05 원본 모두 일치, 틀림 0·확인 불가 0, 판독 지침 v1·claude-opus-5-5)* | `manifest eval-extract tests/fixtures/scanned`. 불일치 필드는 `NEEDS_REVIEW`로 떨어져야 함 |
| 심어둔 오류 탐지율 | 5/5 | C01~C04의 `injected_errors` |
| 오탐(False Positive) | 0건 | C03 수하인 마침표 차이, C05 정상건 |
| 재현성 | 100회 실행 결과 해시 100% 동일 *(v1.3 달성: 케이스 10개 × 100회, 출력 파일 바이트까지 동일)* | `manifest repro --n 100 --procs 10`(D-2026-12-10-68) |
| 근거 충족률 | 100% | 근거(Evidence/Rule) 없는 값·판단 0건 |
| ~~LLM 재실행 비율~~ | *(v1.2~ 해당 없음: LLM 추출 대신 에이전트 판독, D-2026-12-10-60)* 대신 판독 서류 비율을 본다 | 판독으로 읽은 서류가 많은 거래처는 양식 파서 추가 대상(MAINTENANCE 4장) |
| 최종 근거 미확인 비율 | 텍스트 PDF 0%, 스캔 PDF 0% *(v1.3 기준선, 시험 세트)* | `UNKNOWN`(확인 불가)이 된 값의 비율 |
| 사내 지식 적용 표시율 | 100% | 적용된 카드가 리포트·`trace.json`에 빠짐없이 표시됨 |
| 케이스별 적용 카드 일치 *(v0.6)* | 5/5 케이스 100% | `tests/expected/knowledge_hits.yaml`과 카드 ID·효과·심각도 비교(D-2026-12-10-16) |

### 1-3. 역량 질문(CQ) 목록 = 설계 범위이자 완료 기준

| CQ | 질문 | 판단 근거 | 검증 케이스 |
|---|---|---|---|
| CQ1 | 이 건의 적하목록 제출 기한은 언제이고, 근거 조항은 무엇인가? | 고시 제8조(해상), 제21조(항공) | 전 케이스 |
| CQ2 | 적재항이 "근거리 지역"인가? (해상과 항공의 근거리 범위가 다르다) | 제8조제1항 단서: 중국·일본·대만·홍콩·러시아 극동 등 / 제21조제1항 단서: 해상 근거리 + 필리핀·베트남·캄보디아·태국·인도네시아·말레이시아·싱가포르·라오스·미얀마·몽골·카자흐스탄·괌·마카오·사이판 | C01·C04(중국, 근거리), C05(베트남 해상 = 일반) |
| CQ3 | 운송서류와 P/L의 총중량 차이가 정정생략 허용범위 안인가? | 제13조제1항제4호·제26조제1항제3호: 포장단위 물품 중량 과부족 10% 이내 | C01(16% 초과) |
| CQ4 | 운송서류·P/L·화인의 포장개수가 일치하는가? 적하목록에는 어떤 포장단위로 적는가? | 별표 1, 별지 제1호 기재요령 "포장개수": 포장종류 2종 이상이면 총중량이 많은 쪽 포장단위 | C02(12 vs 14) |
| CQ5 | 품명이 실제 물품을 식별할 수 있게 적혔는가? | 별표 1 일반사항 6: 광의의 단어만, 상표명만, 부지약관 문구만 기재 금지 | C04("E-BIKE PARTS") |
| CQ6 | 위험물·검역·보냉 대상이면 특수화물코드가 무엇이어야 하는가? | 별지 제1호 기재요령 "특수화물코드": 위험물은 IMDG 위험물 코드, 동물검역 QA, 식물검역 QP, 보온/보냉 RF, 해당 없으면 NO | C04(UN3480 → Class 9) |
| CQ7 | 컨테이너 번호·MAWB 번호가 형식과 체크디짓 규칙을 만족하는가? | ISO 6346, IATA Resolution 600a(MAWB 일련번호 mod 7) | C03 |
| CQ8 | 서로 다른 서류의 당사자(수하인 등)가 같은 주체인가? | 정규화 규칙(구두점·법인격 표기) 후 비교. 기재요령: 수하인명 35자 | C03(같은 주체, 오탐 금지) |
| CQ9 | 별지 서식의 필수(M) 항목 중 비어 있는 것은? 자릿수(SIZE)·유형(TYPE)을 넘는 것은? | 별지 제2호·제6호 기재요령의 TYPE/SIZE/조건(M·C·O) | 전 케이스 |
| CQ10 | 각 필드 값은 어느 서류 어디에서 왔는가? | Evidence | 전 케이스 |
| CQ11 | 정정이 필요하면 언제까지 신청해야 하는가? | 제12조제3항(해상)·제25조제3항(항공): 그 밖의 사유는 입항일부터 60일 이내 등 | C01, C02 |
| CQ12 | 이 판단에 쓴 규칙의 근거 조항은 현행인가? | 고시 번호·시행일 스냅샷 비교 (현재 관세청고시 제2026-53호, 2026.8.28. 시행) | 전 케이스 |
| CQ13 | 이 건은 자동 확정 가능한가, 사람 확인이 필요한가? 확인할 점은 무엇인가? | Finding 심각도 + 근거 충족 여부 | 전 케이스 |
| CQ14 | 이 건에 어떤 사내 지식(카드)이 적용됐고, 각 카드는 누가 쓰고 승인했나? | `DomainKnowledge`(작성자·승인자·상태) | C01(DK-WT-001), C02(DK-PKG-003, DK-PRT-002), C03(DK-PTY-001), C04(DK-DESC-002, DK-DG-001, DK-DG-002, DK-PRT-001), C05(DK-RGN-001) |
| CQ15 | 각 값은 몇 번째 시도에서 근거가 확인됐나? 확인 못 한 값은 무엇인가? | `ExtractionAttempt` | 스캔본 C05 중심 |

1단계 산출물: 유스케이스 정의서(본 절), CQ 리스트, KPI, 케이스-CQ 매핑표

---

## 2단계. 현실 세계의 명사와 동사 분해 (도메인 모델링)

현업 용어(유비쿼터스 언어)를 그대로 클래스명으로 쓴다. 예: `HouseBL`, `PackingList`, `SpecialGoodsCode`, `Deconsolidator`.

### 2-1. 시맨틱 요소(명사): Object Types

| 그룹 | Object | 핵심 속성 | 필요 CQ |
|---|---|---|---|
| 선적 | `Shipment` | shipment_id, mode(SEA/AIR), load_type(FCL/LCL/CONSOL), status | 전체 |
| 서류 | `Document` (추상) → `HouseBL`, `HouseAWB`, `CommercialInvoice`, `PackingList` | doc_id, file_sha256, doc_type, page_count, has_text_layer | CQ10 |
| 서류 내용 | `LineItem` | description, hs_code, qty, unit, unit_price, packages, package_type, net_kg, gross_kg, cbm | CQ3, CQ4, CQ5 |
| 당사자 | `Party` | name, normalized_name, address, phone, biz_reg_no, country | CQ8 |
| 운송 | `Voyage` / `Flight` | vessel_or_flight, voyage_no, on_board_date, eta, eta_source(`PRE_ALERT`/`CARRIER_TRACKING`/`TERMINAL_SCHEDULE`/`MANUAL`), eta_checked_at | CQ1 |
| 장소 | `Location` (Port/Airport/City) | un_locode 또는 iata_code(공항은 icao_code도, v0.8), name, country | CQ1, CQ2 |
| 장소 분류 | `Country`, `RegionGroup` | `RegionGroup`은 **규칙별로 별도 인스턴스**: `NEAR_SEA_INBOUND`(제8조), `NEAR_AIR_INBOUND`(제21조) | CQ2 |
| 화물 단위 | `Container` | container_no, size_type, seal_no, check_digit_valid | CQ7 |
| 화물 단위 | `PackageType` | code(관세청 포장종류 부호), aliases(CTNS, CASES 등) | CQ4 |
| 물품 | `Commodity` | description, hs6, specificity_level | CQ5 |
| 물품 | `DangerousGoods` | un_no, imdg_class, packing_group, proper_shipping_name | CQ6 |
| 근거 | `Evidence` | doc_id, page, text_span, bbox(선택), extractor_id, extractor_version | CQ10 |
| 규범 | `LegalSource` | source_id, title, issuer, number(예: 관세청고시 제2026-53호), effective_from, article, text_snapshot, snapshot_sha256, url | CQ12 |
| 규범 | `Rule` | rule_id, cites[LegalSource], scope(mode, direction), severity, status, owner, logic_ref(함수명) | 전체 |
| 서식 규격 | `ManifestFieldSpec` | form(별지2/별지6), item_no, name, type(A/N/AN), size, condition(M/C/O) | CQ9 |
| 결과물 | `HouseManifestEntry` | 별지 제2호·제6호 항목 1:1 (MRN, MSN(선사 제공), HSN(Master B/L별 4자리 자동 채번), B/L No., 수하인, 통지처, 송하인, 컨테이너/봉인, 품명/HS6, 포장개수, 총중량, 총용적, 특수화물코드, 적재항 출항일자 등) | 출력 |
| 결과물 | `FieldValue` | field, value, status(EXTRACTED/DERIVED/CONFIRMED/UNKNOWN), evidence[] | CQ10 |
| 결과물 | `Finding` | finding_id, rule_id, severity(ERROR/WARN/INFO), message, evidence[], suggested_action | CQ3~CQ13 |
| 결과물 | `Deadline` | kind(SUBMIT/CORRECT), due_at, basis_rule, is_estimate | CQ1, CQ11 |
| 운영 | `ActionLog` | action_id, action_type, actor(agent/human), params, before_hash, after_hash, at | 감사 |
| 근거 | `ExtractionAttempt` | attempt_no(1·2), method(FORM_PARSER/LLM), model_id, prompt_version, quote, page, grounded(bool), failure_reason(QUOTE_NOT_FOUND/VALUE_QUOTE_MISMATCH/SCHEMA_INVALID/NOT_PRESENT), response_sha256 | CQ15 |
| 규범 | `DomainKnowledge` | dk_id, title, type(check/policy/alias/vocabulary/parser_hint/note), status(draft/experimental/active/retired), scope, when, then, data, relation_to_law(STRICTER/SUPPLEMENT/NOTE), author, approved_by, approved_at, effective_from/to, source_file, line_no, card_sha256 | CQ14 |
| 규범 | `SystemPolicy` | policy_id(예: SP-EXT-UNGROUNDED), description | P2 |
| 당사자 | `Partner` | partner_id, name, aliases, country, form_type(양식 A/B/AWB) | CQ14(파트너별 지식) |

### 2-2. 시맨틱 요소: Link Types

| Link | 출발 → 도착 | 기수성 | 용도 |
|---|---|---|---|
| `HAS_DOCUMENT` | Shipment → Document | 1:N | 서류 세트 묶기 |
| `HAS_LINE` | CommercialInvoice/PackingList → LineItem | 1:N | 합계 계산 |
| `PARTY_ROLE{shipper, consignee, notify, deconsolidator}` | Document → Party | N:M | 당사자 비교 |
| `LOADED_AT` / `DISCHARGED_AT` | Shipment → Location | N:1 | 기한·근거리 판정 |
| `IN_COUNTRY` | Location → Country | N:1 | |
| `LOADED_IN_COUNTRY` *(v0.8)* | Shipment → Country | N:1 | 적재항 코드는 확인 불가지만 나라는 확정된 경우(예 SEOUL → ICN·GMP 미정, KR). 기한 판정은 나라만 사용(D-2026-12-10-33) |
| `MEMBER_OF` | Country → RegionGroup | N:M | 근거리 판정(규칙별 그룹) |
| `STUFFED_IN` | Shipment → Container | 1:N | |
| `CLASSIFIED_AS` | LineItem → DangerousGoods | N:1 | 특수화물코드 |
| `SUPPORTED_BY` | FieldValue → Evidence | 1:N | 근거 추적 |
| `CITES` | Rule → LegalSource | N:M | 근거 조항 |
| `VIOLATES` / `SATISFIES` | Finding → Rule | N:1 | 판단 근거 |
| `DRAFT_OF` | HouseManifestEntry → Shipment | 1:1 | 출력 |
| `SPEC_FOR` | ManifestFieldSpec → HouseManifestEntry 필드 | 1:1 | 형식 검증 |
| `HAS_ATTEMPT` | FieldValue → ExtractionAttempt | 1:N(최대 2) | 재실행 이력 |
| `ISSUED_BY` | Document → Partner | N:1 | 파트너별 지식·파서 선택 |
| `CITES_KNOWLEDGE` | Finding → DomainKnowledge | N:M | 사내 지식 근거 |
| `CITES_POLICY` | Finding → SystemPolicy | N:1 | 시스템 정책 근거 |
| `APPLIES_TO` | DomainKnowledge → Partner / Country / PackageType / Commodity(HS 접두) | N:M | 카드 적용 범위 |
| `REFINES` | DomainKnowledge → Rule | N:M | 어느 법정 규칙을 보강하는지(완화 금지 검사에 사용) |
| `CARRIED_BY` *(v0.4)* | Shipment → Voyage/Flight | N:1 | ETA. 기한 계산에 필요한데 빠져 있었음 |
| `HAS_FIELD` *(v0.4)* | Document/LineItem/HouseManifestEntry → FieldValue | 1:N | 값의 상태·근거를 소유 객체에 연결 |
| `HAS_FINDING` *(v0.4)* | Shipment → Finding | 1:N | 건별 판단 결과 |
| `HAS_DEADLINE` *(v0.4)* | Shipment → Deadline | 1:N | 건별 기한 |
| `DESCRIBES` *(v0.4)* | LineItem → Commodity | N:1 | 품명 구체성, 카드 적용 범위 |
| `PACKED_AS` *(v0.4)* | Document/LineItem → PackageType | N:1 | 서류 표기 → 포장종류 부호 |
| `LOGGED_FOR` *(v0.4)* | ActionLog → Shipment | N:1 | 감사 로그 대상 |
| `TRANSSHIPPED_AT` *(v0.7)* | Shipment → Location | N:M(속성 `seq`) | 환적항. 적재항(B/L당 하나)과 별개. 환적 건은 기한 기준 항구 확인 표시(D-2026-12-10-20) |

- 구현 메모(v0.4): `SPEC_FOR`는 서식 항목 하나가 여러 건 출력에 쓰이므로 N:M(링크 속성 `field`). Voyage/Flight는 공통 부모 `Conveyance`(eta 등)를 둔다. 정의 원본은 `src/manifest_builder/ontology/*.yaml`

### 2-3. 키네틱 요소(동사) ①: Functions (조회·계산·판단)

| Function | 결정론 | 입력 → 출력 | 근거 Rule |
|---|---|---|---|
| `extract_document(doc)` | **아니오(유일한 비결정 구간)** | PDF → FieldValue[] + Evidence[] + ExtractionAttempt[]. 양식 파서 → LLM → (근거 불일치 시) LLM 1회 재실행 → UNKNOWN. 스냅샷 캐시로 재실행 시 결정론 확보(3-1-2) | SP-EXT-UNGROUNDED |
| `verify_grounding(value, quote, page_text)` | 예 | 정규화 후 ① quote가 해당 페이지 원문의 부분 문자열인가 ② value가 quote 안에 있는가 → grounded / failure_reason | SP-EXT-UNGROUNDED |
| `compile_domain_knowledge(dir)` | 예 | 카드 파싱 → 스키마·참조·충돌·완화 금지 검사 → `KnowledgeBase` + knowledge_hash. 실패 시 예외(실행 중단) | P8 |
| `apply_knowledge(shipment, kb)` | 예 | active 카드의 `when` 평가 → Finding 추가/심각도 상향/Action 조건 추가. experimental은 INFO로만 | 각 DK |
| `normalize_party(name)` | 예 | 대문자화, 구두점·공백 정규화, 법인격 표기 통일(CO., LTD 등) | R-PARTY-01 |
| `resolve_region(location, rule_scope)` | 예 | 적재항 → 해당 규칙의 RegionGroup 소속 여부 | R-DL-SEA-01, R-DL-AIR-01 |
| `compute_submit_deadline(shipment)` | 예 | 기한 2종 + 근거: ① 고시 본문 기준(on-board date 기준 추정, `is_estimate`) ② 경과조치 기준(`Voyage.eta` 기준, 선사 스케줄 또는 Pre-alert에서 입력. ETA 없으면 "ETA 필요" 표시). 경과조치 기준(②)을 경고 기준으로 사용, ①은 참고 표시(v0.9 변경, D-2026-12-10-35. 이전: 이른 쪽) | R-DL-SEA-01, R-DL-AIR-01 |
| `check_weight_tolerance(bl, pl)` | 예 | 차이율, 10% 초과 여부 | R-WT-01 |
| `check_package_consistency(bl, pl, marks)` | 예 | 개수 일치, 화인 번호범위(예: 1-14)와 대조 | R-PKG-01 |
| `select_manifest_package_unit(lines)` | 예 | 포장종류 2종 이상이면 총중량 큰 쪽 | R-PKG-02 |
| `check_description_specificity(desc, lines)` | 예 | 금지어 사전(PARTS, GOODS, GENERAL CARGO 등 광의어 단독) + CI 품목과 대조 | R-DESC-01 |
| `derive_special_goods_code(lines, dg)` | 예 | UN번호·Class → IMDG 코드, 검역 QA/QP, 보냉 RF, 없으면 NO | R-SGC-01 |
| `validate_container_no(no)` | 예 | ISO 6346 체크디짓 | R-ID-CNTR-01 |
| `validate_awb_no(no)` | 예 | 3자리 prefix + 7자리 mod 7 체크디짓 | R-ID-AWB-01 |
| `check_field_spec(entry)` | 예 | 별지 기재요령 TYPE/SIZE/조건 | R-SPEC-01 |
| `compute_correction_deadline(shipment, reason)` | 예 | 15일/60일 등 | R-CORR-01 |
| `check_ruleset_freshness(as_of)` | 예(입력이 같으면) | 스냅샷 해시·고시번호 비교, 변경 시 해당 규칙 `STALE` | R-META-01 |
| `build_manifest_entry(shipment)` | 예 | FieldValue → 별지 항목 매핑 | - |

### 2-4. 키네틱 요소(동사) ②: Action Types (상태 변경 + 거버넌스)

"누가(Role), 어떤 조건에서(Pre-condition), 무엇을 어떻게 바꾸는가(Effect)"

| Action | 주체 | Pre-condition(제출 기준) | Effect / Side effect |
|---|---|---|---|
| `IngestDocuments` | 에이전트 | 서류 3종 식별 완료, 파일 해시 신규 | Shipment `RECEIVED` |
| `ProposeExtraction` | 에이전트 | 모든 값이 grounded 또는 `UNKNOWN`(시도 이력 포함), LLM 시도는 값당 최대 2회, 스키마 통과 | `EXTRACTED`, 추출 스냅샷(시도 이력 포함) 저장. `UNKNOWN`이 있으면 SP-EXT-UNGROUNDED INFO Finding |
| `ConfirmField` | 사람 | 대상 필드가 `UNKNOWN` 또는 OCR 저신뢰. (v1.0) 적하목록 칸이 입력 필요·확인 필요일 때, 그 밖의 칸은 사유 필수. 승인 전에만 | 값 `CONFIRMED`, 수정 전후 기록 |
| `RunValidation` | 에이전트 | 규칙셋 신선도 확인 완료, **도메인 지식 컴파일 성공** | Finding 생성, ERROR 있으면 `NEEDS_REVIEW` / 없으면 `VALIDATED` |
| `OverrideFinding` | 사람 | 사유코드 + 코멘트 필수 | Finding `ACCEPTED_RISK` 또는 `DISMISSED`, 스냅샷 로그 |
| `ApproveManifest` | 사람 | 미해결 ERROR 0, 근거 없는 필드 0, STALE 규칙 미사용 | `APPROVED` |
| `ExportManifest` | 시스템 | `APPROVED` 상태, 동일 해시 미출력 | 엑셀/CSV 생성, 파일 해시 기록(중복 출력 차단) → `EXPORTED` |
| `DraftCorrectionRequest` | 에이전트 | ERROR Finding 존재 | 해외 파트너 앞 정정요청 메일 **초안만** 생성(발송은 사람) |
| `RefreshLegalSource` | 유지보수자 | - | 법령 원문 재수집, 변경 diff 생성, 영향 규칙 목록화 |
| `ProposeDomainKnowledge` | 에이전트 | 같은 파트너·같은 Rule·같은 사유코드의 `OverrideFinding`이 3회 이상 반복 | `domain-knowledge/_drafts/`에 status=draft 카드 초안 생성(적용 안 됨) |
| `ActivateDomainKnowledge` | 사람(카드 Owner) | approved_by·approved_at 기입, 컴파일 통과 | status draft → experimental → active. 변경 전후 카드 해시 로그 |
| `RetireDomainKnowledge` | 사람(카드 Owner) | 사유 필수 | status → retired(삭제하지 않음, 과거 실행 추적용) |

상태 전이: `RECEIVED → EXTRACTED → (VALIDATED | NEEDS_REVIEW) → APPROVED → EXPORTED`

2단계 산출물: 시맨틱/키네틱 스키마(`ontology/*.yaml`), 상태 전이도, 규칙 카탈로그(`rules/catalog.yaml`), 도메인 지식 카드 작성 규격(`domain-knowledge/_SCHEMA.md`)

---

## 3단계. 데이터 파이프라인 매핑(Hydration) 및 라이트백 연결

### 3-1. 원천 데이터 → 오브젝트 매핑

| 원천 | 수집 방법 | 채워지는 Object |
|---|---|---|
| 받은 서류 파일(메일 첨부·채팅 첨부·폴더) | (v1.3) `manifest intake`가 내용으로 서류 종류를 정해 `inbox/<케이스>/`에 규칙 이름으로 복사, 원본 보관, `shipment.yaml`·`intake.json` 작성(3-1-7) | (케이스 폴더) |
| 텍스트 PDF(HBL/HAWB/CI/PL) | `pdfplumber`로 텍스트·좌표 추출 → 양식별 앵커(라벨) 기반 파서 우선, 실패 필드만 LLM 구조화 추출 | Document, LineItem, Party, Container, FieldValue, Evidence |
| 스캔 PDF·처음 보는 양식 | (v1.2) 에이전트가 페이지 전체를 판독 → 형식 검사 → `readings/` 저장 → 서류 값 변환. 판독 불가·숫자 형식 오류는 `UNKNOWN`(3-1-6). (v1.1 RapidOCR 방식은 대체, 태그 `ocr-rapidocr-v1`) | 동일 |
| 법령·고시 원문 | 국가법령정보센터(행정규칙 본문은 OPEN API, 별표·별지 첨부 PDF는 파일 다운로드) 수집 → 조항 단위로 잘라 스냅샷 + SHA-256 저장 | LegalSource |
| 서식 기재요령 | 별지 제2호·제6호(+제1호 참조 항목) 기재요령을 표로 정리 | ManifestFieldSpec |
| 참조 코드 | UN/LOCODE 항만·공항 색인, 국토교통부 세계공항 정보(IATA·ICAO), IATA 도시 코드(수기), 국가명 표(3-1-5), 국가-근거리 그룹(고시 원문에서 생성), IMDG Class 목록, 관세청 포장종류 부호(CLIP 통계부호 "포장종류코드", `reference_data/codes/package_types.csv`, UNI-PASS 통계부호 API `statsSgnTp=PCK_KCD`로 갱신) | Location, RegionGroup, PackageType, DangerousGoods |
| 회사 설정 | 포워더 상호·영문부호 4자리, 기본 하역장소 등 | Party(deconsolidator) |
| 사내 도메인 지식 | 현업이 작성한 `domain-knowledge/*.md` 카드를 실행 첫 단계에서 컴파일(3-6) | DomainKnowledge, Partner |
| 운항 일정(ETA) | 케이스 폴더의 `shipment.yaml`을 읽음(사람이 Pre-alert 메일 본문이나 선사 조회 결과를 옮겨 적음). 파일·값이 없으면 `UNKNOWN` → 경과조치 기준 기한은 "ETA 필요"로 표시. PDF에서 추출하지 않음(서류에 ETA가 없는 경우가 대부분) | Voyage/Flight(eta, eta_source, eta_checked_at) |
| (선택, 2차) 선사 스케줄 API | DCSA Commercial Schedules(Vessel schedule)·Track & Trace 규격 API로 ETA 자동 갱신. 선사별 계약·인증 필요 | Voyage(eta 갱신) |
| (선택) UNI-PASS·공공데이터포털 Open API | 참조코드 갱신·포워더 부호 검증, 2차로 화물통관진행정보·선박운항정보. 키와 호출 방법은 3-1-3 | PackageType, Party, Shipment 보강 |

#### 3-1-1. ETA 입력 방식

실무 조사(2026-12-10) 결과, 포워더는 ETA를 한 번에 확정하지 않고 단계별로 갱신한다.

| 단계 | 출처 | 특징 |
|---|---|---|
| 1. 최초 | 해외 파트너의 Pre-alert 메일 본문(ETD/ETA, 선명/항차, B/L 번호). 서류는 첨부 | 출항 직후 수신. 적하목록 기한 계산의 기본값 |
| 2. 갱신 | 선사 홈페이지 트래킹(B/L·컨테이너 번호), 통합 조회 서비스(Tradlinx, KTNET 화물추적), 선사 API/EDI | ETA는 선사가 계속 수정하는 예측값 |
| 3. 직전 확정 | 터미널·항만 일정(BTS24, 국가물류통합정보센터 선박운송스케줄, 해수부 Port-MIS) | 입항 1~2일 전에야 확정되므로 기한 계산보다는 사후 확인용 |

```yaml
# samples/<case_dir>/shipment.yaml
eta: 2026-12-11T08:00+09:00     # 시각을 모르면 날짜만(2026-12-11)
eta_source: PRE_ALERT           # PRE_ALERT | CARRIER_TRACKING | TERMINAL_SCHEDULE | MANUAL
eta_checked_at: 2026-12-08T17:30+09:00
```

- ETA가 바뀌면 사람이 `shipment.yaml`을 고치고 다시 실행한다. 파일 해시가 바뀌므로 `trace.json`에서 어떤 ETA로 계산했는지 추적된다(3-5).
- 기한 리포트에는 ETA 값과 함께 `eta_source`, `eta_checked_at`을 근거로 표시한다.
- 참고 출처: Maersk 한국 수입화물 조회 가이드, Hapag-Lloyd 입항일(ETA) 조회 안내, DCSA Commercial Schedules·Track & Trace 표준, 해양수산부 선박운항정보 OpenAPI(data.go.kr 15006353).

#### 3-1-2. 추출 흐름과 근거 검사 (값 단위 1회 재실행)

> (v1.2) 프로그램이 LLM을 직접 부르는 아래 1·2차 흐름은 구현하지 않고 **에이전트 판독(3-1-6)**으로 대체했다. 근거 검사(`verify_grounding`)와 "못 읽으면 UNKNOWN" 원칙은 그대로 쓴다.

추출 우선순위: **양식 파서(결정론) → LLM 1차 → (근거 불일치 시) LLM 2차 → UNKNOWN**

```
[값 하나 기준]
양식 파서 성공 ────────────────────────────────────────→ EXTRACTED (attempt 0)
   ↓ 실패
LLM 1차 → verify_grounding 통과 ─────────────────────────→ EXTRACTED (attempt 1)
   ↓ QUOTE_NOT_FOUND / VALUE_QUOTE_MISMATCH / SCHEMA_INVALID
LLM 2차(실패한 값만, 실패 사유 피드백) → 통과 ──────────→ EXTRACTED_AFTER_RETRY (attempt 2)
   ↓ 또 실패
UNKNOWN(UNGROUNDED) + SP-EXT-UNGROUNDED Finding → 사람 확인(ConfirmField)

LLM이 NOT_PRESENT(서류에 없음)라고 답하면 재실행 없이 바로 UNKNOWN(ABSENT)
```

| 실패 사유 | 의미 | 처리 |
|---|---|---|
| `QUOTE_NOT_FOUND` | 근거 문자열이 해당 페이지 원문에 없음(지어냄·의역) | 1회 재실행 |
| `VALUE_QUOTE_MISMATCH` | 근거는 원문에 있으나 값이 근거 안에 없음(예: 근거 6,260 / 값 7,260) | 1회 재실행 |
| `SCHEMA_INVALID` | 출력 형식 오류 | 1회 재실행(같은 한도 공유) |
| `NOT_PRESENT` | LLM이 서류에 값이 없다고 판단 | 재실행 없이 UNKNOWN(ABSENT). 필수(M) 항목이면 R-SPEC-01이 누락으로 잡음 |

- **근거 검사 정의(`verify_grounding`)**: 양쪽 문자열에 같은 정규화(유니코드 NFKC, 공백 연속 → 1칸, 대문자화, 따옴표·하이픈 통일)를 적용한 뒤 **부분 문자열 정확 일치**만 인정한다. 유사도(퍼지) 매칭은 지어낸 근거를 통과시킬 수 있어 쓰지 않는다. 숫자 값은 천 단위 구분기·소수점 표기를 정규화해 quote 안에서 찾는다.
- **스캔본**: 이미지가 아니라 OCR 텍스트와 비교한다. OCR 자체 오류로 실패하면 UNKNOWN으로 떨어지는 것이 정상 동작이다.
- **2차 요청 내용**: 실패한 필드만, 실패 사유와 1차 근거를 함께 전달("제시한 근거 'xxx'는 원문에 없다. 원문에서 그대로 복사한 문장만 근거로 내라. 없으면 NOT_PRESENT"). 문서 전체 재추출은 하지 않는다.
- **한도**: 한 번의 추출 실행에서 값당 LLM 호출 최대 2회. 문서 단위 스키마 실패도 같은 1회 한도를 쓴다.
- **재현성**: 1·2차 응답과 판정을 모두 추출 스냅샷에 저장한다. 스냅샷 키 = 문서 SHA-256 + 추출기 버전 + 프롬프트 버전 + 재실행 정책 버전 + 추출 관련 지식 카드(parser_hint) 해시. 키가 같으면 LLM을 다시 부르지 않는다.

#### 3-1-4. 텍스트 PDF 양식 파서 구현 메모 (v0.7, 구현 4단계)

- 코드: `src/manifest_builder/extract/` — `layout.py`(pdfplumber 표 칸·단어 좌표), `forms.py`(양식 5종 파서와 판별), `values.py`(값 정규화, `verify_grounding`), `pipeline.py`(케이스 → 서류별 결과, 근거 검사), `evaluate.py`(정답지 비교), `hydrate.py`(그래프 + FieldValue/Evidence)
- 양식 판별: 고정 문구(예: "MULTIMODAL TRANSPORT BILL OF LADING")로 하나로 정해지지 않으면 오류. 파일명의 서류 종류와 양식이 다르면 오류
- 값 읽기: 라벨이 있는 칸 또는 머리 행 바로 아래 칸에서만. 한 칸에 라벨 두 개가 나란히 있으면(양식 B의 선박/적재항) 단어 x 좌표로 나눈다. 페이지 전체를 훑어 비슷한 값을 찾지 않는다
- 값 상태: EXTRACTED(원문 그대로) / DERIVED(원문에서 계산: 항구명 → 코드, CY/CY → FCL, 운항일 → 날짜, 위험물 표기 여부) / ABSENT(양식에 원래 없는 항목) / UNKNOWN(못 읽음). 양식 파서 값도 `verify_grounding`을 통과해야 EXTRACTED로 남는다
- 결과(2026-12-10): C01~C04 정답지 199개 항목 100% 일치. 정답지 중 서류에 없는 항목 4종은 `evaluate.NOT_ON_DOC` 닫힌 목록으로만 제외(ETA, AWB 포장종류·용적, 위험물 상세). C05 스캔본은 8단계에서 OCR로 처리(3-1-6)
- PDF에서 만든 그래프에 지식 카드를 적용한 결과가 정답지 그래프 결과와 같음(C01~C04). 읽은 값은 모두 Evidence(원문 인용·쪽·좌표)를 가짐
- 명령: `manifest extract <케이스 폴더>`(JSON), `manifest eval-extract`(정답지 비교)
- 당사자명(v0.7.1): 두 줄로 접힌 상호를 규칙으로 판단해 1~3줄 결합(`extract/party.py`, D-2026-12-10-29). 신호가 엇갈리면 UNKNOWN. 35자 초과면 메모(적하목록 칸 제한, 줄여 쓰는 규칙은 7단계)
- 한계: 다중 페이지·다중 컨테이너·접힌 상호 실물 PDF는 샘플이 없어 미검증(접힌 상호는 칸 텍스트 단위 테스트로만 검증)

#### 3-1-6. 에이전트 판독 경로 (v1.2, 새 5단계, D-2026-12-10-59~67)
- 대상: 스캔본(텍스트 레이어 없음)과 처음 보는 양식의 텍스트 PDF. 등록된 양식의 텍스트 PDF는 지금처럼 양식 파서(결정론)
- 역할 분리(D-60): `manifest`는 AI를 부르지 않는다. 판독은 스킬을 실행하는 에이전트가 하고, 프로그램은 준비(페이지 이미지·작업 목록)·형식 검사·저장·값 변환만. 판단 규칙은 그대로 결정론 코드
- 흐름: `manifest run`이 판독 없는 서류를 만나면 판단 전에 멈추고 목록을 보여 준다(`ReadingNeeded`) → `manifest reading-tasks <케이스>`가 페이지 PNG(200dpi)와 `tasks.json` 생성 → 에이전트가 **서류 1장당 판독 1회**(다른 서류를 보지 않음), 지침 `.agents/skills/manifest-builder/references/reading_instructions.md` → `manifest submit-reading <pdf> <json> --reader <모델>`이 형식 검사 후 `readings/`에 저장 → 다시 `run`
- 판독 형식(지침 v1): 서류 종류별 키 목록(빠짐·추가 키 거부), 값마다 `text`·`status`(READ/UNREADABLE/NOT_ON_DOC)·`bbox`(0~1000). 보이는 그대로 옮겨 적기(오타·틀린 번호도 고치지 않음), 라벨 제외, 수량·단위 분리, 확실하지 않으면 UNREADABLE
- 값 변환(`extract/reading.py`): 기존 변환(날짜, 항구·공항 코드, 상호 35자, 품명 범위, 위험물 표기)을 그대로 쓴다. 숫자는 칸 종류별 형식(개수 정수, 중량·용적 소수 0~3자리, 금액 2자리, 단가 2~4자리, 쉼표 3자리 묶음)이 맞아야 받고 아니면 확인 불가(고쳐 읽지 않음). UNREADABLE은 확인 불가, NOT_ON_DOC는 서류에 없음
- 서류 간 대조로 값을 버리지 않는다(D-61). B/L 12 대 P/L 14 같은 불일치는 판단 규칙(R-PKG-01 등)이 위반으로 잡는다(버리면 판단 불가로 숨음)
- 근거 검사: 텍스트 PDF(처음 보는 양식)는 판독 값을 텍스트 레이어와 대조해 지어낸 값을 막는다. 스캔본은 원문이 판독뿐이라 값과 인용이 맞는지만 확인 → 사람 확인용 근거 이미지로 보완
- 저장·재현성(D-62, D-63): `readings/<파일해시16>-r<지침버전>.json`(파일 전체 해시도 확인). 같은 파일·같은 지침이면 다시 읽지 않아 같은 결과. 판독 파일 해시는 run 입력에 들어가 판독이 바뀌면 다른 실행. 지침을 바꾸면 버전을 올리고 이전 판독은 다시 읽게 함. 위치는 `MANIFEST_READINGS`로 변경
- 표시(D-64): 적하목록 출처 `HBL(AI 판독)`, 리포트 머리에 판독자 모델과 서류 목록, 리포트 '판독 근거' 표와 엑셀 '판독 근거' 시트에 값마다 원본 이미지(판독 위치 + 여백 12pt, 150dpi, `runs/<id>/evidence/`). 승인 조건에는 넣지 않음
- 시험 세트(D-66): `tools/make_scans.py`로 C01~C04를 스캔본처럼 만든 PDF(200dpi, 0.3~0.8° 기울기, 흐림, 잡음, 회색 바탕, JPEG, 같은 입력 → 같은 파일) + C05 원본 스캔 + C05 거친 변형본. 블라인드 판독(파일명·정답 없이 페이지 이미지만, Opus 계열 `claude-opus-5-5`)
- 결과(2026-12-11, 지침 v1): C01 스캔 59/59, C02 47/47, C03 42/42, C04 47/47, C05 원본 47/47, C05 변형본 47/47. **틀림 0, 확인 불가 0**(OCR은 C05 46/48, 변형본 13/48). 판단 결과도 텍스트 PDF와 같음: 심은 오류 5/5, 오탐 0, C05 WARN·ERROR 0. 변형본 B/L 발행사 상호는 판독자가 구두점을 확신하지 못해 UNREADABLE로 답함(정답지 비교 항목 아님)
- 한계: 시험 서류는 깨끗한 타자체를 인위로 열화한 것. 손글씨·도장 겹침·팩스·여러 페이지는 미시험. 모델 1종만 측정. 페이지 이미지가 에이전트 AI 회사로 전송됨(도입처 보안 정책 확인 필요). 이전 OCR 방식은 태그 `ocr-rapidocr-v1`

#### 3-1-7. 입력 받기 `manifest intake` (v1.3, D-2026-12-10-71~73)
- 문제: 거래처가 보낸 파일 이름(`Invoice final (1).pdf`, `scan0001.pdf`)에는 규칙이 없는데, 파이프라인은 파일 이름 두 번째 칸(`C01_HBL_...`)으로 서류 종류를 정한다
- 명령: `manifest intake <파일·폴더...> --case C06 [--label SEA-FCL_CNSHA-KRPUS] [--type 파일=종류] [--eta YYYY-MM-DD --eta-source ...] [--by 이름] [--dry-run]`
- 종류 판별(서류마다): ① 텍스트 PDF 등록 양식 → 양식 감지(FORM) ② 처음 보는 텍스트 PDF → 첫 페이지 위쪽 제목 문구, 한 종류만 걸리면(TITLE) ③ 스캔본·애매함 → 종료 코드 3 + 페이지 PNG, 에이전트가 이미지 제목을 보고 `--type`(AGENT). ①②와 다른 `--type`은 거부
- 독립 재확인(D-72): 판독 에이전트는 종류를 모른 채 읽고 `doc_type`을 스스로 적는다. 파일 이름 종류와 다르면 `submit-reading`이 거부
- 결과: `inbox/<CID>[_<label>]/<CID>_<종류>_<원래 이름 정리>.pdf`(원본과 같은 바이트 → 저장된 판독 재사용), `_originals/`, `shipment.yaml`(ETA 없으면 `eta: null` + 경고), `intake.json`. `inbox/`는 git 제외
- 막는 경우: 같은 종류 2장(정정본이면 최종본만), 운송서류 0장 또는 HBL·HAWB 둘 다, 같은 케이스 번호에 다른 내용, PDF 없음. 경고: PDF 아닌 파일 건너뜀, CI·P/L 없음, 여러 페이지(판독은 첫 페이지만), ETA 없음
- 시험(2026-12-11): C01 텍스트 PDF를 거래처식 이름으로 바꿔 넣으면 3장 모두 FORM 판별, 판단 결과(규칙·결과·심각도)가 C01과 같음. C02 스캔본 `scan0001~3.pdf`는 멈춘 뒤 이미지 확인 → `--type` → 저장된 판독 그대로 사용(다시 읽지 않음). 테스트 `tests/test_intake.py`
- 한계: 한 PDF에 여러 서류가 묶인 경우, 이미지 파일(JPG) 입력, 메일에서 직접 가져오기는 미지원
- SKILL.md 실행 시험(D-76): 문서만 받은 다른 모델의 에이전트가 판독 없는 항공 스캔본을 처음부터 끝까지 처리, 판독 값 51/51이 저장 판독과 같음. 지적 사항은 SKILL.md에 반영

#### 3-1-5. 항구·공항 표기 해석 (v0.8, D-2026-12-10-31~33)

서류마다 다르게 적힌 항구명·공항명을 코드로 바꾼다. **유사도 추측은 하지 않는다.** 하나로 정해질 때만 코드를 쓰고, 아니면 UNKNOWN + 후보 + (정해지면) 나라를 남겨 사람이 고른다.

- 참조 목록(`reference_data/codes/`, `reference_data/scripts/build_location_refs.py`로 재생성)

| 파일 | 내용 | 출처 |
|---|---|---|
| `locations_unlocode.csv` | UN/LOCODE 중 항만 또는 공항 기능 24,880행(코드 24,766개, 두 언어 이름 행 포함) | UNECE 2025-1(원본 git 제외) |
| `airports.csv` | 공항 5,466곳(IATA·ICAO·영문/한글 이름·도시·국가코드, 중복 코드 표시) | 국토교통부 세계공항 정보 20251231(이용허락 제한 없음, 원본 커밋) |
| `airports_excluded.csv` | 원본에서 뺀 32행(코드 둘 다 없음 31, 형식 오류 1: Mompox `SKMP`/`MMP`). 원본 값은 고치지 않음 | 위 원본 |
| `iata_city_codes.csv` | IATA 도시 코드 23개(SEL, TYO, NYC, LON 등)와 소속 공항. 공항 코드와 겹치는 도시 코드(SHA·BKK 등)는 넣지 않음 | 수기(위키백과 IATA airport code 문서 대도시 목록, 2026-12-10) |
| `country_names.csv` | 국가명 → ISO 2자리(UN/LOCODE 이름, 공항 자료 이름 39개 수동 대응, 서류 별칭) | 생성 |

- 해석 순서(`extract/locations.py`)
  1. 서류의 코드(괄호 안 또는 칸 전체): 해상 5자리는 항만 기능이 있어야 인정(없으면 사내 카드가 관행 코드로 인정한 경우만). 항공 3자리는 공항 목록 → 없으면 도시 코드(종류 CITY). 4자리 ICAO는 IATA로 바꿈(IATA 없으면 나라만). 중복 코드는 같은 나라면 나라만, 다른 나라면 확인 불가
  2. 표기 정리: 발음부호 제거, 대문자, 기호 → 공백, PORT·PT·TERMINAL·AIRPORT·INTL 등 제거, 쉼표 뒤·끝 단어의 나라명 → 국가코드, 괄호 안 터미널명 분리, 비교할 때 공백 제거(`HoChiMinh`)
  3. 사내 장소 카드(alias `target: location_code`, `scope.mode` SEA 또는 AIR 하나). 서류의 나라와 카드 코드의 나라가 다르면 쓰지 않음
  4. 이름(+나라)으로 해상은 항만, 항공은 공항(공항명·도시명)을 찾아 코드가 하나일 때만
  5. 그 밖에는 확인 불가. 칸 전체가 코드로도 이름으로도 읽히고 결과가 다르면 확인 불가
- 항공 교차 확인: 출발 공항 = AWB 맨 위 줄(`999 FRA …`), 도착 공항 = Routing 마지막 `to` 칸. 다르면 UNKNOWN + 두 코드 후보. 가운데 `to`는 경유 공항으로 메모
- 그래프: 공항 `IATA:FRA`(icao_code 포함), 도시 `CITY:SEL`(kind CITY), 해상 건 5자리 코드는 SEAPORT(관행 코드 포함). 코드는 확인 불가지만 나라가 정해지면 `LOADED_IN_COUNTRY`
- 사람 확인: `manifest extract` JSON의 `review` 목록에 UNKNOWN 값의 원문·사유·후보·나라. 사람이 고른 값 확정(Action)과 같은 확정 3회 시 카드 초안 생성은 확정 기능을 만들 때 연결
- 카드: DK-LOC-001(상하이·닝보 → CNSHA·CNNGB, 해상), DK-LOC-002(프랑크푸르트 이름 표기 → FRA, 항공 예시). HAMBURG·BUSAN·INCHEON·SINGAPORE·CAT LAI는 공식 목록에서 하나로 정해져 카드가 필요 없음(이전 `port_names.csv`는 삭제)
- 결과(2026-12-10): 정답지 199/199 유지. 표기 변형 32개·확인 불가 10개 테스트, 테스트 199개 통과

#### 3-1-3. 외부 API와 키 관리

참조 데이터는 저장소에 스냅샷(파일)으로 두고, API는 **갱신·대조용**으로만 쓴다. 판단 실행(`manifest run`)은 API를 부르지 않으므로 네트워크나 키가 없어도 같은 결과가 나온다(P2 결정론). API 호출은 별도 명령(예: `RefreshLegalSource`, 참조코드 갱신)에서만 하고, 결과는 파일로 저장한 뒤 diff를 사람이 검토해 커밋한다.

| 제공처 | API(기능) | 호출 주소·주요 변수 | 쓰는 곳 | `.env` 변수 | 동작 확인(2026-12-10) |
|---|---|---|---|---|---|
| 법제처 국가법령정보 공동활용 | 행정규칙 목록·본문, 행정규칙 별표·서식 목록 | `https://www.law.go.kr/DRF/lawSearch.do`(목록), `lawService.do`(본문), `target=admrul`/`admbyl`, `OC` | `LegalSource` 스냅샷 갱신, 고시 개정 감지 | `LAW_OPEN_API_OC` | 정상("보세화물" 검색 3건) |
| 관세청 UNI-PASS | 통계부호(API019) | `https://unipass.customs.go.kr:38010/ext/rest/statsSgnQry/retrieveStatsSgnBrkd`, `crkyCn`, `statsSgnTp=PCK_KCD` | `package_types.csv` 갱신·대조 | `UNIPASS_STATS_CODE_KEY` | 정상(34건, 저장소 CSV와 일치) |
| 관세청 UNI-PASS | 화물운송주선업자 목록(API006) | `.../frwrLstQry/retrieveFrwrLst`, `crkyCn`, `frwrNm` 등 | 포워더 부호·상호 조회 | `UNIPASS_FORWARDER_LIST_KEY` | 키 정상 |
| 관세청 UNI-PASS | 화물운송주선업자 내역(API007) | `.../frwrBrkdQry/retrieveFrwrBrkd`, `crkyCn`, `frwrSgn` | 포워더 주소·연락처 | `UNIPASS_FORWARDER_DETAIL_KEY` | 키 정상 |
| 관세청 UNI-PASS | 항공사 목록(API008) | `.../flcoLstQry/retrieveFlcoLst`, `crkyCn` | MAWB 앞 3자리·항공사 부호 대조 | `UNIPASS_AIRLINE_LIST_KEY` | 정상 |
| 관세청 UNI-PASS | 화물통관 진행정보(API001) | `.../cargCsclPrgsInfoQry/retrieveCargCsclPrgsInfo`, `crkyCn`, `mblNo`/`hblNo`+`blYy` 또는 `cargMtNo` | 입항 후 진행상태 모니터링(2차, 4-3) | `UNIPASS_CARGO_PROGRESS_KEY` | 키 정상 |
| 공공데이터포털 | 관세청_화물운송주선업자부호 업체명 | `https://apis.data.go.kr/1220000/frwrBrkd/getFrwrBrkd`, `serviceKey`, `frwrSgn` | 회사 설정의 포워더 부호 4자리 등록 검증(미등록이면 `totalCount=0`) | `DATA_GO_KR_FORWARDER_CODE_KEY`(비면 `DATA_GO_KR_SERVICE_KEY`) | 정상(DMCQ → 한국머스크물류서비스) |
| 공공데이터포털 | 해양수산부_선박운항정보 | `https://apis.data.go.kr/1192000/VsslEtrynd5/...`, `serviceKey`, `prtAgCd`, `sde`, `ede` | ETA 보조 확인(2차) | `DATA_GO_KR_VESSEL_OPERATION_KEY`(비면 `DATA_GO_KR_SERVICE_KEY`) | 정상(부산항 조회) |
| UNECE | UN/LOCODE(파일 다운로드, 키 없음) | https://unece.org/trade/cefact/UNLOCODE-Download | `locations_unlocode.csv` 생성(3-1-5) | 없음 | 2025-1 반영 |
| 공공데이터포털 | 국토교통부_세계공항_정보(파일 다운로드, 키 없음) | https://www.data.go.kr/data/3051587/fileData.do | `airports.csv` 생성(3-1-5) | 없음 | 20251231 반영 |

**`.env` 사용법**

1. 루트의 `.env.example`을 복사한다: `cp .env.example .env`
2. 각 키를 발급처에서 확인해 `.env`에 넣는다.
   - UNI-PASS: My 메뉴 > 서비스관리 > OpenAPI 사용관리 > 서비스명 클릭 > 상세내역의 인증키. **API마다 키가 다르다.**
   - 법제처: 공동활용 신청 시 직접 정한 OC 값. 신청 때 등록한 IP·도메인에서 호출해야 한다.
   - 공공데이터포털: 마이페이지의 개인 API 인증키(계정당 1개). **Decoding 키**를 넣는다(URL 인코딩은 코드가 처리). 데이터별 활용신청은 따로 해야 한다.
3. `.env`는 `.gitignore` 대상이다. 키를 코드·문서·로그·리포트에 남기지 않는다(요청 URL을 기록할 때 키 파라미터는 가린다).
4. 코드는 실행 시 환경변수로 읽는다. 데이터포털 API별 변수가 비어 있으면 `DATA_GO_KR_SERVICE_KEY`를 쓴다. 필요한 키가 없으면 해당 갱신 명령만 실패하고, `manifest run`은 영향받지 않는다.
5. 키를 재발급하면 이전 키는 폐기되므로 `.env`도 같이 바꾼다.

### 3-2. 규칙 구현 방식 (경량 온톨로지 위의 코드)

```python
@rule(
    id="R-WT-01",
    cites=["KCS-2026-53:art13(1)4", "KCS-2026-53:art26(1)3"],
    applies_to={"mode": ["SEA", "AIR"], "direction": "INBOUND"},
    severity="ERROR",
    status="ACTIVE",
    owner="미정",
)
def weight_tolerance(s: Shipment) -> list[Finding]:
    bl, pl = s.transport_doc.gross_kg, s.packing_list.gross_kg
    diff = abs(bl - pl) / pl            # Decimal
    if diff > Decimal("0.10"):
        return [Finding.violation(
            msg=f"총중량 차이 {diff:.1%}: 정정생략 범위(10%) 초과",
            evidence=[bl.evidence, pl.evidence])]
    return [Finding.satisfied()]
```

- 온톨로지: `ontology/*.yaml`(클래스·속성·링크·제약)을 로드해 Pydantic 모델을 생성, 링크 탐색은 인메모리 그래프(필요 시 networkx). RDF/OWL은 쓰지 않는다.
- 규칙 레지스트리(v0.4 변경): 메타데이터(근거·범위·심각도·상태·Owner)는 `rules/catalog.yaml`이 단일 원본이고, 판단 함수는 `@implements("R-WT-01")`로 연결만 한다(Owner가 코드를 읽지 않고 카탈로그만 검토). 실행 순서는 rule_id 정렬로 고정. 근거 조항 위치가 미확정인 규칙은 `cite_status: TO_VERIFY`로 표시하고 2단계에서 확정한다. (v0.5) 2단계에서 TO_VERIFY 0건. 고시에는 근거가 없고 국제 표준에만 근거한 규칙은 `STANDARD_ONLY`(R-ID-CNTR-01 ISO 6346, R-ID-AWB-01 IATA Res 600a): 법정 의무 위반이 아니라 "번호를 잘못 옮겨 적었을 가능성"을 잡는 데이터 품질 검사다. 심각도는 ERROR 유지(틀린 번호로 제출하면 화물 매칭이 안 되므로).
- 근거 강제: `Finding`은 `rule_id`가 레지스트리에 있고 그 `cites`가 모두 `LegalSource` 스냅샷에 존재해야 생성된다(생성자에서 검사).

#### 3-2-2. 판단 함수와 실행기 구현 메모 (v0.9, 구현 6단계)

- 파일: `rules/checks.py`(값만 받는 순수 함수: 체크디짓, 중량 차이율, 화인 범위, 위험물 신호, 지역, 기한), `rules/impl.py`(규칙 13개, `@implements`), `rules/engine.py`(실행기·Finding·결과 해시·그래프 기록), `reference_data/legal/manifest_field_specs.yaml`(R-SPEC-01 칸 규격, 별지 원문 인용).
- 실행: `manifest run <케이스> [--as-of YYYY-MM-DD]` → 추출 → 그래프 → 규칙 13개(rule_id 순, 운송 형태 범위 밖은 건너뜀) → 카드(카드 ID 순) → JSON. 결과마다 `result_hash`(같은 입력이면 같은 해시, 100회 테스트).
- 규칙마다 결과를 반드시 하나 이상 남긴다(충족·해당 없음·판단 불가 포함). 결과가 없으면 실행기가 멈춘다.
- 근거 강제: `RuleContext.finding()`이 카탈로그에 없는 규칙, 스냅샷에 없는 근거 조항, 카탈로그보다 높은 심각도를 거부(`FindingError`). 카드는 Finding을 더할 뿐(심각도 낮추기·지우기 없음). 증거는 FieldValue → Evidence 원문 인용을 붙인다.
- 기한(D-35): 날짜 단위. 경고 기준은 경과조치(해상 근거리 = 입항일, 일반 = 입항 전날, 항공 일반 = 입항일, 항공 근거리 = 운항일). 경과 → WARN, 남음 → SATISFIED. 러시아는 지역 판단 불가(사람 확인), 환적 건은 판단 불가 INFO를 같이 남김(D-20).
- 정정 기한(R-CORR-01): 중량 10% 초과 또는 포장개수 차이가 있을 때만 "제출 후 정정한다면 입항일 + 60일"을 표시(INFO). 하선결과 보고 대상이면 15일이라는 안내를 같이 붙임.
- 포장(R-PKG-01·02): 운송서류·P/L·화인 범위(D-38)를 비교. 포장종류 부호는 active alias 카드로만 확정, 시험(experimental) 카드 부호는 "후보"로만 보여 주고 판단 불가.
- 품명(R-DESC-01, D-39): 원문 금지 유형(의미 없는 문자만, 부지약관만, 광의어만). 광의어 목록은 DK-DESC-001.
- 특수화물코드(R-SGC-01, D-37): 위험물 IMDG 등급만 도출. 검역·보냉은 범위 밖 고정 표시.
- 서식 칸(R-SPEC-01, D-36): 필수 칸 누락 = 위반, 자릿수 초과 = INFO.
- 기대 결과는 `tests/expected/findings.yaml`. 결과(기준일 2026-12-11): 심은 오류 5/5를 법정 규칙만으로 탐지(C01 R-WT-01, C02 R-PKG-01, C03 R-ID-AWB-01, C04 R-SGC-01·R-DESC-01), C05 WARN·ERROR 0건, C01~C04는 PDF 그래프와 정답지 그래프 결과가 같음(C02 환적 INFO만 정답지에 칸이 없어 제외).

#### 3-2-1. 법령 스냅샷 (v0.5, 구현 2단계)

| 파일 | 내용 | 만드는 법 |
|---|---|---|
| `reference_data/legal/KCS-2026-53.yaml` | 고시 조항·별표1·별지 1/2/6호 기재요령 27건. 건마다 `source_id`, 조항 표시, 원문 텍스트, `snapshot_sha256`, 고시 번호·시행일, 원본 XML 해시 | `build_legal_snapshot.py fetch`(법제처 OPEN API, `LAW_OPEN_API_OC`) → `build`(네트워크·키 없이 원본 XML만 읽음, 재실행 시 바이트 단위 동일) |
| `reference_data/legal/standards.yaml` | ISO 6346, IATA Res 600a 출처와 공개된 계산 방법 요약(원문 복제 없음) | 수기 |
| `reference_data/legal/region_groups.yaml` | 근거리 지역: 해상(제8조①, 명시 5개, `open_ended: true`), 항공(제21조①, 해상 + 14개) + 기한 기준 시각 | 수기, 테스트가 원문 스냅샷에 국가명이 있는지 확인 |
| `reference_data/legal/imdg_classes.yaml` | IMDG 등급 20개(MSC.556(108)), QA/QP/RF/NO, 샘플용 UN 번호 4개 | 수기 |
| `reference_data/raw/law/KCS-2026-53/` | 원본 XML(git 제외), `SOURCE.md`(일련번호·sha256) | fetch |

- 조항 위치 문법: `art8(1)` 제8조제1항, `art13(1)4` 제13조제1항제4호, `art5.1` 제5조제1호(항 없는 조), `art48` 조 전체. 별지는 `FORM2:수하인`(항목 블록) 또는 `FORM2:all`(기재요령 전체).
- `manifest check`는 "원문에서 찾지 못한 근거"와 "스냅샷 해시 불일치"가 있으면 실패(종료 코드 1). 고시가 개정되면 build가 고시 번호 불일치로 멈추고, 카탈로그 source_id부터 바꾼다(RefreshLegalSource).
- 원문 확인으로 바뀐 것: 별지 제6호(항공 하우스)에는 특수화물코드·포장종류 부호 칸이 없다 → R-SGC-01, R-PKG-02는 SEA만. R-PKG-01·R-PARTY-01 근거는 제5조제1호(포장단위 관리)·제49조제3항(적재물품과 부합되게 작성)과 서식 항목으로 확정.

### 3-3. Action 검증 규칙과 권한

| 규칙 | 내용 |
|---|---|
| 근거 필수 | Evidence 없는 FieldValue, LegalSource 없는 Finding은 저장 거부 |
| 신선도 | `STALE` 규칙이 하나라도 쓰이면 `ApproveManifest` 차단 |
| 사람 전용 | `ConfirmField`, `OverrideFinding`, `ApproveManifest`는 actor=human만 가능. 에이전트 호출 시 거부 |
| 외부 발송 금지 | `DraftCorrectionRequest`는 초안 생성까지만. 메일 발송은 Action 밖(사람) |
| 재실행 한도 | LLM 시도가 값당 2회를 넘는 `ProposeExtraction`은 거부 |
| 지식 필수 로드 | 도메인 지식 컴파일에 실패하면 `RunValidation` 이후 모든 Action 차단 |
| 지식 정책 반영 | active `policy` 카드가 요구하는 승인자 역할(예: 위험물 건 수입팀장)이 아니면 `ApproveManifest` 거부 |
| 지식 활성화는 사람만 | `ActivateDomainKnowledge`·`RetireDomainKnowledge`는 actor=human(카드 Owner)만 가능 |

### 3-4. 라이트백(Write-back)

| 대상 | 방식 |
|---|---|
| 적하목록 입력 | 별지 제2호(해상)·제6호(항공) 항목 순서의 엑셀/CSV 생성. 회사 시스템 컬럼명이 다르면 `mappings/<system>.yaml`만 교체 |
| 검증 리포트 | 건별 `report.md`(또는 HTML): 결론, Finding 목록, 각 Finding의 조항 원문 인용과 서류 근거 위치, **적용된 사내 지식 카드 목록(ID·제목·작성자·상태)**, `note` 카드의 "담당자 참고", 재실행·UNKNOWN 값 목록 |
| 감사 이력 | `runs/<run_id>/action_log.jsonl`(append-only), `trace.json`(입력 해시, 규칙셋 버전, 출력 해시) |
| 파트너 정정요청 | 메일 초안 텍스트 |

#### 3-4-1. 구현 메모 (v1.0, 구현 7단계)

- 흐름: `manifest run <케이스> --as-of` → `runs/<케이스>_<기준일>_<입력 해시 8자>/`에 `manifest_draft.xlsx`(검토용 초안), `report.md`·`report.html`, `findings.json`, `trace.json`, `state.json`, `action_log.jsonl`. 사람 단계는 `manifest confirm`(칸 값 입력) / `override`(판단 결과 위험 감수·오탐, 사유코드 + 코멘트) / `approve`(이름 + 역할) / `export`(제출용 `manifest_<케이스>_<값 해시 8자>.xlsx`).
- 판단은 Action마다 같은 입력에서 다시 계산한다. 사람 입력만 `state.json`에 쌓인다. 입력 파일(PDF·shipment.yaml·회사 설정·열 배치)이 run 때와 다르거나 규칙·카드가 바뀌어 결과 해시가 다르면 모든 Action 거부. 사람 Action이 있는 실행은 다시 run할 수 없음.
- 칸 규격: `reference_data/legal/manifest_field_specs.yaml`(별지 제2호 35칸, 제6호 25칸, 원문 인용은 테스트로 확인). 칸 값: `export/entry.py`. 칸 상태 OK / EMPTY(조건부 빈칸) / INPUT(선사·회사 값 입력 필요) / CHECK(판단 결과 연결·값 미정·자릿수 초과) / CONFIRMED / ACCEPTED.
- 서류에 없는 칸(D-43): 포워더 상호·부호 `config/company.yaml`, MRN·MSN·선사 부호 `shipment.yaml`(없으면 INPUT), House 일련번호 0001 자동, 항공사 부호는 편명 앞 2자리, 화물구분 I(양하항 국내).
- 값은 서류 그대로(D-46). 위반과 연결된 칸은 CHECK로 표시만 하고, 바꾸는 것은 사람(`confirm`). 통지처 SAME AS CONSIGNEE는 해상은 수하인 내용, 항공은 별지 제6호 작성요령대로 SAME AS ABOVE(D-41). HS 6단위가 품목마다 다르면 빈칸 + CHECK(D-44). B/L 번호는 20자리로 검사, 표의 16자리 초과는 안내만(D-45). 당사자 주소·전화는 양식 파서가 당사자 칸에서 읽음(상호 다음 줄 ~ TEL 줄 전).
- 줄여 쓰기(D-42): 구두점 정리 → 약어표 카드 DK-PTY-002(`alias`, target `name_abbreviation`, 약어가 원래 표기보다 짧아야 컴파일 통과)를 긴 표기부터 필요한 만큼 → 그래도 넘으면 자르지 않고 CHECK. C04 43자 → 34자, C05 42자 → 26자.
- 엑셀(`export/xlsx.py`): 시트 3개(별지 칸 + 합계 / 칸별 근거 / 확인 필요), 값은 모두 문자열 셀, 색(노랑 입력 필요, 주황 확인 필요, 파랑 사람 확인), 셀 메모에 사유. 열 순서·제목은 `export/mappings/default.yaml`(필수 칸을 빼면 거부). 파일 바이트는 저장 시각 때문에 달라지므로 동일성은 칸 값 해시(`entry_hash`)로 본다.
- 리포트(`export/report.py`, D-48): 결론, 사람이 볼 판단 결과(서류 원문 + 법령 원문 500자까지), 기한, 충족 목록, 적용 카드(ID·제목·작성자·상태·쓰인 곳), 담당자 참고, 입력·확인 필요 칸, 바꿔 적은 칸, 못 읽은 값, 해시. 같은 Markdown을 HTML로도 만든다(브라우저로 바로 열기).
- 승인 조건(D-47): 미해결 ERROR 0, 처리 안 된 경고·판단 불가 0, 입력·확인 필요 칸 0, R-META-01 충족, active policy 카드의 역할(위험물 건 IMPORT_TEAM_LEAD). 설계 2-4의 "미해결 ERROR 0"보다 엄격(경고·판단 불가도 사람이 처리해야 승인). 승인 후 값 변경 불가, 승인한 값 해시와 같을 때만 출력, 같은 내용은 한 번만 출력.
- (v1.2) 스캔본(C05)은 에이전트 판독으로 끝까지 처리. 판독한 서류의 값은 출처에 `(AI 판독)` 표시, 리포트 머리에 판독자 모델·서류 목록, 리포트·엑셀에 판독 근거 이미지. 테스트는 C05도 서류 PDF 그래프로 확인.

### 3-5. 결정론 보장 장치

1. 입력 고정: 파일 SHA-256(`shipment.yaml` 포함), 규칙셋 버전, `as_of` 기준일, 설정 파일 해시, **knowledge_hash(적용된 카드 해시 목록)**를 `trace.json`에 기록. 지식이 바뀌면 결과가 바뀌는 것이 정상이며, 왜 바뀌었는지 추적된다
2. 추출 고정: 텍스트 PDF는 양식 파서(결정론). 스캔본·처음 보는 양식은 판독 파일(`readings/<파일해시16>-r<지침버전>.json`)을 재사용하고 판독 파일 해시를 입력에 넣는다(v1.2, 3-1-6). 프로그램은 AI를 부르지 않는다
3. 판단 고정: 순수 함수, Decimal, 정렬된 반복, 현재 시각 미사용
4. 출력 고정: JSON 정규화(키 정렬) 후 SHA-256. 엑셀도 문서 속성 시각·zip 항목 시각을 고정해 바이트까지 같다(v1.3, D-69)
5. 증명(v1.3, D-68): `manifest repro --n 100 --procs 10`. 케이스마다 새 프로세스 10개(PYTHONHASHSEED 1~10) × 10회, 실행마다 빈 결과 폴더. 판단·적하목록 값·지식·입력 해시와 findings/trace/state/report(md·html)/엑셀/근거 이미지/작업 기록을 비교하고, 작업 기록의 `at`(실제 시각)만 뺀다. 기준일·지식 카드·판독 파일을 하나씩 바꾸면 해시가 바뀌는지도 확인. 결과(2026-12-11): 텍스트 5건 + 스캔 시험 세트 5건 모두 100회 같은 값, 민감도 통과, 약 2분. 평소 테스트는 축소판, 100회는 `pytest -m repro100`

### 3-6. 사내 도메인 지식(지식 카드) 적용

#### 3-6-1. 저장 형식: 사람이 직접 쓰는 마크다운 카드

- 위치: `.agents/skills/manifest-builder/domain-knowledge/` (주제별 `.md` 파일, 진입점은 `INDEX.md`, 작성 규격은 `_SCHEMA.md`)
- 카드 1장 = `## <ID> <제목>` 제목 + `yaml` 코드 블록(코드가 읽는 부분) + 자유 서술(사람이 읽는 이유·배경)
- 현업 담당자는 텍스트 편집기로 카드를 추가·수정하고, 개발자는 코드를 고치지 않는다
- 파일명이 `_`로 시작하는 파일(`_SCHEMA.md`)은 컴파일 대상이 아니며, `_drafts/`의 카드는 draft로만 읽는다
- 예시 카드 12장(active 9, experimental 2, draft 1)이 샘플 C01~C05와 연결되어 있다. 목록은 `domain-knowledge/INDEX.md`

#### 3-6-2. 카드 유형

| type | 효과 | 판단에 사용 | 예시 카드 |
|---|---|---|---|
| `check` | `when` 참이면 Finding 추가(INFO/WARN/ERROR) 또는 기존 법정 Finding 심각도 상향 | 예 | DK-WT-001, DK-DG-001 |
| `policy` | Action 제출 기준 추가(승인자 역할, 추가 확인 항목) | 예 | DK-DG-002 |
| `alias` | 표기 → 표준값 매핑(포장단위 부호, 상호 표기) | 예(정규화) | DK-PKG-001, DK-PTY-001 |
| `vocabulary` | 단어 목록(품명 광의어 등) | 예 | DK-DESC-001 |
| `parser_hint` | 파트너 양식별 필드 위치·라벨 힌트 | 추출에만(스냅샷 키에 포함) | DK-PRT-001 |
| `note` | 코드로 옮기기 어려운 노하우 | **아니오.** 리포트 "담당자 참고"와 에이전트 설명에만 사용 | DK-PRT-002, DK-RGN-001 |

#### 3-6-3. 조건식(`when`)

- Python `eval`을 쓰지 않는다. `ast`로 파싱해 **허용 노드만** 통과시킨다: 비교(`== != > >= < <=`), `and/or/not`, `in`, 숫자·문자열 리터럴, 온톨로지 필드 경로(예: `transport_doc.gross_kg`), 허용 함수
- 허용 함수(1차): `weight_diff_ratio(a, b)`, `any_line(조건)`, `contains_any(text, 목록)`, `contains_word(text, 단어)`, `hs_startswith(hs, 접두목록)`, `vocab("DK-ID")`, `normalized(text)`, `mentions_any_line_item(text)`(CI 품목의 핵심 단어가 text에 있는지)
- 필드 경로가 온톨로지에 없거나 허용되지 않은 문법이면 컴파일 실패
- 값이 `UNKNOWN`인 필드를 참조하면 조건은 "판단 불가"로 처리하고 INFO로 표시(참/거짓을 추측하지 않음)

#### 3-6-4. "반드시 참고" 강제 장치

1. **실행 첫 단계 = 지식 컴파일.** `manifest run`은 시작 시 `compile_domain_knowledge()`를 호출하고, 아래 중 하나라도 실패하면 카드 ID·파일·줄 번호를 출력하고 종료한다. 지식을 건너뛰는 옵션은 두지 않는다.
   - YAML 스키마(필수 필드, 열거값)
   - ID 중복 없음, `REFINES` 대상 Rule 존재
   - `when`의 필드·함수가 허용 목록에 있음
   - `alias` 매핑 대상이 참조코드에 존재(예: 포장단위는 `package_types.csv`의 34개 부호 중 하나)
   - 같은 표기에 다른 표준값을 주는 alias 충돌 없음
   - **법령 완화 금지**: Finding 삭제·억제 효과를 가진 유형·키는 존재하지 않음(규격에 없는 키는 컴파일 거부), active 카드는 approved_by 필수. (v0.6 정정) 카드 `then.severity`가 대상 법정 Rule보다 낮은 것은 허용: 카드 Finding은 법정 Finding을 바꾸지 않고 따로 추가되기 때문(`_SCHEMA.md` 5장과 일치)
2. **스킬 기본 규칙(SKILL.md 첫 절차)**: "실행 전 `domain-knowledge/INDEX.md`를 읽는다. 리포트를 설명할 때 적용된 카드와 `note` 카드를 함께 전달한다. 카드와 법령이 충돌하면 법령을 따르고 충돌을 보고한다. 카드를 임의로 고치거나 활성화하지 않는다(초안은 `_drafts/`에만)."
3. **근거 체계 편입**: 카드로 생긴 Finding은 `CITES_KNOWLEDGE`로 카드 ID를, 카드가 `REFINES`하는 법정 Rule이 있으면 그 조항도 함께 인용한다.
4. **추적**: knowledge_hash와 적용 카드 목록을 `trace.json`에 기록(3-5).

#### 3-6-5. 우선순위와 상태

| 상태 | 적용 |
|---|---|
| `draft` | 적용 안 함(컴파일 검사만). 리포트 부록에 "미적용 초안" 목록 |
| `experimental` | Finding을 INFO로만 생성, policy는 경고만 |
| `active` | 카드에 적힌 심각도·정책 그대로 적용 |
| `retired` | 적용 안 함. 삭제하지 않고 보존(과거 실행 재현용) |

판단 우선순위: 법정 Rule(LegalSource) > active 카드 > experimental 카드. 건별 예외는 카드가 아니라 `OverrideFinding`(사유 필수)로만 처리한다.

#### 3-6-7. 구현 메모 (v0.6, 구현 3단계)

- 코드: `src/manifest_builder/knowledge/` — `cards.py`(마크다운 → 카드, 파일·줄 번호), `expr.py`(조건식 컴파일·3값 해석), `compiler.py`(규격 검사, KnowledgeBase, knowledge_hash), `apply.py`(그래프 1건에 적용 → KnowledgeHit 목록)
- 조건식: `ast` 허용 노드만. 숫자 리터럴은 소스 글자 그대로 Decimal. UNKNOWN은 Kleene 3값 논리로 전파. check 카드가 UNKNOWN이면 INFO "판단 불가", policy 카드가 UNKNOWN이면 승인 조건을 보수적으로 건다(D-2026-12-10-18)
- 적용 결과 유형: FINDING / POLICY / ALIAS_APPLIED / ALIAS_CANDIDATE(experimental alias, 값 안 바꿈) / PARSER_HINT / NOTE. 법정 Finding과 합치는 것은 6단계
- 파트너 식별: `reference_data/partners.yaml`(샘플 4개사). 운송서류 발행자명 접두 일치만(퍼지 매칭 없음). 못 찾으면 `scope.partner_id` 카드는 "범위 판단 불가"
- 기대값: `tests/expected/knowledge_hits.yaml`(케이스별 적용 카드, 기준일 2026-12-11). 정답지에는 카드 정보가 없어 사람이 확인한 값을 둔다
- `manifest check`가 카드 컴파일까지 수행하고, 승인자가 `(예시)`인 카드는 경고로 출력

#### 3-6-6. 지식 축적 루프

`OverrideFinding` 로그에서 같은 파트너·Rule·사유코드가 3회 이상 반복되면 에이전트가 `ProposeDomainKnowledge`로 `_drafts/`에 카드 초안을 만든다 → 카드 Owner가 내용을 다듬어 `ActivateDomainKnowledge`. 사람의 반복 판단이 문서화된 지식으로 옮겨진다.

3단계 산출물: 추출 파이프라인(근거 검사·1회 재실행 포함), 참조데이터·법령 스냅샷, 규칙 구현, 지식 카드 컴파일러·조건식 해석기, Action 검증 로직, Exporter, ActionLog

---

## 4단계. 애플리케이션/AI 배포 및 거버넌스 운영

### 4-1. 배포 형태

```
.agents/skills/manifest-builder/
  SKILL.md                  # 에이전트 작업 절차: 입력 받기 → run → 판독 → 보고 → 사람 확인(v1.3)
  references/
    reading_instructions.md # 판독 지침(버전 = READING_VERSION)
    rule_catalog.md         # 규칙-조항 대응표(자동 생성, skill_refs)
    field_spec_form2.md     # 별지 제2호 칸 요약(자동 생성)
    field_spec_form6.md     # 별지 제6호 칸 요약(자동 생성)
  domain-knowledge/         # 현업이 작성하는 사내 지식 카드(3-6)
    INDEX.md, _SCHEMA.md
    weight.md, packaging.md, description.md, dangerous_goods.md, parties.md, partners.md, region.md, locations.md
    _drafts/                # 에이전트가 제안한 미승인 초안
src/manifest_builder/
  ontology/                 # objects.yaml, links.yaml, enums.yaml, actions.yaml
  model/                    # loader.py(yaml → Pydantic), graph.py
  extract/                  # layout.py(pdfplumber), forms.py(양식 감지·파서), pipeline.py, reading.py(판독 검사·저장·변환), pages.py(페이지 이미지),
                            # values.py(verify_grounding), party.py, locations.py, hydrate.py(그래프), evaluate.py(정답지 비교)
  knowledge/                # cards.py, compiler.py(검사·완화 금지), expr.py(허용 조건식 해석기), apply.py
  rules/                    # catalog.yaml(규칙 메타데이터 원본), registry.py, impl.py(판단 함수 13개), checks.py, engine.py, legal.py
  actions/                  # workflow.py: run·confirm·override·approve·export, 사전 조건 검사, ActionLog
  export/                   # entry.py(칸 값), shorten.py, xlsx.py, report.py(md·html), evidence.py(판독 근거 이미지), mappings/default.yaml
  intake.py                 # manifest intake(3-1-7)
  repro.py                  # manifest repro(3-5)
  skill_refs.py             # 스킬 참고 문서 생성
  cli.py                    # manifest check / intake / extract / eval-extract / run / reading-tasks / submit-reading / confirm / override / approve / export / repro
config/
  company.yaml              # 우리 회사(포워더) 상호·부호(샘플은 가상 회사)
inbox/                      # intake가 만든 케이스 폴더(실제 서류, git 제외)
readings/                   # 에이전트 판독(파일해시-지침버전, 커밋)
runs/                       # 실행 결과·판독 작업·재현성 결과(git 제외)
reference_data/
  legal/                    # 고시 조항 스냅샷(KCS-2026-53.yaml) + 서식 칸 규격 + 표준·지역·IMDG
  codes/                    # locations_unlocode.csv, airports.csv, iata_city_codes.csv, country_names.csv, package_types.csv
  scripts/                  # build_legal_snapshot.py, build_location_refs.py
  raw/                      # 내려받은 원본(SOURCE.md 커밋, UN/LOCODE 원본은 git 제외)
  partners.yaml             # 해외 파트너
samples/<case_dir>/         # 텍스트 PDF 4건 + C05 스캔본, shipment.yaml, _answer_key.json
tests/
  fixtures/scanned/         # 스캔 시험 세트(make_scans.py) + C05 거친 변형본
  expected/                 # 케이스별 기대 판단·카드·적하목록 값
  test_*.py                 # 온톨로지·법령·카드·추출·판독·규칙·출력·상태·intake·repro·참고 문서
tools/make_scans.py         # 스캔 시험 세트 생성(바이트 재현)
docs/
  DESIGN_PLAN.md            # 본 문서
  DECISION_LOG.md           # 결정 기록
  MAINTENANCE.md            # 유지보수 매뉴얼(v1.3)
.env.example                # API 키 변수 목록(값 없음). 복사해서 .env로 사용(3-1-3)
```

- 실행 흐름(에이전트, 상세는 SKILL.md): `manifest check` + `domain-knowledge/INDEX.md` 읽기 → `manifest intake`(받은 서류 → 케이스 폴더) → `manifest run` → (스캔본이면) `reading-tasks` → 서류 1장당 판독 → `submit-reading` → `run` → `report.md` 요약 → `UNKNOWN`·ERROR·승인 조건만 사람에게 확인 요청 → 사람이 승인·Export
- 현업 UI: 1차는 Markdown/HTML 리포트(서류 원문 위치 링크 포함). 필요 시 2차로 간단한 검수 화면(Streamlit 등)

### 4-2. 거버넌스

| 대상 | Owner | 관리 항목 |
|---|---|---|
| 규칙(Rule) | 실무 책임자(예: 수입팀장) | 내용 승인, 상태 Experimental → Active → Deprecated |
| 법령 스냅샷(LegalSource) | 유지보수 담당 | 월 1회 또는 고시 개정 공지 시 `RefreshLegalSource`, diff 검토 |
| 참조코드 | 유지보수 담당 | 포장종류 부호, 항만코드 추가 |
| 매핑(Exporter) | 시스템 담당 | 회사 시스템 컬럼 변경 대응 |
| 사내 지식 카드(DomainKnowledge) | 카드별 Owner(주제 담당 실무자), 승인자(예: 수입팀장) | 작성·승인·상태 전환(draft → experimental → active → retired), 분기 1회 전체 검토 |
| ActionLog | 감사 | 삭제 불가, 보존 |

유지보수 매뉴얼(`docs/MAINTENANCE.md`, v1.3 작성)의 절차: 규칙 추가하는 법(함수 1개 + catalog 1줄 + 테스트 1개), 고시 개정 시 대응, 새 파트너 양식 파서 추가, 출력 컬럼 변경, **지식 카드 쓰는 법(코드 수정 없이 현업이 직접), 컴파일 오류 읽는 법, 재실행 비율이 높은 파트너의 파서 보강 절차**.

### 4-3. 점진적 확장 로드맵 (명사 재사용, 동사만 추가)

| 순서 | 다음 유스케이스 | 재사용 Object | 추가 요소 |
|---|---|---|---|
| 2 | 도착통지서(Arrival Notice) 초안 | Shipment, Party, Voyage | `DraftArrivalNotice` Action |
| 3 | 적하목록 정정신청서(별지 제9호) 초안 | Finding, Deadline | 정정사유 코드, `DraftCorrectionApplication` |
| 4 | 출항(수출) 하우스 적하목록 | 대부분 | 제43조 규칙(출항 근거리 범위가 입항과 다름), 별지 제4호·제8호 |
| 5 | 입항 후 화물진행 모니터링 | Shipment | UNI-PASS 조회 Function, 지연 알림 |

---

## 5. 구현 전 확인이 필요한 사항 (가정과 미확정)

| 항목 | 현재 가정 | 확인 방법 |
|---|---|---|
| 해상 근거리 범위의 "등" | 제8조제1항 단서는 "중국ㆍ일본ㆍ대만ㆍ홍콩ㆍ러시아 극동지역 등"으로 열린 목록 → 명시 국가만 근거리로 판정하고, 그 외 아시아 국가(예: 베트남 해상)는 일반 기한 적용 + "해석 확인 필요" INFO Finding. **근거(2026-12-10 확인):** "등"의 범위를 해석한 관세청 질의회신은 찾지 못함. 다만 관세청 자료는 입항 근거리를 5개 지역으로만 열거함(관세청 「기초부터 알고 보는 적하목록 정정 Q&A」 2015, 부산본부세관 「해상화물 적하목록 가이드」 2020). 출항 근거리는 제43조제3항제1호가 베트남 등 7개국을 별도로 추가하고, 2020 가이드도 출항 근거리를 "입항보다 범위가 넓음"으로 설명함 → 현재 가정(베트남 해상 입항 = 일반 지역) 유지 | 관세청 질의 또는 실무자 확인 |
| 적재 시각 | 서류에는 on-board 날짜만 있어 "적재 24시간 전"은 정확히 계산 불가 → 날짜 기준 추정치 + `is_estimate=true`. **확인 결과(2026-12-10):** 현행 고시(제2026-53호)에도 부칙 <제2011-7호> 제2조제1항이 남아 있음: 해상 입항 적재화물목록 제출시기(제8조제1항)는 "관세청장이 별도로 지정하는 날"부터 적용하고, 그 전에는 **선박 입항 24시간 전(근거리는 선박 입항 시까지)** 제출. 부산본부세관 가이드(2020)도 "선적 24시간전 제출제도는 유예 중", "원거리 입항 24시간 전 / 근거리 입항 전"으로 안내함. 2020년 이후 적용일 지정 공고는 찾지 못함 → 기한을 두 기준으로 산출: ① 고시 본문 기준(on-board 날짜 추정, `is_estimate=true`) ② 경과조치 기준(ETA 기준, 실무 기한 후보). ETA는 선사 스케줄 또는 Pre-alert에서 받는 입력값으로 추가(케이스별 `shipment.yaml`, 3-1-1 참조) | 관세청(125)에 유예 지속 여부 확인. 확인 전까지는 두 기한을 모두 표시하고 경과조치 기준(②)을 경고 기준으로 사용(v0.9, D-2026-12-10-35. 이전 가정 "이른 쪽"은 근거리 건이 모두 경과로 나와 대체) |
| 기한 시간대 | 적재항 현지시각 기준으로 표시하고 KST 병기 | 실무자 확인 |
| 관세청 포장종류 부호표 | **확보(2026-12-10).** 출처: 관세법령정보포털 CLIP > 편의기능 > 통계부호조회 > "포장종류코드"(34건, 2자리 영문, https://unipass.customs.go.kr/clip/hsinfosrch/openULS0201013Q.do). 근거: 별지 제2호서식 기재요령 "포장개수" = "관세청 통계부호표상의 포장종류 부호(A2)", 「무역통계 작성ㆍ교부 및 과세정보 제공 등에 관한 고시」 제5조(공개된 무역통계부호 사용 의무). 34건으로 `reference_data/codes/package_types.csv` 작성 완료. **주의:** 팔레트(PX/PL) 부호가 목록에 없음 → PALLET 표기 서류의 매핑 규칙 미정 | 팔레트 매핑(예: GT 또는 내포장 단위)은 실무자 확인. 부호표 변경 여부는 UNI-PASS 통계부호 API(`statsSgnTp=PCK_KCD`, CLIP의 통계부호구분 코드)로 재확인. 2026-12-10 조회 결과 34건이 CSV와 일치 |
| 포워더 영문부호 4자리 | 설정값으로 받음. 근거: 「화물운송주선업자의 등록 및 관리에 관한 고시」 별지 제1호서식(등록부호 = 영문 4자리, 중복 불가), 고시 제48조(업체부호를 등록한 화물운송주선업자만 작성ㆍ제출 가능) | 지원 회사 정보. 설정값은 공공데이터포털 "관세청_화물운송주선업자부호 업체명" OpenAPI로 등록 여부 검증 가능 |
| UN/LOCODE 항만코드 | **확보(2026-12-10).** UNECE 2025-1 원본(`reference_data/raw/unlocode/2025-1/`, git 제외, `SOURCE.md`에 sha256) → `reference_data/codes/locations_unlocode.csv`(항만·공항 기능 24,880행, `reference_data/scripts/build_location_refs.py`로 재생성, v0.8). **주의:** 2025-1 기준 CNSHA는 상하이 훙차오 공항, CNNGB는 닝보 리서 공항(기능 4만)이고 항만은 CNSGH/CNSHG, CNNBO/CNNBG다. 그러나 선사·포워더 B/L은 CNSHA·CNNGB를 항만으로 관행 사용(샘플 C01·C04도 동일) | **v0.8 처리:** 관행 코드는 사내 장소 카드 DK-LOC-001(예시 승인)로 항만 인정, 카드가 없으면 확인 불가. 기한 판정은 나라(CN)만 써서 결과 불변(D-2026-12-10-32). 적하목록 적재항 칸에 실제로 어떤 코드를 적는지 실무자 확인 |
| MRN/MSN/HSN | **MRN·MSN:** 선사 소관(MRN = 연도 2 + 선사부호 4 + 일련번호 4 + 입출항구분 1, MSN = 선사가 부여한 Master B/L 일련번호 4자리) → "선사 제공 필요" 칸 유지. **HSN: 수정.** 별지 제2호서식 기재요령상 "화물운송주선업자(포워더)가 부여한 House B/L 단위의 4자리 일련번호"(0001~9999)이므로 선사 제공 대상이 아님 → Master B/L별로 시스템이 자동 채번. 화물관리번호 = MRN + MSN + HSN | MRN/MSN은 선사 데이터 연동 시 채움. HSN 채번 규칙(MSN별 순번, 재사용 금지 범위)은 실무자 확인 |
| 중계사업자 경유 제출 | 2020년 길라잡이 기준 | 현행 여부 확인 |
| LLM 사용 범위 | 텍스트 PDF는 양식 파서만으로 처리 목표, LLM은 스캔·비정형 보조 | 1차 구현 후 정확도로 판단 |
| 지식 카드 조건식 함수 범위 | 3-6-3의 8개 함수로 시작. 카드 작성 요청이 들어오면 함수 단위로 추가(추가 시 테스트 필수) | 현업이 실제로 쓰려는 카드 10장 수집 후 재검토 |
| 카드 승인 권한자 | 주제별 Owner 작성 + 수입팀장 승인(가정) | 지원 회사 조직 확인 |
| 팔레트 포장단위 매핑 | 미정 → `DK-PKG-002`(status: draft)로 자리만 만들어 둠. 확정되면 카드만 고치면 됨 | 실무자 확인 |
| 당사자 불일치 심각도 | **확정(2026-12-10, 사용자, D-2026-12-10-08):** R-PARTY-01은 WARN. 원문에는 "서류 간 당사자 일치"를 직접 요구하는 조항이 없고, 제49조제3항(적재물품과 부합되게 작성)과 별지 서식의 수하인·송하인·통지처 항목만 근거. 수하인이 지시식("TO ORDER")이면 WARN, 통지처가 비면 함께 알림(D-2026-12-10-10) | 실무자에게 지시식 수하인·통지처 SAME AS 처리 확인 |
| 규칙·카드 담당자 | **미정 유지(2026-12-10, 사용자).** 카탈로그 owner 전부 `미정` | 지원 회사 조직 확인 후 지정 |
| 항공 하우스 서식 칸 | 별지 제6호에는 특수화물코드·포장종류 부호 칸이 없음 → 항공 위험물·포장종류는 하우스 적하목록 검사 대상에서 제외(Master·별도 신고 영역) | 실무자 확인 |
| 별지 서식 원문 오기·차이 | 별지 제6호 통지처의 10자리 항목 설명이 "전화번호 또는 FAX번호"로 중복 기재(해상 서식은 "사업자등록번호"). 수하인 주소는 해상 C, 항공 M | 사업자등록번호로 해석. 관세청 확인 가능하면 확인 |
| 특수화물코드 복수 기재 형식 | 원문은 "해당코드를 전부 기재"만 있고 구분자·자리 배분(AN..4) 규정 없음 → **임시로 쉼표 구분**(D-2026-12-10-07) | 실무자 확인 |
| 러시아 극동지역 범위 | 원문에 범위 정의 없음 → **러시아 적재 건은 근거리 여부를 자동 판정하지 않고 사람이 확인**(D-2026-12-10-09) | 실무자 확인 |
| ISO 6346 판 | 2026-11 5판 발행. 체크디짓 방식은 이전 판과 같다고 가정(원문 미구매, D-2026-12-10-11) | 필요 시 원문 확인 |
| 근거 매칭 정규화 범위 | NFKC·공백·대소문자·따옴표·하이픈만. 판독 글자 보정(0/O 등)은 하지 않음. (v1.2 측정) 스캔 시험 세트 6건 틀림 0·확인 불가 0 | 실제 사무실 스캔본(손글씨·도장·팩스)과 다른 모델로 재측정 |

## 6. 구현 순서(제안)

1. 온톨로지 YAML + Pydantic 로더 + 규칙 레지스트리 뼈대 **(완료 2026-12-10, 테스트 26개 통과)**
2. 법령·서식 스냅샷과 참조코드 작성 **(완료 2026-12-10, 테스트 53개 통과, 미해결 근거 0건)**
3. 지식 카드 파서·컴파일러·조건식 해석기(예시 카드가 컴파일되고, 완화 카드는 거부되는지까지) **(완료 2026-12-10, 테스트 108개 통과, 케이스별 적용 카드 5/5 일치)**
4. 텍스트 PDF 양식 파서(C01~C04) → 정답지 100% 맞추기 **(완료 2026-12-10, 199/199 일치, 테스트 126개 통과)**. 추가: 두 줄 상호(v0.7.1), 항구·공항 표기 해석(v0.8, 테스트 199개)
5. ~~LLM 추출 + 1회 재실행~~ → 에이전트 판독(3-1-6) **(완료 2026-12-11, 스캔 시험 세트 6건 틀림 0·확인 불가 0, 심은 오류 5/5·오탐 0, 테스트 317개 통과)**
6. 규칙 13개 + 카드 적용 → 오류 5/5 탐지, 오탐 0, 케이스별 적용 카드 일치(CQ14) **(완료 2026-12-10, 법정 규칙만으로 5/5, C05 WARN·ERROR 0건, 100회 결과 해시 동일, 테스트 251개 통과)**
7. Exporter(별지 2/6 엑셀) + 리포트 + ActionLog **(완료 2026-12-10, 리포트 Markdown·HTML, 승인·출력 Action, 테스트 287개 통과)**
8. 스캔본(C05) OCR 경로 **(완료 2026-12-10, RapidOCR. v1.2에서 에이전트 판독으로 대체, 태그 `ocr-rapidocr-v1`)**
9. 100회 재현성 테스트, SKILL.md, MAINTENANCE.md **(완료 2026-12-11, 케이스 10개 × 100회 바이트까지 동일·민감도 통과, 입력 받기 `manifest intake` 추가, SKILL.md 실행 시험(다른 모델 에이전트가 문서만으로 스캔 건 처리, 판독 51/51), 테스트 341개 통과)**
