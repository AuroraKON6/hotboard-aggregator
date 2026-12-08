"""时间线生成服务。

硬性约束：
- 每个公开时间线节点必须至少一个 source_url（无链接来源不贡献节点）；
- event_time（事件实际发生时间）与 published_at（报道发布时间）严格区分：
  节点时间优先用 event_time，缺失时兜底用 published_at 并标记 time_basis；
- 不保存正文，只保存标题、短摘要与原始链接。
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from ..models import ArticleCandidateRelation, Event, Source, Story, StoryEventLink
from .clustering import find_related_pairs_for

logger = logging.getLogger("ect.timeline")

# 关系类型 → 时间线阶段
_PHASE_BY_RELATION = {
    "background": "background",
    "trigger": "trigger",
    "development": "development",
    "response": "response",
    "consequence": "outcome",
    "follow_up": "impact",
    "related": "development",
}


class TimelineService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def build(
        self,
        job_id: int,
        story: Story,
        clusters: Sequence[Sequence[Source]],
        relations: Sequence[ArticleCandidateRelation],
        extractions_by_source: Dict[int, object],
    ) -> List[Event]:
        """为每个事件簇生成一个时间线节点，按事件时间排序。"""
        nodes: List[Event] = []

        for cluster in clusters:
            node = self._build_node(job_id, story, list(cluster), relations, extractions_by_source)
            if node is not None:
                nodes.append(node)

        # 排序：事件实际发生时间优先，其次报道发布时间
        nodes.sort(key=lambda e: (e.occurred_at is None, e.occurred_at or e.created_at))
        for position, node in enumerate(nodes):
            node.position = position

        self.db.commit()
        return nodes

    def _build_node(
        self,
        job_id: int,
        story: Story,
        members: List[Source],
        relations: Sequence[ArticleCandidateRelation],
        extractions_by_source: Dict[int, object],
    ) -> Optional[Event]:
        """单簇 → 单节点。无有效 source_url 的簇不产生公开节点。"""
        # 转载/重复来源不能作为节点的独立支撑（仅保留原始来源贡献链接）
        contributors = [m for m in members if m.url and not m.is_duplicate]
        if not contributors:
            # 规则：每个公开节点必须至少一个 source_url
            logger.info("簇无可链接来源，跳过节点生成：%s", [m.title for m in members])
            return None

        primary = contributors[0]
        extraction = extractions_by_source.get(primary.id)

        event_time = getattr(extraction, "event_time", None)
        published_at = getattr(extraction, "published_at", None) or primary.published_at
        # 时间基准严格区分：事件实际发生时间优先，缺失时用报道发布时间兜底并标记
        if event_time is not None:
            occurred_at = event_time
            time_basis = "event"
        else:
            occurred_at = published_at
            time_basis = "published"

        summary = getattr(extraction, "summary", None) or primary.summary
        title = primary.title
        phase = self._dominant_phase(primary, relations)
        confidence, rationale = self._node_evidence(primary, relations)

        node = Event(
            story_id=story.id,
            job_id=job_id,
            occurred_at=occurred_at,
            title=title[:255],
            summary=(summary or "")[:500] or None,
            phase=phase,
            article_id=primary.article_id,
            source_url=primary.url,
            snapshot_url=primary.snapshot_url,
            position=0,
            time_basis=time_basis,
            confidence=confidence,
            rationale=rationale,
        )
        self.db.add(node)
        self.db.flush()

        for source in contributors:
            self.db.add(
                StoryEventLink(
                    event_id=node.id,
                    source_id=source.id,
                    relation_type=phase,
                )
            )
        self.db.flush()
        return node

    @staticmethod
    def _dominant_phase(
        source: Source, relations: Sequence[ArticleCandidateRelation]
    ) -> str:
        """按该来源参与的关系类型推断节点阶段；无关系时默认 development。"""
        pairs = find_related_pairs_for(relations, source.id)
        # 优先级：trigger > response > consequence > follow_up > background > development
        priority = ["trigger", "response", "consequence", "follow_up", "background", "development"]
        present = {r.relation_type for r in pairs}
        for candidate in priority:
            if candidate in present:
                return _PHASE_BY_RELATION.get(candidate, "development")
        return "development"

    @staticmethod
    def _node_evidence(
        source: Source, relations: Sequence[ArticleCandidateRelation]
    ) -> tuple:
        """节点可信度与“为什么相关”：取该来源参与的最强（置信度最高）关系。"""
        pairs = find_related_pairs_for(relations, source.id)
        if not pairs:
            return None, None
        best = max(pairs, key=lambda r: r.confidence)
        return round(best.confidence, 3), best.rationale
