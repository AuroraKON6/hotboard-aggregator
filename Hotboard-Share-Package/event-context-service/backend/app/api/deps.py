"""API 依赖。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..database import get_db

__all__ = ["get_db_session"]

get_db_session = get_db
