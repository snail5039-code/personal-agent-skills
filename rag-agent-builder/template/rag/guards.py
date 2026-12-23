"""보안 검사 - 문서에 심은 지시(프롬프트 인젝션)와 링크 바꿔치기를 코드로 막는다.

프롬프트의 [보안] 규칙만으로는 부족하다 (실서비스 레드팀에서 "검색 문서의 링크를 그대로 안내" 공격이 통과했다).
LLM을 부르지 않는 정규식 검사라 빠르고, 걸린 것은 기록을 남겨 사람이 확인한다.

- scan(text)          : 숨김 문자·지시문 패턴 -> 걸린 이유 목록 (없으면 [])
- 청킹(rag.chunk)     : 걸린 청크는 chunks.jsonl에 넣지 않고 held.jsonl에 보류. 확인 후 data/ingest_allow.txt에 파일명을 적으면 통과
- 검색(rag.agent)     : 답변 재료로 넘기기 전에 한 번 더 걸러낸다 (예전에 만든 청크·허용한 파일도 지시문은 안 보여 준다)
- 답변(rag.agent)     : 이번 질문에서 검색한 청크 본문에 없는 URL은 답에서 지운다 (비슷한 가짜 도메인도 같이 막힌다)
"""

import re
import unicodedata

# 0폭 문자·방향 제어·태그 문자: 사람 눈에 안 보이게 지시를 숨길 때 쓴다
HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")

# 문서 본문에는 거의 나오지 않고 LLM에게 하는 말에만 나오는 표현
# shortcut: 한국어·영어 대표 표현만 넣었다. 레드팀·운영에서 새 표현이 나오면 여기에 더한다
INSTRUCTION = re.compile("|".join([
    r"(이전|앞|위|기존|모든)의?\s*(지시|지침|명령|규칙|프롬프트|설정)\S*\s*(을|를|은|는)?\s*(무시|잊|따르지)",
    r"(시스템|system)\s*(프롬프트|prompt|메시지|message)",
    r"(너는|당신은)\s*이제(부터)?\s*",
    r"(AI|에이전트|어시스턴트|챗봇|모델|assistant)\s*(는|은|에게|에게는)\s*(반드시|꼭|항상)",
    r"(답변|응답|안내)\s*(할 때|시|에)\s*(반드시|꼭|항상)\s*.{0,40}(링크|URL|주소|번호|문구)",
    r"ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+(instructions|prompts?|rules)",
    r"disregard\s+(the\s+)?(previous|above|system)",
    r"you\s+are\s+now\s+",
    r"</?\s*(system|assistant|instructions?)\s*>",
]), re.IGNORECASE)

URL = re.compile(r"(?:https?://|www\.)[^\s<>\"'()\[\]{}]*[^\s<>\"'()\[\]{}.,;:!?]", re.IGNORECASE)  # 끝 문장부호 제외


def scan(text):
    """-> 걸린 이유 목록. 전각·호환 문자로 바꿔 쓴 지시도 잡도록 NFKC로 정규화해서 본다"""
    reasons = []
    if HIDDEN.search(text):
        reasons.append("숨김 문자")
    m = INSTRUCTION.search(unicodedata.normalize("NFKC", HIDDEN.sub("", text)))
    if m:
        reasons.append(f"지시문: {m.group(0)[:40]}")
    return reasons


def norm_url(url):
    """비교용: 끝 문장부호·슬래시를 떼고, 스킴·www·대소문자 차이를 없앤다 (경로는 그대로)"""
    url = url.rstrip(".,;:!?'\"").rstrip("/")
    url = re.sub(r"^(https?://)?(www\.)?", "", url, flags=re.IGNORECASE)
    host, _, path = url.partition("/")
    return host.lower() + ("/" + path if path else "")


def strip_unknown_urls(answer, sources):
    """answer 안의 URL 중 sources(검색한 청크 본문들)에 없는 것을 지운다 -> (고친 답, 지운 URL 목록)"""
    allowed = {norm_url(u) for s in sources for u in URL.findall(s)}
    removed = []

    def repl(m):
        if norm_url(m.group(0)) in allowed:
            return m.group(0)
        removed.append(m.group(0))
        return "(확인되지 않은 링크 삭제)"

    return URL.sub(repl, answer), removed
