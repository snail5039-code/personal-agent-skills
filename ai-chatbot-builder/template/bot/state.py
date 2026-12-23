"""대화 상태 - 세션마다 JSON 하나 (턴 번호·진행 중 기능·기능별 기억·목록·확인 대기·버튼·최근 대화)

규칙
- 유효 기간은 시간이 아니라 턴으로 잰다: 진행 중 기능·슬롯·목록은 config.MEMORY_TURNS턴 뒤 사라진다
- 확인 대기(쓰기 작업)는 바로 다음 턴에만 쓸 수 있고, 꺼내면 지워진다 (두 번 실행되지 않는다)
- 버튼은 직전 응답의 것만 유효하다. 화면에는 pid만 주고, 누른 버튼의 판정은 서버에 저장한 것을 쓴다 (조작 방지)
- 저장: config.STATE_DB가 있으면 SQLite, 없으면 프로세스 메모리
"""

import json
import sqlite3
import threading
import uuid

from bot import config
from bot.feature import Button


def _new():
    return {"turn": 0, "active": None, "slots": {}, "lists": {}, "pending": None, "buttons": {}, "history": []}


class Session:
    def __init__(self, sid, data=None):
        self.sid, self.data = sid, data or _new()
        self.last_buttons = {}

    @property
    def turn(self):
        return self.data["turn"]

    def fresh(self, stamp):
        return stamp is not None and self.turn - stamp <= config.MEMORY_TURNS

    def begin(self):
        """턴 시작: 턴 +1, 직전 버튼은 이번 턴에서만 꺼낼 수 있게 옮긴다, 묵은 기억은 지운다"""
        d = self.data
        d["turn"] += 1
        self.last_buttons, d["buttons"] = d["buttons"], {}
        if d["active"] and not self.fresh(d["active"]["turn"]):
            d["active"] = None
        for f in list(d["slots"]):
            d["slots"][f] = {k: v for k, v in d["slots"][f].items() if self.fresh(v["turn"])}
        d["lists"] = {f: v for f, v in d["lists"].items() if self.fresh(v["turn"])}
        if d["pending"] and self.turn - d["pending"]["turn"] > 1:
            d["pending"] = None

    # ---- 진행 중 기능 ----
    def active(self):
        return self.data["active"]["feature"] if self.data["active"] else None

    def set_active(self, feature):
        if self.active() != feature:  # 주제가 바뀌면 이전 기능의 기억을 지운다
            self.clear_feature(self.active())
        self.data["active"] = {"feature": feature, "turn": self.turn}

    def clear_feature(self, feature):
        for key in ("slots", "lists"):
            self.data[key].pop(feature, None)
        if self.data["pending"] and self.data["pending"]["feature"] == feature:
            self.data["pending"] = None

    # ---- 기능별 기억 ----
    def remember(self, feature, **slots):
        mem = self.data["slots"].setdefault(feature, {})
        mem.update({k: {"value": v, "turn": self.turn} for k, v in slots.items() if v not in (None, "")})

    def recall(self, feature):
        return {k: v["value"] for k, v in self.data["slots"].get(feature, {}).items()}

    # ---- 목록 (번호로 고르기) ----
    def set_list(self, feature, items):
        self.data["lists"][feature] = {"turn": self.turn, "items": [b.decision for b in items]}

    def pick(self, n):
        """진행 중 기능의 목록에서 n번(1부터) 판정. 없으면 None"""
        items = self.data["lists"].get(self.active(), {}).get("items", [])
        return items[n - 1] if 1 <= n <= len(items) else None

    # ---- 확인 대기 ----
    def put_pending(self, feature, tool, args):
        self.data["pending"] = {"feature": feature, "tool": tool, "args": args, "turn": self.turn}

    def has_pending(self):
        return self.data["pending"] is not None

    def take_pending(self):
        p, self.data["pending"] = self.data["pending"], None
        return p

    # ---- 버튼 ----
    def set_buttons(self, buttons: list[Button]):
        """-> 화면에 줄 [{"pid", "label"}]"""
        out = []
        for b in buttons:
            pid = uuid.uuid4().hex[:10]
            self.data["buttons"][pid] = {"label": b.label, "decision": b.decision}
            out.append({"pid": pid, "label": b.label})
        return out

    def take_button(self, pid):
        """직전 응답의 버튼이면 (라벨, 판정), 아니면 None"""
        b = self.last_buttons.pop(pid, None) if pid else None
        return (b["label"], b["decision"]) if b else None

    def add_history(self, role, text):
        self.data["history"] = (self.data["history"] + [[role, text[:300]]])[-config.HISTORY_LINES:]


class Store:
    """세션 저장소. 같은 세션의 요청은 lock(sid) 안에서 load -> 처리 -> save 한다"""

    def __init__(self, path=None):
        path = config.STATE_DB if path is None else path
        self.mem, self.db = {}, None
        if path:
            full = config.BASE_DIR / path
            full.parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(full, check_same_thread=False)
            self.db.execute("CREATE TABLE IF NOT EXISTS sessions (sid TEXT PRIMARY KEY, data TEXT NOT NULL)")
        self._locks, self._guard = {}, threading.Lock()

    def lock(self, sid):
        # shortcut: 프로세스 안에서만 잠근다. 여러 프로세스(--workers)로 띄우면 같은 세션 요청이 겹칠 수 있다 -> Redis 등 공용 잠금으로
        with self._guard:
            return self._locks.setdefault(sid, threading.Lock())

    def load(self, sid):
        if self.db is None:
            return Session(sid, json.loads(self.mem[sid]) if sid in self.mem else None)
        row = self.db.execute("SELECT data FROM sessions WHERE sid = ?", (sid,)).fetchone()
        return Session(sid, json.loads(row[0]) if row else None)

    def save(self, s):
        data = json.dumps(s.data, ensure_ascii=False)
        if self.db is None:
            self.mem[s.sid] = data
            return
        with self._guard:
            self.db.execute("INSERT OR REPLACE INTO sessions (sid, data) VALUES (?, ?)", (s.sid, data))
            self.db.commit()
