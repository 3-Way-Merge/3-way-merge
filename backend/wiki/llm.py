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


def invoke_structured(messages: list[tuple[str, str]], schema: type[BaseModel]) -> BaseModel:
    model = init_chat_model(
        settings.LLM_MODEL,
        model_provider=settings.LLM_PROVIDER,
        api_key=settings.LLM_API_KEY,
    )
    try:
        result = model.with_structured_output(schema).invoke(messages)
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
