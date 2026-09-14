"""One-click local development supervisor for MarketPulse AI (Windows & Unix).

Starts and cleanly shuts down the local process tree without Docker:
1. Ensures `.env` exists with generated local secrets if cloned fresh.
2. Runs idempotent Django migrations and `seed_demo`.
3. Launches Django API (:8000), Huey thread worker, Vite SPA (:5173),
   and conditionally the aiogram Telegram bot if TELEGRAM_BOT_TOKEN is configured.
"""

from __future__ import annotations

import os
import secrets
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import IO

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
ENV_FILE = REPO_ROOT / ".env"
ENV_EXAMPLE = REPO_ROOT / ".env.example"


def _ensure_env_file() -> dict[str, str]:
    if not ENV_FILE.exists() and ENV_EXAMPLE.exists():
        content = ENV_EXAMPLE.read_text(encoding="utf-8")
        content = content.replace(
            "replace-with-long-random-secret-key",
            secrets.token_urlsafe(36),
        ).replace(
            "replace-with-bot-service-secret",
            secrets.token_urlsafe(24),
        )
        ENV_FILE.write_text(content, encoding="utf-8")
        print("[INIT] Created .env from .env.example with generated local secrets.")

    raw_values = dotenv_values(ENV_FILE)
    return {k: v for k, v in raw_values.items() if k and v is not None}


def _bootstrap_database() -> None:
    manage_py = str(BACKEND_DIR / "manage.py")
    print("[INIT] Applying Django migrations...")
    subprocess.run([sys.executable, manage_py, "migrate", "--noinput"], check=True)
    # Throttle counters and the scraper rate limiter live in the database cache.
    subprocess.run([sys.executable, manage_py, "createcachetable"], check=True)
    print("[INIT] Seeding demo catalog, accounts, and baseline history...")
    subprocess.run([sys.executable, manage_py, "seed_demo"], check=True)


def _stream_pipe(prefix: str, pipe: IO[str] | None) -> None:
    if pipe is None:
        return
    try:
        for line in iter(pipe.readline, ""):
            text = line.rstrip("\r\n")
            if text:
                print(f"[{prefix}] {text}", flush=True)
    finally:
        pipe.close()


def _spawn(
    name: str,
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
) -> subprocess.Popen[str]:
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    thread = threading.Thread(
        target=_stream_pipe,
        args=(name, proc.stdout),
        daemon=True,
    )
    thread.start()
    return proc


def _terminate_tree(name: str, proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    print(f"[STOP] Terminating {name} (pid={proc.pid})...", flush=True)
    if sys.platform == "win32":
        # WINDOWS-NOTE: taskkill /T guarantees child npm/vite/reloader processes also exit
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> None:
    env_vars = _ensure_env_file()
    _bootstrap_database()

    child_env = {**os.environ, **env_vars, "PYTHONUNBUFFERED": "1"}
    manage_py = str(BACKEND_DIR / "manage.py")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"

    specs: list[tuple[str, list[str], Path]] = [
        (
            "API",
            [sys.executable, manage_py, "runserver", "127.0.0.1:8000", "--noreload"],
            REPO_ROOT,
        ),
        (
            "HUEY",
            [sys.executable, manage_py, "run_huey", "-k", "thread", "-w", "4"],
            REPO_ROOT,
        ),
        (
            "VITE",
            [npm_cmd, "run", "dev"],
            FRONTEND_DIR,
        ),
    ]

    if env_vars.get("TELEGRAM_BOT_TOKEN", "").strip():
        specs.append(("BOT", [sys.executable, "-m", "bot.main"], REPO_ROOT))
    else:
        print("[BOT] Skipped: TELEGRAM_BOT_TOKEN is not set in .env (optional).")

    running: list[tuple[str, subprocess.Popen[str]]] = []
    stop_event = threading.Event()

    def _on_signal(signum: int, frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _on_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _on_signal)

    try:
        for name, cmd, cwd in specs:
            running.append((name, _spawn(name, cmd, cwd=cwd, env=child_env)))

        print("\n" + "=" * 64)
        print("MarketPulse AI is running:")
        print("  Frontend Dashboard : http://127.0.0.1:5173")
        print("  API reference      : http://127.0.0.1:8000/api/docs/")
        print("  DemoShop Sandbox   : http://127.0.0.1:8000/sandbox/shop/catalog/")
        if child_env.get("EMAIL_HOST"):
            print("  Digest emails      : http://127.0.0.1:8025 (Mailpit, if it is running)")
        else:
            print("  Digest emails      : printed to this console (EMAIL_HOST is empty)")
        if child_env.get("METRICS_TOKEN"):
            print("  Prometheus         : http://127.0.0.1:8000/metrics (Bearer METRICS_TOKEN)")
        print("Press Ctrl+C to stop all services.")
        print("=" * 64 + "\n", flush=True)

        while not stop_event.is_set():
            for name, proc in running:
                code = proc.poll()
                if code is not None:
                    print(f"[EXIT] Process {name} exited unexpectedly with code {code}.")
                    stop_event.set()
                    break
            time.sleep(0.5)
    finally:
        for name, proc in reversed(running):
            _terminate_tree(name, proc)


if __name__ == "__main__":
    main()
