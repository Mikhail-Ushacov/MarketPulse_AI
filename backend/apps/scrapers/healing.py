"""Propose replacements for CSS selectors that stopped matching after a site redesign.

Two strategies run in order. The heuristic is free and deterministic: it looks for the node
that still shows (roughly) the last price we knew and derives a stable selector for it.
Only when that fails is Gemini asked, with a sanitised, size-capped copy of the page.
Every candidate is validated against the saved DOM before a human ever sees it.
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import soupsieve
from bs4 import BeautifulSoup, Comment, Tag
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from apps.accounts.models import User
from apps.ai_advisor.exceptions import AINotConfiguredError, AIProviderError
from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.scrapers.models import ScraperProfile, ScrapeRun, SelectorHealingProposal
from apps.scrapers.parsers import parse_decimal_price

# A candidate must land within this fraction of the last known price to count as the price node.
PRICE_TOLERANCE = Decimal("0.40")
MAX_DOM_CHARS = 24_000
_KEPT_ATTRS = ("id", "class", "itemprop", "role", "data-testid", "data-price", "data-sku")
_UNSTABLE_CLASS = re.compile(r"\d{3,}|^[a-z]{1,2}[A-Z0-9_-]{5,}$|^css-|^_|^sc-")


class HealingStateError(DomainError):
    status_code = 409
    code = "INVALID_PROPOSAL_STATE"
    title = "Proposal is not pending"


class GeminiSelectorFix(BaseModel):
    selector: str = Field(min_length=1, max_length=300)
    reasoning: str = Field(max_length=400)


@dataclass(frozen=True)
class Candidate:
    selector: str
    source: str
    confidence: float
    value: Decimal | None
    note: str


# --- DOM helpers -------------------------------------------------------------------


def sanitize_dom(html: str) -> str:
    """Strip everything a model does not need to find a price node, then cap the size."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "svg", "noscript", "iframe", "link", "meta", "head"]):
        tag.decompose()
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    for tag in soup.find_all(True):
        tag.attrs = {k: v for k, v in tag.attrs.items() if k in _KEPT_ATTRS}
    compact = re.sub(r"\s+", " ", str(soup))
    return compact[:MAX_DOM_CHARS]


def _stable_classes(tag: Tag) -> list[str]:
    classes = tag.get("class") or []
    return [c for c in classes if isinstance(c, str) and not _UNSTABLE_CLASS.search(c)]


def _is_unique(soup: BeautifulSoup, selector: str, element: Tag) -> bool:
    try:
        matches = soup.select(selector)
    except soupsieve.SelectorSyntaxError:
        return False
    return len(matches) == 1 and matches[0] is element


def _own_selector(tag: Tag) -> str:
    stable = _stable_classes(tag)
    if tag.get("itemprop"):
        return f'{tag.name}[itemprop="{tag["itemprop"]}"]'
    if tag.get("data-testid"):
        return f'{tag.name}[data-testid="{tag["data-testid"]}"]'
    if stable:
        return tag.name + "".join(f".{c}" for c in stable[:2])
    return tag.name


def build_selector(soup: BeautifulSoup, element: Tag) -> str | None:
    """Shortest selector that matches exactly `element`, built from stable attributes only."""
    if element.get("id") and _is_unique(soup, f"#{element['id']}", element):
        return f"#{element['id']}"

    parts = [_own_selector(element)]
    node: Tag | None = element
    for _ in range(4):
        if _is_unique(soup, " ".join(reversed(parts)), element):
            return " ".join(reversed(parts))
        node = node.parent if node and isinstance(node.parent, Tag) else None
        if node is None or node.name in {"[document]", "html"}:
            break
        parts.append(_own_selector(node))
    full = " ".join(reversed(parts))
    return full if _is_unique(soup, full, element) else None


# --- candidates --------------------------------------------------------------------


def _within_tolerance(value: Decimal, reference: Decimal) -> bool:
    return abs(value - reference) <= reference * PRICE_TOLERANCE


def validate_selector(
    html: str, selector: str, reference_price: Decimal | None
) -> tuple[bool, Decimal | None, str]:
    """Check that `selector` matches, parses as a price and is plausible against history."""
    soup = BeautifulSoup(html, "html.parser")
    try:
        node = soup.select_one(selector)
    except soupsieve.SelectorSyntaxError:
        return False, None, "Not a valid CSS selector."
    if node is None:
        return False, None, "Selector matches nothing in the saved page."
    value = parse_decimal_price(node.get_text(" ", strip=True))
    if value is None:
        return False, None, "Matched text is not a price."
    if reference_price is not None and not _within_tolerance(value, reference_price):
        return False, value, f"{value} is far from the last known price {reference_price}."
    return True, value, "Matches and agrees with the last known price."


