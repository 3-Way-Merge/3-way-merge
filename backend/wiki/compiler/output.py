"""LLM 컴파일 출력 JSON(위키 문서 하나)의 구조 검증 모델 (docs/SPEC.md §8.1)."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class CompiledCitation(BaseModel):
    source_chunk_id: UUID
    quote_text: str


class CompiledSentence(BaseModel):
    sentence_id: str
    text: str
    citations: list[CompiledCitation] = Field(min_length=1)


class CompiledRelation(BaseModel):
    target_slug: str
    relation_type: str


class CompileOutput(BaseModel):
    title: str
    slug: str = Field(pattern=SLUG_PATTERN)
    change_summary: str
    body_md: str
    sentences: list[CompiledSentence]
    category: str | None = None
    relations: list[CompiledRelation] = []
    metadata: dict[str, Any] = {}


# LLM에 넘기는 느슨한 스키마: 제약을 빼야 한 문서의 위반이 응답 전체를 실패시키지 않고,
# OpenAI strict 모드처럼 모든 키를 필수로 요구하는 공급자에서도 쓸 수 있다.
# 문서마다 CompileOutput.model_validate로 다시 검증한다.
class LlmCitation(BaseModel):
    source_chunk_id: str
    quote_text: str


class LlmSentence(BaseModel):
    sentence_id: str
    text: str
    citations: list[LlmCitation]


class LlmPage(BaseModel):
    title: str
    slug: str
    change_summary: str
    body_md: str
    sentences: list[LlmSentence]
    category: str | None
    relations: list[CompiledRelation]


class LlmCompileResult(BaseModel):
    pages: list[LlmPage]


# Dreaming LLM 출력 (docs/SPEC.md §8.4). 컴파일과 같은 이유로 느슨하게 받고 코드로 검증한다.
class LlmDreamingOp(BaseModel):
    op: str
    sentence_id: str | None
    section_title: str | None
    text: str
    citations: list[LlmCitation]


class LlmDreamingUpdate(BaseModel):
    slug: str
    change_summary: str
    ops: list[LlmDreamingOp]


class LlmDreamingResult(BaseModel):
    relevant: bool
    updates: list[LlmDreamingUpdate]
    new_pages: list[LlmPage]
