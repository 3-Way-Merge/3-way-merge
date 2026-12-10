"""LLM 구조화 출력 호출 (LangChain). 공급자·모델은 settings의 LLM_* 값으로만 정한다."""

import openai
from django.conf import settings
from langchain.chat_models import init_chat_model
from langchain_core.exceptions import ModelRefusalError
from pydantic import BaseModel

from wiki.errors import LlmOutputInvalid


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
    if result is None:
        raise LlmOutputInvalid()
    return result
