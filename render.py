"""
3단계: data.json → site/index.html (한 장짜리, 휴대폰·PC 겸용)
"""
from __future__ import annotations

import json
from datetime import datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent
WEEK = "월화수목금토일"


def e(x) -> str:
    return escape("" if x is None else str(x), quote=True)


def money(v, market, cur="USD", sign=False) -> str:
    if v is None:
        return "-"
    s = "+" if sign and v > 0 else ("-" if sign and v < 0 else "")
    v = abs(v) if sign else v
    if market == "KR" or cur == "KRW":
        return f"{s}{v:,.0f}원"
    sym = {"USD": "$", "EUR": "€", "JPY": "¥"}.get(cur, "")
    return f"{s}{sym}{v:,.2f}" if sym else f"{s}{v:,.2f} {cur}"


def updown(v) -> tuple[str, str]:
    if v is None or v == 0:
        return "flat", "–"
    return ("up", "▲") if v > 0 else ("down", "▼")


def pct(v) -> str:
    return "-" if v is None else f"{v:+.2f}%"


def when_kr(s: str) -> str:
    try:
        d = datetime.strptime(s, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return e(s)
    ampm = "오전" if d.hour < 12 else "오후"
    h = d.hour if d.hour <= 12 else d.hour - 12
    return f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]}) {ampm} {h}:{d.minute:02d}"


def src_line(m: dict | None, extra: str = "") -> str:
    if not m:
        return ""
    if m.get("error"):
        return f'<p class="src err">자료를 불러오지 못했습니다: {e(m["error"])}</p>'
    parts = [f'출처 <a href="{e(m["url"])}" target="_blank" rel="noopener">{e(m["source"])}</a>']
    if m.get("as_of"):
        parts.append(f"기준 {e(m['as_of'])}")
    if m.get("note"):
        parts.append(e(m["note"]))
    if extra:
        parts.append(extra)
    return '<p class="src">' + " · ".join(parts) + "</p>"


def refs_html(refs, news_by_id) -> str:
    out = []
    for r in refs or []:
        n = news_by_id.get(r)
        if n:
            out.append(f'<a class="ref" href="{e(n["링크"])}" target="_blank" rel="noopener" '
                       f'title="{e(n["언론사"])}: {e(n.get("제목_ko") or n["제목"])}">{r}</a>')
    return "".join(out)


