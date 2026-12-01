"""
데이터 수집 모듈.

모든 함수는 Result 를 돌려준다. Result 에는 데이터와 함께
- 어디서 가져왔는지 (source, source_url)
- 언제 기준 데이터인지 (as_of)
- 실패했다면 왜 실패했는지 (error)
가 들어 있어서, 화면에 "출처와 기준 시각"을 항상 같이 보여줄 수 있다.

원칙: 값을 못 가져오면 추측하거나 0으로 채우지 않고, 실패했다고 그대로 표시한다.
"""
from __future__ import annotations

import html
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from io import StringIO
from typing import Any, Optional
from zoneinfo import ZoneInfo

import pandas as pd
import requests

KST = ZoneInfo("Asia/Seoul")
UA = {"User-Agent": "Mozilla/5.0 (mom-stock personal app)"}


# ─────────────────────────────────────────────────────────────
# 공통 결과 형식
# ─────────────────────────────────────────────────────────────
@dataclass
class Result:
    data: Any = None
    source: str = ""          # 사람이 읽는 출처 이름
    source_url: str = ""      # 원본을 직접 확인할 수 있는 주소
    as_of: str = ""           # 데이터 기준 시각/날짜
    note: str = ""            # 지연 시간 등 참고사항
    error: str = ""           # 실패 사유 (있으면 화면에 그대로 보여줌)
    extra: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.error and self.data is not None and not (
            isinstance(self.data, (pd.DataFrame, pd.Series)) and self.data.empty
        )


def now_kst() -> str:
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M")


def secret(name: str) -> str:
    """API 키는 환경변수에서 (GitHub Actions에서는 Secrets가 환경변수로 들어옴)."""
    return os.environ.get(name, "").strip()


def is_kr(code: str) -> bool:
    return bool(re.fullmatch(r"\d{6}", code.strip()))


# ─────────────────────────────────────────────────────────────
# 원본 확인용 링크
# ─────────────────────────────────────────────────────────────
def naver_url(code: str) -> str:
    return f"https://finance.naver.com/item/main.naver?code={code}"


def yahoo_url(symbol: str) -> str:
    return f"https://finance.yahoo.com/quote/{symbol}"


def dart_search_url(code: str) -> str:
    return f"https://dart.fss.or.kr/dsab007/main.do?textCrpNm={code}"


def dart_doc_url(rcept_no: str) -> str:
    return f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"


# ─────────────────────────────────────────────────────────────
# 국내 종목 목록 (이름 검색, 코스피/코스닥 구분)
# ─────────────────────────────────────────────────────────────
KRX_CACHE = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/refs/heads/master/data/listing/krx/{}.csv"


def _kr_listing_cache() -> Result:
    """FinanceDataReader가 쓰는 한국거래소 전 종목 시세 보관 파일(하루 한 번, 장 마감 뒤)을 날짜로 직접 받는다.

    FinanceDataReader 0.9.200대는 '며칠 자 파일인지'를 한국거래소 사이트에 물어본 뒤 같은 파일을 받는데,
    거래소 사이트가 막힌 곳(해외 서버 등)에서는 그 질문에서 멈춘다. 여기서는 오늘부터 거꾸로 찾아
    가장 최근 파일을 받으므로 거래소 접속이 필요 없고, 자료가 며칠 자인지도 정확히 알 수 있다.
    """
    day = datetime.now(KST).date()
    last = "최근 10일 안에 파일이 없습니다"
    for back in range(10):
        d = (day - timedelta(days=back)).strftime("%Y-%m-%d")
        url = KRX_CACHE.format(d)
        try:
            r = requests.get(url, headers=UA, timeout=20)
            if r.status_code == 404:
                continue  # 휴일이거나 아직 안 올라온 날
            r.raise_for_status()
            df = pd.read_csv(StringIO(r.content.decode("utf-8-sig")), index_col=0, dtype={"Code": str})
            if df.empty or not {"Code", "Name", "Close"} <= set(df.columns):
                last = f"{d} 파일 형식이 예상과 다릅니다"
                continue
            df["Code"] = df["Code"].astype(str).str.zfill(6)
            # 장 시작 전에는 당일 파일이 가격 칸이 '-'인 채로 먼저 올라온다 → 그런 파일은 쓰지 않고 전날 것으로
            for col in ("Close", "ChagesRatio", "ChangesRatio", "Marcap"):
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col].astype(str).str.replace(",", ""), errors="coerce")
            if df["Close"].notna().mean() < 0.5:
                last = f"{d} 파일에 아직 가격이 없습니다"
                continue
            return Result(
                data=df.reset_index(drop=True),
                source="한국거래소(KRX) 전 종목 시세 (FinanceDataReader 보관본)",
                source_url=url,
                as_of=d,
                note="그날 장중 어느 시점에 저장된 가격이라 확정 종가와 다를 수 있습니다.",
            )
        except Exception as e:  # noqa: BLE001
            last = str(e)
    return Result(error=f"종목 목록 보관 파일을 받지 못했습니다: {last}")


def _last_closed_day() -> datetime:
    """확정 종가가 있는 가장 최근 날의 '후보' (장 마감 뒤 정리 시간 여유를 둬 16시 기준)."""
    now = datetime.now(KST)
    return now if now.hour >= 16 else now - timedelta(days=1)


