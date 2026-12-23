# AI 챗봇 뼈대

여러 기능(문서 검색, 예약 등)을 가진 한국어 챗봇의 기본 구조다. 기능은 표에 한 줄씩 더해 붙인다.

```
사용자 말 ─> 개인정보 가림 ─> 메타 질문 차단 ─> 판정 ─┬─> 기능 실행 (Feature.handle) ─> 답 + 버튼/카드
                                                    ├─> 되묻기 ("○○로 볼까요?")
                                                    └─> 확인 / 거절 / 취소
판정 = ① 규칙 (버튼, 네/아니요, 취소, "2번")  ② 안 정해지면 LLM 이해 1회 (기능·행동·값·후속 여부·확신)
```

## 빠른 시작

```bash
pip install -r requirements.txt
copy .env.example .env          # GOOGLE_API_KEY 넣기
pytest                          # API 키 없이 돈다
python -m bot.chat              # 터미널 대화 (버튼은 번호로)
python -m bot.server --port 8000
```

## 구조

| 파일 | 하는 일 |
|---|---|
| `bot/config.py` | 모델·기억 턴 수·확신 기준·기본 기능·정해진 말(네/아니요/취소) |
| `bot/feature.py` | 기능 계약 `Feature`, 응답 `Reply`·`Button`, 기능이 받는 `Turn` |
| `bot/features/` | 기능들 (`rag.py` 문서 검색 연결, `booking.py` 예약 예시). `__init__.py`에 등록 |
| `bot/understand.py` | LLM 이해 1회. 프롬프트는 기능 표에서 자동 생성, 결과 검증, 대체 모델 |
| `bot/decide.py` | 턴 판정: 규칙 먼저, 그다음 이해. 실패·애매할 때 처리 |
| `bot/state.py` | 대화 상태 (턴 기준 기억, 확인 대기 1회용, 버튼 pid). 메모리 또는 SQLite |
| `bot/chat.py` | LangGraph 그래프와 `Chatbot.handle` (한 턴) |
| `bot/guards.py` | 개인정보 가림, 메타 질문 차단, 프롬프트 유출 확인 |
| `bot/server.py` | FastAPI `/chat` (세션은 HttpOnly 쿠키로만) |
| `tests/` | 가짜 LLM으로 도는 흐름 테스트 + 실LLM 녹화 재생 |
| `scripts/record_understand.py` | 실LLM 녹화 (`ALLOW_REAL_LLM=1`일 때만) |

## 기능 더하기

```python
# bot/features/parking.py
from bot.feature import Feature, Reply

def handle(turn):                       # turn.act, turn.slots, turn.query, turn.session
    lot = turn.slots.get("lot")
    if not lot:
        return Reply("어느 주차장이요?")
    return Reply(f"{lot} 남은 자리는 ...")

FEATURE = Feature(name="parking", desc="주차장 빈자리 안내", handle=handle,
                  acts={"status": "빈자리 조회"}, slots={"lot": "주차장 이름"},
                  examples=["시청 주차장 자리 있어?"])
```

`bot/features/__init__.py`의 목록에 `parking.FEATURE`를 더하고, `tests/corpus/understand.jsonl`에 예시 문장을 몇 줄 넣는다.

| 하고 싶은 것 | 쓰는 것 |
|---|---|
| 값을 다음 턴까지 기억 | 이해 단계가 뽑은 값은 자동으로 기억. 직접 넣으려면 `turn.remember(x=...)` |
| 목록에서 고르게 | `turn.choose(문장, [Button(라벨, go(기능, 행동, 값=...))])`. 버튼이나 "2번"으로 고른다 |
| 쓰기 작업(예약·신청) | `turn.confirm(문장, "도구이름", 인자=...)` + `Feature(tools={"도구이름": 함수})`. "네"일 때만 한 번 실행 |
| 버튼 | `Reply(text, buttons=[Button(라벨, 판정)])`. 화면은 pid만 받고, 누르면 서버에 저장한 판정을 쓴다 |

## 규칙

- **기억은 턴으로 잰다.** 진행 중 기능과 값은 `MEMORY_TURNS`(3)턴 동안 유지된다. 주제가 바뀌면 이전 기능의 기억을 지운다.
- **확인 대기는 바로 다음 턴에만 쓴다.** "네"·"아니요"가 아닌 말이 오면 버린다. 꺼내는 순간 지워지므로 두 번 실행되지 않는다.
- **버튼은 직전 응답 것만 유효하다.** 지난 버튼이나 만든 pid는 LLM을 부르지 않고 "만료"로 답한다. 버튼 글자를 그대로 쳐도 누른 것으로 본다.
- **LLM이 실패하면** 대체 모델을 한 번 부른다. 그래도 안 되면 진행 중 기능으로 이어 가고, 없으면 `DEFAULT_FEATURE`로 보낸다.
- **확신이 낮으면**(`CONFIDENCE_MIN` 미만, 진행 중 기능과 다를 때) 되묻는다.
- **안전장치:** 외부 LLM에는 개인정보를 가린 말만 보낸다. 시스템 프롬프트를 캐는 질문은 정해진 답으로 막는다. 세션은 서버가 만든 쿠키로만 정한다.

## 품질 확인

```bash
pytest                                                       # 흐름 테스트 (가짜 LLM)
$env:ALLOW_REAL_LLM=1; python -m scripts.record_understand   # 실LLM 녹화 (PowerShell)
pytest tests/test_replay.py                                  # 기능 일치율 >= 0.9, 3초 초과 <= 5%
```

프롬프트·기능 표·모델을 바꾸면 다시 녹화한다. 대화 모음이 바뀌면 재생 테스트는 "다시 녹화"로 건너뛴다.

## 문서 검색 붙이기

`rag-agent-builder`로 만든 프로젝트의 `rag/` 폴더(와 `data/`·`output/`·`vectordb/`)를 이 프로젝트 루트에 두고 그 requirements를 설치한다. 질문은 이해 단계가 앞 대화를 채워 다시 쓴 문장으로 보내고, RAG 대화 기억은 챗봇 세션 id를 쓴다. 연결 전에는 "아직 연결되지 않았어요"라고 답한다.

## 운영 전에 더할 것 (뼈대에 없음)

- 여러 프로세스로 띄울 때: 상태 저장과 세션 잠금을 Redis 등 공용 저장소로 (`bot/state.py`의 `Store`)
- 요청 제한(세션·IP별), 욕설·유해 답변 거르기, 관리자 화면
- 답을 글자 단위로 흘리는 스트리밍 (지금은 한 번에 답한다)
- 기능 간 우선순위가 복잡해지면: 상태 × 발화 조합으로 "누가 붙잡나"를 기준선과 비교하는 라우팅 매트릭스 테스트
