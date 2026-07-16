"""Export DRF OpenAPI schema and generate strict TypeScript definitions."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
SCHEMA_PATH = FRONTEND_DIR / "openapi.yaml"
TS_OUT_PATH = FRONTEND_DIR / "src" / "api" / "schema.d.ts"


def main() -> None:
    FRONTEND_DIR.mkdir(parents=True, exist_ok=True)
    TS_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("[1/2] Exporting OpenAPI 3.1 schema from Django...")
    subprocess.run(
        [
            sys.executable,
            str(BACKEND_DIR / "manage.py"),
            "spectacular",
            "--file",
            str(SCHEMA_PATH),
        ],
        check=True,
    )

    print("[2/2] Generating TypeScript interfaces via openapi-typescript...")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    subprocess.run(
        [npm_cmd, "run", "gen:api"],
        cwd=str(FRONTEND_DIR),
        check=True,
    )
    print(f"Done: {TS_OUT_PATH}")


if __name__ == "__main__":
    main()
