"""ORM 模型。表结构详见 docs/DATA_MODEL.md。"""
from __future__ import annotations

import enum
from typing import Any, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base, utcnow


class JobStatus(str, enum.Enum):
    """分析任务状态机：pending → running → completed / failed。"""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EventPhase(str, enum.Enum):
    """时间线节点的阶段分类。"""

    BACKGROUND = "background"      # 背景
    TRIGGER = "trigger"            # 导火索
    DEVELOPMENT = "development"    # 发展
    RESPONSE = "response"          # 回应
    OUTCOME = "outcome"            # 结果
    IMPACT = "impact"              # 后续影响


# 第二阶段使用的关系类型（事件对事件的语义关系）
RELATION_TYPES = (
    "background",   # 背景
    "trigger",      # 导火索（必须有来源证据）
    "development",  # 发展
    "response",     # 回应
    "consequence",  # 后果（必须有来源证据）
    "follow_up",    # 后续
    "related",      # 相关（证据不足时的兜底）
)
CAUSAL_RELATION_TYPES = ("trigger", "consequence")

# 宏观归类：严格三选一
LINK_TYPE_SAME_EVENT = "same_event"
LINK_TYPE_SAME_STORY_ARC = "same_story_arc"
LINK_TYPE_RELATED_ONLY = "related_only"


class HotboardSnapshot(Base):
    """一次热榜抓取快照。指纹相同则不重复写入（幂等）。"""

    __tablename__ = "hotboard_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(32), index=True)
    fetched_at: Mapped[Any] = mapped_column(DateTime, index=True, default=utcnow)
    payload_fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    raw: Mapped[Any] = mapped_column(JSON)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)

    items: Mapped[List["HotboardSnapshotItem"]] = relationship(
        back_populates="snapshot", cascade="all, delete-orphan"
    )


class Article(Base):
    """按标准化 URL 去重后的文章（原始网页）。"""

    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    url_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    normalized_url: Mapped[str] = mapped_column(Text)
    title: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    source_item_id: Mapped[Optional[str]] = mapped_column(String(128))
    snapshot_url: Mapped[Optional[str]] = mapped_column(Text)
    first_seen_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[Any] = mapped_column(DateTime, default=utcnow, index=True)


class HotboardSnapshotItem(Base):
    """快照 ↔ 文章 关联，携带该条目在本次快照中的排名/热度。"""

    __tablename__ = "hotboard_snapshot_items"
    __table_args__ = (UniqueConstraint("snapshot_id", "article_id", name="uq_snapshot_article"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("hotboard_snapshots.id", ondelete="CASCADE"), index=True
    )
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), index=True)
    rank: Mapped[Optional[int]] = mapped_column(Integer)
    heat_value: Mapped[Optional[str]] = mapped_column(String(64))
    rank_change: Mapped[Optional[str]] = mapped_column(String(32))
    tag: Mapped[Optional[str]] = mapped_column(String(64))
    composite_score: Mapped[Optional[float]] = mapped_column(Float)
    platform_ranks: Mapped[Optional[Any]] = mapped_column(JSON)

    snapshot: Mapped["HotboardSnapshot"] = relationship(back_populates="items")
    article: Mapped["Article"] = relationship()


class Story(Base):
    """故事：一个完整事件的叙事容器（聚类逻辑属后续阶段）。"""

    __tablename__ = "stories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(128), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    summary: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[Any] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Event(Base):
    """时间线节点。节点标题点击后打开 source_url 原文。"""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[Optional[int]] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="SET NULL"), index=True)
    occurred_at: Mapped[Optional[Any]] = mapped_column(DateTime)
    title: Mapped[str] = mapped_column(String(255))
    summary: Mapped[Optional[str]] = mapped_column(Text)
    phase: Mapped[Optional[str]] = mapped_column(String(32))
    article_id: Mapped[Optional[int]] = mapped_column(ForeignKey("articles.id", ondelete="SET NULL"))
    source_url: Mapped[str] = mapped_column(Text)
    snapshot_url: Mapped[Optional[str]] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0)
    # 时间基准：event（事件实际发生时间）/ published（报道发布时间兜底）
    time_basis: Mapped[Optional[str]] = mapped_column(String(16))
    # 节点级可信度与“为什么相关”（取该节点与相邻节点的最强关系）
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    rationale: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[Any] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Source(Base):
    """分析过程中发现的来源。只存标题/链接/短摘要，不存正文。"""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[Optional[str]] = mapped_column(Text)
    url_key: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    published_at: Mapped[Optional[Any]] = mapped_column(DateTime)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    snapshot_url: Mapped[Optional[str]] = mapped_column(Text)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    article_id: Mapped[Optional[int]] = mapped_column(ForeignKey("articles.id", ondelete="SET NULL"))
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class SourceEvidence(Base):
    """来源证据：因果判定与时间线节点必须引用至少一条证据。"""

    __tablename__ = "source_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="general")
    snippet: Mapped[str] = mapped_column(Text)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class ArticleExtraction(Base):
    """文章结构化抽取结果（LLM 输出经 Schema 校验后才写入）。"""

    __tablename__ = "article_extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    people: Mapped[Any] = mapped_column(JSON, default=list)
    organizations: Mapped[Any] = mapped_column(JSON, default=list)
    locations: Mapped[Any] = mapped_column(JSON, default=list)
    core_action: Mapped[Optional[str]] = mapped_column(Text)
    event_time: Mapped[Optional[Any]] = mapped_column(DateTime)
    event_time_text: Mapped[Optional[str]] = mapped_column(String(64))
    published_at: Mapped[Optional[Any]] = mapped_column(DateTime)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    model: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class ArticleCandidateRelation(Base):
    """文章对关系：宏观归类（link_type）+ 时间线语义（relation_type）。"""

    __tablename__ = "article_candidate_relations"
    __table_args__ = (
        UniqueConstraint("job_id", "source_a_id", "source_b_id", name="uq_job_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    source_a_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    source_b_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    link_type: Mapped[str] = mapped_column(String(24))
    relation_type: Mapped[str] = mapped_column(String(24), default="related")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    temporal_order: Mapped[str] = mapped_column(String(16), default="unknown")
    original_relation_type: Mapped[Optional[str]] = mapped_column(String(24))
    downgrade_reason: Mapped[Optional[str]] = mapped_column(String(64))
    merged: Mapped[bool] = mapped_column(Boolean, default=False)
    rationale: Mapped[Optional[str]] = mapped_column(Text)


class ManualSource(Base):
    """管理员/测试预置的已知来源（ManualProvider 的数据源之一）。"""

    __tablename__ = "manual_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[Optional[str]] = mapped_column(Text)
    url_key: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    published_at: Mapped[Optional[Any]] = mapped_column(DateTime)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    snapshot_url: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class StoryEventLink(Base):
    """时间线节点 ↔ 来源：公开节点必须至少有一条 source_url 非空的来源。"""

    __tablename__ = "story_event_links"
    __table_args__ = (
        UniqueConstraint("event_id", "source_id", name="uq_event_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    relation_type: Mapped[Optional[str]] = mapped_column(String(24))


class AnalysisJob(Base):
    """分析任务。数据库即任务队列，由 worker 轮询领取。"""

    __tablename__ = "analysis_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500))
    url: Mapped[Optional[str]] = mapped_column(Text)
    url_key: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.PENDING.value, index=True)
    phase: Mapped[str] = mapped_column(String(32), default="queued")
    result: Mapped[Optional[Any]] = mapped_column(JSON)
    error: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    started_at: Mapped[Optional[Any]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[Any]] = mapped_column(DateTime)
