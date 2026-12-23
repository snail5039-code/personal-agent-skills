# RAG 에이전트

`data/`의 문서로 질문에 답하는 RAG 에이전트. 근거(파일·쪽)를 함께 답하고, 근거가 부족하면 검색어를 바꿔 다시 찾으며(최대 3회), 끝까지 없으면 답변을 보류한다.

## 준비

```bash
pip install -r requirements.txt
cp .env.example .env      # GOOGLE_API_KEY 넣기 (다른 모델·선택 기능은 .env.example 참고)
pytest                    # 설치 확인 (API 키·네트워크 없이 돈다)
```

문서는 `data/<분야>/`에, 골든셋 CSV는 `data/` 바로 아래에 둔다.

## 실행 순서

모든 명령은 이 폴더에서 실행한다. 단계마다 결과가 파일로 남고, 끊겨도 다시 실행하면 이어서 한다.
문서를 바꾸거나 지운 뒤 다시 실행하면 그 문서만 다시 추출하고, 지운 문서는 결과·검색에서 빠진다.

```bash
python -m rag.extract                 # 1. 추출 -> output/extracted/INDEX.md 에서 미리보기 확인
python -m rag.ocr                     # 2. (선택) 스캔·이미지 OCR
python -m rag.figures                 # 3. (선택) 차트·도식 -> 마크다운 (Vision 모델)
python -m rag.chunk                   # 4. 청킹 -> output/chunks/base_500_60/STATS.md
python -m rag.embed                   # 5. 임베딩 -> vectordb/
python -m rag.embed --query "질문"     #    검색 확인
python -m rag.agent "질문" --show-searches                       # 6. 에이전트에 질문
python -m rag.agent --chat                                       #    대화 모드 (후속 질문)
python -m rag.evaluate retrieval --golden data/<골든셋>.csv       # 7. 검색 평가
python -m rag.evaluate agent --golden data/<골든셋>.csv --limit 5 #    에이전트 평가 (먼저 5문제)
python -m rag.evaluate agent --golden data/<골든셋>.csv --mode rag #    기본 RAG와 비교
python -m rag.make_golden             # (골든셋이 없을 때) 초안 -> 반드시 검수
python -m rag.serve --port 8000       # 8. (선택) 서비스 API
```

## 고를 수 있는 것

기본값은 실험으로 정한 값이다. 바꾸면 결과 폴더·컬렉션 이름이 따로 생겨 기본값과 나란히 평가할 수 있다.

| 무엇 | 선택지 (기본 **굵게**) | 바꾸는 곳 |
|---|---|---|
| PDF 추출 | **plumber**, pymupdf, docling, upstage(API) | `.env`의 `PDF_EXTRACTOR` |
| 본문 청킹 | **recursive**(길이), sentence(문장), paragraph(문단), heading(제목·조문), semantic(의미) | `rag.chunk --method` 또는 `config.CHUNK_METHOD` |
| 모델 (답변·임베딩) | **Gemini**, OpenAI, Claude, Ollama·Hugging Face(로컬) 등 | `.env`의 `LLM_*`·`EMBEDDING_*`, 임베딩 차원 `EMBEDDING_DIM` |
| 리랭커 | **끔**, 크로스인코더 (예: `dragonkue/bge-reranker-v2-m3-ko`) | `.env`의 `RERANKER_MODEL` |
| 문서 조건 검색 | **없음**, `data/doc_meta.csv`의 열 (연도·종류 등) | 아래 "문서 메타데이터" |
| 질문 재작성 | **끔**, 켬 (후속 질문을 혼자 읽히는 질문으로) | `config.QUERY_REWRITE` |
| 대화 기억 (serve) | **메모리**, SQLite 파일 | `.env`의 `CHAT_DB` |
| 먼 결과 버리기 | **끔**, 벡터 거리 상한·1위 대비 여유, 리랭커 점수 하한 | `.env`의 `VECTOR_MAX_DISTANCE`·`VECTOR_DISTANCE_MARGIN`·`RERANK_MIN_SCORE` |

### 보안 검사 (`rag/guards.py`, 항상 켜짐)

문서에 심은 지시(프롬프트 인젝션)와 링크 바꿔치기를 프롬프트가 아니라 코드로 막는다. LLM을 부르지 않는 정규식 검사다.

