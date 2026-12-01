"""
관심 종목(☆) 우체통 — 어머니가 페이지에서 ☆를 누르면 구글 설문지로 '넣기/빼기'가 한 줄씩 쌓이고,
자동 실행이 그 응답 시트를 읽어 지금의 관심 종목 목록(최대 10개)을 만든다.

보내는 것은 종목코드·이름·넣기/빼기뿐이다. 매수가·수량(보유 정보)은 절대 보내지 않는다 (app.js).

GitHub Secret 두 개 (둘 다 없으면 이 기능은 꺼지고, watchlist.json 목록만 쓴다):
- STAR_FORM_PREFILL : 설문지 '미리 채워진 링크'. 동작=add, 종목코드=005930, 이름=삼성전자 로 채워서 만든 주소.
                      여기서 설문 제출 주소와 칸 번호(entry.숫자)를 뽑아 페이지에 넣는다.
- STAR_SHEET_CSV    : 응답 시트 '웹에 게시 → CSV' 주소. 자동 실행이 읽는다. 페이지에는 넣지 않는다.
"""
from __future__ import annotations

import csv
import io
import os
import re
from urllib.parse import parse_qsl, urlsplit

import requests

MAX_STARS = 10
KR_CODE = re.compile(r"\d{6}")
US_CODE = re.compile(r"[A-Z][A-Z.]{0,5}")


def valid_code(code: str) -> bool:
    return bool(KR_CODE.fullmatch(code) or US_CODE.fullmatch(code))


def form_config() -> dict | None:
    """미리 채워진 링크 → {"url": 제출 주소, "action": entry.., "code": entry.., "name": entry..}."""
    link = os.environ.get("STAR_FORM_PREFILL", "").strip()
    if not link:
        return None
    parts = urlsplit(link)
    m = re.search(r"(/forms/d/e/[^/]+)/", parts.path)
    if parts.netloc != "docs.google.com" or not m:
        print("STAR_FORM_PREFILL 형식 오류: docs.google.com/forms/d/e/.../viewform?... 주소여야 합니다")
        return None
    cfg = {"url": f"https://docs.google.com{m.group(1)}/formResponse"}
    for k, v in parse_qsl(parts.query):
        if not k.startswith("entry."):
            continue
        v = v.strip()
        if v.lower() == "add":
            cfg["action"] = k
        elif KR_CODE.fullmatch(v):
            cfg["code"] = k
        elif v:
            cfg["name"] = k
    if not {"action", "code", "name"} <= cfg.keys():
        print("STAR_FORM_PREFILL 에서 칸을 찾지 못했습니다: 동작=add, 종목코드=005930, 이름=삼성전자 로 채운 링크인지 확인")
        return None
    return cfg


def replay(rows: list[dict]) -> list[dict]:
    """설문 응답(시간순)을 차례로 적용해 지금의 목록을 만든다. 넘치면 오래 전에 넣은 것부터 뺀다."""
    out: list[dict] = []
    for r in rows:
        code = (r.get("code") or "").strip().upper()
        action = (r.get("action") or "").strip().lower()
        if not valid_code(code):
            continue
        out = [x for x in out if x["code"] != code]
        if action == "add":
            name = (r.get("name") or "").strip()[:30] or code
            out.append({"code": code, "name": name, "market": "KR" if KR_CODE.fullmatch(code) else "US"})
    return out[-MAX_STARS:]


def _pick(header: list[str], *words: str) -> int | None:
    for i, h in enumerate(header):
        if any(w in h.replace(" ", "").lower() for w in words):
            return i
    return None


def read_sheet() -> tuple[list[dict], str]:
    """응답 시트 CSV → (목록, 오류). Secret 이 없으면 ([], '')."""
    url = os.environ.get("STAR_SHEET_CSV", "").strip()
    if not url:
        return [], ""
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
        if not rows:
            return [], ""
        header = rows[0]
        ia, ic, iname = _pick(header, "동작", "action"), _pick(header, "코드", "code"), _pick(header, "이름", "name")
        if ia is None or ic is None:
            return [], f"응답 시트에서 '동작'·'종목코드' 칸을 찾지 못했습니다 (첫 줄: {header[:5]})"
        recs = [{"action": row[ia] if ia < len(row) else "", "code": row[ic] if ic < len(row) else "",
                 "name": row[iname] if iname is not None and iname < len(row) else ""} for row in rows[1:]]
        return replay(recs), ""
    except Exception as e:  # noqa: BLE001
        return [], f"관심 종목 시트를 읽지 못했습니다: {e}"
