# Personal Agent Skills

Codex와 Claude Code에서 쓰는 개인 스킬 모음입니다.

<br>

## 스킬 목록

| 스킬 | 호출 | 하는 일 | 결과물 |
|:---|:---|:---|:---|
| **TIL 정리** | `$til` | 학습 자료를 TIL 형식으로 정리 | 노션 페이지, TIL 마크다운, 티스토리 HTML |
| **솔리드 이엔지 학습 기록** | `$solid-eng-til` | 업무 학습 내용을 예시 코드와 함께 네 항목으로 정리 | 지정된 노션 아래 `YYYY.MM.DD (짧은 학습 주제)` 형식의 하위 페이지 |
| **자기소개서** | `$cover-letter-writing` | 채용공고와 경험을 연결해 작성 · 첨삭 | 초안 · 첨삭본, 확인 필요 항목, 예상 면접 질문 |
| **RAG 에이전트** | `$rag-agent-builder` | 문서 폴더로 RAG 에이전트 구축 · 평가 | 파이프라인 프로젝트, 평가 리포트 |
| **AI 챗봇** | `$ai-chatbot-builder` | 여러 기능을 붙이는 한국어 챗봇 뼈대 (질문 이해 · 대화 기억 · 버튼 · 확인 흐름) | 챗봇 프로젝트, 흐름 테스트 · 실LLM 녹화 결과 |
| **한국 채용공고 탐색** | `$korean-job-discovery` | 국내 채용 사이트·기업 채용 페이지에서 공고를 찾고 공식 원문으로 확인 | 공고 목록, 확인한 출처, 남은 확인 사항 |
| **장애 조치 보고서** | `$incident-fix-report` | 장애를 재현·추적해 고치고 그 과정을 보고서로 기록 | 코드 수정 · 회귀 테스트, HTML 보고서, 남은 일 목록 |
| **업무 안내 메일** | `$work-update-email` | 조치·개선 내용을 발주처 담당자용 메일로 정리 | 붙여넣기용 메일 초안, 보내기 전 확인 메모 |
| **유지보수 월간보고** | `$monthly-maintenance-report` | 지난달 양식을 틀로 월간보고(hwpx)·주간보고·관리대장(xlsx) 작성 | 수정된 hwpx·xlsx, 바꾼 곳 목록, 백업 위치 |
| **Asana 업무 기록** | `$asana-work-log` | 그날 한 일을 Asana 기술 지원 작업 아래 `[YY.MM.DD]한 일` 하위 작업으로 기록 | 등록한 제목과 링크 (등록 전 미리보기 확인) |

<br>

## 설치

```powershell
git clone https://github.com/snail5039-code/personal-agent-skills.git
cd personal-agent-skills
.\install.ps1
```

| 하고 싶은 것 | 방법 |
|:---|:---|
| 전체 설치 (Codex) | `.\install.ps1` |
| 하나만 설치 (Codex) | `.\install.ps1 -Skill til` |
| Claude Code에서 사용 | 스킬 폴더를 `~/.claude/skills/`에 복사 |

> 설치 위치는 `~/.codex/skills`이며, 같은 이름의 스킬이 있으면 덮어쓰지 않습니다.

<br>

## 사용 방법

`$스킬이름` 뒤에 요청을 이어서 씁니다.

| 스킬 | 이렇게 요청 |
|:---|:---|
| TIL 정리 | `$til 오늘 수업 자료 TIL로 정리해줘` |
| 솔리드 이엔지 학습 기록 | `$solid-eng-til 오늘 공부한 쿠버네티스 Service를 기록해줘` |
| 자기소개서 작성 | `$cover-letter-writing 이 채용공고와 제 경험으로 700자 지원동기 써줘` |
| 자기소개서 첨삭 | `$cover-letter-writing 아래 자소서 첨삭하고 예상 면접 질문 5개 알려줘` |
| RAG 에이전트 | `$rag-agent-builder C:\docs 폴더로 RAG 에이전트 만들어줘` |
| RAG 평가 | `$rag-agent-builder data/golden.csv로 평가하고 개선점 알려줘` |
| RAG 비교 | `$rag-agent-builder docling 추출이랑 heading 청킹으로 바꿔서 기본값과 비교해줘` |
| RAG 서비스 | `$rag-agent-builder 이 에이전트 API 서버로 띄워줘` |
| AI 챗봇 | `$ai-chatbot-builder 문서 안내랑 회의실 예약 기능 있는 챗봇 뼈대 만들어줘` |
| 챗봇 기능 추가 | `$ai-chatbot-builder 이 챗봇에 주차장 빈자리 조회 기능 붙여줘` |
| 채용공고 탐색 | `$korean-job-discovery 서울 신입 백엔드·AI 에이전트 공고 찾아줘` |
| 장애 조치 | `$incident-fix-report 예약 현황이 계속 실패하는데 원인 찾아서 고쳐줘` |
| 조치 보고서 | `$incident-fix-report 오늘 고친 거 인수인계용 보고서로 정리해줘` |
| 업무 안내 메일 | `$work-update-email 오늘 담당부서 검색 개선한 거 주무관님께 메일로 정리해줘` |
| Asana 업무 기록 | `$asana-work-log 오늘 한 일 세종 기술 지원에 올려줘` |

