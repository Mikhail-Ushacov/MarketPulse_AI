"""Typed async HTTP client communicating strictly with Django /api/v1/bot/*."""

from __future__ import annotations

from typing import Any

import httpx


class BotApiError(RuntimeError):
    """Raised when Django internal bot API rejects or fails a request."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"API {status_code}: {detail}")


class MarketPulseBotClient:
    """Async REST client decoupling aiogram handlers from Django ORM / SQLite."""

    def __init__(self, base_url: str, service_token: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {"X-Bot-Service-Token": service_token}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._base_url}/api/v1/bot{path}"
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers) as client:
            resp = await client.request(method, url, params=params, json=json_body)
        if resp.status_code >= 400:
            try:
                detail = str(resp.json().get("detail", resp.text))
            except ValueError:
                detail = resp.text
            raise BotApiError(resp.status_code, detail)
        return resp.json() if resp.content else {}

    async def link_account(
        self,
        *,
        code: str,
        chat_id: int,
        username: str,
    ) -> dict[str, Any]:
        data: dict[str, Any] = await self._request(
            "POST",
            "/link/",
            json_body={
                "code": code,
                "telegram_chat_id": chat_id,
                "telegram_username": username,
            },
        )
        return data

    async def get_summary(self, chat_id: int) -> dict[str, Any]:
        data: dict[str, Any] = await self._request(
            "GET",
            "/summary/",
            params={"telegram_chat_id": chat_id},
        )
        return data

    async def list_open_incidents(self, chat_id: int) -> list[dict[str, Any]]:
        data: list[dict[str, Any]] = await self._request(
            "GET",
            "/incidents/",
            params={"telegram_chat_id": chat_id},
        )
        return data

    async def transition_incident(
        self,
        *,
        incident_id: str,
        chat_id: int,
        new_status: str,
    ) -> dict[str, Any]:
        data: dict[str, Any] = await self._request(
            "PATCH",
            f"/incidents/{incident_id}/",
            json_body={"telegram_chat_id": chat_id, "status": new_status},
        )
        return data

    async def trigger_sku_scrape(self, *, sku: str, chat_id: int) -> dict[str, Any]:
        data: dict[str, Any] = await self._request(
            "POST",
            f"/listings/{sku}/scrape/",
            json_body={"telegram_chat_id": chat_id},
        )
        return data

    async def get_price(self, *, sku: str, chat_id: int) -> dict[str, Any]:
        data: dict[str, Any] = await self._request(
            "GET", f"/price/{sku}/", params={"telegram_chat_id": chat_id}
        )
        return data

    async def list_pending_changes(self, chat_id: int) -> list[dict[str, Any]]:
        data: list[dict[str, Any]] = await self._request(
            "GET", "/repricing/", params={"telegram_chat_id": chat_id}
        )
        return data

    async def decide_price_change(
        self, *, change_id: str, chat_id: int, decision: str
    ) -> dict[str, Any]:
        data: dict[str, Any] = await self._request(
            "POST",
            f"/repricing/{change_id}/decide/",
            json_body={"telegram_chat_id": chat_id, "decision": decision},
        )
        return data
