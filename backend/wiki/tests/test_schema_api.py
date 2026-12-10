import json
import pathlib
from datetime import UTC, datetime

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from wiki import llm
from wiki.errors import LlmOutputInvalid
from wiki.models import WikiSchema
from wiki.schema.rules import LlmSchemaChat, RulesJson

ROOT = pathlib.Path(__file__).resolve().parents[3]

SCHEMA_KEYS = {"id", "name", "mode", "revision", "rules_json", "created_at"}


@pytest.mark.django_db
def test_schema_list_returns_paginated_schemas_oldest_first(settings):
    settings.DEV_BYPASS_AUTH = True
    newer = WikiSchema.objects.create(name="newer", mode="preset", revision=1, rules_json={})
    older = WikiSchema.objects.create(name="older", mode="preset", revision=1, rules_json={})
    WikiSchema.objects.filter(pk=newer.pk).update(created_at=datetime(2026, 12, 8, tzinfo=UTC))
    WikiSchema.objects.filter(pk=older.pk).update(created_at=datetime(2026, 12, 7, tzinfo=UTC))

    response = APIClient().get("/api/schemas/")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"count", "next", "previous", "results"}
    assert [item["name"] for item in body["results"]] == ["older", "newer"]
    assert all(set(item) == SCHEMA_KEYS for item in body["results"])
    assert body["results"][0]["created_at"] == "2026-12-07T00:00:00Z"


def _create_example():
    path = ROOT / "docs/contracts/api_examples.json"
    return json.loads(path.read_text(encoding="utf-8"))["POST /api/schemas/"]["examples"][0]


def test_preset_rules_pass_rules_json_validation():
    path = ROOT / "backend/seeds/schemas.json"
    for preset in json.loads(path.read_text(encoding="utf-8")):
        RulesJson.model_validate(preset["rules_json"])


@pytest.mark.django_db
def test_schema_create_returns_201_with_first_revision(settings):
    settings.DEV_BYPASS_AUTH = True
    example = _create_example()

    response = APIClient().post("/api/schemas/", example["request"], format="json")

    assert response.status_code == 201
    assert set(response.json()) == SCHEMA_KEYS
    assert response.json()["revision"] == 1
    assert response.json()["rules_json"] == example["body"]["rules_json"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "rules",
    [
        {
            "classification_criteria": "x",
            "sections": ["개요"],
            "relation_types": [{"type": "synonym", "criteria": "x"}],
        },
        {
            "classification_criteria": "x",
            "sections": ["개요"],
            "categories": [{"name": "검색"}, {"name": "검색"}],
        },
        {"classification_criteria": "x", "sections": []},
    ],
)
def test_schema_create_rejects_invalid_rules(settings, rules):
    settings.DEV_BYPASS_AUTH = True
    request = {"name": "잘못된 스키마", "mode": "preset", "rules_json": rules}

    response = APIClient().post("/api/schemas/", request, format="json")

    assert response.status_code == 400
    assert "rules_json" in response.json()["detail"]


@pytest.mark.django_db
def test_schema_chat_saves_new_revision_and_keeps_base(settings):
    settings.DEV_BYPASS_AUTH = True
    call_command("loaddata", "demo", verbosity=0)
    base = WikiSchema.objects.get(name="개념 위키")
    request = {"schema_id": str(base.id), "message": "열린 질문 섹션을 추가해 줘."}

    first = APIClient().post("/api/schemas/chat/", request, format="json")
    second = APIClient().post("/api/schemas/chat/", request, format="json")

    expected = json.loads((ROOT / "docs/contracts/api_examples.json").read_text(encoding="utf-8"))
    example = expected["POST /api/schemas/chat/"]["examples"][0]["body"]
    assert first.status_code == 200
    assert set(first.json()) == set(example) and set(first.json()["schema"]) == SCHEMA_KEYS
    assert first.json()["schema"]["mode"] == "chat"
    assert first.json()["schema"]["name"] == "개념 위키"
    assert [first.json()["schema"]["revision"], second.json()["schema"]["revision"]] == [2, 3]
    assert WikiSchema.objects.get(pk=base.pk).revision == 1


@pytest.mark.django_db
def test_schema_chat_with_invalid_llm_rules_twice_returns_502(settings, monkeypatch):
    settings.DEV_BYPASS_AUTH = True
    settings.USE_MOCK_LLM = False
    bad = LlmSchemaChat.model_validate(
        {
            "name": "잘못된 규칙",
            "rules_json": {
                "classification_criteria": "x",
                "categories": [],
                "sections": [],
                "preserve_questions": True,
                "relation_types": [],
            },
            "reply": "x",
        }
    )
    monkeypatch.setattr(llm, "invoke_structured", lambda messages, schema: bad)

    response = APIClient().post("/api/schemas/chat/", {"message": "규칙"}, format="json")

    assert response.status_code == 502
    assert response.json()["error_code"] == "LLM_OUTPUT_INVALID"
    assert not WikiSchema.objects.filter(name="잘못된 규칙").exists()


@pytest.mark.django_db
def test_schema_chat_retries_once_after_unparseable_llm_output(settings, monkeypatch):
    settings.DEV_BYPASS_AUTH = True
    settings.USE_MOCK_LLM = False
    call_command("loaddata", "demo", verbosity=0)
    good = LlmSchemaChat.model_validate(
        {
            "name": "재시도 스키마",
            "rules_json": {
                "classification_criteria": "개념 단위",
                "categories": [],
                "sections": ["개요"],
                "preserve_questions": False,
                "relation_types": [{"type": "broader", "criteria": "상위 개념"}],
            },
            "reply": "만들었습니다.",
        }
    )
    answers = iter([LlmOutputInvalid(), good])

    def invoke(messages, schema):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(llm, "invoke_structured", invoke)

    response = APIClient().post("/api/schemas/chat/", {"message": "규칙"}, format="json")

    assert response.status_code == 200
    assert response.json()["schema"]["name"] == "재시도 스키마"