def kr_closes_all() -> Result:
    """한국거래소 공식 전 종목 확정 종가 (pykrx, KRX 로그인 필요할 수 있음)."""
    try:
        from pykrx import stock

        day = _last_closed_day()
        last = "최근 7일 안에 자료가 없습니다"
        for back in range(7):
            d = (day - timedelta(days=back)).strftime("%Y%m%d")
            try:
                df = stock.get_market_ohlcv_by_ticker(d, market="ALL")
            except Exception as e:  # noqa: BLE001
                last = str(e)
                continue
            if df is None or df.empty or not (df["종가"] > 0).any():
                continue  # 휴일
            df = df[["종가", "등락률"]].rename(columns={"종가": "Close", "등락률": "ChagesRatio"})
            df.index = df.index.astype(str).str.zfill(6)
            return Result(data=df, source="한국거래소(KRX) 전 종목 확정 종가", source_url="https://data.krx.co.kr",
                          as_of=f"{d[:4]}-{d[4:6]}-{d[6:]}", note="장 마감 뒤 확정된 종가입니다.")
        return Result(error=f"거래소 전 종목 종가 오류: {last}")
    except Exception as e:  # noqa: BLE001
        return Result(error=f"거래소 전 종목 종가 오류: {e}")


def kr_prices_all_naver() -> Result:
    """네이버 증권 전 종목 현재가(장중) / 종가(장 마감 뒤). 관심 종목 가격과 같은 출처, 증권사 앱 종가와 일치 확인 (2026-12).

    한국거래소 '전 종목 시세' 표는 2026-11-30 삼성전자 191,700 으로, 증권사 앱·네이버·거래소 일별 시세(191,100)와 달랐다.
    """
    rows, when = [], ""
    hdr = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36"}
    try:
        for mk in ("KOSPI", "KOSDAQ"):
            for page in range(1, 60):
                r = requests.get(f"https://m.stock.naver.com/api/stocks/marketValue/{mk}",
                                 params={"page": page, "pageSize": 100}, headers=hdr, timeout=15)
                r.raise_for_status()
                stocks = (r.json() or {}).get("stocks") or []
                if not stocks:
                    break
                for x in stocks:
                    try:
                        close = float(str(x["closePrice"]).replace(",", ""))
                        ratio = float(str(x.get("fluctuationsRatio", "nan")).replace(",", ""))
                    except (KeyError, TypeError, ValueError):
                        continue
                    rows.append({"Code": str(x.get("itemCode", "")).zfill(6), "Close": close, "ChagesRatio": ratio})
                    when = max(when, str(x.get("localTradedAt") or ""))
        if len(rows) < 1500:
            return Result(error=f"네이버 전 종목 시세가 {len(rows)}개뿐입니다.")
        df = pd.DataFrame(rows).drop_duplicates("Code").set_index("Code")
        try:
            as_of = pd.to_datetime(when).tz_convert(KST).strftime("%Y-%m-%d %H:%M") if when else now_kst()
        except Exception:  # noqa: BLE001
            as_of = now_kst()
        return Result(data=df, source="네이버 증권 전 종목 시세", source_url="https://m.stock.naver.com/domestic/marketValue/KOSPI",
                      as_of=as_of, note="장중에는 그 시각의 현재가, 장 마감 뒤에는 종가입니다.")
    except Exception as e:  # noqa: BLE001
        return Result(error=f"네이버 전 종목 시세 오류: {e}")


def kr_listing() -> Result:
    """종목 이름·시장은 보관본에서, 가격은 네이버 전 종목 시세 → 거래소 표 → 보관본 순서."""
    cached = _kr_listing_cache()
    if cached.ok:
        errs = []
        for fn in (kr_prices_all_naver, kr_closes_all):
            official = fn()
            if not official.ok:
                errs.append(official.error)
                continue
            df = cached.data.drop(columns=["Close", "ChagesRatio"], errors="ignore")
            df = df.join(official.data, on="Code")
            df = df[df["Close"].notna()]
            if len(df) > len(cached.data) * 0.5:
                return Result(data=df.reset_index(drop=True), source=official.source, source_url=official.source_url,
                              as_of=official.as_of, note=official.note, extra={"official_error": " / ".join(errs)})
            errs.append(f"{official.source}: 보관본 목록과 맞는 종목이 {len(df)}개뿐")
        cached.extra["official_error"] = " / ".join(errs)
        return cached

    import FinanceDataReader as fdr

    last: Any = cached.error or "빈 목록"
    for key in ("KRX", "KRX-DESC"):
        try:
            df = fdr.StockListing(key)
            if df is not None and not df.empty:
                df = df.rename(columns={"Symbol": "Code"})
                df["Code"] = df["Code"].astype(str).str.zfill(6)
                return Result(
                    data=df,
                    source="한국거래소(KRX) 상장종목 목록",
                    source_url="https://data.krx.co.kr",
                    as_of=now_kst(),
                )
        except Exception as e:  # noqa: BLE001
            last = e
    return Result(error=f"종목 목록을 불러오지 못했습니다: {last}")


def yahoo_kr_symbol(code: str, market: str = "") -> str:
    """국내 종목코드를 야후 형식(005930.KS / 035720.KQ)으로."""
    m = (market or "").upper()
    if "KOSDAQ" in m:
        return f"{code}.KQ"
    if "KOSPI" in m:
        return f"{code}.KS"
    # 시장을 모르면 .KS 먼저 시도, 데이터 없으면 .KQ
    try:
        import yfinance as yf

        if not yf.Ticker(f"{code}.KS").history(period="5d").empty:
            return f"{code}.KS"
    except Exception:
        pass
    return f"{code}.KQ"


