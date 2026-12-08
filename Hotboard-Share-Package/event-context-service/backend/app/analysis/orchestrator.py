"""分析管线编排：来源发现 → 抽取 → 关系分析 → 聚类 → 时间线。

每一步失败都记录可诊断信息；来源发现的 provider 级失败不影响其他 provider。
"""
from __future__ import annotations

import logging
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import AnalysisJob, ArticleExtraction, Source, SourceEvidence, Story
from ..services.url_normalize import url_key
from .clustering import cluster_relations
from .extraction import ExtractionService
from .llm_client import LLMClient
from .relations import RelationService
from .schemas import SearchSeed
from .timeline import TimelineService

logger = logging.getLogger("ect.orchestrator")


def persist_discovered_sources(
    db: Session, job: AnalysisJob, discovered: List
) -> List[Source]:
    """把 provider 返回的候选来源落库，并按 url_key 标记转载/重复。"""
    seed_key = url_key(job.url) if job.url else None
    seen_keys = set()
    if seed_key:
        seen_keys.add(seed_key)

    sources: List[Source] = []
    for item in discovered:
        key = url_key(item.url) if item.url else None
        is_duplicate = bool(key and key in seen_keys)
        if key:
            seen_keys.add(key)

        matched_article_id = None
        if key:
            from ..models import Article

            matched_article_id = db.execute(
                select(Article.id).where(Article.url_key == key)
            ).scalar_one_or_none()

        source = Source(
            job_id=job.id,
            provider=item.provider,
            title=item.title,
            url=item.url,
            url_key=key,
            published_at=item.published_at,
            summary=(item.summary or "")[:500] or None,
            snapshot_url=item.snapshot_url,
            is_duplicate=is_duplicate,
            article_id=matched_article_id,
        )
        db.add(source)
        sources.append(source)

    db.flush()
    return sources


def run_analysis(
    db: Session,
    job: AnalysisJob,
    llm: LLMClient,
    registry,
    settings: Settings,
) -> Dict:
    """执行完整分析管线，返回写入 job.result 的摘要。"""
    summary: Dict = {}

    # 1. 来源发现（provider 故障隔离在注册表内完成）
    seed = SearchSeed(title=job.title, url=job.url)
    discovered, provider_report = registry.discover(seed)
    summary["providers"] = provider_report
    summary["discovered"] = len(discovered)

    sources = persist_discovered_sources(db, job, discovered)
    db.commit()
    if not sources:
        summary["note"] = "未发现任何候选来源"
        return summary

    # 2. 结构化抽取（仅校验通过的字段落库）
    extraction_service = ExtractionService(db, llm)
    extractions_by_source: Dict[int, ArticleExtraction] = {}
    for source in sources:
        extractions_by_source[source.id] = extraction_service.extract_source(job.id, source)
    db.commit()

    # 3. 证据索引（因果判定的输入）
    evidence_rows = db.execute(
        select(SourceEvidence).where(SourceEvidence.job_id == job.id)
    ).scalars().all()
    evidence_by_source: Dict[int, List[SourceEvidence]] = {}
    for row in evidence_rows:
        evidence_by_source.setdefault(row.source_id, []).append(row)

    # 4. 关系分析（含安全规则降级）
    relation_service = RelationService(db, llm)
    relations = relation_service.analyze(
        job.id, sources, extractions_by_source, evidence_by_source
    )
    summary["relations"] = len(relations)
    summary["downgraded_relations"] = sum(
        1 for r in relations if r.downgrade_reason
    )

    # 5. 聚类（低置信度/重复来源不合并）
    clusters, arc_kind = cluster_relations(
        db, job.id, sources, relations, extractions_by_source, settings
    )
    summary["clusters"] = len(clusters)
    summary["arc_kind"] = arc_kind

    # 6. 故事与时间线
    story = Story(
        slug="",  # flush 后回填
        title=job.title[:255],
        summary=(
            f"故事线类型：{arc_kind}" if arc_kind else "故事线类型未定"
        ),
        status="draft",
    )
    db.add(story)
    db.flush()
    story.slug = f"story-{story.id}"
    db.commit()

    timeline_service = TimelineService(db)
    nodes = timeline_service.build(job.id, story, clusters, relations, extractions_by_source)
    summary["story_id"] = story.id
    summary["timeline_nodes"] = len(nodes)
    summary["llm_configured"] = llm.configured
    return summary
