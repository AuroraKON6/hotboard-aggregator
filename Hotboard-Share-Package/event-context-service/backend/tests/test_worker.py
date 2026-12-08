"""Worker 任务生命周期测试：直接操作数据库，不启动轮询循环。"""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import AnalysisJob, JobStatus
from app.worker import claim_pending_jobs, process_job, run_once


def _make_job(db, title: str = "测试热点", url: str | None = None, **overrides) -> AnalysisJob:
    job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title=title,
        url=url,
        url_key=f"key-{uuid.uuid4().hex[:8]}",
        status=JobStatus.PENDING.value,
        phase="queued",
        **overrides,
    )
    db.add(job)
    db.commit()
    return job


def test_run_once_completes_pending_job(db):
    job = _make_job(db, title="某热点事件", url="https://example.com/a")
    processed = run_once(db, batch_size=5)

    assert processed == 1
    db.refresh(job)
    assert job.status == JobStatus.COMPLETED.value
    assert job.phase == "done"
    assert job.error is None
    assert job.result is not None
    # 第二阶段：结果是管线摘要（含 provider 诊断），即使没有来源也不失败
    assert "providers" in job.result
    assert job.started_at is not None and job.finished_at is not None
    assert job.finished_at >= job.started_at


def test_run_once_reports_provider_failure_without_failing_job(db, monkeypatch):
    """provider 失败只记录诊断，任务仍然成功完成。"""
    from app.services.providers import base as providers_base

    class ExplodingProvider(providers_base.SourceProvider):
        name = "broken"

        def enabled(self, settings):
            return True

        def discover(self, seed, settings):
            raise RuntimeError("provider 模拟故障")

    original_build = __import__("app.services.providers", fromlist=["build_registry"]).build_registry

    def patched_build(settings, db_session, **kwargs):
        registry = original_build(settings, db_session, **kwargs)
        registry.register(ExplodingProvider())
        return registry

    # worker 在 _run_pipeline 内延迟导入，需 patch 提供方模块上的属性
    monkeypatch.setattr("app.services.providers.build_registry", patched_build)

    job = _make_job(db, title="带故障 provider 的任务")
    run_once(db)
    db.refresh(job)

    assert job.status == JobStatus.COMPLETED.value
    assert job.result["providers"]["broken"]["status"] == "error"
    assert "模拟故障" in job.result["providers"]["broken"]["error"]
    # 其他 provider 仍然执行
    assert job.result["providers"]["local_history"]["status"] == "ok"


def test_pipeline_exception_marks_job_failed_with_diagnostic(db, monkeypatch):
    """管线内部异常 → failed + 可诊断错误，任务记录保留。"""

    def boom(*args, **kwargs):
        raise RuntimeError("模拟管线内部错误")

    monkeypatch.setattr("app.worker._run_pipeline", boom)
    job = _make_job(db)
    process_job(db, job)

    refreshed = db.execute(select(AnalysisJob).where(AnalysisJob.id == job.id)).scalar_one()
    assert refreshed.status == JobStatus.FAILED.value
    assert refreshed.phase == "error"
    assert refreshed.error is not None
    assert "模拟管线内部错误" in refreshed.error


def test_run_once_no_pending_returns_zero(db):
    assert run_once(db) == 0


def test_claim_is_idempotent_for_already_claimed(db):
    job = _make_job(db)
    first = claim_pending_jobs(db, batch_size=5)
    assert [j.id for j in first] == [job.id]

    second = claim_pending_jobs(db, batch_size=5)
    assert second == []  # 已领取（running）不会再被领取


def test_terminal_jobs_are_not_reprocessed(db):
    job = _make_job(db)
    run_once(db)
    db.refresh(job)
    assert job.status == JobStatus.COMPLETED.value

    assert run_once(db) == 0  # completed 不会被再次领取
