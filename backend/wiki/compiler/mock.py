"""USE_MOCK_LLM=true일 때 쓰는 기계적 컴파일 출력.

입력 원문만으로 출처 검증을 통과하는 문서를 만든다.
"""

import re

from wiki.compiler.output import LlmCitation, LlmCompileResult, LlmPage, LlmSentence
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
