"""실LLM 녹화 재생: 기능 일치율과 3초 초과 건수 (녹화는 scripts/record_understand.py, 여기서는 LLM을 부르지 않는다)"""

import json

import pytest

from scripts.record_understand import OUT, corpus_hash

MIN_ACCURACY = 0.9   # 기능 일치율 하한
SLOW_MS = 3000
MAX_SLOW_RATIO = 0.05


def load():
    if not OUT.exists():
        pytest.skip("녹화 없음: ALLOW_REAL_LLM=1 python -m scripts.record_understand")
    rec = json.loads(OUT.read_text(encoding="utf-8"))
    if rec["corpus"] != corpus_hash():
        pytest.skip("대화 모음이 바뀌었다: 다시 녹화한다")
    return rec["rows"]


def test_accuracy():
    rows = load()
    wrong = [f"{r['text']} ({r['active']}): {r['expect']} -> {r['got']}" for r in rows if r["got"] != r["expect"]]
    assert 1 - len(wrong) / len(rows) >= MIN_ACCURACY, "\n".join(wrong)


def test_latency():
    rows = load()
    slow = [f"{r['text']}: {r['ms']}ms" for r in rows if r["ms"] > SLOW_MS]
    assert len(slow) / len(rows) <= MAX_SLOW_RATIO, "\n".join(slow)
