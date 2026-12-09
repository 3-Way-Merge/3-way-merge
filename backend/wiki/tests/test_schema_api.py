import json
import pathlib
from datetime import UTC, datetime

import pytest
from rest_framework.test import APIClient

from wiki.models import WikiSchema
from wiki.schema.rules import RulesJson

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
