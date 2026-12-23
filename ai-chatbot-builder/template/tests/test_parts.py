"""부품: 이해 결과 검증·프롬프트, 서버 쿠키 세션, RAG 미연결 안내"""

import pytest

from bot.features import FEATURES
from bot.understand import build_prompt, validate
from tests.conftest import u


def test_validate_drops_unknown_values():
    v = validate(u("booking", "fly", confidence=3, date="내일", color="빨강"), FEATURES)
    assert (v.act, [s.name for s in v.slots], v.confidence) == ("other", ["date"], 1.0)
    assert validate(u("없는기능"), FEATURES).feature == "unclear"
    assert validate(None, FEATURES) is None


def test_prompt_lists_every_feature():
    p = build_prompt(FEATURES)
    assert all(f"- {n}:" in p for n in FEATURES) and "date(" in p


def test_rag_not_connected(make_bot, monkeypatch):
    import bot.features.rag as R
    monkeypatch.setattr(R, "agent", lambda: (_ for _ in ()).throw(ImportError("no rag")))
    _, _, say = make_bot({"신청 자격 알려줘": u("rag", "ask")})
    assert "연결되지 않았어요" in say("신청 자격 알려줘")["text"]


def test_server_cookie_session(make_bot):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from bot.server import create_app
    bot, _, _ = make_bot({"회의실 예약하고 싶어": u("booking", "book")})
    a, b = TestClient(create_app(bot)), TestClient(create_app(bot))
    r = a.post("/chat", json={"text": "회의실 예약하고 싶어"})
    sid = r.cookies.get("sid")
    assert r.status_code == 200 and sid and "언제" in r.json()["text"]
    assert a.post("/chat", json={"text": "", "pid": None}).status_code == 422
    r2 = b.post("/chat", json={"text": "회의실 예약하고 싶어", "sid": sid})  # 본문으로 남의 세션을 고를 수 없다
    assert r2.cookies.get("sid") not in (None, sid)
