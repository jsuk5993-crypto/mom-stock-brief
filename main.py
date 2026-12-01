"""
전체 실행: 자료 모으기 → AI 정리 → HTML 만들기

    python main.py            # 전부
    python main.py --no-ai    # AI 정리 없이 (비용 없이 화면만 확인)
    python main.py --sample   # 인터넷 없이 예시 자료로 화면만 만들어 보기
"""
import sys

import ai
import collect
import render

if "--sample" in sys.argv:
    import sample_data

    sample_data.write()
else:
    collect.main()
    if "--no-ai" not in sys.argv:
        ai.main()
render.main()
