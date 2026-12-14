"""The insecure-default SECRET_KEY guard lives in production settings only."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def _import_settings(module: str, **env: str) -> subprocess.CompletedProcess[str]:
    clean = {
        k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "DATABASE_", "REDIS_"))
    }
    clean.update(env, PYTHONPATH=str(BACKEND))
    return subprocess.run(
        [sys.executable, "-c", f"import {module}"],
        capture_output=True,
        text=True,
        env=clean,
        cwd=BACKEND,
        check=False,
    )


def test_prod_requires_secret_key() -> None:
    result = _import_settings(
        "config.settings.prod", DATABASE_URL="sqlite:///:memory:", REDIS_URL="redis://x"
    )
    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY must be set in production" in result.stderr


def test_prod_imports_with_secret_key() -> None:
    result = _import_settings(
        "config.settings.prod",
        DJANGO_SECRET_KEY="x" * 40,
        DATABASE_URL="sqlite:///:memory:",
        REDIS_URL="redis://x",
    )
    assert result.returncode == 0, result.stderr


def test_test_settings_import_without_env() -> None:
    result = _import_settings("config.settings.test")
    assert result.returncode == 0, result.stderr
