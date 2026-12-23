"""턴 판정 - 정해진 규칙으로 먼저 정하고, 안 정해질 때만 LLM 이해(understand)를 부른다.

순서 (위가 먼저)
  1. 직전 응답의 버튼 (pid 또는 버튼 글자를 그대로 친 경우) -> 서버에 저장해 둔 판정
  2. 확인 대기 중: 네 -> confirm / 아니요 -> deny / 다른 말 -> 확인 대기를 버리고 계속 (엉뚱한 말로 실행되지 않게)
  3. 취소 말 -> cancel
  4. "2" / "2번" 이고 진행 중 기능에 목록이 있음 -> 그 항목
  5. LLM 이해 1회 -> to_decision

판정 dict (kind)
  feature : {feature, act, slots, query, followup} -> 그 기능의 handle
  ask     : {text, buttons} -> 되묻기 (기능 실행 없음)
  confirm / deny / cancel
"""

import re

from bot import config
from bot.feature import Button, go


def norm(text):
    return re.sub(r"[\s.,!?~]+", "", text)


def decide(session, text, pid, understand, features):
    """-> (판정, 대화 기록에 남길 사용자 말)"""
    button = session.take_button(pid) or match_label(session, text)
    if button:
        if button[1]["kind"] not in ("confirm", "deny"):
            session.take_pending()  # 다른 버튼을 눌렀으면 확인 대기는 버린다
        return button[1], button[0]
    if pid and not text.strip():  # 지난 응답의 버튼이거나 만든 pid -> LLM을 부르지 않는다
        return {"kind": "ask", "text": "선택지가 만료됐어요. 원하시는 걸 다시 말씀해 주세요.", "buttons": []}, ""
    t = norm(text)
    if session.has_pending():
        if t in config.YES_WORDS:
            return {"kind": "confirm"}, text
        if t in config.NO_WORDS:
            return {"kind": "deny"}, text
        session.take_pending()
    if t in config.CANCEL_WORDS:
        return {"kind": "cancel"}, text
    m = re.fullmatch(r"(\d{1,2})번?", t)
    if m and (picked := session.pick(int(m.group(1)))):
        return picked, text
    u, ms = understand(session, text)
    return {**to_decision(u, session, text, features), "understand_ms": ms}, text


def match_label(session, text):
    """버튼 글자를 그대로 쳤으면 그 버튼을 누른 것으로 본다"""
    t = norm(text)
    for pid, b in list(session.last_buttons.items()):
        if t and norm(b["label"]) == t:
            return session.take_button(pid)
    return None


def to_decision(u, session, text, features):
    active = session.active()
    if u is None:  # LLM 실패: 진행 중 기능이 있으면 이어 가고, 없으면 기본 기능으로
        return go(active or config.DEFAULT_FEATURE, query=text) | {"followup": bool(active)}
    if u.feature == "unclear":
        if active and u.followup:
            return go(active, query=u.query or text)
        return {"kind": "ask", "text": "어떤 걸 도와드릴까요?",
                "buttons": [Button(f.desc, go(f.name, query=text)) for f in list(features.values())[:4]]}
    d = {"kind": "feature", "feature": u.feature, "act": u.act, "slots": {s.name: s.value for s in u.slots},
         "query": u.query or text, "followup": u.followup}
    if u.confidence < config.CONFIDENCE_MIN and u.feature != active:
        return {"kind": "ask", "text": f"'{features[u.feature].desc}' 관련 질문으로 볼까요?",
                "buttons": [Button("네", d), Button("아니요", go(config.DEFAULT_FEATURE, query=text))]}
    return d
