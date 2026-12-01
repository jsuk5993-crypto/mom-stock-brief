# 어머니 주식 수첩 — 프로젝트 안내 (Claude Code / Codex 공용)

## 무엇인가
자동 정보 수집 프로그램. 정해진 시간마다 국내·해외 관심 종목의 시세·차트·지표·공시·뉴스를 모으고,
AI(Claude API)가 뉴스를 쉬운 말로 정리한 뒤, **한 장짜리 HTML**(`site/index.html`)을 만든다.
GitHub Actions가 하루 3번(한국 6·12·18시) 자동으로 돌리고 GitHub Pages 주소로 올린다. **비용 0원이 요구사항.** 어머니는 링크 하나로 휴대폰·PC에서 본다.
**사고파는 결정은 어머니가 직접** 한다. 프로그램은 정보와 생각할 거리만 준다.

## 여러 컴퓨터에서 작업 (회사 PC ↔ 집 PC ↔ 웹 Claude Code)
원본은 GitHub 저장소 하나. 어느 컴퓨터에서든 다음을 지킨다.
1. **작업 시작 전**: `git pull` 로 최신본 받기. 받기 전에 아무것도 고치지 않는다.
2. **작업 끝나면**: 확인 후 commit하고 `git push` (push 전에 사용자에게 한 번 묻기).
3. 컴퓨터마다 따로인 것 (저장소에 올리지 않음): `.venv/`, `data.json`, `site/`, API 키.
   새 컴퓨터에서는 `python -m venv .venv` + `pip install -r requirements.txt` 부터.
4. API 키는 각 컴퓨터의 환경변수로만. 파일에 적거나 커밋하지 않는다. (자동 실행용 키는 GitHub Secrets에 있음)
5. 충돌이 나면 임의로 덮어쓰지 말고 사용자에게 어느 쪽을 남길지 묻는다.

## 흐름
```
collect.py  → data.json   (사실만: 시세, 교차확인, 기술지표, 투자지표, 수급, 공시, 뉴스)
llm.py      AI 호출 창구. 1순위 Claude Max 구독(`claude -p`, CLAUDE_CODE_OAUTH_TOKEN 또는 PC 로그인),
            실패 시 Gemini 무료(GEMINI_API_KEY). Claude API 키(유료)는 LLM_PROVIDER=anthropic 일 때만.
ai.py       → data.json   (종목별 AI 정리: 한줄 요약, 좋은/걱정 소식, 오른다면/내린다면, 지켜볼 일, 스스로 물어볼 질문)
world_ai.py → data.json   (세상 뉴스 전부: 영어 제목 번역 → 모든 기사 14개 주제 분류 → 주제별 요약 → 오늘의 큰 그림)
render.py   → site/index.html  (style.css, chart.js 인라인)
main.py     전체 실행 (--no-ai, --sample 옵션)
```
- `sources.py`: 데이터 출처별 함수. 모두 `Result(data, source, source_url, as_of, note, error)` 반환.
- `watchlist.json`: 자녀가 미리 넣는 기본 관심 종목 (지금은 비어 있음). 매수가·수량은 적지 않는다.
- `stars.py`: **☆ 관심 종목 우체통.** 어머니가 페이지에서 ☆를 누르면 구글 설문지로 '넣기/빼기·종목코드·이름'만 보내고,
  자동 실행이 응답 시트(CSV)를 시간순으로 다시 적용해 목록(최대 10개)을 만든다. 관심 종목만 그래프·소식·공시·AI 정리를 모은다.
  Secret: `STAR_FORM_PREFILL`(설문 '미리 채워진 링크', 동작=add·종목코드=005930·이름=삼성전자), `STAR_SHEET_CSV`(응답 시트 CSV, 페이지에 넣지 않음).
  둘 다 없으면 ☆는 그 기기 화면에서만 모이고, 자세한 자료는 watchlist.json 종목만 나온다.
- `sample_data.py`: 인터넷 없이 화면 디자인 확인용 예시 자료. 화면에 "예시 자료" 표시가 뜬다.
- `.github/workflows/update.yml`: 매일 한국 05:40, 11:40, 17:40 시작 (시작 지연 대비 20분 일찍).
- 보유 정보는 공개 저장소에 남지 않도록 Secret `HOLDINGS_JSON`으로 받는다 (`collect.main`).

## 참고한 구조 (사용자가 보여준 영상: 수집 → 처리 → 알림, 2026-03)
- 수집: 뉴스·공시·시장 데이터 (collect.py)
- 처리: 기사 본문 추출(`sources.article_body`, 종목당 최신 직접 링크 10개) + **감성 점수 -1~+1** + 요약
  - 종목 기사: `ai.py` STOCK_FORMAT의 `scores` → 기사별 `score`, 종목별 `mood`(좋은/보통/걱정 개수)
  - 세상 기사: `world_ai.py`의 `important` → ±0.7 이상만 "꼭 봐야 할 소식" (영상의 0.7 필터)
