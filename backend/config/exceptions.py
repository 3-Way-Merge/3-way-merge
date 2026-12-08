import logging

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
        logger.exception("Unhandled API exception", exc_info=exc)
        return Response(
            {"error_code": "INTERNAL_ERROR", "message": "서버 오류가 발생했습니다.", "detail": {}},
            status=500,
        )

    if isinstance(exc, exceptions.NotAuthenticated | exceptions.AuthenticationFailed):
        error_code = "UNAUTHORIZED"
    else:
        error_code = exc.default_code.upper()
    is_text = isinstance(exc.detail, str)
    response.data = {
        "error_code": error_code,
        "message": str(exc.detail) if is_text else str(exc.default_detail),
        "detail": exc.detail if isinstance(exc.detail, dict | list) and exc.detail else {},
    }
    return response
