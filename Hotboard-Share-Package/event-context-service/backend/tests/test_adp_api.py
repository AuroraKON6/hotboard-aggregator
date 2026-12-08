"""ADP HTTP 工具接口：鉴权、历史年份、快照与无结果契约。"""
from __future__ import annotations

from datetime import datetime

from app.config import get_settings
from app.models import Article
from app.services.url_normalize import url_key


def _article(db, *, title: str, url: str, seen: datetime, snapshot_url: str | None = None):
    row = Article(
        url=url,
        url_key=url_key(url),
        normalized_url=url,
        title=title,
        source="hotboard",
        snapshot_url=snapshot_url,
        first_seen_at=seen,
        last_seen_at=seen,
    )
    db.add(row)
    db.commit()
    return row


def test_adp_search_returns_chronological_sources_and_snapshot(client, db):
    _article(
        db,
        title="某事件早期调查进展",
        url="https://news.example.com/early",
        seen=datetime(2019, 2, 1),
        snapshot_url="https://img.example.com/early.jpg",
    )
    _article(
        db,
        title="某事件后续处理结果",
        url="https://news.example.com/later",
        seen=datetime(2019, 8, 1),
    )

    resp = client.get("/api/adp/search", params={"query": "2019 年某事件", "limit": 5})
    assert resp.status_code == 200
    context = resp.json()["context"]
    assert context["status"] == "ok"
    assert context["date_range"] == "2019 年"
    assert [s["title"] for s in context["sources"]] == [
        "某事件早期调查进展",
        "某事件后续处理结果",
    ]
    assert context["sources"][0]["snapshot_url"] == "https://img.example.com/early.jpg"
    assert all(s["url"].startswith("https://") for s in context["sources"])


def test_adp_search_keeps_seed_hot_news_url(client):
    resp = client.get(
        "/api/adp/search",
        params={
            "query": "当前热点新闻",
            "url": "https://news.example.com/current?id=1",
        },
    )
    assert resp.status_code == 200
    sources = resp.json()["context"]["sources"]
    assert len(sources) == 1
    assert sources[0]["provider"] == "seed"
    assert sources[0]["url"] == "https://news.example.com/current?id=1"


def test_adp_search_empty_is_explicit(client):
    resp = client.get("/api/adp/search", params={"query": "完全不存在的随机事件词"})
    assert resp.status_code == 200
    context = resp.json()["context"]
    assert context["status"] == "empty"
    assert context["count"] == 0
    assert context["sources"] == []


def test_adp_search_validates_date_range(client):
    resp = client.get(
        "/api/adp/search",
        params={
            "query": "某事件",
            "start_date": "2020-12-31",
            "end_date": "2020-01-01",
        },
    )
    assert resp.status_code == 422
    assert "start_date" in resp.json()["detail"]


def test_adp_search_bearer_auth(client):
    settings = get_settings()
    previous = settings.adp_api_bearer_token
    settings.adp_api_bearer_token = "test-adp-token"
    try:
        assert client.get("/api/adp/search", params={"query": "某事件"}).status_code == 401
        bad = client.get(
            "/api/adp/search",
            params={"query": "某事件"},
            headers={"Authorization": "Bearer wrong"},
        )
        assert bad.status_code == 401
        ok = client.get(
            "/api/adp/search",
            params={"query": "某事件"},
            headers={"Authorization": "Bearer test-adp-token"},
        )
        assert ok.status_code == 200
    finally:
        settings.adp_api_bearer_token = previous
