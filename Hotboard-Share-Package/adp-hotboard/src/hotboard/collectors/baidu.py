"""Baidu Hot Search server-rendered page adapter."""

import json
from typing import Any, Dict, List

from hotboard.collectors.base import finalize_items
from hotboard.http_client import FetchError, HttpClient
from hotboard.models import CollectionResult, HotItem
from hotboard.utils import coerce_int, normalize_title, stable_id


class BaiduCollector:
    source = "baidu"
    url = "https://top.baidu.com/board?tab=realtime"
    marker = "<!--s-data:"

    def _extract_payload(self, page: str) -> Dict[str, Any]:
        start = page.find(self.marker)
        if start < 0:
            raise FetchError("Baidu page is missing embedded s-data")
        start += len(self.marker)
        end = page.find("-->", start)
        if end < 0:
            raise FetchError("Baidu embedded s-data is not terminated")
        try:
            payload = json.loads(page[start:end])
        except json.JSONDecodeError as exc:
            raise FetchError("Baidu embedded s-data is invalid JSON") from exc
        if not isinstance(payload, dict):
            raise FetchError("Baidu embedded s-data is not an object")
        return payload

    @staticmethod
    def _find_content(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        data = payload.get("data")
        cards = data.get("cards") if isinstance(data, dict) else None
        if not isinstance(cards, list):
            raise FetchError("Baidu payload is missing data.cards")
        for card in cards:
            if not isinstance(card, dict):
                continue
            content = card.get("content")
            if card.get("component") == "hotList" and isinstance(content, list):
                return [value for value in content if isinstance(value, dict)]
        raise FetchError("Baidu payload does not contain a hotList card")

    @staticmethod
    def _tag(raw: Dict[str, Any]) -> str:
        show = raw.get("show")
        if isinstance(show, list):
            for value in show:
                if isinstance(value, dict):
                    label = value.get("value") or value.get("text") or value.get("name")
                    if label in {"新", "热", "沸", "爆", "荐", "辟谣"}:
                        return str(label)
                elif value in {"新", "热", "沸", "爆", "荐", "辟谣"}:
                    return str(value)
        mapping = {"1": "新", "2": "热", "3": "热议", "4": "爆"}
        return mapping.get(str(raw.get("hotTag") or "0"), "")

    def collect(
        self, client: HttpClient, collected_at: str, limit: int
    ) -> CollectionResult:
        page = client.fetch_text(
            self.url,
            headers={
                "Referer": "https://top.baidu.com/",
            },
        )
        payload = self._extract_payload(page)
        content = self._find_content(payload)

        items: List[HotItem] = []
        visible_rank = 0
        for raw in content:
            # Baidu may prepend an unnumbered pinned entry. The numbered board
            # starts at raw index 0 after that entry, so omit the pin.
            if raw.get("isTop") is True:
                continue
            title = str(raw.get("query") or raw.get("word") or "").strip()
            if not title:
                continue
            visible_rank += 1
            raw_index = coerce_int(raw.get("index"))
            rank = raw_index + 1 if raw_index is not None else visible_rank
            identifier = normalize_title(title)
            raw_url = str(raw.get("rawUrl") or raw.get("url") or "").strip()
            if not raw_url.startswith("http"):
                continue
            items.append(
                HotItem(
                    source=self.source,
                    source_item_id=stable_id(self.source, identifier),
                    rank=rank,
                    title=title,
                    heat_value=coerce_int(raw.get("hotScore")),
                    tag=self._tag(raw),
                    url=raw_url,
                    collected_at=collected_at,
                )
            )

        return CollectionResult(
            source=self.source,
            items=finalize_items(self.source, items, limit),
            raw_payload=payload,
            fetched_at=collected_at,
        )
