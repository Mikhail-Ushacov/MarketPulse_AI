"""Views for JWT auth, user profile, operator directory, and Telegram linking."""

from __future__ import annotations

from typing import cast

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.accounts import two_factor
from apps.accounts.models import NotificationPreference, ServiceApiKey, TelegramLinkToken, User
from apps.accounts.serializers import (
    CustomTokenObtainPairSerializer,
    DemoStatusSerializer,
    LogoutSerializer,
    NotificationPreferenceSerializer,
    OtpCodeSerializer,
    RecoveryCodesSerializer,
    ServiceApiKeyCreatedSerializer,
    ServiceApiKeySerializer,
    SessionSerializer,
    TelegramLinkTokenSerializer,
    TokenPairWithUserSerializer,
    TwoFactorSetupSerializer,
    TwoFactorStatusSerializer,
    UserProfileSerializer,
)
from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.common.permissions import IsAdminRole, IsOperatorOrAdmin


class CustomTokenObtainPairView(TokenObtainPairView):
    """Authenticate credentials and return access/refresh JWT + user metadata."""

    serializer_class = CustomTokenObtainPairSerializer
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"

    @extend_schema(responses=TokenPairWithUserSerializer)
    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        return super().post(request, *args, **kwargs)


class LogoutView(APIView):
    """Invalidate the provided refresh token by adding it to the JWT blacklist."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(request=LogoutSerializer, responses={204: None})
    def post(self, request: Request) -> Response:
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refresh_raw = serializer.validated_data["refresh"]
        try:
            RefreshToken(refresh_raw).blacklist()
        except TokenError:
            return Response(
                {"detail": "Invalid or already blacklisted refresh token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """Return the currently authenticated user profile."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=UserProfileSerializer)
    def get(self, request: Request) -> Response:
        user = cast(User, request.user)
        return Response(UserProfileSerializer(user).data)