솔리드 이엔지 학습 기록은 지정된 노션 페이지 아래에 `2026.11.20 (쿠버네티스 Service)` 같은 제목으로 만들어요. 본문에는 오늘 배운 내용과 예시 코드, 어려울 수 있는 점, 헷갈린 부분(`없음` 포함), 업무에서 할 수 있는 일을 순서대로 적어요.

<br>

## Asana 업무 기록 상세

그날 한 일을 정해 둔 작업(예: `기술 지원`) 아래 **하위 작업 한 줄**로 남겨요. 본문은 쓰지 않아요.

```
기술 지원
 ├─ [26.12.07]오늘의 알리미 개발·배포, 담당 부서 검색 유사도 조정
 └─ [26.12.08]AI챗봇 질문 분류 오류 개선, 알리미 필터 추가   ← 새 기록은 맨 아래에
```

| 항목 | 내용 |
|:---|:---|
| 제목 | `[YY.MM.DD]한 일, 한 일 (보충)` · 최근 기록을 읽어 말투를 맞춰요 |
| 마감일 · 담당자 | 그 날짜 · 나 (토큰 주인) |
| 등록 | 미리보기를 보여 주고 **확인한 뒤에만** 올려요 |
| 같은 날짜 기록이 있으면 | 멈추고 물어봐요 → 기존 제목에 이어 붙이기 또는 따로 만들기 |

### 처음 한 번 설정

