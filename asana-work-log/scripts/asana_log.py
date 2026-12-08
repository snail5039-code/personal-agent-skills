"""Asana 업무 기록: 대상 작업(예: '기술 지원')의 하위 작업으로 '[YY.MM.DD]한 일' 한 줄을 남긴다.

설정 (둘 다 git에 올리지 않는다). 스킬 폴더 -> ~/.asana-work-log/ 순서로 찾는다
(Claude·Codex처럼 스킬이 여러 곳에 설치돼 있으면 ~/.asana-work-log/에 한 번만 두면 된다)
- .env          ASANA_TOKEN=<개인 액세스 토큰>   (토큰 값은 이 스크립트가 출력하지 않는다)
- targets.json  기록할 곳 (targets.example.json 참고)

명령 (쓰는 명령은 --yes가 없으면 미리보기만 한다)
    python asana_log.py check                              토큰·대상 확인 (읽기만)
    python asana_log.py list <대상> [--limit 5]            최근 기록
    python asana_log.py add <대상> "한 일" [--date 2026-12-08] [--yes] [--force]
    python asana_log.py append <대상> "더한 일" [--date ...] [--yes]   같은 날 기록 뒤에 ", 더한 일"
    python asana_log.py delete <하위 작업 gid> [--yes]      (잘못 만든 기록 지우기)
"""

import argparse
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
HOME_DIR = Path.home() / ".asana-work-log"
API = "https://app.asana.com/api/1.0"
DATE_PREFIX = re.compile(r"^\[(\d{2})\.(\d{2})\.(\d{2})\]\s*")


# ---------------- Asana API ----------------

def config_file(name):
    """스킬 폴더 -> ~/.asana-work-log/ 순서로 처음 있는 파일 (없으면 None)"""
    return next((d / name for d in (SKILL_DIR, HOME_DIR) if (d / name).exists()), None)


def token():
    value = os.environ.get("ASANA_TOKEN", "")
    env = config_file(".env")
    if not value and env:
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, _, v = line.partition("=")
            if key.strip() == "ASANA_TOKEN":
                value = v.strip().strip("'\"")
    if not value:
        sys.exit(f"토큰이 없습니다. {HOME_DIR / '.env'} 파일에 ASANA_TOKEN=토큰 한 줄을 넣으세요.")
    return value


def api(method, path, params=None, data=None):
    """Asana REST 호출 -> 응답 JSON ({"data": ...}). 오류는 메시지만 보여 주고 멈춘다"""
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    body = json.dumps({"data": data}).encode() if data is not None else None
    headers = {"Authorization": f"Bearer {token()}", "Accept": "application/json"}
    if body:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            detail = "; ".join(x.get("message", "") for x in json.loads(e.read()).get("errors", []))
        except Exception:
            detail = e.reason
        hint = " (토큰이 틀렸거나 폐기됨)" if e.code == 401 else " (권한 없음)" if e.code == 403 else ""
        sys.exit(f"Asana API 오류 {e.code}{hint}: {method} {path} - {detail}")
    except urllib.error.URLError as e:
        sys.exit(f"Asana에 연결하지 못했습니다: {e.reason}")


def get_all(path, params):
    """페이지를 넘기며 목록 전체"""
    out, params = [], {**params, "limit": 100}
    while True:
        r = api("GET", path, params)
        out += r.get("data", [])
        nxt = r.get("next_page")
        if not nxt:
            return out
        params["offset"] = nxt["offset"]


# ---------------- 대상 찾기 ----------------

def load_targets():
    f = config_file("targets.json")
    if not f:
        sys.exit(f"{HOME_DIR / 'targets.json'}가 없습니다. targets.example.json을 복사해 프로젝트·섹션·작업 이름을 적으세요.")
    return json.loads(f.read_text(encoding="utf-8"))


def pick_target(name, config):
    for alias, t in config["targets"].items():
        if name in (alias, t["project"], *t.get("aliases", [])):
            return alias, t
    sys.exit(f"대상 {name!r}이 없습니다. 가능: {', '.join(config['targets'])}")


def only(items, name, what):
    found = [x for x in items if x["name"].strip() == name]
    if len(found) != 1:
        names = ", ".join(x["name"] for x in items[:20])
        sys.exit(f"{what} {name!r}을 {'찾지 못했습니다' if not found else '하나로 정하지 못했습니다'}. 있는 것: {names}")
    return found[0]


def workspace_of(config):
    if config.get("workspace"):
        return config["workspace"]
    spaces = api("GET", "/users/me", {"opt_fields": "workspaces.name"})["data"]["workspaces"]
    if len(spaces) != 1:
        sys.exit("워크스페이스가 여러 개입니다. targets.json에 \"workspace\": \"<gid>\"를 적으세요: "
                 + ", ".join(f"{w['name']}={w['gid']}" for w in spaces))
    return spaces[0]["gid"]


def resolve(t, config):
    """대상 설정 -> 기록을 다는 부모 작업 gid. targets.json에 task_gid가 있으면 그대로 쓴다"""
    if t.get("task_gid"):
        return t["task_gid"]
    projects = api("GET", f"/workspaces/{workspace_of(config)}/typeahead",
                   {"resource_type": "project", "query": t["project"], "count": 50})["data"]
    project = only(projects, t["project"], "프로젝트")
    tasks_from = project["gid"]
    if t.get("section"):
        section = only(get_all(f"/projects/{project['gid']}/sections", {"opt_fields": "name"}), t["section"], "섹션")
        tasks = get_all(f"/sections/{section['gid']}/tasks", {"opt_fields": "name"})
    else:
        tasks = get_all(f"/projects/{tasks_from}/tasks", {"opt_fields": "name"})
    return only(tasks, t["task"], "작업")["gid"]


