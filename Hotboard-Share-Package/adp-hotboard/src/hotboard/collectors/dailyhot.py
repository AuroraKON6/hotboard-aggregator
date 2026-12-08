"""Adapter for an optional self-hosted DailyHotApi upstream."""

from typing import Any, Dict, List
from urllib.parse import urlencode

from hotboard.collectors.base import Collector, finalize_items
from hotboard.http_client import FetchError, HttpClient
from hotboard.models import CollectionResult, HotItem
from hotboard.sources import DAILYHOT_ENDPOINTS
from hotboard.utils import coerce_int, normalize_title, stable_id


class DailyHotApiCollector:
    def __init__(self, source: str, base_url: str):
        if source not in DAILYHOT_ENDPOINTS:
            raise ValueError("unsupported DailyHotApi source: {}".format(source))
        self.source = source
        self.endpoint = DAILYHOT_ENDPOINTS[source]
        self.base_url = base_url.rstrip("/")

    def collect(
        self, client: HttpClient, collected_at: str, limit: int
    ) -> CollectionResult:
        requested_limit = limit + 1 if self.source == "baidu" else limit
        url = "{}/{}?{}".format(
            self.base_url,
            self.endpoint,
            urlencode({"limit": requested_limit}),
        )
        payload = client.fetch_json(
            url, headers={"Accept": "application/json"}
        )
        if not isinstance(payload, dict) or payload.get("code") != 200:
            raise FetchError("DailyHotApi did not report success for {}".format(self.source))
        if payload.get("name") not in (None, self.endpoint):
            raise FetchError("DailyHotApi returned a mismatched source")
        raw_items = payload.get("data")
        if not isinstance(raw_items, list):
            raise FetchError("DailyHotApi response is missing data")

        values = [value for value in raw_items if isinstance(value, dict)]
        values = self._remove_baidu_pin(values, limit)
        items: List[HotItem] = []
        for rank, raw in enumerate(values, start=1):
            title = str(raw.get("title") or "").strip()
            if not title:
                continue
            target_url = str(raw.get("url") or raw.get("mobileUrl") or "").strip()
            if not target_url.startswith("http"):
                continue
            raw_id = str(raw.get("id") or "")
            identifier = "{}:{}".format(raw_id, normalize_title(title))
            items.append(
                HotItem(
                    source=self.source,
                    source_item_id=stable_id(self.source, identifier),
                    rank=rank,
                    title=title,
                    heat_value=coerce_int(raw.get("hot")),
                    tag="",
                    url=target_url,
                    collected_at=collected_at,
                )
            )

        return CollectionResult(
            source=self.source,
            items=finalize_items(self.source, items, limit),
            raw_payload=payload,
            fetched_at=collected_at,
            provider="dailyhotapi",
        )

    def _remove_baidu_pin(
        self, values: List[Dict[str, Any]], limit: int
    ) -> List[Dict[str, Any]]:
        if self.source != "baidu" or len(values) < 2:
            return values
        first_id = values[0].get("id")
        second_id = values[1].get("id")
        if len(values) > limit and first_id == second_id:
            return values[1:]
        return values


class FallbackCollector:
    """Use a secondary collector when the preferred upstream is unavailable."""

    def __init__(self, primary: Collector, fallback: Collector, minimum_items: int):
        if primary.source != fallback.source:
            raise ValueError("collector sources must match")
        self.source = primary.source
        self.primary = primary
        self.fallback = fallback
        self.minimum_items = minimum_items

    def collect(
        self, client: HttpClient, collected_at: str, limit: int
    ) -> CollectionResult:
        try:
            result = self.primary.collect(client, collected_at, limit)
            if len(result.items) >= self.minimum_items:
                return result
        except Exception:
            pass
        result = self.fallback.collect(client, collected_at, limit)
        result.provider = "direct-fallback"
        return result
