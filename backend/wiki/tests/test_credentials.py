import pytest
from cryptography.fernet import Fernet

from wiki import credentials
from wiki.credentials import GMS_URLS, OFFICIAL_URLS, ModelConfig
from wiki.errors import LlmKeyInvalid
from wiki.models import LlmCredential

PROXY_ORIGIN = "http://host.docker.internal:8317"


@pytest.fixture
def env(settings):
    settings.FERNET_KEY = Fernet.generate_key().decode()
    settings.LLM_PROVIDER, settings.LLM_MODEL, settings.LLM_API_KEY = "anthropic", "m", "server"
    settings.LLM_BASE_URL = ""
    settings.EMBEDDING_PROVIDER, settings.EMBEDDING_MODEL = "google_genai", "gemini-embedding-2"
    settings.EMBEDDING_API_KEY, settings.EMBEDDING_BASE_URL = "", ""
    settings.EMBEDDING_DIM = 768
    settings.LLM_PROXY_ALLOWED_ORIGINS = [PROXY_ORIGIN]
    return settings


def _row(provider, chat_model, api_key="secret-key-0000000000", **fields):
    encrypted = credentials.encrypt(api_key) if api_key else None
    return LlmCredential.objects.create(
        provider=provider, api_key_encrypted=encrypted, chat_model=chat_model, **fields
    )


@pytest.mark.parametrize(
    ("key", "provider"),
    [
        ("sk-ant-api03-abc", "anthropic"),
        ("AIzaSyAbc", "gemini"),
        ("sk-proj-abc", "openai"),
        ("sk-svcacct-abc", "openai"),
        ("sk-legacy-or-gms", None),  # 접두사가 애매하면 추측하지 않는다
        ("S16P01-team-key", None),
    ],
)
def test_detect_provider_only_trusts_unambiguous_prefixes(key, provider):
    assert credentials.detect_provider(key) == provider


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (PROXY_ORIGIN, PROXY_ORIGIN + "/v1"),
        (PROXY_ORIGIN + "/v1/", PROXY_ORIGIN + "/v1"),
        ("HTTP://Host.Docker.Internal:8317/v1", PROXY_ORIGIN + "/v1"),
        ("http://host.docker.internal:9200/v1", None),  # 같은 호스트의 다른 포트(ES)는 막는다
        ("http://host.docker.internal/v1", None),
        (PROXY_ORIGIN + "/wiki_sections/_doc", None),
        (PROXY_ORIGIN + "/v1?x=", None),
        (PROXY_ORIGIN + "/v1#f", None),
        ("http://user:pw@host.docker.internal:8317/v1", None),
        ("file:///etc/passwd", None),
        ("http://host.docker.internal:99999/v1", None),
        ("http://169.254.169.254:80/v1", None),
    ],
)
def test_proxy_base_url_allows_exact_origin_only(env, url, expected):
    assert credentials.proxy_base_url(url) == expected


def test_proxy_is_off_when_allowlist_is_empty(env):
    env.LLM_PROXY_ALLOWED_ORIGINS = []
    assert credentials.proxy_base_url(PROXY_ORIGIN) is None


@pytest.mark.django_db
def test_server_config_is_used_only_without_registration(env):
    config = credentials.chat_config()
    assert (config.provider, config.api_key, config.base_url) == (
        "anthropic",
        "server",
        OFFICIAL_URLS["anthropic"],
    )
    assert credentials.embedding_config() is None  # 서버 임베딩 키가 없으면 키워드 검색


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("provider", "model", "langchain", "base_url"),
    [
        ("openai", "gpt-6-luna", "openai", OFFICIAL_URLS["openai"]),
        ("anthropic", "claude-haiku-5-5", "anthropic", OFFICIAL_URLS["anthropic"]),
        ("gemini", "gemini-3.8-flash", "google_genai", OFFICIAL_URLS["google_genai"]),
        ("gms", "claude-haiku-5-5", "anthropic", GMS_URLS["anthropic"]),
        ("gms", "gpt-6-luna", "openai", GMS_URLS["openai"]),
        ("gms", "gemini-3.8-flash", "google_genai", GMS_URLS["google_genai"]),
    ],
)
def test_registered_key_routes_by_provider(env, provider, model, langchain, base_url):
    _row(provider, model)
    config = credentials.chat_config()
    assert (config.provider, config.model, config.base_url) == (langchain, model, base_url)
    assert config.api_key == "secret-key-0000000000"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        ("openai", ("openai", "text-embedding-3-small", OFFICIAL_URLS["openai"])),
        ("gemini", ("google_genai", "gemini-embedding-2", OFFICIAL_URLS["google_genai"])),
        ("gms", ("google_genai", "gemini-embedding-2", GMS_URLS["google_genai"])),
        ("anthropic", None),
        ("openai_compatible", None),
    ],
)
def test_registered_key_embedding_or_keyword_fallback(env, provider, expected):
    # 등록 키로 임베딩을 못 만들면 서버 임베딩 키가 있어도 그쪽으로 넘어가지 않는다
    env.EMBEDDING_API_KEY = "server-embedding-key"
    fields = {"base_url": PROXY_ORIGIN + "/v1"} if provider == "openai_compatible" else {}
    _row(provider, "m", **fields)
    config = credentials.embedding_config()
    if expected is None:
        assert config is None and credentials.embedding_model() is None
    else:
        assert (config.provider, config.model, config.base_url) == expected
        assert config.dimensions == 768 and credentials.embedding_model() == expected[1]


def test_embedding_kwargs_use_each_providers_dimension_argument():
    openai_kwargs = ModelConfig(
        "openai", "text-embedding-3-small", "k", "u", 768
    ).embedding_kwargs()
    google_kwargs = ModelConfig(
        "google_genai", "gemini-embedding-2", "k", "u", 768
    ).embedding_kwargs()
    assert openai_kwargs["dimensions"] == 768 and "output_dimensionality" not in openai_kwargs
    assert openai_kwargs["check_embedding_ctx_length"] is False
    assert google_kwargs["output_dimensionality"] == 768 and "dimensions" not in google_kwargs


@pytest.mark.django_db
def test_proxy_without_key_sends_placeholder_not_server_key(env):
    _row("openai_compatible", "gpt-6-sol", api_key="", base_url=PROXY_ORIGIN + "/v1")
    config = credentials.chat_config()
    assert (config.provider, config.base_url, config.proxy) == (
        "openai",
        PROXY_ORIGIN + "/v1",
        True,
    )
    assert config.api_key == "unused"


@pytest.mark.django_db
def test_proxy_removed_from_allowlist_after_registration_is_refused(env):
    _row("openai_compatible", "gpt-6-sol", base_url=PROXY_ORIGIN + "/v1")
    env.LLM_PROXY_ALLOWED_ORIGINS = []
    with pytest.raises(LlmKeyInvalid):
        credentials.chat_config()


@pytest.mark.django_db
def test_changed_fernet_key_refuses_instead_of_falling_back_to_server(env):
    _row("anthropic", "claude-haiku-5-5")
    env.FERNET_KEY = Fernet.generate_key().decode()
    with pytest.raises(LlmKeyInvalid):
        credentials.chat_config()


@pytest.mark.django_db
def test_config_repr_and_stored_row_never_hold_the_plain_key(env):
    row = _row("gms", "claude-haiku-5-5")
    assert "secret-key-0000000000" not in repr(credentials.chat_config())
    assert "secret-key-0000000000" not in row.api_key_encrypted
