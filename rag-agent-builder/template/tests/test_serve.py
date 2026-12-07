"""서비스 API: /ask, /ask/stream(SSE), 입력 검사, thread_id 발급 (가짜 에이전트로)"""

import json

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rag.serve import create_app  # noqa: E402
from tests.conftest import OK, ai, call  # noqa: E402


@pytest.fixture
def client(make_agent, monkeypatch, tmp_path):
    from rag import config
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path)  # 실행 기록은 임시 폴더에
    # 질문마다 새 메시지 객체 (같은 객체를 다시 쓰면 대화 기록에서 같은 메시지로 보고 덮어쓴다)
    script = [m for _ in range(3) for m in (ai(call("search", query="q1")), ai(call("Answer", **OK)))]
    agent, _ = make_agent(script, memory=True)
    return TestClient(create_app(agent))


def test_ask_returns_thread_id(client):
    r = client.post("/ask", json={"question": "질문"})
    assert r.status_code == 200 and r.json()["status"] == "answered" and r.json()["thread_id"]
    r2 = client.post("/ask", json={"question": "그럼 그건?", "thread_id": r.json()["thread_id"]})
    assert r2.json()["thread_id"] == r.json()["thread_id"]


def test_stream(client):
    with client.stream("POST", "/ask/stream", json={"question": "질문"}) as r:
        body = "".join(r.iter_text())
    events = [line.split(": ", 1)[1] for line in body.splitlines() if line.startswith("event: ")]
    data = [json.loads(line.split(": ", 1)[1]) for line in body.splitlines() if line.startswith("data: ")]
    assert events == ["search", "answer"] and data[-1]["status"] == "answered"


def test_input_validation(client):
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "가" * 2001}).status_code == 422
    assert client.get("/health").json() == {"ok": True}


def test_sqlite_memory_survives_restart(make_agent, monkeypatch, tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    from rag import config, serve
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    monkeypatch.setattr(config, "CHAT_DB", "output/chat.sqlite")
    first, _ = make_agent([ai(call("search", query="q1")), ai(call("Answer", **OK))], checkpointer=serve.make_checkpointer())
    first.ask("첫 질문", save=False, thread_id="t")
    # 새 프로세스처럼 저장소를 새로 열어도 대화가 이어진다
    second, llm = make_agent([ai(call("search", query="q2")), ai(call("Answer", **OK))], checkpointer=serve.make_checkpointer())
    second.ask("그럼 그건?", save=False, thread_id="t")
    seen = [m.content for m in llm.log[0][1] if m.type == "human"]
    assert seen == ["첫 질문", "그럼 그건?"] and (tmp_path / "output" / "chat.sqlite").exists()
