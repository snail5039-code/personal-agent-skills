"""챗봇 한 턴 - LangGraph StateGraph (판정 -> 분기 -> 기능/되묻기/확인/취소 -> 응답)

    START -> guard --메타 질문--> meta ------------------------------------------> END
               +---------------> decide --kind=feature--> feature_<이름> (Feature.handle) -> END
                                    +-----kind=ask------> ask (되묻기 + 버튼) ---------> END
                                    +-----confirm/deny--> confirm / deny (쓰기 작업) ---> END
                                    +-----cancel--------> cancel ----------------------> END

- 세션 상태는 그래프 밖(Chatbot.handle)에서 불러와 그래프 노드가 고치고, 끝나면 저장한다
- 분기 조건은 route_* 함수에서 State 데이터로만 정한다 (노드 안에서 다음 노드를 정하지 않는다)
- 기능을 더하면 feature_<이름> 노드가 자동으로 생긴다 (bot/features/__init__.py의 FEATURES)

실행
    python -m bot.chat            # 터미널 대화 (빈 줄이면 종료, 버튼은 번호로)
"""

import traceback
import uuid
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from bot import config, guards
from bot.decide import decide
from bot.feature import Reply, Turn
from bot.state import Session, Store

ERROR_REPLY = "잠시 문제가 생겼어요. 조금 뒤에 다시 시도해 주세요."


class ChatState(TypedDict):
    session: Session         # 대화 상태 (노드가 직접 고친다)
    text: str                # 사용자 말 (개인정보 가린 것)
    pid: Optional[str]       # 누른 버튼
    decision: Optional[dict]  # bot.decide 판정
    said: str                # 대화 기록에 남길 사용자 말
    reply: Optional[Reply]


def route_after_guard(state):
    return "meta" if guards.is_meta_probe(state["text"]) else "decide"


def route_after_decide(state):
    d = state["decision"]
    return f"feature_{d['feature']}" if d["kind"] == "feature" else d["kind"]


def build_graph(features, understand):
    def guard(state):
        return {}

    def meta(state):
        return {"reply": Reply(guards.META_REPLY), "said": state["text"]}

    def decide_node(state):
        d, said = decide(state["session"], state["text"], state["pid"], understand, features)
        if d["kind"] == "feature" and d["feature"] not in features:
            d = {**d, "feature": config.DEFAULT_FEATURE}
        return {"decision": d, "said": said}

    def ask(state):
        d = state["decision"]
        return {"reply": Reply(d["text"], buttons=d["buttons"])}

    def confirm(state):
        s = state["session"]
        p = s.take_pending()  # 꺼내면 지워진다 -> 같은 작업이 두 번 실행되지 않는다
        if not p:
            return {"reply": Reply("확인할 작업이 없어요. 무엇을 도와드릴까요?")}
        return {"reply": run(lambda: features[p["feature"]].tools[p["tool"]](s, **p["args"]))}

    def deny(state):
        state["session"].take_pending()
        return {"reply": Reply("알겠어요, 진행하지 않을게요.")}

    def cancel(state):
        s = state["session"]
        s.clear_feature(s.active())
        s.data["active"] = None
        return {"reply": Reply("처음으로 돌아왔어요. 무엇을 도와드릴까요?")}

    def feature_node(f):
        def node(state):
            s, d = state["session"], state["decision"]
            same = s.active() == f.name and d.get("followup", True)
            slots = {**(s.recall(f.name) if same else {}), **d.get("slots", {})}  # 이어지는 대화면 기억한 값 + 새 값
            s.set_active(f.name)
            s.remember(f.name, **d.get("slots", {}))
            said = state["said"]  # 버튼을 눌렀으면 버튼 글자
            turn = Turn(s, f.name, d.get("act", "other"), slots, said, d.get("query") or said)
            return {"reply": run(lambda: f.handle(turn))}
        return node

    g = StateGraph(ChatState)
    for name, fn in (("guard", guard), ("meta", meta), ("decide", decide_node), ("ask", ask),
                     ("confirm", confirm), ("deny", deny), ("cancel", cancel)):
        g.add_node(name, fn)
    for f in features.values():
        g.add_node(f"feature_{f.name}", feature_node(f))
    g.add_edge(START, "guard")
    g.add_conditional_edges("guard", route_after_guard, ["meta", "decide"])
    targets = ["ask", "confirm", "deny", "cancel", *(f"feature_{n}" for n in features)]
    g.add_conditional_edges("decide", route_after_decide, targets)
    for n in ["meta", *targets]:
        g.add_edge(n, END)
    return g.compile()


def run(fn):
    """기능·쓰기 작업 실행. 오류가 나도 세션은 살리고 정해진 문장으로 답한다"""
    try:
        return fn()
    except Exception:
        traceback.print_exc()
        return Reply(ERROR_REPLY)


class Chatbot:
    def __init__(self, features=None, llm=None, store=None):
        from bot.understand import chat_model, make_understander
        if features is None:
            from bot.features import FEATURES as features
        if config.DEFAULT_FEATURE not in features:
            raise SystemExit(f"config.DEFAULT_FEATURE={config.DEFAULT_FEATURE!r}가 기능 목록에 없습니다: {list(features)}")
        self.features = features
        self.store = store or Store()
        self.graph = build_graph(features, make_understander(llm or chat_model(), features))

    def handle(self, sid, text="", pid=None):
        """한 턴 -> {"text", "quick_replies": [{"pid", "label"}], "cards", "decision"}"""
        text = guards.mask_pii(text.strip()[:config.MAX_TEXT])
        with self.store.lock(sid):
            s = self.store.load(sid)
            s.begin()
            out = self.graph.invoke({"session": s, "text": text, "pid": pid, "decision": None, "said": text, "reply": None})
            reply = out["reply"]
            buttons = s.set_buttons(reply.buttons)
            s.add_history("user", out["said"])
            s.add_history("bot", reply.text)
            self.store.save(s)
        d = out["decision"] or {"kind": "meta"}
        return {"text": reply.text, "quick_replies": buttons, "cards": reply.cards,
                "decision": {k: v for k, v in d.items() if k != "buttons"}}  # 판정은 로그·테스트용


def main():
    bot, sid, buttons = Chatbot(), uuid.uuid4().hex, []
    while text := input("\n나> ").strip():
        pid = buttons[int(text) - 1]["pid"] if text.isdigit() and 0 < int(text) <= len(buttons) else None
        r = bot.handle(sid, "" if pid else text, pid)
        print(f"봇> {r['text']}")
        buttons = r["quick_replies"]
        for i, b in enumerate(buttons, start=1):
            print(f"   [{i}] {b['label']}")


if __name__ == "__main__":
    main()
