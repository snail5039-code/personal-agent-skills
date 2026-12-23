"""테스트 공용 도구: 가짜 이해 LLM (네트워크·API 키 없이 돈다)

실행: 프로젝트 폴더에서 `pytest`
"""

import types

import pytest

from bot.understand import Understanding


def u(feature, act="other", followup=False, confidence=0.9, query="", **slots):
    """이해 결과 하나"""
    return Understanding(feature=feature, act=act, followup=followup, confidence=confidence, query=query,
                         slots=[{"name": k, "value": v} for k, v in slots.items()])


class FakeLLM:
    """사용자 말 -> 정해 둔 이해 결과 (Exception을 넣으면 그 말에서 실패). 받은 말은 asked에 남는다"""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def with_structured_output(self, schema):
        return types.SimpleNamespace(invoke=self._invoke)

    def _invoke(self, messages):
        said = messages[-1].content.rsplit("[이번 말]\n", 1)[1]
        self.asked.append(said)
        a = self.answers.get(said, u("unclear"))
        if isinstance(a, Exception):
            raise a
        return a


@pytest.fixture
def make_bot():
    """make_bot({말: 이해 결과}) -> (Chatbot, FakeLLM, say). say(말 또는 pid=...) -> 응답"""
    from bot.chat import Chatbot
    from bot.features import booking
    from bot.state import Store
    booking.BOOKINGS.clear()

    def make(answers, sid="s1"):
        llm = FakeLLM(answers)
        bot = Chatbot(llm=llm, store=Store(path=""))

        def say(text="", pid=None):
            return bot.handle(sid, text, pid)
        return bot, llm, say
    return make
