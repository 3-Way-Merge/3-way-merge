"""USE_MOCK_LLM=true일 때 쓰는 기계적 컴파일 출력.

입력 원문만으로 출처 검증을 통과하는 문서를 만든다.
"""

import re

from wiki.compiler.output import (
    LlmCitation,
    LlmCompileResult,
    LlmDreamingOp,
    LlmDreamingResult,
    LlmDreamingUpdate,
    LlmPage,
    LlmSentence,
)
from wiki.validator.citations import MIN_QUOTE_LEN

FIRST_SENTENCE = re.compile(r".+?[.!?。](?=\s|$)", re.S)


def _first_sentence(text: str) -> str:
    m = FIRST_SENTENCE.match(text.strip())
    return m.group() if m else text.strip()


def compile_result(sources, rules: dict) -> LlmCompileResult:
    """원문 문서 하나당 위키 문서 하나. 제목 청크를 뺀 앞 청크 3개의 첫 문장을 인용한다."""
    section = (rules.get("sections") or ["개요"])[0]
    pages = []
    for document, chunks in sources:
        picked = [
            (chunk, _first_sentence(chunk.body_text))
            for chunk in chunks
            if not chunk.body_text.lstrip().startswith("#")
        ]
        picked = [(c, s) for c, s in picked if len(s) >= MIN_QUOTE_LEN][:3]
        if not picked:
            continue
        sentences = [
            LlmSentence(
                sentence_id=f"s{i}",
                text=" ".join(quote.split()),
                citations=[LlmCitation(source_chunk_id=str(chunk.id), quote_text=quote)],
            )
            for i, (chunk, quote) in enumerate(picked, 1)
        ]
        body = " ".join(f"{s.text}[{i}]" for i, s in enumerate(sentences, 1))
        pages.append(
            LlmPage(
                title=document.title,
                slug=f"doc-{document.id.hex[-8:]}",
                change_summary=f"{document.title} 요약 (모의 LLM)",
                body_md=f"## {section}\n{body}",
                sentences=sentences,
                category=None,
                relations=[],
            )
        )
    return LlmCompileResult(pages=pages)


def dreaming_result(document, chunks, candidates) -> LlmDreamingResult:
    """후보 문서가 있으면 1위 문서 끝에 첫 문장을 보강(add)하고, 없으면 무관(relevant=false)."""
    picked = compile_result([(document, chunks)], {}).pages
    if not candidates or not picked:
        return LlmDreamingResult(relevant=False, updates=[], new_pages=[])
    first = picked[0].sentences[0]
    op = LlmDreamingOp(
        op="add", sentence_id=None, section_title=None, text=first.text, citations=first.citations
    )
    update = LlmDreamingUpdate(
        slug=candidates[0].slug, change_summary=f"{document.title} 내용 보강 (모의 LLM)", ops=[op]
    )
    return LlmDreamingResult(relevant=True, updates=[update], new_pages=[])
