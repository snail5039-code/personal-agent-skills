"""4. 청킹: 추출 JSONL -> chunks.jsonl (청크는 페이지를 넘지 않는다 -> 출처 쪽이 정확)

콘텐츠 종류별 규칙
- text      : 일반 문서는 본문 분할 방식(--method, 기본 config.CHUNK_METHOD)으로
                recursive(길이 기준) / sentence(Kiwi 문장 단위로 size까지) / semantic(문장 임베딩 거리로 끊음)
                paragraph(문단 단위로 size까지) / heading(제목 줄로 절을 나누고 조각마다 제목 반복)
              문단 문서(2단 논문 등)는 방식과 상관없이 문단 단위 (긴 문단은 소제목을 반복하며 자름) -> is_paragraph_doc()
- markdown  : md·txt 원문. 표는 행 단위, 나머지는 본문 분할 방식 (content_type은 text로 저장)
- table     : 행 단위로 자르고 조각마다 헤더·각주 반복
- image_text: OCR/Gemini 텍스트. 안의 마크다운 표는 행 단위, 나머지는 길이 기준
- figure    : 그림 하나 = 한 청크, 길면 제목 줄을 반복하며 나눔
- 사진·로고("[이미지] ...")와 20자 미만 조각은 버린다

chunk_id = <분야>/<파일>/p<쪽 3자리>/c<순서 2자리>  (retriever가 앞뒤 청크를 찾을 때 이 형식을 쓴다)

새 분할 방식 추가: (text, size, overlap) -> [조각] 함수를 만들어 TEXT_SPLITTERS에 등록한다
결과 폴더·Chroma 컬렉션 이름 = config.config_name (recursive는 base_<size>_<overlap>, 나머지는 <방식>_<size>_<overlap>)

실행
    python -m rag.chunk                          # 기본 500/60 -> output/chunks/base_500_60/
    python -m rag.chunk --size 300 --overlap 50  # 비교용 설정
    python -m rag.chunk --method sentence        # -> output/chunks/sentence_500_60/ (embed·evaluate는 --config sentence_500_60)
"""

import argparse
import re
import statistics
from collections import Counter

from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag import config
from rag import guards
from rag.common import jsonl_files, load_doc_meta, load_pages, markdown_row, markdown_table, norm_name, write_jsonl

PAPER_MAX, PAPER_OVERLAP = 800, 100   # 문단이 이보다 길면 자른다
FIGURE_MAX = 1000                     # 그림 하나가 이보다 길면 나눈다

SENT_END = re.compile(r"[.?!。」”’)\]다요음함됨임]$")
HEADING = re.compile(r"^(\d{1,2}[.)]\s|\(\d{1,2}\)\s?|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\.\s?|[가-하][.)]\s|[A-Z][.)]\s|[①-⑳]|Table \d|Fig\. ?\d)")
PAGE_NUM = re.compile(r"^[\d\s\-–|]+$")
HANGUL = re.compile(r"[가-힣]")


def splitter(size, overlap, **kw):
    return RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap, **kw)


# ---------------- 본문 분할 방식 (CHUNK_METHOD) ----------------

def split_recursive(text, size, overlap):
    return splitter(size, overlap).split_text(text)


_kiwi = None


def sentences(text):
    """Kiwi 문장 분리. 줄바꿈으로 끊긴 문장('...이\n다.')도 한 문장으로 본다"""
    global _kiwi
    if _kiwi is None:
        from kiwipiepy import Kiwi
        _kiwi = Kiwi()
    return [t for s in _kiwi.split_into_sents(text) if (t := text[s.start:s.end].strip())]


def pack(sents, size, overlap, sep=" ", split_long=None):
    """단위(문장·문단)를 순서대로 size까지 채운다. 다음 조각은 앞 조각 끝 단위들(합쳐 overlap자 이내)로 시작한다.
    size보다 긴 단위 하나는 split_long(기본: 길이 기준)으로 자른다"""
    parts, cur = [], []
    joined = lambda xs: sep.join(xs)
    for s in sents:
        if len(s) > size:
            parts += [joined(cur)] if cur else []
            parts += (split_long or split_recursive)(s, size, overlap)
            cur = []
            continue
        if cur and len(joined(cur + [s])) > size:
            parts.append(joined(cur))
            tail = []
            for x in reversed(cur):
                if len(joined([x] + tail)) > overlap:
                    break
                tail.insert(0, x)
            cur = tail if len(joined(tail + [s])) <= size else []
        cur.append(s)
    return parts + ([joined(cur)] if cur else [])