# ─────────────────────────────────────────────────────────────
# 시세 (일봉)
# ─────────────────────────────────────────────────────────────
def kr_prices(code: str, days: int = 400) -> Result:
    """국내 일봉. 네이버금융 데이터(FinanceDataReader 경유)."""
    import FinanceDataReader as fdr

    start = (datetime.now(KST) - timedelta(days=days)).strftime("%Y-%m-%d")
    err = ""
    for sym, label in ((f"NAVER:{code}", "네이버금융"), (code, "FinanceDataReader 기본(네이버/KRX)")):
        try:
            df = fdr.DataReader(sym, start)
            if df is not None and not df.empty:
                df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
                df.index = pd.to_datetime(df.index).tz_localize(None)
                return Result(
                    data=df,
                    source=label,
                    source_url=naver_url(code),
                    as_of=df.index[-1].strftime("%Y-%m-%d"),
                    note="장중에는 마지막 줄이 '현재가'이며 몇 분 지연될 수 있습니다.",
                )
        except Exception as e:  # noqa: BLE001
            err = str(e)
    return Result(error=f"국내 시세를 불러오지 못했습니다: {err}")


def krx_prices(code: str, days: int = 60) -> Result:
    """한국거래소 공식 일별 시세 (pykrx). 국내 가격 교차확인의 두 번째 출처."""
    try:
        from pykrx import stock

        s, e = _krx_range(days)
        df = stock.get_market_ohlcv_by_date(s, e, code)
        if df is None or df.empty:
            return Result(error="한국거래소 일별 시세가 비어 있습니다.")
        df = df.rename(columns={"시가": "Open", "고가": "High", "저가": "Low", "종가": "Close", "거래량": "Volume"})
        df = df[df["Close"] > 0][["Open", "High", "Low", "Close", "Volume"]]
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return Result(data=df, source="한국거래소(KRX)", source_url="https://data.krx.co.kr",
                      as_of=df.index[-1].strftime("%Y-%m-%d"))
    except Exception as e:  # noqa: BLE001
        return Result(error=f"한국거래소 일별 시세 오류: {e}")


def yahoo_prices(symbol: str, period: str = "2y") -> Result:
    """야후 파이낸스 일봉 (해외 기본 출처, 국내는 교차확인용)."""
    try:
        import yfinance as yf

        df = yf.Ticker(symbol).history(period=period, auto_adjust=False)
        if df.empty:
            return Result(error=f"야후 파이낸스에 {symbol} 데이터가 없습니다.")
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return Result(
            data=df,
            source="야후 파이낸스",
            source_url=yahoo_url(symbol),
            as_of=df.index[-1].strftime("%Y-%m-%d"),
            note="야후 시세는 최대 15~20분 지연될 수 있습니다.",
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"야후 파이낸스 시세 오류: {e}")


def stooq_prices(symbol: str) -> Result:
    """미국 주식 교차확인용 두 번째 출처 (Stooq)."""
    url = f"https://stooq.com/q/d/l/?s={symbol.lower()}.us&i=d"
    try:
        r = requests.get(url, headers=UA, timeout=10)
        r.raise_for_status()
        if not r.text.startswith("Date"):
            return Result(error="Stooq에서 데이터를 받지 못했습니다.")
        df = pd.read_csv(StringIO(r.text), parse_dates=["Date"]).set_index("Date")
        return Result(
            data=df,
            source="Stooq",
            source_url=f"https://stooq.com/q/?s={symbol.lower()}.us",
            as_of=df.index[-1].strftime("%Y-%m-%d"),
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"Stooq 오류: {e}")


def nasdaq_prices(symbol: str, days: int = 90) -> Result:
    """미국 주식 교차확인용: 나스닥 공식 사이트의 일별 시세."""
    end = datetime.now(KST).date()
    start = end - timedelta(days=days)
    try:
        r = requests.get(
            f"https://api.nasdaq.com/api/quote/{symbol.upper()}/historical",
            params={"assetclass": "stocks", "fromdate": str(start), "todate": str(end), "limit": 200},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                   "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
                     "Accept": "application/json, text/plain, */*"},
            timeout=15,
        )
        r.raise_for_status()
        rows = ((((r.json() or {}).get("data") or {}).get("tradesTable") or {}).get("rows")) or []
        if not rows:
            return Result(error="나스닥 사이트에서 시세를 받지 못했습니다.")

        def num(x):
            return float(str(x).replace("$", "").replace(",", "").strip())

        df = pd.DataFrame({
            "Date": [pd.to_datetime(x["date"], format="%m/%d/%Y") for x in rows],
            "Close": [num(x["close"]) for x in rows],
        }).set_index("Date").sort_index()
        return Result(data=df, source="나스닥(Nasdaq)", source_url=f"https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}/historical",
                      as_of=df.index[-1].strftime("%Y-%m-%d"))
    except Exception as e:  # noqa: BLE001
        return Result(error=f"나스닥 시세 오류: {e}")


def us_check_prices(symbol: str) -> Result:
    """미국 가격 교차확인용 두 번째 출처: Stooq → 안 되면 나스닥."""
    st = stooq_prices(symbol)
    if st.ok:
        return st
    nq = nasdaq_prices(symbol)
    if nq.ok:
        return nq
    return Result(error=f"{st.error} / {nq.error}")


# ─────────────────────────────────────────────────────────────
# 교차확인: 서로 다른 두 곳의 종가가 같은지
# ─────────────────────────────────────────────────────────────
@dataclass
class CrossCheck:
    status: str          # "match" | "mismatch" | "unavailable"
    date: str = ""
    a_name: str = ""
    a_value: float = 0.0
    b_name: str = ""
    b_value: float = 0.0
    diff_pct: float = 0.0
    message: str = ""


