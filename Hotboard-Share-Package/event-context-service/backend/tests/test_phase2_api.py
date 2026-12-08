"""第二阶段 API：人工来源、任务来源/关系查询、故事与时间线。"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select

from app.models import (
    AnalysisJob,
    ArticleCandidateRelation,
    Event,
    JobStatus,
    Source,
    Story,
)


def _make_completed_job(db) -> AnalysisJob:
    job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title="API 测试任务",
        status=JobStatus.COMPLETED.value,
        phase="done",
    )
    db.add(job)
    db.commit()
    return job


def test_create_manual_source(client):
    resp = client.post(
        "/api/manual-sources",
        json={
            "title": "某事件背景资料（管理员预置）",
            "url": "https://archive.example.com/bg",
            "summary": "背景说明",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["provider"] == "manual"
    assert body["url"] == "https://archive.example.com/bg"


def test_create_manual_source_validates(client):
    assert client.post("/api/manual-sources", json={"title": ""}).status_code == 422
    assert (
        client.post(
            "/api/manual-sources", json={"title": "x", "url": "ftp://bad"}
        ).status_code
        == 422
    )


def test_list_job_sources_and_relations(client, db):
    job = _make_completed_job(db)
    s1 = Source(job_id=job.id, provider="manual", title="来源一", url="https://a.example.com/1")
    s2 = Source(job_id=job.id, provider="manual", title="来源二", url="https://a.example.com/2")
    db.add_all([s1, s2])
    db.flush()
    db.add(
        ArticleCandidateRelation(
            job_id=job.id,
            source_a_id=s1.id,
            source_b_id=s2.id,
            link_type="same_story_arc",
            relation_type="response",
            confidence=0.8,
            temporal_order="precedes",
            rationale="来源二回应来源一",
        )
    )
    db.commit()

    sources_resp = client.get(f"/api/analyses/{job.job_id}/sources")
    assert sources_resp.status_code == 200
    assert len(sources_resp.json()) == 2

    relations_resp = client.get(f"/api/analyses/{job.job_id}/relations")
    assert relations_resp.status_code == 200
    body = relations_resp.json()
    assert len(body) == 1
    assert body[0]["relation_type"] == "response"
    assert body[0]["temporal_order"] == "precedes"
    assert isinstance(body[0]["evidence"], list)


def test_timeline_api_enforces_public_constraints(client, db):
    job = _make_completed_job(db)
    story = Story(slug="story-demo", title="演示故事线", summary="story_arc", status="draft")
    db.add(story)
    db.flush()

    node = Event(
        story_id=story.id,
        job_id=job.id,
        title="节点一：事件曝光",
        summary="短摘要",
        phase="trigger",
        occurred_at=datetime(2026, 7, 1, 8, 0),
        source_url="https://news.example.com/1",
        position=0,
    )
    db.add(node)
    db.commit()

    resp = client.get("/api/stories/story-demo/timeline")
    assert resp.status_code == 200
    body = resp.json()
    assert body["story"]["slug"] == "story-demo"
    assert body["story"]["job_id"] == job.job_id
    assert len(body["nodes"]) == 1
    # 公开节点必须带原文链接，且不包含正文
    assert body["nodes"][0]["source_url"] == "https://news.example.com/1"
    assert "content" not in body["nodes"][0]

    stories_resp = client.get("/api/stories")
    assert stories_resp.status_code == 200
    assert any(s["slug"] == "story-demo" for s in stories_resp.json())


def test_timeline_404_for_unknown_slug(client):
    assert client.get("/api/stories/no-such/timeline").status_code == 404
