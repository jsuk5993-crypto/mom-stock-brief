"""
인터넷 없이 화면 디자인만 확인하기 위한 '예시 자료'.
숫자와 기사는 모두 지어낸 것이며, 화면 맨 위에 '예시 자료'라고 표시된다.
"""
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent


def series(start, drift, vol, n=130, seed=1):
    random.seed(seed)
    d, out, p = date(2026, 2, 20), [], start
    closes = []
    while len(out) < n + 60:
        d += timedelta(days=1)
        if d.weekday() >= 5:
            continue
        p *= 1 + drift + random.gauss(0, vol)
        closes.append(p)
        out.append([d.isoformat(), p, None, None, random.randint(8, 30) * 1e5])
    for i, r in enumerate(out):
        if i >= 19:
            r[2] = sum(closes[i - 19:i + 1]) / 20
        if i >= 59:
            r[3] = sum(closes[i - 59:i + 1]) / 60
    return out[-n:]


def news(prefix, titles):
    return [{"id": i + 1, "제목": t, "언론사": "예시신문", "시각": f"2026-12-01 0{7 - i // 3}:{(i * 7) % 60:02d}",
             "링크": "#"} for i, t in enumerate(titles)]


def stock(code, name, market, start, drift, vol, seed, titles, ai, holding=None, cur="KRW"):
    s = series(start, drift, vol, seed=seed)
    last, prev = s[-1][1], s[-2][1]
    closes = [r[1] for r in s]
    hi, lo = max(closes) * 1.01, min(closes) * 0.99
    out = {
        "code": code, "name": name, "market": market, "currency": cur,
        "price": {"last": last, "prev": prev, "diff": last - prev, "pct": (last / prev - 1) * 100, "date": s[-1][0]},
        "price_meta": {"source": "네이버금융" if market == "KR" else "야후 파이낸스", "url": "#", "as_of": s[-1][0],
                       "note": "예시 자료", "error": ""},
        "cross": {"status": "match", "date": s[-2][0], "a_name": "네이버금융" if market == "KR" else "야후 파이낸스",
                  "a_value": prev, "b_name": "야후 파이낸스" if market == "KR" else "Stooq", "b_value": prev, "diff_pct": 0.0},
        "series": s,
        "ind": {"ma20": s[-1][2], "ma60": s[-1][3], "rsi": 58.0, "high52": hi, "low52": lo,
                "pos52": (last - lo) / (hi - lo) * 100, "vol_ratio": 1.3,
                "ret": {"1주": 2.1, "1개월": 5.4, "3개월": -1.8, "1년": 23.5},
                "facts": ["지금 가격은 최근 20일 평균보다 위에 있습니다.",
                          "20일 평균이 60일 평균보다 높습니다 (최근 흐름이 더 좋은 편).",
                          "RSI 58: 과열도 침체도 아닌 보통 구간입니다 (30~70).",
                          f"1년 중 가장 쌌던 값을 0, 가장 비쌌던 값을 100이라 하면 지금은 {(last - lo) / (hi - lo) * 100:.0f} 위치입니다."]},
        "fundamental": {"meta": {"source": "한국거래소(KRX)" if market == "KR" else "야후 파이낸스", "url": "#",
                                 "as_of": s[-1][0], "note": "", "error": ""},
                        "values": {"시가총액": last * 5.9e9 if market == "KR" else 3.4e12, "PER": 14.2, "PBR": 1.3,
                                   "배당수익률(%)": 1.9}},
        "news": news(name, titles), "news_meta": {"source": "구글 뉴스", "url": "#", "as_of": "", "note": "", "error": ""},
        "ai": ai,
        "links": {"네이버 증권": "#", "전자공시(DART)": "#"} if market == "KR" else {"야후 파이낸스": "#", "미국 공시(SEC)": "#"},
    }
    if market == "KR":
        out["flow"] = {"meta": {"source": "한국거래소(KRX) 투자자별 거래실적", "url": "#", "as_of": s[-1][0], "note": "", "error": ""},
                       "sum20": {"개인": -3.1e11, "외국인": 4.2e11, "기관": -1.1e11}}
        out["disclosures"] = {"meta": {"source": "금융감독원 전자공시(DART)", "url": "#", "as_of": "", "note": "", "error": ""},
                              "items": [{"날짜": "2026-11-27", "공시 제목": "기업설명회(IR) 개최 (예시)", "제출인": name, "원문": "#"},
                                        {"날짜": "2026-11-14", "공시 제목": "분기보고서 (2026.09) (예시)", "제출인": name, "원문": "#"}]}
    if holding:
        out["holding"] = holding
    return out


