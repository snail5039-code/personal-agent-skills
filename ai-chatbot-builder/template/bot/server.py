"""서비스 API (FastAPI)

실행
    python -m bot.server --port 8000
엔드포인트
    GET  /health
    POST /chat   {"text": "...", "pid": "누른 버튼 pid(선택)"} -> {"text", "quick_replies": [{"pid","label"}], "cards"}
세션
    서버가 만든 세션 id를 HttpOnly 쿠키(sid)로만 주고받는다. 본문으로는 세션을 고를 수 없다
    (다른 사람의 세션 id를 넣어 대화·예약을 이어받는 일을 막는다)
"""

import argparse
import re
import uuid

COOKIE = "sid"
SID_RE = re.compile(r"[0-9a-f]{32}")


def create_app(bot=None, secure_cookie=False):
    """bot: 테스트에서 가짜를 넣을 때. secure_cookie: HTTPS로 서비스하면 True"""
    from fastapi import FastAPI, Request, Response
    from pydantic import BaseModel, Field

    from bot import config

    if bot is None:
        from bot.chat import Chatbot
        bot = Chatbot()

    class ChatIn(BaseModel):
        text: str = Field(default="", max_length=config.MAX_TEXT)
        pid: str | None = Field(default=None, max_length=40)

    app = FastAPI(title="Chatbot")

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/chat")
    def chat(req: ChatIn, request: Request, response: Response):
        if not req.text.strip() and not req.pid:
            response.status_code = 422
            return {"detail": "text 또는 pid가 필요합니다"}
        sid = request.cookies.get(COOKIE, "")
        if not SID_RE.fullmatch(sid):
            sid = uuid.uuid4().hex
            response.set_cookie(COOKIE, sid, httponly=True, samesite="lax", secure=secure_cookie)
        r = bot.handle(sid, req.text, req.pid)
        return {k: r[k] for k in ("text", "quick_replies", "cards")}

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
