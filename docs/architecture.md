# Architecture

## Processes

| Process | Role | Notes |
| --- | --- | --- |
| `web` | Django + DRF API, admin, sandbox shops | gunicorn `gthread`, no browser installed |
| `worker` | Huey consumer: scrapes, notifications, rollups, digest | image includes Chromium for Playwright |
| `bot` | aiogram long polling | talks to `web` over `/api/v1/bot/*`, never to the database |
| `nginx` | serves the SPA and static files, proxies `/api`, `/admin`, `/sandbox` | rate limits login and API |

The split exists because the `web` image stays small and quick to start, while only the
worker pays for Chromium.

## Backend layout

Each Django app owns one concern: `accounts` (users, API keys, preferences), `catalog`
(products, listings, snapshots, import/export, matching, retention), `scrapers` (profiles,
engines, anti-bot, circuit breaker, healing, batches), `crm` (incidents, repricing),
`integrations` (webhooks, Discord, Telegram, Sheets, Notion, digest), `ai_advisor`, `sandbox`,
`ops` (metrics, status) and `common` (errors, audit, routing, permissions).

URLs are auto-mounted: an app's `urls.py` declares `VIEWSETS` and/or `urlpatterns`, and
`apps/common/routing.py` registers them under `/api/v1/`.

## A scrape, end to end

1. A cron-due profile, a manual trigger or a batch enqueues `run_listing_scrape_task`.
2. The profile's circuit breaker and the competitor's rate limiter are checked first.
3. The engine fetches and parses. The parsed price goes through quarantine (robust z-score),
   promo detection and, for Playwright, a perceptual hash of the screenshot.
4. A `PriceSnapshot` is stored; changes open a `PriceIncident` and notify subscribers.
5. If the selector no longer matches, `propose_selector_fix_task` builds a diff proposal.

## Data retention

Raw snapshots are kept 90 days. A nightly task rolls older ones into `PriceDailyAggregate`
(min, max, average, close); long chart ranges read the aggregates.

## Frontend

React 19 with TanStack Query for server state and Zustand for session and theme. Routes are
lazy. Types come from the OpenAPI schema (`openapi-typescript`), so a backend change that
breaks the UI fails `tsc`. Filters live in the URL. Polling interval adapts: 2 s while a batch
runs, 15 s otherwise, and none while the tab is hidden.
