---
name: ai-chatbot-builder
description: 여러 기능(문서 검색·예약·조회 등)을 가진 한국어 AI 챗봇의 기본 뼈대(LLM 1회 질문 이해 → 규칙 판정 → 기능 실행, 턴 기준 대화 기억, 버튼·카드 응답, 쓰기 작업 확인, 안전장치, FastAPI, 실LLM 녹화 테스트)를 만들고 기능을 붙인다. "챗봇 만들어줘", "챗봇 뼈대", "챗봇에 기능 추가", "RAG를 챗봇에 붙여줘"에 사용한다. 문서 RAG 파이프라인 자체를 만들거나 평가하는 일은 rag-agent-builder를 쓴다.
---

# AI 챗봇 만들기

`template/`의 뼈대를 프로젝트로 복사하고 사용자의 기능을 붙인다. 구조는 실서비스 챗봇(질문 이해를 LLM 한 번으로 합치고 대화 상태를 턴으로 관리하는 방식)에서 가져왔고, 서비스 고유의 기능·데이터는 빠져 있다.

## 진행 순서

### 1. 요청 확인
없으면 짧게 묻고, 기본값이 있으면 기본값으로 진행하고 알린다.
- 챗봇 용도 한 줄 (`config.BOT_DESCRIPTION`에 들어간다)
- 기능 목록: 기능마다 하는 일, 필요한 값(날짜·장소 등), 쓰기 작업(예약·신청) 여부, 붙일 API
- 문서 검색이 필요한지 (필요하면 `rag-agent-builder`로 RAG를 먼저 만들거나 이미 있는 것을 쓴다)
- 모델: 기본 Google Gemini (`GOOGLE_API_KEY`). 대체 모델을 둘지

### 2. 프로젝트 만들기
1. `template/`을 프로젝트 위치로 복사한다. 이미 있는 파일은 덮어쓰지 않고 차이를 보고한다.
2. `bot/config.py`의 `BOT_DESCRIPTION`을 쓴다. 다른 값은 근거가 있을 때만 바꾼다.
3. `.env.example` → `.env`. 키는 사용자가 직접 넣게 하고, 키 값을 대화에 옮겨 적지 않는다.
4. `pip install -r requirements.txt` 후 `pytest`.

### 3. 기능 붙이기
기능마다 `bot/features/<이름>.py`에 `FEATURE = Feature(...)`를 만들고 `bot/features/__init__.py`에 등록한다 (형식은 `template/README.md`의 "기능 더하기").
- `desc`·`acts`·`slots`·`examples`는 LLM 프롬프트가 된다. 기능끼리 헷갈리지 않게 구체적으로 쓴다.
- 쓰기 작업은 반드시 `turn.confirm` + `tools`로 만든다. handle 안에서 바로 쓰지 않는다.
- 외부 API 오류는 `chat.run`이 잡아 정해진 문장으로 답한다. 기능 안에서는 사용자에게 보여 줄 안내만 만든다.
- 예시 기능 `booking.py`는 쓰지 않으면 지운다. 문서 검색을 안 쓰면 `rag.py`를 지우고 `DEFAULT_FEATURE`를 바꾼다.
- 기능을 더할 때마다 `tests/test_chat.py` 방식(가짜 LLM)으로 그 기능의 대화 흐름 테스트를 하나 더하고, `tests/corpus/understand.jsonl`에 예시 문장(진행 중 기능이 있는 후속 말 포함)을 넣는다.

### 4. 확인
| 단계 | 명령 | 확인할 것 |
|---|---|---|
| 흐름 | `pytest` | 전부 통과 (API 키 없이) |
| 대화 | `python -m bot.chat` | 기능별로 값 묻기 → 목록 → 확인 → 실행, "취소", 딴말 뒤 확인 대기가 사라지는지 |
| 녹화 | `ALLOW_REAL_LLM=1 python -m scripts.record_understand` (비용 발생, 사용자 확인 후) | 기능 일치율, 3초 초과 건수, 틀린 문장 |
| 재생 | `pytest tests/test_replay.py` | 일치율 0.9 이상, 3초 초과 5% 이하 |
| 서버 | `python -m bot.server` 후 `/chat` | 쿠키 `sid`, `quick_replies`의 pid로 다음 요청 |

틀린 문장이 있으면 그 기능의 `desc`·`examples`를 고치고 다시 녹화한다. 느리면 더 작은 모델이나 `UNDERSTAND_TIMEOUT`, 대체 모델을 본다.

## 코드 원칙
- 설정은 `bot/config.py`에만. 기능 고유 값은 그 기능 파일에만 둔다.
- 분기 조건은 `bot/chat.py`의 `route_*`와 `bot/decide.py`에서만 정한다. 기능 handle은 응답만 만든다.
- 규칙으로 정할 수 있는 것(버튼·네/아니요·번호·취소)은 LLM을 부르지 않는다.
- LLM 결과는 `understand.validate`를 거친다. 기능 표에 없는 값은 쓰지 않는다.
- 안전장치(`guards`, 쿠키 세션, 확인 대기 1회용, 버튼 pid 검증)는 끄지 않는다.
- 주석·docstring은 한국어로 쓰고, 파일 맨 위에 흐름과 실행 방법을 적는다.

## 마무리 보고
- 만든 위치, 붙인 기능과 뺀 예시
- `pytest` 결과, 녹화 결과(일치율·3초 초과), 확인하지 못한 것 (예: 녹화 안 함, 실제 API 미연결)
- 운영 전에 더할 것 중 이 서비스에 필요한 것 (README "운영 전에 더할 것")
