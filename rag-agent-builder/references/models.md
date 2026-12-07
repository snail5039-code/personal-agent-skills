# 모델 고르기

모델은 전부 `.env`에서 바꾼다 (코드 수정 없음). 기본은 Google Gemini 하나로 답변·채점·그림 변환·임베딩을 모두 한다.

## 역할별 설정

| 역할 | `.env` 설정 | 기본값 | 쓰는 곳 | 조건 |
|---|---|---|---|---|
| 답변 LLM | `LLM_PROVIDER` + `LLM_MODEL` | `google_genai` / gemini-3.5-flash-lite | `rag.agent`, `rag.make_golden` | **툴 호출(tool_choice="any") + 구조화 출력** 지원 모델 |
| 그림 변환 | `VISION_MODEL` | gemini-3.6-flash | `rag.figures` | 이미지 입력 지원. provider는 `LLM_PROVIDER`와 같다 |
| 채점 | `JUDGE_MODEL` | gemini-3.5-flash-lite | `rag.evaluate agent` | provider는 `LLM_PROVIDER`와 같다. **실험 내내 고정** |
| 임베딩 | `EMBEDDING_PROVIDER` + `EMBEDDING_MODEL` | `google_genai` / gemini-embedding-2 | `rag.embed`, `rag.retriever`, `chunk --method semantic` | 바꾸면 `vectordb/` 삭제 후 `rag.embed` 다시 |
| 리랭커 (선택) | `RERANKER_MODEL` | 끔 | `rag.retriever` | sentence-transformers CrossEncoder 모델, 로컬 실행 |
| OCR (선택) | 없음 | RapidOCR PP-OCRv5 한국어 | `rag.ocr` | 로컬 CPU, 바꾸려면 `ocr.py` 수정 |

## provider (LangChain 1.4.3 기준)

provider 이름은 LangChain `init_chat_model`·`init_embeddings` 이름이다. 기본 외 provider는 해당 패키지(`langchain-<provider>`)를 `requirements.txt`에 추가하고 그 provider의 API 키 환경변수를 `.env`에 넣는다.

| 구분 | 쓸 수 있는 provider | 메모 |
|---|---|---|
| 채팅 (답변·그림·채점) | `google_genai`(기본), `openai`, `anthropic`, `azure_openai`, `google_vertexai`, `bedrock_converse`, `mistralai`, `groq`, `deepseek`, `openrouter`, `together`, `fireworks`, `ollama`(로컬), `huggingface` 등 | 로컬 `ollama`는 툴 호출을 지원하는 모델만 에이전트에 쓸 수 있다 |
| 임베딩 | `google_genai`(기본), `openai`, `azure_openai`, `google_vertexai`, `bedrock`, `cohere`, `mistralai`, `ollama`(로컬), `huggingface`(로컬) | `anthropic`은 임베딩이 없다. 한국어는 다국어 모델(예: `huggingface` + `BAAI/bge-m3`)을 고른다 |
| 리랭커 | Hugging Face의 CrossEncoder 리랭커 아무거나 (예: `BAAI/bge-reranker-v2-m3`, 다국어) | `pip install sentence-transformers`. GPU가 없으면 느릴 수 있다 → `evaluate retrieval`의 ms 확인 |

API 키 확인(`common.check_key`)은 google_genai·openai·anthropic만 미리 검사한다. 다른 provider는 키가 없으면 첫 호출에서 오류가 난다.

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
