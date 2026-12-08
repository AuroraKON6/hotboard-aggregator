"""故事线详情端点（/stories/{slug}/detail）：前端详情页数据契约。"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select

from app.models import (
    AnalysisJob,
    Event,
    JobStatus,
    Source,
    Story,
    StoryEventLink,
)


def _seed_story(db) -> tuple:
    """构造一个带多来源节点的完整故事线。"""
    job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title="演示：某品牌发布会事故",
        status=JobStatus.COMPLETED.value,
        phase="done",
    )
    db.add(job)
    db.flush()

    story = Story(
        slug="story-demo",
        title="某品牌发布会现场事故",
        summary="故事线类型：story_arc",
        status="draft",
    )
    db.add(story)
    db.flush()

    node_specs = [
        ("background", "此前该品牌发布会安全预案已被质疑", 0),
        ("trigger", "发布会现场突发设备事故", 1),
        ("response", "品牌官方发布致歉声明", 2),
        ("outcome", "监管部门公布处理结果", 3),
    ]
    for phase, title, position in node_specs:
        node = Event(
            story_id=story.id,
            job_id=job.id,
            occurred_at=datetime(2026, 8, position + 1, 10, 0),
            title=title,
            summary=f"{title}（摘要）",
            phase=phase,
            source_url=f"https://news.example.com/demo/{position}",
            snapshot_url=("https://img.example.com/demo/0.jpg" if position == 0 else None),
            position=position,
            time_basis="event",
            confidence=0.8,
            rationale="官方通报支持该判定",
        )
        db.add(node)
        db.flush()

        # 每个节点两个支撑来源，其一为转载
        s1 = Source(
            job_id=job.id,
            provider="manual",
            title=f"{title}（原始报道）",
            url=f"https://news.example.com/demo/{position}",
            url_key=f"key-{position}",
            published_at=datetime(2026, 8, position + 1, 11, 0),
            summary="原始报道摘要",
            snapshot_url=("https://img.example.com/demo/0.jpg" if position == 0 else None),
            is_duplicate=False,
        )
        s2 = Source(
            job_id=job.id,
            provider="gdelt",
            title=f"{title}（转载）",
            url=f"https://mirror.example.com/demo/{position}",
            url_key=f"key-mirror-{position}",
            published_at=datetime(2026, 8, position + 1, 12, 0),
            summary="转载摘要",
            is_duplicate=True,
        )
        db.add_all([s1, s2])
        db.flush()
        db.add_all(
            [
                StoryEventLink(event_id=node.id, source_id=s1.id, relation_type=phase),
                StoryEventLink(event_id=node.id, source_id=s2.id, relation_type=phase),
            ]
        )
    db.commit()
    return job, story


def test_story_detail_returns_full_contract(client, db):
    _job, story = _seed_story(db)

    resp = client.get("/api/stories/story-demo/detail")
    assert resp.status_code == 200
    body = resp.json()

    # 头部元信息
    head = body["story"]
    assert head["slug"] == "story-demo"
    assert head["title"] == "某品牌发布会现场事故"
    assert head["status"] == "completed"
    assert head["source_count"] == 4  # 转载不独立计数
    assert head["first_seen_at"] is not None
    assert head["last_updated_at"] is not None
    assert head["brief"]

    # 节点：阶段标签、多来源、可信度、为什么相关
    nodes = body["nodes"]
    assert len(nodes) == 4
    phases = {n["phase"] for n in nodes}
    assert {"background", "trigger", "response", "outcome"} <= phases
    for n in nodes:
        assert n["phase_label"] in ("背景", "导火索", "回应", "结果", "发展", "后续", "相关")
        assert n["primary_source_url"] == n["source_url"]
        assert len(n["sources"]) == 2
        providers = {s["provider"] for s in n["sources"]}
        assert providers == {"manual", "gdelt"}
        assert n["confidence"] == 0.8
        assert n["rationale"] == "官方通报支持该判定"
        assert n["time_basis"] == "event"
    assert nodes[0]["primary_snapshot_url"] == "https://img.example.com/demo/0.jpg"
    assert nodes[0]["sources"][0]["snapshot_url"] == "https://img.example.com/demo/0.jpg"

    # 有 background/trigger 节点 → 前因结论为 ok
    assert body["context_status"] == "ok"
    assert body["context_note"] is None


def test_story_detail_marks_insufficient_context(client, db):
    """没有任何 background/trigger 节点 → 明确提示证据不足。"""
    job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title="演示：无前因故事",
        status=JobStatus.COMPLETED.value,
    )
    db.add(job)
    db.flush()
    story = Story(slug="story-no-context", title="只有发展节点的故事", status="draft")
    db.add(story)
    db.flush()
    node = Event(
        story_id=story.id,
        job_id=job.id,
        occurred_at=datetime(2026, 8, 1, 10, 0),
        title="孤立事件",
        phase="development",
        source_url="https://news.example.com/only",
        position=0,
    )
    db.add(node)
    db.commit()

    resp = client.get("/api/stories/story-no-context/detail")
    assert resp.status_code == 200
    body = resp.json()
    assert body["context_status"] == "insufficient"
    assert "暂未找到可靠前因" in body["context_note"]


def test_story_detail_accepts_numeric_id(client, db):
    """前端路由 /stories/:id 使用数字 id 也能命中。"""
    _job, story = _seed_story(db)
    resp = client.get(f"/api/stories/{story.id}/detail")
    assert resp.status_code == 200
    assert resp.json()["story"]["slug"] == "story-demo"


def test_story_detail_404(client):
    assert client.get("/api/stories/no-such/detail").status_code == 404


def test_timeline_keeps_public_constraints(client, db):
    """旧 timeline 端点仍然只暴露公开字段（向后兼容）。"""
    _seed_story(db)
    resp = client.get("/api/stories/story-demo/timeline")
    assert resp.status_code == 200
    for n in resp.json()["nodes"]:
        assert n["source_url"]
        assert "content" not in n
