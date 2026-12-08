"""独立 Worker：轮询 analysis_jobs 表并处理任务。

启动方式（在 backend/ 目录下）：
    python -m app.worker

当前处理逻辑执行完整分析管线：来源发现、结构化抽取、关系分析、聚类与时间线生成，
并保证任务生命周期（pending → running → completed / failed）闭环。
"""
from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime
from typing import List, Optional

from sqlalchemy import select

from .config import get_settings
from .database import SessionLocal, utcnow
from .models import AnalysisJob, JobStatus

logger = logging.getLogger("ect.worker")


def _run_pipeline(db, job: AnalysisJob) -> dict:
    """第二阶段分析管线。延迟导入，避免 worker 空转时加载全部依赖。"""
    from .analysis.llm_client import LLMClient
    from .analysis.orchestrator import run_analysis
    from .services.providers import build_registry

    settings = get_settings()
    llm = LLMClient(settings)
    registry = build_registry(settings, db)
    return run_analysis(db, job, llm=llm, registry=registry, settings=settings)

# 终态：不会被再次领取
TERMINAL_STATUSES = (JobStatus.COMPLETED.value, JobStatus.FAILED.value)


def claim_pending_jobs(db, batch_size: int = 1) -> List[AnalysisJob]:
    """原子领取最旧的 pending 任务。

    多 worker 并发时，靠行级 UPDATE 的先后保证同一任务只被一个 worker 领走；
    SQLite 单写者模型下同样安全。
    """
    stmt = (
        select(AnalysisJob)
        .where(AnalysisJob.status == JobStatus.PENDING.value)
        .order_by(AnalysisJob.created_at.asc(), AnalysisJob.id.asc())
        .limit(batch_size)
    )
    jobs = list(db.execute(stmt).scalars())
    claimed: List[AnalysisJob] = []
    for job in jobs:
        result = db.execute(
            select(AnalysisJob.id)
            .where(AnalysisJob.id == job.id, AnalysisJob.status == JobStatus.PENDING.value)
        ).first()
        if result is None:
            continue  # 已被其他 worker 领取
        job.status = JobStatus.RUNNING.value
        job.started_at = utcnow()
        claimed.append(job)
    db.commit()
    return claimed


def process_job(db, job: AnalysisJob) -> None:
    """处理单个任务。任何异常都会转成 failed + 可诊断 error，不会丢失记录。"""
    try:
        job.phase = "fetching"
        db.commit()

        result = _run_pipeline(db, job)

        job.phase = "summarizing"
        db.commit()

        # 先取时间再改状态，避免收尾阶段异常导致状态与时间不一致
        finished = utcnow()
        job.status = JobStatus.COMPLETED.value
        job.phase = "done"
        job.result = result
        job.error = None
        job.finished_at = finished
        db.commit()
        logger.info("任务完成 job_id=%s", job.job_id)
    except Exception as exc:  # noqa: BLE001 —— 任务失败必须落库而不是抛出
        db.rollback()
        try:
            finished = utcnow()
        except Exception:  # noqa: BLE001 —— 时钟异常也不能阻止错误落库
            finished = None
        job.status = JobStatus.FAILED.value
        job.phase = "error"
        job.error = f"{type(exc).__name__}: {exc}"
        job.finished_at = finished
        db.commit()
        logger.exception("任务失败 job_id=%s", job.job_id)


def run_once(db, batch_size: int = 1) -> int:
    """领取并处理一批任务，返回处理数量。"""
    jobs = claim_pending_jobs(db, batch_size=batch_size)
    for job in jobs:
        process_job(db, job)
    return len(jobs)


def run_forever(poll_interval: Optional[float] = None, batch_size: Optional[int] = None) -> None:
    settings = get_settings()
    poll_interval = poll_interval if poll_interval is not None else settings.worker_poll_interval
    batch_size = batch_size if batch_size is not None else settings.worker_batch_size
    logger.info("worker 启动：轮询间隔 %.1fs，批量 %d", poll_interval, batch_size)
    while True:
        db = SessionLocal()
        try:
            processed = run_once(db, batch_size=batch_size)
        except Exception:  # noqa: BLE001 —— 循环体必须存活
            logger.exception("worker 轮询异常，等待下一轮")
        finally:
            db.close()
        if processed == 0:
            time.sleep(poll_interval)


def main() -> None:
    parser = argparse.ArgumentParser(description="事件脉络分析任务 worker")
    parser.add_argument("--once", action="store_true", help="只处理当前积压的任务后退出")
    parser.add_argument("--interval", type=float, default=None, help="轮询间隔（秒）")
    parser.add_argument("--batch-size", type=int, default=None, help="每轮最多领取的任务数")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.once:
        db = SessionLocal()
        try:
            processed = run_once(db, batch_size=args.batch_size or get_settings().worker_batch_size)
            logger.info("单次模式：处理了 %d 个任务", processed)
        finally:
            db.close()
    else:
        run_forever(poll_interval=args.interval, batch_size=args.batch_size)


if __name__ == "__main__":
    main()
