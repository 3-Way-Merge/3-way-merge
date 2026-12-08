import logging
import traceback

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def api_exception_handler(exc, context):
    """모든 에러 응답을 {"error_code", "message", "detail"}로 바꾼다 (docs/CONVENTIONS.md §3)."""
    if isinstance(exc, Http404):
        exc = exceptions.NotFound(*exc.args)
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied(*exc.args)

    response = exception_handler(exc, context)
    if response is None:
        # 예외 문구와 원인 체인에는 자격 정보가 섞일 수 있어 종류와 위치만 남긴다
        request = context.get("request")
        logger.error(
            "Unhandled API exception %s at %s %s [%s]",
            type(exc).__name__,
            getattr(request, "method", "-"),
            getattr(request, "path", "-"),
            " <- ".join(
                f"{f.filename}:{f.lineno}" for f in traceback.extract_tb(exc.__traceback__)
            ),
        )
        return Response(
            {"error_code": "INTERNAL_ERROR", "message": "서버 오류가 발생했습니다.", "detail": {}},
            status=500,
        )

    if isinstance(exc, exceptions.NotAuthenticated | exceptions.AuthenticationFailed):
        error_code = "UNAUTHORIZED"
    else:
        error_code = exc.default_code.upper()
    is_text = isinstance(exc.detail, str)
    # DRF는 exc.detail의 값을 모두 문자열로 바꾼다. 숫자 같은 JSON 자료형을 지키려고 원본을 쓴다
    raw = exc.args[0] if exc.args else None
    response.data = {
        "error_code": error_code,
        "message": str(exc.detail) if is_text else str(exc.default_detail),
        "detail": raw if isinstance(raw, dict | list) and raw else {},
    }
    return response
