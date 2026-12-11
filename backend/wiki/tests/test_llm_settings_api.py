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
PROVIDERS = "/api/llm-settings/providers/"
ANTHROPIC_KEY = "sk-ant-api03-user-key-000000000000abcd"
OPENAI_KEY = "sk-proj-user-key-0000000000000000efgh"
GMS_KEY = "S16P01-team-gms-key-000wxyz"
BODY_KEYS = {"source", "providers", "main", "light", "embedding", "reindex_job_id"}


@pytest.fixture
def client(settings, db):
    settings.DEV_BYPASS_AUTH = True
    settings.FERNET_KEY = Fernet.generate_key().decode()
    settings.LLM_API_KEY, settings.LLM_MODEL = "", ""
    settings.LLM_LIGHT_MODEL, settings.EMBEDDING_MODEL = "", ""
    return APIClient()


def _connect(client, api_key):
    return client.post(PROVIDERS, {"api_key": api_key}, format="json")


def _example(name):
    examples = json.loads((ROOT / "docs/contracts/api_examples.json").read_text("utf-8"))
    return next(e for e in examples[name]["examples"] if e["status"] == 200)["body"]


@pytest.fixture
def listed(monkeypatch):
    """공급자 모델 목록 API 응답을 정한다. {URL 일부: (상태, 본문)}"""
    replies = {}

    def fake_get(url, headers, timeout, follow_redirects):
        assert follow_redirects is False
        for part, (status, body) in replies.items():
            if part in url:
                return httpx.Response(status, json=body)
        raise httpx.ConnectError("unexpected")

    monkeypatch.setattr(llm_settings.httpx, "get", fake_get)
    return replies


def test_get_without_any_key_reports_none(client):
    body = client.get(URL).json()
    assert set(body) == BODY_KEYS == set(_example("GET /api/llm-settings/"))
    assert (body["source"], body["providers"], body["main"]) == ("none", [], None)


def test_server_key_shows_main_light_and_embedding(client, settings):
    settings.LLM_API_KEY, settings.LLM_LIGHT_MODEL = "S16-server-key", "gpt-5.4-mini"
    body = client.get(URL).json()
    assert body["source"] == "server" and body["providers"] == []
    assert body["main"] == {"provider": "gms", "model": "claude-haiku-5-5"}
    assert body["light"] == {"provider": "gms", "model": "gpt-5.4-mini"}
    assert body["embedding"] == {"provider": "gms", "model": "gemini-embedding-2"}


def test_first_connection_takes_main_and_light_and_hides_the_key(client):
    response = _connect(client, ANTHROPIC_KEY)

    body = response.json()
    assert response.status_code == 200 and set(body) == set(
        _example("POST /api/llm-settings/providers/")
    )
    assert body["source"] == "user"
    assert body["providers"] == [
        {
            "provider": "anthropic",
            "key_hint": "abcd",
            "models": ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
            "embedding_model": None,
        }
    ]
    assert body["main"] == body["light"] == {"provider": "anthropic", "model": "claude-haiku-5-5"}
    assert body["embedding"] is None and body["reindex_job_id"] is None
    for text in (response.content, client.get(URL).content):
        assert ANTHROPIC_KEY.encode() not in text and b"api_key" not in text
    assert ANTHROPIC_KEY not in LlmCredential.objects.get().api_key_encrypted


def test_models_are_loaded_from_the_provider_and_choices_span_connections(client, listed):
    listed["api.openai.com"] = (
        200,
        {
            "data": [
                {"id": "gpt-6-sol"},
                {"id": "gpt-6-luna"},
                {"id": "gpt-4o-realtime"},
                {"id": "dall-e-3"},
            ]
        },
    )
    listed["api.anthropic.com"] = (
        200,
        {"data": [{"id": "claude-sonnet-5-5"}, {"id": "claude-haiku-5-5"}]},
    )
    _connect(client, ANTHROPIC_KEY)
    body = _connect(client, OPENAI_KEY).json()

    openai = next(p for p in body["providers"] if p["provider"] == "openai")
    assert openai["models"] == ["gpt-6-luna", "gpt-6-sol"]  # 채팅 모델만, 정렬
    # 먼저 연결한 공급자가 맡은 선택은 그대로, 임베딩은 임베딩이 되는 OpenAI가 맡는다
    assert body["main"] == {"provider": "anthropic", "model": "claude-haiku-5-5"}
    assert body["embedding"] == {"provider": "openai", "model": "text-embedding-3-small"}
    assert Job.objects.get(pk=body["reindex_job_id"]).job_type == "reindex"

    chosen = client.patch(
        URL,
        {
            "main": {"provider": "openai", "model": "gpt-6-sol"},
            "light": {"provider": "anthropic", "model": "claude-haiku-5-5"},
        },
        format="json",
    )
    assert chosen.status_code == 200 and set(chosen.json()) == set(
        _example("PATCH /api/llm-settings/")
    )
    assert chosen.json()["main"] == {"provider": "openai", "model": "gpt-6-sol"}
    assert LlmCredential.objects.get(provider="anthropic").main_model is None  # 한 행만 맡는다


