"""HTTP helpers shared by views: conditional GET (ETag) support."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response


def etag_response(request: Request, data: Any) -> Response:
    """Return `data`, or an empty 304 when the client already holds this exact payload.

    WHY: the dashboard polls a few endpoints every couple of seconds; most polls see no
    change, so a validator turns them into tiny 304s instead of re-sending the body.
    ЧОМУ: дашборд опитує ендпоінти кожні кілька секунд - 304 замість повного тіла.
    """
    canonical = json.dumps(data, sort_keys=True, default=str, separators=(",", ":"))
    etag = f'"{hashlib.sha256(canonical.encode()).hexdigest()[:32]}"'
    presented = {part.strip() for part in request.headers.get("If-None-Match", "").split(",")}

    response = (
        Response(status=status.HTTP_304_NOT_MODIFIED) if etag in presented else Response(data)
    )
    response["ETag"] = etag
    response["Cache-Control"] = "private, no-cache"
    return response
