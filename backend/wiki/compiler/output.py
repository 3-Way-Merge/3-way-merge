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
