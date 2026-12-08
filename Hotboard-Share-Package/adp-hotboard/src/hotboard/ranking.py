"""Rank change tracking and deterministic cross-platform aggregation."""

from difflib import SequenceMatcher
import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from hotboard.models import HotItem
from hotboard.sources import SOURCE_LABELS, SOURCE_NAMES
from hotboard.utils import normalize_title, stable_id


SOURCE_ORDER = {source: index for index, source in enumerate(SOURCE_NAMES)}


def apply_rank_changes(
    items: Sequence[HotItem], previous: Sequence[Dict[str, Any]]
) -> List[HotItem]:
    """Set positive values for upward movement and negative values for drops."""
    previous_by_id = {
        str(value.get("source_item_id")): int(value.get("rank", 0))
        for value in previous
        if value.get("source_item_id") and value.get("rank")
    }
    previous_by_title = {
        normalize_title(str(value.get("title") or "")): int(value.get("rank", 0))
        for value in previous
        if value.get("title") and value.get("rank")
    }
    for item in items:
        old_rank = previous_by_id.get(item.source_item_id)
        if old_rank is None:
            old_rank = previous_by_title.get(normalize_title(item.title))
        item.rank_change = old_rank - item.rank if old_rank is not None else None
    return list(items)


def _bigrams(value: str) -> Set[str]:
    if len(value) < 2:
        return {value} if value else set()
    return {value[index : index + 2] for index in range(len(value) - 1)}


def _same_topic(first: str, second: str) -> bool:
    if not first or not second:
        return False
    if first == second:
        return True
    shorter, longer = sorted((first, second), key=len)
    if len(shorter) >= 6 and shorter in longer:
        return True

    ratio = SequenceMatcher(a=first, b=second).ratio()
    if ratio >= 0.76:
        return True
    first_bigrams = _bigrams(first)
    second_bigrams = _bigrams(second)
    shared = first_bigrams & second_bigrams
    union = first_bigrams | second_bigrams
    jaccard = len(shared) / len(union) if union else 0.0
    return len(shared) >= 4 and ratio >= 0.58 and jaccard >= 0.28


class _DisjointClusters:
    """Union-find that refuses to put two entries from one source in a cluster."""

    def __init__(self, sources: Sequence[str]):
        self.parent = list(range(len(sources)))
        self.sources = [{source} for source in sources]

    def find(self, value: int) -> int:
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def union(self, first: int, second: int) -> bool:
        left = self.find(first)
        right = self.find(second)
        if left == right or self.sources[left] & self.sources[right]:
            return False
        if len(self.sources[left]) < len(self.sources[right]):
            left, right = right, left
        self.parent[right] = left
        self.sources[left].update(self.sources[right])
        return True


def _cluster_items(items: Sequence[HotItem]) -> List[List[HotItem]]:
    ordered = sorted(
        items,
        key=lambda item: (item.rank, SOURCE_ORDER.get(item.source, 99), item.title),
    )
    normalized = [normalize_title(item.title) for item in ordered]
    groups = _DisjointClusters([item.source for item in ordered])
    candidates: List[Tuple[float, int, int]] = []
    for left in range(len(ordered)):
        for right in range(left + 1, len(ordered)):
            if ordered[left].source == ordered[right].source:
                continue
            if _same_topic(normalized[left], normalized[right]):
                similarity = SequenceMatcher(
                    a=normalized[left], b=normalized[right]
                ).ratio()
                candidates.append((similarity, left, right))

    for _, left, right in sorted(candidates, reverse=True):
        groups.union(left, right)

    result: Dict[int, List[HotItem]] = {}
    for index, item in enumerate(ordered):
        result.setdefault(groups.find(index), []).append(item)
    return list(result.values())


def _rank_score(rank: int) -> float:
    return 100.0 * math.exp(-0.06 * (rank - 1))


def build_combined(
    source_items: Dict[str, Sequence[HotItem]],
    limit: int,
    previous: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    all_items = [item for values in source_items.values() for item in values]
    clusters = _cluster_items(all_items)
    ranked: List[Dict[str, Any]] = []

    for members in clusters:
        members = sorted(
            members,
            key=lambda item: (item.rank, SOURCE_ORDER.get(item.source, 99)),
        )
        representative = members[0]
        raw_score = sum(_rank_score(item.rank) for item in members)
        normalized_names = sorted(normalize_title(item.title) for item in members)
        topic_key = normalized_names[0]
        ranked.append(
            {
                "source": "combined",
                "source_item_id": stable_id("topic", topic_key),
                "rank": 0,
                "title": representative.title,
                "heat_value": None,
                "tag": representative.tag,
                "url": representative.url,
                "collected_at": representative.collected_at,
                "rank_change": None,
                "composite_score_raw": raw_score,
                "composite_score": 0.0,
                "platforms": [item.source for item in members],
                "platform_ranks": {item.source: item.rank for item in members},
            }
        )

    ranked.sort(
        key=lambda value: (
            -float(value["composite_score_raw"]),
            -len(value["platforms"]),
            str(value["title"]),
        )
    )
    maximum = float(ranked[0]["composite_score_raw"]) if ranked else 1.0
    for rank, item in enumerate(ranked[:limit], start=1):
        item["rank"] = rank
        item["composite_score"] = round(
            float(item["composite_score_raw"]) / maximum * 100.0, 1
        )
        item.pop("composite_score_raw", None)

    result = ranked[:limit]
    _apply_combined_rank_changes(result, previous or [])
    return result


def _apply_combined_rank_changes(
    items: Sequence[Dict[str, Any]], previous: Sequence[Dict[str, Any]]
) -> None:
    previous_by_id = {
        str(value.get("source_item_id")): int(value.get("rank", 0))
        for value in previous
        if value.get("source_item_id") and value.get("rank")
    }
    previous_titles = [
        (normalize_title(str(value.get("title") or "")), int(value.get("rank", 0)))
        for value in previous
        if value.get("title") and value.get("rank")
    ]
    for item in items:
        old_rank = previous_by_id.get(str(item.get("source_item_id")))
        if old_rank is None:
            current_title = normalize_title(str(item.get("title") or ""))
            for previous_title, candidate_rank in previous_titles:
                if _same_topic(current_title, previous_title):
                    old_rank = candidate_rank
                    break
        item["rank_change"] = old_rank - int(item["rank"]) if old_rank else None
