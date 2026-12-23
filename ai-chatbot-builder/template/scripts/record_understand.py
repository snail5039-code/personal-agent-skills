"""실제 LLM으로 이해 단계를 녹화한다 -> tests/recorded/understand.json (tests/test_replay.py가 읽는다)

대화 모음(tests/corpus/understand.jsonl: text, active=진행 중 기능 또는 null, expect=맞는 기능)을
실제 모델로 한 줄씩 이해시키고 결과·걸린 시간을 저장한다. API 비용이 들어서 ALLOW_REAL_LLM=1일 때만 돈다.
프롬프트·기능 표·모델을 바꾸면 다시 녹화하고 pytest로 정확도·느린 건수를 본다.

실행 (프로젝트 폴더에서)
    ALLOW_REAL_LLM=1 python -m scripts.record_understand            # PowerShell: $env:ALLOW_REAL_LLM=1; python -m ...
"""

import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from bot import config
from bot.features import FEATURES
from bot.state import Session
from bot.understand import chat_model, make_understander

CORPUS = config.BASE_DIR / "tests" / "corpus" / "understand.jsonl"
OUT = config.BASE_DIR / "tests" / "recorded" / "understand.json"


def corpus_hash():
    return hashlib.sha1(CORPUS.read_bytes()).hexdigest()[:12]


def session_for(active):
    s = Session("record")
    if active:
        s.begin()
        s.set_active(active)
    return s


def main():
    if os.getenv("ALLOW_REAL_LLM") != "1":
        sys.exit("API 비용이 듭니다. ALLOW_REAL_LLM=1을 붙여 실행하세요.")
    rows = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines() if line.strip()]
    understand = make_understander(chat_model(), FEATURES)

    def one(row):
        got, ms = understand(session_for(row["active"]), row["text"])
        return {**row, "got": got.feature if got else None, "confidence": got.confidence if got else None, "ms": ms}

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(one, rows))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"corpus": corpus_hash(), "model": config.LLM_MODEL, "rows": results},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(r["got"] == r["expect"] for r in results)
    slow = sum(r["ms"] > 3000 for r in results)
    print(f"기능 일치 {ok}/{len(results)}, 3초 초과 {slow}건 -> {OUT}")
    for r in results:
        if r["got"] != r["expect"]:
            print(f"  틀림: {r['text']!r} (진행 중 {r['active']}) 기대 {r['expect']} -> {r['got']}")


if __name__ == "__main__":
    main()
