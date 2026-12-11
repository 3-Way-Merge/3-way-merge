import json
import pathlib

import httpx
import pytest
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

from wiki import llm_settings
from wiki.models import Job, LlmCredential

ROOT = pathlib.Path(__file__).resolve().parents[3]
URL = "/api/llm-settings/"
ANTHROPIC_KEY = "sk-ant-api03-user-key-000000000000abcd"
GMS_KEY = "team-gms-key-0000000000wxyz"
PROXY = "http://host.docker.internal:8317"
BODY_KEYS = {
    "source",
    "provider",
    "key_hint",
    "base_url",
    "chat_model",
    "embedding_model",
    "available_models",
    "reindex_job_id",
}


@pytest.fixture
def client(settings, db):
    settings.DEV_BYPASS_AUTH = True
    settings.FERNET_KEY = Fernet.generate_key().decode()
    settings.LLM_PROVIDER, settings.LLM_MODEL, settings.LLM_API_KEY = "anthropic", "m", ""
    settings.EMBEDDING_PROVIDER, settings.EMBEDDING_API_KEY = "google_genai", ""
    settings.LLM_PROXY_ALLOWED_ORIGINS = [PROXY]
    return APIClient()


def _put(client, body):
    return client.put(URL, body, format="json")


def _example(name):
    examples = json.loads((ROOT / "docs/contracts/api_examples.json").read_text("utf-8"))
    return next(e for e in examples[name]["examples"] if e["status"] == 200)["body"]


@pytest.fixture
def proxy_models(monkeypatch):
    seen = []

    def fake_get(url, headers, timeout, follow_redirects):
        seen.append((url, headers, follow_redirects))
        return httpx.Response(200, json={"data": [{"id": "gpt-6-sol"}, {"id": "claude-opus-5-5"}]})

    monkeypatch.setattr(llm_settings.httpx, "get", fake_get)
    return seen


def test_get_without_any_key_reports_none(client):
    body = client.get(URL).json()
    assert set(body) == BODY_KEYS == set(_example("GET /api/llm-settings/"))
    assert (body["source"], body["available_models"]) == ("none", [])


def test_put_detects_anthropic_key_and_keeps_it_out_of_every_response(client):
    response = _put(client, {"api_key": ANTHROPIC_KEY})

    body = response.json()
    assert response.status_code == 200 and set(body) == set(_example("PUT /api/llm-settings/"))
    assert (body["source"], body["provider"], body["chat_model"]) == (
        "user",
        "anthropic",
        "claude-haiku-5-5",
    )
    assert body["key_hint"] == "abcd" and body["embedding_model"] is None
    assert body["reindex_job_id"] is None  # 임베딩 없음 → 없음, 바뀌지 않았다
    for text in (response.content, client.get(URL).content):
        assert ANTHROPIC_KEY.encode() not in text
        assert b"api_key" not in text
    assert ANTHROPIC_KEY not in LlmCredential.objects.get().api_key_encrypted


def test_put_gms_key_needs_provider_and_turns_on_embedding_with_reindex(client):
    assert _put(client, {"api_key": GMS_KEY}).status_code == 400  # 형식으로 알 수 없으면 묻는다

    body = _put(client, {"api_key": GMS_KEY, "provider": "gms"}).json()

    assert (body["provider"], body["chat_model"]) == ("gms", "claude-haiku-5-5")
    assert body["embedding_model"] == "gemini-embedding-2"
    assert Job.objects.get(pk=body["reindex_job_id"]).job_type == "reindex"
    assert "gpt-6-luna" in body["available_models"]


def test_put_rejects_provider_that_contradicts_the_key_prefix(client):
    response = _put(client, {"api_key": ANTHROPIC_KEY, "provider": "gms"})
    assert response.status_code == 400 and "provider" in response.json()["detail"]


@pytest.mark.parametrize("bad", ["bad key with spaces", "sk-ant-\nkey-000000", "short"])
def test_put_rejects_malformed_key_without_echoing_it(client, bad):
    response = _put(client, {"api_key": bad, "provider": "anthropic"})
    assert response.status_code == 400 and bad.encode() not in response.content


