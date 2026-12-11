"""하나투어 전용 패키지 일정표 — 백엔드.

하나투어 상품 URL(또는 하나투어 상품코드)만 받아 '아주 간단한 일정표'로 정리한다.
타사 여행사(모두투어·노랑풍선·교원투어·참좋은여행 등) 링크는 HTTP 400 으로 막는다.
타사 파서 모듈은 이 앱에 포함하지 않는다.

/api/parse  : 하나투어 상품 URL 조회 후 파싱 (타사·기타 도메인은 400)
/api/paste  : 붙여넣은 일정 글 정리 (여행사 무관, 링크 아님)
/api/guide  : 고객 안내용 여행 준비사항(날씨·시차·준비물) 문구
/api/terms  : 취소 약관 구분(국외여행 표준약관 / 상품 특별약관) — 예약 직후 안내 문구용
/api/load   : 첫 화면용 예시 목록
/api/export/xlsx : 정리된 일정 → A4 2장 인쇄용 엑셀 (1p 일정표 + 2p 취소료 약관)
/api/export/docx : 정리된 일정 → A4 2장 인쇄용 워드 (1p 일정표 + 2p 취소료 약관)
"""
import os
import re
import time
import traceback
from urllib.parse import quote, urlparse

import requests
from flask import Flask, jsonify, request

import export_office
import guide
import parsers_hanatour
import parsers_text
import cancel_policy

app = Flask(__name__)

# 인쇄용 파일 브랜드 색 (하나투어 포인트 색)
BRAND_COLOR = "#5E2BB8"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

DATA_DIR = os.environ.get("DATA_DIR") or os.getcwd()

# 10초 제한 안에서 안전하게 끝내기 위한 조회 예산
LOOKUP_BUDGET = 8.2

BRAND = "하나투어 전용 패키지 일정표"

# 하나투어로 인정하는 도메인 (www / m 등 하위 도메인 포함)
HANATOUR_DOMAINS = ("hanatour.com", "hanatour.co.kr")

# 하나투어 상품코드 형식 (예: CSP184270101KE1, AVP326260901VNA)
HANATOUR_CODE_RE = re.compile(r"^[A-Za-z]{3}\d{9}[A-Za-z0-9]{3}$")

# 하나투어 상품 상세 페이지 기본 주소 (상품코드만 넣었을 때)
HANA_PKG_URL = "https://www.hanatour.com/trp/pkg/CHPC0PKG0200M200?pkgCd=%s"

BLOCK_MESSAGE = "하나투어 상품 링크만 생성할 수 있습니다. 타사 여행사 링크는 지원하지 않습니다."
BLOCK_HINT = "하나투어 상품 상세 페이지 주소(...?pkgCd=XXXX)나 상품코드만 넣어 주세요."

SAMPLES = [
    {
        "label": "하나투어 · 시솽반나/쿤밍 5일",
        "source": "hanatour",
        "url": "https://www.hanatour.com/trp/pkg/CHPC0PKG0200M200?pkgCd=CSP184270101KE1",
    },
    {
        "label": "하나투어 · 나트랑/무이네 5일",
        "source": "hanatour",
        "url": "https://www.hanatour.com/trp/pkg/CHPC0PKG0200M200?pkgCd=AVP326260901VNA",
    },
]

SUPPORTED = {"hanatour": "하나투어"}


def _host(url):
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def _is_hanatour_host(host):
    host = (host or "").lower().strip(".")
    if not host:
        return False
    for d in HANATOUR_DOMAINS:
        if host == d or host.endswith("." + d):
            return True
    return False


def _has_pkg_code(url):
    return bool(re.search(r"pkgCd=[A-Za-z0-9]+", url, re.I))


def _norm_url(url):
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    return url


def _looks_like_url(text):
    return bool(re.match(r"^(https?://)?[\w.-]+\.[a-z]{2,}(/|$|\?)", text.strip(), re.I))


def _error(message, hint=None, source=None, status=200):
    return jsonify(ok=False, error=message, hint=hint, source=source), status


def _blocked():
    """타사·기타 도메인 차단 응답 (HTTP 400)."""
    return _error(BLOCK_MESSAGE, BLOCK_HINT, None, 400)


@app.get("/api/load")
def load():
    return jsonify(
        brand=BRAND,
        samples=SAMPLES,
        supported=SUPPORTED,
        max_history=20,
        note="가격·일정은 조회한 시점의 하나투어 상품 페이지 기준입니다.",
    )


