"""Django admin registrations for accounts."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import TelegramLinkToken, User


@admin.register(User)
class UserAdmin(BaseUserAdmin[User]):
    list_display = ("username", "email", "role", "telegram_username", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = (
        *(BaseUserAdmin.fieldsets or ()),
        ("MarketPulse Profile", {"fields": ("role", "telegram_chat_id", "telegram_username")}),
    )


@admin.register(TelegramLinkToken)
class TelegramLinkTokenAdmin(admin.ModelAdmin[TelegramLinkToken]):
    list_display = ("code", "user", "expires_at", "used_at", "created_at")
    readonly_fields = ("code", "created_at", "updated_at")
