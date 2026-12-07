"""PDF 추출 다른 방식 (config.PDF_EXTRACTOR) -> pdf.py와 같은 페이지 dict

- pymupdf: pymupdf4llm으로 쪽마다 마크다운 (제목 #, 표 |...|). 빠르다. PyMuPDF는 AGPL 라이선스
- docling: Docling 레이아웃 모델로 쪽마다 마크다운. 표·읽기 순서에 강하지만 무겁다 (torch, 첫 실행 때 모델 다운로드)

공통
- 쪽 하나 = markdown 블록 하나 -> 청킹이 표는 행 단위(헤더 반복), 나머지는 본문 분할 방식으로 자른다
- 글자가 거의 없는 쪽은 쪽 전체를 이미지 대상(needs_vision)으로 표시 -> rag.ocr·rag.figures가 그대로 처리
- 여백(머리말·꼬리말) 제거·2단 감지·표 각주 붙이기는 plumber(pdf.py)만 한다 -> 미리보기로 확인

새 방식 추가: (path, skip) -> (전체 쪽수, 페이지 dict) 반복 함수를 만들고 extract/__init__.py의 PDF_EXTRACTORS에 등록
"""

from rag.extract.pdf import image_block

MIN_CHARS = 20  # 이보다 글자가 적은 쪽은 스캔으로 보고 OCR 대상으로


def markdown_page(page_no, text, width, height):
    text = text.strip()
    if len(text) >= MIN_CHARS:
        return {"page_no": page_no, "page_type": "text", "columns": 1, "char_count": len(text),
                "blocks": [{"content_type": "markdown", "text": text, "block_id": f"page-{page_no}-block-0"}]}
    block = image_block(f"page-{page_no}-image-full", [0, 0, round(width, 1), round(height, 1)], 1.0,
                        full_page_reason="no_text", block_id=f"page-{page_no}-block-0")
    return {"page_no": page_no, "page_type": "scan", "columns": 1, "char_count": len(text), "blocks": [block]}


def pymupdf_file(path, skip):
    import pymupdf
    import pymupdf4llm
    with pymupdf.open(path) as doc:
        sizes = [(p.rect.width, p.rect.height) for p in doc]
    todo = [i for i in range(len(sizes)) if i + 1 not in skip]
    if not todo:
        return
    for chunk in pymupdf4llm.to_markdown(str(path), pages=todo, page_chunks=True, show_progress=False):
        n = chunk["metadata"]["page_number"]
        yield len(sizes), markdown_page(n, chunk["text"], *sizes[n - 1])


_converter = None


def docling_file(path, skip):
    global _converter
    if _converter is None:  # 모델 로딩이 느려서 프로세스마다 한 번만
        from docling.document_converter import DocumentConverter
        _converter = DocumentConverter()
    doc = _converter.convert(str(path)).document
    total = doc.num_pages()
    for n in range(1, total + 1):
        if n not in skip:
            size = doc.pages[n].size
            yield total, markdown_page(n, doc.export_to_markdown(page_no=n), size.width, size.height)
