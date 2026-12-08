"""Shared data models."""

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass
class HotItem:
    source: str
    source_item_id: str
    rank: int
    title: str
    heat_value: Optional[int]
    tag: str
    url: str
    collected_at: str
    rank_change: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "HotItem":
        heat = value.get("heat_value")
        return cls(
            source=str(value["source"]),
            source_item_id=str(value["source_item_id"]),
            rank=int(value["rank"]),
            title=str(value["title"]),
            heat_value=int(heat) if heat not in (None, "") else None,
            tag=str(value.get("tag") or ""),
            url=str(value.get("url") or ""),
            collected_at=str(value.get("collected_at") or ""),
            rank_change=(
                int(value["rank_change"])
                if value.get("rank_change") is not None
                else None
            ),
        )


@dataclass
class CollectionResult:
    source: str
    items: list
    raw_payload: Any
    fetched_at: str
    provider: str = "direct"
