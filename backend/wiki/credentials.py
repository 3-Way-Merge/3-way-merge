"""LLM·임베딩 연결 정보를 정한다: 사용자가 등록한 키(BYOK·구독 프록시)가 우선이고, 없으면 서버 env.

docs/SPEC.md §5, docs/adr/0002-byok-and-subscription-proxy.md. search_rag가 `embedding_config()`를
읽으므로 이 모듈은 settings·wiki.models·wiki.errors만 import한다(search_rag.contracts를 끌어오는
services·versions를 import하면 순환이 생긴다).

두 출처를 필드 단위로 섞지 않는다. 등록 키가 있으면 주소·헤더·모델까지 모두 그 행에서 만들고,
없으면 env만 쓴다.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from wiki.errors import LlmKeyInvalid
from wiki.models import LlmCredential

# base_url을 비우면 SDK가 env(OPENAI_BASE_URL 등)를 읽어 키가 다른 곳으로 갈 수 있다.
# 그래서 항상 명시한다
OFFICIAL_URLS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
    "google_genai": "https://generativelanguage.googleapis.com",
}
GMS_URLS = {
    "openai": "https://gms.ssafy.io/gmsapi/api.openai.com/v1",
    "anthropic": "https://gms.ssafy.io/gmsapi/api.anthropic.com",
    "google_genai": "https://gms.ssafy.io/gmsapi/generativelanguage.googleapis.com",
}

Provider = LlmCredential.Provider
# 등록 공급자별 채팅 모델 (첫째가 기본). 이름은 GMS 가이드 목록(2026-12-11)에 있는 것만 쓴다.
# SPEC §5 "모델명을 코드에 하드코딩하지 않음"의 예외다: 사용자가 고를 목록이므로 코드가 기준이다
CHAT_MODELS = {
    Provider.OPENAI: ["gpt-6-luna", "gpt-6-sol", "gpt-5.4-mini"],
    Provider.ANTHROPIC: ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
    Provider.GEMINI: ["gemini-3.8-flash", "gemini-3.5-flash-lite"],
    Provider.GMS: ["claude-haiku-5-5", "claude-sonnet-5-5", "gpt-6-luna", "gemini-3.8-flash"],
}
# 등록 키로 만들 수 있는 임베딩 (LangChain 공급자, 모델).
# 여기에 없는 공급자는 키워드 검색으로 간다(ADR 0001 A′)
EMBEDDINGS = {
    Provider.OPENAI: ("openai", "text-embedding-3-small"),
    Provider.GEMINI: ("google_genai", "gemini-embedding-2"),
    Provider.GMS: ("google_genai", "gemini-embedding-2"),
}
PROVIDER_CHOICES = [choice.value for choice in Provider]
_LANGCHAIN = {
    Provider.OPENAI: "openai",
    Provider.ANTHROPIC: "anthropic",
    Provider.GEMINI: "google_genai",
}
# 접두사로 확실한 것만 인식한다. 형식을 모르는 키(GMS 포함)는 provider를 받는다.
# 잘못 인식해 키를 엉뚱한 호스트로 보내지 않기 위해서다
_PREFIXES = [
    ("sk-ant-", Provider.ANTHROPIC),
    ("AIza", Provider.GEMINI),
    ("sk-proj-", Provider.OPENAI),
    ("sk-svcacct-", Provider.OPENAI),
]
# 출력 가능한 ASCII만 받는다. 줄바꿈 같은 제어 문자는 헤더 주입과,
# 오류 문구에 키가 실려 새는 것을 막으려고 거부한다
KEY_PATTERN = re.compile(r"[\x21-\x7e]{8,512}")


@dataclass(frozen=True)
class ModelConfig:
    provider: str  # LangChain 공급자 이름 (openai | anthropic | google_genai | ...)
    model: str
    api_key: str = field(repr=False)
    base_url: str = ""  # 비어 있으면 넘기지 않는다 (env에 알 수 없는 공급자를 적었을 때만)
    dimensions: int | None = None  # 임베딩만
    proxy: bool = False  # 사용자 지정 OpenAI 호환 주소: 리다이렉트를 따르지 않는다

    def embedding_kwargs(self) -> dict:
        """`init_embeddings(**kwargs)`에 그대로 넘길 값.

        차원 인자 이름이 공급자마다 달라 여기서 맞춘다.

        google_genai에 `dimensions`를 주면 조용히 버려져 3072차원이 나온다.
        """
        kwargs = {"model": self.model, "provider": self.provider}
        if self.api_key:
            kwargs["api_key"] = self.api_key
        if self.base_url:
            kwargs["base_url"] = self.base_url
        if self.provider == "openai":
            # 섹션 입력은 8k 토큰보다 짧다. 켜 두면 첫 호출에 tiktoken 파일을 외부에서 내려받는다
            kwargs |= {"dimensions": self.dimensions, "check_embedding_ctx_length": False}
        elif self.provider == "google_genai":
            kwargs["output_dimensionality"] = self.dimensions
        return kwargs


def detect_provider(api_key: str) -> str | None:
    return next((provider for prefix, provider in _PREFIXES if api_key.startswith(prefix)), None)


def gms_route(model: str) -> str:
    """GMS 키 하나로 세 공급자를 쓴다. 모델 계열로 LangChain 공급자를 고른다.

    LangChain 추론에 맡기면 gemini가 google_vertexai로 잡힌다.
    """
    for prefix, provider in (
        ("claude-", "anthropic"),
        ("gpt-", "openai"),
        ("gemini-", "google_genai"),
    ):
        if model.startswith(prefix):
            return provider
    raise LlmKeyInvalid()


def proxy_base_url(base_url: str) -> str | None:
    """허용 origin(scheme://host:port 정확 일치)이고 경로가 ''·'/v1'이면 `<origin>/v1`.

    아니면 None이다(SSRF 방지).
    """
    try:
        parts = urlsplit(base_url.strip())
        _ = parts.port  # 잘못된 포트는 여기서 ValueError
    except ValueError:
        return None
    origin = f"{parts.scheme}://{parts.netloc}".lower()
    allowed = {o.strip().rstrip("/").lower() for o in settings.LLM_PROXY_ALLOWED_ORIGINS}
    if (
        parts.scheme not in ("http", "https")
        or parts.username is not None
        or parts.query
        or parts.fragment
        or parts.path.rstrip("/") not in ("", "/v1")
        or origin not in allowed
    ):
        return None
    return f"{origin}/v1"


def encrypt(api_key: str) -> str:
    return _fernet().encrypt(api_key.encode()).decode()


def credential() -> LlmCredential | None:
    return LlmCredential.objects.first()


def chat_config() -> ModelConfig:
    row = credential()
    if row is None:
        return ModelConfig(
            settings.LLM_PROVIDER,
            settings.LLM_MODEL,
            settings.LLM_API_KEY,
            settings.LLM_BASE_URL or OFFICIAL_URLS.get(settings.LLM_PROVIDER, ""),
        )
    api_key = _decrypt(row)
    if row.provider == Provider.OPENAI_COMPATIBLE:
        base_url = proxy_base_url(row.base_url or "")
        if base_url is None:  # 등록 뒤 허용 목록에서 빠졌다
            raise LlmKeyInvalid()
        # 키가 없는 프록시도 자리표시 값을 넘긴다.
        # 비우면 SDK가 env의 OPENAI_API_KEY를 그 주소로 보낸다
        return ModelConfig("openai", row.chat_model, api_key or "unused", base_url, proxy=True)
    if row.provider == Provider.GMS:
        provider = gms_route(row.chat_model)
        return ModelConfig(provider, row.chat_model, api_key, GMS_URLS[provider])
    provider = _LANGCHAIN[row.provider]
    return ModelConfig(provider, row.chat_model, api_key, OFFICIAL_URLS[provider])


def chat_identity() -> tuple[str, str]:
    """Job 중복 판단용 (공급자, 모델). 키·주소는 넣지 않는다(SPEC §5 input_hash 규칙)."""
    row = credential()
    return (
        (settings.LLM_PROVIDER, settings.LLM_MODEL)
        if row is None
        else (row.provider, row.chat_model)
    )


def embedding_config() -> ModelConfig | None:
    """None이면 임베딩 없이 키워드 검색으로 간다.

    등록 키로 임베딩을 만들 수 없으면 서버 env 키로 넘어가지 않는다.
    자기 키를 등록한 사용자의 노트를
    서버 공급자로 보내지 않기 위해서다.
    """
    row = credential()
    if row is None:
        provider = settings.EMBEDDING_PROVIDER
        if provider in OFFICIAL_URLS and not settings.EMBEDDING_API_KEY:
            return None
        base_url = settings.EMBEDDING_BASE_URL or OFFICIAL_URLS.get(provider, "")
        return ModelConfig(
            provider,
            settings.EMBEDDING_MODEL,
            settings.EMBEDDING_API_KEY,
            base_url,
            settings.EMBEDDING_DIM,
        )
    if row.provider not in EMBEDDINGS:
        return None
    provider, model = EMBEDDINGS[row.provider]
    urls = GMS_URLS if row.provider == Provider.GMS else OFFICIAL_URLS
    return ModelConfig(provider, model, _decrypt(row), urls[provider], settings.EMBEDDING_DIM)


def embedding_model() -> str | None:
    """지금 색인에 쓰는 임베딩 모델 이름. 바뀌면 전체 재색인한다. 키를 복호화하지 않는다."""
    row = credential()
    if row is None:
        provider = settings.EMBEDDING_PROVIDER
        usable = provider not in OFFICIAL_URLS or settings.EMBEDDING_API_KEY
        return settings.EMBEDDING_MODEL if usable else None
    return EMBEDDINGS[row.provider][1] if row.provider in EMBEDDINGS else None


def _fernet() -> Fernet:
    try:
        return Fernet(settings.FERNET_KEY)
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("FERNET_KEY가 없거나 형식이 틀립니다.") from exc


def _decrypt(row: LlmCredential) -> str:
    if not row.api_key_encrypted:
        return ""
    try:
        return _fernet().decrypt(row.api_key_encrypted.encode()).decode()
    except InvalidToken as exc:
        # FERNET_KEY가 바뀌었다. 서버 키로 조용히 넘어가지 않고 다시 등록하게 한다
        raise LlmKeyInvalid() from exc
