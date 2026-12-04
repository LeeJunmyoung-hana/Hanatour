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
- **디자인**: 여행사 브로슈어 톤. 상단 브랜드 컬러 바(`#5E2BB8`) + 포인트 라인(`#08D1D9`), 여행사 배지·상품코드, 상품명, 부제 → `상품 개요` 2열 카드(라벨 연한 틴트) → `여행 일정` 표. 표 선은 진한 검정 격자 대신 연한 쿨그레이(`#CBD5E1` 테두리 / `#E2E8F0`·`#EDF0F4` 내부선)만 쓰고, 섹션 제목 아래에 브랜드 굵은 구분선을 둔다. 맑은 고딕 통일.
- **일정 구조(공통)**: 열은 `일차 | 도시/이동 | 상세 일정 | 식사` 4개. 각 일차는 **2행**으로, 주 행에 `1일차`(＋날짜)·도시·상세 일정 불릿·식사(`조:… 중:… 석:…`)를 넣고 **바로 아래 숙박 행**에 `🏨 숙박 | 호텔명(등급) · 예정 호텔`을 연한 배경(`#F8F7FC`)으로 넣는다. `일차`와 `식사` 칸은 두 행에 걸쳐 세로 병합. 호텔이 없으면 마지막 날 심야 귀국편은 `기내박`, 그 밖에는 `숙소 미정`.
- **사진 없음**: 관광지 사진·상품 이미지는 넣지 않는다(요청). 그만큼 행 높이·셀 여백을 넓게 쓴다. 이미지 다운로드 로직 자체가 없어 파일이 가볍다(5일 기준 엑셀 8KB · 워드 39KB).
- **엑셀**: A4 세로 · `fitToPage` + `fitToWidth=1`·`fitToHeight=1` · 여백 0.35/0.4in · 인쇄 영역 `A1:D<마지막>` · 눈금선 숨김. 행 높이는 글자 수로 계산하고, 짧은 일정은 남는 높이를 일정 행에 나눠 A4를 고르게 채운다(목표 254mm, 아래 20mm 여유). 일차 칸은 `1일차`·`01.01(금)` 두 줄(브랜드 굵게).
- **워드**: A4(210×297mm) · 여백 상하 10mm/좌우 11mm · 본문 폭 188mm. 헤더 밴드(브랜드 배경 + 하단 포인트 라인), 요약 표, 일정 표(폭 17/25/102/44mm) 순. `w:eastAsia=맑은 고딕`, 셀 여백 40~84dxa, 일차·식사 세로 병합은 `w:vMerge`. 손으로 만든 `tcBorders`·`shd`·`tblBorders`·`pBdr` 는 OOXML 자식 순서에 맞춰 넣는다.
- **긴 일정**: 워드는 일정 길이에 따라 글자 크기·여백 6단계(`9.4 → 6.1pt`)와 하루 방문지 줄 수(6 → 2개)를 자동으로 줄여 **13일까지 한 장**에 담는다(9일 6.9pt·11일 6.4pt·13일 6.1pt). 그보다 길면 두 장. 엑셀은 `fitToPage` 가 한 장으로 축소한다.
- **크기 상한**: 응답이 180KB 를 넘으면 `without_images()` 로 한 번 더 만든다(현재는 사진이 없어 실제로는 걸리지 않음).

## 검증 (2026-12-05, 새 디자인)

- **실제 상품**: `CSP184270101KE1`(시솽반나/쿤밍 5일)을 `app.test_client()` 로 조회 → `/api/export/xlsx`·`/api/export/docx` **200 OK**(8KB / 39KB).
- **구조**: 엑셀 `ws._images=0` · A4 세로 · `fitToPage`/`fitToWidth=1`/`fitToHeight=1` · 4열 · 일차 세로 병합 5개 · `🏨 숙박` 라벨 5개와 호텔명 기입 5/5 · 식사 `조:/중:/석:` 열. 행 높이 합계 744pt < 인쇄 가능 786pt(1페이지).
- **워드**: `inline_shapes=0`, `w:drawing` 없음, A4, 표 3개(헤더·요약·일정), 일정 표 `1+2×일차`행, `w:vMerge` 10개(일차·식사), 표 폭 188mm. `tcPr`·`pPr`·`trPr`·`tblPr` 자식 순서 검사 통과.
- **회귀**: 9일 유럽·붙여넣기(3일)·빈 데이터·4개사 5일 상품 fixture 로도 두 앱 모두 생성 성공, 사진 0장. 하루 방문지 6개·호텔 2곳이 반복되는 9일 유럽 일정도 6.9pt 로 한 장에 들어간다.
- **프론트**: `index.html` 안내 문구를 `A4 한 장에 맞춰 깔끔하게 인쇄되는 일정표 파일이에요.` 로 교체(두 앱 동일).
- 샘플: `downloads/패키지일정표_시솽반나쿤밍5일_엑셀_v2.xlsx` · `…_워드_v2.docx`.

## 제약

- 요청당 10초 제한 → 조회 예산 8.2초(`/api/parse`), 준비사항 예산 7.5초(`/api/guide`).
- 가격·일정은 조회 시점 기준(대표 출발일). 미니앱 페이지는 외부 CDN·외부 폰트를 쓰지 않는다.