def cross_check(a: Result, b: Result, tolerance_pct: float = 0.5) -> CrossCheck:
    """두 출처에서 '같은 날짜' 종가를 비교한다. 오늘 장중 값은 비교에서 제외."""
    if not (a.ok and b.ok):
        reason = b.error or a.error or "두 번째 출처 없음"
        return CrossCheck("unavailable", message=f"교차확인 불가: {reason}")

    today = datetime.now(KST).date()
    common = a.data.index.intersection(b.data.index)
    common = [d for d in common if d.date() < today]  # 확정된 종가만
    if not common:
        return CrossCheck("unavailable", message="두 출처에 겹치는 날짜가 없습니다.")
    d = max(common)
    va = float(a.data.loc[d, "Close"])
    vb = float(b.data.loc[d, "Close"])
    diff = abs(va - vb) / va * 100 if va else 100.0
    status = "match" if diff <= tolerance_pct else "mismatch"
    return CrossCheck(
        status=status,
        date=d.strftime("%Y-%m-%d"),
        a_name=a.source,
        a_value=va,
        b_name=b.source,
        b_value=vb,
        diff_pct=diff,
    )


# ─────────────────────────────────────────────────────────────
# 국내: 투자지표, 수급 (pykrx = 한국거래소 공식 통계)
# ─────────────────────────────────────────────────────────────
def _krx_range(days: int) -> tuple[str, str]:
    end = datetime.now(KST)
    start = end - timedelta(days=days)
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d")


def kr_fundamental(code: str) -> Result:
    """PER, PBR, EPS, BPS, 배당수익률, 주당배당금."""
    try:
        from pykrx import stock

        s, e = _krx_range(14)
        df = stock.get_market_fundamental(s, e, code)
        df = df[(df != 0).any(axis=1)]
        if df.empty:
            return Result(error="거래소 투자지표가 비어 있습니다.")
        row = df.iloc[-1]
        return Result(
            data=row,
            source="한국거래소(KRX) 정보데이터시스템",
            source_url="https://data.krx.co.kr",
            as_of=df.index[-1].strftime("%Y-%m-%d"),
            note="PER·EPS는 직전 결산 실적 기준(거래소 산출)입니다.",
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"거래소 투자지표 오류: {e}")


def kr_cap(code: str) -> Result:
    try:
        from pykrx import stock

        s, e = _krx_range(14)
        df = stock.get_market_cap(s, e, code)
        df = df[df["시가총액"] > 0]
        if df.empty:
            return Result(error="시가총액 데이터가 비어 있습니다.")
        return Result(
            data=df.iloc[-1],
            source="한국거래소(KRX) 정보데이터시스템",
            source_url="https://data.krx.co.kr",
            as_of=df.index[-1].strftime("%Y-%m-%d"),
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"시가총액 오류: {e}")


def kr_investor_flow(code: str, days: int = 45) -> Result:
    """투자자별 순매수 금액(원): 개인 / 외국인 / 기관."""
    try:
        from pykrx import stock

        s, e = _krx_range(days)
        df = stock.get_market_trading_value_by_date(s, e, code)
        if df.empty:
            return Result(error="투자자별 매매 데이터가 비어 있습니다.")
        cols = [c for c in ("개인", "외국인합계", "기관합계") if c in df.columns]
        df = df[cols].rename(columns={"외국인합계": "외국인", "기관합계": "기관"})
        return Result(
            data=df,
            source="한국거래소(KRX) 투자자별 거래실적",
            source_url="https://data.krx.co.kr",
            as_of=df.index[-1].strftime("%Y-%m-%d"),
            note="장 마감 후 확정되는 값입니다. 당일 장중에는 전날까지만 보일 수 있습니다.",
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"투자자별 매매 오류: {e}")


# ─────────────────────────────────────────────────────────────
# 국내: 공시·재무·기업정보 (금융감독원 DART 공식 API)
# ─────────────────────────────────────────────────────────────
_DART = None  # 한 번 만든 연결을 종목마다 다시 쓴다


def _hide_key(e) -> str:
    """오류 문구에는 요청 주소가 통째로 들어가곤 한다. 주소에 붙은 API 키를 가린다 (화면은 공개 페이지)."""
    msg = str(e)
    key = secret("DART_API_KEY")
    if key:
        msg = msg.replace(key, "***")
    return re.sub(r"(crtfc_key=)[^&\s'\")]+", r"\1***", msg)


def _dart():
    key = secret("DART_API_KEY")
    if not key:
        return None, "DART API 키가 없습니다. (README의 'API 키 받기' 참고)"
    global _DART
    if _DART is not None:
        return _DART, ""
    try:
        try:
            # opendartreader 0.3 이상: 모듈 이름이 소문자, 클래스를 꺼내 써야 한다
            from opendartreader import OpenDartReader
        except ImportError:
            # 0.2 이하: 모듈 자체를 부르는 방식
            import OpenDartReader

        # 회사 고유번호 목록을 내려받아 작업 폴더의 docs_cache/ 에 하루 동안 보관한다 (.gitignore에 있음)
        _DART = OpenDartReader(key)
        return _DART, ""
    except Exception as e:  # noqa: BLE001
        # 오류 문구에 주소(키 포함)가 섞여 화면에 나가지 않도록 키를 가린다
        return None, f"DART 연결 오류: {_hide_key(e)}"