def split_sentence(text, size, overlap):
    return pack(sentences(text), size, overlap)


_embedder = None


def split_semantic(text, size, overlap):
    """이웃 문장 임베딩의 코사인 거리가 SEMANTIC_PERCENTILE 백분위보다 큰 곳에서 끊고, 덩어리는 문장 단위로 size까지 채운다"""
    global _embedder
    sents = sentences(text)
    if len(sents) < 3:
        return pack(sents, size, overlap)
    if _embedder is None:
        from rag.common import embedding_model
        _embedder = embedding_model()
    vecs = _embedder.embed_documents(sents)
    norm = lambda v: sum(x * x for x in v) ** 0.5
    dist = [1 - sum(x * y for x, y in zip(a, b)) / (norm(a) * norm(b) or 1) for a, b in zip(vecs, vecs[1:])]
    srt, k = sorted(dist), (len(dist) - 1) * config.SEMANTIC_PERCENTILE / 100  # 백분위 (numpy와 같은 선형 보간)
    cut = srt[int(k)] + (srt[min(int(k) + 1, len(srt) - 1)] - srt[int(k)]) * (k - int(k))
    groups, cur = [], [sents[0]]
    for s, d in zip(sents[1:], dist):
        if d > cut:
            groups.append(cur)
            cur = []
        cur.append(s)
    return [p for g in groups + [cur] for p in pack(g, size, overlap)]


def split_paragraph(text, size, overlap):
    """문단 단위로 size까지 채운다. 블록(빈 줄로 구분) 안의 PDF 줄은 줄 길이로 문단 끝을 찾는다(split_paragraphs).
    size보다 긴 문단은 문장 단위로 자른다"""
    paras = [p for block in text.split("\n\n") for p in split_paragraphs(block)]
    return pack(paras, size, overlap, sep="\n", split_long=split_sentence)


SECTION_HEADING = re.compile(r"^(#{1,6}\s|제\s?\d+\s?(장|절|관|조)|\d{1,2}(\.\d{1,2})+\.?\s)")


def is_heading(line):
    """제목 줄: 번호(1. / (1) / Ⅰ. / 가. / 1.1), 마크다운 #, 법령 제N장·조"""
    line = line.strip()
    return 0 < len(line) <= 80 and bool(SECTION_HEADING.match(line) or HEADING.match(line))


