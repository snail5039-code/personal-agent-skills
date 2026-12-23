"""챗봇 설정 - 모델·기억 기간·확신 기준·저장소를 모두 여기서만 바꾼다. 모델 이름과 키는 .env로 덮어쓴다."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=True)

# ---------------- 모델 ----------------
# provider: google_genai(기본) / openai / anthropic ... (LangChain init_chat_model 이름)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "google_genai")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")      # 질문 이해 (빠르고 싼 모델)
# (선택) 이해 모델이 실패·시간 초과일 때 한 번 더 부를 모델. 비우면 없음
FALLBACK_PROVIDER = os.getenv("FALLBACK_PROVIDER", "")
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "")
UNDERSTAND_TIMEOUT = float(os.getenv("UNDERSTAND_TIMEOUT", "3"))  # 초. 넘으면 대체 모델 -> 그래도 실패면 규칙으로 처리

# ---------------- 대화 ----------------
BOT_DESCRIPTION = "서비스 안내 챗봇"  # 이해 프롬프트에 들어간다. 예: "OO시 민원 안내 챗봇"
MEMORY_TURNS = 3        # 기능별 기억(슬롯·목록)과 진행 중 기능이 유지되는 턴 수 (시간이 아니라 턴으로 잰다)
CONFIDENCE_MIN = 0.75   # 이해 확신이 이보다 낮으면 "○○로 볼까요?" 하고 되묻는다
DEFAULT_FEATURE = "rag"  # 이해에 실패하고 이어갈 기능도 없을 때 보낼 기능
HISTORY_LINES = 6       # 이해 프롬프트에 넣는 최근 대화 줄 수
MAX_TEXT = 1000         # 한 번에 받는 글자 수

# 정해진 말: LLM을 부르지 않고 규칙으로 처리한다 (공백·문장부호를 뺀 뒤 비교)
YES_WORDS = {"네", "예", "응", "어", "좋아", "좋아요", "확인", "ㅇㅇ", "그래", "맞아", "맞아요"}
NO_WORDS = {"아니", "아니요", "아니오", "아뇨", "싫어", "ㄴㄴ"}
CANCEL_WORDS = {"취소", "그만", "됐어", "처음으로", "중단"}

# ---------------- 저장소 ----------------
# 대화 상태(턴·기억·확인 대기·버튼) 저장 위치. 비우면 프로세스 메모리 (재시작하면 사라진다)
STATE_DB = os.getenv("STATE_DB", "")
