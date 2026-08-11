"""Auth & user endpoints auto-mounted under /api/v1/auth/."""

from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.views import (
    CustomTokenObtainPairView,
    DemoLoginView,
    LogoutView,
    MeView,
    NotificationPreferencesView,
    ServiceApiKeyViewSet,
    SessionViewSet,
    TelegramLinkCreateView,
    TwoFactorView,
    UserDirectoryView,
)

URL_PREFIX = "api/v1/auth/"
API_NAMESPACE = "auth"

VIEWSETS = (
    ("api-keys", ServiceApiKeyViewSet, "api-key"),
    ("sessions", SessionViewSet, "session"),
)

urlpatterns = [
    path("token/", CustomTokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("demo/", DemoLoginView.as_view(), name="auth-demo"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("2fa/", TwoFactorView.as_view(), name="auth-2fa"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("notifications/", NotificationPreferencesView.as_view(), name="notification-prefs"),
    path("users/", UserDirectoryView.as_view(), name="user-directory"),
    path("telegram-link/", TelegramLinkCreateView.as_view(), name="telegram-link-create"),
]
