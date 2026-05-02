"""Real GitHub REST v3 integrations: ScraperOps Issue creation & GitOps YAML push."""

from __future__ import annotations

import base64
import hashlib
import time
from typing import Any

import httpx
from django.conf import settings
from django.utils import timezone

from apps.integrations.exceptions import (
    IntegrationDeliveryError,
    IntegrationNotConfiguredError,
)
from apps.integrations.models import GitHubIssueRecord, IntegrationDeliveryLog
from apps.integrations.services.common import log_delivery
from apps.scrapers.models import ScraperProfile, ScrapeRun

_GITHUB_API_BASE = "https://api.github.com"


def _require_github_config() -> tuple[str, str]:
    token = str(getattr(settings, "GITHUB_TOKEN", "")).strip()
    repo = str(getattr(settings, "GITHUB_REPO", "")).strip()
    missing: list[str] = []
    if not token:
        missing.append("GITHUB_TOKEN")
    if not repo:
        missing.append("GITHUB_REPO")
    if missing:
        raise IntegrationNotConfiguredError("GitHub", missing)
    return token, repo


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def open_or_update_scraper_issue(
    *,
    profile: ScraperProfile,
    run: ScrapeRun,
    selector_name: str,
    selector_value: str,
    dom_snippet: str = "",
) -> GitHubIssueRecord:
    """Open a deduplicated GitHub Issue (or post a repeat-failure comment) on DOM drift."""
    token, repo = _require_github_config()
    raw_fp = f"{profile.slug}:{selector_name}:{selector_value}"
    fingerprint = hashlib.sha256(raw_fp.encode("utf-8")).hexdigest()

    existing = GitHubIssueRecord.objects.filter(
        fingerprint=fingerprint,
        state=GitHubIssueRecord.State.OPEN,
    ).first()

    target_url = run.listing.url if run.listing else "N/A"
    started = time.perf_counter()

    if existing is not None:
        comment_url = f"{_GITHUB_API_BASE}/repos/{repo}/issues/{existing.issue_number}/comments"
        body = (
            f"Repeated `SelectorNotFoundError` detected.\n"
            f"- **Run ID:** `{run.id}`\n"
            f"- **URL:** {target_url}\n"
            f"- **Selector (`{selector_name}`):** `{selector_value}`\n"
            f"- **Error:** {run.error_message}"
        )
        payload: dict[str, Any] = {"body": body}
        with httpx.Client(timeout=15.0, headers=_github_headers(token)) as client:
            resp = client.post(comment_url, json=payload)
        latency = int((time.perf_counter() - started) * 1000)

        if resp.status_code >= 400:
            log_delivery(
                provider=IntegrationDeliveryLog.Provider.GITHUB_ISSUE,
                event_name="scraper.issue_comment",
                target=comment_url,
                status=IntegrationDeliveryLog.Status.FAILED,
                http_status=resp.status_code,
                request_payload=payload,
                response_excerpt=resp.text,
                latency_ms=latency,
            )
            raise IntegrationDeliveryError(
                f"GitHub issue comment failed ({resp.status_code}): {resp.text[:300]}",
                http_status=resp.status_code,
            )

        log_delivery(
            provider=IntegrationDeliveryLog.Provider.GITHUB_ISSUE,
            event_name="scraper.issue_comment",
            target=existing.issue_url,
            status=IntegrationDeliveryLog.Status.DELIVERED,
            http_status=resp.status_code,
            request_payload=payload,
            response_excerpt=resp.text[:500],
            latency_ms=latency,
        )
        return existing

    issues_url = f"{_GITHUB_API_BASE}/repos/{repo}/issues"
    labels = list(getattr(settings, "GITHUB_SCRAPEROPS_LABELS", ["scraper-broken", "automated"]))
    snippet_preview = dom_snippet[:1200] if dom_snippet else "(DOM snippet unavailable)"
    issue_body = (
        f"## ScraperOps Alert: Broken CSS Selector\n\n"
        f"- **Profile:** `{profile.slug}` (`{profile.engine}`)\n"
        f"- **Run ID:** `{run.id}`\n"
        f"- **Target URL:** {target_url}\n"
        f"- **Broken Selector (`{selector_name}`):** `{selector_value}`\n"
        f"- **Fingerprint:** `{fingerprint[:16]}`\n\n"
        f"### DOM Excerpt\n```html\n{snippet_preview}\n```\n"
    )
    issue_payload: dict[str, Any] = {
        "title": f"[ScraperOps] Selector '{selector_name}' broken on {profile.slug}",
        "body": issue_body,
        "labels": labels,
    }

    with httpx.Client(timeout=15.0, headers=_github_headers(token)) as client:
        resp = client.post(issues_url, json=issue_payload)
    latency = int((time.perf_counter() - started) * 1000)

    if resp.status_code >= 400:
        log_delivery(
            provider=IntegrationDeliveryLog.Provider.GITHUB_ISSUE,
            event_name="scraper.issue_created",
            target=issues_url,
            status=IntegrationDeliveryLog.Status.FAILED,
            http_status=resp.status_code,
            request_payload={"title": issue_payload["title"], "labels": labels},
            response_excerpt=resp.text,
            latency_ms=latency,
        )
        raise IntegrationDeliveryError(
            f"GitHub create issue failed ({resp.status_code}): {resp.text[:300]}",
            http_status=resp.status_code,
        )

    data = resp.json()
    record = GitHubIssueRecord.objects.create(
        fingerprint=fingerprint,
        scraper_profile=profile,
        issue_number=int(data["number"]),
        issue_url=str(data["html_url"]),
        state=GitHubIssueRecord.State.OPEN,
    )
    log_delivery(
        provider=IntegrationDeliveryLog.Provider.GITHUB_ISSUE,
        event_name="scraper.issue_created",
        target=record.issue_url,
        status=IntegrationDeliveryLog.Status.DELIVERED,
        http_status=resp.status_code,
        request_payload={"title": issue_payload["title"], "issue_number": record.issue_number},
        response_excerpt=record.issue_url,
        latency_ms=latency,
    )
    return record


