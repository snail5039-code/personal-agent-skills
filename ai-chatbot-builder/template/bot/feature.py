"""기능(feature) 계약과 응답 형식 - 새 기능은 Feature 하나를 만들어 bot/features/__init__.py에 등록한다.

Feature
    name     : 기능 이름 (LLM이 고르는 값)
    desc     : 기능 설명 (이해 프롬프트와 "○○로 볼까요?" 되묻기에 쓴다)
    acts     : {행동: 설명}. "other"는 자동으로 들어간다
    slots    : {값 이름: 설명}. 이해 단계에서 LLM이 문장에서 뽑는다 (예: date="날짜")
    examples : 이 기능으로 가야 하는 예시 문장 (프롬프트에 들어간다)
    handle   : (Turn) -> Reply. 이번 턴을 처리한다
    tools    : {이름: (Session, **args) -> Reply}. 사용자가 "네"라고 해야만 실행되는 쓰기 작업 (예약·신청)

Reply
    text     : 답 문장
    buttons  : [Button(label, decision)]. 누르면 decision이 그대로 다음 턴의 판정이 된다 (서버가 저장, 화면은 pid만 안다)
    cards    : [dict]. 화면에 그릴 카드 (예: {"type": "list", "title": ..., "items": [...]}) - 형식은 화면과 맞춘다
"""

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Button:
    label: str
    decision: dict  # bot.decide의 판정 dict


@dataclass
class Reply:
    text: str
    buttons: list[Button] = field(default_factory=list)
    cards: list[dict] = field(default_factory=list)


@dataclass
class Feature:
    name: str
    desc: str
    handle: Callable
    acts: dict[str, str] = field(default_factory=dict)
    slots: dict[str, str] = field(default_factory=dict)
    examples: list[str] = field(default_factory=list)
    tools: dict[str, Callable] = field(default_factory=dict)

    def __post_init__(self):
        self.acts = {**self.acts, "other": "그 밖의 말"}


def go(feature, act="other", query="", **slots):
    """버튼·목록 항목에 넣을 판정: 이 기능의 이 행동으로 (slots를 채워서)"""
    return {"kind": "feature", "feature": feature, "act": act, "slots": slots, "query": query, "followup": True}


@dataclass
class Turn:
    """기능 handle이 받는 이번 턴. 기억·목록·확인 요청은 여기 메서드로만 한다"""
    session: object      # bot.state.Session
    feature: str
    act: str
    slots: dict          # 이번에 뽑은 값 + (이어지는 대화면) 기억해 둔 값
    text: str            # 사용자가 실제로 한 말 (개인정보 가린 것)
    query: str           # 앞 대화 없이 읽히는 질문 (이해 단계가 다시 쓴 것, 없으면 text)

    def remember(self, **slots):
        self.session.remember(self.feature, **slots)

    def choose(self, text, items: list[Button]):
        """목록을 보여 주고 고르게 한다: 버튼으로 누르거나 "2번"처럼 번호로 답할 수 있다"""
        self.session.set_list(self.feature, items)
        return Reply(text, buttons=items, cards=[{"type": "list", "items": [b.label for b in items]}])

    def confirm(self, prompt, tool, **args):
        """쓰기 작업 확인 요청. 다음 턴에 "네"(또는 버튼)일 때만 tools[tool](session, **args)를 실행한다"""
        self.session.put_pending(self.feature, tool, args)
        return Reply(prompt, buttons=[Button("네", {"kind": "confirm"}), Button("아니요", {"kind": "deny"})])
