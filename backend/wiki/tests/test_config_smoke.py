import pytest

from wiki.models import WikiSchema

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


@pytest.mark.django_db
def test_pagination_links_use_https_behind_tls_proxy(client, settings):
    settings.DEV_BYPASS_AUTH = True
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    WikiSchema.objects.bulk_create(
        WikiSchema(name=f"s{i}", mode="preset", revision=1, rules_json={}) for i in range(51)
    )

    body = client.get("/api/schemas/", headers={"X-Forwarded-Proto": "https"}).json()

    assert body["next"].startswith("https://")


def test_proxy_ssl_header_is_off_unless_configured(settings):
    assert getattr(settings, "SECURE_PROXY_SSL_HEADER", None) is None


KEY_VARS = ["LLM_API_KEY", "LLM_MODEL", "LLM_LIGHT_MODEL", "EMBEDDING_MODEL", "EMBEDDING_DIM"]
KEY_VARS += ["LLM_SUBSCRIPTION_CLIS"]


def _fresh_settings(monkeypatch, **env):
    """실제 .env를 읽지 않고 주어진 환경변수만으로 settings.py를 새로 실행한 모듈."""
    import importlib.util

    import dotenv

    from config import settings as loaded

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    for name in KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DJANGO_SECRET_KEY", "test-secret")
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    spec = importlib.util.spec_from_file_location("settings_probe", loaded.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_server_llm_config_is_one_key(monkeypatch):
    # 서버 기본값도 키 하나다. 공급자·주소·임베딩 키는 키 접두사로 정한다(wiki/credentials.py)
    s = _fresh_settings(monkeypatch, LLM_API_KEY="S16-server-key")
    assert (s.LLM_API_KEY, s.EMBEDDING_DIM) == ("S16-server-key", 768)
    assert (s.LLM_MODEL, s.LLM_LIGHT_MODEL, s.EMBEDDING_MODEL) == ("", "", "")  # 모델 이름만, 선택
    removed = ["LLM_PROVIDER", "LLM_BASE_URL", "EMBEDDING_PROVIDER"]
    removed += ["EMBEDDING_API_KEY", "EMBEDDING_BASE_URL"]
    assert [name for name in removed if hasattr(s, name)] == []


def test_subscription_clis_are_off_unless_the_operator_lists_them(monkeypatch):
    assert _fresh_settings(monkeypatch).LLM_SUBSCRIPTION_CLIS == []
    s = _fresh_settings(monkeypatch, LLM_SUBSCRIPTION_CLIS=" claude_cli , codex_cli ,")
    assert s.LLM_SUBSCRIPTION_CLIS == ["claude_cli", "codex_cli"]
