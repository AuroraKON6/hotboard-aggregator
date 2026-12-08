"""Toutiao public hot-board JSON adapter."""

from typing import List

from hotboard.collectors.base import finalize_items
from hotboard.http_client import FetchError, HttpClient
from hotboard.models import CollectionResult, HotItem
from hotboard.utils import coerce_int, normalize_title, stable_id


class ToutiaoCollector:
    source = "toutiao"
    url = "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc"
    tag_labels = {"new": "新", "hot": "热", "boom": "爆"}

    def collect(
        self, client: HttpClient, collected_at: str, limit: int
    ) -> CollectionResult:
        payload = client.fetch_json(
            self.url,
            headers={
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.toutiao.com/",
            },
        )
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            raise FetchError("Toutiao response is missing data")

        items: List[HotItem] = []
        for rank, raw in enumerate(data, start=1):
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("Title") or raw.get("QueryWord") or "").strip()
            target_url = str(raw.get("Url") or "").strip()
            if not title or not target_url.startswith("http"):
                continue
            identifier = str(
                raw.get("ClusterIdStr") or raw.get("ClusterId") or normalize_title(title)
            )
            items.append(
                HotItem(
                    source=self.source,
                    source_item_id=stable_id(self.source, identifier),
                    rank=rank,
                    title=title,
                    heat_value=coerce_int(raw.get("HotValue")),
                    tag=self.tag_labels.get(
                        str(raw.get("Label") or "").strip().lower(),
                        str(raw.get("Label") or "").strip(),
                    ),
                    url=target_url,
                    collected_at=collected_at,
                )
            )

        return CollectionResult(
            source=self.source,
            items=finalize_items(self.source, items, limit),
            raw_payload=payload,
            fetched_at=collected_at,
        )
