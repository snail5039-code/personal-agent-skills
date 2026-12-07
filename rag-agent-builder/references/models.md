# 모델 고르기

모델은 전부 `.env`에서 바꾼다 (코드 수정 없음). 기본은 Google Gemini 하나로 답변·채점·그림 변환·임베딩을 모두 한다.

## 역할별 설정

| 역할 | `.env` 설정 | 기본값 | 쓰는 곳 | 조건 |
|---|---|---|---|---|
| 답변 LLM | `LLM_PROVIDER` + `LLM_MODEL` | `google_genai` / gemini-3.5-flash-lite | `rag.agent`, `rag.make_golden` | **툴 호출(tool_choice="any") + 구조화 출력** 지원 모델 |
| 그림 변환 | `VISION_MODEL` | gemini-3.6-flash | `rag.figures` | 이미지 입력 지원. provider는 `LLM_PROVIDER`와 같다 |
| 채점 | `JUDGE_MODEL` | gemini-3.5-flash-lite | `rag.evaluate agent` | provider는 `LLM_PROVIDER`와 같다. **실험 내내 고정** |
| 임베딩 | `EMBEDDING_PROVIDER` + `EMBEDDING_MODEL` (+ `EMBEDDING_DIM`) | `google_genai` / gemini-embedding-2 (3072차원) | `rag.embed`, `rag.retriever`, `chunk --method semantic` | 바꾸면 `vectordb/` 삭제 후 `rag.embed` 다시 |
| 리랭커 (선택) | `RERANKER_MODEL` | 끔 | `rag.retriever` | sentence-transformers CrossEncoder 모델, 로컬 실행 (한국어 후보는 아래 표) |
| OCR (선택) | 없음 | RapidOCR PP-OCRv5 한국어 | `rag.ocr` | 로컬 CPU, 바꾸려면 `ocr.py` 수정 |

## provider (LangChain 1.4.3 기준)

provider 이름은 LangChain `init_chat_model`·`init_embeddings` 이름이다. 기본 외 provider는 해당 패키지(`langchain-<provider>`)를 `requirements.txt`에 추가하고 그 provider의 API 키 환경변수를 `.env`에 넣는다.

| 구분 | 쓸 수 있는 provider | 메모 |
|---|---|---|
| 채팅 (답변·그림·채점) | `google_genai`(기본), `openai`, `anthropic`, `azure_openai`, `google_vertexai`, `bedrock_converse`, `mistralai`, `groq`, `deepseek`, `openrouter`, `together`, `fireworks`, `ollama`(로컬), `huggingface` 등 | 로컬 `ollama`는 툴 호출을 지원하는 모델만 에이전트에 쓸 수 있다 |
| 임베딩 | `google_genai`(기본), `openai`, `azure_openai`, `google_vertexai`, `bedrock`, `cohere`, `mistralai`, `ollama`(로컬), `huggingface`(로컬) | `anthropic`은 임베딩이 없다. 한국어는 다국어 모델(예: `huggingface` + `BAAI/bge-m3`)을 고른다 |
| 리랭커 | Hugging Face의 CrossEncoder 리랭커 아무거나 (예: `BAAI/bge-reranker-v2-m3`, 다국어) | `pip install sentence-transformers`. GPU가 없으면 느릴 수 있다 → `evaluate retrieval`의 ms 확인 |

API 키 확인(`common.check_key`)은 google_genai·openai·anthropic만 미리 검사한다. 다른 provider는 키가 없으면 첫 호출에서 오류가 난다.

## 세부 모델 (2026-12 확인)

모델 이름은 자주 바뀐다. 쓰기 전에 각 회사의 모델 목록 페이지에서 이름·지원 종료일을 확인한다.
practice에서 실제로 돌려 본 것은 **검증**, 나머지는 후보다 (골든셋으로 비교한 뒤 고른다).

### 임베딩

| 모델 (`EMBEDDING_MODEL`) | `EMBEDDING_PROVIDER` | 차원 | 특징 |
|---|---|---|---|
| `gemini-embedding-2` (**기본·검증**) | `google_genai` | 3072 (128~3072, `EMBEDDING_DIM`) | 2026-04 GA. 텍스트·이미지·PDF 등을 한 공간에 넣는 멀티모달, 100개+ 언어, 입력 8,192토큰. Google 권장 768·1536 |
| `text-embedding-3-large` | `openai` | 3072 (`EMBEDDING_DIM`으로 축소) | OpenAI 최신 임베딩(2026에도 3 계열). 다국어는 large |
| `text-embedding-3-small` | `openai` | 1536 | 싸고 빠름, 영어 위주 |
| `BAAI/bge-m3` | `huggingface` (로컬) | 1024 | 다국어 로컬 기본 선택지, 입력 8,192토큰. `ollama`의 `bge-m3`도 같은 모델 |
| `nlpai-lab/KURE-v1` | `huggingface` (로컬) | 1024 | bge-m3를 한국어로 추가 학습. 한국어 검색에서 bge-m3보다 약간 높다고 자체 보고 |

