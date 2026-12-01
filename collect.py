"""
1단계: 자료 모으기 → data.json

- 관심 종목별: 시세(두 출처 교차확인), 기술지표, 투자지표, 외국인·기관, 공시, 뉴스
- 시장 지표: 코스피, 코스닥, S&P500, 나스닥, 환율
- 세상 뉴스: 국내 경제 헤드라인 + 해외 경제 헤드라인

여기서 계산하는 숫자는 모두 '사실'이다. 해석(좋다/나쁘다)은 하지 않는다.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

import sources as S

ROOT = Path(__file__).parent


def _f(x):
    """JSON에 넣을 수 있는 숫자로 (NaN → None)."""
    try:
        v = float(x)
        return None if math.isnan(v) or math.isinf(v) else v
    except (TypeError, ValueError):
        return None


_LISTING: S.Result | None = None


def _listing() -> S.Result:
    global _LISTING
    if _LISTING is None:
        _LISTING = S.kr_listing()
    return _LISTING


def meta(r: S.Result) -> dict:
    m = {"source": r.source, "url": r.source_url, "as_of": r.as_of, "note": r.note, "error": r.error}
    if r.extra.get("official_error"):
        m["official_error"] = r.extra["official_error"]
    return m


# ─────────────────────────────────────────────────────────────
# 기술지표 — 계산만 하고, 쉬운 말 설명을 붙인다
# ─────────────────────────────────────────────────────────────
def rsi(close: pd.Series, n: int = 14) -> float | None:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn
    return _f((100 - 100 / (1 + rs)).iloc[-1])


def indicators(df: pd.DataFrame) -> dict:
    c = df["Close"]
    last = float(c.iloc[-1])
    ma20, ma60 = c.rolling(20).mean().iloc[-1], c.rolling(60).mean().iloc[-1]
    y = df.iloc[-250:]
    hi, lo = float(y["High"].max()), float(y["Low"].min())
    vol20 = df["Volume"].iloc[-21:-1].mean()
    r = rsi(c)

    def ret(n):
        return _f((last / c.iloc[-n - 1] - 1) * 100) if len(c) > n else None

    out = {
        "ma20": _f(ma20), "ma60": _f(ma60), "rsi": r,
        "high52": hi, "low52": lo,
        "pos52": _f((last - lo) / (hi - lo) * 100) if hi > lo else None,
        "vol_ratio": _f(df["Volume"].iloc[-1] / vol20) if vol20 else None,
        "ret": {"1주": ret(5), "1개월": ret(21), "3개월": ret(63), "1년": ret(250)},
    }
    # 쉬운 말 설명 (사실 서술만)
    facts = []
    if out["ma20"]:
        facts.append(f"지금 가격은 최근 20일 평균보다 {'위' if last >= ma20 else '아래'}에 있습니다.")
    if out["ma20"] and out["ma60"]:
        facts.append("20일 평균이 60일 평균보다 " + ("높습니다 (최근 흐름이 더 좋은 편)." if ma20 >= ma60
                                                   else "낮습니다 (최근 흐름이 더 약한 편)."))
    if r is not None:
        if r >= 70:
            facts.append(f"RSI {r:.0f}: 짧은 기간에 많이 올라 '과열' 구간입니다 (70 이상).")
        elif r <= 30:
            facts.append(f"RSI {r:.0f}: 짧은 기간에 많이 내려 '침체' 구간입니다 (30 이하).")
        else:
            facts.append(f"RSI {r:.0f}: 과열도 침체도 아닌 보통 구간입니다 (30~70).")
    if out["pos52"] is not None:
        facts.append(f"1년 중 가장 쌌던 값을 0, 가장 비쌌던 값을 100이라 하면 지금은 {out['pos52']:.0f} 위치입니다.")
    if out["vol_ratio"]:
        v = out["vol_ratio"]
        if v >= 2:
            facts.append(f"오늘 거래량이 평소(20일 평균)의 {v:.1f}배로 크게 늘었습니다.")
        elif v <= 0.5:
            facts.append(f"오늘 거래량이 평소의 {v:.1f}배로 한산합니다.")
    out["facts"] = facts
    return out


# ─────────────────────────────────────────────────────────────
# 종목 하나 모으기
# ─────────────────────────────────────────────────────────────
def collect_stock(s: dict) -> dict:
    code, name, market = s["code"], s["name"], s["market"]
    print(f"· {name} ({code})")
    out: dict = {**s, "currency": "KRW" if market == "KR" else "USD"}

    if market == "KR":
        lst = _listing()
        mk = ""
        if lst.ok and "Market" in lst.data.columns:
            hit = lst.data[lst.data["Code"] == code]
            mk = str(hit.iloc[0]["Market"]) if not hit.empty else ""
        main = S.kr_prices(code)
        # 교차확인: 한국거래소 공식 종가가 1순위, 안 되면 야후. 야후 값은 참고로 따로 비교해 둔다
        yahoo = S.yahoo_prices(S.yahoo_kr_symbol(code, mk), period="2mo")
        krx = S.krx_prices(code)
        check = krx if krx.ok else yahoo
        if krx.ok:
            out["cross2"] = S.cross_check(main, yahoo).__dict__
        out["links"] = {"네이버 증권": S.naver_url(code), "전자공시(DART)": S.dart_search_url(code)}
    else:
        main = S.yahoo_prices(code)
        check = S.us_check_prices(code)
        info = S.us_info(code)
        if info.ok:
            out["currency"] = info.data.get("currency", "USD")
            i = info.data
            out["fundamental"] = {"meta": meta(info), "values": {
                "시가총액": _f(i.get("marketCap")), "PER": _f(i.get("trailingPE")),
                "PBR": _f(i.get("priceToBook")),
                "배당수익률(%)": _f(i["dividendRate"] / i["currentPrice"] * 100)
                if i.get("dividendRate") and i.get("currentPrice") else None,
                "다음 실적발표": None,
            }}
            # 야후 earningsTimestamp 는 '지난' 발표일일 때가 있다 → 오늘 이후 날짜만 '다음 실적발표'로
            now_ts = pd.Timestamp.now(tz="UTC").timestamp()
            future = sorted(t for t in (i.get("earningsTimestampStart"), i.get("earningsTimestamp"),
                                        i.get("earningsTimestampEnd")) if isinstance(t, (int, float)) and t > now_ts)
            if future:
                out["fundamental"]["values"]["다음 실적발표"] = pd.Timestamp(future[0], unit="s").strftime("%Y-%m-%d")
            out["about"] = i.get("longBusinessSummary", "")[:600]
        out["links"] = {"야후 파이낸스": S.yahoo_url(code),
                        "미국 공시(SEC)": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&ticker={code}"}

    out["price_meta"] = meta(main)
    if not main.ok:
        return out
    df = main.data
    last, prev = float(df["Close"].iloc[-1]), float(df["Close"].iloc[-2])
    out["price"] = {"last": last, "prev": prev, "diff": last - prev, "pct": (last / prev - 1) * 100,
                    "date": df.index[-1].strftime("%Y-%m-%d")}
    cc = S.cross_check(main, check)
    out["cross"] = cc.__dict__
    out["ind"] = indicators(df)

    d = df.iloc[-130:].copy()
    d["ma20"] = df["Close"].rolling(20).mean().iloc[-130:]
    d["ma60"] = df["Close"].rolling(60).mean().iloc[-130:]
    out["series"] = [[i.strftime("%Y-%m-%d"), _f(r.Close), _f(r.ma20), _f(r.ma60), _f(r.Volume)]
                     for i, r in d.iterrows()]

    if market == "KR":
        f, cap = S.kr_fundamental(code), S.kr_cap(code)
        fd = f.data if f.ok else {}
        out["fundamental"] = {"meta": meta(f), "values": {
            "시가총액": _f(cap.data.get("시가총액")) if cap.ok else None,
            "PER": _f(fd.get("PER")), "PBR": _f(fd.get("PBR")),
            "배당수익률(%)": _f(fd.get("DIV")),
        }}
        fl = S.kr_investor_flow(code)
        if fl.ok:
            r20 = fl.data.iloc[-20:]
            out["flow"] = {"meta": meta(fl), "sum20": {c: _f(r20[c].sum()) for c in r20.columns},
                           "days": [[i.strftime("%m/%d")] + [_f(v) for v in row] for i, row in r20.iterrows()],
                           "cols": list(r20.columns)}
        else:
            out["flow"] = {"meta": meta(fl)}
        dis = S.kr_disclosures(code, days=30)
        out["disclosures"] = {"meta": meta(dis),
                              "items": dis.data.head(8).to_dict("records") if dis.ok else []}
        news = S.google_news(name, "ko", 60)
        n2 = S.google_news(f"{name} 주가 OR 실적 OR 공시", "ko", 40)
        nv = S.kr_news(name, 30)  # 키 있으면 추가
        items = (news.data or []) + (n2.data or []) + ((nv.data or []) if nv.ok else [])
    else:
        news = S.google_news(f"{name} 주가", "ko", 40)
        en = S.google_news(f"{code} stock", "en", 40)
        yn = S.us_news(code, 20)
        items = (news.data or []) + (en.data or []) + [
            {**n, "lang": "en"} for n in ((yn.data or []) if yn.ok else [])]

    # 중복 제목 제거, 최신순, 번호 붙이기 (AI가 [번호]로 인용)
    seen, uniq = set(), []
    for n in sorted(items, key=lambda x: x.get("시각", ""), reverse=True):
        k = _norm(n["제목"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(n)
    out["news"] = [{"id": i + 1, **n} for i, n in enumerate(uniq[:120])]
    # 최신 기사 중 언론사 직접 링크 최대 10개는 본문 앞부분까지 읽어 AI에 넘긴다
    got = 0
    for n in out["news"]:
        if got >= 10:
            break
        body = S.article_body(n.get("링크", ""))
        if body:
            n["본문"] = body
            got += 1
    out["news_meta"] = meta(news)
    return out


def collect_market() -> list[dict]:
    out = []
    for name in S.MARKET:
        r = S.market_snapshot(name)
        row = {"name": name, "group": S.MARKET_GROUP[name], "meta": meta(r)}
        if r.ok and len(r.data) >= 2:
            c = r.data["Close"] * S.MARKET_SCALE.get(name, 1)
            row.update(last=_f(c.iloc[-1]), pct=_f((c.iloc[-1] / c.iloc[-2] - 1) * 100),
                       series=[_f(v) for v in c.iloc[-22:]])
        out.append(row)
    return out


def _norm(t: str) -> str:
    import re

    return re.sub(r"[^0-9A-Za-z가-힣]", "", t).lower()[:40]


def collect_world(hours: int = 36) -> dict:
    """버리지 않고 전부 모은다. (최근 hours 시간, 같은 제목만 하나로)"""
    from datetime import datetime, timedelta

    results = []
    for name, lang, url in S.FEEDS:
        results.append((name, S.rss(name, url, lang)))
    for lang, q in S.TOPIC_QUERIES:
        results.append((f"구글 뉴스: {q}", S.google_news(q, lang, 40)))
    for lang in ("ko", "en"):
        for topic in ("BUSINESS", "TECHNOLOGY", "WORLD"):
            results.append((f"구글 뉴스 {topic} ({lang})", S.google_news(topic=topic, lang=lang, limit=40)))

    cutoff = (datetime.now(S.KST) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
    seen, items, feeds = set(), [], []
    for name, r in results:
        n_ok = 0
        for n in (r.data or []) if r.ok else []:
            if n.get("시각") and n["시각"] < cutoff:
                continue
            k = _norm(n["제목"])
            if not k or k in seen:
                continue
            seen.add(k)
            items.append({**n, "feed": n.get("feed", name)})
            n_ok += 1
        feeds.append({"name": name, "count": n_ok, "raw": len(r.data or []) if r.ok else 0,
                      "url": r.source_url, "error": r.error})
    items.sort(key=lambda x: x.get("시각", ""), reverse=True)
    items = [{"id": i + 1, **n} for i, n in enumerate(items)]
    press = sorted({n["언론사"] for n in items if n.get("언론사")})
    print(f"세상 뉴스 {len(items)}개, 언론사 {len(press)}곳")
    return {"items": items, "feeds": feeds, "press_count": len(press), "hours": hours}


def kr_universe() -> dict:
    """국내 상장 전 종목 [코드, 이름, 시장, 현재가, 등락률] — 어머니가 아무 종목이나 등록할 수 있게."""
    lst = _listing()
    if not lst.ok:
        return {"rows": [], "meta": meta(lst)}
    df = lst.data
    pct_col = next((c for c in ("ChagesRatio", "ChangesRatio", "ChangeRatio") if c in df.columns), None)
    rows = []
    for r in df.itertuples(index=False):
        mk = str(getattr(r, "Market", "") or "")
        if mk and not mk.startswith(("KOSPI", "KOSDAQ")):
            continue
        close = _f(getattr(r, "Close", None))
        pc = _f(getattr(r, pct_col)) if pct_col else None
        rows.append([str(r.Code), str(r.Name), "코스닥" if "KOSDAQ" in mk else "코스피", close, pc])
    print(f"국내 전 종목 {len(rows)}개")
    return {"rows": rows, "meta": meta(lst)}


def main() -> dict:
    wl = json.loads((ROOT / "watchlist.json").read_text(encoding="utf-8"))
    # 보유 정보(매수가·수량 등)는 저장소에 적지 않고 GitHub Secret HOLDINGS_JSON 으로 넣을 수 있다
    # 형식: {"005930": {"avg_price": 61000, "qty": 120, "target": 78000, "stop": 56000}}
    import os

    secret_h = os.environ.get("HOLDINGS_JSON", "").strip()
    if secret_h:
        try:
            hmap = json.loads(secret_h)
            for st_ in wl["stocks"]:
                if st_["code"] in hmap:
                    st_["holding"] = hmap[st_["code"]]
        except json.JSONDecodeError:
            print("HOLDINGS_JSON 형식 오류 — 보유 정보 없이 진행")
    # 관심 종목 = watchlist.json(자녀가 넣어 둔 기본 목록) + 어머니가 페이지에서 ☆ 누른 종목 (stars.py, 최대 10개)
    import stars

    starred, star_err = stars.read_sheet()
    names = {}
    lst = _listing()
    if lst.ok:
        names = dict(zip(lst.data["Code"], lst.data["Name"]))
    base = list(wl.get("stocks") or [])
    have = {x["code"] for x in base}
    for st_ in starred:
        if st_["code"] in have:
            continue
        if st_["market"] == "KR":
            if names and st_["code"] not in names:
                continue  # 상장 목록에 없는 번호 (잘못 들어온 값)는 버린다
            st_["name"] = names.get(st_["code"], st_["name"])
        base.append({**st_, "starred": True})
        have.add(st_["code"])
    base = base[:max(stars.MAX_STARS, len(wl.get("stocks") or []))]
    data = {
        "generated_at": S.now_kst(),
        "owner": wl.get("owner", "어머니"),
        "market": collect_market(),
        "world": collect_world(),
        "stocks": [collect_stock(s) for s in base],
        "stars": {"on": bool(stars.form_config()), "codes": [x["code"] for x in starred],
                  "error": star_err, "max": stars.MAX_STARS},
    }
    data["universe"] = kr_universe()
    (ROOT / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str),
                                    encoding="utf-8")
    print("data.json 저장")
    try:
        report(data)
    except Exception as e:  # noqa: BLE001  점검표가 실패해도 페이지는 만들어져야 한다
        print("점검표 출력 오류:", e)
    return data


def _st(m: dict | None) -> str:
    m = m or {}
    if m.get("error"):
        return "실패: " + str(m["error"])[:150]
    return f"OK ({m.get('source', '')}, 기준 {m.get('as_of', '')})"


def report(data: dict) -> None:
    """실행 기록(로그)에 출처별 점검표를 남긴다. 보유 정보는 찍지 않는다 (로그는 저장소 방문자도 볼 수 있음)."""
    print("\n===== 출처별 점검표 =====")
    st = data.get("stars") or {}
    print(f"■ 관심 종목 우체통 {'켜짐' if st.get('on') else '꺼짐 (Secret STAR_FORM_PREFILL 없음)'}, "
          f"시트에서 읽은 종목 {len(st.get('codes') or [])}개" + (f" / 오류: {st['error']}" if st.get("error") else ""))
    print("  수집한 종목: " + ", ".join(f"{s['name']}({s['code']})" for s in data["stocks"]))
    for s in data["stocks"]:
        print(f"■ {s['name']} ({s['code']})")
        print(f"  시세      {_st(s.get('price_meta'))}")
        p = s.get("price")
        if p:
            print(f"  종가      {p['date']} {p['last']:,.2f} (전날 대비 {p['pct']:+.2f}%)")
        c = s.get("cross") or {}
        if c.get("status") in ("match", "mismatch"):
            print(f"  교차확인  {c['status']} {c['date']} {c['a_name']}={c['a_value']:,.2f} / "
                  f"{c['b_name']}={c['b_value']:,.2f} (차이 {c['diff_pct']:.3f}%)")
        elif c:
            print(f"  교차확인  불가: {c.get('message', '')[:150]}")
        c2 = s.get("cross2") or {}
        if c2.get("status") in ("match", "mismatch"):
            print(f"  (참고)    {c2['date']} {c2['a_name']}={c2['a_value']:,.2f} / "
                  f"{c2['b_name']}={c2['b_value']:,.2f} (차이 {c2['diff_pct']:.3f}%)")
        f = s.get("fundamental") or {}
        if f:
            vals = ", ".join(f"{k} {v:,.2f}" if isinstance(v, (int, float)) else f"{k} {v}"
                             for k, v in (f.get("values") or {}).items() if v is not None)
            print(f"  투자지표  {_st(f.get('meta'))} {vals}")
        if "flow" in s:
            print(f"  수급      {_st((s.get('flow') or {}).get('meta'))}")
        if "disclosures" in s:
            d = s["disclosures"]
            print(f"  공시      {_st(d.get('meta'))} {len(d.get('items') or [])}건")
        n = s.get("news") or []
        print(f"  뉴스      {len(n)}개, 본문 읽음 {sum(1 for x in n if x.get('본문'))}개")
    ok = [m["name"] for m in data["market"] if m.get("last") is not None]
    bad = [(m["name"], (m.get("meta") or {}).get("error", "")) for m in data["market"] if m.get("last") is None]
    print(f"■ 시장 지표 성공 {len(ok)}/{len(data['market'])}")
    for m in data["market"]:
        if m.get("last") is not None:
            print(f"  {m['name']}: {m['last']:,.2f} ({m['pct']:+.2f}%) {_st(m.get('meta'))}")
    for name, err in bad:
        print(f"  {name}: 실패: {str(err)[:150]}")
    feeds = data["world"]["feeds"]
    print(f"■ 뉴스 출처 {len(feeds)}곳 중 실패 {sum(1 for x in feeds if x.get('error'))}곳, 0개 {sum(1 for x in feeds if not x.get('error') and not x.get('count'))}곳")
    for x in feeds:
        if x.get("error") or not x.get("count"):
            print(f"  {x['name']}: " + (f"실패: {str(x['error'])[:150]}" if x.get("error")
                                         else f"최근 기사 0개 (피드에는 {x.get('raw', '?')}개, 모두 36시간보다 오래됨)"))
    u = data.get("universe") or {}
    print(f"■ 국내 전 종목 {len(u.get('rows') or [])}개 {_st(u.get('meta'))}")
    for code, name, _, close, _ in (u.get("rows") or []):
        st_ = next((x for x in data["stocks"] if x["code"] == code), None)
        if st_ and st_.get("series") and close is not None:
            day = (u.get("meta") or {}).get("as_of", "")[:10]
            hit = [r for r in st_["series"] if r[0] == day]
            if hit:
                print(f"  {name} {day}: 전 종목 표 {close:,.0f} / 종목 시세 {hit[0][1]:,.0f}")
    if (u.get("meta") or {}).get("official_error"):
        print(f"  앞 순서 출처 실패: {u['meta']['official_error'][:200]}")
    print("========================\n")


if __name__ == "__main__":
    main()
