"""USE_MOCK_LLM=true일 때 쓰는 LLM 대역.

1. 녹화 재생: `seeds/llm_recordings/`의 실제 LLM 출력 중, 모든 인용문을 지금 입력 청크에서
   찾을 수 있는 녹화를 청크 ID만 바꿔 돌려준다(청크 ID는 환경마다 달라도 본문은 같다).
2. 기계적 생성: 맞는 녹화가 없으면 입력 원문만으로 출처 검증을 통과하는 출력을 만든다.
"""

import hashlib
import json
import re
from pathlib import Path

from django.conf import settings
from pydantic import BaseModel

from wiki.compiler.output import (
    LlmCitation,
    LlmCompileResult,
    LlmDreamingOp,
    LlmDreamingResult,
    LlmDreamingUpdate,
    LlmPage,
    LlmSentence,
)
from wiki.models import WikiPage
from wiki.validator.citations import MIN_QUOTE_LEN, match_quote
from wiki.versions import current_version

RECORDINGS_DIR = Path(settings.BASE_DIR) / "seeds" / "llm_recordings"

FIRST_SENTENCE = re.compile(r".+?[.!?。](?=\s|$)", re.S)


def _first_sentence(text: str) -> str:
    m = FIRST_SENTENCE.match(text.strip())
    return m.group() if m else text.strip()


def rules_hash(rules: dict) -> str:
    """스키마 규칙(목차·분류·관계)의 지문. 같은 원문이라도 다른 프리셋이면 다른 출력이어야 한다."""
    canonical = json.dumps(rules, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def replay(kind: str, schema: type[BaseModel], chunks, rules: dict) -> BaseModel | None:
    """`{kind}-*.json` 중 인용문·`input_quote`가 `chunks`에 있고 규칙이 같은 첫 녹화."""
    texts = [(str(c.id), c.body_text) for c in chunks]
    for path in sorted(RECORDINGS_DIR.glob(f"{kind}-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        # 인용이 없는 녹화(노이즈 무시)도 어느 입력의 것인지 알아보게 녹화 때 넣은 인용문
        anchor = data.pop("input_quote", None)
        targets = data.pop("target_texts", {})
        recorded_rules = data.pop("rules_hash", None)
        if recorded_rules and recorded_rules != rules_hash(rules):
            continue
        output = schema.model_validate(data)
        citations = list(_citations(output))
        resolved = [_chunk_of(c.quote_text, texts) for c in citations]
        found = all(resolved) and (not anchor or _chunk_of(anchor, texts))
        if (citations or anchor) and found and _targets_unchanged(targets):
            for citation, chunk_id in zip(citations, resolved, strict=True):
                citation.source_chunk_id = chunk_id
            return output
    return None


def _chunk_of(quote: str, texts) -> str | None:
    return next((chunk_id for chunk_id, text in texts if match_quote(quote, text)), None)


def target_texts(output: LlmDreamingResult, candidates) -> dict[str, str]:
    """녹화에 남길 교체·삭제 대상 문장의 당시 텍스트 (`slug#s{n}` → 문장)."""
    current = {
        page.slug: {s["sentence_id"]: s["text"] for s in version.sentences_json}
        for page, version in candidates
    }
    return {
        f"{update.slug}#{op.sentence_id}": current[update.slug][op.sentence_id]
        for update in output.updates
        for op in update.ops
        if op.op != "add"
    }


def _targets_unchanged(targets: dict[str, str]) -> bool:
    """녹화 때와 위키가 달라(예: fixture 위키) 같은 번호의 다른 문장을 바꾸게 되면 재생하지 않음."""
    for key, text in targets.items():
        slug, sentence_id = key.split("#")
        page = WikiPage.objects.filter(slug=slug).first()
        sentences = current_version(page).sentences_json if page else []
        if not any(s["sentence_id"] == sentence_id and s["text"] == text for s in sentences):
            return False
    return True


def input_quote(chunks) -> str | None:
    """녹화에 남길 입력 표식: 제목 청크를 뺀 첫 청크의 첫 문장(기계적 생성과 같은 규칙)."""
    for chunk in chunks:
        sentence = _first_sentence(chunk.body_text)
        if not chunk.body_text.lstrip().startswith("#") and len(sentence) >= MIN_QUOTE_LEN:
            return sentence
    return None


def _citations(output):
    pages = [*getattr(output, "pages", []), *getattr(output, "new_pages", [])]
    yield from (c for p in pages for s in p.sentences for c in s.citations)
    yield from (c for u in getattr(output, "updates", []) for op in u.ops for c in op.citations)


def compile_result(sources, rules: dict) -> LlmCompileResult:
    """녹화 재생. 없으면 원문 문서당 위키 문서 하나(제목 청크를 뺀 앞 청크 3개의 첫 문장 인용)."""
    chunks = [c for _, chunks in sources for c in chunks]
    recorded = replay("compile", LlmCompileResult, chunks, rules)
    if recorded is not None:
        return recorded
    return LlmCompileResult(pages=_mechanical_pages(sources, rules))


def _mechanical_pages(sources, rules: dict) -> list[LlmPage]:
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
    return pages


def dreaming_result(document, chunks, candidates, rules, use_recording=True) -> LlmDreamingResult:
    """녹화 재생, 없으면 후보 1위 문서 끝에 첫 문장을 보강(add)하고 후보가 없으면 무관으로 본다."""
    recorded = replay("dreaming", LlmDreamingResult, chunks, rules) if use_recording else None
    if recorded is not None:
        return recorded
    picked = _mechanical_pages([(document, chunks)], {})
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
