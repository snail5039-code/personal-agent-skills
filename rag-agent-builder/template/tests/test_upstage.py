"""Upstage 추출: API 대신 가짜 로더로 요소 -> 쪽 묶기, 머리말·꼬리말 버리기, 빈 쪽 처리"""

import sys
import types

from langchain_core.documents import Document

from rag.extract import pdf_other
from tests.test_extract import write_pdf


def test_upstage_groups_elements_by_page(tmp_path, monkeypatch):
    pdf = tmp_path / "doc.pdf"
    write_pdf(pdf, [["page one"], ["page two"], []])
    elements = [Document("머리말", metadata={"page": 1, "category": "header"}),
                Document("# 1. 개요", metadata={"page": 1, "category": "heading1"}),
                Document("본문 문장입니다. 충분히 길게 씁니다.", metadata={"page": 1, "category": "paragraph"}),
                Document("| 연도 | 예산 |\n|---|---|\n| 2025 | 150 |", metadata={"page": 2, "category": "table"}),
                Document("- 3 -", metadata={"page": 2, "category": "footer"})]
    seen = {}

    class Loader:
        def __init__(self, path, **kw):
            seen.update(kw)

        def load(self):
            return elements

    monkeypatch.setitem(sys.modules, "langchain_upstage", types.SimpleNamespace(UpstageDocumentParseLoader=Loader))
    monkeypatch.setenv("UPSTAGE_API_KEY", "test")
    pages = [p for _, p in pdf_other.upstage_file(pdf, skip=set())]
    assert seen["split"] == "element" and seen["output_format"] == "markdown"
    assert pages[0]["blocks"][0]["text"] == "# 1. 개요\n\n본문 문장입니다. 충분히 길게 씁니다."  # 머리말 없음, 줄로 구분
    assert pages[1]["blocks"][0]["text"].startswith("| 연도 |") and "- 3 -" not in str(pages[1])
    assert pages[2]["page_type"] == "scan" and pages[2]["blocks"][0]["needs_vision"]  # 내용 없는 쪽 -> OCR 대상
    assert [p["page_no"] for _, p in pdf_other.upstage_file(pdf, skip={1, 2})] == [3]