| 단계 | 하는 일 |
|---|---|
| 청킹 | 지시문·숨김 문자가 든 청크는 넣지 않고 `output/chunks/<설정>/held.jsonl`에 보류. 확인한 파일은 `data/ingest_allow.txt`에 파일명을 적고 다시 청킹 |
| 검색 | 답변 재료로 넘기기 전에 같은 검사로 한 번 더 뺀다 |
| 답변 | 이번 질문에서 검색한 청크 본문에 없던 URL은 답에서 지운다 (실행 기록 `removed_urls`) |

잘 걸리지 않거나 너무 많이 걸리면 `guards.INSTRUCTION` 패턴을 고친다.

### 문서 메타데이터 (`data/doc_meta.csv`, 선택)

```csv
file_name,연도,종류
2025_청년주거_공고.pdf,2025,공고
2024_예산보고서.pdf,2024,보고서
```

`python -m rag.chunk` 때 청크에 붙고, 에이전트가 질문이 특정 연도·종류를 가리키면 `filters`로 좁혀 검색한다 (좁힌 결과에 전체 결과를 섞어서, 잘못 좁혀도 놓치지 않는다).
`file_name`·`domain`·`page_no` 같은 기본 열 이름은 쓸 수 없다.

### 서비스 API (`rag.serve`, 선택)

```bash
pip install fastapi uvicorn langgraph-checkpoint-sqlite
python -m rag.serve --port 8000
curl -X POST localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "청년 주거 지원금은?"}'
```

| 엔드포인트 | 하는 일 |
|---|---|
| `POST /ask` | `{"question", "thread_id"(선택)}` -> 답·근거·검색 기록 JSON. 응답의 `thread_id`를 다음 요청에 보내면 대화가 이어진다 |
| `POST /ask/stream` | 같은 입력 -> SSE. 검색할 때마다 `event: search`, 마지막에 `event: answer` |
| `GET /health` | 상태 확인 |

요청은 한 번에 하나씩 처리한다. 동시 사용자가 많으면 `.env`에 `CHAT_DB=output/chat.sqlite`를 두고 `uvicorn rag.serve:create_app --factory --workers 4`로 띄운다.

## 구조

| 파일 | 하는 일 |
|---|---|
| `rag/config.py` | 경로·모델·추출/청킹/검색/에이전트 설정 (설정은 여기서만 바꾼다) |
| `rag/common.py` | JSONL·마크다운 표·모델 생성·문서 메타데이터 등 공통 도구 |
| `rag/extract/` | 형식별 추출 (PDF: `pdf.py` plumber, `pdf_other.py` pymupdf·docling·upstage / DOCX·PPTX·XLSX·CSV·HTML·MD·TXT·이미지 / HWP 등은 LibreOffice 변환). 바뀐 문서 다시 추출, 지운 문서 정리 |
| `rag/ocr.py`, `rag/figures.py` | 이미지 글자 OCR, 차트·도식 Vision 변환 |
| `rag/chunk.py` | 본문=분할 방식, 표=행 단위+헤더 반복, 그림=통째로, 문서 메타데이터 붙이기 |
| `rag/embed.py`, `rag/retriever.py` | Chroma 임베딩, Hybrid(벡터+Kiwi BM25, RRF) + 앞뒤 청크 + 분야·문서 조건 보완 검색 (+ 선택 리랭커) |
| `rag/agent.py` | 에이전트 그래프(재검색·보류·대화 기억·선택 질문 재작성, 분기는 `route_*`) / 기본 RAG(1회 검색) |
| `rag/evaluate.py` | 골든셋 평가 (검색 hit·MRR / 에이전트 정답률·근거 적중·보류·검색 시간) |
| `rag/guards.py` | 보안 검사: 지시문·숨김 문자 탐지, 답의 모르는 링크 지우기 |
| `rag/serve.py` | (선택) FastAPI 서비스: `/ask`, `/ask/stream` |
| `tests/` | 가짜 LLM·검색기로 도는 테스트 (그래프·청킹·추출·검색기·서비스). 코드를 고친 뒤 `pytest` |

결과: `output/extracted/`(추출), `output/chunks/`(청크), `output/eval/`(평가 report.md), `output/runs/agent_runs.jsonl`(질문별 실행 기록)
