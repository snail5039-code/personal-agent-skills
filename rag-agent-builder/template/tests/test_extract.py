"""추출: 실제로 python -m rag.extract / rag.chunk를 임시 프로젝트에서 돌린다
- 이어서 실행, 바뀐 문서 다시 추출, 지운 문서 정리, PDF 추출 방식별 결과 폴더·청크 이름
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from rag.common import read_jsonl

ROOT = Path(__file__).resolve().parents[1]


def write_pdf(path, pages):
    """글자만 있는 아주 작은 PDF (Helvetica, ASCII). pages: 쪽마다 줄 목록"""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        stream = "BT /F1 12 Tf 72 700 Td 16 TL " + " ".join(f"({line}) Tj T*" for line in lines) + " ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 3 0 R >> >> /Contents {len(objs)} 0 R >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    path.write_bytes(out)


@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "proj"
    shutil.copytree(ROOT / "rag", proj / "rag", ignore=shutil.ignore_patterns("__pycache__"))
    (proj / "data" / "test").mkdir(parents=True)
    return proj


def run(proj, *args, extractor="plumber"):
    env = {**os.environ, "PDF_EXTRACTOR": extractor, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", *args], cwd=proj, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-3000:]
    return r.stdout


def jsonl(proj, name, extractor="plumber"):
    out = "extracted" if extractor == "plumber" else f"extracted_{extractor}"
    return proj / "output" / out / "jsonl" / "test" / f"{name}.jsonl"


def test_resume_change_and_delete(project):
    doc = project / "data" / "test" / "guide.md"
    doc.write_text("# 안내\n\n지원금은 월 20만원입니다.\n", encoding="utf-8")
    (project / "data" / "test" / "keep.txt").write_text("남는 문서입니다. 내용이 충분히 깁니다.", encoding="utf-8")
    run(project, "rag.extract", "--workers", "1")
    assert "20만원" in str(read_jsonl(jsonl(project, "guide.md")))

    assert "새로 추출 0" in run(project, "rag.extract", "--workers", "1")  # 그대로면 이어서 (다시 안 함)

    doc.write_text("# 안내\n\n지원금은 월 30만원으로 바뀌었습니다.\n", encoding="utf-8")
    run(project, "rag.extract", "--workers", "1")
    pages = read_jsonl(jsonl(project, "guide.md"))
    assert "30만원" in str(pages) and "20만원" not in str(pages)  # 내용이 바뀌면 다시 추출

    doc.unlink()
    out = run(project, "rag.extract", "--workers", "1")
    assert "[삭제]" in out and not jsonl(project, "guide.md").exists() and jsonl(project, "keep.txt").exists()

    run(project, "rag.chunk")
    chunks = read_jsonl(project / "output" / "chunks" / "base_500_60" / "chunks.jsonl")
    assert chunks and all(c["metadata"]["file_name"] == "keep.txt" for c in chunks)  # 지운 문서는 청크에서도 빠진다


def test_only_does_not_delete_others(project):
    (project / "data" / "test" / "a.txt").write_text("첫 문서입니다. 내용이 충분히 깁니다.", encoding="utf-8")
    (project / "data" / "test" / "b.txt").write_text("둘째 문서입니다. 내용이 충분히 깁니다.", encoding="utf-8")
    run(project, "rag.extract", "--workers", "1")
    run(project, "rag.extract", "--workers", "1", "--only", "a.txt")
    assert jsonl(project, "b.txt").exists()


def test_doc_meta_reaches_chunks(project):
    (project / "data" / "test" / "a.txt").write_text("첫 문서입니다. 내용이 충분히 깁니다.", encoding="utf-8")
    (project / "data" / "doc_meta.csv").write_text("file_name,연도\na.txt,2025\n", encoding="utf-8")
    run(project, "rag.extract", "--workers", "1")
    run(project, "rag.chunk")
    chunks = read_jsonl(project / "output" / "chunks" / "base_500_60" / "chunks.jsonl")
    assert chunks[0]["metadata"]["연도"] == "2025"


@pytest.mark.parametrize("extractor", ["plumber", "pymupdf"])
def test_pdf_extractors(project, extractor):
    if extractor == "pymupdf":
        pytest.importorskip("pymupdf4llm")
    write_pdf(project / "data" / "test" / "doc.pdf",
              [["Youth housing support is 200000 won per month.", "Apply at the community center."], []])
    out = run(project, "rag.extract", "--workers", "1", extractor=extractor)
    assert f"PDF 추출 방식: {extractor}" in out
    pages = read_jsonl(jsonl(project, "doc.pdf", extractor))
    assert [p["page_no"] for p in pages] == [1, 2] and "200000" in str(pages[0]["blocks"])
    assert pages[1]["page_type"] in ("scan", "empty")
    run(project, "rag.chunk", extractor=extractor)
    name = "base_500_60" if extractor == "plumber" else f"{extractor}-base_500_60"
    assert any("200000" in c["text"] for c in read_jsonl(project / "output" / "chunks" / name / "chunks.jsonl"))


def test_unknown_extractor(project):
    env = {**os.environ, "PDF_EXTRACTOR": "없는방식", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", "rag.extract"], cwd=project, env=env, capture_output=True, text=True,
                       encoding="utf-8")
    assert r.returncode != 0 and "없는 방식" in r.stderr + r.stdout