- `nlpai-lab/KURE-v2`는 토큰마다 벡터를 만드는 멀티벡터(late-interaction) 모델이라 청크당 벡터 하나를 쓰는 지금 구조(Chroma)에는 바로 못 쓴다
- `EMBEDDING_DIM`은 `google_genai`·`openai`·`azure_openai`만 된다. 차원을 바꾸면 컬렉션 이름에 `_d<차원>`이 붙어 따로 만들어진다 (`rag.embed` 다시)

### 답변·그림·채점 LLM

| 회사 | 모델 (`LLM_MODEL`·`VISION_MODEL`·`JUDGE_MODEL`) | 메모 |
|---|---|---|
| Google (`google_genai`) | `gemini-3.5-flash-lite` (**기본 답변·채점, 검증**), `gemini-3.6-flash` (**기본 그림 변환, 검증**) | practice에서 3.5-flash-lite가 질문당 약 4초로 가장 빠르고 재검색·보류도 제대로 했다. 3.5 계열부터 temperature·top_p·top_k 인자를 쓰지 않는다 (템플릿은 안 넘긴다) |
| Anthropic (`anthropic`) | `claude-haiku-5-5` (빠름), `claude-sonnet-5-5` (균형), `claude-opus-5-5` (가장 강함) | 임베딩은 없으므로 `EMBEDDING_PROVIDER`는 다른 회사로 |
| OpenAI (`openai`) | GPT-5.6 계열(`gpt-5.6-sol` 등, 2026-08 출시, 운영 권장), GPT-6.2 계열(`gpt-6.2-sol`·`gpt-6.2-astra`, 2026-11 출시) | 출처마다 최신 이름이 엇갈린다 → `GET /v1/models` 또는 공식 models 페이지로 확인 |
| 로컬 (`ollama`) | 툴 호출을 지원하는 모델 (Ollama 모델 페이지에 `tools` 표시) | 작은 모델은 재검색·보류 판단이 약하다 → `evaluate agent`의 잘못된 보류·답변 불가 보류부터 본다 |

### 리랭커 (`RERANKER_MODEL`, 로컬)

| 모델 | 특징 |
|---|---|
| `BAAI/bge-reranker-v2-m3` | 다국어 기본 후보 |
| `dragonkue/bge-reranker-v2-m3-ko` | bge-reranker-v2-m3를 한국어로 추가 학습 (apache-2.0). 금융 벤치마크에서 원본보다 약간 높다고 자체 보고 |
| `upskyy/ko-reranker-8k` | bge-reranker-v2-m3 한국어 학습, 긴 입력 |
| `ysmeta/EVE-Rerank-1.0-Legal` | 판례 검색 특화 (법률 문서일 때만) |

리랭커 성능 수치는 모두 모델 카드의 자체 보고다. `evaluate retrieval`의 `agent`·`agent_norerank`로 내 문서에서 비교한다.

## 조합 예

| 목적 | 설정 |
|---|---|
| 기본 (Gemini 하나) | `GOOGLE_API_KEY`만 |
| OpenAI로 전부 | `LLM_PROVIDER=openai`, `EMBEDDING_PROVIDER=openai`, 모델 이름 4개, `OPENAI_API_KEY`, `pip install langchain-openai` |
| 답변은 Claude, 임베딩은 Gemini | `LLM_PROVIDER=anthropic` + 모델 이름들, `EMBEDDING_PROVIDER=google_genai`, 키 두 개, `pip install langchain-anthropic` |
| 문서를 밖으로 보내면 안 될 때 (전부 로컬) | `LLM_PROVIDER=ollama`(툴 호출 되는 모델), `EMBEDDING_PROVIDER=huggingface` + `BAAI/bge-m3` 또는 `ollama`, `RERANKER_MODEL` 로컬, `rag.figures` 생략 또는 로컬 비전 모델. `pip install langchain-ollama langchain-huggingface sentence-transformers` |

## 바꿀 때 주의

- 답변 모델을 바꾸면 같은 골든셋으로 `evaluate agent`를 다시 돌려 정답률·잘못된 보류·평균 시간을 비교한다 (결과 폴더 이름에 모델 이름이 들어간다)
- 채점 모델은 바꾸지 않는다. 바꾸면 이전 결과와 비교할 수 없다
- 임베딩을 바꾸면 벡터가 호환되지 않는다 → `vectordb/` 삭제 후 다시 만든다. semantic 청킹 결과도 다시 만든다
- practice 실험값(정답률 0.888/0.903, 질문당 약 4초)은 Gemini 기본 조합 기준이다