def heuristic_price_candidate(html: str, reference_price: Decimal | None) -> Candidate | None:
    """Find the leaf node whose text is closest to the last known price."""
    if reference_price is None:
        return None
    soup = BeautifulSoup(html, "html.parser")
    ranked: list[tuple[Decimal, int, Tag]] = []
    for tag in soup.find_all(True):
        if tag.find(True) is not None and tag.name not in {"span", "b", "strong", "p", "div"}:
            continue
        if any(isinstance(c, Tag) and parse_decimal_price(c.get_text()) for c in tag.children):
            continue  # a child holds the price; prefer the narrower node
        value = parse_decimal_price(tag.get_text(" ", strip=True))
        if value is None or not _within_tolerance(value, reference_price):
            continue
        labels = " ".join([*_stable_classes(tag), str(tag.get("itemprop", ""))])
        hint = 0 if "price" in labels else 1
        ranked.append((abs(value - reference_price), hint, tag))
    if not ranked:
        return None
    ranked.sort(key=lambda r: (r[1], r[0]))
    _, hint, best = ranked[0]
    selector = build_selector(soup, best)
    if selector is None:
        return None
    ok, value, note = validate_selector(html, selector, reference_price)
    if not ok:
        return None
    return Candidate(selector, "HEURISTIC", 0.9 if hint == 0 else 0.7, value, note)


def gemini_candidate(
    html: str, *, selector_name: str, old_selector: str, reference_price: Decimal | None
) -> Candidate | None:
    api_key = str(getattr(settings, "GEMINI_API_KEY", "")).strip()
    if not api_key:
        raise AINotConfiguredError("GEMINI_API_KEY is not set; only the DOM heuristic was tried.")
    prompt = (
        "A web scraper's CSS selector stopped matching after the site changed its layout.\n"
        f"Selector name: {selector_name}\nOld selector: {old_selector}\n"
        f"Last known price: {reference_price}\n"
        "Return one CSS selector that matches exactly the element holding the product "
        f"{selector_name.replace('_', ' ')} in the HTML below. Prefer ids, itemprop and "
        "semantic class names; avoid generated class names and positional selectors.\n\n"
        f"HTML:\n{sanitize_dom(html)}"
    )
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=str(getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")),
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=GeminiSelectorFix,
                temperature=0.0,
            ),
        )
        fix = GeminiSelectorFix.model_validate_json(response.text or "{}")
    except Exception as exc:
        raise AIProviderError(f"Gemini selector request failed: {exc}") from exc
    ok, value, note = validate_selector(html, fix.selector, reference_price)
    if not ok:
        return None
    return Candidate(fix.selector, "GEMINI", 0.6, value, f"{note} {fix.reasoning}".strip())


# --- YAML editing ------------------------------------------------------------------


def replace_selector_in_yaml(yaml_text: str, name: str, old: str, new: str) -> str:
    """Swap one selector value in place so comments and ordering survive."""
    pattern = re.compile(
        rf"^(\s*{re.escape(name)}\s*:\s*)(\"[^\"]*\"|'[^']*'|[^#\n]+?)([ \t]*(?:#.*)?)$",
        re.MULTILINE,
    )
    replaced = False

    def swap(match: re.Match[str]) -> str:
        nonlocal replaced
        current = match.group(2).strip().strip("'\"")
        if replaced or current != old:
            return match.group(0)
        replaced = True
        return f"{match.group(1)}{json.dumps(new, ensure_ascii=False)}{match.group(3)}"

    updated = pattern.sub(swap, yaml_text)
    if not replaced:
        raise DomainError(f"Selector '{name}: {old}' was not found in the profile YAML.")
    return updated


def make_diff(old_yaml: str, new_yaml: str, name: str) -> str:
    return "".join(
        difflib.unified_diff(
            old_yaml.splitlines(keepends=True),
            new_yaml.splitlines(keepends=True),
            fromfile=f"{name}.yaml (current)",
            tofile=f"{name}.yaml (proposed)",
        )
    )


# --- orchestration -----------------------------------------------------------------


def _load_dom(run: ScrapeRun) -> str | None:
    if not run.dom_snippet_path:
        return None
    path = Path(settings.MEDIA_ROOT) / run.dom_snippet_path
    return path.read_text(encoding="utf-8") if path.exists() else None