def kr_company(code: str) -> Result:
    dart, err = _dart()
    if err:
        return Result(error=err)
    try:
        info = dart.company(code)
        return Result(
            data=info,
            source="금융감독원 전자공시(DART)",
            source_url=dart_search_url(code),
            as_of=now_kst(),
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"기업정보 오류: {_hide_key(e)}")


def kr_disclosures(code: str, days: int = 90) -> Result:
    dart, err = _dart()
    if err:
        return Result(error=err)
    try:
        end = datetime.now(KST)
        start = end - timedelta(days=days)
        df = dart.list(code, start=start.strftime("%Y-%m-%d"), end=end.strftime("%Y-%m-%d"))
        if df is None or df.empty:
            return Result(data=pd.DataFrame(), source="금융감독원 전자공시(DART)",
                          source_url=dart_search_url(code), as_of=now_kst(),
                          note=f"최근 {days}일 동안 공시가 없습니다.")
        df = df[["rcept_dt", "report_nm", "flr_nm", "rcept_no"]].copy()
        df["원문"] = df["rcept_no"].map(dart_doc_url)
        df["rcept_dt"] = pd.to_datetime(df["rcept_dt"]).dt.strftime("%Y-%m-%d")
        df = df.rename(columns={"rcept_dt": "날짜", "report_nm": "공시 제목", "flr_nm": "제출인"})
        return Result(
            data=df[["날짜", "공시 제목", "제출인", "원문"]],
            source="금융감독원 전자공시(DART)",
            source_url=dart_search_url(code),
            as_of=now_kst(),
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"공시 목록 오류: {_hide_key(e)}")


KR_ACCOUNTS = {
    "매출액": ["매출액", "수익(매출액)", "영업수익"],
    "영업이익": ["영업이익", "영업이익(손실)"],
    "당기순이익": ["당기순이익", "당기순이익(손실)"],
    "자산총계": ["자산총계"],
    "부채총계": ["부채총계"],
    "자본총계": ["자본총계"],
}


def _to_num(x) -> Optional[float]:
    try:
        s = str(x).replace(",", "").strip()
        return float(s) if s not in ("", "-", "nan") else None
    except ValueError:
        return None


def kr_financials(code: str) -> Result:
    """최근 사업보고서 기준 3개년 주요 재무 (단위: 억원). 연결 우선, 없으면 별도."""
    dart, err = _dart()
    if err:
        return Result(error=err)
    year = datetime.now(KST).year
    last_err = ""
    for y in (year - 1, year - 2):  # 사업보고서는 보통 이듬해 3월 공시
        try:
            df = dart.finstate(code, y, reprt_code="11011")
            if df is None or df.empty:
                continue
            kind = "CFS" if (df["fs_div"] == "CFS").any() else "OFS"
            df = df[df["fs_div"] == kind]
            row0 = df.iloc[0]
            cols = {
                str(row0.get("bfefrmtrm_nm", "")): "bfefrmtrm_amount",
                str(row0.get("frmtrm_nm", "")): "frmtrm_amount",
                str(row0.get("thstrm_nm", "")): "thstrm_amount",
            }
            out = {}
            for label, names in KR_ACCOUNTS.items():
                hit = df[df["account_nm"].isin(names)]
                if hit.empty:
                    continue
                r = hit.iloc[0]
                out[label] = {
                    period: (_to_num(r.get(col)) or float("nan")) / 1e8
                    for period, col in cols.items() if period and period != "nan"
                }
            if not out:
                continue
            table = pd.DataFrame(out).T
            return Result(
                data=table,
                source="금융감독원 전자공시(DART) 사업보고서",
                source_url=dart_doc_url(str(row0["rcept_no"])),
                as_of=f"{y}년 사업보고서",
                note=("연결재무제표" if kind == "CFS" else "별도재무제표") + " 기준, 단위: 억원",
            )
        except Exception as e:  # noqa: BLE001
            last_err = _hide_key(e)
    return Result(error=f"재무제표를 불러오지 못했습니다. {last_err}".strip())


# ─────────────────────────────────────────────────────────────
# 해외: 기업정보·재무·뉴스 (야후 파이낸스)
# ─────────────────────────────────────────────────────────────
def us_info(symbol: str) -> Result:
    try:
        import yfinance as yf

        info = yf.Ticker(symbol).info or {}
        if not info:
            return Result(error="야후 파이낸스 기업정보가 비어 있습니다.")
        return Result(data=info, source="야후 파이낸스", source_url=yahoo_url(symbol), as_of=now_kst())
    except Exception as e:  # noqa: BLE001
        return Result(error=f"기업정보 오류: {e}")


US_ROWS = {
    "매출": ("income_stmt", ["Total Revenue"]),
    "영업이익": ("income_stmt", ["Operating Income"]),
    "순이익": ("income_stmt", ["Net Income", "Net Income Common Stockholders"]),
    "자산총계": ("balance_sheet", ["Total Assets"]),
    "부채총계": ("balance_sheet", ["Total Liabilities Net Minority Interest", "Total Liabilities"]),
    "자본총계": ("balance_sheet", ["Stockholders Equity", "Total Equity Gross Minority Interest"]),
}


