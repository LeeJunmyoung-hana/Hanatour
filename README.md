# 하나투어 전용 패키지 일정표 (미니앱)

하나투어 패키지 상품 링크(또는 상품코드)만 넣으면 **상품 요약 + 일차별 초간단 일정 + 카톡 공유용 텍스트 + 카톡용 일정표 이미지 + 고객 안내용 준비사항 + A4 1장 인쇄용 엑셀·워드**로 정리해 주는 미니앱.

원본 `mini-apps/package-itinerary/`(전 여행사 지원)를 복제해 **하나투어 전용**으로 바꾼 버전이다. 원본 폴더는 손대지 않았다.

## 이 버전의 차이

| 항목 | 내용 |
| --- | --- |
| 지원 링크 | 하나투어만 — `hanatour.com`, `m.hanatour.com`, `hanatour.co.kr`(+ 하위 도메인), 또는 하나투어 상품코드(예: `CSP184270101KE1`) |
| 타사 차단(백엔드) | 모두투어·노랑풍선·교원투어·참좋은여행 등 타사 URL, 기타 도메인, 하나투어를 흉내 낸 도메인은 **HTTP 400** + `하나투어 상품 링크만 생성할 수 있습니다. 타사 여행사 링크는 지원하지 않습니다.` (파싱을 시작하지 않음) |
| 타사 차단(프론트) | 입력값을 먼저 검사해 타사 URL이면 안내 말풍선만 띄우고 `api/parse` 를 호출하지 않음 |
| 타사 파서 | 없음. `parsers_other.py` 를 포함하지 않고, 붙여넣기 정리 기능만 `parsers_text.py` 로 분리 |
| 브랜딩 | 화면 제목·헤더·입력창 안내·푸터·이미지 문구를 `하나투어 전용 패키지 일정표` 로 통일. 예시 칩도 하나투어 상품 2개만 |
| 그대로 유지 | 1080px PNG 일정표 이미지 생성·저장·공유, 카톡 텍스트 복사(execCommand + 텍스트 시트 폴백), 고객 안내용 여행 준비사항(여권·보조배터리·일반 수하물 문구 없이 현지 반입 불가 물품만), 최근 조회, 포함/불포함/미팅 정보 |

## 파일

| 파일 | 역할 |
| --- | --- |
| `index.html` | 화면 + `PkgPoster`(캔버스 일정표 이미지 생성기) + 하나투어 전용 입력 검사 + 엑셀/워드 버튼 |
| `app.py` | Flask 백엔드 — `/api/load`, `/api/parse`(하나투어 전용·타사 400), `/api/paste`, `/api/guide`, `/api/export/xlsx`, `/api/export/docx` |
| `export_office.py` | A4 1장 인쇄용 `.xlsx`·`.docx` 생성 (openpyxl · python-docx · Pillow) |
| `guide.py` | 고객 안내용 여행 준비사항 문구 생성(날씨 Open-Meteo·시차·전압·준비물·입국/세관) |
| `parsers_hanatour.py` | 하나투어 상품 파서 (gw.hanatour.com 공개 API) |
| `parsers_text.py` | 붙여넣기 일정 글 정리 파서 |
| `requirements.txt` / `Procfile` / `render.yaml` | 배포용 (`gunicorn app:app`) |

## 사용하는 하나투어 엔드포인트

상품 URL: `https://www.hanatour.com/trp/pkg/CHPC0PKG0200M200?pkgCd=XXXX&ptnCd=YYYY` (모바일 `m.hanatour.com/trp/pkg/CHPC0PKG0200M100?...`)

- `POST https://gw.hanatour.com/package/pkg/api/common/pkgcomprod/getPkgProdInfo/v1.00` — 상품명·기간·성인가·유류할증료·항공·포함/불포함
- `POST https://gw.hanatour.com/package/pkg/api/common/pkgcomprod/getPkgProdItnrInfo/v1.00` — 일차별 일정·식사·도시 이동·호텔·미팅

로그인 없이 조회되고 1초 안팎에 응답한다.

## 검증 (2026-12-04)

