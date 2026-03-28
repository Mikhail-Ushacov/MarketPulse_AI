"""DRF serializers for ScraperProfile YAML configs and ScrapeRun audit logs."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.scrapers.exceptions import InvalidScraperConfigError
from apps.scrapers.models import ScraperProfile, ScrapeRun
from apps.scrapers.services import parse_and_validate_yaml


class ScraperProfileSerializer(serializers.ModelSerializer[ScraperProfile]):
    competitor_name = serializers.CharField(source="competitor.name", read_only=True)

    class Meta:
        model = ScraperProfile
        fields = (
            "id",
            "slug",
            "competitor",
            "competitor_name",
            "engine",
            "yaml_path",
            "config_yaml",
            "config_hash",
            "schedule_cron",
            "is_enabled",
            "circuit_state",
            "consecutive_failures",
            "circuit_opened_at",
            "last_scheduled_at",
            "last_synced_to_git_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "config_hash",
            "circuit_state",
            "consecutive_failures",
            "circuit_opened_at",
            "last_scheduled_at",
            "last_synced_to_git_at",
            "updated_at",
        )

    def validate_config_yaml(self, value: str) -> str:
        try:
            parse_and_validate_yaml(value)
        except InvalidScraperConfigError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        return value

    def update(self, instance: ScraperProfile, validated_data: dict[str, Any]) -> ScraperProfile:
        if "config_yaml" in validated_data:
            parsed, digest = parse_and_validate_yaml(validated_data["config_yaml"])
            validated_data["config_hash"] = digest
            validated_data["engine"] = parsed.engine
            validated_data["schedule_cron"] = parsed.schedule_cron
        return super().update(instance, validated_data)


class YamlValidationInputSerializer(serializers.Serializer[dict[str, Any]]):
    config_yaml = serializers.CharField()


class YamlValidationResultSerializer(serializers.Serializer[dict[str, Any]]):
    valid = serializers.BooleanField()
    config_hash = serializers.CharField()
    engine = serializers.CharField()


class DiscoveryEnqueueResponseSerializer(serializers.Serializer[dict[str, Any]]):
    run_id = serializers.UUIDField()
    status = serializers.CharField()
    profile_id = serializers.UUIDField()


class ScrapeRunSerializer(serializers.ModelSerializer[ScrapeRun]):
    profile_slug = serializers.CharField(source="profile.slug", read_only=True)
    engine = serializers.CharField(source="profile.engine", read_only=True)
    listing_url = serializers.CharField(source="listing.url", read_only=True, default="")
    screenshot_url = serializers.SerializerMethodField()
    dom_snippet_url = serializers.SerializerMethodField()

    class Meta:
        model = ScrapeRun
        fields = (
            "id",
            "profile",
            "profile_slug",
            "engine",
            "listing",
            "listing_url",
            "triggered_by",
            "status",
            "items_scraped",
            "duration_ms",
            "error_type",
            "error_message",
            "screenshot_url",
            "dom_snippet_url",
            "visual_distance",
            "batch",
            "started_at",
            "finished_at",
            "created_at",
        )
        read_only_fields = fields

    def get_screenshot_url(self, obj: ScrapeRun) -> str | None:
        return f"/media/{obj.screenshot_path}" if obj.screenshot_path else None

    def get_dom_snippet_url(self, obj: ScrapeRun) -> str | None:
        return f"/media/{obj.dom_snippet_path}" if obj.dom_snippet_path else None
