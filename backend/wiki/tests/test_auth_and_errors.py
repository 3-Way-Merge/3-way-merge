import json

import pytest
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from config.exceptions import ApiError


class _WhoAmIView(APIView):
    def get(self, request):
        return Response({"username": request.user.username})


class _CrashView(APIView):
    def get(self, request):
        raise RuntimeError("secret-xyz")


class _VersionConflict(ApiError):
    status_code = 409
    default_code = "version_conflict"
    default_detail = "기준 버전이 최신이 아닙니다."


CONFLICT_DETAIL = {"current_version_no": 2, "latest_body_md": "## 본문"}


def _raising_view(exc):
    class _View(APIView):
        def get(self, request):
            raise exc

    return _View


def _get(view_class):
    return view_class.as_view()(APIRequestFactory().get("/probe/"))


@pytest.mark.django_db
def test_dev_bypass_injects_demo_user(settings):
    settings.DEV_BYPASS_AUTH = True

    response = _get(_WhoAmIView)

    assert response.status_code == 200
    assert response.data == {"username": "demo@local"}


@pytest.mark.django_db
def test_unauthenticated_request_returns_401_error_format(settings):
    settings.DEV_BYPASS_AUTH = False

    response = _get(_WhoAmIView)

    assert response.status_code == 401
    assert set(response.data) == {"error_code", "message", "detail"}
    assert response.data["error_code"] == "UNAUTHORIZED"


@pytest.mark.django_db
def test_unhandled_exception_returns_500_without_exception_text(settings, caplog):
    settings.DEV_BYPASS_AUTH = True

    response = _get(_CrashView)

    assert response.status_code == 500
    assert response.data == {
        "error_code": "INTERNAL_ERROR",
        "message": "서버 오류가 발생했습니다.",
        "detail": {},
    }
    assert "secret-xyz" not in response.render().content.decode()
    assert "RuntimeError" in caplog.text
    assert "secret-xyz" not in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    "exc", [_VersionConflict(CONFLICT_DETAIL), _VersionConflict(detail=CONFLICT_DETAIL)]
)
def test_domain_error_detail_keeps_json_types(settings, exc):
    settings.DEV_BYPASS_AUTH = True

    response = _get(_raising_view(exc))

    assert response.status_code == 409
    assert json.loads(response.render().content) == {
        "error_code": "VERSION_CONFLICT",
        "message": "기준 버전이 최신이 아닙니다.",
        "detail": {"current_version_no": 2, "latest_body_md": "## 본문"},
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("exc", "detail"),
    [
        (ValidationError({"title": ["필수 항목입니다."]}), {"title": ["필수 항목입니다."]}),
        (ValidationError(("첫째 오류", "둘째 오류")), ["첫째 오류", "둘째 오류"]),
    ],
)
def test_drf_validation_error_keeps_field_errors_and_lists(settings, exc, detail):
    settings.DEV_BYPASS_AUTH = True

    response = _get(_raising_view(exc))

    assert response.status_code == 400
    body = json.loads(response.render().content)
    assert body["error_code"] == "INVALID"
    assert body["detail"] == detail
