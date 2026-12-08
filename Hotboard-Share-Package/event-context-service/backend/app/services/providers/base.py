"""SourceProvider 统一接口与注册表。

核心约束：任何 provider 都可以单独关闭或失败，其他 provider 必须继续工作。
注册表逐个调用并捕获异常，失败只记录诊断信息。
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Sequence

from ...analysis.schemas import DiscoveredSource, SearchSeed
from ...config import Settings

logger = logging.getLogger("ect.providers")


class SourceProvider(ABC):
    """来源提供方接口。"""

    #: 唯一名称，用于开关配置（ECT_PROVIDERS）与诊断记录
    name: str = "base"

    def enabled(self, settings: Settings) -> bool:
        """是否启用：默认按 ECT_PROVIDERS 逗号列表判断。"""
        wanted = {p.strip().lower() for p in (settings.providers or "").split(",") if p.strip()}
        return self.name in wanted

    @abstractmethod
    def discover(self, seed: SearchSeed, settings: Settings) -> List[DiscoveredSource]:
        """根据种子检索候选来源。抛异常表示本 provider 失败（由注册表隔离）。"""


class ProviderRegistry:
    """按顺序执行 provider，并保证故障隔离。"""

    def __init__(self, settings: Settings, providers: Optional[Sequence[SourceProvider]] = None):
        self.settings = settings
        self.providers: List[SourceProvider] = list(providers) if providers is not None else []

    def register(self, provider: SourceProvider) -> None:
        self.providers.append(provider)

    def discover(
        self, seed: SearchSeed, limit: Optional[int] = None
    ) -> tuple[List[DiscoveredSource], Dict[str, Dict]]:
        """运行全部启用的 provider。

        返回 (候选来源列表, 每个 provider 的诊断信息)。
        """
        limit = limit if limit is not None else self.settings.provider_max_results
        found: List[DiscoveredSource] = []
        report: Dict[str, Dict] = {}

        for provider in self.providers:
            name = provider.name
            if not provider.enabled(self.settings):
                report[name] = {"status": "disabled"}
                continue
            try:
                items = provider.discover(seed, self.settings)
            except Exception as exc:  # noqa: BLE001 —— 故障隔离：单个失败不影响其他
                logger.warning("provider %s 失败：%s", name, exc)
                report[name] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
                continue
            kept = 0
            for item in items:
                if len(found) >= limit:
                    break
                item.provider = name
                found.append(item)
                kept += 1
            report[name] = {"status": "ok", "count": kept}

        return found, report