def push_scraper_yaml_to_github(profile: ScraperProfile) -> dict[str, Any]:
    """Commit and push ScraperProfile YAML configuration to GitHub Contents API."""
    token, repo = _require_github_config()
    repo_path = (profile.yaml_path or f"configs/scrapers/{profile.slug}.yaml").lstrip("/")
    contents_url = f"{_GITHUB_API_BASE}/repos/{repo}/contents/{repo_path}"

    started = time.perf_counter()
    with httpx.Client(timeout=15.0, headers=_github_headers(token)) as client:
        existing_sha: str | None = None
        get_resp = client.get(contents_url)
        if get_resp.status_code == 200:
            existing_sha = str(get_resp.json().get("sha", ""))
        elif get_resp.status_code != 404:
            latency = int((time.perf_counter() - started) * 1000)
            log_delivery(
                provider=IntegrationDeliveryLog.Provider.GITHUB_YAML,
                event_name="gitops.yaml_lookup",
                target=contents_url,
                status=IntegrationDeliveryLog.Status.FAILED,
                http_status=get_resp.status_code,
                response_excerpt=get_resp.text,
                latency_ms=latency,
            )
            raise IntegrationDeliveryError(
                f"GitHub contents lookup failed ({get_resp.status_code}): {get_resp.text[:300]}",
                http_status=get_resp.status_code,
            )

        encoded = base64.b64encode(profile.config_yaml.encode("utf-8")).decode("ascii")
        put_payload: dict[str, Any] = {
            "message": f"chore(scrapers): sync {profile.slug}.yaml [skip ci]",
            "content": encoded,
        }
        if existing_sha:
            put_payload["sha"] = existing_sha

        put_resp = client.put(contents_url, json=put_payload)

    latency = int((time.perf_counter() - started) * 1000)
    if put_resp.status_code >= 400:
        log_delivery(
            provider=IntegrationDeliveryLog.Provider.GITHUB_YAML,
            event_name="gitops.yaml_pushed",
            target=contents_url,
            status=IntegrationDeliveryLog.Status.FAILED,
            http_status=put_resp.status_code,
            request_payload={"path": repo_path, "hash": profile.config_hash},
            response_excerpt=put_resp.text,
            latency_ms=latency,
        )
        raise IntegrationDeliveryError(
            f"GitHub YAML push failed ({put_resp.status_code}): {put_resp.text[:300]}",
            http_status=put_resp.status_code,
        )

    res_json = put_resp.json()
    commit_sha = str(res_json.get("commit", {}).get("sha", ""))
    html_url = str(res_json.get("content", {}).get("html_url", contents_url))

    profile.last_synced_to_git_at = timezone.now()
    profile.save(update_fields=["last_synced_to_git_at", "updated_at"])

    log_delivery(
        provider=IntegrationDeliveryLog.Provider.GITHUB_YAML,
        event_name="gitops.yaml_pushed",
        target=html_url,
        status=IntegrationDeliveryLog.Status.DELIVERED,
        http_status=put_resp.status_code,
        request_payload={"path": repo_path, "config_hash": profile.config_hash},
        response_excerpt=f"commit={commit_sha}",
        latency_ms=latency,
    )
    return {"path": repo_path, "commit_sha": commit_sha, "html_url": html_url}


