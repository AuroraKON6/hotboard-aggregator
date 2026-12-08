"""关系分析与确定性安全规则。

LLM 只负责产出候选判定；所有安全规则由本模块的确定性代码强制执行：

- 时间先后只能证明 precedes，不能自动证明因果；
- trigger / consequence 必须有至少一条来源证据，否则降级为 related；
- 没有证据的非 related 候选同样降级（保守策略）；
- 低置信度候选不能直接合并（聚类阶段消费，降级为 related_only）。
"""
from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from ..models import ArticleCandidateRelation, Source, SourceEvidence
from .llm_client import LLMClient, LLMConfigError, LLMRequestError
from .schemas import PairRelation, PairRelations
from .similarity import title_similarity

logger = logging.getLogger("ect.relations")

_SYSTEM_PROMPT = (
    "你是事件关系分析器。给定一组编号的来源与编号的候选对，对每个候选对输出判定。"
    "严格规则：\n"
    "1. link_type 只能三选一：same_event（报道同一事件）/ same_story_arc"
    "（不同时间发生但属于同一长期故事线）/ related_only（可能相关但证据不足）。\n"
    "2. relation_type 从 background/trigger/development/response/consequence/follow_up/related 中选。\n"
    "3. 时间先后只能证明 temporal_order=precedes，绝不能仅凭时间先后给出 trigger 或 consequence。\n"
    "4. 判定 trigger 或 consequence 时，evidence_indices 必须包含支持该因果的来源下标（0 或 1）。\n"
    "5. 证据不足时宁可给 related 与较低 confidence。\n"
    "只输出 JSON，符合 Schema，不要解释。"
)

_USER_TEMPLATE = """来源列表（下标从 0 开始）：
{sources}

候选对（pair_index → (来源下标 i, j)）：
{pairs}

请对每个候选对输出判定（用 pair_index 回指）。
输出 JSON Schema：
{schema}
"""


def source_publication_time(
    source: Source, extractions_by_source: Dict[int, object]
) -> Optional[object]:
    """优先取抽取出的报道发布时间，其次取来源自带的发布时间。"""
    extraction = extractions_by_source.get(source.id)
    published = getattr(extraction, "published_at", None)
    return published or source.published_at


def compute_temporal_order(
    time_a: Optional[object], time_b: Optional[object], window: timedelta = timedelta(hours=6)
) -> str:
    """时间先后判定：仅为 precedes/simultaneous 语义，不代表因果。"""
    if time_a is None or time_b is None:
        return "unknown"
    if abs(time_a - time_b) <= window:
        return "simultaneous"
    return "precedes"


