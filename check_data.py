"""
데이터 점검 스크립트 — 화면 없이 모든 출처를 한 번씩 호출해서 결과를 보고한다.

    python check_data.py            # watchlist.json 의 모든 종목
    python check_data.py 005930     # 특정 종목만
    python check_data.py AAPL

각 줄: [OK]/[FAIL]/[WARN]  항목  출처  기준일  비고
종료 코드: FAIL 이 하나라도 있으면 1
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import sources as S

fails = 0


def report(label: str, r: S.Result, extra: str = "") -> None:
    global fails
    if r.ok:
        print(f"  [OK]   {label:<12} {r.source} | 기준 {r.as_of} {extra}")
    else:
        msg = r.error or "데이터 비어 있음"
        tag = "[WARN]" if "키가 없" in msg else "[FAIL]"
        if tag == "[FAIL]":
            fails += 1
        print(f"  {tag} {label:<12} {msg}")


def check(stock: dict) -> None:
    global fails
    code, market = stock["code"], stock["market"]
    print(f"\n■ {stock['name']} ({code}, {market})")
    if market == "KR":
        main = S.kr_prices(code)
        krx = S.krx_prices(code)
        check_r = krx if krx.ok else S.yahoo_prices(S.yahoo_kr_symbol(code), period="2mo")
        report("시세", main, f"| 마지막 종가 {main.data['Close'].iloc[-1]:,.0f}" if main.ok else "")
        report("교차확인용", check_r)
        report("투자지표", S.kr_fundamental(code))
        report("시가총액", S.kr_cap(code))
        report("외국인·기관", S.kr_investor_flow(code))
        report("재무제표", S.kr_financials(code))
        report("공시", S.kr_disclosures(code))
        report("회사정보", S.kr_company(code))
        report("뉴스", S.kr_news(stock["name"]))
    else:
        main = S.yahoo_prices(code)
        check_r = S.us_check_prices(code)
        report("시세", main, f"| 마지막 종가 {main.data['Close'].iloc[-1]:,.2f}" if main.ok else "")
        report("교차확인용", check_r)
        report("회사정보", S.us_info(code))
        report("재무제표", S.us_financials(code))
        report("뉴스", S.us_news(code))

    cc = S.cross_check(main, check_r)
    if cc.status == "match":
        print(f"  [OK]   가격 교차확인 {cc.date} {cc.a_name}={cc.a_value:,.2f} / {cc.b_name}={cc.b_value:,.2f} (차이 {cc.diff_pct:.3f}%)")
    elif cc.status == "mismatch":
        fails += 1
        print(f"  [FAIL] 가격 교차확인 {cc.date} 차이 {cc.diff_pct:.2f}%  {cc.a_name}={cc.a_value} / {cc.b_name}={cc.b_value}")
    else:
        print(f"  [WARN] 가격 교차확인 {cc.message}")


def main() -> None:
    wl = json.loads((Path(__file__).parent / "watchlist.json").read_text(encoding="utf-8"))
    stocks = wl["stocks"]
    if len(sys.argv) > 1:
        arg = sys.argv[1].upper()
        stocks = [s for s in stocks if s["code"].upper() == arg] or [
            {"code": arg, "name": arg, "market": "KR" if S.is_kr(arg) else "US"}]
    print("뉴스 피드")
    for name, lang, url in S.FEEDS:
        r = S.rss(name, url, lang)
        report(name, r, f"| {len(r.data)}개" if r.ok else "")
    print("시장 지표")
    for name in S.MARKET:
        report(name, S.market_snapshot(name))
    for s in stocks:
        check(s)
    print(f"\n결과: FAIL {fails}건")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
