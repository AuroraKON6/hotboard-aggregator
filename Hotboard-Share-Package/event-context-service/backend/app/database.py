"""数据库引擎与会话管理。

约定：
- 所有时间字段存 UTC naive datetime（见 docs/DATA_MODEL.md 第 4 节）。
- 生产/开发通过 DATABASE_URL 切换方言，ORM 只使用通用类型。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


def _make_engine(database_url: str):
    kwargs: dict = {"future": True}
    if database_url.startswith("sqlite"):
        # 允许多线程（FastAPI/worker）共享 SQLite 连接
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(database_url, **kwargs)


settings = get_settings()
engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def utcnow() -> datetime:
    """统一的当前时间：UTC、naive。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖注入用的请求级会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
