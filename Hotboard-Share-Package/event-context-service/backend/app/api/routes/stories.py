"""故事与时间线查询。

公开约束：每个时间线节点至少一个 source_url（生成阶段已强制），
查询层只暴露标题/摘要/链接，不暴露正文。
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import (
    AnalysisJob,
    Event,
    Source,
    Story,
    StoryEventLink,
)
from ...schemas import (
    EventOut,
    StoryDetailOut,
    StoryEventOut,
    StoryOut,
    StorySourceOut,
    TimelineDetailOut,
    TimelineOut,
)
from ..deps import get_db_session

router = APIRouter(prefix="/stories", tags=["stories"])

# 阶段中文名（前端展示用；后端只出枚举值与标签，不出结论性文字）
PHASE_LABELS = {
    "background": "背景",
    "trigger": "导火索",
    "development": "发展",
    "response": "回应",
    "outcome": "结果",
    "impact": "后续",
    "related": "相关",
}


def _story_job(db: Session, story_id: int) -> Optional[AnalysisJob]:
    event_job_id = db.execute(
        select(Event.job_id)
        .where(Event.story_id == story_id, Event.job_id.is_not(None))
        .limit(1)
    ).scalar_one_or_none()
    if event_job_id is None:
        return None
    return db.get(AnalysisJob, event_job_id)


def _story_out(db: Session, story: Story) -> StoryOut:
    job = _story_job(db, story.id)
    return StoryOut(
        id=story.id,
        slug=story.slug,
        title=story.title,
        summary=story.summary,
        job_id=job.job_id if job else "",
    )


def _event_sources(db: Session, event_id: int) -> List[StorySourceOut]:
    rows = db.execute(
        select(Source)
        .join(StoryEventLink, StoryEventLink.source_id == Source.id)
        .where(StoryEventLink.event_id == event_id)
        .order_by(Source.id.asc())
    ).scalars().all()
    return [
        StorySourceOut(
            id=r.id,
            title=r.title,
            url=r.url,
            provider=r.provider,
            published_at=r.published_at,
            summary=r.summary,
            snapshot_url=r.snapshot_url,
            is_duplicate=r.is_duplicate,
        )
        for r in rows
    ]


def _story_events(db: Session, story_id: int) -> List[Event]:
    return list(
        db.execute(
            select(Event)
            .where(Event.story_id == story_id)
            .order_by(Event.position.asc(), Event.id.asc())
        ).scalars()
    )


def _resolve_story(db: Session, slug: str) -> Story:
    """slug 既支持 story-3 形式，也支持纯数字 id（前端路由 /stories/:id）。"""
    story = db.execute(select(Story).where(Story.slug == slug)).scalar_one_or_none()
    if story is None and slug.isdigit():
        story = db.get(Story, int(slug))
    if story is None:
        raise HTTPException(status_code=404, detail="故事不存在")
    return story


@router.get("", response_model=list[StoryOut])
def list_stories(db: Session = Depends(get_db_session)):
    stories = db.execute(select(Story).order_by(Story.id.desc()).limit(100)).scalars().all()
    return [_story_out(db, story) for story in stories]


@router.get("/{slug}/timeline", response_model=TimelineOut)
def get_timeline(slug: str, db: Session = Depends(get_db_session)):
    story = _resolve_story(db, slug)
    events = _story_events(db, story.id)
    return TimelineOut(
        story=_story_out(db, story),
        nodes=[
            EventOut(
                id=e.id,
                title=e.title,
                summary=e.summary,
                phase=e.phase,
                phase_label=PHASE_LABELS.get(e.phase or "", None),
                occurred_at=e.occurred_at,
                time_basis=e.time_basis,
                source_url=e.source_url,
                snapshot_url=e.snapshot_url,
                position=e.position,
            )
            for e in events
        ],
    )


@router.get("/{slug}/detail", response_model=TimelineDetailOut)
def get_story_detail(slug: str, db: Session = Depends(get_db_session)):
    """故事线详情页数据：头部元信息 + 节点（多来源/可信度/为什么相关）。"""
    story = _resolve_story(db, slug)
    events = _story_events(db, story.id)

    nodes: List[StoryEventOut] = []
    first_seen: Optional[datetime] = None
    last_updated: Optional[datetime] = None
    source_ids = set()

    for e in events:
        sources = _event_sources(db, e.id)
        for s in sources:
            source_ids.add(s.id)
        if e.occurred_at is not None:
            if first_seen is None or e.occurred_at < first_seen:
                first_seen = e.occurred_at
        updated = e.updated_at or e.created_at
        if updated is not None:
            if last_updated is None or updated > last_updated:
                last_updated = updated
        nodes.append(
            StoryEventOut(
                id=e.id,
                title=e.title,
                summary=e.summary,
                phase=e.phase,
                phase_label=PHASE_LABELS.get(e.phase or "", None),
                occurred_at=e.occurred_at,
                time_basis=e.time_basis,
                source_url=e.source_url,
                snapshot_url=e.snapshot_url,
                position=e.position,
                primary_source_url=e.source_url,
                primary_snapshot_url=e.snapshot_url,
                sources=sources,
                confidence=e.confidence,
                rationale=e.rationale,
            )
        )

    job = _story_job(db, story.id)
    independent_sources = {
        s.id
        for s in db.execute(
            select(Source)
            .join(StoryEventLink, StoryEventLink.source_id == Source.id)
            .where(StoryEventLink.event_id.in_([e.id for e in events]))
        ).scalars()
        if not s.is_duplicate
    }

    # 前因结论：只有 background/trigger 类节点才构成“来龙去脉”；
    # 没有任何此类节点时明确告知证据不足，不生成看似确定的内容
    has_context = any(n.phase in ("background", "trigger") for n in nodes)
    if has_context:
        context_status, context_note = "ok", None
    else:
        context_status = "insufficient"
        context_note = "暂未找到可靠前因：现有来源不足以确认该事件之前的直接起因，后续有新来源时将自动更新。"

    detail = StoryDetailOut(
        id=story.id,
        slug=story.slug,
        title=story.title,
        summary=story.summary,
        job_id=job.job_id if job else "",
        status=job.status if job else None,
        first_seen_at=first_seen,
        last_updated_at=last_updated,
        source_count=len(independent_sources),
        brief=(story.summary or "")[:500] or None,
        evidence_status="ok" if nodes else "insufficient",
    )
    return TimelineDetailOut(
        story=detail,
        nodes=nodes,
        context_status=context_status,
        context_note=context_note,
    )
