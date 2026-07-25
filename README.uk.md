# MarketPulse AI

[English version](README.md)

Моніторинг цін конкурентів для інтернет-магазину. Система скрейпить сторінки конкурентів,
помічає зміну ціни, наявності чи верстки й дає чергу для реакції: змінити ціну з
перевіркою маржі, погодити з Telegram або доручити правилу. Коли конкурент змінює верстку
і селектор ламається, система пропонує перевірене виправлення у вигляді diff.

![Огляд](docs/img/overview.png)

## Що всередині

- **Три рушії скрейпінгу** за єдиним контрактом `BaseScraper`: HTTPX + BeautifulSoup для
  серверних сторінок, Playwright для JavaScript-сторінок (зі знімками екрана) і Scrapy в
  окремому процесі для обходу каталогу. Селектори лежать у YAML і перевіряються Pydantic.
- **Чемність і стійкість**: ліміт запитів на конкурента з jitter, ротація user-agent,
  проксі, запобіжник (circuit breaker) на профіль і cron-розклад на профіль.
- **Якість даних**: карантин цін за robust z-score (імовірні помилки парсингу), виявлення
  акцій за `old_price` і попередження про зміну верстки за перцептивним хешем.
- **Самовідновлення селекторів**: коли селектор перестає працювати, спершу діє евристика
  (знайти вузол з останньою відомою ціною), потім Gemini. Кандидат приймається, лише якщо
  він парситься на збереженому DOM і ціна в межах 40 % від останньої. Результат — YAML-diff,
  який ви погоджуєте, за бажанням як GitHub pull request.
- **Репрайсинг**: кожна зміна ціни — запис `PriceChangeLog` з джерелом, виконавцем,
  погоджувачем і причиною. Мінімальна маржа обов'язкова; адмін може обійти її із записаною
  причиною. Правила (дешевше на %, зрівняти, мін. маржа плюс %) мають пробний запуск.
  Зміни можна скасувати.
- **CRM інцидентів**: машина станів, нотатки, порада Gemini з мінімальною маржею як обмеженням.
- **Інтеграції**: підписані вебхуки з ротацією секрету та пільговим періодом, Discord,
  Telegram (погодження змін цін кнопками), Google Sheets, Notion, щотижневий дайджест на
  пошту, експорт XLSX з нативним графіком, імпорт CSV/XLSX з помилками по рядках.
- **Платформа**: помилки за RFC 9457, API-ключі з правами, ключі ідемпотентності, ETag на
  ендпоінтах опитування, журнал аудиту, метрики Prometheus і публічна сторінка статусу.
- **Вбудований пісочник** з двома магазинами з різною версткою (один з JSON-LD і
  українським форматом чисел), приймач підписаних вебхуків і API хаосу (затримки, 5xx, 429,
  капча, зміна верстки), щоб усе вище можна було показати офлайн.
- **Інтерфейс**: React 19, англійська та українська, світла й темна теми, палітра команд
  (`Ctrl+K`), навігація клавішами (`g p`, `g i`, `?`), канбан із перетягуванням, симулятор
  маржі «що, якщо», пісочниця селекторів і демо-вхід лише для читання.

| Товари | Інциденти |
| --- | --- |
| ![Товари](docs/img/products.png) | ![Інциденти](docs/img/incidents.png) |

## Архітектура

Схема — в [англійському README](README.md#architecture). Локально той самий код працює на
SQLite (WAL) і `SqliteHuey` без додаткових сервісів. Докладніше:
[docs/ARCHITECTURE.uk.md](docs/ARCHITECTURE.uk.md), рішення — в [docs/adr](docs/adr).

## Швидкий старт

### З Docker

```bash
cp .env.example .env          # задайте DJANGO_SECRET_KEY; DEMO_MODE=true вмикає демо-вхід
docker compose up --build
```

Відкрийте http://localhost:8080. Сервіс `migrate` наповнює демо-даними й створює акаунти
`admin` / `admin12345` та `operator` / `operator12345`. Це демо-облікові дані: у реальному
розгортанні змініть їх або не запускайте seed. Додаткові профілі: `--profile bot`
(Telegram-бот) і `--profile dev` (Mailpit на http://localhost:8025).

### Без Docker (Windows, Linux, macOS)

Потрібні Python 3.12+ і Node 20+.

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
playwright install chromium
(cd frontend && npm install)
python scripts/dev.py
```

`scripts/dev.py` створює `.env`, виконує міграції та seed, запускає API (:8000), воркер Huey і Vite (:5173).

## Використання API

Інтерактивна довідка: `/api/docs/`. Ключі створюються в розділі *API-ключі*.

```bash
curl -H "X-API-Key: $KEY" "http://localhost:8080/api/v1/catalog/products/?search=Dell"
```

Перевірка підпису вебхуків, формат помилок та ідемпотентність описані в
[docs/api.uk.md](docs/api.uk.md). Колекція [Bruno](https://www.usebruno.com/) лежить в `api/bruno`.

## Розробка

```bash
ruff check backend bot scripts && ruff format --check backend bot scripts
mypy backend bot scripts
pytest                                  # SQLite у пам'яті
TEST_DATABASE_URL=postgres://... pytest # Postgres
cd frontend && npm run typecheck && npm run lint && npm run test && npm run build
python scripts/screenshots.py           # оновити docs/img із запущеного dev-стеку
```

Після зміни API: `python scripts/generate_types.py` перегенерує `frontend/openapi.yaml` і
`frontend/src/api/schema.d.ts`. Тексти інтерфейсу лежать у `frontend/src/i18n`: після нових
викликів `t("key", "English default")` запустіть `npm run i18n:extract` і додайте український
текст у `uk.json`; тест падає, якщо ключа бракує.

## Конфігурація

Усі налаштування — змінні середовища, див. [.env.example](.env.example). Ненастроєні
інтеграції повертають `503` з іменами відсутніх змінних, а не вдають успіх.
`GET /api/v1/health/` показує, які з них готові.

## Ліцензія

MIT, див. [LICENSE](LICENSE).
