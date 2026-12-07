"""검색기: 리랭커, 앞뒤 청크 합치기, 문서 조건(filters)·분야 보완 (Chroma·BM25 없이 가짜 검색으로)"""

import types

from rag.retriever import BM25Search, Retriever, chroma_where, conditions


def make(rows, hybrid=None, reranker=None, k=2, fetch_k=6, neighbors=0):
    r = Retriever.__new__(Retriever)
    r.rows, r.by_id = rows, {c["chunk_id"]: c for c in rows}
    r.k, r.fetch_k, r.neighbors, r.domain_fallback = k, fetch_k, neighbors, True
    r.domains = sorted({c.get("domain", "a") for c in rows})
    r.filter_values = {"연도": ["2024", "2025"]}
    r.reranker = reranker
    r.hybrid = hybrid or (lambda q, n, d=None, f=None: rows[:n])
    return r


def rows(n):
    return [{"chunk_id": f"x/f.pdf/p001/c{i:02d}", "text": "a" * (i + 1), "domain": "a"} for i in range(n)]


def by_length():
    return types.SimpleNamespace(predict=lambda pairs: [len(t) for _, t in pairs])  # 긴 글일수록 높은 점수


def test_rerank_takes_fetch_k_and_keeps_k():
    asked = []
    r = make(rows(6), hybrid=lambda q, n, d=None, f=None: asked.append(n) or rows(6)[:n], reranker=by_length())
    hits = r.search("q")
    assert asked == [6] and [h["text"] for h in hits] == ["a" * 6, "a" * 5] and hits[0]["rerank_score"] == 6.0
    asked.clear()
    assert len(r.search("q", rerank=False)) == 2 and asked == [2]  # 끄면 예전 그대로


def test_rerank_score_survives_neighbor_merge():
    r = make(rows(6), reranker=by_length(), neighbors=1)
    hits = r.search("q")
    assert hits[0]["rerank_score"] == 6.0 and hits[0]["chunk_ids"][-1] == "x/f.pdf/p001/c05"


def test_filters_narrow_then_mix_with_all():
    asked = []
    r = make(rows(4), hybrid=lambda q, n, d=None, f=None: asked.append((d, f)) or rows(4)[:n])
    r.search("q", filters={"연도": 2025, "없는열": "x"})
    assert asked == [(None, {"연도": "2025"}), (None, None)]  # 모르는 열은 버리고, 전체 결과와 섞는다
    asked.clear()
    r.search("q", filters={"연도": "1999"})                    # 없는 값이면 조건 없이
    assert asked == [(None, {})]


def test_chroma_where():
    assert chroma_where(conditions()) is None
    assert chroma_where(conditions("a")) == {"domain": "a"}
    assert chroma_where(conditions("a", {"연도": "2025"})) == {"$and": [{"domain": "a"}, {"연도": "2025"}]}


def test_bm25_where():
    idx = BM25Search.__new__(BM25Search)
    idx.chunks = [{"chunk_id": "1", "domain": "a", "연도": "2025"}, {"chunk_id": "2", "domain": "a"}]
    idx.tokenize = lambda t: [t]
    idx.bm25 = types.SimpleNamespace(get_scores=lambda toks: [0.5, 1.0])
    assert [c["chunk_id"] for c in idx.search("q", 5, {"연도": "2025"})] == ["1"]
    assert [c["chunk_id"] for c in idx.search("q", 5)] == ["2", "1"]
