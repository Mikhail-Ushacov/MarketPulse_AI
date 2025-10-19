"""Views for JWT auth, user profile, operator directory, and Telegram linking."""

from __future__ import annotations

from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.accounts.models import TelegramLinkToken, User
from apps.accounts.serializers import (
    CustomTokenObtainPairSerializer,
    LogoutSerializer,
    TelegramLinkTokenSerializer,
    TokenPairWithUserSerializer,
    UserProfileSerializer,
)
from apps.common.permissions import IsOperatorOrAdmin


class CustomTokenObtainPairView(TokenObtainPairView):
    """Authenticate credentials and return access/refresh JWT + user metadata."""

    serializer_class = CustomTokenObtainPairSerializer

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