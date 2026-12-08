"""SourceProvider 体系：统一接口、故障隔离的注册表、三种实现。"""
from __future__ import annotations

from typing import Optional

import httpx
from sqlalchemy.orm import Session

from ...config import Settings
from .base import ProviderRegistry, SourceProvider
from .gdelt import GdeltProvider
from .local import LocalHistoryProvider, ManualProvider

__all__ = [
    "ProviderRegistry",
    "SourceProvider",
    "LocalHistoryProvider",
    "GdeltProvider",
    "ManualProvider",
    "build_registry",
]


def build_registry(
    settings: Settings,
    db: Session,
    gdelt_transport: Optional[httpx.BaseTransport] = None,
    manual_sources: Optional[list] = None,
) -> ProviderRegistry:
    """组装默认注册表：本地历史 → GDELT → 人工预置。"""
    registry = ProviderRegistry(settings)
    registry.register(LocalHistoryProvider(db))
    registry.register(GdeltProvider(transport=gdelt_transport))
    registry.register(ManualProvider(db=db, sources=manual_sources))
    return registry
