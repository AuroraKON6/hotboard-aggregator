"""来源与关系查询、人工预置来源。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import (
    AnalysisJob,
    ArticleCandidateRelation,
    ManualSource,
    Source,
    SourceEvidence,
)
from ...schemas import (
    EvidenceOut,
    ManualSourceIn,
    RelationDetailOut,
    SourceOut,
)
from ...services.url_normalize import url_key
from ..deps import get_db_session

router = APIRouter(tags=["sources"])


def _get_job(db: Session, job_id: str) -> AnalysisJob:
    job = db.execute(
        select(AnalysisJob).where(AnalysisJob.job_id == job_id)
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return job


@router.get("/analyses/{job_id}/sources", response_model=list[SourceOut])
def list_job_sources(job_id: str, db: Session = Depends(get_db_session)):
    job = _get_job(db, job_id)
    rows = db.execute(
        select(Source)
        .where(Source.job_id == job.id)
        .order_by(Source.id.asc())
    ).scalars().all()
    return [
        SourceOut(
            id=r.id,
            job_id=r.job_id,
            provider=r.provider,
            title=r.title,
            url=r.url,
            published_at=r.published_at,
            summary=r.summary,
            snapshot_url=r.snapshot_url,
            is_duplicate=r.is_duplicate,
        )
        for r in rows
    ]


@router.get("/analyses/{job_id}/relations", response_model=list[RelationDetailOut])
def list_job_relations(job_id: str, db: Session = Depends(get_db_session)):
    """任务内的文章对关系（含安全规则降级信息与证据）。"""
    job = _get_job(db, job_id)
    relations = db.execute(
        select(ArticleCandidateRelation)
        .where(ArticleCandidateRelation.job_id == job.id)
        .order_by(ArticleCandidateRelation.id.asc())
    ).scalars().all()

    out = []
    for relation in relations:
        evidence_rows = db.execute(
            select(SourceEvidence).where(
                SourceEvidence.job_id == job.id,
                SourceEvidence.source_id.in_([relation.source_a_id, relation.source_b_id]),
            )
        ).scalars().all()
        out.append(
            RelationDetailOut(
                id=relation.id,
                source_a_id=relation.source_a_id,
                source_b_id=relation.source_b_id,
                link_type=relation.link_type,
                relation_type=relation.relation_type,
                confidence=relation.confidence,
                temporal_order=relation.temporal_order,
                original_relation_type=relation.original_relation_type,
                downgrade_reason=relation.downgrade_reason,
                merged=relation.merged,
                rationale=relation.rationale,
                evidence=[
                    EvidenceOut(
                        id=e.id,
                        source_id=e.source_id,
                        kind=e.kind,
                        snippet=e.snippet,
                    )
                    for e in evidence_rows
                ],
            )
        )
    return out


@router.post("/manual-sources", response_model=SourceOut, status_code=201)
def create_manual_source(payload: ManualSourceIn, db: Session = Depends(get_db_session)):
    """管理员/测试预置已知来源链接（ManualProvider 的数据源）。"""
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title 不能为空")

    key = url_key(payload.url) if payload.url else None
    if payload.url and key is None:
        raise HTTPException(status_code=422, detail="url 不是合法的 http/https 链接")
    snapshot_key = url_key(payload.snapshot_url) if payload.snapshot_url else None
    if payload.snapshot_url and snapshot_key is None:
        raise HTTPException(status_code=422, detail="snapshot_url 不是合法的 http/https 链接")

    row = ManualSource(
        title=title,
        url=payload.url,
        url_key=key,
        published_at=payload.published_at,
        summary=(payload.summary or "")[:500] or None,
        snapshot_url=payload.snapshot_url,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return SourceOut(
        id=row.id,
        job_id=0,  # 预置来源不隶属任何任务
        provider="manual",
        title=row.title,
        url=row.url,
        published_at=row.published_at,
        summary=row.summary,
        snapshot_url=row.snapshot_url,
        is_duplicate=False,
    )