def subtasks(parent):
    return get_all(f"/tasks/{parent}/subtasks", {"opt_fields": "name,due_on,completed,permalink_url"})


# ---------------- 기록 ----------------

def prefix(day):
    return f"[{day:%y.%m.%d}]"


def title_of(day, text):
    """'[YY.MM.DD]한 일' (앞에 이미 날짜를 붙였으면 떼고 다시 붙인다)"""
    text = DATE_PREFIX.sub("", " ".join(text.split()))
    if not text:
        sys.exit("기록할 내용이 비어 있습니다.")
    return prefix(day) + text


def same_day(items, day):
    return [s for s in items if (m := DATE_PREFIX.match(s["name"])) and "".join(m.groups()) == f"{day:%y%m%d}"]


def describe(alias, t):
    return f"{t['project']} > {t.get('section') or '-'} > {t['task']} ({alias})"


def cmd_check(args, config):
    me = api("GET", "/users/me", {"opt_fields": "name,email"})["data"]
    print(f"토큰 OK: {me['name']}")
    for alias, t in config["targets"].items():
        gid = resolve(t, config)
        items = subtasks(gid)
        print(f"- {describe(alias, t)}: 작업 gid {gid}, 기록 {len(items)}개"
              + ("" if t.get("task_gid") else f"  (빠르게 하려면 targets.json에 \"task_gid\": \"{gid}\")"))


def cmd_list(args, config):
    alias, t = pick_target(args.target, config)
    items = subtasks(resolve(t, config))
    print(describe(alias, t))
    for s in items[-args.limit:]:
        print(f"  {s['name']}  (마감 {s.get('due_on') or '-'}, gid {s['gid']})")


def cmd_add(args, config):
    alias, t = pick_target(args.target, config)
    parent = resolve(t, config)
    name = title_of(args.date, args.text)
    existing = subtasks(parent)  # 화면 순서 (위 -> 아래)
    dup = same_day(existing, args.date)
    if dup and not args.force:
        print("같은 날짜 기록이 이미 있습니다 (append로 이어 붙이거나 --force로 따로 만드세요):")
        for s in dup:
            print(f"  {s['name']}  (gid {s['gid']})")
        sys.exit(3)
    print(f"위치: {describe(alias, t)}\n제목: {name}\n마감일: {args.date}  담당자: 나")
    if not args.yes:
        return print("미리보기입니다. 등록하려면 --yes를 붙여 다시 실행하세요.")
    me = api("GET", "/users/me", {"opt_fields": "gid"})["data"]["gid"]
    made = api("POST", f"/tasks/{parent}/subtasks", {"opt_fields": "name,permalink_url"},
               {"name": name, "due_on": args.date.isoformat(), "assignee": me})["data"]
    if existing:  # Asana는 새 하위 작업을 맨 위에 넣는다 -> 기존 마지막 기록 바로 아래로 옮긴다
        api("POST", f"/tasks/{made['gid']}/setParent", data={"parent": parent, "insert_after": existing[-1]["gid"]})
    print(f"등록했습니다: {made['name']}\n{made.get('permalink_url', '')}\n(gid {made['gid']})")


def cmd_append(args, config):
    alias, t = pick_target(args.target, config)
    dup = same_day(subtasks(resolve(t, config)), args.date)
    if len(dup) != 1:
        sys.exit(f"{prefix(args.date)} 기록이 {len(dup)}개라 이어 붙일 곳을 정하지 못했습니다. add를 쓰거나 gid를 확인하세요.")
    old = dup[0]
    addition = DATE_PREFIX.sub("", " ".join(args.text.split()))
    name = f"{old['name'].rstrip(', ')}, {addition}"
    print(f"위치: {describe(alias, t)}\n전: {old['name']}\n후: {name}")
    if not args.yes:
        return print("미리보기입니다. 바꾸려면 --yes를 붙여 다시 실행하세요.")
    api("PUT", f"/tasks/{old['gid']}", data={"name": name})
    print(f"바꿨습니다: {old.get('permalink_url', old['gid'])}")


def cmd_delete(args, config):
    task = api("GET", f"/tasks/{args.gid}", {"opt_fields": "name,parent.name"})["data"]
    print(f"지울 기록: {task['name']}  (상위 작업: {(task.get('parent') or {}).get('name', '-')})")
    if not task.get("parent"):
        sys.exit("하위 작업이 아니라서 지우지 않습니다 (이 스킬은 자기가 만든 하위 기록만 지운다).")
    if not args.yes:
        return print("미리보기입니다. 지우려면 --yes를 붙여 다시 실행하세요.")
    api("DELETE", f"/tasks/{args.gid}")
    print("지웠습니다 (Asana 휴지통에서 되살릴 수 있다).")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Asana 업무 기록")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    p = sub.add_parser("list")
    p.add_argument("target")
    p.add_argument("--limit", type=int, default=5)
    for name in ("add", "append"):
        p = sub.add_parser(name)
        p.add_argument("target")
        p.add_argument("text")
        p.add_argument("--date", type=datetime.date.fromisoformat, default=datetime.date.today())
        p.add_argument("--yes", action="store_true", help="실제로 등록 (없으면 미리보기)")
        if name == "add":
            p.add_argument("--force", action="store_true", help="같은 날짜 기록이 있어도 따로 만든다")
    p = sub.add_parser("delete")
    p.add_argument("gid")
    p.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    config = load_targets() if args.cmd != "delete" else {}
    {"check": cmd_check, "list": cmd_list, "add": cmd_add, "append": cmd_append, "delete": cmd_delete}[args.cmd](args, config)


if __name__ == "__main__":
    main()
