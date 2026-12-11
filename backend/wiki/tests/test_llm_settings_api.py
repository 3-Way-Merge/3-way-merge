import json
import pathlib

import pytest
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

from wiki.models import Job, LlmCredential

ROOT = pathlib.Path(__file__).resolve().parents[3]
URL = "/api/llm-settings/"
ANTHROPIC_KEY = "sk-ant-api03-user-key-000000000000abcd"
GMS_KEY = "S16P01-team-gms-key-000wxyz"
BODY_KEYS = {
    "source",
    "provider",
    "key_hint",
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
    return APIClient()


def _put(client, body):
    return client.put(URL, body, format="json")


def _example(name):
    examples = json.loads((ROOT / "docs/contracts/api_examples.json").read_text("utf-8"))
    return next(e for e in examples[name]["examples"] if e["status"] == 200)["body"]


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


def test_put_gms_key_is_recognized_and_turns_on_embedding_with_reindex(client):
    body = _put(client, {"api_key": GMS_KEY}).json()

    assert (body["provider"], body["chat_model"]) == ("gms", "claude-haiku-5-5")
    assert body["embedding_model"] == "gemini-embedding-2"
    assert Job.objects.get(pk=body["reindex_job_id"]).job_type == "reindex"
    assert "gpt-6-luna" in body["available_models"]


@pytest.mark.parametrize(
    "key", ["sk-legacy-openai-or-other-key-0000", "gsk_unknown_service_key_000"]
)
def test_put_rejects_keys_whose_provider_is_unknown(client, key):
    response = _put(client, {"api_key": key})
    assert response.status_code == 400 and "api_key" in response.json()["detail"]
    assert key.encode() not in response.content and not LlmCredential.objects.exists()


def test_put_ignores_a_provider_field(client):
    # 공급자는 키 접두사로만 정한다. 화면이 provider를 보내도 키와 다른 곳으로 가지 않는다
    body = _put(client, {"api_key": ANTHROPIC_KEY, "provider": "gms"}).json()
    assert body["provider"] == "anthropic"


@pytest.mark.parametrize("bad", ["bad key with spaces", "sk-ant-\nkey-000000", "short"])
def test_put_rejects_malformed_key_without_echoing_it(client, bad):
    response = _put(client, {"api_key": bad})
    assert response.status_code == 400 and bad.encode() not in response.content


def test_put_rejects_unknown_model_without_echoing_it(client):
    response = _put(client, {"api_key": ANTHROPIC_KEY, "chat_model": "secret-looking-model"})
    assert response.status_code == 400 and b"secret-looking-model" not in response.content


def test_second_registration_replaces_the_first(client):
    _put(client, {"api_key": ANTHROPIC_KEY})
    _put(client, {"api_key": GMS_KEY})
    assert LlmCredential.objects.get().provider == "gms"


def test_patch_changes_model_only_within_the_list(client):
    assert client.patch(URL, {"chat_model": "claude-sonnet-5-5"}, format="json").status_code == 404
    _put(client, {"api_key": ANTHROPIC_KEY})

    ok = client.patch(URL, {"chat_model": "claude-sonnet-5-5"}, format="json")
    bad = client.patch(URL, {"chat_model": "gpt-6-luna"}, format="json")

    assert ok.status_code == 200 and ok.json()["chat_model"] == "claude-sonnet-5-5"
    assert set(ok.json()) == set(_example("PATCH /api/llm-settings/"))
    assert bad.status_code == 400 and LlmCredential.objects.get().chat_model == "claude-sonnet-5-5"


def test_delete_returns_to_server_default_and_reindexes_when_embedding_changes(client, settings):
    _put(client, {"api_key": GMS_KEY})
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


@pytest.fixture
def cli_login(monkeypatch, settings):
    from wiki import llm_cli

    settings.LLM_SUBSCRIPTION_CLIS = ["claude_cli", "codex_cli"]
    checked = []
    monkeypatch.setattr(llm_cli, "check_login", checked.append)
    return checked


def test_subscription_cli_registers_without_a_key_or_embedding(client, cli_login):
    body = _put(client, {"subscription": "claude", "chat_model": "claude-sonnet-5-5"}).json()

    assert cli_login == ["claude_cli"]  # 로그인 상태만 확인하고 모델은 부르지 않는다
    assert (body["provider"], body["chat_model"], body["key_hint"]) == (
        "claude_cli",
        "claude-sonnet-5-5",
        None,
    )
    assert body["embedding_model"] is None  # 구독 CLI는 임베딩이 없어 키워드 검색
    assert LlmCredential.objects.get().api_key_encrypted is None


def test_subscription_cli_refuses_pasted_tokens_and_disabled_clis(client, cli_login, settings):
    pasted = _put(client, {"subscription": "codex", "api_key": "oauth-token-0000000000"})
    assert pasted.status_code == 400 and b"oauth-token" not in pasted.content

    settings.LLM_SUBSCRIPTION_CLIS = []
    disabled = _put(client, {"subscription": "claude"})
    assert disabled.status_code == 400 and not LlmCredential.objects.exists()
    assert cli_login == []


def test_subscription_cli_not_logged_in_is_refused(client, settings, monkeypatch):
    settings.LLM_SUBSCRIPTION_CLIS = ["claude_cli"]
    from wiki import llm_cli
    from wiki.errors import LlmKeyInvalid

    def not_logged_in(provider):
        raise LlmKeyInvalid()

    monkeypatch.setattr(llm_cli, "check_login", not_logged_in)
    response = _put(client, {"subscription": "claude"})
    assert response.status_code == 400 and response.json()["error_code"] == "LLM_KEY_INVALID"