def test_gemini_model_list_keeps_only_generate_content_models(client, listed):
    listed["generativelanguage"] = (
        200,
        {
            "models": [
                {
                    "name": "models/gemini-3.8-flash",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-embedding-2",
                    "supportedGenerationMethods": ["embedContent"],
                },
                {"name": "models/imagen-4", "supportedGenerationMethods": ["predict"]},
            ]
        },
    )
    body = _connect(client, "AIzaSy-user-key-000000000").json()
    assert body["providers"][0]["models"] == ["gemini-3.8-flash"]
    assert body["main"] == {"provider": "gemini", "model": "gemini-3.8-flash"}


@pytest.mark.parametrize(("status", "error"), [(401, "LLM_KEY_INVALID"), (403, "LLM_KEY_INVALID")])
def test_provider_rejecting_the_key_stores_nothing(client, listed, status, error):
    listed["api.openai.com"] = (status, {"error": {"message": "Incorrect API key sk-proj-…efgh"}})
    response = _connect(client, OPENAI_KEY)
    assert response.status_code == 400 and response.json()["error_code"] == error
    assert not LlmCredential.objects.exists() and b"efgh" not in response.content


def test_provider_unreachable_falls_back_to_the_catalog(client, listed):
    listed["api.openai.com"] = (503, {})
    body = _connect(client, OPENAI_KEY).json()
    assert body["providers"][0]["models"] == ["gpt-6-luna", "gpt-6-sol", "gpt-5.4-mini"]


@pytest.mark.parametrize(
    "key", ["sk-legacy-openai-or-other-key-0000", "gsk_unknown_service_key_000"]
)
def test_connect_rejects_keys_whose_provider_is_unknown(client, key):
    response = _connect(client, key)
    assert response.status_code == 400 and "api_key" in response.json()["detail"]
    assert key.encode() not in response.content and not LlmCredential.objects.exists()


@pytest.mark.parametrize("bad", ["bad key with spaces", "sk-ant-\nkey-000000", "short"])
def test_connect_rejects_malformed_key_without_echoing_it(client, bad):
    response = _connect(client, bad)
    assert response.status_code == 400 and bad.encode() not in response.content


def test_reconnecting_a_provider_replaces_its_key_only(client):
    _connect(client, GMS_KEY)
    _connect(client, "S16P01-new-team-key-0000new1")
    row = LlmCredential.objects.get()
    assert (row.provider, row.key_hint, row.main_model) == ("gms", "new1", "claude-haiku-5-5")


def test_select_refuses_models_outside_connected_providers(client):
    assert (
        client.patch(URL, {"main": {"provider": "gms", "model": "x"}}, format="json").status_code
        == 404
    )
    _connect(client, ANTHROPIC_KEY)
    for choice in (
        {"provider": "openai", "model": "gpt-6-sol"},
        {"provider": "anthropic", "model": "secret-looking-model"},
    ):
        response = client.patch(URL, {"main": choice}, format="json")
        assert response.status_code == 400 and b"secret-looking-model" not in response.content
    assert client.patch(URL, {}, format="json").status_code == 400


def test_disconnect_hands_choices_to_the_remaining_connection(client):
    _connect(client, ANTHROPIC_KEY)
    _connect(client, GMS_KEY)

    body = client.delete(PROVIDERS + "anthropic/").json()

    assert set(body) == set(_example("DELETE /api/llm-settings/providers/{provider}/"))
    assert [p["provider"] for p in body["providers"]] == ["gms"]
    assert body["main"] == body["light"] == {"provider": "gms", "model": "claude-haiku-5-5"}
    assert client.delete(PROVIDERS + "anthropic/").status_code == 404


