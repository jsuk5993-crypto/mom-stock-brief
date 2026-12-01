"""
2단계: AI 정리 (Claude API) → data.json 에 'ai' 항목 추가

안전장치
- AI에게는 우리가 모은 기사와 숫자만 준다. 그 밖의 내용은 쓰지 못하게 한다.
- 뉴스에서 나온 모든 문장은 [기사 번호]를 달아야 하고, 없는 번호를 달면 그 문장은 버린다.
- "사세요/파세요" 같은 지시 문장은 걸러낸다. 결정은 어머니가 하신다.
- 가격 숫자는 AI가 쓰지 않고, 화면이 data.json의 실제 값으로 보여준다.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import llm

ROOT = Path(__file__).parent

SYSTEM = """당신은 70대 어머니께 주식 소식을 정리해 드리는 꼼꼼한 도우미입니다.

반드시 지킬 것:
1. 아래에 주어진 기사와 숫자만 근거로 씁니다. 주어지지 않은 사실, 전망치, 소문은 쓰지 않습니다.
2. 기사에서 나온 내용에는 문장마다 끝에 근거 기사 번호를 refs에 넣습니다. 근거가 없으면 쓰지 않습니다.
3. "사세요", "파세요", "매수/매도 추천", "지금이 기회" 같은 지시나 권유는 절대 쓰지 않습니다.
   사실과, 그 사실이 왜 주가에 중요할 수 있는지만 설명합니다. 결정은 어머니가 하십니다.
