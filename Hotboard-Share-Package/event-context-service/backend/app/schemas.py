"""Pydantic 出入参模型。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    status: str
    version: str
    database: str


class HotItemOut(BaseModel):
    """热榜条目（来自最近一次成功快照）。"""

    article_id: int
    title: str
    url: str
    rank: Optional[int] = None
    heat_value: Optional[str] = None
    rank_change: Optional[str] = None
    tag: Optional[str] = None
    source: Optional[str] = None
    snapshot_url: Optional[str] = None
    composite_score: Optional[float] = None
    platform_ranks: Optional[Dict[str, Any]] = None
    collected_at: datetime


class HotItemsOut(BaseModel):
    snapshot_id: Optional[int] = None
    platform: Optional[str] = None
    fetched_at: Optional[datetime] = None
    count: int
    items: List[HotItemOut] = Field(default_factory=list)


class AnalysisCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    url: Optional[str] = Field(default=None, max_length=2048)


class AnalysisOut(BaseModel):
    job_id: str
    title: str
    url: Optional[str] = None
    status: str
    phase: str
    result: Optional[Any] = None
    error: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


# ---------------- 第二阶段 ----------------


class ManualSourceIn(BaseModel):
    """人工预置来源（测试/管理员）。无 url 的来源不能为时间线贡献链接。"""

    title: str = Field(min_length=1, max_length=500)
    url: Optional[str] = Field(default=None, max_length=2048)
    published_at: Optional[datetime] = None
    summary: Optional[str] = Field(default=None, max_length=2000)
    snapshot_url: Optional[str] = Field(default=None, max_length=2048)


class SourceOut(BaseModel):
    id: int
    job_id: int
    provider: str
    title: str
    url: Optional[str] = None
    published_at: Optional[datetime] = None
    summary: Optional[str] = None
    snapshot_url: Optional[str] = None
    is_duplicate: bool


class EvidenceOut(BaseModel):
    id: int
    source_id: int
    kind: str
    snippet: str


class RelationOut(BaseModel):
    id: int
    source_a_id: int
    source_b_id: int
    link_type: str
    relation_type: str
    confidence: float
    temporal_order: str
    original_relation_type: Optional[str] = None
    downgrade_reason: Optional[str] = None
    merged: bool
    rationale: Optional[str] = None


class RelationDetailOut(RelationOut):
    evidence: List[EvidenceOut] = Field(default_factory=list)


class EventOut(BaseModel):
    id: int
    title: str
    summary: Optional[str] = None
    phase: Optional[str] = None
    phase_label: Optional[str] = None
    occurred_at: Optional[datetime] = None
    time_basis: Optional[str] = None
    source_url: str
    snapshot_url: Optional[str] = None
    position: int


class StorySourceOut(BaseModel):
    """节点支撑来源：只含标题/链接/provider/发布时间，不含正文。"""

    id: int
    title: str
    url: Optional[str] = None
    provider: str
    published_at: Optional[datetime] = None
    summary: Optional[str] = None
    snapshot_url: Optional[str] = None
    is_duplicate: bool = False


class StoryEventOut(EventOut):
    """故事线节点（详情页用）：primary_source_url + 多来源 + 可信度 + 为什么相关。"""

    primary_source_url: str
    primary_snapshot_url: Optional[str] = None
    sources: List[StorySourceOut] = Field(default_factory=list)
    confidence: Optional[float] = None
    rationale: Optional[str] = None
    link_type: Optional[str] = None


class StoryOut(BaseModel):
    id: int
    slug: str
    title: str
    summary: Optional[str] = None
    job_id: str


class StoryDetailOut(StoryOut):
    """故事线详情页头部：状态、时间、来源数、30 秒摘要与证据状态。"""

    status: Optional[str] = None
    first_seen_at: Optional[datetime] = None
    last_updated_at: Optional[datetime] = None
    source_count: int = 0
    brief: Optional[str] = None
    evidence_status: str = "ok"


class TimelineOut(BaseModel):
    story: Optional[StoryOut] = None
    nodes: List[EventOut] = Field(default_factory=list)


class TimelineDetailOut(BaseModel):
    """故事线详情（/stories/:id 页面数据）。"""

    story: StoryDetailOut
    nodes: List[StoryEventOut] = Field(default_factory=list)
    # 前因结论：证据不足时明确告知，不生成看似确定的内容
    context_status: str = "ok"
    context_note: Optional[str] = None


# ---------------- ADP 工具输出 ----------------


class AdpSearchSourceOut(BaseModel):
    """ADP 大模型节点的最小、可核验输入。"""

    index: int
    provider: str
    title: str
    url: str
    published_at: Optional[datetime] = None
    date_label: str
    summary: Optional[str] = None
    snapshot_url: Optional[str] = None


class AdpSearchContextOut(BaseModel):
    query: str
    searched_at: datetime
    count: int
    status: str
    status_message: str
    date_range: Optional[str] = None
    providers: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    sources: List[AdpSearchSourceOut] = Field(default_factory=list)


class AdpSearchOut(BaseModel):
    context: AdpSearchContextOut
