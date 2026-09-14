# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/). Versions follow SemVer.

## [Unreleased]

### Added
- Production stack: multi-stage Dockerfile, Compose with Postgres, Redis, nginx, Mailpit,
  `settings/prod.py`, JSON logs, optional Sentry.
- CI matrix on SQLite and Postgres, Playwright smoke and accessibility scan, image publishing,
  Dependabot and CodeQL.
- API reference at `/api/docs/`, Bruno collection, k6 scenario.
- Authenticator-app two-factor sign-in with recovery codes, and a session list with revoke.
- Per-user watchlist with its own undercut threshold, shown on the overview.
- `uv.lock`; the Docker image installs from it.
- Responsive tables (stacked cards on phones), tooltips on actions the demo role cannot use.
- Read-only `VIEWER` role and demo login (`DEMO_MODE`).
- New console UI with English and Ukrainian, dark theme, command palette, kanban, what-if
  simulator, selector playground, ops metrics, chaos control, webhook sink inspector, API key
  manager and audit log.

### Earlier work (pre-release, grouped by theme)

#### Repricing, healing and data exchange
- Repricing approvals with margin guard and rollback; rules with dry run.
- Self-healing selectors with YAML diff and optional pull request.
- Bulk CSV/XLSX import, styled Excel export, fuzzy product matching, market price index.
- Discord and Telegram approvals, weekly e-mail digest, webhook secret rotation.

#### Platform and ScraperOps
- Selector playground, batch scrape, idempotency keys, ETag, ops metrics, public status page.
- Anti-bot controls, circuit breaker, cron schedules, price quarantine, promo and layout drift detection.
- RFC 9457 errors, scoped API keys, audit log, second sandbox shop and chaos API.
