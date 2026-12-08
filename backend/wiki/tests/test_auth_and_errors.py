import pytest
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView


class _WhoAmIView(APIView):
    def get(self, request):
        return Response({"username": request.user.username})


class _CrashView(APIView):
    def get(self, request):
        raise RuntimeError("secret-xyz")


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
def test_unhandled_exception_returns_500_without_exception_text(settings):
    settings.DEV_BYPASS_AUTH = True

    response = _get(_CrashView)

    assert response.status_code == 500
    assert response.data == {
        "error_code": "INTERNAL_ERROR",
        "message": "서버 오류가 발생했습니다.",
        "detail": {},
    }
    assert "secret-xyz" not in response.render().content.decode()
