"""Base Django settings shared across local, test, and future production environments."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import django_stubs_ext
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

django_stubs_ext.monkeypatch()

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/
REPO_ROOT = BASE_DIR.parent  # project root

load_dotenv(REPO_ROOT / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


DEBUG = _env_bool("DJANGO_DEBUG", default=False)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-key-override-in-env")

if not DEBUG and SECRET_KEY == "dev-insecure-key-override-in-env":
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is False.")

ALLOWED_HOSTS = _env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    "huey.contrib.djhuey",
    # Local domain apps
    "apps.common.apps.CommonConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.sandbox.apps.SandboxConfig",
    "apps.catalog.apps.CatalogConfig",
    "apps.scrapers.apps.ScrapersConfig",
    "apps.crm.apps.CrmConfig",
    "apps.ai_advisor.apps.AiAdvisorConfig",
    "apps.integrations.apps.IntegrationsConfig",
    "apps.bot_api.apps.BotApiConfig",
    "apps.ops.apps.OpsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.common.middleware.RequestIdMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# WHY: throttle counters and rate-limiter windows must be visible to both the web process
# and the Huey worker, so the default cache is database-backed (`createcachetable`).
# ЧОМУ: лічильники тротлінгу мають бачити і веб-процес, і воркер Huey - тому кеш у БД.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
    }
}

CORS_ALLOWED_ORIGINS = _env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://127.0.0.1:5173,http://localhost:5173",
)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "apps.accounts.authentication.ApiKeyAuthentication",
    ),
    "EXCEPTION_HANDLER": "apps.common.exceptions.problem_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": ("apps.common.throttling.ApiKeyRateThrottle",),
    "DEFAULT_THROTTLE_RATES": {
        "auth": "10/min",
        "ai": "12/min",
        "scrape_trigger": "30/min",
        "playground": "40/min",
        "public": "60/min",
        "apikey": "120/min",
    },
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
        "rest_framework.filters.SearchFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "MarketPulse AI API",
    "DESCRIPTION": "Competitor price monitoring, ScraperOps & price-action mini-CRM",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "IncidentStatusEnum": [
            ("NEW", "New"),
            ("INVESTIGATING", "Investigating"),
            ("ACTION_TAKEN", "Action Taken"),
            ("DISMISSED", "Dismissed"),
        ],
        "ScrapeRunStatusEnum": [
            ("QUEUED", "Queued"),
            ("RUNNING", "Running"),
            ("SUCCESS", "Success"),
            ("SELECTOR_BROKEN", "Selector Broken"),
            ("FAILED", "Failed"),
            ("CIRCUIT_OPEN", "Skipped (circuit open)"),
            ("QUARANTINED", "Price quarantined"),
        ],
        "DeliveryStatusEnum": [
            ("DELIVERED", "Delivered"),
            ("FAILED", "Failed"),
        ],
        "HealthStatusEnum": [("ok", "ok"), ("degraded", "degraded")],
    },
}

# External service credentials (validated strictly on use; never simulated)
BOT_SERVICE_TOKEN = os.environ.get("BOT_SERVICE_TOKEN", "")
METRICS_TOKEN = os.environ.get("METRICS_TOKEN", "")
# Public read-only demo login (portfolio deployments). Off by default.
DEMO_MODE = _env_bool("DEMO_MODE", default=False)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITHUB_REPO = os.environ.get("GITHUB_REPO", "")
GITHUB_SCRAPEROPS_LABELS = _env_list(
    "GITHUB_SCRAPEROPS_LABELS",
    "scraper-broken,automated",
)
GOOGLE_SERVICE_ACCOUNT_JSON_PATH = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON_PATH", "")
GOOGLE_SHEETS_SPREADSHEET_ID = os.environ.get("GOOGLE_SHEETS_SPREADSHEET_ID", "")
NOTION_TOKEN = os.environ.get("NOTION_TOKEN", "")
NOTION_DATABASE_ID = os.environ.get("NOTION_DATABASE_ID", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_DEFAULT_CHAT_ID = os.environ.get("TELEGRAM_DEFAULT_CHAT_ID", "")
# Django 6.1 replaces the EMAIL_* settings with MAILERS. Mailpit listens on 1025 locally.
_MAILER: dict[str, object] = {
    "BACKEND": os.environ.get(
        "EMAIL_BACKEND",
        "django.core.mail.backends.smtp.EmailBackend"
        if os.environ.get("EMAIL_HOST")
        else "django.core.mail.backends.console.EmailBackend",
    )
}
if os.environ.get("EMAIL_HOST"):
    _MAILER["OPTIONS"] = {
        "host": os.environ["EMAIL_HOST"],
        "port": int(os.environ.get("EMAIL_PORT", "1025")),
    }
MAILERS = {"default": _MAILER}
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "MarketPulse <noreply@marketpulse.local>")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
DISCORD_MIN_SEVERITY = os.environ.get("DISCORD_MIN_SEVERITY", "MEDIUM")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "apps.common.request_context.RequestIdLogFilter"},
    },
    "formatters": {
        "structured": {
            "format": "%(asctime)s | %(levelname)-8s | %(request_id)s | %(name)s | %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "structured",
            "filters": ["request_id"],
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}

SCRAPER_CONFIGS_DIR = REPO_ROOT / "configs" / "scrapers"
SANDBOX_BASE_URL = os.environ.get("SANDBOX_BASE_URL", "http://127.0.0.1:8000")

# WHY: djhuey sets immediate=True whenever DEBUG=True, which stops `run_huey` from starting.
# Explicit immediate=False + worker_type="thread" makes Huey run cleanly on Windows.
HUEY = {
    "huey_class": "huey.SqliteHuey",
    "name": "marketpulse",
    "filename": str(BASE_DIR / "huey.sqlite3"),
    "results": True,
    "store_none": False,
    "immediate": False,
    "utc": True,
    "consumer": {
        "workers": 4,
        "worker_type": "thread",
        "initial_delay": 0.1,
        "backoff": 1.15,
        "max_delay": 10.0,
        "scheduler_interval": 1,
        "periodic": True,
        "check_worker_health": True,
        "health_check_interval": 60,
    },
}