| 순서 | 할 일 |
|:---:|:---|
| 1 | [app.asana.com/0/my-apps](https://app.asana.com/0/my-apps)에서 **새 액세스 토큰 만들기** → 바로 복사 (다시 볼 수 없어요) |
| 2 | `%USERPROFILE%\.asana-work-log\.env` 파일에 `ASANA_TOKEN=복사한토큰` 한 줄 |
| 3 | 같은 폴더에 `targets.json` (스킬의 `targets.example.json`을 복사해 프로젝트 · 섹션 · 작업 이름과 별칭 입력) |
| 4 | 스킬 폴더에서 `python scripts/asana_log.py check` → 토큰과 기록할 곳을 찾는지 확인 (읽기만 해요) |

설정 폴더(`~/.asana-work-log/`)는 Claude · Codex에 같이 설치해도 한 번만 두면 돼요. 토큰과 회사 · 고객 이름이 들어가니 git에 올리지 않아요.

### 직접 실행할 때

```powershell
python scripts/asana_log.py list 세종                        # 최근 기록
python scripts/asana_log.py add 세종 "한 일, 한 일"           # 미리보기
python scripts/asana_log.py add 세종 "한 일, 한 일" --yes     # 등록 (--date 2026-12-05로 다른 날짜)
python scripts/asana_log.py append 세종 "더한 일" --yes       # 같은 날 기록 뒤에 이어 붙이기
python scripts/asana_log.py delete <gid> --yes               # 잘못 만든 기록 지우기 (휴지통에서 복구 가능)
```

필요한 것은 Python만이에요 (표준 라이브러리만 써서 설치할 패키지가 없어요).

<br>

## RAG 에이전트 상세

### 진행 순서

| 단계 | 하는 일 |
|:---:|:---|
| 1 | **문서 분석** · 형식, 스캔, 표, 이미지, 2단 논문 확인 |
| 2 | **프로젝트 생성** · 파이프라인 코드 복사, 필요한 단계만 선택, `pytest`로 설치 확인 |
| 3 | **실행** · 추출 → 청킹 → 임베딩 → 에이전트 (LangGraph 그래프: 재검색 · 보류 · 대화 기억) |
| 4 | **평가** · 골든셋으로 검색 · 답변 정확도 · 보류 · 검색 시간 채점 |
| 5 | **(선택) 서비스** · FastAPI `/ask` · `/ask/stream`(SSE), 대화 기억 SQLite |

### 고를 수 있는 것

기본값은 실험(PDF 59개 · 309문제)으로 정한 값이고, 나머지는 같은 골든셋으로 나란히 비교해 고릅니다.

| 무엇 | 선택지 (기본 **굵게**) |
|:---|:---|
| PDF 추출 | **plumber**, pymupdf, docling, Upstage Document Parse(API) |
| 청킹 | **길이(recursive)**, 문장, 문단, 제목·조문(heading), 의미(semantic) |
| 답변 모델 | **Gemini**, Claude, GPT, Ollama(로컬) 등 → `references/models.md` |
| 임베딩 | **gemini-embedding-2**, text-embedding-3, bge-m3 · KURE-v1(로컬), 차원 축소 |
| 검색 | **Hybrid(벡터 + BM25)**, + 리랭커(한국어 bge-reranker-v2-m3-ko 등), + 문서 조건(연도 · 종류) |
| 에이전트 | **재검색 최대 3회 · 근거 없으면 보류**, + 질문 재작성 노드, 분기는 `route_*`에 노드 추가 |
| 먼 결과 버리기 | **끔**, 벡터 거리 상한 · 1위 대비 여유, 리랭커 점수 하한 |

문서를 바꾸거나 지우고 다시 돌리면 바뀐 문서만 다시 추출하고, 지운 문서는 검색에서 빠집니다.

### 보안 검사 (항상 켜짐)

문서에 심은 지시와 링크 바꿔치기를 프롬프트가 아니라 코드로 막습니다.

| 단계 | 하는 일 |
|:---|:---|
| 청킹 | 지시문 · 숨김 문자가 든 청크는 넣지 않고 `held.jsonl`에 보류 (확인한 파일은 `data/ingest_allow.txt`로 허용) |
| 검색 | 답변 재료로 넘기기 전에 한 번 더 걸러냄 |
| 답변 | 검색한 문서에 없던 URL은 답에서 삭제 (실행 기록 `removed_urls`) |

### 지원 형식

| 구분 | 형식 |
|:---|:---|
| 문서 | PDF, DOCX, PPTX, HWP · DOC (LibreOffice로 변환) |
| 표 | XLSX, CSV |
| 텍스트 | HTML, MD, TXT |
| 이미지 | PNG, JPG 등 (OCR) |

### 준비물

| 항목 | 내용 |
|:---|:---|
| Python | 3.13 |
| API 키 | `GOOGLE_API_KEY` (`.env`에서 OpenAI · Claude · 로컬 모델로 변경 가능) |
| 선택 | LibreOffice (HWP · DOC), `UPSTAGE_API_KEY` (Upstage 추출), FastAPI · uvicorn (서비스) |

<br>

## AI 챗봇 상세

문서 검색 · 예약 · 조회 같은 여러 기능을 붙이는 챗봇 뼈대입니다. 문서 검색은 `rag-agent-builder`로 만든 RAG를 기능 하나로 붙입니다.

### 한 턴의 흐름

```
말 → 개인정보 가림 → 메타 질문 차단 → 판정 ─┬→ 기능 실행 → 답 + 버튼/카드
                                           ├→ 되묻기 ("○○로 볼까요?")
                                           └→ 확인 / 거절 / 취소
판정 = ① 규칙 (버튼, 네/아니요, 취소, "2번")  ② 안 정해지면 LLM 이해 1번
```

### 들어 있는 것

| 항목 | 내용 |
|:---|:---|
| 기능 추가 | `bot/features/`에 `Feature`(설명 · 행동 · 값 · 예시 · 처리 함수) 하나 → LLM 프롬프트 자동 생성 |
| 질문 이해 | LLM 1번으로 기능 · 행동 · 값 · 후속 여부 · 확신. 확신이 낮으면 되묻기, 실패하면 대체 모델 → 진행 중 기능 → 기본 기능 |
| 대화 기억 | 턴 기준 (기본 3턴), 주제가 바뀌면 이전 기능 기억 삭제. 메모리 또는 SQLite |
| 쓰기 작업 | 예약 · 신청은 "네"를 받아야만 실행, 한 번만 실행. 딴말이 오면 확인 대기 삭제 |
| 버튼 · 카드 | 버튼은 직전 응답 것만 유효 (화면은 pid만, 판정은 서버 저장). 목록은 버튼이나 "2번"으로 선택 |
| 안전장치 | 외부 LLM에 개인정보 가린 말만 전송, 시스템 프롬프트 캐는 질문 차단, 세션은 HttpOnly 쿠키로만 |
| 서버 | FastAPI `/chat` |
| 테스트 | 가짜 LLM 흐름 테스트 + 실LLM 녹화 재생 (기능 일치율 ≥ 0.9, 3초 초과 ≤ 5%) |
| 예시 기능 | 문서 검색(RAG 연결), 회의실 예약(값 묻기 → 목록 → 확인 → 실행) |

### 준비물

| 항목 | 내용 |
|:---|:---|
| Python | 3.12 이상 |
| API 키 | `GOOGLE_API_KEY` (`.env`에서 OpenAI · Claude로 변경, 대체 모델 선택) |
| 선택 | RAG 프로젝트의 `rag/` 폴더 (문서 검색 기능) |

운영 전에 더할 것(여러 프로세스용 공용 저장소, 요청 제한, 욕설 · 유해 답변 거르기, 글자 단위 스트리밍)은 템플릿 README에 정리돼 있습니다.

<br>

## 출처

`korean-job-discovery`는 [Kimhyuntae9665/codex-skill-korean-job-discovery](https://github.com/Kimhyuntae9665/codex-skill-korean-job-discovery)(MIT)를 그대로 가져왔습니다. 원본 라이선스는 `korean-job-discovery/LICENSE`에 있습니다.
