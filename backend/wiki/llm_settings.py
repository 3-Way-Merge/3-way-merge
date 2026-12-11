"""LLM 연결 등록·모델 선택·해제 (`/api/llm-settings/`, docs/SPEC.md §7.2, ADR 0002).

API 키는 네트워크로 검증하지 않는다. 키가 틀렸거나 폐기됐으면 실제 호출에서
`LLM_KEY_INVALID`가 난다.
구독 프록시만 모델 목록을 그 주소에서 받아야 하므로 `GET {base_url}/models`를 한 번 부른다.
"""

import httpx
from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from config.exceptions import ServiceUnavailable
from wiki import credentials, versions
from wiki.credentials import CHAT_MODELS, KEY_PATTERN, Provider
from wiki.errors import LlmKeyInvalid
from wiki.jobs import start_job_once
from wiki.locks import advisory_xact_lock
from wiki.models import Job, LlmCredential

PROXY_TIMEOUT_SECONDS = 5


def current(reindex_job_id=None) -> dict:
    """키 원문과 암호문은 어떤 응답에도 넣지 않는다. `key_hint`는 끝 4자다."""
    row = credentials.credential()
    if row is None:
        server = bool(settings.LLM_API_KEY)
        return {
            "source": "server" if server else "none",
            "provider": settings.LLM_PROVIDER if server else None,
            "key_hint": None,
            "base_url": None,
            "chat_model": settings.LLM_MODEL if server else None,
            "embedding_model": credentials.embedding_model(),
            "available_models": [settings.LLM_MODEL] if server else [],
            "reindex_job_id": reindex_job_id,
        }
    return {
        "source": "user",
        "provider": row.provider,
        "key_hint": row.key_hint,
        "base_url": row.base_url,
        "chat_model": row.chat_model,
        "embedding_model": credentials.embedding_model(),
        "available_models": _models(row),
        "reindex_job_id": reindex_job_id,
    }


def register(api_key="", provider=None, chat_model=None, base_url=None) -> dict:
    if base_url is not None or provider == Provider.OPENAI_COMPATIBLE:
        row = _proxy_row(api_key, base_url, chat_model)
    else:
        row = _key_row(api_key, provider, chat_model)
    return _replace(row)


def select_model(chat_model: str) -> dict:
    with transaction.atomic():
        advisory_xact_lock("llm_credential")
        row = LlmCredential.objects.select_for_update().first()
        if row is None:
            raise NotFound("등록한 LLM 키가 없습니다.")
        if chat_model not in _models(row):
            raise ValidationError({"chat_model": ["고를 수 없는 모델입니다."]})
        row.chat_model = chat_model
        row.save(update_fields=["chat_model", "updated_at"])
    return current()


def remove() -> dict:
    return _replace(None)


def _key_row(api_key, provider, chat_model) -> LlmCredential:
    if not KEY_PATTERN.fullmatch(api_key):
        raise ValidationError({"api_key": ["키 형식이 올바르지 않습니다."]})
    detected = credentials.detect_provider(api_key)
    if provider and detected and provider != detected:
        raise ValidationError({"provider": ["키 형식이 고른 공급자와 다릅니다."]})
    provider = provider or detected
    if provider is None:
        raise ValidationError(
            {"provider": ["키 형식으로 공급자를 알 수 없습니다. 공급자를 지정하세요."]}
        )
    models = CHAT_MODELS[provider]
    if chat_model is not None and chat_model not in models:
        raise ValidationError({"chat_model": ["고를 수 없는 모델입니다."]})
    return LlmCredential(
        provider=provider,
        api_key_encrypted=credentials.encrypt(api_key),
        key_hint=_hint(api_key),
        chat_model=chat_model or models[0],
    )


def _proxy_row(api_key, base_url, chat_model) -> LlmCredential:
    normalized = credentials.proxy_base_url(base_url or "")
    if normalized is None:
        raise ValidationError({"base_url": ["허용되지 않은 프록시 주소입니다."]})
    if api_key and not KEY_PATTERN.fullmatch(api_key):
        raise ValidationError({"api_key": ["키 형식이 올바르지 않습니다."]})
    models = _fetch_proxy_models(normalized, api_key)
    if chat_model is not None and chat_model not in models:
        raise ValidationError({"chat_model": ["고를 수 없는 모델입니다."]})
    return LlmCredential(
        provider=Provider.OPENAI_COMPATIBLE,
        api_key_encrypted=credentials.encrypt(api_key) if api_key else None,
        key_hint=_hint(api_key),
        base_url=normalized,
        chat_model=chat_model or models[0],
        proxy_models=models,
    )


def _fetch_proxy_models(base_url: str, api_key: str) -> list[str]:
    """OpenAI 호환 `/models`의 모델 id.

    응답 본문·예외 문구는 키를 담을 수 있어 어디에도 싣지 않는다.
    """
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        response = httpx.get(
            f"{base_url}/models",
            headers=headers,
            timeout=PROXY_TIMEOUT_SECONDS,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        raise ServiceUnavailable() from exc
    if response.status_code == 429 or response.status_code >= 500:
        raise ServiceUnavailable()
    if response.status_code != 200:
        raise LlmKeyInvalid()
    try:
        ids = [item["id"] for item in response.json()["data"]]
    except (ValueError, KeyError, TypeError) as exc:
        raise LlmKeyInvalid() from exc
    ids = [i for i in ids if isinstance(i, str) and 0 < len(i) <= 100]
    if not ids:
        raise LlmKeyInvalid()
    return ids


def _replace(row: LlmCredential | None) -> dict:
    """행을 바꾸고, 색인에 쓰는 임베딩 모델이 달라졌으면 전체 재색인 Job을 띄운다."""
    before = credentials.embedding_model()
    with transaction.atomic():
        # gunicorn 워커 둘이 동시에 등록해도 행이 하나만 남게 한다
        advisory_xact_lock("llm_credential")
        LlmCredential.objects.all().delete()
        if row is not None:
            row.save()
    job_id = None
    if credentials.embedding_model() != before:
        job_id = str(start_job_once(Job.JobType.REINDEX, "all", _reindex_until_stable).id)
    return current(job_id)


def _reindex_until_stable() -> dict:
    """도는 동안 임베딩이 또 바뀌면(같은 Job을 재사용함) 한 번 더 돌아 벡터가 섞이지 않게 한다."""
    while True:
        model = credentials.embedding_model()
        summary = versions.reindex_all()
        if credentials.embedding_model() == model:
            return {**summary, "embedding_model": model}


def _models(row: LlmCredential) -> list[str]:
    return row.proxy_models or CHAT_MODELS[row.provider]


def _hint(api_key: str) -> str | None:
    # 짧은 키(프록시 자리표시 키 등)는 끝 4자도 키의 큰 부분이라 보여 주지 않는다
    return api_key[-4:] if len(api_key) >= 16 else None
