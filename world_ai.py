"""
세상 뉴스 AI 처리 — 무료 한도 안에서 돌도록 호출 수를 최소로.

1) 영어 제목 번역 (빠른 모델, 80개씩 묶어서)
2) 모든 기사 주제 분류 (빠른 모델, 200개씩 묶어서)
3) 주제별 요약 + 오늘의 큰 그림 + 내 종목 영향 (기본 모델, 한 번에)

기사는 하나도 버리지 않는다. AI가 실패하면 분류 없이 전체 목록이 그대로 보인다.
모든 정리 문장은 기사 번호 근거가 있어야 하고, 권유 문장은 걸러낸다 (ai.py 검증 함수).
"""
from __future__ import annotations

import llm
from ai import SYSTEM, _clean_items, _clean_text, _refs

THEMES = ["내 종목 관련", "한국 증시", "미국·해외 증시", "금리·환율·물가", "반도체·AI·IT",
          "자동차·배터리·에너지", "바이오·헬스케어", "원자재·유가·금", "중국·일본·아시아",
          "정부 정책·규제", "기업 실적·공시", "부동산", "국제 정세", "기타"]


def _batches(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def title(n: dict) -> str:
    return n.get("제목_ko") or n["제목"]


def translate_titles(items: list[dict]) -> int:
    en = [n for n in items if n.get("lang") == "en" and not n.get("제목_ko")]
    done = 0
    for b in _batches(en, 80):
        prompt = ("다음 영어 뉴스 제목을 70대 한국 어르신이 이해하기 쉬운 자연스러운 한국어로 옮기세요. "
                  "회사·인물 이름은 한국에서 흔히 쓰는 표기로. 내용을 더하거나 빼지 마세요.\n"
                  '형식: {"번호": "번역", ...} JSON 하나만.\n\n'
                  + "\n".join(f"{n['id']}: {n['제목']}" for n in b))
        raw = llm.ask(prompt, "정확한 번역가입니다. JSON만 출력합니다.", 8000, fast=True) or {}
        by_id = {n["id"]: n for n in b}
        for k, v in raw.items():
            try:
                n = by_id.get(int(k))
            except ValueError:
                continue
            if n and isinstance(v, str) and v.strip():
                n["제목_ko"] = v.strip()
                done += 1
    return done


def translate_stock_news(stocks: list[dict]) -> None:
    for s in stocks:
        if any(n.get("lang") == "en" and not n.get("제목_ko") for n in s.get("news", [])):
            translate_titles(s["news"])


def classify(items: list[dict], names: list[str]) -> dict[int, str]:
    out: dict[int, str] = {}
    for b in _batches(items, 200):
        prompt = (f"관심 종목: {', '.join(names)}\n주제 목록: {', '.join(THEMES)}\n"
                  "아래 기사 하나하나를 가장 알맞은 주제 하나에 넣으세요. 관심 종목 회사 자체에 대한 기사면 '내 종목 관련'.\n"
                  '형식: {"주제 이름": [번호, ...], ...} JSON 하나만. 모든 번호가 한 번씩 들어가야 합니다.\n\n'
                  + "\n".join(f"{n['id']}: {title(n)}" for n in b))
        raw = llm.ask(prompt, "꼼꼼한 뉴스 분류 담당입니다. JSON만 출력합니다.", 6000, fast=True) or {}
        valid = {n["id"] for n in b}
        for theme, ids in raw.items():
            if theme in THEMES:
                for i in _refs(ids, valid):
                    out.setdefault(i, theme)
    for n in items:
        out.setdefault(n["id"], "기타")
    return out


SUMMARY_FORMAT = """위 주제별 기사 전체를 바탕으로 다음 JSON으로만 답하세요:
{
  "big_picture": "오늘 세상 경제 분위기를 3~4문장으로. 가장 중요한 흐름부터.",
  "big_refs": [번호...],
  "for_my_stocks": [{"name": "관심 종목 이름", "text": "오늘 소식 중 이 종목에 영향이 있을 만한 것", "refs": [번호]}],
  "important": [{"id": 번호, "score": 감성점수, "why": "왜 중요한지 한 문장", "who": "영향 받는 곳(시장·업종·종목)"}],
  "themes": {
    "주제 이름": {"summary": "이 주제의 오늘 상황 2~3문장", "summary_refs": [번호],
                 "points": [{"text": "중요한 소식과 왜 중요한지", "refs": [번호]}]}
  }
}
themes에는 아래에 나온 주제를 모두 넣고, points는 주제마다 중요한 것부터 최대 5개.
important: 전체 기사 중 주식시장에 영향이 큰 기사 최대 12개. score는 -1(시장에 아주 나쁨) ~ +1(아주 좋음).
±0.7을 넘는 점수는 정말 큰 소식에만."""


def summarize_all(themes: dict, by_id: dict, names: list[str]) -> dict | None:
    lines = [f"[어머니 관심 종목] {', '.join(names)}", ""]
    for t, v in themes.items():
        lines.append(f"## {t} (기사 {len(v['ids'])}개)")
        for i in v["ids"][:150]:
            n = by_id[i]
            lines.append(f"[{i}] ({n['시각']}, {n['언론사']}) {title(n)}"
                         + (f" — {n['요약'][:80]}" if n.get("요약") else ""))
        lines.append("")
    return llm.ask("\n".join(lines) + "\n" + SUMMARY_FORMAT, SYSTEM, 12000)


def process(data: dict, errors: list) -> None:
    world, names = data["world"], [s["name"] for s in data["stocks"]]
    items = world["items"]
    if not items:
        return
    try:
        print(f"· 영어 제목 번역 {translate_titles(items)}개")
    except Exception as e:  # noqa: BLE001
        errors.append(f"번역: {e}")
    try:
        theme_of = classify(items, names)
    except Exception as e:  # noqa: BLE001
        errors.append(f"분류: {e}")
        return  # 분류 실패 → 화면은 출처별 전체 목록으로
    themes: dict = {t: {"ids": []} for t in THEMES}
    for n in items:
        n["theme"] = theme_of[n["id"]]
        themes[n["theme"]]["ids"].append(n["id"])
    themes = {t: v for t, v in themes.items() if v["ids"]}
    by_id = {n["id"]: n for n in items}
    try:
        raw = summarize_all(themes, by_id, names) or {}
    except Exception as e:  # noqa: BLE001
        errors.append(f"요약: {e}")
        raw = {}
    for t, v in themes.items():
        tr = (raw.get("themes") or {}).get(t) or {}
        valid = set(v["ids"])
        if tr:
            v["ai"] = {"summary": _clean_text(tr.get("summary")),
                       "summary_refs": _refs(tr.get("summary_refs"), valid),
                       "points": _clean_items(tr.get("points"), valid)[:5]}
    world["themes"] = themes
    valid = set(by_id)
    mine = []
    for it in raw.get("for_my_stocks") or []:
        t, refs = _clean_text(it.get("text")), _refs(it.get("refs"), valid)
        if it.get("name") in names and t and refs:
            mine.append({"name": it["name"], "text": t, "refs": refs})
    important = []
    for it in raw.get("important") or []:
        try:
            i, sc = int(it.get("id")), max(-1.0, min(1.0, float(it.get("score"))))
        except (TypeError, ValueError, AttributeError):
            continue
        why = _clean_text(it.get("why"))
        if i in valid and why:
            by_id[i]["score"] = round(sc, 2)
            important.append({"id": i, "score": round(sc, 2), "why": why, "who": _clean_text(it.get("who"))})
    important.sort(key=lambda x: -abs(x["score"]))
    world["ai"] = {"big_picture": _clean_text(raw.get("big_picture")),
                   "big_refs": _refs(raw.get("big_refs"), valid), "for_my_stocks": mine,
                   "important": important[:12]}