@app.post("/api/parse")
def parse_url():
    started = time.time()
    body = request.get_json(silent=True) or {}
    raw = (body.get("url") or "").strip()

    if not raw:
        return _error(
            "하나투어 상품 링크를 넣어 주세요.",
            "예: https://www.hanatour.com/trp/pkg/CHPC0PKG0200M200?pkgCd=CSP184270101KE1",
            None,
            400,
        )
    if len(raw) > 600:
        return _error("링크가 너무 길어요. 하나투어 상품 주소만 넣어 주세요.", None, None, 400)

    text = raw

    # 1) 상품코드만 넣은 경우 (예: CSP184270101KE1)
    if not _looks_like_url(text) and not text.lower().startswith("http"):
        code = text.replace(" ", "")
        if HANATOUR_CODE_RE.match(code):
            url = HANA_PKG_URL % code
        else:
            return _error(
                "주소 형태가 아니에요.",
                "하나투어 상품 링크(...?pkgCd=XXXX) 또는 상품코드(예: CSP184270101KE1)를 넣어 주세요.",
                None,
                400,
            )
    else:
        # 2) URL 인 경우 — 하나투어 도메인만 통과
        url = _norm_url(text)
        if not _is_hanatour_host(_host(url)):
            return _blocked()
        if not _has_pkg_code(url):
            # 하나투어 홈/목록 주소처럼 상품코드가 없는 경우
            return _error(
                "하나투어 상품 주소가 아니에요.",
                "상품 상세 페이지의 주소 전체를 넣어 주세요. (예: …?pkgCd=CSP184270101KE1)",
                "hanatour",
                400,
            )

    # 여기부터는 하나투어 상품만 지나온다. 타사 파서는 호출하지 않는다.
    budget = max(3.0, LOOKUP_BUDGET - (time.time() - started))
    source = "hanatour"

    try:
        data = parsers_hanatour.parse(url, budget=budget)
    except requests.exceptions.Timeout:
        return _error(
            "하나투어 페이지 응답이 늦어 10초 안에 못 끝냈어요.",
            "잠시 후 다시 눌러 보시거나, '내용 붙여넣기' 탭에 일정을 붙여넣어 주세요.",
            source,
        )
    except requests.exceptions.ConnectionError:
        return _error("하나투어 사이트에 연결하지 못했어요.", "잠시 후 다시 시도해 주세요.", source)
    except requests.exceptions.HTTPError as exc:
        return _error(
            "상품 페이지를 열지 못했어요. (HTTP %s)" % getattr(getattr(exc, "response", None), "status_code", ""),
            "주소가 정확한지 확인해 주시고, 계속 안 되면 '내용 붙여넣기' 탭을 이용해 주세요.",
            source,
        )
    except ValueError as exc:
        return _error(
            str(exc),
            "주소가 정확한지 확인해 주시고, 계속 안 되면 '내용 붙여넣기' 탭을 이용해 주세요.",
            source,
        )
    except Exception:
        traceback.print_exc()
        return _error(
            "일정을 정리하다 문제가 생겼어요.",
            "잠시 후 다시 시도하시거나, '내용 붙여넣기' 탭에 일정을 붙여넣어 주세요.",
            source,
        )

    if not data.get("itinerary"):
        return _error(
            "하나투어 상품에서 일차별 일정을 찾지 못했어요.",
            "'내용 붙여넣기' 탭에 일정 부분을 붙여넣으면 자동으로 정리해 드려요.",
            source,
        )

    if not data.get("title_main"):
        t = data.get("title") or ""
        data["title_main"] = re.split(r"\s+#", t)[0].strip() or t

    # 이미 지난 출발일(판매 종료) 상품인지 표시
    dep = (data.get("price") or {}).get("dep_date")
    today = time.strftime("%Y.%m.%d")
    if dep and re.match(r"\d{4}\.\d{2}\.\d{2}$", dep) and dep < today:
        data["past_departure"] = True

    if data.get("duration_text"):
        data["duration_text"] = re.sub(
            r"(\d+)\s*박\s*(\d+)\s*일", r"\1박 \2일", data["duration_text"]
        )

    data["elapsed"] = round(time.time() - started, 2)
    data["fetched_at"] = time.strftime("%Y-%m-%d %H:%M")
    return jsonify(ok=True, data=data)


@app.post("/api/paste")
def parse_paste():
    body = request.get_json(silent=True) or {}
    text = body.get("text") or ""
    if len(text) > 120000:
        return _error("붙여넣은 내용이 너무 길어요. 일정 부분만 잘라서 넣어 주세요.")
    try:
        data = parsers_text.parse_text(text)
    except ValueError as exc:
        return _error(str(exc), "1일차, 2일차처럼 일차 구분이 보이게 붙여넣어 주세요.")
    except Exception:
        traceback.print_exc()
        return _error("붙여넣은 내용을 정리하지 못했어요.", "일정 부분을 조금 더 넣어 다시 시도해 주세요.")
    data["fetched_at"] = time.strftime("%Y-%m-%d %H:%M")
    data["elapsed"] = None
    data["title_main"] = re.split(r"\s+#", data.get("title") or "")[0].strip() or data.get("title", "")
    return jsonify(ok=True, data=data)


