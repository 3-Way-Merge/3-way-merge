import pytest

from wiki import llm


@pytest.fixture
def captured(monkeypatch):
    calls = []

    class _Model:
        def with_structured_output(self, schema, method):
            return self

        def invoke(self, messages):
            return "ok"

    def fake_init(*args, **kwargs):
        calls.append(kwargs)
        return _Model()

    monkeypatch.setattr(llm, "init_chat_model", fake_init)
    return calls


def test_no_gateway_uses_provider_default(settings, captured):
    settings.LLM_BASE_URL = ""
    llm.invoke_structured([("human", "x")], dict)
    assert "base_url" not in captured[0] and "default_headers" not in captured[0]


def test_anthropic_through_gateway_also_sends_x_api_key(settings, captured):
    # GMS는 Anthropic 경로에서 x-api-key로만 키를 찾고, anthropic SDK는 Bearer로 보낸다
    settings.LLM_PROVIDER, settings.LLM_API_KEY = "anthropic", "gms-key"
    settings.LLM_BASE_URL = "https://gms.ssafy.io/gmsapi/api.anthropic.com"
    llm.invoke_structured([("human", "x")], dict)
    assert captured[0]["base_url"] == settings.LLM_BASE_URL
    assert captured[0]["default_headers"] == {"x-api-key": "gms-key"}


def test_openai_through_gateway_only_changes_base_url(settings, captured):
    settings.LLM_PROVIDER = "openai"
    settings.LLM_BASE_URL = "https://gms.ssafy.io/gmsapi/api.openai.com/v1"
    llm.invoke_structured([("human", "x")], dict)
    assert captured[0]["base_url"] == settings.LLM_BASE_URL and "default_headers" not in captured[0]