# ─────────────────────────────────────────────────────────────
# 차트: SVG는 선만, 글자는 HTML로 (휴대폰에서도 글씨가 안 작아지게)
# ─────────────────────────────────────────────────────────────
def chart(s: dict) -> str:
    ser = s.get("series") or []
    pts = [r for r in ser if r[1] is not None]
    if len(pts) < 5:
        return ""
    market, cur = s["market"], s.get("currency", "USD")
    # 내 매수가·목표가 선은 어머니가 브라우저에 입력한 값으로 JS가 그린다 (app.js)
    vals = [v for r in pts for v in r[1:4] if v is not None]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.06 or 1
    lo, hi = lo - pad, hi + pad
    n = len(pts)
    W, H = 1000, 300

    def x(i):
        return i / (n - 1) * W

    def y(v):
        return H - (v - lo) / (hi - lo) * H

    def path(col):
        d, pen = [], "M"
        for i, r in enumerate(pts):
            if r[col] is None:
                pen = "M"
                continue
            d.append(f"{pen}{x(i):.1f},{y(r[col]):.1f}")
            pen = "L"
        return " ".join(d)

    first, last = pts[0][1], pts[-1][1]
    line_cls = "up" if last >= first else "down"
    vmax = max((r[4] or 0) for r in pts) or 1
    bars = "".join(
        f'<rect x="{x(i) - W / n * 0.35:.1f}" y="{60 - (r[4] or 0) / vmax * 60:.1f}" '
        f'width="{W / n * 0.7:.1f}" height="{(r[4] or 0) / vmax * 60:.1f}"/>'
        for i, r in enumerate(pts))
    data = json.dumps({"d": [r[0] for r in pts], "c": [r[1] for r in pts],
                       "m": market, "u": cur, "lo": lo, "hi": hi, "code": s["code"]}, ensure_ascii=False)
    mid = pts[n // 2][0]
    return f"""
<figure class="chart" data-s='{e(data)}'>
  <div class="legend"><span class="k kp {line_cls}">주가</span><span class="k ma20">20일 평균</span><span class="k ma60">60일 평균</span><span class="lrefs"></span></div>
  <div class="plot">
    <svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" aria-hidden="true">
      <g class="refs"></g>
      <path class="ma60" d="{path(3)}"/><path class="ma20" d="{path(2)}"/>
      <path class="price {line_cls}" d="{path(1)}"/>
      <line class="cross" x1="0" x2="0" y1="0" y2="{H}"/>
    </svg>
    <div class="reflabs"></div>
    <span class="lastlab {line_cls}" style="top:{y(last) / H * 100:.1f}%">{money(last, market, cur)}</span>
    <div class="tip" hidden></div>
  </div>
  <svg class="vol" viewBox="0 0 {W} 60" preserveAspectRatio="none" aria-hidden="true">{bars}</svg>
  <div class="dates"><span>{e(pts[0][0])}</span><span>{e(mid)}</span><span>{e(pts[-1][0])}</span></div>
  <figcaption>최근 6개월 · 아래 막대는 거래량 · 차트를 누르면 그날 가격이 보입니다</figcaption>
</figure>"""


def spark(series, cls) -> str:
    v = [x for x in series or [] if x is not None]
    if len(v) < 2:
        return ""
    lo, hi = min(v), max(v)
    rng = hi - lo or 1
    d = " ".join(f"{'M' if i == 0 else 'L'}{i / (len(v) - 1) * 100:.1f},{30 - (p - lo) / rng * 28 - 1:.1f}"
                 for i, p in enumerate(v))
    return f'<svg class="spark {cls}" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><path d="{d}"/></svg>'


# ─────────────────────────────────────────────────────────────
# 블록들
# ─────────────────────────────────────────────────────────────
def short_date(s: str) -> str:
    """'2026-11-30' → '11/30' (지표 칸에 넣는 짧은 기준일)."""
    try:
        d = datetime.strptime(str(s)[:10], "%Y-%m-%d")
        return f"{d.month}/{d.day}"
    except ValueError:
        return e(s)


def market_block(mk: list[dict]) -> str:
    groups: dict[str, list[str]] = {}
    failed = []
    for m in mk:
        g = m.get("group", "")
        meta_ = m.get("meta") or {}
        if m.get("last") is None:
            # 실패는 실패로: 칸에는 짧게, 이유는 아래 '불러오지 못한 지표'에 그대로
            cell = f'<div class="mk"><b>{e(m["name"])}</b><span class="flat">불러오기 실패</span></div>'
            failed.append(f'<li><b>{e(m["name"])}</b>: {e(meta_.get("error") or "자료가 비어 있습니다")}</li>')
        else:
            cls, ar = updown(m["pct"])
            day = f'<small class="md">{short_date(meta_["as_of"])} 기준</small>' if meta_.get("as_of") else ""
            cell = (f'<div class="mk"><b>{e(m["name"])}</b><span class="mv">{m["last"]:,.2f}</span>'
                    f'<span class="{cls}">{ar} {pct(m["pct"])}</span>{day}{spark(m.get("series"), cls)}</div>')
        groups.setdefault(g, []).append(cell)
    body = "".join(f'<h3 class="mg">{e(g)}</h3><div class="mks">{"".join(c)}</div>' for g, c in groups.items())
    # 출처마다: 이름, 그 출처에서 받은 지표와 원본 링크
    by_src: dict[str, list[str]] = {}
    for m in mk:
        meta_ = m.get("meta") or {}
        if m.get("last") is not None and meta_.get("source"):
            link = (f'<a href="{e(meta_["url"])}" target="_blank" rel="noopener">{e(m["name"])}</a>'
                    if meta_.get("url") else e(m["name"]))
            by_src.setdefault(meta_["source"], []).append(link)
    srcs = " / ".join(f'{e(k)}: {", ".join(v)}' for k, v in by_src.items())
    src = (f'<p class="src">출처 {srcs} · 등락률은 바로 전 거래일 대비 · 그래프는 최근 1개월 흐름</p>' if srcs
           else '<p class="src err">시장 지표를 한 곳에서도 불러오지 못했습니다.</p>')
    fail = (f'<details class="feeds"><summary>불러오지 못한 지표 {len(failed)}개와 이유</summary>'
            f'<ul class="why">{"".join(failed)}</ul></details>' if failed else "")
    return f'<div class="band"><h2>시장 한눈에</h2>{body}{src}{fail}</div>'


def badge(score) -> str:
    if score is None:
        return ""
    if score >= 0.7:
        c, t = "up strong", "▲ 아주 좋은 소식"
    elif score >= 0.3:
        c, t = "up", "▲ 좋은 소식"
    elif score <= -0.7:
        c, t = "down strong", "▼ 아주 나쁜 소식"
    elif score <= -0.3:
        c, t = "down", "▼ 걱정 소식"
    else:
        c, t = "flat", "• 보통"
    return f'<span class="badge {c}">{t} <i>{score:+.1f}</i></span>'


def art_li(n: dict) -> str:
    ko = n.get("제목_ko")
    main = ko or n["제목"]
    orig = f'<small class="orig">{e(n["제목"])}</small>' if ko else ""
    meta_ = " · ".join(x for x in (n.get("언론사"), n.get("시각")) if x)
    return (f'<li class="art" value="{n["id"]}" data-t="{e((main + " " + n["제목"] + " " + (n.get("언론사") or "")).lower())}">'
            f'{badge(n.get("score"))}<a href="{e(n["링크"])}" target="_blank" rel="noopener">{e(main)}</a>{orig}<small>{e(meta_)}</small></li>')


def world_panes(w: dict) -> str:
    items = w.get("items") or []
    by_id = {n["id"]: n for n in items}
    ai = w.get("ai") or {}
    feeds = w.get("feeds") or []
    ok_feeds = [f for f in feeds if f.get("count")]
    bad_feeds = [f for f in feeds if f.get("error")]
    if items:
        stat = (f'<p class="stat">최근 {w.get("hours", 36)}시간 동안 <b>{len(ok_feeds)}곳</b>에서 모은 '
                f'<b>기사 {len(items):,}개</b>, 언론사 {w.get("press_count", 0)}곳. 하나도 버리지 않았습니다.</p>')
        if bad_feeds:
            stat += (f'<p class="src err">{len(bad_feeds)}곳은 이번에 불러오지 못했습니다. '
                     '"전체 찾기" 맨 아래 "뉴스를 모은 곳"에서 이유를 볼 수 있습니다.</p>')
    else:
        stat = ('<p class="src err">이번에는 뉴스를 한 곳에서도 불러오지 못했습니다. '
                '"전체 찾기" 맨 아래 "뉴스를 모은 곳"에서 이유를 볼 수 있습니다.</p>')

    # 1) 꼭 볼 소식
    imp_html = ""
    imp = ai.get("important") or []

    def imp_li(x):
        n = by_id.get(x["id"])
        if not n:
            return ""
        who = f'<p class="who">영향: {e(x["who"])}</p>' if x.get("who") else ""
        return (f'<li>{badge(x["score"])}<a class="t" href="{e(n["링크"])}" target="_blank" rel="noopener">'
                f'{e(n.get("제목_ko") or n["제목"])}</a><p>{e(x["why"])}</p>{who}'
                f'<small>{e(n.get("언론사", ""))} · {e(n.get("시각", ""))}</small></li>')
    if imp:
        strong = [x for x in imp if abs(x["score"]) >= 0.7]
        rest = [x for x in imp if abs(x["score"]) < 0.7]
        imp_html += ('<p class="src">AI가 모든 기사에 점수를 매겨 시장에 영향이 아주 큰 것(±0.7 이상)만 골랐습니다. '
                     '+는 좋은 소식, -는 나쁜 소식입니다.</p>')
        imp_html += f'<ul class="imp">{"".join(imp_li(x) for x in strong)}</ul>' if strong else '<p>오늘은 아주 큰 소식이 없습니다.</p>'
        if rest:
            imp_html += (f'<details class="all"><summary>그다음으로 중요한 소식 {len(rest)}개</summary>'
                         f'<ul class="imp">{"".join(imp_li(x) for x in rest)}</ul></details>')
    if ai.get("big_picture"):
        imp_html += f'<h3 class="sub">오늘의 큰 그림</h3><p class="lead">{e(ai["big_picture"])}{refs_html(ai.get("big_refs"), by_id)}</p>'
    if ai.get("for_my_stocks"):
        imp_html += '<h3 class="sub">내 종목에 영향이 있을 만한 소식</h3><ul class="mine-news">' + "".join(
            f'<li><b class="tag">{e(m["name"])}</b> {e(m["text"])}{refs_html(m["refs"], by_id)}</li>'
            for m in ai["for_my_stocks"]) + "</ul>"
    if not imp_html:
        imp_html = '<p>AI 정리가 아직 없습니다. "주제별"이나 "전체 찾기" 버튼에서 기사를 직접 보실 수 있습니다.</p>'

    # 2) 주제별
    themes = w.get("themes") or {}
    th = ""
    if themes:
        for t, v in themes.items():
            ta = v.get("ai") or {}
            summ = (f'<p>{e(ta["summary"])}{refs_html(ta.get("summary_refs"), by_id)}</p>' if ta.get("summary") else "")
            pts = "".join(f'<li>{e(p["text"])}{refs_html(p["refs"], by_id)}</li>' for p in ta.get("points", []))
            arts = "".join(art_li(by_id[x]) for x in v["ids"] if x in by_id)
            th += (f'<details class="theme"><summary><span>{e(t)}</span><em>기사 {len(v["ids"])}개</em></summary>{summ}'
                   f'{"<ul class=points>" + pts + "</ul>" if pts else ""}'
                   f'<details class="all"><summary>기사 {len(v["ids"])}개 모두 보기</summary><ol class="news">{arts}</ol></details></details>')
        th += '<p class="ai-note">주제를 누르면 펼쳐집니다. 요약과 분류는 AI가 했고, 작은 숫자를 누르면 근거 기사가 열립니다.</p>'
    else:
        groups: dict[str, list[dict]] = {}
        for n in items:
            groups.setdefault(n.get("feed", "기타"), []).append(n)
        for g, ns in groups.items():
            th += (f'<details class="theme"><summary><span>{e(g)}</span><em>기사 {len(ns)}개</em></summary>'
                   f'<ol class="news">{"".join(art_li(n) for n in ns)}</ol></details>')

    # 3) 전체 찾기
    rows = "".join(f'<li>{e(f["name"])}: '
                   + (f'<span class="err">불러오지 못함</span> <small>{e(f["error"])}</small>' if f.get("error")
                      else f'{f["count"]}개')
                   + "</li>" for f in feeds)
    search = ('<div class="search"><label for="q">찾을 말을 넣으세요</label>'
              '<input id="q" type="search" placeholder="예: 삼성, 금리, 유가" autocomplete="off">'
              '<p id="qn" class="src" aria-live="polite"></p></div>'
              f'<ol class="news" id="allnews">{"".join(art_li(n) for n in items)}</ol>'
              f'<details class="feeds"><summary>뉴스를 모은 곳 {len(feeds)}곳 보기</summary><ul>{rows}</ul></details>')
    return stat + tabs("world", [("imp", "꼭 볼 소식", imp_html), ("theme", "주제별", th),
                                 ("all", "전체 찾기", search)])


def holding_block(s: dict) -> str:
    """어머니가 등록한 보유 정보는 브라우저에만 있으므로 JS(app.js)가 이 칸을 채운다."""
    return f'<div class="hold" data-code="{e(s["code"])}"></div>'


def stamp(s: dict) -> str:
    c = s.get("cross") or {}
    m, cur = s["market"], s.get("currency", "USD")
    if c.get("status") == "match":
        return (f'<p class="stamp ok">✔ 두 곳에서 확인한 가격이 같습니다 '
                f'<small>{e(c["date"])} 종가 · {e(c["a_name"])} {money(c["a_value"], m, cur)} / '
                f'{e(c["b_name"])} {money(c["b_value"], m, cur)}</small></p>')
    if c.get("status") == "mismatch":
        return (f'<p class="stamp bad">⚠ 두 곳의 가격이 {c["diff_pct"]:.2f}% 다릅니다. 증권사 앱에서 확인하세요 '
                f'<small>{e(c["date"])} 종가 · {e(c["a_name"])} {money(c["a_value"], m, cur)} / '
                f'{e(c["b_name"])} {money(c["b_value"], m, cur)}</small></p>')
    return f'<p class="stamp na">ⓘ 한 곳의 자료만 확인했습니다 <small>{e(c.get("message", ""))}</small></p>'


def fundamentals(s: dict) -> str:
    f = s.get("fundamental") or {}
    v = f.get("values") or {}
    m, cur = s["market"], s.get("currency", "USD")
    ind = s.get("ind") or {}
    rows = []
    if v.get("시가총액"):
        cap = v["시가총액"]
        if m == "KR":
            txt = f"{cap / 1e12:,.1f}조원" if cap >= 1e12 else f"{cap / 1e8:,.0f}억원"
        else:
            txt = f"{cap / 1e12:,.2f}조 {cur}" if cap >= 1e12 else f"{cap / 1e8:,.0f}억 {cur}"
        rows.append(("시가총액 (회사 전체 값)", txt))
    for k, lab, suf in (("PER", "PER (이익 대비 주가)", "배"), ("PBR", "PBR (자산 대비 주가)", "배"),
                        ("배당수익률(%)", "배당수익률", "%")):
        if v.get(k) is not None:
            rows.append((lab, f"{v[k]:,.2f}{suf}"))
    if v.get("다음 실적발표"):
        rows.append(("다음 실적발표", e(v["다음 실적발표"])))
    if ind.get("high52"):
        rows.append(("1년 최고", money(ind["high52"], m, cur)))
        rows.append(("1년 최저", money(ind["low52"], m, cur)))
    fl = (s.get("flow") or {}).get("sum20") or {}
    for k in ("외국인", "기관", "개인"):
        if fl.get(k) is not None:
            cls, ar = updown(fl[k])
            rows.append((f"최근 20일 {k}", f'<span class="{cls}">{fl[k] / 1e8:+,.0f}억원 {"순매수" if fl[k] > 0 else "순매도"}</span>'))
    if not rows:
        return src_line(f.get("meta"))
    cells = "".join(f"<div><b>{k}</b><span>{val}</span></div>" for k, val in rows)
    out = f'<div class="grid">{cells}</div>' + src_line(f.get("meta"))
    if s.get("flow", {}).get("meta"):
        out += src_line(s["flow"]["meta"])
    return out


def tabs(group: str, panes: list[tuple[str, str, str]], first: str | None = None) -> str:
    """버튼을 누르면 해당 칸만 보이는 묶음. panes: (키, 버튼 글자, 내용)"""
    panes = [p for p in panes if p[2]]
    if not panes:
        return ""
    first = first or panes[0][0]
    btns = "".join(
        f'<button type="button" class="seg" role="tab" data-g="{e(group)}" data-p="{e(k)}" '
        f'aria-selected="{"true" if k == first else "false"}">{e(label)}</button>' for k, label, _ in panes)
    bodies = "".join(
        f'<div class="pane" role="tabpanel" data-g="{e(group)}" data-p="{e(k)}"{"" if k == first else " hidden"}>{html}</div>'
        for k, _, html in panes)
    return f'<div class="segs" role="tablist">{btns}</div>{bodies}'


def stock_block(s: dict) -> str:
    sid = e(s["code"])
    m, cur = s["market"], s.get("currency", "USD")
    flag = "국내" if m == "KR" else "미국"
    head = (f'<header><h2>{e(s["name"])}</h2><span class="code">{flag} · {e(s["code"])}</span>'
            f'<button type="button" class="star" data-star="{sid}" data-name="{e(s["name"])}" data-m="{e(m)}">☆ 관심 종목에 넣기</button></header>')
    p = s.get("price")
    if not p:
        return (f'<article class="stock" data-code="{sid}">{head}'
                f'{src_line(s.get("price_meta"))}</article>')
    by_id = {n["id"]: n for n in s.get("news", [])}
    cls, ar = updown(p["diff"])
    top = (f'<article class="stock" data-code="{sid}">{head}'
           f'<div class="pricebox"><span class="price">{money(p["last"], m, cur)}</span>'
           f'<span class="chg {cls}">{ar} {money(abs(p["diff"]), m, cur)} ({pct(p["pct"])})</span>'
           f'<span class="asof">{e(p["date"])} 기준 · 전날 대비</span></div>')

    ai = s.get("ai") or {}
    # 요약
    summ = [holding_block(s)]
    if ai.get("headline"):
        summ.append(f'<p class="headline">{e(ai["headline"])}{refs_html(ai.get("headline_refs"), by_id)}</p>')
        md = ai.get("mood") or {}
        tot = (md.get("good", 0) + md.get("neutral", 0) + md.get("bad", 0))
        if tot:
            seg = "".join(f'<span class="{c}" style="width:{md[k] / tot * 100:.1f}%"></span>'
                          for k, c in (("good", "g"), ("neutral", "n"), ("bad", "b")) if md.get(k))
            summ.append(f'<div class="mood"><p><b>관련 기사 {tot}개의 분위기</b> '
                        f'<span class="up">좋은 소식 {md["good"]}</span> · 보통 {md["neutral"]} · '
                        f'<span class="down">걱정 소식 {md["bad"]}</span></p><div class="bar">{seg}</div></div>')
        g = "".join(f'<li>{e(i["text"])}{refs_html(i["refs"], by_id)}</li>' for i in ai.get("good", []))
        w = "".join(f'<li>{e(i["text"])}{refs_html(i["refs"], by_id)}</li>' for i in ai.get("worry", []))
        summ.append('<div class="two">'
                    f'<div class="good"><h4>▲ 좋은 소식</h4><ul>{g or "<li class=none>눈에 띄는 소식 없음</li>"}</ul></div>'
                    f'<div class="worry"><h4>▼ 걱정되는 소식</h4><ul>{w or "<li class=none>눈에 띄는 소식 없음</li>"}</ul></div></div>')
    else:
        summ.append('<p class="src">AI 정리가 아직 없습니다. 그래프와 소식 버튼에서 자료를 직접 보실 수 있습니다.</p>')
    summ.append(stamp(s))

    # 그래프
    ind = s.get("ind") or {}
    graph = chart(s)
    if ind.get("facts"):
        rets = "".join(
            f'<span><b>{k}</b><i class="{updown(v)[0]}">{pct(v)}</i></span>' for k, v in ind["ret"].items() if v is not None)
        graph += (f'<div class="rets">{rets}</div><h4>그래프가 보여주는 사실</h4>'
                  f'<ul class="facts">{"".join(f"<li>{e(x)}</li>" for x in ind["facts"])}</ul>')
    graph += src_line(s.get("price_meta"))

    # 소식
    news = s.get("news") or []
    news_html = ""
    if news:
        ranked = sorted(news, key=lambda n: -abs(n.get("score") or 0))
        news_html += (f'<p class="src">관련 기사 {len(news)}개 전부입니다. 점수가 큰 소식부터 보여드립니다.</p>'
                      f'<ol class="news">{"".join(art_li(n) for n in ranked)}</ol>')
    dis = s.get("disclosures") or {}
    if dis.get("items"):
        li = "".join(f'<li><a href="{e(d["원문"])}" target="_blank" rel="noopener">{e(d["공시 제목"])}</a>'
                     f'<small>{e(d["날짜"])} · {e(d["제출인"])}</small></li>' for d in dis["items"])
        news_html += f'<h4>회사가 직접 낸 공시 (최근 30일)</h4><ul class="news">{li}</ul>{src_line(dis.get("meta"))}'
    elif dis.get("meta", {}).get("error"):
        news_html += f'<h4>회사가 직접 낸 공시</h4>{src_line(dis["meta"])}'
    news_html = news_html or '<p>모은 기사가 없습니다.</p>'

    # 정보
    links = "".join(f'<a class="btn" href="{e(u)}" target="_blank" rel="noopener">{e(k)}에서 직접 보기</a>'
                    for k, u in (s.get("links") or {}).items())
    info = f'{fundamentals(s)}<div class="links">{links}</div>'
    if s.get("about"):
        info += f'<h4>무슨 회사인가요 (영문 원문)</h4><p class="src">{e(s["about"])}</p>'

    # 생각 노트
    plan = ""
    if ai.get("if_up") or ai.get("watch"):
        sc = refs_html(ai.get("scenario_refs"), by_id)
        plan = '<div class="plan">'
        if ai.get("if_up"):
            plan += f'<p><b class="up">오른다면</b> {e(ai["if_up"])}</p>'
        if ai.get("if_down"):
            plan += f'<p><b class="down">내린다면</b> {e(ai["if_down"])}{sc}</p>'
        if ai.get("watch"):
            plan += "<p><b>지켜볼 일</b></p><ul>" + "".join(f"<li>{e(x)}</li>" for x in ai["watch"]) + "</ul>"
        if ai.get("questions"):
            plan += "<p><b>결정하기 전에 스스로 물어볼 것</b></p><ul>" + "".join(f"<li>{e(x)}</li>" for x in ai["questions"]) + "</ul>"
        plan += '<p class="ai-note">AI가 기사와 숫자를 바탕으로 정리한 참고 메모입니다. 사고팔지는 직접 정하세요.</p></div>'

    return top + tabs(f"s{sid}", [("sum", "요약", "".join(summ)), ("chart", "그래프", graph),
                                   ("news", f"소식 {len(news)}", news_html), ("info", "정보", info),
                                   ("plan", "생각 노트", plan)]) + "</article>"


def watch_view(data: dict) -> str:
    """관심 종목 화면의 뼈대. 목록은 어머니 브라우저에 저장된 ☆ 목록으로 app.js가 채운다."""
    st = data.get("stars") or {}
    mx = st.get("max", 10)
    if st.get("on"):
        how = (f'☆를 누른 종목은 다음 정리(아침 6시·낮 12시·저녁 6시 무렵)부터 그래프·소식·AI 정리까지 나옵니다. '
               f'최대 {mx}개까지 넣을 수 있습니다.')
    else:
        how = (f'최대 {mx}개까지 넣을 수 있습니다. 그래프·소식·AI 정리는 자녀가 목록에 추가한 종목만 나옵니다. '
               '넣은 뒤 아래 "자녀에게 보내기"를 눌러 알려 주세요.')
    err = f'<p class="src err">{e(st["error"])}</p>' if st.get("error") else ""
    return f"""<div class="band"><h2>관심 종목</h2>
<div id="watch-list" class="picks"></div>
<div class="mine-actions">
  <button type="button" class="act main" id="btn-star-add">☆ 관심 종목 넣기</button>
  <button type="button" class="act" id="btn-star-share"{'' if not st.get('on') else ' hidden'}>자녀에게 보내기</button>
</div>
<div id="watch-form" class="form" hidden></div>
<p class="src">{how} 이 목록은 종목 이름만 담고, 산 가격·수량은 보내지 않습니다.</p>{err}
</div><div class="slot" data-v="watch"></div>"""


def mine_view() -> str:
    """내 주식 화면의 뼈대. 내용은 어머니 브라우저에 저장된 보유 정보로 app.js가 채운다."""
    return """<div class="band"><h2>내 주식</h2>
<div id="mine-total"></div>
<div id="mine-list" class="hlist"></div>
<div class="mine-actions">
  <button type="button" class="act main" id="btn-add">＋ 내 주식 등록하기</button>
  <button type="button" class="act" id="btn-manage" hidden>고치기·지우기</button>
  <button type="button" class="act" id="btn-share" hidden>자녀에게 보내기</button>
</div>
<div id="mine-form" class="form" hidden></div>
<p class="src">등록한 내용은 이 휴대폰(또는 컴퓨터) 안에만 저장되고 어디에도 보내지 않습니다. 다른 기기에서는 따로 등록해야 합니다.</p>
</div><div class="slot" data-v="mine"></div>"""


def page_data(data: dict) -> str:
    """app.js가 쓰는 자료 (가격·환율·국내 전 종목). </script>가 깨지지 않게 이스케이프."""
    fx = next((m.get("last") for m in data["market"] if m["name"] == "원/달러 환율" and m.get("last")), None)
    stocks = [{"code": s["code"], "name": s["name"], "market": s["market"], "cur": s.get("currency", "USD"),
               "last": (s.get("price") or {}).get("last"), "pct": (s.get("price") or {}).get("pct"),
               "date": (s.get("price") or {}).get("date"), "detail": bool(s.get("price"))} for s in data["stocks"]]
    server_h = {s["code"]: s["holding"] for s in data["stocks"] if (s.get("holding") or {}).get("avg_price")}
    uni = data.get("universe") or {}
    import stars

    st = data.get("stars") or {}
    d = {"stocks": stocks, "fx": fx, "uni": uni.get("rows", []), "uniAsOf": (uni.get("meta") or {}).get("as_of", ""),
         "serverHoldings": server_h, "owner": data.get("owner", "어머니"),
         # 설문 제출 주소는 페이지에 들어가므로 공개된다. 응답 시트 주소(STAR_SHEET_CSV)는 넣지 않는다.
         "form": stars.form_config(), "starMax": st.get("max", stars.MAX_STARS),
         "starCodes": st.get("codes") or [s["code"] for s in data["stocks"]]}
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


CSS = (ROOT / "style.css").read_text(encoding="utf-8")
JS = (ROOT / "chart.js").read_text(encoding="utf-8") + "\n" + (ROOT / "app.js").read_text(encoding="utf-8")


def render(data: dict) -> str:
    stocks = data["stocks"]
    start = "mine"
    sample = '<p class="sample">이 화면은 디자인 확인용 예시 자료입니다. 실제 숫자가 아닙니다.</p>' if data.get("sample") else ""
    w = world_panes(data["world"])
    nav = [("mine", "내 주식"), ("watch", "관심 종목"), ("world", "세상 소식"), ("market", "시장")]
    navs = "".join(f'<button type="button" class="nv" data-view="{k}" aria-current="{"page" if k == start else "false"}">{t}</button>'
                   for k, t in nav)
    about = f"""<details class="about"><summary>이 수첩은 어떻게 만들어지나요?</summary><ul>
    <li><b>주가</b>: 국내는 네이버 증권, 해외는 야후 파이낸스에서 받고, 다른 한 곳과 다시 비교해 같은지 확인합니다.</li>
    <li><b>투자지표·외국인/기관 매매</b>: 한국거래소 공식 통계입니다.</li>
    <li><b>공시</b>: 금융감독원 전자공시시스템(DART) 원문으로 연결됩니다.</li>
    <li><b>뉴스</b>: 국내외 언론사와 구글 뉴스에서 모읍니다. 제목을 누르면 원문이 열립니다.</li>
    <li><b>점수</b>: AI가 기사마다 -1(나쁜 소식)~+1(좋은 소식) 점수를 매기고, ±0.7이 넘는 큰 소식만 '꼭 볼 소식'에 올립니다. 점수는 참고용이며 AI가 틀릴 수 있습니다.</li>
    <li><b>AI 정리</b>: 모은 기사와 숫자만 읽고 정리합니다. 근거 기사 번호가 없는 문장은 자동으로 지우고, 사라·팔라는 말은 하지 않도록 막아 두었습니다.</li>
    <li>매일 아침 6시, 낮 12시, 저녁 6시 무렵에 새로 정리합니다. 장중 가격은 그 사이에 바뀌니 실제 주문은 증권사 앱 가격을 기준으로 하세요.</li>
  </ul><p class="src">{e(data.get('ai_status', ''))} · 이 수첩은 정보를 모아 보여줄 뿐 투자를 권하지 않습니다.</p></details>"""
    hide = lambda k: "" if k == start else " hidden"  # noqa: E731
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow">
<title>{e(data['owner'])}의 주식 수첩</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/pretendard.min.css">
<style>{CSS}</style></head><body>
<header class="top band">
  <h1>{e(data['owner'])}의 주식 수첩</h1>
  <p class="updated">{when_kr(data['generated_at'])} 기준으로 새로 정리했습니다</p>
  {sample}
</header>
<main>
<section class="view" id="mine"{hide("mine")}>{mine_view()}</section>
<section class="view" id="watch"{hide("watch")}>{watch_view(data)}</section>
<section class="view" id="world"{hide("world")}><div class="band"><h2>오늘 세상 소식</h2>{w}</div></section>
<section class="view" id="market"{hide("market")}>{market_block(data['market'])}<div class="band">{about}</div></section>
</main>
<div id="store" hidden>{''.join(stock_block(s) for s in stocks)}</div>
<nav class="bottom" aria-label="화면 바꾸기">{navs}</nav>
<script id="page-data" type="application/json">{page_data(data)}</script>
<script>{JS}</script>
</body></html>"""


def main() -> None:
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    out = ROOT / "site"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(render(data), encoding="utf-8")
    print("site/index.html 저장")


if __name__ == "__main__":
    main()
