# syntax=docker/dockerfile:1.7

# ---- SPA ------------------------------------------------------------------
FROM node:22-alpine AS frontend-build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Python dependencies ----------------------------------------------------
FROM python:3.12-slim AS python-builder
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
# Resolved versions come from uv.lock, so an image build never drifts from CI.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra prod

# ---- Shared runtime base ----------------------------------------------------
FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=config.settings.prod
RUN useradd --system --uid 10001 --create-home app \
 && mkdir -p /app/backend/media /app/backend/staticfiles && chown -R app /app
WORKDIR /app
COPY --from=python-builder /opt/venv /opt/venv
COPY backend ./backend
COPY bot ./bot
COPY configs ./configs
COPY deploy/gunicorn.conf.py ./deploy/gunicorn.conf.py
WORKDIR /app/backend

# ---- web: API only, no browser ----------------------------------------------
FROM runtime AS web
RUN DJANGO_SECRET_KEY=build DATABASE_URL=sqlite:///:memory: REDIS_URL=redis://x \
    python manage.py collectstatic --noinput
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/health/', timeout=2)"
CMD ["gunicorn", "config.wsgi:application", "-c", "/app/deploy/gunicorn.conf.py"]

# ---- worker: Huey consumer plus Playwright Chromium -------------------------
FROM runtime AS worker
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
# The bundled Node driver links against libatomic, which python-slim lacks. Without it
# `playwright install` dies before it can fetch the browser's own system packages.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
 && playwright install --with-deps chromium \
 && chmod -R a+rX /ms-playwright \
 && rm -rf /var/lib/apt/lists/*
USER app
CMD ["python", "manage.py", "run_huey"]

# ---- bot --------------------------------------------------------------------
FROM runtime AS bot
USER app
WORKDIR /app
CMD ["python", "-m", "bot.main"]

# ---- nginx: SPA, static files and reverse proxy -----------------------------
FROM nginx:1.29-alpine AS nginx
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY deploy/proxy_params /etc/nginx/proxy_params
COPY --from=frontend-build /app/dist /usr/share/nginx/html
COPY --from=web /app/backend/staticfiles /usr/share/nginx/static
