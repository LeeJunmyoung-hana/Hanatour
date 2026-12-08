"""취소료 약관 데이터.

엑셀·워드 인쇄물의 2페이지(취소료 약관)에 들어갈 취소료 구간표를 만든다.

- 하나투어 상품: 게이트웨이 API
  POST /package/pkg/api/common/pkgcomprod/getPkgRefnMtr/v1.00
  의 취소료 규정(cnclRuleItmList)을 그대로 쓴다. 상품별 특별약관이 있으면
  제목에 그 사실을 밝힌다. 응답의 괄호 안 날짜는 특정 출발일 기준이라
  인쇄물에는 '출발 N일 전' 구간만 남긴다.
- 그 밖의 상품(타사 링크·API 실패): 국외여행표준약관(공정거래위원회 고시)
  소비자분쟁해결규정의 기본 취소료 구간표를 쓰고, 특별약관에 따라 달라질 수
  있다는 한 줄을 덧붙인다.
"""
from __future__ import annotations

import html
import re

import requests

REFN_PATH = "/package/pkg/api/common/pkgcomprod/getPkgRefnMtr/v1.00"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
    ),
    "Content-Type": "application/json",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.hanatour.com",
    "Referer": "https://www.hanatour.com/",
}

# 국외여행표준약관 제16조(소비자분쟁해결규정) 기본 취소료 구간
STANDARD_ROWS = [
    ("출발 30일 전까지", "계약금 환급"),
    ("출발 29~20일 전", "여행요금의 10%"),
    ("출발 19~10일 전", "여행요금의 15%"),
    ("출발 9~8일 전", "여행요금의 20%"),
    ("출발 7~1일 전", "여행요금의 30%"),
    ("출발 당일", "여행요금의 50%"),
]

BASE_NOTES = [
    "취소료는 여행요금(상품가)을 기준으로 산정하며, 항공권 발권·호텔 예약 확정 "
    "이후에는 해당 업체의 실제 취소 수수료가 추가로 발생할 수 있습니다.",
    "취소 접수 시점은 영업일 기준으로 확인하며, 출발일과 영업일 계산에 따라 "
    "적용 구간이 달라질 수 있습니다.",
]

FALLBACK_NOTE = (
    "본 상품의 특별약관 여부에 따라 실제 취소료가 다를 수 있으니 "
    "확정서·상품 페이지를 확인해 주세요."
)

ILLNESS_NOTE = (
    "출발 전 상해·질병·입원 등 부득이한 사유로 취소하는 경우 진단서 등 증빙을 "
    "제출하면 환불이 가능합니다. (출발일 기준 7일 이내 제출)"
)

TAG_RE = re.compile(r"<[^>]+>")


def _text(raw):
    """API 의 HTML 조각을 한 줄 평문으로."""
    s = TAG_RE.sub("", raw or "")
    s = html.unescape(s)
    s = s.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip()


def _period(sentence):
    """'가. 여행개시 30일전(~30)까지 통보시' → '출발 30일 전까지'."""
    s = sentence
    m = re.search(r"(\d+)\s*일\s*전\s*\(\s*~\s*(\d+)\s*\)\s*까지", s)
    if m:
        return "출발 %s일 전까지" % m.group(2)
    m = re.search(r"(\d+)\s*일\s*전\s*\(\s*(\d+)\s*[~∼\-]\s*(\d+)\s*\)\s*까지", s)
    if m:
        return "출발 %s~%s일 전" % (m.group(2), m.group(3))
    m = re.search(r"(\d+)\s*일\s*전\s*까지", s)
    if m:
        return "출발 %s일 전까지" % m.group(1)
    if "당일" in s:
        return "출발 당일"
    return ""


def _fee(sentence):
    """'…: 여행요금의 10% 배상' → '여행요금의 10%'."""
    tail = re.split(r"[:：]", sentence)[-1].strip()
    tail = tail.replace("배상", "").strip()
    tail = re.sub(r"\s+", " ", tail)
    tail = re.sub(r"^계약금\s*환급$", "계약금 환급", tail)
    tail = re.sub(r"^계약금환급$", "계약금 환급", tail)
    return tail


def _rows_from_items(items):
    rows, seen = [], set()
    for it in items or []:
        raw = _text(it.get("data") if isinstance(it, dict) else it)
        if not raw or ":" not in raw:
            continue
        when = _period(raw)
        fee = _fee(raw)
        if not when or not fee or when in seen:
            continue
        seen.add(when)
        rows.append({"when": when, "fee": fee})
    return rows


def standard(basis_note=True):
    """타사·API 실패 시 쓰는 기본 취소료 표."""
    return {
        "basis": "국외여행 표준약관 제16조",
        "rows": [{"when": w, "fee": f} for w, f in STANDARD_ROWS],
        "notes": BASE_NOTES + ([FALLBACK_NOTE] if basis_note else []),
        "fallback": True,
    }


def hanatour(code, timeout=3.0):
    """하나투어 상품의 실제 취소료 규정. 실패하면 None."""
    if not code:
        return None
    try:
        r = requests.post(
            "https://gw.hanatour.com" + REFN_PATH,
            json={"pkgCd": code, "ptnCd": ""},
            headers=HEADERS,
            timeout=timeout,
        )
        if r.status_code >= 400:
            return None
        data = (r.json() or {}).get("data") or {}
        prod = ((data.get("ctrcInfoBcVo") or {}).get("prodCtrcInfoBcVo") or {})
        cncl = prod.get("cnclRuleInfoBcVo") or {}
        rows = _rows_from_items(cncl.get("cnclRuleItmList"))
        if len(rows) < 2:
            return None
        special = bool(prod.get("spclRuleInfoBcVo") or cncl.get("cnclPntyInfoBcVo"))
        basis = "상품 특별약관" if special else "국외여행 표준약관 제16조"
        notes = list(BASE_NOTES)
        rmk = _text(cncl.get("cnclRuleRmk"))
        notes.append(ILLNESS_NOTE if "진단서" in rmk else FALLBACK_NOTE)
        return {
            "basis": basis,
            "rows": rows,
            "notes": notes,
            "fallback": False,
        }
    except Exception:
        return None


def build(data):
    """상품 데이터에 맞는 취소료 약관 dict."""
    data = data or {}
    if data.get("source") == "hanatour":
        got = hanatour(data.get("code"))
        if got:
            return got
    return standard()


def ensure(data):
    """data['cancel_policy'] 가 없으면 채워 넣는다(요청 dict 를 그대로 쓴다)."""
    if not isinstance(data, dict):
        return data
    if isinstance(data.get("cancel_policy"), dict) and data["cancel_policy"].get("rows"):
        return data
    data["cancel_policy"] = build(data)
    return data
