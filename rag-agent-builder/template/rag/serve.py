"""(선택) 서비스 API - 에이전트를 HTTP로 쓴다 (챗봇·웹 화면에 붙일 때)

준비
    pip install fastapi uvicorn                  # 대화 기억을 파일에 남기려면 + langgraph-checkpoint-sqlite
실행
    python -m rag.serve --port 8000              # 한 프로세스
    uvicorn rag.serve:create_app --factory --workers 4 --port 8000   # 여러 프로세스 (CHAT_DB 필요)
엔드포인트
    GET  /health
    POST /ask         {"question": "...", "thread_id": "선택"} -> 실행 결과 JSON (agent_runs.jsonl 한 줄과 같은 형식)
    POST /ask/stream  같은 입력 -> SSE. event: search (검색할 때마다) ... event: answer (마지막, /ask와 같은 JSON)
대화 기억
    응답의 thread_id를 다음 요청에 그대로 보내면 대화가 이어진다 (없으면 새로 만든다)
    config.CHAT_DB(.env)가 있으면 SQLite 파일에 저장 -> 재시작·여러 프로세스에서도 유지. 없으면 프로세스 메모리
"""

import argparse
import json
import threading
import uuid

from rag import config


def make_checkpointer():
    if not config.CHAT_DB:
        from langgraph.checkpoint.memory import InMemorySaver
        return InMemorySaver()
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver
    path = config.BASE_DIR / config.CHAT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def create_app(runner=None):
    """runner: 테스트에서 가짜를 넣을 때. 없으면 RagAgent를 만든다"""
    from fastapi import FastAPI
    from fastapi.responses import StreamingResponse
    from pydantic import BaseModel, Field

    if runner is None:
        from rag.agent import RagAgent
        runner = RagAgent(checkpointer=make_checkpointer())
    # shortcut: 요청을 한 번에 하나씩 처리한다 (검색기·모델 객체를 여러 스레드가 같이 쓰지 않게).
    #           동시 사용자가 많으면 CHAT_DB를 두고 uvicorn --workers로 프로세스를 늘린다
    lock = threading.Lock()

    class Ask(BaseModel):
        question: str = Field(min_length=1, max_length=2000)
        thread_id: str | None = Field(default=None, max_length=100)

    app = FastAPI(title="RAG Agent")

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/ask")
    def ask(req: Ask):
        with lock:
            return runner.ask(req.question, thread_id=req.thread_id or uuid.uuid4().hex[:12])

    @app.post("/ask/stream")
    def ask_stream(req: Ask):
        thread_id = req.thread_id or uuid.uuid4().hex[:12]

        def events():
            with lock:
                for e in runner.stream(req.question, thread_id=thread_id):
                    yield f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return app


def main():
    import uvicorn
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    uvicorn.run(create_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