def open_selector_fix_pull_request(profile: ScraperProfile, proposal: Any) -> str:
    """Push the healed YAML to a new branch and open a pull request. Returns its URL.

    WHY: A selector change alters what we monitor, so it goes through review instead of
    landing on the default branch directly.
    ЧОМУ: Зміна селектора впливає на моніторинг, тому вона йде через рев'ю, а не напряму в main.
    """
    token, repo = _require_github_config()
    repo_path = (profile.yaml_path or f"configs/scrapers/{profile.slug}.yaml").lstrip("/")
    branch = f"scraperops/heal-{profile.slug}-{proposal.selector_name}-{str(proposal.pk)[:8]}"
    api = f"{_GITHUB_API_BASE}/repos/{repo}"

    with httpx.Client(timeout=20.0, headers=_github_headers(token)) as client:
        repo_info = client.get(api)
        repo_info.raise_for_status()
        default_branch = repo_info.json()["default_branch"]
        head = client.get(f"{api}/git/ref/heads/{default_branch}")
        head.raise_for_status()
        ref = client.post(
            f"{api}/git/refs",
            json={"ref": f"refs/heads/{branch}", "sha": head.json()["object"]["sha"]},
        )
        existing = client.get(f"{api}/contents/{repo_path}", params={"ref": default_branch})
        payload: dict[str, Any] = {
            "message": f"fix(scrapers): repair {proposal.selector_name} for {profile.slug}",
            "content": base64.b64encode(profile.config_yaml.encode("utf-8")).decode("ascii"),
            "branch": branch,
        }
        if existing.status_code == 200:
            payload["sha"] = existing.json()["sha"]
        put = client.put(f"{api}/contents/{repo_path}", json=payload)
        pr = client.post(
            f"{api}/pulls",
            json={
                "title": f"Repair `{proposal.selector_name}` selector for {profile.slug}",
                "head": branch,
                "base": default_branch,
                "body": (
                    f"Proposed by {proposal.source.lower()} after a selector stopped matching.\n\n"
                    f"```diff\n{proposal.yaml_diff}\n```\n"
                    f"Extracted value on the saved page: `{proposal.extracted_value}`."
                ),
            },
        )
    for step, resp in (("branch", ref), ("commit", put), ("pull request", pr)):
        if resp.status_code >= 400:
            raise IntegrationDeliveryError(
                f"GitHub {step} failed ({resp.status_code}): {resp.text[:300]}",
                http_status=resp.status_code,
            )
    return str(pr.json()["html_url"])
