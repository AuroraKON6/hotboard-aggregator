"""分析任务：创建与查询。

幂等规则：携带 url 时，同一标准化 URL 已存在未失败的任务则直接复用。
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import AnalysisJob, JobStatus
from ...schemas import AnalysisCreate, AnalysisOut
from ...services.url_normalize import url_key
from ..deps import get_db_session

router = APIRouter(prefix="/analyses", tags=["analyses"])

# 这些状态的任务被视为“有效”，重复提交直接复用
REUSABLE_STATUSES = (JobStatus.PENDING.value, JobStatus.RUNNING.value, JobStatus.COMPLETED.value)


@router.post("", response_model=AnalysisOut, status_code=202)
def create_analysis(payload: AnalysisCreate, db: Session = Depends(get_db_session)) -> AnalysisOut:
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title 不能为空")

    key = url_key(payload.url) if payload.url else None
    if payload.url and key is None:
        raise HTTPException(status_code=422, detail="url 不是合法的 http/https 链接")

    if key is not None:
        existing = db.execute(
            select(AnalysisJob)
            .where(AnalysisJob.url_key == key, AnalysisJob.status.in_(REUSABLE_STATUSES))
            .order_by(AnalysisJob.created_at.desc(), AnalysisJob.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        if existing is not None:
            return _to_out(existing)

    job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title=title,
        url=payload.url,
        url_key=key,
        status=JobStatus.PENDING.value,
        phase="queued",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return _to_out(job)


@router.get("/{job_id}", response_model=AnalysisOut)
def get_analysis(job_id: str, db: Session = Depends(get_db_session)) -> AnalysisOut:
    job = db.execute(
        select(AnalysisJob).where(AnalysisJob.job_id == job_id)
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _to_out(job)


def _to_out(job: AnalysisJob) -> AnalysisOut:
    return AnalysisOut(
        job_id=job.job_id,
        title=job.title,
        url=job.url,
        status=job.status,
        phase=job.phase,
        result=job.result,
        error=job.error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )
