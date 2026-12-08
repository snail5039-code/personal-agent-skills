"""asana_log.py 테스트 (가짜 Asana, 네트워크·토큰 없음): python -m pytest scripts/test_asana_log.py"""

import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import asana_log as A  # noqa: E402

CONFIG = {"workspace": "W", "targets": {
    "공주": {"project": "ICT_공주", "section": "기술 지원_AI", "task": "기술 지원", "aliases": ["공주교대"]}}}


class FakeAsana:
    """프로젝트 하나, 섹션 둘(같은 이름 작업 '기술 지원'이 양쪽에 있다), 하위 기록"""

    def __init__(self):
        self.subs = {"T1": [{"gid": "S1", "name": "[26.12.07]기존 기록", "due_on": "2026-12-07", "permalink_url": "u1"}]}
        self.calls = []

    def __call__(self, method, path, params=None, data=None):
        self.calls.append((method, path, data))
        params = params or {}
        if path == "/users/me":
            return {"data": {"gid": "ME", "name": "나", "workspaces": [{"gid": "W", "name": "회사"}]}}
        if path == "/workspaces/W/typeahead":
            return {"data": [{"gid": "P1", "name": "ICT_공주"}, {"gid": "P2", "name": "ICT_공주(구)"}]}
        if path == "/projects/P1/sections":
            return {"data": [{"gid": "SEC1", "name": "기술 지원_AI"}, {"gid": "SEC2", "name": "기술지원_Cloud"}]}
        if path == "/sections/SEC1/tasks":
            return {"data": [{"gid": "T1", "name": "기술 지원"}, {"gid": "T9", "name": "장애 대응"}]}
        if path == "/sections/SEC2/tasks":
            return {"data": [{"gid": "T2", "name": "기술 지원"}]}
        if method == "GET" and path.endswith("/subtasks"):
            items = self.subs.get(path.split("/")[2], [])
            start = int(params.get("offset", 0))  # 1개씩 페이지를 나눠 페이지 넘기기도 확인
            nxt = {"offset": str(start + 1)} if start + 1 < len(items) else None
            return {"data": items[start:start + 1], "next_page": nxt}
        if method == "POST" and path == "/tasks/T1/subtasks":
            made = {"gid": "NEW", "permalink_url": "u-new", **data}
            self.subs["T1"].append(made)
            return {"data": made}
        if method == "POST" and path.endswith("/setParent"):
            return {"data": {}}
        if method == "PUT":
            return {"data": {}}
        if method == "GET" and path == "/tasks/S1":
            return {"data": {"name": "[26.12.07]기존 기록", "parent": {"name": "기술 지원"}}}
        if method == "GET" and path == "/tasks/T1":
            return {"data": {"name": "기술 지원", "parent": None}}
        if method == "DELETE":
            return {"data": {}}
        raise AssertionError(f"예상 못 한 호출 {method} {path}")


@pytest.fixture
def fake(monkeypatch):
    f = FakeAsana()
    monkeypatch.setattr(A, "api", f)
    monkeypatch.setattr(A, "load_targets", lambda: CONFIG)
    return f


def run(*argv):
    A.main(list(argv))


def writes(fake):
    return [c for c in fake.calls if c[0] != "GET"]


def test_title_format():
    d = datetime.date(2026, 12, 8)
    assert A.title_of(d, "  AI챗봇 질문 분류 오류 개선,  알리미 필터 ") == "[26.12.08]AI챗봇 질문 분류 오류 개선, 알리미 필터"
    assert A.title_of(d, "[26.12.01] 이미 붙인 날짜") == "[26.12.08]이미 붙인 날짜"


def test_resolves_task_in_named_section_only(fake):
    assert A.resolve(CONFIG["targets"]["공주"], CONFIG) == "T1"  # 기술지원_Cloud의 '기술 지원'(T2)이 아니라


def test_add_preview_does_not_write(fake, capsys):
    run("add", "공주교대", "서비스 점검", "--date", "2026-12-08")
    out = capsys.readouterr().out
    assert "[26.12.08]서비스 점검" in out and "미리보기" in out and not writes(fake)


def test_add_with_yes_creates_subtask(fake, capsys):
    run("add", "공주", "서비스 점검", "--date", "2026-12-08", "--yes")
    assert writes(fake) == [("POST", "/tasks/T1/subtasks",
                             {"name": "[26.12.08]서비스 점검", "due_on": "2026-12-08", "assignee": "ME"}),
                            # 맨 위가 아니라 기존 마지막 기록(S1) 아래로
                            ("POST", "/tasks/NEW/setParent", {"parent": "T1", "insert_after": "S1"})]
    assert "u-new" in capsys.readouterr().out


def test_add_same_day_stops(fake, capsys):
    with pytest.raises(SystemExit) as e:
        run("add", "공주", "또 다른 일", "--date", "2026-12-07", "--yes")
    assert e.value.code == 3 and not writes(fake) and "[26.12.07]기존 기록" in capsys.readouterr().out


def test_append(fake, capsys):
    run("append", "공주", "추가한 일", "--date", "2026-12-07", "--yes")
    assert writes(fake) == [("PUT", "/tasks/S1", {"name": "[26.12.07]기존 기록, 추가한 일"})]


def test_list_reads_all_pages(fake, capsys):
    fake.subs["T1"] += [{"gid": f"S{i}", "name": f"[26.12.0{i}]기록{i}", "due_on": None} for i in (8, 9)]
    run("list", "공주", "--limit", "5")
    out = capsys.readouterr().out
    assert "기존 기록" in out and "기록9" in out


def test_delete_only_subtasks(fake, capsys):
    run("delete", "S1", "--yes")
    assert writes(fake) == [("DELETE", "/tasks/S1", None)]
    with pytest.raises(SystemExit):
        run("delete", "T1", "--yes")  # 상위 작업은 지우지 않는다


def test_unknown_target(fake):
    with pytest.raises(SystemExit):
        run("list", "없는대상")


def test_missing_token(monkeypatch, tmp_path):
    monkeypatch.delenv("ASANA_TOKEN", raising=False)
    monkeypatch.setattr(A, "SKILL_DIR", tmp_path / "skill")
    monkeypatch.setattr(A, "HOME_DIR", tmp_path / "home")
    with pytest.raises(SystemExit) as e:
        A.token()
    assert ".env" in str(e.value)
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / ".env").write_text("ASANA_TOKEN='abc'\n", encoding="utf-8")
    assert A.token() == "abc"  # 공용 폴더
    (tmp_path / "skill").mkdir()
    (tmp_path / "skill" / ".env").write_text("ASANA_TOKEN=xyz\n", encoding="utf-8")
    assert A.token() == "xyz"  # 스킬 폴더가 먼저
