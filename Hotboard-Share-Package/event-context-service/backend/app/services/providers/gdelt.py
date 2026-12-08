"""GdeltProvider：通过可配置的 GDELT / gdelt-pulse 地址查找旧报道。

`ECT_GDELT_BASE_URL` 可指向：
- GDELT DOC API（默认）：https://api.gdeltproject.org/api/v2/doc/doc
- 自建 gdelt-pulse 兼容服务：只要支持同样的查询参数并返回
  {"articles": [{"url","title","seendate","summary"}]}。

只保留标题/链接/发布时间/短摘要，不保存正文。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from ...analysis.schemas import DiscoveredSource, SearchSeed
from ...analysis.similarity import title_similarity
from ...config import Settings
from .base import SourceProvider


# GDELT 的中文关键词有时会被忽略并返回无关结果。保留一个较低但非零的确定性门槛：
# 历史报道可以换标题，但至少应与查询在标题或摘要中共享核心实体/字符。
_MIN_QUERY_RELEVANCE = 0.12


class GdeltProvider(SourceProvider):
    name = "gdelt"

    def __init__(self, transport: Optional[httpx.BaseTransport] = None) -> None:
        self._transport = transport

    def discover(self, seed: SearchSeed, settings: Settings) -> List[DiscoveredSource]:
        query = seed.title[:100]
        params = {
            "query": query,
            "mode": "ArtList",
            "format": "json",
            "maxrecords": str(settings.provider_max_results),
            "sort": "DateDesc",
        }
        if seed.start_date is not None:
            params["startdatetime"] = seed.start_date.strftime("%Y%m%d000000")
        if seed.end_date is not None:
            params["enddatetime"] = seed.end_date.strftime("%Y%m%d235959")
        # 服务端来源检索不继承宿主机 HTTP_PROXY/ALL_PROXY，避免错误代理劫持或破坏请求。
        client_kwargs: Dict[str, Any] = {
            "timeout": settings.gdelt_timeout_seconds,
            "trust_env": False,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        with httpx.Client(**client_kwargs) as client:
            response = client.get(settings.gdelt_base_url, params=params)
        if response.status_code != 200:
            raise RuntimeError(f"GDELT 返回非 200 状态: {response.status_code}")

        payload = response.json()
        articles = payload.get("articles") if isinstance(payload, dict) else None
        if not isinstance(articles, list):
            return []

        out: List[DiscoveredSource] = []
        for item in articles:
            if not isinstance(item, dict):
                continue
            title = (item.get("title") or "").strip()
            url = (item.get("url") or "").strip() or None
            if not title:
                continue
            summary = (item.get("summary") or "").strip()
            relevance = max(
                title_similarity(seed.title, title),
                title_similarity(seed.title, summary),
            )
            if relevance < _MIN_QUERY_RELEVANCE:
                continue
            out.append(
                DiscoveredSource(
                    provider=self.name,
                    title=title,
                    url=url,
                    published_at=self._parse_seen_date(item.get("seendate")),
                    summary=summary[:500] or None,
                    snapshot_url=(
                        item.get("socialimage")
                        or item.get("image")
                        or item.get("thumbnail")
                        or None
                    ),
                )
            )
        return out

    @staticmethod
    def _parse_seen_date(value: Any) -> Optional[datetime]:
        """GDELT seendate 形如 20260824T080000Z。"""
        if not isinstance(value, str) or len(value) < 8:
            return None
        try:
            return datetime.strptime(value[:8], "%Y%m%d")
        except ValueError:
            return None