4. 짧고 쉬운 문장. 한 문장 40자 안팎. 어려운 말은 괄호로 풀어 씁니다. 예: 실적(회사가 번 돈).
5. 가격·퍼센트 숫자는 새로 계산하거나 지어내지 않습니다. 필요하면 주어진 숫자를 그대로 씁니다.
6. 관련 기사가 부족하면 부족하다고 솔직히 씁니다.
7. 출력은 JSON 하나만. 다른 말은 쓰지 않습니다."""

STOCK_FORMAT = """다음 형식의 JSON으로만 답하세요:
{
  "headline": "오늘 이 종목 상황을 한 문장으로 (주가 움직임 + 가장 중요한 이유, 이유가 기사에 없으면 '뚜렷한 이유가 된 기사는 없습니다')",
  "headline_refs": [기사번호...],
  "good": [{"text": "좋은 소식", "refs": [번호]}],         // 0~3개
  "worry": [{"text": "걱정되는 소식", "refs": [번호]}],     // 0~3개
  "watch": ["앞으로 지켜볼 일 (예: 실적발표일, 공시, 주어진 가격대)"],  // 1~3개, 주어진 정보로만
  "if_up": "주가가 계속 오른다면 어떤 이유 때문일지 (기사 근거)",
  "if_down": "주가가 내린다면 어떤 이유 때문일지 (기사 근거)",
  "scenario_refs": [번호...],
  "questions": ["사거나 팔기 전에 어머니가 스스로 확인해 볼 질문"],   // 1~2개
  "scores": {"기사번호": 점수}
}
scores: 이 회사에 대한 기사 하나하나의 감성 점수. -1(아주 나쁜 소식) ~ 0(중립) ~ +1(아주 좋은 소식).
이 회사 주가에 영향이 없는 기사는 넣지 마세요. 0.7 이상 또는 -0.7 이하는 정말 큰 소식에만 쓰세요."""


def _ask(prompt: str, max_tokens: int = 1800) -> dict | None:
    return llm.ask(prompt, SYSTEM, max_tokens)


# ─────────────────────────────────────────────────────────────
# 검증: 없는 기사 번호, 지시·권유 문장 걸러내기
# ─────────────────────────────────────────────────────────────
BANNED = re.compile(r"(사세요|파세요|매수하세요|매도하세요|매수\s*추천|매도\s*추천|사야\s*합니다|팔아야\s*합니다|"
                    r"지금이\s*기회|담으세요|정리하세요|손절하세요)")


def _refs(v, valid: set[int]) -> list[int]:
    out = []
    for x in v or []:
        try:
            i = int(x)
        except (TypeError, ValueError):
            continue
        if i in valid and i not in out:
            out.append(i)
    return out


def _clean_items(items, valid) -> list[dict]:
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text", "")).strip()
        refs = _refs(it.get("refs"), valid)
        if text and refs and not BANNED.search(text):
            out.append({"text": text, "refs": refs})
    return out[:3]


def _clean_text(s) -> str:
    """권유 문장이 섞여 있으면 그 문장만 빼고 나머지는 살린다."""
    s = str(s or "").strip()
    if not BANNED.search(s):
        return s
    parts = re.split(r"(?<=[.!?。])\s+|(?<=다\.)\s*", s)
    return " ".join(p for p in parts if p and not BANNED.search(p)).strip()


def validate_stock(raw: dict, valid: set[int]) -> dict:
    return {
        "headline": _clean_text(raw.get("headline")),
        "headline_refs": _refs(raw.get("headline_refs"), valid),
        "good": _clean_items(raw.get("good"), valid),
        "worry": _clean_items(raw.get("worry"), valid),
        "watch": [w for w in (_clean_text(x) for x in raw.get("watch") or []) if w][:3],
        "if_up": _clean_text(raw.get("if_up")),
        "if_down": _clean_text(raw.get("if_down")),
        "scenario_refs": _refs(raw.get("scenario_refs"), valid),
        "questions": [q for q in (_clean_text(x) for x in raw.get("questions") or []) if q][:2],
        "scores": clean_scores(raw.get("scores"), valid),
    }


def clean_scores(raw, valid: set[int]) -> dict[int, float]:
    out = {}
    for k, v in (raw or {}).items() if isinstance(raw, dict) else []:
        try:
            i, f = int(k), float(v)
        except (TypeError, ValueError):
            continue
        if i in valid:
            out[i] = max(-1.0, min(1.0, round(f, 2)))
    return out


def mood(scores: dict) -> dict:
    """감성 점수 묶음 → 좋은/보통/걱정 개수와 평균."""
    v = list(scores.values())
    return {"good": sum(x >= 0.3 for x in v), "bad": sum(x <= -0.3 for x in v),
            "neutral": sum(-0.3 < x < 0.3 for x in v), "avg": round(sum(v) / len(v), 2) if v else None,
            "strong": sorted((i for i, x in scores.items() if abs(x) >= 0.7), key=lambda i: -abs(scores[i]))}


# ─────────────────────────────────────────────────────────────
# 프롬프트 만들기
# ─────────────────────────────────────────────────────────────
def _num(v, d=0):
    return "-" if v is None else f"{v:,.{d}f}"


def stock_prompt(s: dict) -> str:
    p, ind = s.get("price", {}), s.get("ind", {})
    dp = 0 if s["market"] == "KR" else 2
    unit = "원" if s["market"] == "KR" else s.get("currency", "USD")
    lines = [f"[종목] {s['name']} ({s['code']}, {'국내' if s['market'] == 'KR' else '미국'})",
             f"[가격] {p.get('date')} {_num(p.get('last'), dp)}{unit}, 전날 대비 {p.get('pct', 0):+.2f}%"]
    if ind:
        lines.append("[차트 사실] " + " ".join(ind.get("facts", [])))
        lines.append("[기간 수익률] " + ", ".join(f"{k} {v:+.1f}%" for k, v in ind["ret"].items() if v is not None))
        lines.append(f"[가격대] 20일 평균 {_num(ind.get('ma20'), dp)}, 60일 평균 {_num(ind.get('ma60'), dp)}, "
                     f"1년 최고 {_num(ind.get('high52'), dp)}, 1년 최저 {_num(ind.get('low52'), dp)}")
    fv = (s.get("fundamental") or {}).get("values") or {}
    if fv:
        lines.append("[투자지표] " + ", ".join(f"{k} {v if isinstance(v, str) else _num(v, 2)}"
                                             for k, v in fv.items() if v is not None))
    fl = (s.get("flow") or {}).get("sum20")
    if fl:
        lines.append("[최근 20일 순매수] " + ", ".join(f"{k} {v / 1e8:+,.0f}억원" for k, v in fl.items() if v is not None))
    h = s.get("holding") or {}
    if h.get("avg_price"):
        lines.append(f"[어머니 보유] 평균 매수가 {_num(h['avg_price'], dp)}{unit}"
                     + (f", 정해두신 목표가 {_num(h['target'], dp)}" if h.get("target") else "")
                     + (f", 정해두신 손절가 {_num(h['stop'], dp)}" if h.get("stop") else ""))
    dis = (s.get("disclosures") or {}).get("items") or []
    if dis:
        lines.append("[최근 공시] " + " / ".join(f"{d['날짜']} {d['공시 제목']}" for d in dis[:6]))
    lines.append("\n[기사 목록]")
    for n in s.get("news", []):
        lines.append(f"[{n['id']}] ({n['시각']}, {n['언론사']}) {n.get('제목_ko') or n['제목']}" + (f" — {n['요약'][:120]}" if n.get("요약") else "")
                     + (f"\n    본문 앞부분: {n['본문'][:700]}" if n.get("본문") else ""))
    if not s.get("news"):
        lines.append("(수집된 기사 없음)")
    return "\n".join(lines) + "\n\n" + STOCK_FORMAT


# ─────────────────────────────────────────────────────────────
def main() -> None:
    path = ROOT / "data.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not llm.available():
        print("AI를 쓸 수 없어 AI 정리를 건너뜁니다 — claude 명령이 없거나 키가 없습니다 (기사는 전부 그대로 보입니다).")
        data["ai_status"] = "AI 정리 꺼짐 (claude 명령 또는 키 없음)"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        return

    import world_ai

    names = [s["name"] for s in data["stocks"]]
    errors = []
    try:
        world_ai.translate_stock_news(data["stocks"])
    except Exception as e:  # noqa: BLE001
        errors.append(f"종목 기사 번역: {e}")
    for s in data["stocks"]:
        if not s.get("price"):
            continue
        valid = {n["id"] for n in s.get("news", [])}
        try:
            raw = _ask(stock_prompt(s))
            s["ai"] = validate_stock(raw, valid) if raw else None
            if s["ai"]:
                for n in s["news"]:
                    if n["id"] in s["ai"]["scores"]:
                        n["score"] = s["ai"]["scores"][n["id"]]
                s["ai"]["mood"] = mood(s["ai"]["scores"])
            print(f"· AI 정리: {s['name']} {'완료' if raw else '형식 오류'}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{s['name']}: {e}")
            print(f"· AI 오류 {s['name']}: {e}")
    world_ai.process(data, errors)
    data["ai_status"] = f"AI 정리: {llm.label()}, 이번 실행 호출 {llm.calls}번" + (f" (일부 오류 {len(errors)}건)" if errors else "")
    data["ai_errors"] = errors
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(data["ai_status"])
    for err in errors:
        print("  AI 오류:", str(err)[:200])
    try:
        report(data)
    except Exception as e:  # noqa: BLE001  대조표가 실패해도 페이지는 만들어져야 한다
        print("AI 대조표 출력 오류:", e)


def report(data: dict) -> None:
    """AI가 쓴 문장과 근거 기사 제목을 실행 기록에 나란히 찍는다 (원문 대조용). 보유 정보는 찍지 않는다."""
    def t(n):
        return (n.get("제목_ko") or n["제목"])[:70]

    print("\n===== AI 정리 대조표 (문장 ← 근거 기사) =====")
    for s in data["stocks"]:
        a = s.get("ai")
        if not a:
            print(f"■ {s['name']}: AI 정리 없음")
            continue
        by = {n["id"]: n for n in s.get("news", [])}
        print(f"■ {s['name']}  분위기 {a.get('mood', {}).get('good')}좋음/{a.get('mood', {}).get('neutral')}보통/"
              f"{a.get('mood', {}).get('bad')}걱정")
        print(f"  한줄: {a['headline']}")
        for r in a.get("headline_refs", []):
            print(f"      ← [{r}] {t(by[r])}")
        for k, lab in (("good", "좋은"), ("worry", "걱정")):
            for it in a.get(k, []):
                print(f"  {lab}: {it['text']}")
                for r in it["refs"]:
                    print(f"      ← [{r}] {t(by[r])}")
        print(f"  오른다면: {a.get('if_up', '')}")
        print(f"  내린다면: {a.get('if_down', '')}")
        for r in a.get("scenario_refs", []):
            print(f"      ← [{r}] {t(by[r])}")
        for x in a.get("watch", []):
            print(f"  지켜볼 일: {x}")
        for x in a.get("questions", []):
            print(f"  질문: {x}")
    w = data["world"]
    wa = w.get("ai") or {}
    by = {n["id"]: n for n in w.get("items", [])}
    print("■ 세상 소식")
    print(f"  큰 그림: {wa.get('big_picture', '(없음)')}")
    for r in wa.get("big_refs", []):
        print(f"      ← [{r}] {t(by[r])}")
    for m in wa.get("for_my_stocks", []):
        print(f"  내 종목 {m['name']}: {m['text']}")
        for r in m["refs"]:
            print(f"      ← [{r}] {t(by[r])}")
    for x in wa.get("important", []):
        print(f"  중요 {x['score']:+.1f}: {t(by[x['id']])} | {x['why']}")
    th = w.get("themes") or {}
    print("  주제별 기사 수: " + ", ".join(f"{k} {len(v['ids'])}" for k, v in th.items()))
    print("============================================\n")


if __name__ == "__main__":
    main()
