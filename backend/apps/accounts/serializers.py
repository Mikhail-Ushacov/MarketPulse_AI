"""DRF serializers for authentication, JWT claims, and profile endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import AuthUser, TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import Token

from apps.accounts.models import (
    ApiScope,
    NotificationPreference,
    ServiceApiKey,
    TelegramLinkToken,
    User,
)


class UserProfileSerializer(serializers.ModelSerializer[User]):
    """Read-only user profile exposed to authenticated frontend clients."""

    telegram_linked = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "telegram_username",
            "telegram_linked",
        )
        read_only_fields = fields

    def get_telegram_linked(self, obj: User) -> bool:
        return obj.telegram_chat_id is not None


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Issue JWT pair enriched with role claim and user profile payload."""

    @classmethod
    def get_token(cls, user: AuthUser) -> Token:
        token = super().get_token(user)
        if isinstance(user, User):
            token["role"] = user.role
            token["username"] = user.username
        return token

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        base_data = super().validate(attrs)
        assert isinstance(self.user, User)
        return {
            **base_data,
            "user": UserProfileSerializer(self.user).data,
        }


class TokenPairWithUserSerializer(serializers.Serializer[dict[str, Any]]):
    """Explicit OpenAPI response schema for JWT login."""

    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserProfileSerializer()


class LogoutSerializer(serializers.Serializer[dict[str, Any]]):
    """Input schema for blacklisting a refresh token on logout."""

    refresh = serializers.CharField()


class TelegramLinkTokenSerializer(serializers.ModelSerializer[TelegramLinkToken]):
    """Response payload containing generated one-time Telegram link code."""

    bot_command = serializers.SerializerMethodField()

    class Meta:
        model = TelegramLinkToken
        fields = ("code", "expires_at", "bot_command")
        read_only_fields = fields

    def get_bot_command(self, obj: TelegramLinkToken) -> str:
        return f"/link {obj.code}"


class ServiceApiKeySerializer(serializers.ModelSerializer[ServiceApiKey]):
    """Key metadata. The plaintext token is only ever returned by the create response."""

    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True, default=None
    )
    is_usable = serializers.BooleanField(read_only=True)

    class Meta:
        model = ServiceApiKey
        fields: tuple[str, ...] = (
            "id",
            "name",
            "prefix",
            "scopes",
            "rate_limit_rpm",
            "expires_at",
            "last_used_at",
            "revoked_at",
            "is_usable",
            "created_by_username",
            "created_at",
        )
        read_only_fields = ("id", "prefix", "last_used_at", "revoked_at", "created_at")

    def validate_scopes(self, value: list[str]) -> list[str]:
        allowed = {choice.value for choice in ApiScope}
        unknown = sorted(set(value) - allowed)
        if unknown:
            raise serializers.ValidationError(f"Unknown scopes: {', '.join(unknown)}.")
        if not value:
            raise serializers.ValidationError("Select at least one scope.")
        return sorted(set(value))

    def validate_expires_at(self, value: datetime | None) -> datetime | None:
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError("Expiry must be in the future.")
        return value


class ServiceApiKeyCreatedSerializer(ServiceApiKeySerializer):
    token = serializers.CharField(read_only=True)

    class Meta(ServiceApiKeySerializer.Meta):
        fields = (*ServiceApiKeySerializer.Meta.fields, "token")


class NotificationPreferenceSerializer(serializers.ModelSerializer[NotificationPreference]):
    class Meta:
        model = NotificationPreference
        fields = ("channel", "min_severity", "enabled")


class DemoStatusSerializer(serializers.Serializer[dict[str, Any]]):
    enabled = serializers.BooleanField()