class NotificationPreferencesView(APIView):
    """Read and replace the caller's alert preferences, one row per channel."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=NotificationPreferenceSerializer(many=True))
    def get(self, request: Request) -> Response:
        return Response(NotificationPreferenceSerializer(_preferences_for(request), many=True).data)

    @extend_schema(
        request=NotificationPreferenceSerializer(many=True),
        responses=NotificationPreferenceSerializer(many=True),
    )
    def put(self, request: Request) -> Response:
        serializer = NotificationPreferenceSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        user = cast(User, request.user)
        for row in serializer.validated_data:
            NotificationPreference.objects.update_or_create(
                user=user,
                channel=row["channel"],
                defaults={"min_severity": row["min_severity"], "enabled": row["enabled"]},
            )
        return Response(NotificationPreferenceSerializer(_preferences_for(request), many=True).data)


def _preferences_for(request: Request) -> list[NotificationPreference]:
    """Existing rows, with defaults filled in for channels never configured."""
    user = cast(User, request.user)
    stored = {p.channel: p for p in NotificationPreference.objects.filter(user=user)}
    return [
        stored.get(channel) or NotificationPreference(user=user, channel=channel)
        for channel in NotificationPreference.Channel.values
    ]


class TwoFactorView(APIView):
    """Authenticator-app enrolment: status, setup, confirm, disable."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=TwoFactorStatusSerializer)
    def get(self, request: Request) -> Response:
        device = getattr(cast(User, request.user), "totp_device", None)
        if device is None or not device.is_active:
            return Response({"enabled": False, "recovery_codes_left": 0})
        return Response({"enabled": True, "recovery_codes_left": len(device.recovery_hashes)})

    @extend_schema(request=None, responses=TwoFactorSetupSerializer)
    def post(self, request: Request) -> Response:
        device, uri, svg = two_factor.begin_enrolment(cast(User, request.user))
        return Response({"secret": device.secret, "otpauth_uri": uri, "qr_svg": svg})

    @extend_schema(request=OtpCodeSerializer, responses=RecoveryCodesSerializer)
    def put(self, request: Request) -> Response:
        serializer = OtpCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        codes = two_factor.confirm_enrolment(
            cast(User, request.user), serializer.validated_data["code"]
        )
        record_audit("auth.2fa_enabled", request=request)
        return Response({"recovery_codes": codes})

    @extend_schema(request=OtpCodeSerializer, responses={204: None})
    def delete(self, request: Request) -> Response:
        serializer = OtpCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        two_factor.disable(cast(User, request.user), serializer.validated_data["code"])
        record_audit("auth.2fa_disabled", request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionViewSet(viewsets.ViewSet):
    """Refresh tokens that are still usable for the caller. Revoking one signs that device out."""

    permission_classes = (IsAuthenticated,)

    def _active(self, request: Request) -> list[OutstandingToken]:
        revoked = BlacklistedToken.objects.values("token_id")
        return list(
            OutstandingToken.objects.filter(
                user=cast(User, request.user), expires_at__gt=timezone.now()
            )
            .exclude(id__in=revoked)
            .order_by("-created_at")
        )

    @extend_schema(responses=SessionSerializer(many=True))
    def list(self, request: Request) -> Response:
        rows = [
            {"id": t.id, "created_at": t.created_at, "expires_at": t.expires_at}
            for t in self._active(request)
        ]
        return Response(rows)

    @extend_schema(request=None, responses={204: None})
    def destroy(self, request: Request, pk: str) -> Response:
        token = next((t for t in self._active(request) if str(t.id) == pk), None)
        if token is None:
            raise NotFound("Session not found or already revoked.")
        BlacklistedToken.objects.get_or_create(token=token)
        record_audit("auth.session_revoked", request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserDirectoryView(generics.ListAPIView[User]):
    """List active operators/admins for CRM incident assignment dropdowns."""

    permission_classes = (IsOperatorOrAdmin,)
    serializer_class = UserProfileSerializer
    queryset = User.objects.filter(is_active=True).order_by("username")
    pagination_class = None


class TelegramLinkCreateView(APIView):
    """Generate a short-lived `/link <code>` verification token for Telegram."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={201: TelegramLinkTokenSerializer})
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        token_obj = TelegramLinkToken.generate_for_user(user)
        return Response(
            TelegramLinkTokenSerializer(token_obj).data,
            status=status.HTTP_201_CREATED,
        )


class ServiceApiKeyViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet[ServiceApiKey],
):
    """Admin management of `X-API-Key` credentials. DELETE revokes instead of removing."""

    queryset = ServiceApiKey.objects.select_related("created_by")
    permission_classes = (IsAdminRole,)
    filterset_fields = ("revoked_at",)

    def get_serializer_class(self) -> type[BaseSerializer[ServiceApiKey]]:
        if self.action == "create":
            return ServiceApiKeyCreatedSerializer
        return ServiceApiKeySerializer

    @extend_schema(responses={201: ServiceApiKeyCreatedSerializer})
    def create(self, request: Request, *args: object, **kwargs: object) -> Response:
        serializer = ServiceApiKeySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        key, token = ServiceApiKey.issue(
            name=data["name"],
            scopes=data["scopes"],
            created_by=cast(User, request.user),
            expires_at=data.get("expires_at"),
            rate_limit_rpm=data.get("rate_limit_rpm", 120),
        )
        record_audit(
            "apikey.created",
            request=request,
            target=key,
            metadata={"name": key.name, "scopes": key.scopes},
        )
        payload = ServiceApiKeyCreatedSerializer(key).data
        payload["token"] = token
        return Response(payload, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance: ServiceApiKey) -> None:
        if instance.revoked_at is None:
            instance.revoked_at = timezone.now()
            instance.save(update_fields=["revoked_at", "updated_at"])
            record_audit("apikey.revoked", request=self.request, target=instance)


class DemoDisabledError(DomainError):
    status_code = 404
    code = "DEMO_DISABLED"
    title = "Demo mode is not enabled"


class DemoLoginView(APIView):
    """Sign in as the shared read-only demo user when DEMO_MODE is on."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"

    @extend_schema(responses={200: DemoStatusSerializer})
    def get(self, request: Request) -> Response:
        return Response({"enabled": settings.DEMO_MODE})

    @extend_schema(request=None, responses=TokenPairWithUserSerializer)
    def post(self, request: Request) -> Response:
        if not settings.DEMO_MODE:
            raise DemoDisabledError
        user, created = User.objects.get_or_create(
            username="demo",
            defaults={"role": User.Role.VIEWER, "email": "demo@marketpulse.local"},
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
        refresh = RefreshToken.for_user(user)
        refresh["role"] = user.role
        refresh["username"] = user.username
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserProfileSerializer(user).data,
            }
        )
