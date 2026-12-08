from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication

DEMO_USERNAME = "demo@local"


class DevBypassAuthentication(BaseAuthentication):
    """DEV_BYPASS_AUTH=true면 시드 유저 demo@local로 인증한다. 아니면 아무도 인증하지 않는다."""

    def authenticate(self, request):
        if not settings.DEV_BYPASS_AUTH:
            return None
        user, _ = get_user_model().objects.get_or_create(
            username=DEMO_USERNAME, defaults={"email": DEMO_USERNAME}
        )
        return (user, None)

    def authenticate_header(self, request):
        # 헤더가 있어야 DRF가 미인증을 403이 아니라 401로 응답한다
        return "Bearer"
