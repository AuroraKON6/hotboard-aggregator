"""事件聚类：same_event 合并、same_story_arc 识别。

安全规则（确定性代码强制）：
- 低置信度的 same_event 候选不允许合并 → 降级为 related_only；
- 相同或转载文章（is_duplicate）不能作为独立来源促成合并，
  合并必须至少由两个独立来源支撑；
- 时间跨度过大（默认 >90 天）的簇不视为单一事件，归为故事线。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from ..config import Settings
from ..models import ArticleCandidateRelation, ArticleExtraction, Source
from .similarity import title_similarity

logger = logging.getLogger("ect.clustering")

SAME_EVENT_MAX_SPAN = timedelta(days=90)
STORY_ARC_MIN_SPAN = timedelta(days=30)


class _UnionFind:
    def __init__(self, items: Sequence[int]) -> None:
        self.parent = {i: i for i in items}

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra

    def groups(self) -> Dict[int, List[int]]:
        out: Dict[int, List[int]] = {}
        for item in self.parent:
            out.setdefault(self.find(item), []).append(item)
        return out


def cluster_relations(
    db: Session,
    job_id: int,
    sources: Sequence[Source],
    relations: Sequence[ArticleCandidateRelation],
    extractions_by_source: Dict[int, ArticleExtraction],
    settings: Settings,
) -> Tuple[List[List[Source]], Optional[str]]:
    """执行聚类，落库 merged / 降级标记。

    返回 (事件簇列表（每簇为 Source 列表）, 故事线类别
          "single_event" / "story_arc" / None)。
    """
    sources_by_id = {s.id: s for s in sources}
    uf = _UnionFind([s.id for s in sources])

    for relation in relations:
        if relation.link_type != "same_event":
            continue

        source_a = sources_by_id.get(relation.source_a_id)
        source_b = sources_by_id.get(relation.source_b_id)
        if source_a is None or source_b is None:
            continue

        mergeable, reason = _merge_gate(
            db, relation, source_a, source_b, settings
        )
        if mergeable:
            relation.merged = True
            uf.union(source_a.id, source_b.id)
        else:
            # 低置信度或无独立多源支撑：不能合并，降级为 related_only
            relation.link_type = "related_only"
            relation.downgrade_reason = reason
            db.flush()

    db.commit()

    groups = uf.groups()
    clusters: List[List[Source]] = []
    for member_ids in groups.values():
        members = sorted((sources_by_id[i] for i in member_ids), key=lambda s: s.id)
        clusters.append(members)

    # 簇排序：成员多的在前，其次按最早事件/发布时间
    clusters.sort(
        key=lambda c: (-len(c), _earliest_time(c, extractions_by_source) or datetime.max)
    )

    arc_kind = _classify_arc(clusters, extractions_by_source)
    return clusters, arc_kind


def _merge_gate(
    db: Session,
    relation: ArticleCandidateRelation,
    source_a: Source,
    source_b: Source,
    settings: Settings,
) -> Tuple[bool, Optional[str]]:
    """合并准入：置信度阈值 + 标题相似度 + 独立来源要求。"""
    if relation.confidence < settings.merge_confidence_threshold:
        return False, "low_confidence"

    if (
        title_similarity(source_a.title, source_b.title)
        < settings.merge_similarity_threshold
    ):
        return False, "low_similarity"

    # 相同/转载文章不能冒充多个独立来源：
    # 两端 url_key 相同，或两端均为转载标记时，该对不构成独立双源
    a_key, b_key = source_a.url_key, source_b.url_key
    if a_key is not None and a_key == b_key:
        return False, "duplicate_source"
    if source_a.is_duplicate and source_b.is_duplicate:
        return False, "duplicate_source"
    return True, None


def _earliest_time(
    members: Sequence[Source], extractions_by_source: Dict[int, ArticleExtraction]
):
    times = []
    for source in members:
        extraction = extractions_by_source.get(source.id)
        event_time = getattr(extraction, "event_time", None)
        times.append(event_time or source.published_at)
    valid = [t for t in times if t is not None]
    return min(valid) if valid else None


def _classify_arc(
    clusters: List[List[Source]], extractions_by_source: Dict[int, ArticleExtraction]
) -> Optional[str]:
    """按事件时间跨度区分单一事件与长期故事线。"""
    event_times = []
    for cluster in clusters:
        for source in cluster:
            extraction = extractions_by_source.get(source.id)
            event_time = getattr(extraction, "event_time", None) or source.published_at
            if event_time is not None:
                event_times.append(event_time)

    if len(event_times) < 2:
        return "single_event" if len(clusters) == 1 else None

    span = max(event_times) - min(event_times)
    if len(clusters) == 1 and span <= SAME_EVENT_MAX_SPAN:
        return "single_event"
    if span >= STORY_ARC_MIN_SPAN or len(clusters) > 1:
        return "story_arc"
    return "single_event"


def find_related_pairs_for(
    relations: Sequence[ArticleCandidateRelation], source_id: int
) -> List[ArticleCandidateRelation]:
    """某来源参与的全部关系（供时间线构建）。"""
    return [
        r
        for r in relations
        if r.source_a_id == source_id or r.source_b_id == source_id
    ]
