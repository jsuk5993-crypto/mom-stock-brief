"""
AI 호출 창구 하나로 모음.

어떤 AI를 쓸지는 자동으로 고른다 (LLM_PROVIDER로 직접 지정 가능):
1. claude_code : Claude Max/Pro 구독 (CLAUDE_CODE_OAUTH_TOKEN, `claude setup-token`으로 발급) — 추가 비용 0원, 구독 한도에서 차감
2. gemini      : 구글 Gemini 무료 등급 (GEMINI_API_KEY) — 비용 0원
3. anthropic   : Claude API 키 (ANTHROPIC_API_KEY) — 유료
1번이 실패하면 GEMINI_API_KEY가 있을 때 2번으로 한 번 더 시도한다.

무료 등급은 분당·하루 호출 수 제한이 있으므로
- 호출 사이에 잠깐 쉬고 (LLM_PAUSE 초, 기본 6초)
- 429(한도 초과)·503이면 기다렸다가 최대 4번 다시 시도하고
- 그래도 안 되면 None을 돌려줘서, AI 정리 없이도 페이지는 만들어지게 한다.
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

def _auto() -> str:
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return "claude_code"
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "claude_code"  # 내 PC에서 claude 로그인 상태로 돌릴 때


PROVIDER = (os.environ.get("LLM_PROVIDER") or _auto()).lower()
CC_MODEL = os.environ.get("CLAUDE_CODE_MODEL", "sonnet")
CC_FAST = os.environ.get("CLAUDE_CODE_MODEL_FAST", "haiku")

# 무료 등급 모델 (구글 AI Studio 가격표에서 'Free of charge'로 확인한 이름. 바뀌면 환경변수로 교체)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")            # 정리·요약
GEMINI_FAST = os.environ.get("GEMINI_MODEL_FAST", "gemini-3.5-flash-lite")   # 번역·분류
CLAUDE_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
CLAUDE_FAST = os.environ.get("ANTHROPIC_MODEL_FAST", "claude-haiku-5-5")
PAUSE = float(os.environ.get("LLM_PAUSE", "6" if PROVIDER == "gemini" else "1"))

_last = 0.0
calls = 0


def available() -> bool:
    if PROVIDER == "claude_code":
        import shutil

        return shutil.which("claude") is not None
    if PROVIDER == "anthropic":
        return bool(os.environ.get("ANTHROPIC_API_KEY"))
    return bool(os.environ.get("GEMINI_API_KEY"))


def label() -> str:
    if PROVIDER == "claude_code":
        return f"Claude 구독 (Claude Code {CC_MODEL} / {CC_FAST})"
    if PROVIDER == "anthropic":
        return f"Claude ({CLAUDE_MODEL} / {CLAUDE_FAST})"
    return f"Gemini 무료 ({GEMINI_MODEL} / {GEMINI_FAST})"


def _json(text: str) -> dict | None:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None


def _gemini(prompt: str, system: str, max_tokens: int, fast: bool) -> str:
    model = GEMINI_FAST if fast else GEMINI_MODEL
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"},
        json={
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": max_tokens,
                                 "responseMimeType": "application/json"},
        },
        timeout=180,
    )
    if r.status_code in (429, 500, 503):
        raise _Retry(f"Gemini {r.status_code}: {r.text[:200]}")
    r.raise_for_status()
    cands = r.json().get("candidates") or []
    if not cands:
        return ""
    return "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))


def _claude(prompt: str, system: str, max_tokens: int, fast: bool) -> str:
    import anthropic

    client = anthropic.Anthropic()
    msg = client.messages.create(model=CLAUDE_FAST if fast else CLAUDE_MODEL, max_tokens=max_tokens,
                                 system=system, messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


_CC_DIR = ""


def _empty_dir() -> str:
    """claude 를 빈 폴더에서 실행한다.

    이 저장소 폴더에서 실행하면 호출할 때마다 CLAUDE.md(개발 안내문)까지 함께 읽어
    구독 한도를 더 쓰고, 기사 정리와 상관없는 지시가 섞인다.
    """
    global _CC_DIR
    if not _CC_DIR:
        import tempfile

        _CC_DIR = tempfile.mkdtemp(prefix="mom-stock-ai-")
    return _CC_DIR


def _claude_code(prompt: str, system: str, max_tokens: int, fast: bool) -> str:
    """Claude Code CLI를 '한 번 묻고 답 받기' 모드로. 도구는 모두 막는다."""
    import subprocess

    r = subprocess.run(
        ["claude", "-p", "--output-format", "text", "--model", CC_FAST if fast else CC_MODEL,
         "--append-system-prompt", system + "\n도구를 쓰지 말고, 요청한 JSON 하나만 출력하세요.",
         "--disallowedTools", "Bash,Edit,Write,Read,Glob,Grep,WebFetch,WebSearch,NotebookEdit,Task"],
        input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=600,
        cwd=_empty_dir(),
    )
    if r.returncode != 0:
        msg = (r.stderr or r.stdout)[-300:]
        if any(k in msg.lower() for k in ("rate", "limit", "overloaded", "529", "429")):
            raise _Retry(f"Claude Code 한도/과부하: {msg}")
        raise RuntimeError(f"Claude Code 오류: {msg}")
    return r.stdout


class _Retry(Exception):
    pass


def ask(prompt: str, system: str, max_tokens: int = 2000, fast: bool = False) -> dict | None:
    """JSON 하나를 돌려받는다. 실패하면 None."""
    global _last, calls
    for attempt in range(5):
        wait = PAUSE - (time.time() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.time()
        try:
            calls += 1
            fn = {"claude_code": _claude_code, "anthropic": _claude}.get(PROVIDER, _gemini)
            return _json(fn(prompt, system, max_tokens, fast))
        except _Retry as e:
            if attempt == 4:
                return _fallback(prompt, system, max_tokens, fast, e)
            time.sleep(20 * (attempt + 1))  # 한도 초과면 점점 길게 쉬고 다시
        except Exception as e:  # noqa: BLE001
            return _fallback(prompt, system, max_tokens, fast, e)
    return None


def _fallback(prompt, system, max_tokens, fast, err):
    """구독(Claude Code)이 안 되면 Gemini 무료로 한 번 더. 그것도 없으면 오류를 그대로 올린다."""
    global calls
    if PROVIDER == "claude_code" and os.environ.get("GEMINI_API_KEY"):
        print(f"  Claude Code 실패 → Gemini로 대신: {str(err)[:120]}")
        calls += 1
        try:
            return _json(_gemini(prompt, system, max_tokens, fast))
        except Exception as e2:  # noqa: BLE001
            raise RuntimeError(f"{err} / Gemini도 실패: {e2}") from e2
    raise RuntimeError(str(err)) from err
