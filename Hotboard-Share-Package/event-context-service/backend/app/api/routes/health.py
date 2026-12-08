"""健康检查。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ... import __version__
from ...schemas import HealthOut
from ..deps import get_db_session

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db_session)) -> HealthOut:
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception as exc:  # noqa: BLE001 —— 健康检查需要报告数据库状态
        database = f"error: {exc}"
    return HealthOut(status="ok" if database == "ok" else "degraded", version=__version__, database=database)