class RelationService:
    def __init__(self, db: Session, llm: LLMClient) -> None:
        self.db = db
        self.llm = llm

    def analyze(
        self,
        job_id: int,
        sources: Sequence[Source],
        extractions_by_source: Dict[int, object],
        evidence_by_source: Dict[int, List[SourceEvidence]],
    ) -> List[ArticleCandidateRelation]:
        """产出全部文章对关系（已应用安全规则）并落库。"""
        ordered = sorted(sources, key=lambda s: s.id)
        if len(ordered) < 2:
            return []

        llm_pairs = self._llm_relations(ordered)
        relations: List[ArticleCandidateRelation] = []
        n = len(ordered)
        pair_index = 0
        for i in range(n):
            for j in range(i + 1, n):
                relation = self._build_relation(
                    job_id=job_id,
                    source_a=ordered[i],
                    source_b=ordered[j],
                    llm_pair=llm_pairs.get(pair_index),
                    extractions_by_source=extractions_by_source,
                    evidence_by_source=evidence_by_source,
                )
                pair_index += 1
                self.db.add(relation)
                relations.append(relation)

        self.db.commit()
        return relations

    # ---------- LLM 判定 ----------

    def _llm_relations(self, sources: Sequence[Source]) -> Dict[int, PairRelation]:
        if not self.llm.configured:
            return {}

        listing = []
        for idx, source in enumerate(sources):
            listing.append(
                f"[{idx}] 标题: {source.title} | 发布时间: "
                f"{source.published_at.isoformat() if source.published_at else '未知'} | "
                f"摘要: {source.summary or '无'}"
            )
        pair_lines = []
        pair_index = 0
        for i in range(len(sources)):
            for j in range(i + 1, len(sources)):
                pair_lines.append(f"pair_index={pair_index}: ({i}, {j})")
                pair_index += 1

        user_prompt = _USER_TEMPLATE.format(
            sources="\n".join(listing),
            pairs="\n".join(pair_lines),
            schema=json.dumps(PairRelations.model_json_schema(), ensure_ascii=False, indent=2),
        )
        try:
            result = self.llm.generate_json(_SYSTEM_PROMPT, user_prompt, PairRelations)
        except (LLMConfigError, LLMRequestError) as exc:
            logger.warning("关系分析 LLM 失败，仅使用确定性规则：%s", exc)
            return {}

        mapped: Dict[int, PairRelation] = {}
        for pair in result.pairs:
            if 0 <= pair.pair_index < pair_index:
                mapped[pair.pair_index] = pair
        return mapped

    # ---------- 单对关系构建 + 安全规则 ----------

    def _build_relation(
        self,
        job_id: int,
        source_a: Source,
        source_b: Source,
        llm_pair: Optional[PairRelation],
        extractions_by_source: Dict[int, object],
        evidence_by_source: Dict[int, List[SourceEvidence]],
    ) -> ArticleCandidateRelation:
        similarity = title_similarity(source_a.title, source_b.title)

        # 默认（无 LLM 或 LLM 未覆盖该对）：由相似度给出保守判定
        link_type = "related_only"
        relation_type = "related"
        confidence = round(min(similarity, 0.5), 3)
        rationale = f"标题相似度 {similarity:.2f}"

        if llm_pair is not None:
            link_type = llm_pair.link_type
            relation_type = llm_pair.relation_type
            confidence = llm_pair.confidence
            rationale = llm_pair.rationale or rationale

        temporal_order = compute_temporal_order(
            source_publication_time(source_a, extractions_by_source),
            source_publication_time(source_b, extractions_by_source),
        )

        original_relation_type: Optional[str] = None
        downgrade_reason: Optional[str] = None

        # 规则 1：因果类型必须有真实证据支撑
        if relation_type in ("trigger", "consequence"):
            if not self._pair_has_evidence(
                (source_a, source_b),
                llm_pair.evidence_indices if llm_pair is not None else [],
                evidence_by_source,
            ):
                original_relation_type = relation_type
                relation_type = "related"
                downgrade_reason = "no_evidence"
        # 规则 2：其余非 related 类型，无任何证据时同样降级（保守策略）
        elif relation_type != "related":
            if not (evidence_by_source.get(source_a.id) or evidence_by_source.get(source_b.id)):
                original_relation_type = relation_type
                relation_type = "related"
                downgrade_reason = "no_evidence"

        return ArticleCandidateRelation(
            job_id=job_id,
            source_a_id=source_a.id,
            source_b_id=source_b.id,
            link_type=link_type,
            relation_type=relation_type,
            confidence=confidence,
            temporal_order=temporal_order,
            original_relation_type=original_relation_type,
            downgrade_reason=downgrade_reason,
            merged=False,
            rationale=rationale,
        )

    @staticmethod
    def _pair_has_evidence(
        pair: Tuple[Source, Source],
        evidence_indices: List[int],
        evidence_by_source: Dict[int, List[SourceEvidence]],
    ) -> bool:
        """因果证据判定：

        - LLM 明确给出的证据下标（0/1 指本对两个来源）必须指向确有证据片段的来源；
        - 未给出下标时，要求两个来源中至少一个存在证据片段。
        """
        source_a, source_b = pair
        if evidence_indices:
            referenced = [s for idx, s in ((0, source_a), (1, source_b)) if idx in evidence_indices]
            if referenced and any(evidence_by_source.get(s.id) for s in referenced):
                return True
        return bool(evidence_by_source.get(source_a.id) or evidence_by_source.get(source_b.id))
