"""API 端到端测试：使用 FastAPI TestClient + 固定 fixture 数据。"""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import AnalysisJob, JobStatus
from app.services.hotboard_client import HotboardClient
from app.services.ingest import HotboardIngestor


def _ingest_fixture(db, fixture_payload):
    items = HotboardClient.extract_items(fixture_payload)
    HotboardIngestor(db).ingest(items, raw=fixture_payload)


# ---------- /api/health ----------


def test_health_ok(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["version"]


# ---------- /api/hot-items ----------


def test_hot_items_404_without_snapshot(client):
    resp = client.get("/api/hot-items")
    assert resp.status_code == 404
    assert "fetch-hotboard" in resp.json()["detail"]


def test_hot_items_returns_latest_snapshot(client, db, fixture_payload):
    _ingest_fixture(db, fixture_payload)

    resp = client.get("/api/hot-items")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 2  # 空 URL 条目不产生文章关联
    assert body["platform"] == "combined"

    first = body["items"][0]
    assert first["rank"] == 1
    assert first["title"].startswith("示例热点A")
    # 原始链接保留，供前端直接打开原文
    assert first["url"].startswith("https://s.weibo.com/weibo?q=example-a")
    assert first["collected_at"]


# ---------- POST /api/analyses ----------


def test_create_analysis_returns_pending(client):
    resp = client.post("/api/analyses", json={"title": "某热点", "url": "https://example.com/story/1"})
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "pending"
    assert body["phase"] == "queued"
    uuid.UUID(body["job_id"])  # 合法 UUID
    assert body["error"] is None


def test_create_analysis_without_url(client):
    resp = client.post("/api/analyses", json={"title": "只有标题"})
    assert resp.status_code == 202
    assert resp.json()["url"] is None


def test_create_analysis_idempotent_by_url(client):
    payload = {"title": "某热点", "url": "https://example.com/story/1?utm_source=x"}
    first = client.post("/api/analyses", json=payload).json()
    # 大小写不同 + 追踪参数不同，但逻辑上是同一链接 → 标准化后命中同一任务
    second = client.post(
        "/api/analyses", json={"title": "某热点", "url": "https://EXAMPLE.COM/story/1?spm=y"}
    ).json()
    assert first["job_id"] == second["job_id"]


def test_create_analysis_allows_retry_after_failure(client, db):
    url = "https://example.com/story/failed"
    first = client.post("/api/analyses", json={"title": "会失败的任务", "url": url}).json()

    job = db.execute(select(AnalysisJob).where(AnalysisJob.job_id == first["job_id"])).scalar_one()
    job.status = JobStatus.FAILED.value
    job.error = "模拟失败"
    db.commit()

    second = client.post("/api/analyses", json={"title": "重试", "url": url})
    assert second.status_code == 202
    assert second.json()["job_id"] != first["job_id"]


def test_create_analysis_validates_input(client):
    assert client.post("/api/analyses", json={"title": ""}).status_code == 422
    assert client.post("/api/analyses", json={"title": "   "}).status_code == 422
    assert client.post("/api/analyses", json={}).status_code == 422
    assert (
        client.post("/api/analyses", json={"title": "x", "url": "ftp://bad"}).status_code == 422
    )


# ---------- GET /api/analyses/{job_id} ----------


def test_get_analysis_roundtrip(client):
    created = client.post("/api/analyses", json={"title": "轮询我"}).json()
    resp = client.get(f"/api/analyses/{created['job_id']}")
    assert resp.status_code == 200
    assert resp.json()["job_id"] == created["job_id"]
    assert resp.json()["status"] == "pending"


def test_get_analysis_404(client):
    assert client.get("/api/analyses/no-such-id").status_code == 404
