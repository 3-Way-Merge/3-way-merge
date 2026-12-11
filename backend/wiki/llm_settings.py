"""LLM 연결 등록·모델 선택·해제 (`/api/llm-settings/`, docs/SPEC.md §7.2, ADR 0002·0003).

키는 네트워크로 검증하지 않는다(공급자마다 검증 경로가 다르고 GMS는 근거가 없다). 키가 틀렸거나
폐기됐으면 실제 호출에서 `LLM_KEY_INVALID`가 난다.
"""

from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from wiki import credentials, llm_cli, versions
from wiki.credentials import CHAT_MODELS, KEY_PATTERN, Provider
from wiki.jobs import start_job_once
from wiki.locks import advisory_xact_lock
from wiki.models import Job, LlmCredential

UNSUPPORTED_KEY = (
    "지원하지 않는 키 형식입니다. SSAFY GMS(S16), OpenAI(sk-proj-), Anthropic(sk-ant-), "
    "Gemini(AIza) 키를 넣어 주세요."
)


def current(reindex_job_id=None) -> dict:
    """키 원문과 암호문은 어떤 응답에도 넣지 않는다. `key_hint`는 끝 4자다."""
    row = credentials.credential()
    if row is None:
        server = bool(settings.LLM_API_KEY)
        return {
            "source": "server" if server else "none",
            "provider": settings.LLM_PROVIDER if server else None,
            "key_hint": None,
            "chat_model": settings.LLM_MODEL if server else None,
            "embedding_model": credentials.embedding_model(),
            "available_models": [settings.LLM_MODEL] if server else [],
            "reindex_job_id": reindex_job_id,
        }
    return {
        "source": "user",
        "provider": row.provider,
        "key_hint": row.key_hint,
        "chat_model": row.chat_model,
        "embedding_model": credentials.embedding_model(),
        "available_models": _models(row),
        "reindex_job_id": reindex_job_id,
    }


# 구독 요금제는 키가 없으니 무엇을 쓸지 고른다. 저장하는 공급자 값은 claude_cli·codex_cli다
SUBSCRIPTIONS = {"claude": Provider.CLAUDE_CLI, "codex": Provider.CODEX_CLI}


def register(api_key="", subscription=None, chat_model=None) -> dict:
    if subscription is not None:
        return _replace(_cli_row(SUBSCRIPTIONS[subscription], api_key, chat_model))
    return _replace(_key_row(api_key, chat_model))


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


def _key_row(api_key, chat_model) -> LlmCredential:
    provider = credentials.detect_provider(api_key)
    if not KEY_PATTERN.fullmatch(api_key) or provider is None:
        raise ValidationError({"api_key": [UNSUPPORTED_KEY]})
    models = CHAT_MODELS[provider]
    if chat_model is not None and chat_model not in models:
        raise ValidationError({"chat_model": ["고를 수 없는 모델입니다."]})
    return LlmCredential(
        provider=provider,
        api_key_encrypted=credentials.encrypt(api_key),
        key_hint=_hint(api_key),
        chat_model=chat_model or models[0],
    )


def _cli_row(provider, api_key, chat_model) -> LlmCredential:
    # 구독 토큰을 붙여 넣지 않게 한다. 로그인은 서버의 CLI가 가진다(약관상 토큰을 꺼내 쓰지 않음)
    if api_key:
        raise ValidationError({"api_key": ["구독 요금제 연동은 키를 받지 않습니다."]})
    if provider not in settings.LLM_SUBSCRIPTION_CLIS:
        raise ValidationError({"subscription": ["이 서버에서 켜지 않은 구독 요금제 연동입니다."]})
    models = CHAT_MODELS[provider]
    if chat_model is not None and chat_model not in models:
        raise ValidationError({"chat_model": ["고를 수 없는 모델입니다."]})
    llm_cli.check_login(provider)
    return LlmCredential(provider=provider, chat_model=chat_model or models[0])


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
    return CHAT_MODELS[row.provider]


def _hint(api_key: str) -> str | None:
    # 짧은 키는 끝 4자도 키의 큰 부분이라 보여 주지 않는다
    return api_key[-4:] if len(api_key) >= 16 else None
