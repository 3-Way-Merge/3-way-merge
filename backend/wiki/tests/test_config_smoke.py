import pytest

FRONTEND_ORIGIN = "http://localhost:5173"


@pytest.fixture(autouse=True)
def _require_django_settings():
    # pytest-django는 설정이 없으면 client fixture를 skip한다. 설정 누락은 실패로 드러나야 한다
    from django.conf import settings

    if not settings.configured:
        pytest.fail("Django 설정 없음: DJANGO_SETTINGS_MODULE이 지정되지 않았다")


def test_api_docs_returns_200(client):
    assert client.get("/api/docs/").status_code == 200


def test_api_schema_returns_200(client):
    assert client.get("/api/schema/").status_code == 200


def test_cors_allows_configured_origin(client, settings):
    settings.CORS_ALLOWED_ORIGINS = [FRONTEND_ORIGIN]
    response = client.get("/api/schema/", headers={"Origin": FRONTEND_ORIGIN})
    assert response.headers.get("Access-Control-Allow-Origin") == FRONTEND_ORIGIN


def test_cors_rejects_unlisted_origin(client, settings):
    settings.CORS_ALLOWED_ORIGINS = [FRONTEND_ORIGIN]
    response = client.get("/api/schema/", headers={"Origin": "http://evil.example"})
    assert "Access-Control-Allow-Origin" not in response.headers
