"""HotboardClient 测试：使用 httpx.MockTransport，不发真实请求。"""
from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.services.hotboard_client import HotboardClient, HotboardError


def _settings() -> Settings:
    return Settings(
        hotboard_base_url="http://hotboard.test",
        hotboard_bearer_token="test-token",
    )


def test_fetch_latest_success_and_auth_header(fixture_payload):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=fixture_payload)

    client = HotboardClient(_settings(), transport=httpx.MockTransport(handler))
    payload = client.fetch_latest(platform="combined")

    assert payload == fixture_payload
    assert captured["url"] == "http://hotboard.test/v1/board/latest?platform=combined"
    assert captured["auth"] == "Bearer test-token"


def test_fetch_latest_http_error_status():
    transport = httpx.MockTransport(lambda request: httpx.Response(500, text="boom"))
    client = HotboardClient(_settings(), transport=transport)
    with pytest.raises(HotboardError, match="500"):
        client.fetch_latest()


def test_fetch_latest_network_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = HotboardClient(_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(HotboardError, match="请求热榜服务失败"):
        client.fetch_latest()


def test_fetch_latest_invalid_json():
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"not-json", headers={"content-type": "text/plain"})
    )
    client = HotboardClient(_settings(), transport=transport)
    with pytest.raises(HotboardError, match="不是合法 JSON"):
        client.fetch_latest()
