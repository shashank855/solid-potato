"""Health endpoint tests."""

import asyncio

import httpx

from quant_platform.components.api.main import create_app


def test_liveness_does_not_require_database() -> None:
    async def request_liveness() -> httpx.Response:
        transport = httpx.ASGITransport(app=create_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/health/live")

    response = asyncio.run(request_liveness())

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
