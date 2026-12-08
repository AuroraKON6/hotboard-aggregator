"""热榜数据入库：指纹幂等 + 文章按标准化 URL 去重。

事务边界内只提交完整数据；任何外部失败都不会破坏已有快照。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import Article, HotboardSnapshot, HotboardSnapshotItem
from .url_normalize import normalize_url, url_key


def compute_fingerprint(items: List[Dict[str, Any]]) -> str:
    """条目内容指纹：与顺序无关（先排序），包含 rank / heat。"""

    def _key(item: Dict[str, Any]) -> Tuple:
        return (
            str(item.get("source") or ""),
            str(item.get("source_item_id") or ""),
            str(item.get("title") or ""),
            str(item.get("url") or ""),
            str(item.get("rank") or ""),
            str(item.get("heat_value") or ""),
        )

    canonical = json.dumps(sorted(_key(i) for i in items), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class HotboardIngestor:
    """把一次热榜抓取结果写入数据库。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def latest_fingerprint(self, platform: str) -> Optional[str]:
        stmt = (
            select(HotboardSnapshot.payload_fingerprint)
            .where(HotboardSnapshot.platform == platform)
            .order_by(HotboardSnapshot.fetched_at.desc(), HotboardSnapshot.id.desc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def ingest(
        self,
        items: List[Dict[str, Any]],
        platform: str = "combined",
        fetched_at: Optional[datetime] = None,
        raw: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Optional[HotboardSnapshot], Dict[str, int]]:
        """入库。

        返回 (快照或 None, 统计)。快照为 None 表示指纹未变化，跳过写入。
        """
        fetched_at = fetched_at or utcnow()
        fingerprint = compute_fingerprint(items)

        if fingerprint == self.latest_fingerprint(platform):
            return None, {"created_articles": 0, "updated_articles": 0, "items": len(items)}

        snapshot = HotboardSnapshot(
            platform=platform,
            fetched_at=fetched_at,
            payload_fingerprint=fingerprint,
            item_count=len(items),
            raw=raw if raw is not None else {"board": {"view": {"items": items}}},
        )
        self.db.add(snapshot)

        stats = {"created_articles": 0, "updated_articles": 0, "items": len(items)}
        for item in items:
            article = self._upsert_article(item, seen_at=fetched_at, stats=stats)
            if article is None:
                continue
            self.db.add(
                HotboardSnapshotItem(
                    snapshot=snapshot,
                    article_id=article.id,
                    rank=item.get("rank"),
                    heat_value=_str_or_none(item.get("heat_value")),
                    rank_change=_str_or_none(item.get("rank_change")),
                    tag=_str_or_none(item.get("tag")),
                    composite_score=_float_or_none(item.get("composite_score")),
                    platform_ranks=item.get("platform_ranks"),
                )
            )

        self.db.commit()
        return snapshot, stats

    def _upsert_article(
        self,
        item: Dict[str, Any],
        seen_at: datetime,
        stats: Dict[str, int],
    ) -> Optional[Article]:
        """按 url_key 幂等更新/创建文章；无有效 URL 时跳过该条目。"""
        original_url = item.get("url")
        key = url_key(original_url)
        normalized = normalize_url(original_url)
        if key is None or normalized is None:
            return None

        article = self.db.execute(
            select(Article).where(Article.url_key == key)
        ).scalar_one_or_none()

        if article is not None:
            article.last_seen_at = seen_at
            if item.get("title"):
                article.title = item["title"]
            snapshot_url = _snapshot_url(item)
            if snapshot_url:
                article.snapshot_url = snapshot_url
            stats["updated_articles"] += 1
            self.db.flush()
            return article

        article = Article(
            url=original_url,
            url_key=key,
            normalized_url=normalized,
            title=item.get("title"),
            source=_str_or_none(item.get("source")),
            source_item_id=_str_or_none(item.get("source_item_id")),
            snapshot_url=_snapshot_url(item),
            first_seen_at=seen_at,
            last_seen_at=seen_at,
        )
        self.db.add(article)
        self.db.flush()
        stats["created_articles"] += 1
        return article


def _str_or_none(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _float_or_none(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _snapshot_url(item: Dict[str, Any]) -> Optional[str]:
    """兼容常见热榜封面字段；只接受 http(s) URL。"""
    for key in ("snapshot_url", "image_url", "cover", "cover_url", "thumbnail"):
        value = _str_or_none(item.get(key))
        if value and value.lower().startswith(("http://", "https://")):
            return value
    return None
