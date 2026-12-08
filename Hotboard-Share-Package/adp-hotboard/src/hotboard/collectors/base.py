"""Collector protocol and shared validation."""

from typing import List, Protocol

from hotboard.http_client import HttpClient
from hotboard.models import CollectionResult, HotItem


class Collector(Protocol):
    source: str

    def collect(
        self, client: HttpClient, collected_at: str, limit: int
    ) -> CollectionResult:
        ...


def finalize_items(source: str, items: List[HotItem], limit: int) -> List[HotItem]:
    """Validate, de-duplicate and return a stable rank-ordered list."""
    unique = {}
    for item in items:
        if item.source != source:
            continue
        if item.rank <= 0 or not item.title.strip() or not item.url.startswith("http"):
            continue
        existing = unique.get(item.source_item_id)
        if existing is None or item.rank < existing.rank:
            unique[item.source_item_id] = item

    ordered = sorted(unique.values(), key=lambda value: value.rank)
    return ordered[:limit]