def test_last_disconnect_returns_to_the_server_key_and_reindexes(client, settings):
    _connect(client, GMS_KEY)
    settings.LLM_API_KEY = "sk-ant-server-key-0000000000"  # 서버 키는 임베딩이 없는 Anthropic

    body = client.delete(PROVIDERS + "gms/").json()

    assert (body["source"], body["embedding"]) == ("server", None)
    assert Job.objects.get(pk=body["reindex_job_id"]).job_type == "reindex"


def test_internal_token_cannot_change_keys(client, settings):
    settings.DEV_BYPASS_AUTH = False
    settings.INTERNAL_API_TOKEN = "internal"
    response = APIClient().post(
        PROVIDERS,
        {"api_key": ANTHROPIC_KEY},
        format="json",
        headers={"X-Internal-Token": "internal"},
    )
    assert response.status_code == 401 and not LlmCredential.objects.exists()


def test_missing_fernet_key_refuses_to_store(client, settings):
    settings.FERNET_KEY = ""
    response = _connect(client, ANTHROPIC_KEY)
    assert response.status_code == 500 and not LlmCredential.objects.exists()


@pytest.fixture
def cli_login(monkeypatch, settings):
    from wiki import llm_cli

    settings.LLM_SUBSCRIPTION_CLIS = ["claude_cli", "codex_cli"]
    checked = []
    monkeypatch.setattr(llm_cli, "check_login", checked.append)
    return checked


def _subscribe(client, subscription, **extra):
    return client.post(PROVIDERS, {"subscription": subscription, **extra}, format="json")


def test_subscription_cli_connects_without_a_key_or_embedding(client, cli_login):
    body = _subscribe(client, "claude").json()

    assert cli_login == ["claude_cli"]  # 로그인 상태만 확인하고 모델은 부르지 않는다
    assert body["providers"] == [
        {
            "provider": "claude_cli",
            "key_hint": None,
            "models": ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
            "embedding_model": None,
        }
    ]
    assert body["main"] == {"provider": "claude_cli", "model": "claude-haiku-5-5"}
    assert body["embedding"] is None  # 구독 CLI는 임베딩이 없어 키워드 검색
    assert LlmCredential.objects.get().api_key_encrypted is None


def test_subscription_and_api_key_connections_mix_for_main_and_light(client, cli_login):
    _subscribe(client, "claude")
    _connect(client, GMS_KEY)
    body = client.patch(
        URL,
        {
            "main": {"provider": "claude_cli", "model": "claude-sonnet-5-5"},
            "light": {"provider": "gms", "model": "claude-haiku-5-5"},
        },
        format="json",
    ).json()
    assert body["main"] == {"provider": "claude_cli", "model": "claude-sonnet-5-5"}
    assert body["light"] == {"provider": "gms", "model": "claude-haiku-5-5"}
    assert body["embedding"] == {"provider": "gms", "model": "gemini-embedding-2"}


def test_subscription_cli_refuses_pasted_tokens_and_disabled_clis(client, cli_login, settings):
    pasted = _subscribe(client, "codex", api_key="oauth-token-0000000000")
    assert pasted.status_code == 400 and b"oauth-token" not in pasted.content

    settings.LLM_SUBSCRIPTION_CLIS = []
    disabled = _subscribe(client, "claude")
    assert disabled.status_code == 400 and not LlmCredential.objects.exists()
    assert cli_login == []


def test_subscription_cli_not_logged_in_is_refused(client, settings, monkeypatch):
    settings.LLM_SUBSCRIPTION_CLIS = ["claude_cli"]
    from wiki import llm_cli
    from wiki.errors import LlmKeyInvalid

    def not_logged_in(provider):
        raise LlmKeyInvalid()

    monkeypatch.setattr(llm_cli, "check_login", not_logged_in)
    response = _subscribe(client, "claude")
    assert response.status_code == 400 and response.json()["error_code"] == "LLM_KEY_INVALID"
    assert not LlmCredential.objects.exists()
