"""청킹: 본문 분할 방식 5개, 표 규칙, 설정 이름, 문서 메타데이터"""

import types

import pytest

from rag import chunk as C
from rag import common, config


def test_config_names():
    assert config.config_name(500, 60, "recursive", "plumber") == "base_500_60"
    assert config.config_name(300, 50, "sentence", "plumber") == "sentence_300_50"
    assert config.config_name(500, 60, "recursive", "docling") == "docling-base_500_60"


def test_recursive_is_unchanged():
    text = "가나다라마바사. " * 200
    assert C.split_recursive(text, 500, 60) == C.splitter(500, 60).split_text(text)


def test_sentences_join_broken_lines():
    s = C.sentences("지원금은 월 20만원이\n다. 신청은 주민센터에서 한다. 소득 기준은 60% 이하입니다.")
    assert len(s) == 3 and s[0].endswith("다.")


def test_pack_size_overlap_and_long_units():
    sents = [f"문장{i}은 이런 내용이다." for i in range(30)]
    parts = C.pack(sents, 60, 20)
    assert all(len(p) <= 60 for p in parts) and all(any(x in p for p in parts) for x in sents)
    assert parts[1].split(" ")[0] in parts[0]  # 앞 조각 끝 문장으로 시작
    long = C.pack(["짧다.", "가" * 150, "끝."], 60, 10)
    assert all(len(p) <= 60 for p in long) and long[0] == "짧다." and long[-1].endswith("끝.")


def test_semantic_splits_on_topic_change(monkeypatch):
    fake = types.SimpleNamespace(embed_documents=lambda xs: [[1, 0] if "세금" in x else [0, 1] for x in xs])
    monkeypatch.setattr(C, "_embedder", fake)
    t = " ".join([f"세금 납부 안내 {i}번이다." for i in range(5)] + [f"도서관 이용 안내 {i}번이다." for i in range(5)])
    sem = C.split_semantic(t, 500, 60)
    assert len(sem) == 2 and "도서관" not in sem[0] and "세금" not in sem[1]


def test_paragraph():
    block = ("첫 문단의 첫 줄은 이렇게 길게 이어지는 문장으로 되어 있습니다 그리고\n"
             "둘째 줄도 길게 이어지는 문장으로 되어 있어서 문단이 계속됩니다 그래서\n"
             "짧게 끝난다.\n"
             "둘째 문단의 첫 줄도 이렇게 길게 이어지는 문장으로 되어 있습니다 그리고\n"
             "끝.")
    two = C.split_paragraphs(block)
    assert len(two) == 2 and two[0].endswith("짧게 끝난다.") and two[1].startswith("둘째 문단")
    assert C.split_paragraph(block, 200, 0) == ["\n".join(two)]
    docx = "\n\n".join(f"{i}번째 문단은 한 줄짜리 문단입니다." for i in range(6))
    p = C.split_paragraph(docx, 60, 0)
    assert all(len(x) <= 60 for x in p) and all(f"{i}번째" in "".join(p) for i in range(6))


def test_heading():
    doc = ("제1조(목적) 이 규칙은 청년 지원에 관한 사항을 정한다.\n"
           "제2조(대상)\n만 19세 이상 34세 이하 청년으로 한다.\n"
           "1. 신청 방법\n" + "주민센터에 방문하여 신청서를 제출한다. " * 12 + "\n"
           "가. 서류\n신분증")
    h = C.split_heading(doc, 150, 0)
    assert all(len(x) <= 150 for x in h)
    long_parts = [x for x in h if "주민센터" in x]
    assert len(long_parts) >= 2 and all(x.startswith("1. 신청 방법\n") for x in long_parts)  # 조각마다 제목
    assert any("가. 서류\n신분증" in x for x in h)                                              # 짧은 절도 남는다
    assert C.is_heading("## 개요") and C.is_heading("제3조 (정의)") and not C.is_heading("1.5배 증가했다")


@pytest.mark.parametrize("method", ["recursive", "sentence", "paragraph", "heading"])
def test_table_rule_same_for_every_method(method):
    page = {"page_type": "text", "blocks": [
        {"content_type": "text", "text": "첫째 문장이다. 둘째 문장이다. " * 30},
        {"content_type": "table", "table_id": "t1", "headers": ["a", "b"], "rows": [[1, 2], [3, 4]]},
        {"content_type": "markdown", "text": "| 연도 | 예산 |\n|---|---|\n| 2025 | 150 |"}]}
    out = C.chunk_page(page, False, 200, 30, frozenset(), method)
    assert [m["method"] for _, ct, m in out if ct == "table"] == ["table_rows", "markdown"]
    assert {m["method"] for _, ct, m in out if ct == "text"} == {f"{method}_200_30"}
    assert all(len(t) <= 200 for t, *_ in out)


def test_unknown_method():
    with pytest.raises(SystemExit):
        C.build(500, 60, "없는방식")


def test_doc_meta(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DOC_META", tmp_path / "doc_meta.csv")
    assert common.load_doc_meta() == {}
    (tmp_path / "doc_meta.csv").write_text("file_name,연도,종류\n보고서.pdf,2025,공고\n기타.pdf,,\n", encoding="utf-8")
    assert common.load_doc_meta() == {"보고서": {"연도": "2025", "종류": "공고"}, "기타": {}}
    (tmp_path / "doc_meta.csv").write_text("file_name,domain\n보고서.pdf,x\n", encoding="utf-8")
    with pytest.raises(SystemExit):  # 예약된 열 이름
        common.load_doc_meta()
