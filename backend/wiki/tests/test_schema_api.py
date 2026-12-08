from datetime import UTC, datetime

import pytest
from rest_framework.test import APIClient

from wiki.models import WikiSchema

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
