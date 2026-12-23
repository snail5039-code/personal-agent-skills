"""기능 예시: 회의실 예약 - 값 채우기(slots) -> 목록에서 고르기 -> 확인 후 쓰기 작업의 흐름을 보여 준다.

실제 서비스로 바꿀 것: ROOMS(조회 API), book(예약 API), 날짜 해석(지금은 말한 그대로 쓴다)

    "회의실 예약하고 싶어"   -> 언제 예약할까요?
    "내일 오후 2시"          -> (기억한 날짜) 회의실을 골라 주세요 [회의실 A] [회의실 B] ...   (버튼 또는 "2번")
    [회의실 B]               -> 내일 오후 2시 회의실 B 예약할까요? [네] [아니요]
    "네"                     -> 예약했어요 (book 실행, 한 번만)
"""

from bot.feature import Button, Feature, Reply, go

ROOMS = ["회의실 A", "회의실 B", "회의실 C"]
BOOKINGS = []  # shortcut: 예시용 프로세스 메모리. 실제 예약 API·DB로 바꾼다


def handle(turn):
    if turn.act == "mine":
        mine = [f"{b['date']} {b['room']}" for b in BOOKINGS if b["sid"] == turn.session.sid]
        return Reply("내 예약이에요." if mine else "예약 내역이 없어요.", cards=[{"type": "list", "items": mine}] if mine else [])
    date, room = turn.slots.get("date"), turn.slots.get("room")
    if not date:
        return Reply("언제 예약할까요? (예: 내일 오후 2시)")
    if room not in ROOMS:
        return turn.choose(f"{date}에 쓸 회의실을 골라 주세요.", [Button(r, go("booking", "book", room=r)) for r in ROOMS])
    return turn.confirm(f"{date} {room} 예약할까요?", "book", date=date, room=room)


def book(session, date, room):
    BOOKINGS.append({"sid": session.sid, "date": date, "room": room})
    return Reply(f"예약했어요: {date} {room}",
                 buttons=[Button("내 예약 보기", go("booking", "mine"))])


FEATURE = Feature(
    name="booking",
    desc="회의실 예약",
    acts={"book": "예약하기", "mine": "내 예약 보기"},
    slots={"date": "예약 날짜·시간 (말한 그대로)", "room": "회의실 이름"},
    examples=["회의실 예약하고 싶어", "내일 3시에 회의실 B 잡아줘", "내 예약 보여줘"],
    handle=handle,
    tools={"book": book},
)
