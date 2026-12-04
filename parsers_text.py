"""붙여넣기(텍스트) 일정 정리 파서 — 하나투어 전용 미니앱용.

타사 여행사 파서는 이 앱에 들어오지 않는다(하나투어 전용).
이 파일은 상품 페이지의 일정 글을 붙여넣었을 때 '1일차 / 2일차' 구분과
식사·숙박·이동 줄을 읽어 일정표 데이터로 바꾸는 기능만 담당한다.
"""
import html
import re

INFO_WORDS = (
    "정보", "안내", "유의", "주의", "절차", "서류", "준비물", "규정", "방법",
    "필수", "읽어", "연락처", "비상", "세관", "통관", "환전", "매너", "복장",
    "체크", "여행 전", "여행전", "출입국", "입국심사", "비자", "수화물",
    "알아두", "챙기", "설명", "소개", "꿀팁", "필독", "참고", "라운지",
)


def _strip_tags(text):
    if not text:
        return ""
    text = re.sub(r"<br\s*/?>", " / ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip(" /·-")


def _won(n):
    try:
        n = int(float(n))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _is_info(text):
    return any(w in (text or "") for w in INFO_WORDS)


def _common(source, name, url, code):
    return {
        "source": source,
        "source_name": name,
        "url": url,
        "code": code,
        "title": "",
        "subtitle": "",
        "days": None,
        "nights": None,
        "duration_text": "",
        "cities": [],
        "tags": [],
        "price": {"adult": None, "base": None, "fuel": None, "tax": None, "note": None, "dep_date": None},
        "flights": [],
        "included": [],
        "excluded": [],
        "meeting": "",
        "meeting_dt": None,
        "min_dep": None,
        "itinerary": [],
        "images": [],
        "spot_images": [],
        "fetched_note": None,
    }


# ------------------------------------------------- 텍스트 붙여넣기 정리
DAY_RE = re.compile(r"(?:(?<=\n)|^)\s*(?:제\s*)?(\d{1,2})\s*(?:일차|일\s*차|DAY)\s*[:.\-]?", re.I)


def _split_days(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    marks = list(DAY_RE.finditer(text))
    if not marks:
        return []
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((int(m.group(1)), text[m.end():end]))
    return out


def _meals_in(lines):
    meals = {}
    for line in lines:
        for slot in ("조식", "중식", "석식"):
            # 같은 줄에 '조식: - 중식: 현지식' 처럼 이어 붙은 경우 다음 표기 앞에서 끊는다
            mm = re.search(
                slot + r"\s*[:：]?\s*(.+?)(?=\s*(?:조식|중식|석식)\s*[:：]|$)", line
            )
            if mm and slot not in meals:
                v = mm.group(1).strip(" -·:/")
                if v and len(v) <= 40:
                    meals[slot] = v
    return meals


def _days_from_text(text):
    days = []
    prev_city = ""
    for day_no, body in _split_days(text):
        lines = [l.strip(" \t·•-") for l in body.split("\n")]
        lines = [l for l in lines if l]
        spots, notes, moves = [], [], []
        city = ""
        for line in lines:
            if len(line) > 60:
                continue
            if re.search(r"(조식|중식|석식|숙박|호텔)\s*[:：]", line):
                continue
            arrow = re.search(r"^\s*([^\d\s][^→\-]{0,18}?)\s*(?:→|->|~)\s*([^\d\s][^→]{0,18}?)\s*(?:\(([^)]{0,10})\))?\s*$", line)
            if arrow:
                moves.append({"from": arrow.group(1).strip(), "to": arrow.group(2).strip(), "by": (arrow.group(3) or "").strip()})
                city = arrow.group(2).strip()
                continue
            if re.search(r"(미팅|출발|도착|이동|휴식|귀환|투숙|공항|체크아웃)", line):
                if len(line) <= 24:
                    notes.append(line)
                    pm = re.match(r"^([가-힣]{2,12})\s*(?:출발|도착)", line)
                    if pm and not city:
                        city = pm.group(1)
                continue
            if _is_info(line):
                continue
            spots.append(line)
        hotel = ""
        for line in lines:
            mm = re.search(r"(?:숙박|호텔)\s*[:：]\s*(.+)", line)
            if mm:
                hotel = mm.group(1).strip()[:60]
                break
        if not city:
            city = prev_city
        prev_city = city
        days.append(
            {
                "day": day_no,
                "date": None,
                "dow": "",
                "city": city,
                "spots": spots[:6],
                "meals": _meals_in(lines),
                "hotels": [{"name": hotel, "grade": ""}] if hotel else [],
                "moves": moves[:2],
                "notes": notes[:3],
            }
        )
    return days


def parse_text(text, budget=5.0):
    text = (text or "").strip()
    if len(text) < 20:
        raise ValueError("붙여넣은 내용이 너무 짧아요. 상품 페이지의 일정 부분을 통째로 붙여넣어 주세요.")
    plain = text.replace("\r\n", "\n")
    data = _common("text", "붙여넣기", "", "")

    lines = [l.strip() for l in plain.split("\n") if l.strip()]
    data["title"] = lines[0][:80] if lines else "붙여넣은 일정"

    m = re.search(r"(\d)\s*박\s*(\d)\s*일", plain)
    if m:
        data["nights"], data["days"] = int(m.group(1)), int(m.group(2))
        data["duration_text"] = "%s박 %s일" % m.groups()

    price = None
    pm = re.search(r"성인[^\d]{0,20}([\d,]{6,})\s*원", plain) or re.search(r"([\d,]{6,})\s*원", plain)
    if pm:
        price = _won(pm.group(1).replace(",", ""))
    fuel = None
    fm = re.search(r"유류[^\d]{0,6}([\d,]{3,})\s*원", plain)
    if fm:
        fuel = _won(fm.group(1).replace(",", ""))
    data["price"] = {
        "adult": price,
        "base": price,
        "fuel": fuel,
        "tax": None,
        "note": ("유류할증료 %s원" % format(fuel, ",")) if fuel else None,
        "dep_date": None,
        "return_date": None,
        "child": None,
        "infant": None,
    }

    dep = re.search(r"(20\d{2})[.\-년]\s*(\d{1,2})[.\-월]\s*(\d{1,2})", plain)
    if dep:
        data["price"]["dep_date"] = "%s.%02d.%02d" % (dep.group(1), int(dep.group(2)), int(dep.group(3)))

    fnos = re.findall(r"\b([A-Z]{2}\d{3,4})\b", plain)
    if fnos:
        data["flights"].append(
            {
                "airline": "",
                "flight": fnos[0],
                "from": "",
                "to": "",
                "from_apt": "",
                "to_apt": "",
                "dep_time": "",
                "arr_time": "",
                "dep_date": data["price"]["dep_date"],
                "arr_date": None,
            }
        )

    tags = []
    for kw in ("노쇼핑", "노옵션", "노팁"):
        if kw in plain:
            tags.append(kw)
    for h in re.findall(r"#([^\s#]+)", data["title"]):
        tags.append(h)
    data["tags"] = tags[:6]

    data["itinerary"] = _days_from_text(plain)
    if data["itinerary"]:
        data["days"] = data["days"] or len(data["itinerary"])
    else:
        raise ValueError("일차 구분(예: 1일차, 2일차)을 찾지 못했어요. 일정 부분을 그대로 붙여넣어 주세요.")
    return data