def us_financials(symbol: str) -> Result:
    """연간 재무 (단위: 백만 달러 등 해당 통화의 백만 단위)."""
    try:
        import yfinance as yf

        t = yf.Ticker(symbol)
        sheets = {"income_stmt": t.income_stmt, "balance_sheet": t.balance_sheet}
        out = {}
        for label, (sheet, names) in US_ROWS.items():
            df = sheets[sheet]
            if df is None or df.empty:
                continue
            for n in names:
                if n in df.index:
                    s = df.loc[n].dropna()
                    out[label] = {c.strftime("%Y"): v / 1e6 for c, v in s.items()}
                    break
        if not out:
            return Result(error="재무 데이터가 비어 있습니다.")
        table = pd.DataFrame(out).T
        table = table[sorted(table.columns)[-4:]]
        return Result(
            data=table,
            source="야후 파이낸스 (미국 SEC 제출 자료 기반)",
            source_url=f"https://finance.yahoo.com/quote/{symbol}/financials",
            as_of=f"최근 결산 {table.columns[-1]}년",
            note="단위: 백만(해당 통화). 원문은 미국 SEC EDGAR에서 확인할 수 있습니다.",
            extra={"sec": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&ticker={symbol}"},
        )
    except Exception as e:  # noqa: BLE001
        return Result(error=f"재무 데이터 오류: {e}")


def us_news(symbol: str, limit: int = 10) -> Result:
    try:
        import yfinance as yf

        items = []
        for n in (yf.Ticker(symbol).news or [])[:limit]:
            c = n.get("content", n)  # 신·구 버전 형식 모두 대응
            title = c.get("title", "")
            url = (c.get("canonicalUrl") or {}).get("url") or c.get("link", "")
            pub = (c.get("provider") or {}).get("displayName") or c.get("publisher", "")
            ts = c.get("pubDate") or c.get("providerPublishTime")
            if isinstance(ts, (int, float)):
                when = datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d %H:%M")
            elif ts:
                when = pd.to_datetime(ts).tz_convert(KST).strftime("%Y-%m-%d %H:%M")
            else:
                when = ""
            if title and url:
                items.append({"제목": title, "언론사": pub, "시각": when, "링크": url})
        return Result(data=items, source="야후 파이낸스 뉴스", source_url=yahoo_url(symbol) + "/news",
                      as_of=now_kst(), note="영문 기사입니다. 제목을 누르면 원문이 열립니다.")
    except Exception as e:  # noqa: BLE001
        return Result(error=f"뉴스 오류: {e}")


# ─────────────────────────────────────────────────────────────
# 국내 뉴스 (네이버 검색 공식 API)
# ─────────────────────────────────────────────────────────────
def _clean(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or ""))


def kr_news(name: str, limit: int = 10) -> Result:
    cid, csec = secret("NAVER_CLIENT_ID"), secret("NAVER_CLIENT_SECRET")
    if not (cid and csec):
        return Result(error="네이버 API 키가 없어 뉴스를 불러오지 못했습니다. (README 참고)")
    try:
        r = requests.get(
            "https://openapi.naver.com/v1/search/news.json",
            params={"query": f"{name} 주가", "display": limit, "sort": "date"},
            headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": csec},
            timeout=10,
        )
        r.raise_for_status()
        items = []
        for it in r.json().get("items", []):
            when = parsedate_to_datetime(it["pubDate"]).astimezone(KST).strftime("%Y-%m-%d %H:%M")
            link = it.get("originallink") or it.get("link")
            host = re.sub(r"^https?://(www\.)?", "", link).split("/")[0]
            items.append({"제목": _clean(it["title"]), "언론사": host, "시각": when,
                          "링크": link, "요약": _clean(it.get("description", ""))})
        return Result(data=items, source="네이버 뉴스 검색", source_url=f"https://search.naver.com/search.naver?where=news&query={name}",
                      as_of=now_kst(), note="언론사 원문 링크로 연결됩니다.")
    except Exception as e:  # noqa: BLE001
        return Result(error=f"뉴스 오류: {e}")


# ─────────────────────────────────────────────────────────────
# 시장 지표
# ─────────────────────────────────────────────────────────────
# (이름, FinanceDataReader 기호 또는 None, 야후 기호, 묶음)
MARKET_LIST = [
    ("코스피", "KS11", "^KS11", "한국"),
    ("코스닥", "KQ11", "^KQ11", "한국"),
    ("S&P 500", "US500", "^GSPC", "미국"),
    ("나스닥", "IXIC", "^IXIC", "미국"),
    ("다우존스", "DJI", "^DJI", "미국"),
    ("필라델피아 반도체", None, "^SOX", "미국"),
    ("일본 닛케이", "N225", "^N225", "아시아"),
    ("중국 상해", "SSEC", "000001.SS", "아시아"),
    ("원/달러 환율", "USD/KRW", "KRW=X", "환율·금리"),
    ("원/엔 환율 (100엔)", None, "JPYKRW=X", "환율·금리"),
    ("달러 인덱스", None, "DX-Y.NYB", "환율·금리"),
    ("미국 10년 국채금리", None, "^TNX", "환율·금리"),
    ("국제유가 (WTI)", None, "CL=F", "원자재"),
    ("금", None, "GC=F", "원자재"),
    ("구리", None, "HG=F", "원자재"),
    ("비트코인", None, "BTC-USD", "원자재"),
]
MARKET = {n: (f, y) for n, f, y, _ in MARKET_LIST}
MARKET_GROUP = {n: g for n, _, _, g in MARKET_LIST}
MARKET_SCALE = {"원/엔 환율 (100엔)": 100}  # 야후 JPYKRW=X 는 1엔당 원 → 100엔당 원으로


# FinanceDataReader 가 국내 지수는 한국거래소 자료(하루 한 번 보관본)에서, 그 밖은 야후 파이낸스에서 받아 온다
KRX_INDEX_URL = {"KS11": "https://finance.naver.com/sise/sise_index.naver?code=KOSPI",
                 "KQ11": "https://finance.naver.com/sise/sise_index.naver?code=KOSDAQ"}