def split_heading(text, size, overlap):
    """제목 줄에서 절을 나누고, 절이 size보다 길면 문장 단위로 채우며 조각마다 제목을 반복한다.
    제목이 없으면 문장 단위(sentence)와 같다"""
    # shortcut: 청크가 쪽을 넘지 않아서 다음 쪽으로 이어지는 절에는 제목이 붙지 않는다. 필요하면 문서 단위로 마지막 제목을 넘긴다
    sections, cur = [], []
    for line in (l.strip() for l in text.split("\n") if l.strip()):
        if is_heading(line) and any(not is_heading(x) for x in cur):  # 제목이 연달아 있으면 한 절의 제목으로
            sections.append(cur)
            cur = []
        cur.append(line)
    out = []
    for sec in sections + ([cur] if cur else []):
        n = next((i for i, x in enumerate(sec) if not is_heading(x)), len(sec))
        title, body = "\n".join(sec[:n]), "\n".join(sec[n:])
        whole = f"{title}\n{body}".strip()
        if len(whole) <= size or not body:
            out.append(whole)
            continue
        room = max(size - len(title) - 1, size // 2)  # 제목이 아주 길어도 본문 자리를 절반은 남긴다
        out += [f"{title}\n{p}" if title else p for p in pack(sentences(body), room, overlap)]
    # 짧은 절(목록 항목 등)은 이웃 절과 size까지 합친다 -> MIN_CHUNK보다 짧아 버려지는 절이 없게
    return pack(out, size, 0, sep="\n")


TEXT_SPLITTERS = {"recursive": split_recursive, "sentence": split_sentence, "semantic": split_semantic,
                  "paragraph": split_paragraph, "heading": split_heading}
BLOCK_AWARE = {"paragraph", "heading"}  # 본문 블록 사이를 빈 줄로 이어 받는 방식 (블록 경계 = 문단 경계)


# ---------------- 문단 (PARAGRAPH_FILES) ----------------

def join_lines(lines):
    """줄바꿈으로 끊긴 단어 잇기: 한글-한글은 붙이고, 영어 하이픈은 지우고, 나머지는 공백"""
    out = ""
    for line in (l.strip() for l in lines):
        if out and HANGUL.match(out[-1]) and HANGUL.match(line[:1] or " "):
            out += line
        elif out.endswith("-") and line[:1].isalpha():
            out = out[:-1] + line
        else:
            out = f"{out} {line}" if out else line
    return out


def split_paragraphs(text, drop_lines=frozenset()):
    """PDF 줄에는 들여쓰기 정보가 없어서 줄 길이로 문단 끝을 찾는다.
    - 그 페이지의 보통 줄 길이(상위 80%)보다 확연히 짧은 줄 = 문단 끝 / 번호·Table·Fig로 시작 = 새 문단
    - 쪽번호·러닝 타이틀(drop_lines)은 지운다 / 짧은 소제목은 다음 문단 앞에 붙인다
    """
    lines = [l for l in text.split("\n") if l.strip() and not PAGE_NUM.match(l.strip()) and l.strip() not in drop_lines]
    if not lines:
        return []
    lengths = sorted(len(l) for l in lines)
    typical = lengths[int(len(lengths) * 0.8) - 1] if len(lengths) >= 5 else lengths[-1]
    paras, cur = [], []
    for line in lines:
        if cur and HEADING.match(line.strip()):
            paras.append(cur)
            cur = []
        cur.append(line)
        if len(line) < typical * 0.75:
            paras.append(cur)
            cur = []
    paras += [cur] if cur else []

    merged, carry = [], ""
    for p in paras:
        t = join_lines(p)
        if len(p) == 1 and len(t) < 40 and not SENT_END.search(t):
            carry = f"{carry}\n{t}" if carry else t
        else:
            merged.append(f"{carry}\n{t}" if carry else t)
            carry = ""
    return merged + ([carry] if carry else [])


def running_lines(pages):
    """같은 파일에서 3쪽 이상 반복되는 짧은 줄 = 러닝 타이틀(학술지명·논문 제목 등)"""
    seen = Counter()
    for r in pages:
        seen.update({l.strip() for b in r["blocks"] if b["content_type"] == "text"
                     for l in b["text"].split("\n") if 0 < len(l.strip()) <= 80})
    return frozenset(l for l, n in seen.items() if n >= 3)


# ---------------- 표·마크다운·그림 ----------------

def split_table_rows(header_lines, row_lines, suffix, size):
    """행 사이에서만 자르고 조각마다 헤더(+각주)를 반복한다.
    헤더가 청크의 절반을 넘으면 그냥 길이로 자르고, 한 행이 청크보다 길면 그 행만 길이로 자른다."""
    render = lambda rows: "\n".join(header_lines + rows) + (f"\n\n{suffix}" if suffix else "")
    if len(render([])) > size // 2:
        return splitter(size, 0).split_text(render(row_lines))
    parts, cur = [], []
    for row in row_lines:
        if len(render([row])) > size:
            parts += [render(cur)] if cur else []
            cur = []
            parts += [render([p]) for p in splitter(size - len(render([])), 0).split_text(row)]
        elif cur and len(render(cur + [row])) > size:
            parts.append(render(cur))
            cur = [row]
        else:
            cur.append(row)
    return parts + [render(cur)] if cur or not parts else parts


def split_markdown(text, size, overlap, split=split_recursive):
    """마크다운(md·txt, OCR·Gemini): 표 구간(| 로 시작하는 줄)은 행 단위, 나머지는 split(기본 길이 기준)"""
    pieces, buf, lines, i = [], [], text.split("\n"), 0
    flush = lambda: pieces.extend(split("\n".join(buf), size, overlap)) if buf else None
    while i < len(lines):
        if not lines[i].lstrip().startswith("|"):
            buf.append(lines[i])
            i += 1
            continue
        flush()
        buf = []
        table = []
        while i < len(lines) and lines[i].lstrip().startswith("|"):
            table.append(lines[i])
            i += 1
        if len(table) >= 3 and set(table[1].replace("|", "").strip()) <= set("-: "):
            pieces += split_table_rows(table[:2], table[2:], "", size)
        else:
            pieces += splitter(size, overlap).split_text("\n".join(table))
    flush()
    return pieces


def split_figure(text, overlap):
    """짧으면 통째로, 길면 첫 줄(### [차트] 제목)을 조각마다 붙인다"""
    if len(text) <= FIGURE_MAX:
        return [text]
    title, _, body = text.partition("\n")
    if not title.startswith("#"):
        return split_markdown(text, FIGURE_MAX, overlap)
    return [f"{title}\n{p}" for p in split_markdown(body, FIGURE_MAX - len(title), overlap)]


# ---------------- 페이지 -> 청크 ----------------

def is_paragraph_doc(pages):
    """문단 단위로 자를 문서인가: config.PARAGRAPH_FILES에 있거나, auto면 PDF 쪽의 절반 이상이 2단이고
    쪽당 글자가 많은 문서(학술 논문 형태). 2단 논문은 길이로 자르면 문단 중간이 잘려 답이 흩어진다"""
    name = pages[0]["file_name"]
    if name in config.PARAGRAPH_FILES or config.PARAGRAPH_MODE == "all":
        return True
    if config.PARAGRAPH_MODE != "auto":
        return False
    text_pages = [p for p in pages if p["page_type"] in ("text", "mixed")]
    two_col = sum(p.get("columns") == 2 for p in text_pages)
    avg = sum(p["char_count"] for p in text_pages) / max(len(text_pages), 1)
    return bool(text_pages) and two_col >= len(text_pages) / 2 and avg >= config.PARAGRAPH_MIN_CHARS


def chunk_page(r, by_paragraph, size, overlap, drop_lines, method="recursive"):
    """한 페이지 -> [(텍스트, content_type, 메타데이터)] (읽기 순서)"""
    out, text_buf, split = [], [], TEXT_SPLITTERS[method]
    para_splitter = splitter(PAPER_MAX, PAPER_OVERLAP, separators=["다. ", ". ", " ", ""], keep_separator="end")

    def flush_text():
        if not text_buf:
            return
        text = ("\n\n" if method in BLOCK_AWARE else "\n").join(text_buf)
        text_buf.clear()
        if not by_paragraph:
            out.extend((p, "text", {"method": f"{method}_{size}_{overlap}"}) for p in split(text, size, overlap))
            return
        for para in split_paragraphs(text, drop_lines):
            if len(para) <= PAPER_MAX:
                out.append((para, "text", {"method": "paragraph"}))
                continue
            heading, _, body = para.rpartition("\n")  # 앞에 붙은 소제목은 조각마다 반복
            out.extend(((f"{heading}\n{p}" if heading else p), "text", {"method": "paragraph_split"})
                       for p in para_splitter.split_text(body))

    for b in r["blocks"]:
        ct = b["content_type"]
        if ct == "text":
            text_buf.append(b["text"])
            continue
        flush_text()  # 본문이 아닌 블록을 만나면 그 전까지의 본문을 먼저 자른다
        if ct == "markdown":
            # 마크다운 표 조각(pymupdf·docling 추출, md 파일의 표)은 table로 -> 평가의 근거 유형·STATS가 맞게
            out.extend((p, "table" if p.lstrip().startswith("|") else "text", {"method": "markdown"})
                       for p in split_markdown(b["text"], size, overlap, split))
        elif ct == "table":
            header = markdown_table(b["headers"], []).split("\n")
            out.extend((p, "table", {"table_id": b["table_id"], "method": "table_rows"})
                       for p in split_table_rows(header, [markdown_row(x) for x in b["rows"]], b.get("footnotes", ""), size))
        elif ct == "figure":
            out.extend((p, "figure", {"figure_kind": b["figure_kind"], "image_path": b["image_path"], "method": "figure"})
                       for p in split_figure(b["text"], overlap))
        elif ct == "image":
            text = b.get("text", "").strip()
            if not text or text.startswith("[이미지]"):
                continue  # 사진·로고·변환 안 된 이미지
            if by_paragraph and r["page_type"] == "scan":
                text_buf.append(text)  # 스캔 논문도 문단 단위로
                flush_text()
                continue
            out.extend((p, "image_text", {"image_path": b.get("image_path"), "method": "markdown",
                                          "source": "gemini" if b.get("vision_method") else "ocr"})
                       for p in split_markdown(text, size, overlap))
    flush_text()
    return [(t.strip(), ct, m) for t, ct, m in out if len(t.strip()) >= config.MIN_CHUNK]


def build(size, overlap, method=config.CHUNK_METHOD):
    if method not in TEXT_SPLITTERS:
        raise SystemExit(f"알 수 없는 분할 방식 {method!r} (가능: {', '.join(TEXT_SPLITTERS)})")
    name = config.config_name(size, overlap, method)
    out_dir = config.CHUNK_DIR / name
    chunks, doc_meta = [], load_doc_meta()
    for f in jsonl_files():
        pages = load_pages(f)
        p0 = pages[0]
        by_paragraph = is_paragraph_doc(pages)
        drop = running_lines(pages) if by_paragraph else frozenset()
        extra = doc_meta.get(norm_name(p0["file_name"]), {})  # data/doc_meta.csv의 문서 메타데이터 (검색 필터)
        for r in pages:
            for i, (text, ct, meta) in enumerate(chunk_page(r, by_paragraph, size, overlap, drop, method)):
                chunks.append({
                    "chunk_id": f"{p0['domain']}/{f.stem}/p{r['page_no']:03d}/c{i:02d}",
                    "text": text,
                    "metadata": {"file_name": p0["file_name"], "domain": p0["domain"], "page_no": r["page_no"],
                                 "unit": r.get("unit", "page"), "page_type": r["page_type"], "content_type": ct,
                                 "doc_type": "paragraph" if by_paragraph else "general", **meta, **extra},
                })
    chunks, held = hold_suspicious(chunks)
    write_jsonl(out_dir / "chunks.jsonl", chunks)
    write_jsonl(out_dir / "held.jsonl", held)
    if held:
        print(f"  보류 {len(held)}개 (지시문·숨김 문자 의심) -> {out_dir / 'held.jsonl'}. "
              f"확인 후 넣으려면 {config.INGEST_ALLOW.name}에 파일명을 적고 다시 청킹")
    write_stats(out_dir, name, chunks)
    return out_dir, chunks


def hold_suspicious(chunks):
    """guards.scan에 걸린 청크를 뺀다 (data/ingest_allow.txt에 적은 파일은 통과) -> (넣을 청크, 보류 청크)"""
    path = config.INGEST_ALLOW
    allow = {line.strip() for line in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
    keep, held = [], []
    for c in chunks:
        reasons = [] if c["metadata"]["file_name"] in allow else guards.scan(c["text"])
        (held if reasons else keep).append({**c, "held_reasons": reasons} if reasons else c)
    return keep, held


def write_stats(out_dir, name, chunks):
    """콘텐츠 종류·분야별 청크 수와 길이 + 파일별 청크 미리보기"""
    def row(label, items):
        ls = [len(c["text"]) for c in items]
        return (f"| {label} | {len(ls)} | {int(statistics.mean(ls))} | {int(statistics.median(ls))} | {min(ls)} | {max(ls)} |"
                if ls else f"| {label} | 0 | - | - | - | - |")

    header = ["| 구분 | 청크 수 | 평균 | 중앙값 | 최소 | 최대 |", "|---|---|---|---|---|---|"]
    md = [f"# 청킹 결과 - {name}", "", *header, row("전체", chunks), ""]
    for key, label in (("content_type", "콘텐츠 종류별"), ("domain", "분야별")):
        md += [f"## {label}", "", *header]
        md += [row(v, [c for c in chunks if c["metadata"][key] == v]) for v in sorted({c["metadata"][key] for c in chunks})]
        md.append("")
    (out_dir / "STATS.md").write_text("\n".join(md), encoding="utf-8")

    by_file = {}
    for c in chunks:
        by_file.setdefault(c["chunk_id"].rsplit("/", 2)[0], []).append(c)
    for key, items in by_file.items():
        path = out_dir / "preview" / f"{key}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n\n".join([f"# {items[0]['metadata']['file_name']} ({len(items)}개)"] + [
            f"---\n\n### `{c['chunk_id']}` {c['metadata']['content_type']} · {len(c['text'])}자\n\n{c['text']}"
            for c in items]), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=config.CHUNK_SIZE)
    parser.add_argument("--overlap", type=int, default=config.CHUNK_OVERLAP)
    parser.add_argument("--method", choices=TEXT_SPLITTERS, default=config.CHUNK_METHOD, help="본문 분할 방식")
    args = parser.parse_args()
    out_dir, chunks = build(args.size, args.overlap, args.method)
    print(f"청크 {len(chunks)}개 -> {out_dir} (STATS.md, preview/)")


if __name__ == "__main__":
    main()
