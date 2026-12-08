"""热榜条目查询。

数据来自最近一次成功快照；前端不直连热榜服务，凭证不出服务端。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ...models import Article, HotboardSnapshot, HotboardSnapshotItem
from ...schemas import HotItemOut, HotItemsOut
from ..deps import get_db_session

router = APIRouter(tags=["hot-items"])


@router.get("/hot-items", response_model=HotItemsOut)
def list_hot_items(db: Session = Depends(get_db_session)) -> HotItemsOut:
    snapshot = db.execute(
        select(HotboardSnapshot)
        .options(joinedload(HotboardSnapshot.items).joinedload(HotboardSnapshotItem.article))
        .order_by(HotboardSnapshot.fetched_at.desc(), HotboardSnapshot.id.desc())
        .limit(1)
    ).unique().scalar_one_or_none()

    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="暂无热榜快照，请先执行热榜抓取（见 README：python -m app.cli fetch-hotboard）",
        )

    entries = sorted(
        snapshot.items,
        key=lambda it: (it.rank if it.rank is not None else 10**9, it.id),
    )
    items = [
        HotItemOut(
            article_id=it.article_id,
            title=it.article.title or "",
            url=it.article.url,
            rank=it.rank,
            heat_value=it.heat_value,
            rank_change=it.rank_change,
            tag=it.tag,
            source=it.article.source,
            snapshot_url=it.article.snapshot_url,
            composite_score=it.composite_score,
            platform_ranks=it.platform_ranks,
            collected_at=snapshot.fetched_at,
        )
        for it in entries
    ]
    return HotItemsOut(
        snapshot_id=snapshot.id,
        platform=snapshot.platform,
        fetched_at=snapshot.fetched_at,
        count=len(items),
        items=items,
    )
