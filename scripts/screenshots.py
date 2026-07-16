"""Capture README screenshots from a running dev stack (`python scripts/dev.py`).

Usage: python scripts/screenshots.py [--base-url http://127.0.0.1:5173] [--theme light|dark]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"

PAGES = {
    "overview": "/overview",
    "products": "/products",
    "incidents": "/incidents",
    "repricing": "/repricing",
    "scrapers": "/scrapers",
    "playground": "/playground",
    "ops": "/ops",
    "chaos": "/chaos",
    "sink": "/sink",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:5173")
    parser.add_argument("--theme", choices=["light", "dark"], default="light")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default="admin12345")
    args = parser.parse_args()

    tokens = httpx.post(
        f"{args.base_url}/api/v1/auth/token/",
        json={"username": args.username, "password": args.password},
        timeout=15,
    ).json()
    session = {
        "state": {
            "accessToken": tokens["access"],
            "refreshToken": tokens["refresh"],
            "user": tokens["user"],
        },
        "version": 0,
    }

    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            color_scheme=args.theme,
            locale="en-US",
        )
        context.add_init_script(
            f"localStorage.setItem('marketpulse-auth-v1', {json.dumps(json.dumps(session))});"
            "localStorage.setItem('i18nextLng', 'en');"
        )
        page = context.new_page()
        suffix = "" if args.theme == "light" else "-dark"
        for name, path in PAGES.items():
            page.goto(f"{args.base_url}{path}")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"{name}{suffix}.png"))
            print("saved", name)
        browser.close()


if __name__ == "__main__":
    main()
