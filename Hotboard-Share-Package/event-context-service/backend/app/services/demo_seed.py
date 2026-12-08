"""演示数据种子：一组完整的中文故事线（离线、幂等）。

用途：前端开发/演示/端到端测试。命令行执行：
    python -m app.cli seed-demo [--json]

写入内容（slug=demo-发布会展台倒塌事故）：
- 一个已完成的分析任务
- 6 个时间线节点：背景 → 导火索 → 发展 → 回应 → 结果 → 后续
- 每节点 2 个支撑来源（其一为转载，验证多来源展开与转载标记）
- 一个只有发展节点的故事（slug=demo-无前因事件），验证“暂未找到可靠前因”
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List

from sqlalchemy import select

from ..database import SessionLocal
from ..models import (
    AnalysisJob,
    Event,
    JobStatus,
    Source,
    Story,
    StoryEventLink,
)
from .url_normalize import url_key

DEMO_SLUG = "demo-发布会展台倒塌事故"
DEMO_NO_CONTEXT_SLUG = "demo-无前因事件"

# (phase, title, day, summary, rationale, confidence)
_DEMO_NODES: List[Dict[str, Any]] = [
    {
        "phase": "background",
        "title": "该展馆去年已被通报存在搭建安全隐患",
        "day": 1,
        "summary": "监管部门去年对该展馆进行安全检查，通报了多处展台搭建不规范的问题，要求限期整改。",
        "rationale": "监管通报记录显示该展馆此前已有同类隐患（背景）",
        "confidence": 0.72,
    },
    {
        "phase": "trigger",
        "title": "发布会当天展台桁架突然倒塌，多人受伤",
        "day": 12,
        "summary": "发布会进行中，主舞台上方桁架倒塌，造成现场 5 人受伤，活动紧急中止。",
        "rationale": "多家现场报道确认倒塌发生于发布会现场（导火索）",
        "confidence": 0.95,
    },
    {
        "phase": "development",
        "title": "事故现场视频在网络传播，展会主办方遭到追问",
        "day": 12,
        "summary": "现场观众拍摄的视频在社交平台快速传播，媒体向主办方追问搭建方资质。",
        "rationale": "社交平台传播记录与媒体报道相互印证（发展）",
        "confidence": 0.81,
    },
    {
        "phase": "response",
        "title": "主办方致歉并暂停所有展会活动",
        "day": 13,
        "summary": "主办方公开致歉，宣布暂停旗下全部展会活动，配合事故调查。",
        "rationale": "主办方官方声明原文支持该回应判定",
        "confidence": 0.9,
    },
    {
        "phase": "outcome",
        "title": "调查结果：搭建方违规作业，展馆管理失职",
        "day": 40,
        "summary": "调查组公布结果：搭建方未按方案施工、展馆方安全管理缺失，双方被立案处罚。",
        "rationale": "调查报告明确列出了事故原因与责任认定（结果）",
        "confidence": 0.93,
    },
    {
        "phase": "impact",
        "title": "全市展会搭建启动安全专项整治",
        "day": 55,
        "summary": "主管部门宣布对全市展会搭建行业开展为期三个月的安全专项整治。",
        "rationale": "主管部门通告显示整治行动由本次事故直接引发（后续）",
        "confidence": 0.78,
    },
]

_BASE = datetime(2026, 6, 1, 10, 0)

# 演示节点发生日期（绝对日期，避免跨月计算）
_NODE_DATES = {
    "background": datetime(2026, 5, 12, 10, 0),
    "trigger": datetime(2026, 6, 12, 14, 30),
    "development": datetime(2026, 6, 12, 18, 0),
    "response": datetime(2026, 6, 13, 9, 0),
    "outcome": datetime(2026, 7, 11, 10, 0),
    "impact": datetime(2026, 7, 26, 15, 0),
}


def _node_date(phase: str) -> datetime:
    return _NODE_DATES.get(phase, _BASE)


def seed_demo(db) -> Dict[str, Any]:
    """写入演示故事线（已存在同名 slug 则跳过，幂等）。"""
    existing = db.execute(select(Story).where(Story.slug == DEMO_SLUG)).scalar_one_or_none()
    if existing is not None:
        return {"created": False, "slug": DEMO_SLUG, "story_id": existing.id}

    job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title="某品牌发布会展台倒塌事故",
        url="https://news.example.com/demo/trigger",
        url_key=url_key("https://news.example.com/demo/trigger"),
        status=JobStatus.COMPLETED.value,
        phase="done",
        result={
            "providers": {"manual": {"status": "ok", "count": 12}},
            "discovered": 12,
            "relations": 15,
            "downgraded_relations": 2,
            "clusters": 6,
            "arc_kind": "story_arc",
        },
    )
    db.add(job)
    db.flush()

    story = Story(
        slug=DEMO_SLUG,
        title="某品牌发布会展台倒塌事故：从隐患通报到全市整治",
        summary=(
            "2026年6月，某品牌发布会现场展台桁架倒塌致多人受伤。此前该展馆已有被通报的"
            "搭建安全隐患；事故后主办方致歉并停办展会，调查认定搭建方违规作业与展馆管理"
            "失职，随后全市启动展会搭建安全专项整治。共 6 个节点、12 个来源。"
        ),
        status="published",
    )
    db.add(story)
    db.flush()

    for position, spec in enumerate(_DEMO_NODES):
        occurred = _node_date(spec["phase"])
        node = Event(
            story_id=story.id,
            job_id=job.id,
            occurred_at=occurred,
            title=spec["title"],
            summary=spec["summary"],
            phase=spec["phase"],
            source_url=f"https://news.example.com/demo/{position}",
            position=position,
            time_basis="event",
            confidence=spec["confidence"],
            rationale=spec["rationale"],
        )
        db.add(node)
        db.flush()

        s1 = Source(
            job_id=job.id,
            provider="manual",
            title=f"{spec['title']}（原始报道）",
            url=f"https://news.example.com/demo/{position}",
            url_key=url_key(f"https://news.example.com/demo/{position}"),
            published_at=occurred.replace(hour=11),
            summary=spec["summary"][:120],
            is_duplicate=False,
        )
        s2 = Source(
            job_id=job.id,
            provider="gdelt",
            title=f"{spec['title']}（转载）",
            url=f"https://mirror.example.com/demo/{position}",
            url_key=url_key(f"https://mirror.example.com/demo/{position}"),
            published_at=occurred.replace(hour=13),
            summary=None,
            is_duplicate=True,
        )
        db.add_all([s1, s2])
        db.flush()
        db.add_all(
            [
                StoryEventLink(event_id=node.id, source_id=s1.id, relation_type=spec["phase"]),
                StoryEventLink(event_id=node.id, source_id=s2.id, relation_type=spec["phase"]),
            ]
        )

    # 反例故事：只有发展节点 → 详情页必须显示“暂未找到可靠前因”
    nc_job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title="孤立事件演示",
        status=JobStatus.COMPLETED.value,
        phase="done",
    )
    db.add(nc_job)
    db.flush()
    nc_story = Story(
        slug=DEMO_NO_CONTEXT_SLUG,
        title="孤立事件（演示：证据不足提示）",
        summary="该故事只有发展类节点，没有可确认的背景或导火索来源。",
        status="draft",
    )
    db.add(nc_story)
    db.flush()
    nc_node = Event(
        story_id=nc_story.id,
        job_id=nc_job.id,
        occurred_at=datetime(2026, 7, 1, 9, 0),
        title="某地举行了一场没有任何前因信息的活动",
        summary="仅有一篇报道，无法确认其前因。",
        phase="development",
        source_url="https://news.example.com/demo/no-context",
        position=0,
        time_basis="published",
        confidence=0.4,
        rationale="标题相似度 0.40",
    )
    db.add(nc_node)
    db.flush()
    nc_source = Source(
        job_id=nc_job.id,
        provider="manual",
        title="某地举行了一场没有任何前因信息的活动",
        url="https://news.example.com/demo/no-context",
        url_key=url_key("https://news.example.com/demo/no-context"),
        published_at=datetime(2026, 7, 1, 10, 0),
        is_duplicate=False,
    )
    db.add(nc_source)
    db.flush()
    db.add(StoryEventLink(event_id=nc_node.id, source_id=nc_source.id, relation_type="development"))

    db.commit()
    return {"created": True, "slug": DEMO_SLUG, "story_id": story.id}