- `app.test_client()` 로 하나투어 실제 상품 `CSP184270101KE1` 조회 → **HTTP 200, ok=True** (시솽반나/쿤밍 5일 · 3박 5일 · 1,669,000원 · 5일차 일정).
- 타사·기타 URL 8건(모두투어 2, 노랑풍선, 교원투어, 참좋은여행, google.com, 스킴 없는 타사 주소, `hanatour.com.evil.example`) → 모두 **HTTP 400** + 지정 안내 문구.
- `m.hanatour.com` 주소, 상품코드만 입력 → 200. 하나투어 홈(상품코드 없음) → 400.
- `/api/guide` 상품 연동·직접 입력 모두 200.
- `index.html` 에 `navigator.clipboard` 문자열 0건(주석 포함). `alert(`·`confirm(`·`prompt(` 0건.
- 페이지 스크립트 2블록 esprima 문법 검사 통과, quickjs + 가짜 캔버스로 `PkgPoster.render()` 1080×2357 생성, `renderResult()` 카드(가격·일정·준비사항·이미지 버튼·카톡 복사) 모두 렌더, 타사 URL 입력 시 프론트 차단 동작(fetch 미호출) 확인.

## 엑셀 · 워드 (A4 1장 인쇄)

결과 카드의 **📊 엑셀(.xlsx)** / **📄 워드(.docx)** 버튼을 누르면, 지금 화면의 일정을 A4 한 장에 맞춘 인쇄용 파일로 즉시 내려받는다(서버에서 생성).

- **엔드포인트**: `POST /api/export/xlsx`, `POST /api/export/docx` — 본문 `{"data": <파싱 결과>}`
- **응답**: `Content-Type` 은 각각 `…spreadsheetml.sheet` / `…wordprocessingml.document`, `Content-Disposition: attachment; filename="itinerary.xlsx"; filename*=UTF-8''…`(한글 파일명)
- **엑셀**: A4 세로 · `fitToPage` + `fitToWidth=1`·`fitToHeight=1`(가로/세로 1페이지) · 여백 0.35/0.4in · 맑은 고딕 · 헤더 `#5E2BB8`. 구성은 ① 상품명 ② 요약 표(여행사·상품코드 / 출발·기간 / 성인 1인 / 항공편 / 미팅 / 참고) ③ 관광지 사진 2~3장 ④ 일차별 표(일차 | 도시/지역 | 주요 일정 | 식사·숙박, 글자 수 기준 행 높이 계산) ⑤ 하단 안내.
- **워드**: A4(210×297mm) · 여백 10~11mm · 제목 14pt / 요약·일정 8.5pt · 표 셀 여백 최소화 · `w:eastAsia=맑은 고딕`. 같은 구성에 사진은 가로 3.9cm × 세로 2.6cm 로 한 줄 배치.
- **긴 일정**: 엑셀은 `fitToPage` 가 한 장으로 축소한다(9일 이상은 글씨가 작아짐). 워드는 9일 이상이면 글자·사진을 자동으로 줄여(8→7pt, 사진 2.2cm) 13일까지 한 장에 담고, 그보다 길면 두 장이 된다.
- **크기 상한**: 응답이 180KB 를 넘으면(사진 때문) 사진을 빼고 다시 만들어 미니앱 백엔드 응답 한도(192KB) 안에 들어오게 한다. 5일 상품 기준 엑셀 68KB · 워드 98KB.
- **사진**: 파싱 결과의 `images`(상품 대표 이미지) → 없으면 `spot_images`(일차별 관광지 사진) 순서로 최대 3장. 내려받기는 2.6초 타임아웃·병렬, 320×214 썸네일(JPEG)로 줄여 넣는다. 실패·URL 없음·로고 크기(200px 미만)는 조용히 건너뛰고 파일은 정상 생성된다.

## 검증 (2026-12-05)

- 실제 하나투어 상품 `CSP184270101KE1` 파싱 결과를 `app.test_client()` 로 POST → `/api/export/xlsx`·`/api/export/docx` **200 OK**, `openpyxl`·`python-docx` 로 다시 열어 읽힘.
- `paperSize=9`(A4) · `orientation=portrait` · `pageSetUpPr.fitToPage=True` · `fitToWidth=1` · `fitToHeight=1` · 여백 0.35/0.4 확인. 행 높이 합계 424pt < 인쇄 가능 784pt(1페이지).
- 사진 3장 삽입 확인(엑셀 `ws._images=3`, 워드 `inline_shapes=3`, 높이 26.0mm). 깨진 URL·이미지 필드 없음 → 200 + 사진 건너뜀(fallback), 빈 본문 → 400.
- `index.html` 두 `<script>` 블록 esprima 통과, quickjs 가짜 DOM 스모크: 결과 HTML 에 `data-office` 버튼 2개 → 클릭 시 `api/export/xlsx`·`api/export/docx` 호출 → `<a download>` 클릭 + 토스트 문구 확인.

## 제약

- 요청당 10초 제한 → 조회 예산 8.2초(`/api/parse`), 준비사항 예산 7.5초(`/api/guide`).
- 가격·일정은 조회 시점 기준(대표 출발일). 미니앱 페이지는 외부 CDN·외부 폰트를 쓰지 않는다.