- 알림: 텔레그램·노션은 쓰지 않는다 (사용자 결정). 어머니는 웹페이지 링크로 본다.

## 화면 구조 (스크롤 최소화 — 사용자 요구)
- 아래 고정 버튼 4개로 화면 전환: 내 주식(보유 종목만, 전체 평가금액·손익) / 관심 종목(☆ 누른 종목, 최대 10개) / 세상 소식 / 시장
- ☆ 목록은 localStorage `mom-stars-v1`. 처음 열 때 비어 있으면 서버가 알고 있는 관심 종목으로 채운다 (휴대폰·PC 맞추기).
  관심 종목에 넣었지만 아직 자료를 안 모은 종목은 간단 카드(가격·등락 + '다음 정리부터')로 보인다.
- 종목은 버튼으로 고르고, 종목 안은 버튼으로 전환: 요약 / 그래프 / 소식 / 정보 / 생각 노트 (`render.tabs`)
- 세상 소식도 버튼: 꼭 볼 소식 / 주제별 / 전체 찾기
- 종목 상세는 `#store`에 한 번만 그리고 JS가 고른 화면의 `.slot`으로 옮긴다 (`app.js`)
- **보유 종목은 어머니가 페이지에서 직접 등록** (`app.js`): localStorage `mom-holdings-v1`에만 저장, 서버 전송 없음.
  국내 전 종목 가격표(`data.universe`, `collect.kr_universe`)를 페이지에 넣어 아무 국내 종목이나 등록·계산 가능.
  관심 종목이 아니면 간단 카드에 ☆ 버튼이 보인다. HOLDINGS_JSON은 초기값용(선택).
  **설문으로 보내는 것은 ☆ 넣기/빼기·종목코드·이름뿐. 보유 정보(매수가·수량·목표가·손절가)는 절대 보내지 말 것.**
  수익률·합계·차트의 매수가 선은 모두 브라우저에서 계산한다 — 서버 쪽에서 보유 정보를 쓰지 말 것.
- 새 정보를 넣을 때 긴 스크롤로 붙이지 말고 기존 버튼 칸에 넣거나 버튼을 하나 더 만든다

## "모든 정보" 원칙
사용자 요구: 몇 개만 고르지 말고 세상 정보를 최대한 전부. 따라서
- `sources.FEEDS`(언론사·기관 RSS), `sources.TOPIC_QUERIES`(구글 뉴스 검색어), 구글 뉴스 주제 헤드라인을 모두 모으고
  최근 36시간 기사는 **같은 제목만 합치고 하나도 버리지 않는다**. 화면에서 주제별 요약 → 펼치면 전체 기사 → 검색창.
- 출처를 늘릴 때는 FEEDS/TOPIC_QUERIES에 한 줄 추가. 막힌 피드는 화면 하단 "뉴스를 모은 곳"에 실패로 보인다.
- 시장 지표는 `sources.MARKET_LIST` (지수, 환율, 금리, 유가, 금, 구리, 비트코인 등 16개).

## 반드시 지킬 원칙
1. **출처**: 화면의 모든 숫자·소식에 출처, 기준 시각, 원문 링크를 붙인다 (`src_line`, `refs_html`).
2. **실패는 실패로**: 못 가져온 값은 0이나 추정치로 채우지 않고 오류 문구를 그대로 보여준다.
3. **가격 교차확인**: 서로 독립된 두 출처 (국내 네이버 vs 한국거래소 공식(안 되면 야후),
   해외 야후 vs Stooq(안 되면 나스닥 공식)). 야후의 국내 종가는 0.3~1% 어긋나는 날이 있어 2순위로만 쓴다.
4. **AI 안전장치** (`ai.py`):
   - AI에게는 수집한 기사·숫자만 준다. 모든 뉴스 문장은 기사 번호(refs) 필수, 없는 번호면 문장 삭제.
   - 매수·매도 지시/권유 문구는 `BANNED` 정규식으로 걸러낸다. 이 규칙을 약하게 만들지 말 것.
   - 가격 숫자는 AI가 아니라 `data.json`의 실제 값으로 화면에 표시한다.
5. **보기 쉽게**: 본문 18~19px, 가격 44px 안팎, 버튼·링크 높이 44px 이상, 빨강=상승 ▲ / 파랑=하락 ▼ (색과 기호를 함께).
   어려운 용어엔 괄호 풀이. 휴대폰 390px 폭에서 가로 스크롤이 생기면 안 된다.

