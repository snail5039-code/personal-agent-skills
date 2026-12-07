"""테스트 공용 도구: 가짜 LLM·가짜 검색기 (네트워크·API 키·벡터DB 없이 돈다)

실행: 프로젝트 폴더에서 `pytest` (또는 `pytest -q tests/test_agent.py`)
"""

import itertools
import types

import pytest
from langchain_core.messages import AIMessage

_ids = itertools.count()


def call(name, **args):
    """툴 호출 하나"""
    return {"name": name, "args": args, "id": f"c{next(_ids)}"}


def ai(*calls, text=""):
    """LLM 응답 하나 (툴 호출들)"""
    return AIMessage(content=text, tool_calls=list(calls))


OK = dict(judgement="근거 충분", status="answered", answer="답", citations=[])


class FakeLLM:
    """정해 둔 응답을 차례로 낸다. bind_tools로 묶은 툴 이름을 log에 남긴다"""

    def __init__(self, script):
        self.script, self.log = iter(script), []

    def bind_tools(self, tools, tool_choice=None):
        assert tool_choice == "any"
        names = [getattr(t, "__name__", None) for t in tools]
        return types.SimpleNamespace(invoke=lambda msgs: self._next(names, msgs))

    def invoke(self, msgs):  # rewrite 노드처럼 툴 없이 부르는 경우
        return self._next(None, msgs)

    def _next(self, names, msgs):
        self.log.append((names, msgs))
        return next(self.script)


class FakeRetriever:
    """검색할 때마다 청크 하나를 돌려준다 (검색어가 본문에 들어 있다)"""
    domains = ["a", "b"]
    filter_values = {"연도": ["2024", "2025"]}

    def __init__(self, *args, **kwargs):
        self.calls = []

    def search(self, query, domain=None, k=None, rerank=None, filters=None):
        self.calls.append({"query": query, "domain": domain, "filters": filters})
        n = len(self.calls)
        return [{"chunk_id": f"a/f.pdf/p001/c{n:02d}", "file_name": "f.pdf", "page_no": 1, "content_type": "text",
                 "text": f"내용 {query}", "rerank_score": 0.5}]


@pytest.fixture
def make_agent(monkeypatch):
    """make_agent(응답 목록, memory=False) -> (RagAgent, FakeLLM)"""
    import rag.agent as A
    monkeypatch.setattr(A, "Retriever", FakeRetriever)

    def make(script, **kwargs):
        llm = FakeLLM(script)
        monkeypatch.setattr(A, "chat_model", lambda name=None: llm)
        return A.RagAgent(**kwargs), llm
    return make
