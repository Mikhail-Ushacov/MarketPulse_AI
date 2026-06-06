"""DRF serializers for ScraperProfile YAML configs and ScrapeRun audit logs."""

from __future__ import annotations

from typing import Any

from django.db.models import Count
from rest_framework import serializers

from apps.catalog.models import Competitor
from apps.scrapers.exceptions import InvalidScraperConfigError
from apps.scrapers.models import ScrapeBatch, ScraperProfile, ScrapeRun, SelectorHealingProposal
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
        extra_kwargs = {  # noqa: RUF012
            "slug": {"required": False},
            "competitor": {"required": False},
            "engine": {"required": False},
        }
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

    def create(self, validated_data: dict[str, Any]) -> ScraperProfile:
        # WHY: The YAML is the source of truth, so slug, engine, schedule and competitor are
        # read from it instead of being sent twice and drifting apart.
        # ЧОМУ: YAML — єдине джерело правди; slug, рушій і конкурент беруться з нього.
        parsed, digest = parse_and_validate_yaml(validated_data["config_yaml"])
        competitor, _ = Competitor.objects.get_or_create(
            slug=parsed.competitor_slug,
            defaults={
                "name": parsed.competitor_name or parsed.competitor_slug.capitalize(),
                "base_url": "http://127.0.0.1:8000",
            },
        )
        return ScraperProfile.objects.create(
            slug=parsed.slug,
            competitor=competitor,
            engine=parsed.engine,
            config_yaml=validated_data["config_yaml"],
            config_hash=digest,
            schedule_cron=parsed.schedule_cron,
            yaml_path=validated_data.get("yaml_path", ""),
            is_enabled=validated_data.get("is_enabled", True),
        )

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


class SelectorPlaygroundRequestSerializer(serializers.Serializer[dict[str, Any]]):
    url = serializers.URLField(required=False, max_length=500)
    html = serializers.CharField(required=False, max_length=1_000_000, trim_whitespace=False)
    engine = serializers.ChoiceField(choices=["HTTPX_BS4", "PLAYWRIGHT"], default="HTTPX_BS4")
    price_source = serializers.ChoiceField(choices=["css", "jsonld"], default="css")
    selectors = serializers.DictField(
        child=serializers.CharField(allow_blank=True, max_length=300),
        required=False,
        default=dict,
    )
    wait_for_selector = serializers.CharField(required=False, allow_blank=True, max_length=300)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if bool(attrs.get("url")) == bool(attrs.get("html")):
            raise serializers.ValidationError("Provide exactly one of 'url' or 'html'.")
        if len(attrs["selectors"]) > 20:
            raise serializers.ValidationError({"selectors": "At most 20 selectors."})
        if attrs["price_source"] == "css" and not any(attrs["selectors"].values()):
            raise serializers.ValidationError({"selectors": "Enter at least one selector."})
        return attrs


class SelectorResultSerializer(serializers.Serializer[dict[str, Any]]):
    name = serializers.CharField()
    selector = serializers.CharField()
    count = serializers.IntegerField()
    values = serializers.ListField(child=serializers.CharField(), required=False)
    markup = serializers.ListField(child=serializers.CharField(), required=False)
    parsed_price = serializers.CharField(allow_null=True, required=False)
    error = serializers.CharField(allow_blank=True)


class SelectorPlaygroundResponseSerializer(serializers.Serializer[dict[str, Any]]):
    origin = serializers.ChoiceField(choices=["url", "html"])
    http_status = serializers.IntegerField(allow_null=True)
    html_bytes = serializers.IntegerField()
    timings_ms = serializers.DictField(child=serializers.IntegerField())
    results = SelectorResultSerializer(many=True)
    offer = serializers.DictField(allow_null=True)
    offer_error = serializers.CharField(allow_blank=True)


class ScrapeBatchCreateSerializer(serializers.Serializer[dict[str, Any]]):
    scope = serializers.ChoiceField(choices=ScrapeBatch.Scope.choices)
    listing_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, max_length=500
    )
    competitor = serializers.UUIDField(required=False)
    category = serializers.CharField(required=False, max_length=80)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        scope = attrs["scope"]
        required = {
            ScrapeBatch.Scope.LISTINGS: "listing_ids",
            ScrapeBatch.Scope.COMPETITOR: "competitor",
            ScrapeBatch.Scope.CATEGORY: "category",
        }.get(scope)
        if required and not attrs.get(required):
            raise serializers.ValidationError({required: f"Required when scope is {scope}."})
        return attrs


class ScrapeBatchSerializer(serializers.ModelSerializer[ScrapeBatch]):
    counts = serializers.SerializerMethodField()
    finished = serializers.SerializerMethodField()
    progress_pct = serializers.SerializerMethodField()
    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True, default=None
    )

    class Meta:
        model = ScrapeBatch
        fields = (
            "id",
            "scope",
            "scope_value",
            "total",
            "counts",
            "finished",
            "progress_pct",
            "created_by_username",
            "created_at",
        )
        read_only_fields = fields

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._count_cache: dict[str, dict[str, int]] = {}

    def _counts(self, obj: ScrapeBatch) -> dict[str, int]:
        """One aggregate query per batch, shared by the three computed fields."""
        key = str(obj.pk)
        if key not in self._count_cache:
            rows = obj.runs.values("status").annotate(n=Count("id"))
            self._count_cache[key] = {row["status"]: row["n"] for row in rows}
        return self._count_cache[key]

    def get_counts(self, obj: ScrapeBatch) -> dict[str, int]:
        return self._counts(obj)

    def get_finished(self, obj: ScrapeBatch) -> bool:
        counts = self._counts(obj)
        return not counts.get("QUEUED") and not counts.get("RUNNING")

    def get_progress_pct(self, obj: ScrapeBatch) -> int:
        if not obj.total:
            return 100
        counts = self._counts(obj)
        unfinished = counts.get("QUEUED", 0) + counts.get("RUNNING", 0)
        return round((obj.total - unfinished) / obj.total * 100)


class SelectorHealingProposalSerializer(serializers.ModelSerializer[SelectorHealingProposal]):
    profile_slug = serializers.CharField(source="profile.slug", read_only=True)

    class Meta:
        model = SelectorHealingProposal
        fields = (
            "id", "profile", "profile_slug", "run", "selector_name", "old_selector",
            "new_selector", "source", "confidence", "extracted_value", "validation_note",
            "yaml_diff", "status", "decided_at", "pull_request_url", "created_at",
        )  # fmt: skip
        read_only_fields = fields


class HealingApproveSerializer(serializers.Serializer[dict[str, Any]]):
    open_pull_request = serializers.BooleanField(default=False)
