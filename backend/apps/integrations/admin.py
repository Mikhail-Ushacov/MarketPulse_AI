"""Django admin registrations for integration logs, webhooks, and GitHub issues."""

from django.contrib import admin

from apps.integrations.models import (
    GitHubIssueRecord,
    IntegrationDeliveryLog,
    WebhookEndpoint,
)


@admin.register(WebhookEndpoint)
class WebhookEndpointAdmin(admin.ModelAdmin[WebhookEndpoint]):
    list_display = ("name", "target_url", "is_active", "created_at")
    list_filter = ("is_active",)


@admin.register(IntegrationDeliveryLog)
class IntegrationDeliveryLogAdmin(admin.ModelAdmin[IntegrationDeliveryLog]):
    list_display = ("provider", "event_name", "status", "http_status", "attempts", "created_at")
    list_filter = ("provider", "status")


@admin.register(GitHubIssueRecord)
class GitHubIssueRecordAdmin(admin.ModelAdmin[GitHubIssueRecord]):
    list_display = ("issue_number", "scraper_profile", "state", "issue_url", "created_at")
    list_filter = ("state",)
