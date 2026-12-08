"""LLM 输入输出的 Schema 契约。

所有模型返回必须先通过这些 Pydantic 模型校验，才允许进入后续处理与落库。
模型原始文本永远不直接写库。
"""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

RelationType = Literal[
    "background", "trigger", "development", "response", "consequence", "follow_up", "related"
]
LinkType = Literal["same_event", "same_story_arc", "related_only"]
TemporalOrder = Literal["precedes", "simultaneous", "unknown"]

CAUSAL_RELATION_TYPES = ("trigger", "consequence")


def _clip_list(values: List[str], item_limit: int = 120) -> List[str]:
    out: List[str] = []
    for v in values:
        if not isinstance(v, str):
            continue
        text = v.strip()
        if text:
            out.append(text[:item_limit])
    return out


class ArticleExtraction(BaseModel):
    """文章结构化抽取结果。

    注意严格区分：
    - event_time：事件**实际发生**时间
    - published_at：报道**发布**时间
    """

    people: List[str] = Field(default_factory=list)
    organizations: List[str] = Field(default_factory=list)
    locations: List[str] = Field(default_factory=list)
    core_action: Optional[str] = Field(default=None, max_length=300)
    event_time: Optional[datetime] = None
    event_time_text: Optional[str] = Field(default=None, max_length=64)
    published_at: Optional[datetime] = None
    summary: Optional[str] = Field(default=None, max_length=500)
    # 可核验的证据片段（短文本；不保存正文）
    evidence_snippets: List[str] = Field(default_factory=list)

    @field_validator("people", "organizations", "locations")
    @classmethod
    def _clip_entities(cls, v: List[str]) -> List[str]:
        return _clip_list(v)[:30]

    @field_validator("evidence_snippets")
    @classmethod
    def _clip_snippets(cls, v: List[str]) -> List[str]:
        return [s[:500] for s in _clip_list(v, item_limit=500)][:10]

    @field_validator("summary")
    @classmethod
    def _strip_summary(cls, v: Optional[str]) -> Optional[str]:
        return v.strip()[:500] if v and v.strip() else None


class PairRelation(BaseModel):
    """一对来源之间的关系判定（LLM 输出单元）。"""

    # 候选对编号（由输入给出），用于回映射
    pair_index: int = Field(default=-1, ge=0)
    relation_type: RelationType = "related"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    link_type: LinkType = "related_only"
    rationale: Optional[str] = Field(default=None, max_length=500)
    # 证据引用：支持该判定的来源在输入列表中的下标（0/1 指本对的两个来源）
    evidence_indices: List[int] = Field(default_factory=list)
    # 时间先后仅为 precedes，不能自动解释为因果
    temporal_order: TemporalOrder = "unknown"

    @field_validator("evidence_indices")
    @classmethod
    def _non_negative(cls, v: List[int]) -> List[int]:
        return [i for i in v if isinstance(i, int) and i >= 0][:20]


class PairRelations(BaseModel):
    """关系分析整体输出。"""

    pairs: List[PairRelation] = Field(default_factory=list, max_length=200)


class SearchSeed(BaseModel):
    """检索种子：由任务标题/链接与（可选的）初步实体构成。"""

    title: str
    url: Optional[str] = None
    entities: List[str] = Field(default_factory=list)
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class DiscoveredSource(BaseModel):
    """SourceProvider 的统一返回单元。只允许标题/链接/发布时间/短摘要。"""

    provider: str
    title: str
    url: Optional[str] = None
    published_at: Optional[datetime] = None
    summary: Optional[str] = Field(default=None, max_length=500)
    # 网页公开图片/搜索结果缩略图。只保存 URL，不抓取或复制图片文件。
    snapshot_url: Optional[str] = Field(default=None, max_length=2048)
