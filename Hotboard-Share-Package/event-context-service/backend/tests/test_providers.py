"""SourceProvider 体系：故障隔离、单独关闭、各实现行为（全程离线）。"""
from __future__ import annotations

from datetime import datetime

import httpx
import pytest
import respx
from sqlalchemy import select

from app.analysis.schemas import DiscoveredSource, SearchSeed
from app.config import Settings
from app.models import Article, ManualSource
from app.services.providers import (
    GdeltProvider,
    LocalHistoryProvider,
    ManualProvider,
    ProviderRegistry,
)
from app.services.providers.base import SourceProvider
from app.services.url_normalize import url_key


class _FailingProvider(SourceProvider):
    name = "broken"

    def enabled(self, settings):
        return True

    def discover(self, seed, settings):
        raise RuntimeError("模拟 provider 故障")


class _FixedProvider(SourceProvider):
    def __init__(self, name, items):
        self.name = name
        self._items = items

    def discover(self, seed, settings):
        return list(self._items)


def _settings(providers: str = "local,gdelt,manual") -> Settings:
    return Settings(providers=providers, gdelt_base_url="http://gdelt.test/api/doc")


def test_provider_failure_does_not_stop_others():
    registry = ProviderRegistry(_settings(providers="local,gdelt,manual,ok"))
    registry.register(_FailingProvider())
    registry.register(
        _FixedProvider("ok", [DiscoveredSource(provider="ok", title="正常来源")])
    )

    found, report = registry.discover(SearchSeed(title="任意"))

    assert len(found) == 1
    assert report["broken"]["status"] == "error"
    assert "模拟 provider 故障" in report["broken"]["error"]
    assert report["ok"]["status"] == "ok"
    assert report["ok"]["count"] == 1


def test_provider_can_be_disabled_individually():
    registry = ProviderRegistry(_settings(providers="manual"))
    registry.register(
        _FixedProvider("local_history", [DiscoveredSource(provider="local_history", title="不应出现")])
    )
    registry.register(
        _FixedProvider("manual", [DiscoveredSource(provider="manual", title="应出现")])
    )

    found, report = registry.discover(SearchSeed(title="任意"))

    assert [f.title for f in found] == ["应出现"]
    assert report["local_history"]["status"] == "disabled"
    assert report["manual"]["status"] == "ok"


def test_local_history_provider_matches_by_title(db):
    db.add(
        Article(
            url="https://weibo.example.com/post/1",
            url_key=url_key("https://weibo.example.com/post/1"),
            normalized_url="https://weibo.example.com/post/1",
            title="某市发布限行新政引发热议",
            source="weibo",
            first_seen_at=datetime(2026, 8, 1),
            last_seen_at=datetime(2026, 8, 2),
        )
    )
    db.add(
        Article(
            url="https://zhihu.example.com/q/2",
            url_key=url_key("https://zhihu.example.com/q/2"),
            normalized_url="https://zhihu.example.com/q/2",
            title="完全无关的美食推荐",
            source="zhihu",
            first_seen_at=datetime(2026, 8, 1),
            last_seen_at=datetime(2026, 8, 1),
        )
    )
    db.commit()

    provider = LocalHistoryProvider(db)
    results = provider.discover(SearchSeed(title="某市发布限行新政"), _settings())

    assert len(results) == 1
    assert results[0].title.startswith("某市发布限行新政")
    assert results[0].url == "https://weibo.example.com/post/1"


def test_manual_provider_returns_db_and_injected_sources(db):
    db.add(ManualSource(title="管理员预置：某事件背景资料", url="https://archive.example.com/bg"))
    db.commit()

    injected = DiscoveredSource(provider="manual", title="测试注入：某事件背景补充", url="https://x.example.com/i")
    provider = ManualProvider(db=db, sources=[injected])
    results = provider.discover(SearchSeed(title="某事件背景"), _settings())

    titles = {r.title for r in results}
    assert "管理员预置：某事件背景资料" in titles
    assert "测试注入：某事件背景补充" in titles


@respx.mock
def test_gdelt_provider_parses_doc_api():
    respx.get("http://gdelt.test/api/doc").mock(
        return_value=httpx.Response(
            200,
            json={
                "articles": [
                    {
                        "url": "https://news.example.com/old-report",
                        "title": "旧报道：某事件早期进展",
                        "seendate": "20260701T080000Z",
                        "summary": "早期报道摘要",
                        "socialimage": "https://img.example.com/old-report.jpg",
                    }
                ]
            },
        )
    )
    provider = GdeltProvider()
    results = provider.discover(SearchSeed(title="某事件"), _settings())

    assert len(results) == 1
    assert results[0].url == "https://news.example.com/old-report"
    assert results[0].published_at == datetime(2026, 7, 1)
    assert results[0].snapshot_url == "https://img.example.com/old-report.jpg"


@respx.mock
def test_gdelt_provider_drops_results_unrelated_to_query():
    respx.get("http://gdelt.test/api/doc").mock(
        return_value=httpx.Response(
            200,
            json={
                "articles": [
                    {
                        "url": "https://news.example.com/unrelated",
                        "title": "SEMI launches chip materials alliance",
                        "seendate": "20260822T080000Z",
                        "summary": "A business report unrelated to the requested typhoon.",
                    },
                    {
                        "url": "https://news.example.com/relevant",
                        "title": "台风简拉维登陆福建泉州，多地启动应急响应",
                        "seendate": "20260824T080000Z",
                        "summary": "台风登陆后的最新进展。",
                    },
                ]
            },
        )
    )

    provider = GdeltProvider()
    results = provider.discover(SearchSeed(title="台风简拉维登陆福建泉州"), _settings())

    assert [item.url for item in results] == ["https://news.example.com/relevant"]


@respx.mock
def test_gdelt_provider_error_is_isolated_by_registry():
    respx.get("http://gdelt.test/api/doc").mock(return_value=httpx.Response(500))
    registry = ProviderRegistry(_settings(providers="gdelt,manual"))
    registry.register(GdeltProvider())
    registry.register(
        _FixedProvider("manual", [DiscoveredSource(provider="manual", title="仍然可用")])
    )

    found, report = registry.discover(SearchSeed(title="某事件"))

    assert report["gdelt"]["status"] == "error"
    assert [f.title for f in found] == ["仍然可用"]
