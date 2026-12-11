"""LLM 구조화 출력 호출 (LangChain). 공급자·모델은 settings의 LLM_* 값으로만 정한다."""

import anthropic
import openai
from django.conf import settings
from langchain.chat_models import init_chat_model
from langchain_core.exceptions import (
    ModelConnectionError,
    ModelRateLimitError,
    ModelRefusalError,
    ModelTimeoutError,
)
from pydantic import BaseModel

from config.exceptions import ServiceUnavailable
from wiki.errors import LlmOutputInvalid

# 공급자에 닿지 못했거나(연결·시간 초과) 공급자 쪽이 받지 못한 경우(요청 한도·서버 오류·과부하).
# 시간 초과 예외는 두 SDK 모두 연결 예외의 하위 클래스다
UNAVAILABLE = (
    openai.APIConnectionError,
    openai.RateLimitError,
    openai.InternalServerError,
    anthropic.APIConnectionError,
    anthropic.RateLimitError,
    anthropic.InternalServerError,
    anthropic.OverloadedError,
    ModelConnectionError,
    ModelTimeoutError,
    ModelRateLimitError,
)


def _gateway_options() -> dict:
    """LLM_BASE_URL이 있으면 그 게이트웨이로 보낸다.

    anthropic SDK 2.x는 키를 `Authorization: Bearer`로 보내는데, SSAFY GMS는 Anthropic 경로에서
    `x-api-key` 헤더로만 키를 찾으므로 같은 키를 그 헤더에도 싣는다.
    """
    if not settings.LLM_BASE_URL:
        return {}
    options = {"base_url": settings.LLM_BASE_URL}
    if settings.LLM_PROVIDER == "anthropic":
        options["default_headers"] = {"x-api-key": settings.LLM_API_KEY}
    return options


def invoke_structured(messages: list[tuple[str, str]], schema: type[BaseModel]) -> BaseModel:
    model = init_chat_model(
        settings.LLM_MODEL,
        model_provider=settings.LLM_PROVIDER,
        api_key=settings.LLM_API_KEY,
        **_gateway_options(),
    )
    try:
        # 공급자 네이티브 구조화 출력. Sonnet 5.5 등은 도구 강제(tool_choice)를 받지 않아
        # 기본 function_calling이면 모델이 도구 대신 글로 답해 파싱이 실패할 수 있다
        result = model.with_structured_output(schema, method="json_schema").invoke(messages)
    # 파싱 실패(OutputParserException·ValidationError는 ValueError), 응답 거부, 출력 잘림
    except (
        ValueError,
        ModelRefusalError,
        openai.LengthFinishReasonError,
        openai.ContentFilterFinishReasonError,
    ) as exc:
        raise LlmOutputInvalid() from exc
    except UNAVAILABLE as exc:
        raise ServiceUnavailable() from exc
    if result is None:
        raise LlmOutputInvalid()
    return result
