"""기능: 문서 검색 답변 (rag-agent-builder로 만든 RAG 에이전트를 붙인다)

연결 방법
  1. rag-agent-builder로 만든 프로젝트의 rag/ 폴더(와 data·output·vectordb·.env 설정)를 이 프로젝트 루트에 둔다
  2. 그 프로젝트의 requirements.txt를 함께 설치한다
연결 전에는 "아직 연결되지 않았어요"라고 답한다 (챗봇의 나머지는 그대로 돈다).

- 이해 단계가 다시 쓴 질문(turn.query)으로 묻는다 -> "그럼 그건?" 같은 후속 질문도 혼자 읽히는 질문으로 간다
- RAG 대화 기억 thread_id = 챗봇 세션 id
"""

from bot.feature import Feature, Reply

_agent = None


def agent():
    global _agent
    if _agent is None:
        from rag.agent import RagAgent  # rag-agent-builder 템플릿의 rag/ 패키지
        from rag.serve import make_checkpointer
        _agent = RagAgent(checkpointer=make_checkpointer())
    return _agent


def handle(turn):
    try:
        runner = agent()
    except (ImportError, SystemExit) as e:  # rag/ 없음, 청크·벡터DB 없음 (Retriever는 SystemExit을 낸다)
        print(f"[rag] 연결 안 됨: {e!r}")
        return Reply("문서 검색이 아직 연결되지 않았어요. 관리자에게 문의해 주세요.")
    r = runner.ask(turn.query, thread_id=turn.session.sid)
    sources = sorted({f"{c['file_name']} p.{c['page_no']}" for c in r["citations"]})
    return Reply(r["answer"], cards=[{"type": "sources", "items": sources}] if sources else [])


FEATURE = Feature(
    name="rag",
    desc="문서·안내 자료에서 찾아 답하기",
    acts={"ask": "자료에 있는 내용 질문"},
    examples=["신청 자격이 어떻게 돼?", "제출 서류 알려줘"],
    handle=handle,
)
