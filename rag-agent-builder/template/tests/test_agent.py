"""에이전트 그래프: 재검색·횟수 제한·형식 오류 재시도·대화 기억·필터·질문 재작성·스트리밍"""

from langchain_core.utils.function_calling import convert_to_openai_tool

import rag.agent as A
from rag import config
from tests.conftest import OK, ai, call


def test_tool_schemas():
    s = convert_to_openai_tool(A.search)["function"]
    assert s["name"] == "search" and set(s["parameters"]["properties"]) == {"query", "domain", "filters"}
    assert s["parameters"]["required"] == ["query"]
    assert convert_to_openai_tool(A.Answer)["function"]["name"] == "Answer"


def test_search_then_answer(make_agent):
    agent, _ = make_agent([ai(call("search", query="q1")), ai(call("search", query="q2", domain="a")), ai(call("Answer", **OK))])
    r = agent.ask("질문", save=False)
    assert r["status"] == "answered" and r["n_searches"] == 2 and r["searches"][1]["domain"] == "a"
    assert "chunks" not in r["searches"][0] and r["searches"][0]["top_score"] == 0.5 and r["search_sec"] >= 0


def test_search_limit_then_answer_only(make_agent):
    script = [ai(call("search", query=f"q{i}")) for i in range(config.MAX_SEARCHES + 1)]
    agent, llm = make_agent(script + [ai(call("Answer", **{**OK, "status": "withheld"}))])
    r = agent.ask("질문", save=False)
    assert r["n_searches"] == config.MAX_SEARCHES and r["searches"][-1]["blocked"] and r["status"] == "withheld"
    assert llm.log[0][0] == ["search", "Answer"] and llm.log[-1][0] == ["Answer"]  # 횟수를 다 쓰면 Answer만


def test_parallel_searches_over_limit_are_blocked(make_agent):
    agent, _ = make_agent([ai(call("search", query="a"), call("search", query="b")),
                           ai(call("search", query="c"), call("search", query="d")), ai(call("Answer", **OK))])
    r = agent.ask("질문", save=False)
    assert [s["blocked"] for s in r["searches"]] == [False, False, False, True]


def test_invalid_answer_is_retried(make_agent):
    agent, _ = make_agent([ai(call("search", query="q")), ai(call("Answer", judgement="x", status="모름", answer="y")),
                           ai(call("Answer", **OK))])
    assert agent.ask("질문", save=False)["status"] == "answered"


def test_memory_keeps_messages_and_resets_searches(make_agent):
    agent, _ = make_agent([ai(call("search", query="q1")), ai(call("Answer", **OK)),
                           ai(call("search", query="q2")), ai(call("Answer", **OK))], memory=True)
    agent.ask("첫 질문", save=False, thread_id="t")
    r = agent.ask("그럼 그건?", save=False, thread_id="t")
    assert [s["query"] for s in r["searches"]] == ["q2"]
    msgs = agent.graph.get_state({"configurable": {"thread_id": "t"}}).values["messages"]
    assert msgs[0].content == "첫 질문" and sum(m.type == "human" for m in msgs) == 2


def test_filters_are_parsed_and_passed(make_agent):
    agent, _ = make_agent([ai(call("search", query="예산", filters="연도=2025, 잘못된조각")), ai(call("Answer", **OK))])
    r = agent.ask("2025년 예산", save=False)
    assert r["searches"][0]["filters"] == {"연도": "2025"}
    assert agent.retriever.calls[0]["filters"] == {"연도": "2025"}


def test_prompt_lists_filter_values():
    p = A.agent_prompt(["a", "b"], {"연도": ["2024", "2025"]})
    assert "filters" in p and "2024, 2025" in p and "domain(a, b)" in p
    assert "filters" not in A.agent_prompt(["a"])


def test_query_rewrite_node(make_agent, monkeypatch):
    monkeypatch.setattr(config, "QUERY_REWRITE", True)
    agent, llm = make_agent([ai(text="2025년 청년 주거 지원금은 얼마인가?"), ai(call("search", query="q")),
                             ai(call("Answer", **OK))])
    agent.ask("그거 얼마야?", save=False)
    agent_msgs = llm.log[1][1]  # 두 번째 호출 = agent 노드
    assert any("검색용으로 정리한 질문: 2025년 청년 주거 지원금" in str(m.content) for m in agent_msgs)


def test_stream_events(make_agent):
    agent, _ = make_agent([ai(call("search", query="q1")), ai(call("Answer", **OK))])
    events = list(agent.stream("질문", save=False))
    assert [e["type"] for e in events] == ["search", "answer"]
    assert events[0]["query"] == "q1" and "chunks" not in events[0] and events[-1]["status"] == "answered"
