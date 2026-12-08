"""热榜服务客户端。

只允许在服务端（后端进程 / worker / CLI）使用；
Bearer Token 绝不进入浏览器。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import httpx

from ..config import Settings


class HotboardError(Exception):
    """热榜服务调用失败，携带可诊断信息。"""


class HotboardClient:
    """对 {HOTBOARD_BASE_URL}/v1/board/latest 的只读封装。"""

    def __init__(
        self,
        settings: Settings,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._base_url = settings.hotboard_base_url.rstrip("/")
        self._token = settings.hotboard_bearer_token
        self._timeout = settings.hotboard_timeout_seconds
        self._transport = transport

    def _client(self) -> httpx.Client:
        kwargs: Dict[str, Any] = {
            "timeout": self._timeout,
            "headers": {"Authorization": f"Bearer {self._token}"},
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.Client(**kwargs)

    def fetch_latest(self, platform: str = "combined") -> Dict[str, Any]:
        """拉取最新热榜，返回解析后的 JSON。失败时抛出 HotboardError。"""
        url = f"{self._base_url}/v1/board/latest"
        try:
            with self._client() as client:
                response = client.get(url, params={"platform": platform})
        except httpx.HTTPError as exc:
            raise HotboardError(f"请求热榜服务失败: {exc}") from exc

        if response.status_code != 200:
            raise HotboardError(
                f"热榜服务返回非 200 状态: {response.status_code} body={response.text[:200]!r}"
            )
        try:
            return response.json()
        except ValueError as exc:
            raise HotboardError(f"热榜服务响应不是合法 JSON: {exc}") from exc

    @staticmethod
    def extract_items(payload: Dict[str, Any]) -> list:
        """从稳定路径 board.view.items 提取条目，路径缺失时返回空列表。"""
        if not isinstance(payload, dict):
            return []
        items = payload.get("board", {})
        if not isinstance(items, dict):
            return []
        view = items.get("view", {})
        if not isinstance(view, dict):
            return []
        entries = view.get("items", [])
        return entries if isinstance(entries, list) else []
