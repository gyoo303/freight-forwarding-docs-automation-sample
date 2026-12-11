# 샘플 수입 선적서류 세트 (5건)

포워더 수입 실무에서 해외 파트너가 보내오는 Pre-alert 서류(운송서류 + Commercial Invoice + Packing List)를 실무 양식 그대로 재현한 테스트용 입력 파일입니다.
**모든 회사명, 선박명, 항공편, 번호는 가상입니다.** 각 문서 하단에 `SAMPLE DOCUMENT - FICTITIOUS PARTIES` 문구가 들어가 있습니다.

## 양식 근거

| 서류 | 기준 양식 | 비고 |
|---|---|---|
| House B/L 양식 A | FIATA FBL(Multimodal Transport B/L) 칸 구성 | 포워더가 운송인으로 발행하는 형태. FIATA 로고·약관 원문은 복제하지 않음 |
| House B/L 양식 B | 선사형 "Combined Transport B/L" 칸 구성(번호 매김 박스) | 다른 파트너사 양식이라는 가정. 양식이 달라도 같은 데이터로 뽑히는지 테스트 |
| House AWB | IATA Resolution 600a 박스 배치(Shipper, Consignee, Routing, Rate 칸 등) | 상단 MAWB 번호 표기, 체적중량(6000) 반영한 Chargeable Weight |
| Commercial Invoice | 한국무역협회(KITA) 실무서식 항목 구성(①~⑯) | |
| Packing List | 한국무역협회(KITA) 실무서식 항목 구성(①~⑯) | 포장번호 구간, N.W./G.W./CBM |

번호 체계도 실제 규칙을 따릅니다.
- 컨테이너 번호: ISO 6346 체크디짓이 맞게 생성됨
- MAWB 번호: 항공사 3자리 + 일련번호 7자리 + 체크디짓(일련번호 mod 7)

## 케이스 구성과 심어둔 오류

| 케이스 | 경로 / 형태 | 운송서류 양식 | 심어둔 오류(정답) |
|---|---|---|---|
| C01 | 상하이 -> 부산, 해상 FCL 40'HC, 가구 | HBL 양식 A | HBL 총중량 7,260kg vs P/L 6,260kg (약 16% 차이, 10% 초과) |
| C02 | 함부르크 -> 부산, 해상 LCL(싱가포르 환적), 펌프 | HBL 양식 B | HBL 포장수량 12 CASES vs P/L·화인 14 CASES |
| C03 | 프랑크푸르트 -> 인천, 항공 콘솔, 정밀계측기 부품 | House AWB | MAWB 체크디짓 오류(999-87654321, 올바른 값 ...4). 수하인 상호 끝 마침표 차이는 **오류 아님**(오탐 방지 테스트) |
| C04 | 닝보 -> 인천, 해상 FCL 20'GP, 전기자전거 배터리 | HBL 양식 A | CI/PL은 UN3480(리튬이온배터리, Class 9)인데 HBL은 "E-BIKE PARTS"로 포괄 기재, 위험물 표기 없음 |
| C05 | 호치민(캣라이) -> 부산, 해상 FCL 40'GP, 면 티셔츠 | HBL 양식 B | 오류 없음(정상건). **3종 모두 스캔 이미지 PDF**라 텍스트 레이어가 없음. 에이전트 판독으로 읽음(판독 결과는 `readings/`, 설계 3-1-6). C01~C04 스캔본 시험 세트는 `tests/fixtures/scanned/`(`tools/make_scans.py`) |

근거리/일반 지역(중국발 vs 독일·베트남발), 해상/항공, FCL/LCL, 일반화물/위험물, 텍스트 PDF/스캔본이 고루 섞이도록 구성했습니다.

## 폴더 구조

```
samples/
  C01_SEA-FCL_CNSHA-KRPUS/
    C01_HBL_MHSHA26120418.pdf
    C01_CI_MD-2612-0417.pdf
    C01_PL_MD-2612-0417.pdf
    _answer_key.json        <- 정답지: 올바르게 추출했을 때의 값 + 심어둔 오류 목록
  C02_... C03_... C04_... C05_...
  generator/                <- 재생성용 소스(케이스 데이터, HTML 템플릿, 빌드 스크립트)
```

`_answer_key.json`은 자동화 결과를 채점하는 기준입니다. 추출 정확도와 검증 결과(오류를 잡았는지, 오탐이 없는지)를 이 파일과 비교하면 됩니다.

## 재생성

`generator/cases.js`에서 값을 바꾸거나 케이스를 추가한 뒤, `cases.js + templates.js + build.js`를 합쳐 Chromium 환경에서 `buildAll({ page, fs, pdf, ROOT, TMP })`를 실행하면 PDF와 정답지가 다시 만들어집니다. 라인 아이템이 유일한 원천이라 CI/PL 합계는 자동 계산되고, 운송서류에만 `hblOverrides`로 오류를 주입합니다.