KRX_INDEX_CODE = {"KS11": "1001", "KQ11": "2001"}  # pykrx 지수 번호 (코스피, 코스닥)


def krx_index(fdr_sym: str) -> Result:
    """코스피·코스닥 지수 한국거래소 공식 일별 값 (pykrx)."""
    try:
        from pykrx import stock

        s, e = _krx_range(45)
        df = stock.get_index_ohlcv_by_date(s, e, KRX_INDEX_CODE[fdr_sym], name_display=False)
        if df is None or df.empty:
            return Result(error="거래소 지수 자료가 비어 있습니다.")
        df = df.rename(columns={"종가": "Close"})
        df = df[df["Close"] > 0][["Close"]]
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return Result(data=df, source="한국거래소(KRX) 지수", source_url=KRX_INDEX_URL[fdr_sym],
                      as_of=df.index[-1].strftime("%Y-%m-%d"),
                      note="장중에는 마지막 값이 그 시각의 지수입니다.")
    except Exception as e:  # noqa: BLE001
        return Result(error=f"거래소 지수 오류: {e}")


def market_snapshot(name: str) -> Result:
    """지수 1개월 일봉. 국내 지수는 거래소 공식 우선, 그다음 FinanceDataReader, 실패 시 야후."""
    fdr_sym, y_sym = MARKET[name]
    start = (datetime.now(KST) - timedelta(days=45)).strftime("%Y-%m-%d")
    if fdr_sym in KRX_INDEX_CODE:
        r = krx_index(fdr_sym)
        if r.ok:
            return r
    if fdr_sym is None:
        return yahoo_prices(y_sym, period="2mo")
    try:
        import FinanceDataReader as fdr

        df = fdr.DataReader(fdr_sym, start)
        if df is not None and not df.empty:
            df.index = pd.to_datetime(df.index).tz_localize(None)
            krx = fdr_sym in KRX_INDEX_URL
            return Result(
                data=df[["Close"]].dropna(),
                source="한국거래소(KRX) 지수 (FinanceDataReader 보관본)" if krx else "야후 파이낸스 (FinanceDataReader 경유)",
                source_url=KRX_INDEX_URL[fdr_sym] if krx else yahoo_url(y_sym),
                as_of=df.index[-1].strftime("%Y-%m-%d"),
                note="그날 장중 어느 시점에 저장된 값이라 확정 종가와 다를 수 있습니다." if krx else "",
            )
    except Exception:
        pass
    r = yahoo_prices(y_sym, period="2mo")
    return r


# ─────────────────────────────────────────────────────────────
# 구글 뉴스 RSS (API 키 필요 없음) — 국내·해외 뉴스를 폭넓게
# ─────────────────────────────────────────────────────────────
def google_news(query: str = "", lang: str = "ko", limit: int = 15, topic: str = "") -> Result:
    """query 검색 또는 topic(BUSINESS 등) 헤드라인. lang: 'ko' 또는 'en'."""
    import xml.etree.ElementTree as ET
    from urllib.parse import quote

    loc = "hl=ko&gl=KR&ceid=KR:ko" if lang == "ko" else "hl=en-US&gl=US&ceid=US:en"
    if topic:
        url = f"https://news.google.com/rss/headlines/section/topic/{topic}?{loc}"
        view = f"https://news.google.com/topics/{topic}?{loc}"
    else:
        # 최근 2일 기사만
        url = f"https://news.google.com/rss/search?q={quote(query + ' when:2d')}&{loc}"
        view = f"https://news.google.com/search?q={quote(query)}&{loc}"
    import time

    try:
        for attempt in range(3):
            time.sleep(0.4)  # 구글이 연달아 묻는 것을 막지 않도록 조금씩 쉰다
            r = requests.get(url, headers=UA, timeout=15)
            if r.status_code != 429:
                break
            time.sleep(5 * (attempt + 1))
        r.raise_for_status()
        root = ET.fromstring(r.content)
        items = []
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            src = it.find("source")
            press = (src.text or "").strip() if src is not None else ""
            if press and title.endswith(" - " + press):
                title = title[: -len(press) - 3]
            pub = it.findtext("pubDate")
            when = parsedate_to_datetime(pub).astimezone(KST).strftime("%Y-%m-%d %H:%M") if pub else ""
            items.append({"제목": _clean(title), "언론사": press, "시각": when,
                          "링크": it.findtext("link") or "", "lang": lang})
            if len(items) >= limit:
                break
        items.sort(key=lambda x: x["시각"], reverse=True)
        return Result(data=items, source="구글 뉴스 (각 언론사 기사 모음)", source_url=view, as_of=now_kst())
    except Exception as e:  # noqa: BLE001
        return Result(error=f"구글 뉴스 오류: {e}")