## 개발
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py --sample      # 인터넷 없이 화면만 (site/index.html 열어보기)
python check_data.py         # 모든 데이터 출처 점검, FAIL 0건 목표
python main.py --no-ai       # 실데이터, AI 없이
python main.py               # 전체 (claude 로그인 또는 CLAUDE_CODE_OAUTH_TOKEN)
```
키(환경변수): `CLAUDE_CODE_OAUTH_TOKEN`(AI 정리, `claude setup-token`으로 발급, Max 구독 한도), `DART_API_KEY`(공시),
`GEMINI_API_KEY`(예비 AI, 선택), `NAVER_CLIENT_ID`/`NAVER_CLIENT_SECRET`(선택).
Claude Code 모델: `CLAUDE_CODE_MODEL`(기본 sonnet), `CLAUDE_CODE_MODEL_FAST`(기본 haiku).
모델: `GEMINI_MODEL`(기본 gemini-3.6-flash), `GEMINI_MODEL_FAST`(기본 gemini-3.5-flash-lite). 둘 다 2026-12 기준 구글 가격표에서 무료 등급으로 확인.
구글은 모델 이름을 자주 바꾼다 — 404가 나면 https://aistudio.google.com/docs/pricing 에서 'Free of charge' 모델로 교체.
무료 한도 때문에 호출 수를 최소로 유지할 것 (현재 실행당 약 10회: 번역 몇 번 + 분류 몇 번 + 전체 요약 1번 + 종목당 1번).
GitHub Models는 2026-07-30 종료되어 쓸 수 없다.

## 알려진 위험 (처음 실행 때 꼭 확인)
- 이 코드는 패키지 설치가 막힌 환경에서 작성되어 **실데이터로는 아직 한 번도 실행되지 않았다.**
  화면은 `--sample`로만 확인됨. `check_data.py` → `main.py --no-ai` → `main.py` 순서로 확인하며 고칠 것.
- `pykrx`는 한국거래소 사이트 변경으로 막힐 수 있다. 막히면 해당 칸만 오류 표시되는지 확인.
- `pykrx` 1.2.10은 거래소 통계(투자지표·시가총액·외국인/기관)에 KRX 회원 로그인(`KRX_ID`/`KRX_PW` 환경변수)을 요구할 수 있다.
  로그인 없이 되는지 첫 실행에서 확인하고, 안 되면 data.krx.co.kr 무료 회원 가입 후 두 값을 Secret으로 넣는다.
- 국내 전 종목 목록(`sources.kr_listing`): 이름·시장은 FinanceDataReader의 GitHub 보관본(raw.githubusercontent.com),
  가격은 네이버 증권 전 종목 시세(m.stock.naver.com) → 한국거래소 '전 종목 시세' 표(pykrx) → 보관본 순서.
  **2026-11-30 삼성전자 종가 확인 (사용자가 영웅문에서): 191,100** = 네이버 = 거래소 일별 시세(종목별).
  틀린 값: 보관본 187,400(장중 저장), 거래소 '전 종목 시세' 표 191,700, 야후 191,700. 그래서 거래소 표는 2순위.
  코스피·코스닥 지수도 같은 이유로 거래소 공식(pykrx) → 보관본 → 야후 순서.
- 2026-12-01 Actions 첫 성공 실행: 해외 서버에서 네이버·KRX(로그인)·DART·야후·구글 뉴스 모두 접속됨, `claude -p` 구독 토큰 401 없음.
  실행 기록 끝의 '출처별 점검표'(`collect.report`)로 출처별 성공/실패를 확인한다.
- `opendartreader` 0.3 이상은 `from opendartreader import OpenDartReader` (모듈 이름 소문자). 작업 폴더에 `docs_cache/`를 만든다.
- `llm._claude_code`는 빈 임시 폴더에서 `claude -p`를 돌린다 (저장소 CLAUDE.md를 매번 읽지 않게). 2026-12 예시 자료로 8번 호출·약 2분 확인.
- `FinanceDataReader`의 `NAVER:코드` 접두어 지원 여부를 설치 버전에서 확인.
- `yfinance` `.news` 형식은 버전마다 다르다 (신형 `content` 대응해 둠).
- FEEDS의 RSS 주소들은 실제 접속 확인 전이다. `check_data.py`로 피드별 개수를 확인하고 0개/오류인 주소를 고칠 것.
- `claude setup-token` 토큰으로 `claude -p`가 401을 내는 버그 보고가 있었다. 첫 실행 로그에서 확인하고, 안 되면 Claude Code 버전을 올리거나 Gemini 예비로 돈다.
- 구독으로 자동 실행할 때 사용자의 평소 Claude 사용과 한도를 나눠 쓴다. 호출 수를 늘리는 변경은 신중히.
- Gemini 무료 등급 한도는 계정·모델마다 다르고 바뀐다. 429가 계속 나면 LLM_PAUSE를 늘리거나 종목 수를 줄인다.
- 구글 뉴스 링크는 news.google.com 경유 주소다. 언론사 이름은 함께 표시된다.
- GitHub Actions의 해외 서버에서 네이버·KRX 접속이 막히는지 첫 실행 로그로 확인할 것.
- 무료 GitHub Pages 주소는 링크를 아는 사람은 누구나 볼 수 있다 (`noindex`로 검색 노출만 막음).

## 검증
변경 후에는 `/verify-stock-data` 스킬(`.claude/skills/verify-stock-data`) 절차를 따른다.
