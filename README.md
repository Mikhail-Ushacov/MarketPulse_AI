# MarketPulse AI

[Українська версія](README.uk.md)

Competitor price monitoring for an online shop. It scrapes competitor pages, notices when
a price, stock level or page layout changes, and gives you a queue to react in: reprice with
a margin guard, approve from Telegram, or let a rule do it. When a competitor redesigns a
page and a selector breaks, the system proposes a validated fix as a diff.

![Overview](docs/img/overview.png)

## What is in it

- **Three scraping engines** behind one `BaseScraper` contract: HTTPX + BeautifulSoup for
  server-rendered pages, Playwright for JavaScript pages (with screenshots), and Scrapy in a
  child process for catalog discovery. Selectors live in YAML files validated by Pydantic.
- **Politeness and resilience**: per-competitor rate limiter with jitter, user-agent
  rotation, proxy support, a circuit breaker per profile, and cron schedules per profile.
- **Data quality**: robust z-score quarantine for prices that are probably parse errors,
  promo detection from `old_price`, and perceptual-hash layout drift warnings.
- **Self-healing selectors**: when a selector stops matching, a heuristic (find the node
  holding the last known price) runs first and Gemini second. A candidate is accepted only if
  it parses on the saved DOM and lands within 40 % of the last price. The result is a YAML
  diff you approve, optionally as a GitHub pull request.
- **Repricing**: every price change is a `PriceChangeLog` row with source, actor, approver
  and reason. Margin floor is enforced; an admin can override with a recorded reason.
  Rules (undercut, match, floor plus %) have a dry run. Changes roll back.
- **Incident CRM**: state machine, notes, Gemini advice with the margin floor as a guardrail.
- **Integrations**: signed webhooks with rotation and a grace period, Discord, Telegram
  (approve or reject price changes with inline buttons), Google Sheets, Notion, a weekly
  e-mail digest, XLSX export with a native chart, and CSV/XLSX import with row-level errors.
- **Platform**: RFC 9457 error responses, scoped API keys, idempotency keys, ETag on polled
  endpoints, an audit log, Prometheus metrics and a public status page.
- **Built-in sandbox** with two shops with different markup (one uses JSON-LD and Ukrainian
  number formats), a signed webhook receiver, and a chaos API (latency, 5xx, 429, captcha,
  layout changes) so every feature above can be demonstrated offline.
- **Console UI**: React 19, English and Ukrainian, light and dark, command palette (`Ctrl+K`),
  keyboard navigation (`g p`, `g i`, `?`), kanban with drag and drop, a what-if margin
  simulator, a selector playground and a read-only demo login.

| Products | Incidents |
| --- | --- |
| ![Products](docs/img/products.png) | ![Incidents](docs/img/incidents.png) |

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        SPA[React SPA]
    end
    subgraph Edge
        NGINX[nginx]
    end
    subgraph App
        WEB[Django + DRF<br/>gunicorn]
        WORKER[Huey worker<br/>Playwright]
        BOT[aiogram bot]
    end
    PG[(PostgreSQL)]
    REDIS[(Redis)]
    SPA --> NGINX --> WEB
    WEB --> PG
    WEB -- enqueue --> REDIS
    REDIS --> WORKER
    WORKER --> PG
    BOT -- /api/v1/bot --> WEB
    WORKER -- scrape --> SITES[Competitor sites<br/>and sandbox]
    WORKER -- notify --> OUT[Telegram, Discord,<br/>webhooks, GitHub, Gemini]
```

Locally the same code runs on SQLite (WAL) and `SqliteHuey` with no extra services.
More detail: [docs/architecture.md](docs/architecture.md), decisions in [docs/adr](docs/adr).

## Quick start

### With Docker

```bash
cp .env.example .env          # set DJANGO_SECRET_KEY; DEMO_MODE=true enables the demo login
docker compose up --build
```

Open http://localhost:8080. The `migrate` service seeds demo data and the accounts
`admin` / `admin12345` and `operator` / `operator12345`. These are demo credentials:
change them or do not seed in a real deployment. Optional profiles: `--profile bot`
(Telegram bot) and `--profile dev` (Mailpit on http://localhost:8025).

### Without Docker (Windows, Linux, macOS)

Requires Python 3.12+ and Node 20+.

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
playwright install chromium
(cd frontend && npm install)
python scripts/dev.py
```

`scripts/dev.py` creates `.env`, migrates, seeds, and starts the API (:8000), the Huey
worker and Vite (:5173).

## Using the API

Interactive reference: `/api/docs/`. Keys are created under *API keys* in the console.

```bash
curl -H "X-API-Key: $KEY" http://localhost:8080/api/v1/catalog/products/?search=Dell
curl -X POST -H "Authorization: Bearer $JWT" -H "Idempotency-Key: $(uuidgen)" \
     -H "Content-Type: application/json" \
     -d '{"product":"<uuid>","new_price":"23490.00"}' \
     http://localhost:8080/api/v1/crm/price-changes/propose/
```

Webhook verification, errors and idempotency are described in [docs/api.md](docs/api.md).
A [Bruno](https://www.usebruno.com/) collection is in `api/bruno`.

## Development

```bash
ruff check backend bot scripts && ruff format --check backend bot scripts
mypy backend bot scripts
pytest                                  # SQLite in memory
TEST_DATABASE_URL=postgres://... pytest # Postgres
cd frontend && npm run typecheck && npm run lint && npm run test && npm run build
python scripts/screenshots.py           # refresh docs/img from a running dev stack
```

After an API change: `python scripts/generate_types.py` regenerates `frontend/openapi.yaml`
and `frontend/src/api/schema.d.ts`. UI strings live in `frontend/src/i18n`; run
`npm run i18n:extract` after adding `t("key", "English default")` calls and add the Ukrainian
text to `uk.json`; a test fails if a key is missing.

## Configuration

All settings are environment variables; see [.env.example](.env.example). Integrations that
are not configured return `503` with the names of the missing variables instead of
pretending to succeed. `GET /api/v1/health/` reports which ones are ready.

## License

MIT, see [LICENSE](LICENSE).