def propose_selector_fix(
    run: ScrapeRun, *, selector_name: str, old_selector: str
) -> SelectorHealingProposal | None:
    """Create a pending proposal for a broken selector, or None when nothing validated."""
    html = _load_dom(run)
    listing = run.listing
    if html is None or listing is None:
        return None
    if SelectorHealingProposal.objects.filter(
        profile=run.profile, selector_name=selector_name,
        old_selector=old_selector, status=SelectorHealingProposal.Status.PENDING,
    ).exists():  # fmt: skip
        return None

    reference = listing.last_price
    candidate: Candidate | None = None
    if selector_name == "price":
        candidate = heuristic_price_candidate(html, reference)
    if candidate is None:
        try:
            candidate = gemini_candidate(
                html, selector_name=selector_name, old_selector=old_selector,
                reference_price=reference,
            )  # fmt: skip
        except AINotConfiguredError:
            candidate = None
    if candidate is None:
        return None

    old_yaml = run.profile.config_yaml
    new_yaml = replace_selector_in_yaml(old_yaml, selector_name, old_selector, candidate.selector)
    return SelectorHealingProposal.objects.create(
        profile=run.profile,
        run=run,
        selector_name=selector_name,
        old_selector=old_selector,
        new_selector=candidate.selector,
        source=candidate.source,
        confidence=candidate.confidence,
        extracted_value=str(candidate.value or ""),
        validation_note=candidate.note[:300],
        yaml_diff=make_diff(old_yaml, new_yaml, run.profile.slug),
    )


@transaction.atomic
def apply_proposal(
    proposal: SelectorHealingProposal, *, actor: User, open_pull_request: bool = False
) -> SelectorHealingProposal:
    """Write the approved selector into the profile (DB and YAML file) and re-run the scrape."""
    from apps.scrapers.services import parse_and_validate_yaml

    proposal = SelectorHealingProposal.objects.select_for_update().get(pk=proposal.pk)
    if proposal.status != SelectorHealingProposal.Status.PENDING:
        raise HealingStateError(f"Proposal is already {proposal.status}.")
    profile = ScraperProfile.objects.select_for_update().get(pk=proposal.profile_id)

    new_yaml = replace_selector_in_yaml(
        profile.config_yaml, proposal.selector_name, proposal.old_selector, proposal.new_selector
    )
    _, digest = parse_and_validate_yaml(new_yaml)  # never store a config that would not load
    profile.config_yaml, profile.config_hash = new_yaml, digest
    profile.save(update_fields=["config_yaml", "config_hash", "updated_at"])
    _write_yaml_file(profile, proposal)

    if open_pull_request:
        from apps.integrations.services.github_service import open_selector_fix_pull_request

        proposal.pull_request_url = open_selector_fix_pull_request(profile, proposal)

    proposal.status = SelectorHealingProposal.Status.APPLIED
    proposal.decided_by, proposal.decided_at = actor, timezone.now()
    proposal.save()
    record_audit(
        "selector.healed", actor=actor, target=proposal,
        metadata={"profile": profile.slug, "selector": proposal.selector_name},
    )  # fmt: skip
    from functools import partial

    transaction.on_commit(partial(_rescrape, proposal.pk))
    return proposal


def _write_yaml_file(profile: ScraperProfile, proposal: SelectorHealingProposal) -> None:
    """Keep the GitOps file in step with the database; skipped when it is not on disk."""
    if not profile.yaml_path:
        return
    path = Path(settings.REPO_ROOT) / profile.yaml_path
    if not path.exists():
        return
    on_disk = path.read_text(encoding="utf-8")
    try:
        updated = replace_selector_in_yaml(
            on_disk, proposal.selector_name, proposal.old_selector, proposal.new_selector
        )
    except DomainError:
        return  # file drifted from the stored config; leave it for a manual sync
    path.write_text(updated, encoding="utf-8")


def _rescrape(proposal_id: UUID) -> None:
    from apps.scrapers.tasks import run_listing_scrape_task

    proposal = SelectorHealingProposal.objects.select_related("run__listing").get(pk=proposal_id)
    listing = proposal.run.listing if proposal.run else None
    if listing is None:
        return
    run = ScrapeRun.objects.create(
        profile=proposal.profile, listing=listing,
        triggered_by=ScrapeRun.TriggeredBy.USER, status=ScrapeRun.Status.QUEUED,
    )  # fmt: skip
    run_listing_scrape_task(str(listing.id), str(run.id))


def reject_proposal(proposal: SelectorHealingProposal, *, actor: User) -> SelectorHealingProposal:
    if proposal.status != SelectorHealingProposal.Status.PENDING:
        raise HealingStateError(f"Proposal is already {proposal.status}.")
    proposal.status = SelectorHealingProposal.Status.REJECTED
    proposal.decided_by, proposal.decided_at = actor, timezone.now()
    proposal.save()
    record_audit("selector.heal_rejected", actor=actor, target=proposal)
    return proposal
