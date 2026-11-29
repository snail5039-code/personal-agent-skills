"""월간보고 hwpx · 주간보고/관리대장 xlsx 를 지난달 파일 기준으로 고치는 도구.

    python office_tool.py dump  <파일.hwpx|.xlsx>
    python office_tool.py hwpx-replace <in.hwpx> <out.hwpx> <pairs.json>   # [["옛 글","새 글"], ...]
    python office_tool.py hwpx-rows    <in.hwpx> <out.hwpx> <rows.json>    # {"match":"표 안 글","header":1,"rows":[["칸1","칸2"],...]}
    python office_tool.py xlsx-rows    <in.xlsx> <out.xlsx> <rows.json>    # {"sheet":"문제 관리대장","header_row":3,"rows":[{"A":"P...","D":"..."}]}

hwpx-rows 는 표의 데이터 행을 rows 로 통째로 바꾼다(첫 데이터 행을 서식 틀로 복제). 칸 안의 줄바꿈("\n")은 문단으로 나눈다.
xlsx-rows 는 header_row 아래 데이터를 rows 로 바꾼다(첫 데이터 행 서식 복제). "YYYY-MM-DD" 값은 날짜로 넣는다.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
import sys
import zipfile
from xml.sax.saxutils import escape

SECTION = "Contents/section0.xml"


# ── hwpx ─────────────────────────────────────────────────────────────
def _read_hwpx(path: str) -> str:
    return zipfile.ZipFile(path).read(SECTION).decode("utf-8")


def _write_hwpx(src: str, dst: str, xml: str) -> None:
    zin = zipfile.ZipFile(src)
    with zipfile.ZipFile(dst, "w") as zout:
        for info in zin.infolist():  # mimetype 이 맨 앞·무압축이어야 한글이 연다 — 원본 순서·압축 방식 그대로
            data = xml.encode("utf-8") if info.filename == SECTION else zin.read(info.filename)
            zout.writestr(info, data, compress_type=info.compress_type)


def _texts(fragment: str) -> str:
    return "".join(re.findall(r"<hp:t>([^<]*)</hp:t>", fragment))


def _tables(xml: str) -> list[tuple[int, int]]:
    """최상위 표의 (시작, 끝) 위치. 표 안의 표는 바깥 표에 포함된다."""
    spans, depth, start = [], 0, 0
    for m in re.finditer(r"<hp:tbl\b|</hp:tbl>", xml):
        if m.group().startswith("<hp:tbl"):
            if depth == 0:
                start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                spans.append((start, m.end()))
    return spans


def _rows(tbl: str) -> list[str]:
    return re.findall(r"<hp:tr>.*?</hp:tr>", tbl, flags=re.S)


def _cells(tr: str) -> list[str]:
    return re.findall(r"<hp:tc\b.*?</hp:tc>", tr, flags=re.S)


def _fill_cell(tc: str, text: str) -> str:
    """칸의 첫 문단을 틀로 줄마다 문단을 만든다. 줄 배치 정보(linesegarray)는 한글이 열 때 다시 계산한다."""
    paras = re.findall(r"<hp:p\b.*?</hp:p>", tc, flags=re.S)
    tmpl = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", paras[0], flags=re.S)
    run = re.sub(r"\s*/>$", ">", re.search(r"<hp:run\b[^>]*>", tmpl).group())  # 빈 칸은 <hp:run .../> 로 닫혀 있다
    new_ps = []
    for line in str(text).split("\n"):
        body = f"{run}<hp:t>{escape(line)}</hp:t></hp:run>" if line else f"{run}</hp:run>"
        new_ps.append(re.sub(r"<hp:run\b(?:[^>]*/>|.*</hp:run>)", lambda _: body, tmpl, count=1, flags=re.S))
    first, last = tc.find(paras[0]), tc.rfind(paras[-1]) + len(paras[-1])
    return tc[:first] + "".join(new_ps) + tc[last:]


def hwpx_rows(src: str, dst: str, spec: dict) -> None:
    xml = _read_hwpx(src)
    for s, e in _tables(xml):
        tbl = xml[s:e]
        if spec["match"] in _texts(tbl):
            break
    else:
        raise SystemExit(f"표를 못 찾음: {spec['match']!r}")
    rows = _rows(tbl)
    header = int(spec.get("header", 1))
    tmpl = rows[header]
    if len(_cells(tmpl)) != max(len(r) for r in spec["rows"]):
        raise SystemExit(f"칸 수가 다름: 표 {len(_cells(tmpl))}칸, 입력 {max(len(r) for r in spec['rows'])}칸")
    new_rows = []
    for i, values in enumerate(spec["rows"]):
        tr = tmpl
        for tc, value in zip(_cells(tmpl), values):
            tr = tr.replace(tc, _fill_cell(tc, value), 1)
        new_rows.append(re.sub(r'rowAddr="\d+"', f'rowAddr="{header + i}"', tr))
    body_start = tbl.find(rows[header])
    body_end = tbl.rfind(rows[-1]) + len(rows[-1])
    new_tbl = tbl[:body_start] + "".join(new_rows) + tbl[body_end:]
    new_tbl = re.sub(r'rowCnt="\d+"', f'rowCnt="{header + len(new_rows)}"', new_tbl, count=1)
    _write_hwpx(src, dst, xml[:s] + new_tbl + xml[e:])


def hwpx_replace(src: str, dst: str, pairs: list[list[str]]) -> None:
    xml = _read_hwpx(src)
    for old, new in pairs:
        n = xml.count(f"<hp:t>{escape(old)}</hp:t>")
        if n != 1:  # 한 문단이 여러 run 으로 쪼개져 있으면 못 찾는다 → dump 로 실제 조각을 보고 다시 지정
            raise SystemExit(f"{n}곳에서 찾음(1곳이어야 함): {old[:40]!r}")
        xml = xml.replace(f"<hp:t>{escape(old)}</hp:t>", f"<hp:t>{escape(new)}</hp:t>")
    _write_hwpx(src, dst, xml)


def dump_hwpx(path: str) -> None:
    xml = _read_hwpx(path)
    for n, (s, e) in enumerate(_tables(xml)):
        print(f"\n## 표 {n}")
        for r, tr in enumerate(_rows(xml[s:e])):
            print(f"  [{r}] " + " | ".join(_texts(tc) for tc in _cells(tr)))
    print("\n## 표 밖 문단")
    outside = re.sub(r"<hp:tbl\b.*?</hp:tbl>", "", xml, flags=re.S)
    for p in re.findall(r"<hp:p\b.*?</hp:p>", outside, flags=re.S):
        if _texts(p).strip():
            print("  " + _texts(p))


# ── xlsx ─────────────────────────────────────────────────────────────
def _value(v):
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return dt.datetime.fromisoformat(v)
    return v


def xlsx_rows(src: str, dst: str, spec: dict) -> None:
    import openpyxl

    wb = openpyxl.load_workbook(src)
    ws = wb[spec["sheet"]]
    first = int(spec["header_row"]) + 1
    styles = {c.column: (copy.copy(c._style), c.number_format) for c in ws[first]}
    height = ws.row_dimensions[first].height
    if ws.max_row >= first:
        ws.delete_rows(first, ws.max_row - first + 1)
    for i, row in enumerate(spec["rows"]):
        r = first + i
        for col, (style, fmt) in styles.items():
            cell = ws.cell(r, col)
            cell._style, cell.number_format = copy.copy(style), fmt
        for letter, v in row.items():
            ws[f"{letter}{r}"] = _value(v)
        ws.row_dimensions[r].height = height
    wb.save(dst)


def dump_xlsx(path: str) -> None:
    import openpyxl

    for ws in openpyxl.load_workbook(path):
        print(f"\n## {ws.title} ({ws.dimensions})")
        for row in ws.iter_rows():
            vals = [f"{c.coordinate}={c.value!r}"[:160] for c in row if c.value not in (None, "")]
            if vals:
                print("  " + "  ".join(vals))


def main(argv: list[str]) -> None:
    cmd, *args = argv
    if cmd == "dump":
        (dump_hwpx if args[0].endswith(".hwpx") else dump_xlsx)(args[0])
        return
    src, dst, spec_path = args
    spec = json.load(open(spec_path, encoding="utf-8"))
    {"hwpx-replace": hwpx_replace, "hwpx-rows": hwpx_rows, "xlsx-rows": xlsx_rows}[cmd](src, dst, spec)
    print(f"저장: {dst}")


if __name__ == "__main__":
    main(sys.argv[1:])