def write():
    ai1 = {"headline": "밤사이 미국 반도체 주식이 약했던 영향으로 1% 넘게 내렸어요.", "headline_refs": [1, 2],
           "good": [{"text": "반도체 수출이 석 달째 늘었다는 발표가 있었습니다.", "refs": [2]},
                    {"text": "외국인 투자자가 최근 20일 동안 더 많이 샀습니다.", "refs": [4]}],
           "worry": [{"text": "원/달러 환율이 크게 움직여 수출 기업 이익이 흔들릴 수 있다는 기사가 있습니다.", "refs": [3]}],
           "watch": ["1월 초 4분기 잠정실적(회사가 번 돈 미리 발표)", "20일 평균 가격 아래로 내려가는지"],
           "if_up": "반도체 수요가 계속 늘고 수출 숫자가 좋게 나오면 오를 힘이 생길 수 있습니다.",
           "if_down": "환율이 불안하거나 미국 기술주가 약해지면 함께 내릴 수 있습니다.", "scenario_refs": [2, 3],
           "questions": ["이 회사를 몇 년 가지고 갈 생각인가요, 몇 달인가요?", "지금 가진 주식 중 한 회사 비중이 너무 크지는 않나요?"]}
    ai2 = {"headline": "인공지능용 메모리 주문이 이어진다는 보도에 1% 넘게 올랐어요.", "headline_refs": [1],
           "good": [{"text": "고대역폭 메모리(인공지능용 메모리) 주문이 이어진다는 보도가 있습니다.", "refs": [1]}],
           "worry": [], "watch": ["1월 말 실적발표"], "if_up": "인공지능용 메모리 주문이 계속되면 도움이 될 수 있습니다.",
           "if_down": "반도체 업황이 꺾였다는 신호가 나오면 부담이 될 수 있습니다.", "scenario_refs": [1], "questions": []}
    ai3 = {"headline": "중국 판매가 줄었다는 보도가 나오며 1% 넘게 내렸어요.", "headline_refs": [2],
           "good": [{"text": "연말 판매가 예상보다 좋다는 분석 기사가 있습니다.", "refs": [1]}],
           "worry": [{"text": "중국 판매가 줄었다는 보도가 있습니다.", "refs": [2]}],
           "watch": ["다음 실적발표 2027-01-29"], "if_up": "연말 판매가 좋게 확인되면 힘이 될 수 있습니다.",
           "if_down": "중국 판매 부진이 이어지면 부담이 될 수 있습니다.", "scenario_refs": [1, 2],
           "questions": ["달러로 사는 주식이라 환율도 수익에 영향을 준다는 점을 고려했나요?"]}
    data = {
        "sample": True, "generated_at": "2026-12-01 08:30", "owner": "어머니",
        "market": [{"name": n, "last": v, "pct": p, "series": [v * (1 + 0.01 * math.sin(i / 3) + 0.002 * i) for i in range(22)],
                    "meta": {"source": "FinanceDataReader", "url": "#", "as_of": "", "note": "", "error": ""}}
                   for n, v, p in [("코스피", 2950.12, 0.84), ("코스닥", 872.4, -0.31), ("S&P 500", 6120.5, 0.42),
                                   ("나스닥", 20110.2, 0.77), ("원/달러 환율", 1388.5, -0.12)]],
        "world": {"items": news("w", ["미국 중앙은행, 금리 동결 시사", "반도체 수출 석 달 연속 증가", "국제 유가 하락세",
                                       "원/달러 환율 1,380원대", "중국 소비 지표 부진"]) and [
            {**n, "group": g} for n, g in zip(news("w", ["미국 중앙은행, 금리 동결 시사", "반도체 수출 석 달 연속 증가",
                                                          "국제 유가 하락세", "원/달러 환율 1,380원대", "중국 소비 지표 부진"]),
                                               ["해외 경제", "국내 경제", "해외 경제", "증시·환율", "해외 경제"])],
                  "ai": {"summary": "미국 금리가 당분간 그대로일 거라는 소식에 시장 분위기는 차분한 편입니다. 반도체 수출이 늘어 국내 대형주에는 반가운 소식이 있었습니다.",
                         "summary_refs": [1, 2],
                         "items": [{"title": "미국 금리, 당분간 그대로", "explain": "미국 중앙은행이 금리를 바로 내리지 않겠다는 뜻을 비쳤습니다. 금리가 높게 유지되면 주식보다 예금 매력이 커져 주가에 부담이 될 수 있습니다.", "related": [], "refs": [1]},
                                   {"title": "반도체 수출 계속 늘어", "explain": "한국 반도체 수출이 석 달째 늘었습니다. 반도체 회사들의 이익이 좋아질 수 있다는 신호로 읽힙니다.", "related": ["삼성전자", "SK하이닉스"], "refs": [2]},
                                   {"title": "기름값 내려가", "explain": "국제 유가가 내렸습니다. 항공·운송 회사 비용이 줄어드는 반면 정유 회사에는 부담입니다.", "related": [], "refs": [3]}]},
                  "meta": {}},
        "stocks": [
            stock("005930", "삼성전자", "KR", 52000, 0.0015, 0.016, 3,
                  ["미국 반도체주 강세에 국내 반도체 동반 상승", "반도체 수출 석 달 연속 증가", "환율 변동성 확대, 수출기업 부담",
                   "외국인 반도체 대형주 순매수 이어져", "삼성전자 신제품 공개 예정"], ai1,
                  holding={"avg_price": 61000, "qty": 120, "target": 78000, "stop": 56000}),
            stock("000660", "SK하이닉스", "KR", 160000, 0.001, 0.02, 7,
                  ["AI 메모리 주문 이어진다", "메모리 가격 동향 점검"], ai2),
            stock("AAPL", "애플", "US", 210, 0.0012, 0.013, 11,
                  ["연말 판매 기대감", "중국 판매 감소 보도"], ai3, cur="USD",
                  holding={"avg_price": 185.0, "qty": 30}),
        ],
        "ai_status": "AI 정리: 예시",
    }
    data["market"] = sample_market()
    data["world"] = sample_world()
    add_scores(data)
    data["universe"] = {"rows": [["005930", "삼성전자", "코스피", 80336, -1.22], ["000660", "SK하이닉스", "코스피", 171200, 1.22],
                                 ["035720", "카카오", "코스피", 41250, 0.85], ["035420", "NAVER", "코스피", 212000, -0.47],
                                 ["005380", "현대차", "코스피", 228500, 1.11], ["247540", "에코프로비엠", "코스닥", 118400, -2.3],
                                 ["028300", "HLB", "코스닥", 64800, 3.4], ["006400", "삼성SDI", "코스피", 251000, -0.8],
                                 ["207940", "삼성바이오로직스", "코스피", 1032000, 0.4]],
                        "meta": {"source": "한국거래소", "url": "#", "as_of": "2026-12-01 08:30", "note": "", "error": ""}}
    (ROOT / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def sample_market():
    import sources as S

    random.seed(5)
    out = []
    base = {"코스피": 2950, "코스닥": 872, "S&P 500": 6120, "나스닥": 20110, "다우존스": 44800, "필라델피아 반도체": 5320,
            "일본 닛케이": 39800, "중국 상해": 3380, "원/달러 환율": 1388, "원/엔 환율 (100엔)": 912, "달러 인덱스": 104.2,
            "미국 10년 국채금리": 4.21, "국제유가 (WTI)": 68.4, "금": 2710, "구리": 4.31, "비트코인": 97200}
    for name in S.MARKET:
        v, p = base[name], random.uniform(-1.5, 1.5)
        out.append({"name": name, "group": S.MARKET_GROUP[name], "last": v, "pct": p,
                    "series": [v * (1 + 0.012 * math.sin(i / 3 + len(name)) + 0.001 * i * (1 if p > 0 else -1)) for i in range(22)],
                    "meta": {"source": "FinanceDataReader · 야후 파이낸스", "url": "#", "as_of": "", "note": "", "error": ""}})
    return out


def sample_world():
    random.seed(9)
    pool = {
        "내 종목 관련": ["삼성전자, 차세대 메모리 양산 일정 공개", "SK하이닉스 공장 증설 검토", "애플 새 아이폰 판매 동향"],
        "한국 증시": ["코스피 외국인 매수에 상승 마감", "코스닥 바이오주 약세", "개인 투자자 예탁금 증가"],
        "미국·해외 증시": ["뉴욕증시 기술주 강세로 마감", "유럽 증시 혼조세", "미국 소형주 지수 반등"],
        "금리·환율·물가": ["미국 연준 금리 동결 시사", "원/달러 환율 1,380원대 등락", "미국 소비자물가 예상치 부합"],
        "반도체·AI·IT": ["AI 서버 수요 계속 늘어", "반도체 수출 석 달 연속 증가", "엔비디아 신제품 공개 예정"],
        "자동차·배터리·에너지": ["전기차 판매 증가세 둔화", "배터리 소재 가격 하락"],
        "바이오·헬스케어": ["신약 임상 결과 발표 앞둬", "제약사 해외 기술 수출 계약"],
        "원자재·유가·금": ["국제 유가 사흘째 하락", "금값 사상 최고치 근접"],
        "중국·일본·아시아": ["중국 소비 지표 부진", "일본은행 금리 정책 주목"],
        "정부 정책·규제": ["정부, 반도체 지원책 발표", "금융당국 공매도 제도 점검"],
        "기업 실적·공시": ["주요 기업 4분기 실적 발표 일정", "대기업 자사주 매입 공시 잇따라"],
        "부동산": ["서울 아파트 거래량 감소"],
        "국제 정세": ["미·중 무역 협상 재개", "중동 정세 긴장 완화"],
        "기타": ["연말 소비 시즌 시작"],
    }
    press = ["연합뉴스", "한국경제", "매일경제", "조선비즈", "CNBC", "MarketWatch", "Yahoo Finance", "Investing.com"]
    items, themes = [], {}
    for t, titles in pool.items():
        themes[t] = {"ids": []}
        for k in range(random.randint(6, 22)):
            i = len(items) + 1
            base_t = titles[k % len(titles)] + ("" if k < len(titles) else f" ({k // len(titles) + 1}보)")
            pr = random.choice(press)
            en = pr in ("CNBC", "MarketWatch", "Yahoo Finance", "Investing.com")
            items.append({"id": i, "제목": ("[EN] sample headline " + str(i)) if en else base_t, "제목_ko": base_t if en else None,
                          "언론사": pr, "시각": f"2026-12-01 0{random.randint(0, 8)}:{random.randint(0, 59):02d}",
                          "링크": "#", "lang": "en" if en else "ko", "theme": t})
            themes[t]["ids"].append(i)
        ids = themes[t]["ids"]
        themes[t]["ai"] = {"summary": f"{t} 분야에서는 '{titles[0]}' 소식이 가장 많이 다뤄졌습니다. 관련 기사 {len(ids)}개가 모였습니다.",
                           "summary_refs": ids[:2],
                           "points": [{"text": f"{x} — 관련 회사들의 주가에 영향을 줄 수 있는 소식입니다.", "refs": [ids[j]]}
                                      for j, x in enumerate(titles[:3])]}
    for n in items:
        if not n["제목_ko"]:
            n.pop("제목_ko")
    feeds = [{"name": f, "count": random.randint(5, 40), "url": "#", "error": ""} for f in
             ["연합뉴스 경제", "연합뉴스 마켓", "한국경제 증권", "매일경제 증권", "조선비즈", "CNBC 주요뉴스", "MarketWatch 시장",
              "Yahoo Finance", "미국 연준(Fed) 발표", "구글 뉴스: 환율 OR 원달러"]]
    feeds.append({"name": "Investing.com", "count": 0, "url": "#", "error": "예시: 접속 거부"})
    return {"items": items, "themes": themes, "feeds": feeds, "press_count": len(press), "hours": 36,
            "ai": {"big_picture": "미국 금리가 당분간 그대로일 거라는 소식에 시장은 차분한 편입니다. 반도체 수출과 AI 서버 수요 기사가 많아 반도체 쪽 분위기가 좋습니다. 유가는 내리고 금값은 높은 수준입니다.",
                   "big_refs": [themes["금리·환율·물가"]["ids"][0], themes["반도체·AI·IT"]["ids"][0]],
                   "for_my_stocks": [{"name": "삼성전자", "text": "반도체 수출 증가와 정부 반도체 지원책 소식이 함께 나왔습니다.",
                                      "refs": [themes["반도체·AI·IT"]["ids"][1], themes["정부 정책·규제"]["ids"][0]]},
                                     {"name": "애플", "text": "미국 기술주가 강세로 마감했습니다.", "refs": [themes["미국·해외 증시"]["ids"][0]]}]}}


def add_scores(data):
    import ai

    random.seed(3)
    w = data["world"]
    keys = ["금리 동결", "반도체 수출", "유가", "환율", "중국 소비", "반도체 지원", "실적 발표", "자사주", "중동"]
    picks = [next(n for n in w["items"] if k in (n.get("제목_ko") or n["제목"])) for k in keys]
    whys = ["미국 금리가 그대로면 주식보다 예금 매력이 커져 시장 전체에 부담이 될 수 있습니다.",
            "반도체 회사들의 이익이 늘 수 있다는 신호입니다.", "기름값이 내리면 항공·운송 회사 비용이 줄어듭니다.",
            "수출 기업의 원화 환산 이익이 달라질 수 있습니다.", "중국 소비가 약하면 중국에 많이 파는 회사에 부담입니다.",
            "정부 지원으로 관련 회사 투자 부담이 줄 수 있습니다.", "실적 발표 결과에 따라 주가가 크게 움직일 수 있습니다.",
            "회사가 자기 주식을 사면 주식 수가 줄어 주주에게 유리할 수 있습니다.", "긴장이 풀리면 유가와 시장 불안이 줄 수 있습니다."]
    scores = [-0.8, 0.85, 0.72, -0.5, -0.74, 0.6, 0.4, 0.5, 0.45]
    who = ["시장 전체", "반도체 (삼성전자, SK하이닉스)", "항공·운송", "수출 기업", "중국 관련 기업", "반도체", "", "대기업", "유가·시장 전체"]
    w["ai"]["important"] = []
    for n, sc, why, wh in zip(picks, scores, whys, who):
        n["score"] = sc
        w["ai"]["important"].append({"id": n["id"], "score": sc, "why": why, "who": wh})
    w["ai"]["important"].sort(key=lambda x: -abs(x["score"]))
    for st in data["stocks"]:
        sc = {n["id"]: random.choice([0.8, 0.5, 0.1, 0.0, -0.4, -0.75, 0.35]) for n in st["news"]}
        for n in st["news"]:
            n["score"] = sc[n["id"]]
        st["ai"]["scores"] = sc
        st["ai"]["mood"] = ai.mood(sc)