# ─────────────────────────────────────────────────────────────
# 언론사·기관 RSS — 가능한 한 넓게. 하나가 막혀도 나머지는 계속.
# (주소가 바뀌면 check_data.py 에서 FAIL로 보임 → 이 목록만 고치면 됨)
# ─────────────────────────────────────────────────────────────
FEEDS = [
    # 국내
    ("연합뉴스 경제", "ko", "https://www.yna.co.kr/rss/economy.xml"),
    ("연합뉴스 마켓", "ko", "https://www.yna.co.kr/rss/market.xml"),
    ("연합뉴스 산업", "ko", "https://www.yna.co.kr/rss/industry.xml"),
    ("연합뉴스 국제", "ko", "https://www.yna.co.kr/rss/international.xml"),
    ("한국경제 증권", "ko", "https://www.hankyung.com/feed/finance"),
    ("한국경제 경제", "ko", "https://www.hankyung.com/feed/economy"),
    ("한국경제 국제", "ko", "https://www.hankyung.com/feed/international"),
    ("한국경제 IT", "ko", "https://www.hankyung.com/feed/it"),
    ("매일경제 증권", "ko", "https://www.mk.co.kr/rss/50200011/"),
    ("매일경제 경제", "ko", "https://www.mk.co.kr/rss/30100041/"),
    ("매일경제 국제", "ko", "https://www.mk.co.kr/rss/30300018/"),
    ("매일경제 기업", "ko", "https://www.mk.co.kr/rss/50100032/"),
    ("조선비즈", "ko", "https://biz.chosun.com/arc/outboundfeeds/rss/?outputType=xml"),
    # 해외
    ("CNBC 주요뉴스", "en", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
    ("CNBC 테크", "en", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910"),
    ("MarketWatch 주요뉴스", "en", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    # 뺀 피드 (2026-12-01): CNBC 금융, MarketWatch 시장 — 접속은 되지만 세 번 실행 내내 최근 36시간 기사 0개(업데이트 멈춤)
    ("Yahoo Finance", "en", "https://feeds.finance.yahoo.com/rss/2.0/headline?s=%5EGSPC,%5EIXIC,%5EDJI&region=US&lang=en-US"),
    ("Investing.com", "en", "https://www.investing.com/rss/news.rss"),
    ("미국 연준(Fed) 발표", "en", "https://www.federalreserve.gov/feeds/press_all.xml"),
]

# 구글 뉴스 검색어 — 언론사 RSS가 놓치는 주제를 메운다
TOPIC_QUERIES = [
    ("ko", "코스피 OR 코스닥 증시"), ("ko", "환율 OR 원달러"), ("ko", "금리 한국은행"),
    ("ko", "반도체 업황"), ("ko", "2차전지 OR 배터리 업황"), ("ko", "자동차 수출"),
    ("ko", "바이오 OR 제약 업계"), ("ko", "국제유가 OR 원자재"), ("ko", "중국 경제"),
    ("ko", "미국 증시 마감"), ("ko", "부동산 정책"), ("ko", "정부 경제정책 발표"),
    ("en", "stock market today"), ("en", "Federal Reserve interest rates"), ("en", "semiconductor industry"),
    ("en", "AI chips Nvidia"), ("en", "oil prices OPEC"), ("en", "China economy"), ("en", "earnings report this week"),
]


BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/130.0 Safari/537.36",
              "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"}


def rss(name: str, url: str, lang: str, limit: int = 60) -> Result:
    import xml.etree.ElementTree as ET

    try:
        # 한국경제는 브라우저가 아닌 이름표(User-Agent)를 403으로 막는 날이 있다 (2026-12-01 실행)
        r = requests.get(url, headers=BROWSER_UA, timeout=15)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        items = []
        # RSS(item) / Atom(entry) 모두
        ns = {"a": "http://www.w3.org/2005/Atom"}
        nodes = list(root.iter("item")) or root.findall(".//a:entry", ns)
        for it in nodes[:limit]:
            title = it.findtext("title") or it.findtext("a:title", namespaces=ns) or ""
            link = it.findtext("link") or ""
            if not link:
                le = it.find("a:link", ns)
                link = le.get("href", "") if le is not None else ""
            pub = it.findtext("pubDate") or it.findtext("a:updated", namespaces=ns) or it.findtext(
                "{http://purl.org/dc/elements/1.1/}date") or ""
            try:
                when = pd.to_datetime(pub, utc=True).tz_convert(KST).strftime("%Y-%m-%d %H:%M") if pub else ""
            except Exception:  # noqa: BLE001
                try:
                    when = parsedate_to_datetime(pub).astimezone(KST).strftime("%Y-%m-%d %H:%M")
                except Exception:  # noqa: BLE001
                    when = ""
            desc = _clean(it.findtext("description") or "")[:200]
            if title.strip() and link.strip():
                items.append({"제목": _clean(title).strip(), "언론사": name.split(" ")[0], "시각": when,
                              "링크": link.strip(), "요약": desc, "lang": lang, "feed": name})
        return Result(data=items, source=name, source_url=url, as_of=now_kst())
    except Exception as e:  # noqa: BLE001
        return Result(error=f"{name} 오류: {e}")


# ─────────────────────────────────────────────────────────────
# 기사 본문 추출 — 제목만으로 판단하지 않도록 (영상의 '본문 추출' 단계)
# 언론사 직접 링크만 시도. 구글 뉴스 경유 링크는 건너뛴다.
# ─────────────────────────────────────────────────────────────
def article_body(url: str, limit: int = 1500) -> str:
    if not url or "news.google.com" in url or url == "#":
        return ""
    try:
        r = requests.get(url, headers=UA, timeout=10)
        r.raise_for_status()
        r.encoding = r.apparent_encoding or r.encoding
        try:
            import trafilatura

            text = trafilatura.extract(r.text, include_comments=False, include_tables=False) or ""
        except ImportError:
            paras = re.findall(r"<p[^>]*>(.*?)</p>", r.text, re.S | re.I)
            text = " ".join(_clean(p) for p in paras if len(_clean(p)) > 30)
        return re.sub(r"\s+", " ", text).strip()[:limit]
    except Exception:  # noqa: BLE001
        return ""
