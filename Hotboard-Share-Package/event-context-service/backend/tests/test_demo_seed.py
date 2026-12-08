"""演示数据种子：幂等、结构完整（前端详情页依赖该数据形态）。"""
from __future__ import annotations

from sqlalchemy import select

from app.services.demo_seed import (
    DEMO_NO_CONTEXT_SLUG,
    DEMO_SLUG,
    seed_demo,
)


def test_seed_demo_creates_full_story(db):
    result = seed_demo(db)
    assert result["created"] is True

    from app.models import Event, Source, Story

    story = db.execute(select(Story).where(Story.slug == DEMO_SLUG)).scalar_one()
    events = db.execute(
        select(Event).where(Event.story_id == story.id).order_by(Event.position)
    ).scalars().all()

    # 六个阶段齐全
    assert [e.phase for e in events] == [
        "background", "trigger", "development", "response", "outcome", "impact",
    ]
    # 每个节点有原文链接、时间基准与可信度
    for e in events:
        assert e.source_url.startswith("https://")
        assert e.time_basis == "event"
        assert e.confidence is not None
        assert e.rationale

    sources = db.execute(select(Source)).scalars().all()
    # 6 节点 × 2 来源 + 反例故事 1 来源
    assert len(sources) == 13


def test_seed_demo_is_idempotent(db):
    first = seed_demo(db)
    second = seed_demo(db)
    assert first["created"] is True
    assert second["created"] is False
    assert first["story_id"] == second["story_id"]


def test_seed_demo_no_context_story_marks_insufficient(client, db):
    """反例故事只有发展节点 → 详情端点返回“暂未找到可靠前因”。"""
    seed_demo(db)
    resp = client.get(f"/api/stories/{DEMO_NO_CONTEXT_SLUG}/detail")
    assert resp.status_code == 200
    body = resp.json()
    assert body["context_status"] == "insufficient"
    assert "暂未找到可靠前因" in body["context_note"]


def test_seed_demo_story_detail_via_api(client, db):
    """主演示故事的详情端点满足前端页面全部数据需求。"""
    seed_demo(db)
    resp = client.get(f"/api/stories/{DEMO_SLUG}/detail")
    assert resp.status_code == 200
    body = resp.json()

    assert body["story"]["status"] == "completed"
    assert body["story"]["source_count"] == 6  # 12 来源中 6 个为转载
    assert body["context_status"] == "ok"

    nodes = body["nodes"]
    assert len(nodes) == 6
    labels = [n["phase_label"] for n in nodes]
    assert labels == ["背景", "导火索", "发展", "回应", "结果", "后续"]
    for node in nodes:
        assert node["primary_source_url"]
        assert len(node["sources"]) == 2
        dup = [s for s in node["sources"] if s["is_duplicate"]]
        assert len(dup) == 1  # 转载来源被明确标记
        assert node["confidence"] is not None
        assert node["rationale"]

    # 数字 id 同样可访问（前端路由 /stories/:id）
    numeric = client.get(f"/api/stories/{body['story']['id']}/detail")
    assert numeric.status_code == 200
