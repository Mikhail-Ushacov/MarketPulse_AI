# MarketPulse AI

E-commerce competitor price monitoring, ScraperOps automation, and price-action mini-CRM built with **Django 6.1 + DRF**, **Huey**, **HTTPX/BeautifulSoup4 + Playwright + Scrapy**, **Gemini AI (`google-genai`)**, **`aiogram 3.x`**, and **React 19 + TypeScript + Vite**.

> **Zero fake simulations:** External integrations (Gemini, GitHub, Google Sheets, Notion, Telegram) execute real API requests and explicitly report missing credentials (`503`) rather than mocking success in runtime. A built-in local **DemoShop Sandbox** (`/sandbox/shop/`) makes every scraper engine 100% reproducible offline.

---

## Key Capabilities

- **3 Scraping Strategies (`BaseScraper`):**
  - `HTTPX + BeautifulSoup4` for fast SSR product pages.
  - `Playwright` (headless Chromium) for JS-hydrated SPAs + automatic PNG proof screenshots.
  - `Scrapy` executed in an isolated child `subprocess` for paginated catalog discovery and auto-linking new SKUs.
- **Declarative YAML Rules + GitOps:** Scraper selectors live in `configs/scrapers/*.yaml`, validated via Pydantic v2 and pushable directly to GitHub via the Contents API.
- **ScraperOps Issue Deduplication:** Broken CSS selectors (`SelectorNotFoundError`) capture DOM excerpts + Playwright screenshots and open deduplicated GitHub Issues using SHA-256 fingerprints.
- **Price-Action Mini-CRM & Gemini Advisor:** Detects competitor undercuts, margin-floor breaches, stock outages, and negative review spikes; enforces a state machine (`NEW -> INVESTIGATING -> ACTION_TAKEN / DISMISSED`) and uses `google-genai` structured JSON outputs with margin-floor guardrails.
- **Signed Webhooks & Exports:** Outbound HMAC-SHA256 webhooks with exponential-backoff retries, Google Sheets price-matrix export, Notion incident digest publishing, and an `IntegrationDeliveryLog` audit table.
- **Decoupled Telegram Bot (`aiogram 3.x`):** Communicates exclusively through Django's `/api/v1/bot/*` endpoints (`X-Bot-Service-Token`) — zero direct SQLite contention.

---

## One-Click Local Setup (Windows / Linux / macOS)

### Prerequisites
- Python **3.12+**
- Node.js **20+**

### Bootstrap
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
playwright install chromium

Push-Location frontend
npm install
Pop-Location