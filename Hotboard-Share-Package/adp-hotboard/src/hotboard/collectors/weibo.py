"""Weibo public hot-search page adapter."""

from typing import Any, Dict, List
from urllib.parse import quote

from hotboard.collectors.base import finalize_items
from hotboard.http_client import FetchError, HttpClient
from hotboard.models import CollectionResult, HotItem
from hotboard.utils import coerce_int, normalize_title, stable_id


class WeiboCollector:
    source = "weibo"
    url = "https://weibo.com/ajax/side/hotSearch"

    def collect(
        self, client: HttpClient, collected_at: str, limit: int
    ) -> CollectionResult:
        payload = client.fetch_json(
            self.url,
            headers={
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://weibo.com/",
            },
        )
        if not isinstance(payload, dict) or payload.get("ok") != 1:
            raise FetchError("Weibo response did not report success")
        data = payload.get("data")
        realtime = data.get("realtime") if isinstance(data, dict) else None
        if not isinstance(realtime, list):
            raise FetchError("Weibo response is missing data.realtime")

        items: List[HotItem] = []
        for fallback_rank, raw in enumerate(realtime, start=1):
            if not isinstance(raw, dict) or raw.get("is_ad"):
                continue
            title = str(raw.get("note") or raw.get("word") or "").strip()
            if not title:
                continue
            rank = coerce_int(raw.get("realpos")) or fallback_rank
            raw_identifier = str(raw.get("mid") or raw.get("word_scheme") or title)
            item_id = stable_id(self.source, normalize_title(raw_identifier))
            query = str(raw.get("word_scheme") or raw.get("word") or title)
            tag = str(raw.get("label_name") or raw.get("icon_desc") or "").strip()
            items.append(
                HotItem(
                    source=self.source,
                    source_item_id=item_id,
                    rank=rank,
                    title=title,
                    heat_value=coerce_int(raw.get("num")),
                    tag=tag,
                    url="https://s.weibo.com/weibo?q={}".format(quote(query)),
                    collected_at=collected_at,
                )
            )

        return CollectionResult(
            source=self.source,
            items=finalize_items(self.source, items, limit),
            raw_payload=payload,
            fetched_at=collected_at,
        )

