"""LocalHistoryProvider：检索本项目积累的热榜历史（articles 表）。"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...analysis.schemas import DiscoveredSource, SearchSeed
from ...analysis.similarity import title_similarity
from ...config import Settings
from ...models import Article
from .base import SourceProvider

_MIN_SIMILARITY = 0.35


class LocalHistoryProvider(SourceProvider):
    """按标题相似度检索本地热榜历史。

    需要构造时注入数据库会话（注册表在编排器内构建）。
    """

    name = "local_history"

    def __init__(self, db: Session) -> None:
        self.db = db

    def discover(self, seed: SearchSeed, settings: Settings) -> List[DiscoveredSource]:
        limit = settings.provider_max_results
        articles = self.db.execute(
            select(Article).order_by(Article.last_seen_at.desc()).limit(500)
        ).scalars().all()

        scored = []
        for article in articles:
            seen_date = article.last_seen_at.date() if article.last_seen_at else None
            if seed.start_date and (seen_date is None or seen_date < seed.start_date):
                continue
            if seed.end_date and (seen_date is None or seen_date > seed.end_date):
                continue
            score = max(
                title_similarity(seed.title, article.title or ""),
                max((title_similarity(e, article.title or "") for e in seed.entities), default=0.0),
            )
            if score >= _MIN_SIMILARITY:
                scored.append((score, article))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            DiscoveredSource(
                provider=self.name,
                title=article.title or "",
                url=article.url,
                published_at=article.last_seen_at,
                summary=None,
                snapshot_url=article.snapshot_url,
            )
            for _, article in scored[:limit]
        ]

    def enabled(self, settings: Settings) -> bool:
        # 配置名使用 "local"
        wanted = {p.strip().lower() for p in (settings.providers or "").split(",") if p.strip()}
        return "local" in wanted


class ManualProvider(SourceProvider):
    """ManualProvider：测试/管理员预置的已知来源链接。

    来源有两个入口：
    - 构造时注入（测试夹具）；
    - 数据库表 manual_sources（管理员经 /api/manual-sources 提交）。

    无 url 的来源同样允许，仅不能为时间线节点贡献 source_url。
    """

    name = "manual"

    def __init__(
        self,
        db: Optional[Session] = None,
        sources: Optional[List[DiscoveredSource]] = None,
    ) -> None:
        self.db = db
        self._sources = list(sources or [])

    def add(self, source: DiscoveredSource) -> None:
        self._sources.append(source)

    def discover(self, seed: SearchSeed, settings: Settings) -> List[DiscoveredSource]:
        out = list(self._sources)
        if self.db is not None:
            from ...models import ManualSource

            rows = self.db.execute(select(ManualSource)).scalars().all()
            for row in rows:
                score = title_similarity(seed.title, row.title)
                if score >= _MIN_SIMILARITY:
                    out.append(
                        DiscoveredSource(
                            provider=self.name,
                            title=row.title,
                            url=row.url,
                            published_at=row.published_at,
                            summary=row.summary,
                            snapshot_url=row.snapshot_url,
                        )
                    )
        return out
