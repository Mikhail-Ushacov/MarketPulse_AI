# Архітектурний гайд MarketPulse AI

Цей документ описує інженерні рішення, закладені в проєкт, та обґрунтування вибору інструментів.

## 1. Конкурентність SQLite та черги без Docker на Windows

- **Проблема:** `django-q2` використовує Unix `os.fork()`, тому пул воркерів на Windows не працює в асинхронному режимі. Крім того, одночасний запис у `db.sqlite3` із вебсервера та воркерів без WAL викликає `database is locked`.
- **Рішення:**
  1. Сигнал `connection_created` у `backend/config/sqlite_setup.py` автоматично вмикає `PRAGMA journal_mode=WAL;`, `synchronous=NORMAL;`, `busy_timeout=20000;` та `foreign_keys=ON;`.
  2. Черга фонових задач працює на **Huey (`SqliteHuey`)** в окремому файлі `huey.sqlite3` у багатопотоковому режимі (`run_huey -k thread -w 4`), із явним `immediate=False` у `settings/base.py` (інакше `djhuey` при `DEBUG=True` ігнорує чергу).

## 2. Ізоляція скраперів (Strategy + Subprocess)

Усі точкові скрапери реалізують єдиний контракт `BaseScraper` (`apps/scrapers/engines/base.py`):
- **`HttpxBs4Scraper`:** синхронний `httpx.Client` + `BeautifulSoup4` (`lxml`) для SSR-сторінок.
- **`PlaywrightScraper`:** кожного виклику створює ізольований `sync_playwright()` (ніколи не кешується між потоками Huey) та примусово встановлює `WindowsProactorEventLoopPolicy` на Windows. При таймауті або зміні верстки робить PNG-скриншот стану сторінки та знімає DOM-сніпет.
- **`ScrapyRunner`:** Twisted-реактор у `Scrapy` не можна перезапускати в одному процесі (`ReactorNotRestartable`), тому `CatalogDiscoverySpider` запускається через `subprocess.run` (`apps/scrapers/scrapy_project/run_spider.py`) з обміном через JSON.

## 3. Автореєстрація маршрутів через реєстр Django

`backend/apps/common/routing.py` використовує `django.apps.apps.get_app_configs()` та `module_has_submodule`:
- Локальні додатки з `VIEWSETS` + `API_NAMESPACE` автоматично реєструються в єдиний DRF `DefaultRouter` під `/api/v1/`.
- Додатки з `urlpatterns` + `URL_PREFIX` монтуються через `include()`.
- При конфлікті `prefix` або `basename` викидається `ImproperlyConfigured` на старті.

## 4. Надійність інтеграцій, AI та безпека

- **Чесна поведінка без ключів:** жодних імітованих доставок. Якщо ключ відсутній у `.env`, API повертає `503` із переліком відсутніх змінних, а `GET /api/v1/health/` відображає readiness кожного провайдера.
- **Транзакційні межі:** фонові задачі сповіщень (`dispatch_incident_notifications_task`, `dispatch_github_scraperops_task`) ставляться в чергу виключно через `transaction.on_commit(partial(...))`, щоб воркер не прочитав неіснуючий запис до коміту.
- **Дедуплікація GitHub Issues:** при `SelectorNotFoundError` рахується SHA-256 fingerprint (`profile:selector_name:selector_value`), що гарантує один відкритий Issue на одну поломку (наступні падіння додають коментар).
- **Gemini Margin Guardrail:** `AIRecommendation` додатково перевіряє запропоновану LLM ціну проти `cost_price * (1 + min_margin_pct / 100)` і позначає прапорець `respects_margin_floor`.
- **Single-flight JWT Refresh на Frontend:** `openapi-fetch` middleware у `frontend/src/api/client.ts` клонує запити в `onRequest` та об'єднує паралельні `401` у єдиний запит оновлення токена.

## 8. Процеси та розгортання

- `web` (gunicorn `gthread`, без браузера), `worker` (Huey + Chromium для Playwright), `bot`
  (aiogram, спілкується лише з `web`) і `nginx` (SPA, статика, проксі, ліміти запитів).
  Образ `web` лишається малим, а Chromium потрібен тільки воркеру.
- Локально — SQLite (WAL) і `SqliteHuey`; у `settings/prod.py` — Postgres (`DATABASE_URL`) і
  Redis (`REDIS_URL`) для кешу та Huey. `SqliteHuey` не можна ділити між контейнерами.
- Сирі знімки цін зберігаються 90 днів, далі нічна задача згортає їх у `PriceDailyAggregate`.

## 9. Якість даних і самовідновлення

- Ціна, що різко відхиляється від історії лістингу (robust z-score за MAD), потрапляє в
  карантин замість створення хибного інциденту.
- Коли селектор ламається, спершу працює евристика без ШІ (вузол з останньою відомою ціною),
  потім Gemini. Кандидата приймають лише після перевірки на збереженому DOM і в межах ±40 %
  від останньої ціни. Результат — YAML-diff для погодження людиною.
- Кожна зміна наших цін — запис `PriceChangeLog`; мінімальна маржа обов'язкова, обхід лише
  адміном із причиною в журналі аудиту.
