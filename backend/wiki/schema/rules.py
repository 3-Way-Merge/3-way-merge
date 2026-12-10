"""`WikiSchema.rules_json` 구조 검증 (docs/SPEC.md §8.3)."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Category(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""


class RelationType(BaseModel):
    type: Literal["broader", "prerequisite", "contrasts"]
    criteria: str


class RulesJson(BaseModel):
    classification_criteria: str
    categories: list[Category] = []
    sections: list[str] = Field(min_length=1)
    preserve_questions: bool = False
    relation_types: list[RelationType] = []

    @field_validator("categories")
    @classmethod
    def _unique_category_names(cls, value):
        names = [c.name for c in value]
        if len(names) != len(set(names)):
            raise ValueError("categories의 name이 겹칩니다.")
        return value

    @field_validator("relation_types")
    @classmethod
    def _unique_relation_types(cls, value):
        types = [r.type for r in value]
        if len(types) != len(set(types)):
            raise ValueError("relation_types의 type이 겹칩니다.")
        return value


# LLM 대화형 생성용 느슨한 스키마 (모든 키 필수, 제약 없음). 저장 전 RulesJson으로 다시 검증한다
# OpenAI strict json_schema는 기본값이 있는 필드와 dict(추가 키)를 받지 않는다
class LlmCategory(BaseModel):
    name: str
    description: str


class LlmRelationType(BaseModel):
    type: str
    criteria: str


class LlmRules(BaseModel):
    classification_criteria: str
    categories: list[LlmCategory]
    sections: list[str]
    preserve_questions: bool
    relation_types: list[LlmRelationType]


class LlmSchemaChat(BaseModel):
    name: str
    rules_json: LlmRules
    reply: str
