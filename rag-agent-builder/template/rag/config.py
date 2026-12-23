"""프로젝트 설정 - 경로·모델·추출/청킹/검색/에이전트 기본값을 모두 여기서만 바꾼다.

새 문서에 맞출 때 보통 바꾸는 것: CORPUS_DESCRIPTION, (필요하면) MARGIN·PARAGRAPH_*·CHUNK_*
분야(domain)는 data/<분야>/ 폴더 이름에서 자동으로 정해진다.
모델은 .env의 LLM_PROVIDER·EMBEDDING_PROVIDER와 모델 이름으로 바꾼다 (기본 Google Gemini).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=True)

# ---------------- 경로 ----------------
DATA_DIR = BASE_DIR / "data"                  # data/<분야>/문서들 (+ data/ 바로 아래 골든셋 csv)
OUT_DIR = BASE_DIR / "output"
# PDF 추출 방식 (extract.PDF_EXTRACTORS): plumber(기본, practice 검증) / pymupdf(pymupdf4llm) / docling
#   / upstage(Upstage Document Parse API, UPSTAGE_API_KEY 필요, 문서를 외부로 보낸다)
# 방식마다 추출 결과 폴더(extracted_<방식>)와 청크·컬렉션 이름(<방식>-...)이 따로 생겨 끝까지 나란히 비교할 수 있다
PDF_EXTRACTOR = os.getenv("PDF_EXTRACTOR", "plumber")
EXTRACT_DIR = OUT_DIR / ("extracted" if PDF_EXTRACTOR == "plumber" else f"extracted_{PDF_EXTRACTOR}")
JSONL_DIR = EXTRACT_DIR / "jsonl"             # 페이지별 추출 결과 (청킹 입력)
IMAGES_DIR = EXTRACT_DIR / "images"           # OCR한 이미지 영역 PNG
FIG_DIR = EXTRACT_DIR / "figures"             # Gemini로 변환한 그림 PNG + 결과
FIG_RESULTS = FIG_DIR / "results.jsonl"       # 그림 변환 결과 (문서가 바뀌거나 지워지면 추출 단계가 그 문서 것을 지운다)
INGEST_ALLOW = DATA_DIR / "ingest_allow.txt"  # (선택) 보안 검사(guards.scan)에 걸려도 넣을 파일명 (한 줄에 하나)
DOC_META = DATA_DIR / "doc_meta.csv"          # (선택) 문서별 메타데이터: file_name + 아무 열(연도·종류 등) -> 검색 필터
CHUNK_DIR = OUT_DIR / "chunks"
EVAL_DIR = OUT_DIR / "eval"
RUNS_DIR = OUT_DIR / "runs"
VECTORDB_DIR = BASE_DIR / "vectordb"

# ---------------- 모델 (.env로 덮어쓸 수 있음) ----------------
# provider: google_genai(기본) / openai / anthropic ... (LangChain init_chat_model·init_embeddings 이름)
# anthropic은 임베딩이 없으므로 EMBEDDING_PROVIDER는 google_genai·openai 등으로 둔다
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "google_genai")
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "google_genai")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")          # 에이전트 답변
VISION_MODEL = os.getenv("VISION_MODEL", "gemini-3.6-flash")         # 차트·다이어그램 -> 마크다운
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "gemini-3.5-flash-lite")      # 평가 채점 (실험끼리 고정)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-2")
# 임베딩 차원 (비우면 모델 기본값: gemini-embedding-2는 3072). google_genai·openai·azure_openai만 지원
# 줄이면 벡터DB가 작아지고 검색이 빨라진다 (Google 권장 768·1536). 컬렉션·평가 폴더 이름에 _d<차원>이 붙는다
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM") or 0) or None

# 에이전트 프롬프트에 들어가는 문서 설명
CORPUS_DESCRIPTION = "한국어 문서"  # 예: "금융·법률 분야 한국어 보고서와 판례"

# ---------------- 추출 ----------------
MARGIN = {"top": 0.06, "bottom": 0.07, "left": 0.03, "right": 0.03}  # 머리말·꼬리말·쪽번호 영역
MIN_IMAGE_AREA_RATIO = 0.10   # 페이지 면적 10% 넘는 이미지만 OCR/Gemini 대상
MIN_TABLE_TEXT_RATIO = 0.7    # 표로 읽은 글자가 표 영역 실제 글자의 70% 미만이면 깨진 표 -> 본문으로

# ---------------- 청킹 ----------------
CHUNK_SIZE, CHUNK_OVERLAP = 500, 60   # 300/50·500/60·800/100 비교에서 에이전트 정답률이 가장 높았던 값
# 일반 문서 본문을 자르는 방식 (chunk.TEXT_SPLITTERS). 표·그림·OCR·문단 문서는 방식과 상관없이 기존 규칙
#   recursive: 길이 기준 (기본, practice 실험값) / sentence: Kiwi 문장 단위로 size까지 채움
#   semantic : 이웃 문장 임베딩이 멀어지는 곳에서 끊음 (문장 수만큼 임베딩 API 비용)
#   paragraph: 문단 단위로 size까지 채움 / heading: 제목 줄(1. / 가. / 제3조 / # ...)로 절을 나누고 조각마다 제목 반복
CHUNK_METHOD = "recursive"
SEMANTIC_PERCENTILE = 90              # semantic: 이웃 문장 거리가 이 백분위보다 크면 끊는다 (낮출수록 잘게)
PARAGRAPH_MODE = "auto"               # auto: 2단·글자 많은 PDF(논문)는 문단 단위 / none: 모두 길이 기준 / all: 모두 문단
PARAGRAPH_FILES: set[str] = set()     # auto 판정과 상관없이 문단 단위로 자를 파일명
PARAGRAPH_MIN_CHARS = 1500            # auto 판정: 쪽당 평균 글자 수 하한
MIN_CHUNK = 20                        # 이보다 짧은 조각은 버린다

# ---------------- 검색 ----------------
TOP_K = 5
FETCH_K = 20       # Hybrid에서 벡터·BM25 각각 가져올 후보 수
NEIGHBORS = 1      # 찾은 청크의 같은 쪽 앞뒤 청크를 몇 개씩 붙일지
RRF_C = 60
# (선택) 크로스인코더 리랭커: Hybrid 후보 FETCH_K개를 다시 정렬해 TOP_K개. 비우면 끈다
# 예: BAAI/bge-reranker-v2-m3 (다국어·한국어). sentence-transformers 설치 필요, 켜기 전후를 evaluate retrieval로 비교
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "")
# (선택) 먼 결과 버리기. 비우면 끈다. 켜기 전후를 evaluate로 비교한다 (값은 임베딩·리랭커 모델마다 다르다)
# 벡터: 코사인 거리가 min(VECTOR_MAX_DISTANCE, 1위 거리 + VECTOR_DISTANCE_MARGIN)보다 먼 후보는 버린다
VECTOR_MAX_DISTANCE = float(os.getenv("VECTOR_MAX_DISTANCE") or 0) or None
VECTOR_DISTANCE_MARGIN = float(os.getenv("VECTOR_DISTANCE_MARGIN") or 0) or None
# 리랭커: 점수가 이보다 낮은 결과는 버린다 (다 버려지면 에이전트는 "검색 결과 없음"을 보고 재검색·보류)
RERANK_MIN_SCORE = float(os.getenv("RERANK_MIN_SCORE")) if os.getenv("RERANK_MIN_SCORE") else None

# ---------------- 에이전트 ----------------
MAX_SEARCHES = 3      # 최초 포함 최대 검색 횟수
QUERY_REWRITE = False  # True: 에이전트 앞에 질문 재작성 노드 (후속 질문을 혼자 읽히는 질문으로). 켜기 전후를 evaluate agent로 비교
CHAT_DB = os.getenv("CHAT_DB", "")  # rag.serve 대화 기억 저장 위치 (예: output/chat.sqlite). 비우면 메모리 (재시작하면 사라짐)
PROMPT_VERSION = "p4"  # 프롬프트를 바꾸면 올린다 (평가 결과 폴더가 섞이지 않게). p2: 후속 질문·보안 규칙, p3: 직접 그래프 + Answer 툴, p4: search filters


def config_name(size=CHUNK_SIZE, overlap=CHUNK_OVERLAP, method=CHUNK_METHOD, extractor=PDF_EXTRACTOR):
    """청킹 설정 이름 = 청크 폴더·Chroma 컬렉션 이름 (plumber + recursive는 예전 이름 base_500_60 그대로)"""
    prefix = "" if extractor == "plumber" else f"{extractor}-"
    return f"{prefix}{'base' if method == 'recursive' else method}_{size}_{overlap}"


DEFAULT_CONFIG = config_name()


def store_name(name):
    """Chroma 컬렉션·평가 결과 이름 = 청킹 설정 이름 (+ 차원). 청크는 차원과 상관없이 같이 쓴다"""
    return f"{name}_d{EMBEDDING_DIM}" if EMBEDDING_DIM else name


def domains():
    """data/ 아래 하위 폴더 이름 = 분야 목록"""
    return sorted(p.name for p in DATA_DIR.iterdir() if p.is_dir()) if DATA_DIR.exists() else []