def test_put_rejects_unknown_model_without_echoing_it(client):
    response = _put(client, {"api_key": ANTHROPIC_KEY, "chat_model": "secret-looking-model"})
    assert response.status_code == 400 and b"secret-looking-model" not in response.content


def test_second_registration_replaces_the_first(client):
    _put(client, {"api_key": ANTHROPIC_KEY})
    _put(client, {"api_key": GMS_KEY, "provider": "gms"})
    assert LlmCredential.objects.get().provider == "gms"


def test_proxy_registration_lists_models_from_the_proxy(client, proxy_models):
    body = _put(client, {"base_url": PROXY, "api_key": "proxy-key"}).json()

    assert proxy_models == [(PROXY + "/v1/models", {"Authorization": "Bearer proxy-key"}, False)]
    assert (body["provider"], body["base_url"]) == ("openai_compatible", PROXY + "/v1")
    assert (body["available_models"], body["chat_model"]) == (
        ["gpt-6-sol", "claude-opus-5-5"],
        "gpt-6-sol",
    )
    assert body["embedding_model"] is None and body["key_hint"] is None


@pytest.mark.parametrize(
    "url", ["http://host.docker.internal:9200", "http://169.254.169.254:80", PROXY + "/v1?x="]
)
def test_proxy_outside_allowlist_is_refused_before_any_request(client, proxy_models, url):
    response = _put(client, {"base_url": url})
    assert response.status_code == 400 and proxy_models == []


@pytest.mark.parametrize(
    ("result", "status", "code"),
    [
        (httpx.Response(401), 400, "LLM_KEY_INVALID"),
        (httpx.Response(200, json={"data": []}), 400, "LLM_KEY_INVALID"),
        (httpx.Response(502), 503, "SERVICE_UNAVAILABLE"),
        (httpx.ConnectError("down"), 503, "SERVICE_UNAVAILABLE"),
    ],
)
def test_proxy_failures_map_to_fixed_errors(client, monkeypatch, result, status, code):
    def fake_get(*args, **kwargs):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(llm_settings.httpx, "get", fake_get)
    response = _put(client, {"base_url": PROXY})
    assert response.status_code == status and response.json()["error_code"] == code
    assert not LlmCredential.objects.exists()


def test_patch_changes_model_only_within_the_list(client):
    assert client.patch(URL, {"chat_model": "claude-sonnet-5-5"}, format="json").status_code == 404
    _put(client, {"api_key": ANTHROPIC_KEY})

    ok = client.patch(URL, {"chat_model": "claude-sonnet-5-5"}, format="json")
    bad = client.patch(URL, {"chat_model": "gpt-6-luna"}, format="json")

    assert ok.status_code == 200 and ok.json()["chat_model"] == "claude-sonnet-5-5"
    assert set(ok.json()) == set(_example("PATCH /api/llm-settings/"))
    assert bad.status_code == 400 and LlmCredential.objects.get().chat_model == "claude-sonnet-5-5"


def test_delete_returns_to_server_default_and_reindexes_when_embedding_changes(client, settings):
    _put(client, {"api_key": GMS_KEY, "provider": "gms"})
    settings.LLM_API_KEY = "server"

    body = client.delete(URL).json()

    assert set(body) == set(_example("DELETE /api/llm-settings/"))
    assert (body["source"], body["embedding_model"]) == ("server", None)
    assert Job.objects.get(pk=body["reindex_job_id"]).job_type == "reindex"
    assert not LlmCredential.objects.exists()


def test_internal_token_cannot_change_keys(client, settings):
    settings.DEV_BYPASS_AUTH = False
    settings.INTERNAL_API_TOKEN = "internal"
    response = APIClient().put(
        URL, {"api_key": ANTHROPIC_KEY}, format="json", headers={"X-Internal-Token": "internal"}
    )
    assert response.status_code == 401 and not LlmCredential.objects.exists()


def test_missing_fernet_key_refuses_to_store(client, settings):
    settings.FERNET_KEY = ""
    response = _put(client, {"api_key": ANTHROPIC_KEY})
    assert response.status_code == 500 and not LlmCredential.objects.exists()