@app.post("/api/guide")
def guide_text():
    """상품 요약 → 고객에게 보낼 '여행 준비사항' 텍스트."""
    started = time.time()
    body = request.get_json(silent=True) or {}

    cities = body.get("cities") or []
    flights = body.get("flights") or []
    ctx = {
        "cities": cities if isinstance(cities, list) else [],
        "title": body.get("title") or "",
        "dep_date": body.get("dep_date"),
        "days": body.get("days"),
        "nights": body.get("nights"),
        "duration_text": body.get("duration_text") or "",
        "meeting": body.get("meeting") or "",
        "meeting_dt": body.get("meeting_dt") or "",
        "flights": flights if isinstance(flights, list) else [],
        "dest": (body.get("dest") or "").strip(),
    }
    try:
        result = guide.build_guide(ctx, budget=7.5)
    except Exception:
        traceback.print_exc()
        return _error(
            "준비사항 문구를 만들지 못했어요.",
            "잠시 후 다시 시도해 주세요.",
        )
    result["elapsed"] = round(time.time() - started, 2)
    return jsonify(ok=True, **result)


@app.post("/api/terms")
def terms():
    """취소 약관 구분 — 예약 직후 안내 문구의 '취소 시 적용 약관' 줄에 쓴다."""
    body = request.get_json(silent=True) or {}
    ctx = {"source": body.get("source") or "", "code": body.get("code") or ""}
    try:
        pol = cancel_policy.build(ctx)
    except Exception:
        traceback.print_exc()
        return _error("취소 약관 정보를 확인하지 못했어요.", "잠시 후 다시 시도해 주세요.")
    return jsonify(
        ok=True,
        basis=pol.get("basis") or "",
        fallback=bool(pol.get("fallback")),
        rows=len(pol.get("rows") or []),
    )


def _attachment(blob, filename, mime, ascii_name):
    """한글 파일명(filename*)과 ASCII 파일명(filename)을 함께 붙인 첨부 응답."""
    resp = app.response_class(blob, mimetype=mime)
    resp.headers["Content-Disposition"] = (
        'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (ascii_name, quote(filename))
    )
    resp.headers["Content-Length"] = str(len(blob))
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _export_data():
    """요청 본문에서 정리된 상품 데이터(dict)를 꺼낸다. 없으면 (None, 오류응답)."""
    body = request.get_json(silent=True) or {}
    data = body.get("data")
    if not isinstance(data, dict) or not data:
        return None, (jsonify(ok=False, error="내보낼 일정 데이터가 없어요.", hint="일정표를 먼저 조회해 주세요."), 400)
    return data, None


@app.post("/api/export/xlsx")
def export_xlsx():
    data, err = _export_data()
    if err:
        return err
    try:
        blob = export_office.build_xlsx(data, brand_color=BRAND_COLOR)
        if len(blob) > export_office.MAX_FILE_BYTES:  # 사진 때문에 커지면 작은 사진으로 다시
            blob = export_office.build_xlsx(data, brand_color=BRAND_COLOR, photo_scale=0.78)
        if len(blob) > export_office.MAX_FILE_BYTES:  # 그래도 커지면 사진 없이
            blob = export_office.build_xlsx(
                export_office.without_images(data), brand_color=BRAND_COLOR
            )
    except Exception:
        traceback.print_exc()
        return jsonify(ok=False, error="엑셀 파일을 만들지 못했어요.", hint="잠시 후 다시 시도해 주세요."), 500
    return _attachment(blob, export_office.xlsx_filename(data), XLSX_MIME, "itinerary.xlsx")


@app.post("/api/export/docx")
def export_docx():
    data, err = _export_data()
    if err:
        return err
    try:
        blob = export_office.build_docx(data, brand_color=BRAND_COLOR)
        if len(blob) > export_office.MAX_FILE_BYTES:  # 사진 때문에 커지면 작은 사진으로 다시
            blob = export_office.build_docx(data, brand_color=BRAND_COLOR, photo_scale=0.78)
        if len(blob) > export_office.MAX_FILE_BYTES:  # 그래도 커지면 사진 없이
            blob = export_office.build_docx(
                export_office.without_images(data), brand_color=BRAND_COLOR
            )
    except Exception:
        traceback.print_exc()
        return jsonify(ok=False, error="워드 파일을 만들지 못했어요.", hint="잠시 후 다시 시도해 주세요."), 500
    return _attachment(blob, export_office.docx_filename(data), DOCX_MIME, "itinerary.docx")


@app.get("/")
def home():
    # 로컬 미리보기용 (미니앱은 index.html 을 직접 화면으로 띄운다)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
    with open(path, encoding="utf-8") as f:
        return app.response_class(f.read(), mimetype="text/html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
