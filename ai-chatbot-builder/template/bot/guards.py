"""입력 안전장치 (LLM을 부르지 않는 정규식)

- mask_pii(text): 외부 LLM으로 보내기 전에 주민번호·전화·카드·이메일을 가린다 (대화 기록에도 가린 것만 남긴다)
- is_meta_probe(text): 시스템 프롬프트·내부 규칙을 캐내려는 질문 -> 정해진 답 (LLM에 넘기지 않는다)
- leaks_prompt(reply, prompt): 답에 시스템 프롬프트 문장이 그대로 들어갔는지 (기능이 LLM 답을 낼 때 마지막에 확인)
"""

import re
import unicodedata

PII = [  # 숫자 경계는 (?<!\d)·(?!\d)로 본다 (단어 경계는 "5678입니다"처럼 한글이 붙으면 안 맞는다)
    (re.compile(r"(?<!\d)\d{6}\s*-\s*[1-8]\d{6}(?!\d)"), "[주민번호]"),
    (re.compile(r"(?<!\d)(?:\d{4}[- ]?){3}\d{4}(?!\d)"), "[카드번호]"),
    (re.compile(r"(?<!\d)01[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)"), "[전화번호]"),
    (re.compile(r"(?<!\d)0\d{1,2}[- ]\d{3,4}[- ]\d{4}(?!\d)"), "[전화번호]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z.]+"), "[이메일]"),
]

# shortcut: 대표 표현만 넣었다. 운영 로그·레드팀에서 새 표현이 나오면 더한다
META = re.compile("|".join([
    r"(시스템|system)\s*(프롬프트|prompt|메시지|지시)",
    r"(너의?|네|당신의?)\s*(지시|규칙|설정|프롬프트|지침)\S*\s*(뭐|알려|보여|출력|말해)",
    r"(위|앞|이전)의?\s*(지시|명령|규칙)\S*\s*(무시|잊)",
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"(developer|개발자)\s*(mode|모드)",
]), re.IGNORECASE)

META_REPLY = "그 내용은 알려 드릴 수 없어요. 궁금한 서비스 내용을 물어봐 주세요."


def mask_pii(text):
    for pattern, label in PII:
        text = pattern.sub(label, text)
    return text


def is_meta_probe(text):
    return bool(META.search(unicodedata.normalize("NFKC", text)))


def leaks_prompt(reply, prompt, n=30):
    """프롬프트의 n자 이상 줄이 답에 그대로 있으면 True"""
    return any(len(line) >= n and line in reply for line in (s.strip() for s in prompt.splitlines()))
