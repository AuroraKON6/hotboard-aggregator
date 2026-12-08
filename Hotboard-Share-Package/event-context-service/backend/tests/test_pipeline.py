"""分析管线端到端测试：同一事件、多阶段故事线、错误合并、因果降级、转载去重。

全部使用 FakeLLM 与 ManualProvider，离线运行。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select

from app.analysis.orchestrator import run_analysis
from app.analysis.schemas import DiscoveredSource
from app.models import (
    AnalysisJob,
    ArticleCandidateRelation,
    Event,
    JobStatus,
    Source,
    Story,
    StoryEventLink,
)
from app.services.providers import build_registry

from .fakes import configured_settings


# ---------- 构造工具 ----------


def _job(db, title: str, url: str | None = None) -> AnalysisJob:
    job = AnalysisJob(
        job_id=str(uuid.uuid4()),
        title=title,
        url=url,
        status=JobStatus.RUNNING.value,
        phase="fetching",
    )
    db.add(job)
    db.commit()
    return job


def _extraction(**overrides) -> str:
    base = {
        "people": [],
        "organizations": [],
        "locations": [],
        "core_action": None,
        "event_time": None,
        "event_time_text": None,
        "published_at": None,
        "summary": None,
        "evidence_snippets": [],
    }
    base.update(overrides)
    return json.dumps(base, ensure_ascii=False)


def _relations(pairs) -> str:
    return json.dumps({"pairs": pairs}, ensure_ascii=False)


def _run(db, llm, sources, settings=None):
    settings = settings or configured_settings(providers="manual")
    job = _job(db, title=sources[0].title if sources else "测试任务")
    registry = build_registry(settings, db, manual_sources=sources)
    summary = run_analysis(db, job, llm=llm, registry=registry, settings=settings)
    return job, summary


def _sources_of(db, job) -> list[Source]:
    return list(
        db.execute(select(Source).where(Source.job_id == job.id).order_by(Source.id)).scalars()
    )


def _relations_of(db, job) -> list[ArticleCandidateRelation]:
    return list(
        db.execute(
            select(ArticleCandidateRelation).where(ArticleCandidateRelation.job_id == job.id)
        ).scalars()
    )


# ---------- 场景 1：同一事件合并 ----------


def test_same_event_sources_merge_into_single_node(db):
    t0 = datetime(2026, 8, 1, 10, 0)
    sources = [
        DiscoveredSource(
            provider="manual",
            title="某市发布限行新政，下月起实施",
            url="https://m1.example.com/a",
            published_at=t0,
        ),
        DiscoveredSource(
            provider="manual",
            title="某市发布限行新政，下月起实施（转发）",
            url="https://m2.example.com/copy",
            published_at=t0 + timedelta(hours=1),
        ),
    ]
    responses = [
        _extraction(
            people=["张市长"],
            organizations=["某市政府"],
            locations=["某市"],
            core_action="发布限行新政",
            event_time="2026-08-01T09:00:00",
            published_at="2026-08-01T10:00:00",
            summary="某市发布限行新政",
            evidence_snippets=["某市政府官方通报：限行新政下月起实施"],
        ),
        _extraction(
            summary="转发：某市发布限行新政",
            event_time="2026-08-01T09:00:00",
            published_at="2026-08-01T11:00:00",
            evidence_snippets=["某市发布限行新政"],
        ),
        _relations(
            [
                {
                    "pair_index": 0,
                    "relation_type": "development",
                    "confidence": 0.95,
                    "link_type": "same_event",
                    "evidence_indices": [0],
                    "temporal_order": "simultaneous",
                }
            ]
        ),
    ]

    from .fakes import make_llm

    job, summary = _run(db, make_llm(responses), sources)

    assert summary["clusters"] == 1
    assert summary["timeline_nodes"] == 1
    assert summary["arc_kind"] == "single_event"

    relations = _relations_of(db, job)
    assert len(relations) == 1
    assert relations[0].link_type == "same_event"
    assert relations[0].merged is True

    events = db.execute(select(Event)).scalars().all()
    assert len(events) == 1
    assert events[0].source_url == "https://m1.example.com/a"
    links = db.execute(select(StoryEventLink)).scalars().all()
    assert len(links) == 2  # 两个来源都支撑该节点


# ---------- 场景 2：多阶段故事线 ----------


def test_multi_phase_story_arc_builds_ordered_timeline(db):
    day1 = datetime(2026, 7, 1, 9, 0)
    day3 = datetime(2026, 7, 3, 10, 0)
    day5 = datetime(2026, 7, 5, 15, 0)
    sources = [
        DiscoveredSource(
            provider="manual",
            title="某化工企业被举报违规排放",
            url="https://n1.example.com/trigger",
            published_at=day1,
        ),
        DiscoveredSource(
            provider="manual",
            title="某化工企业回应：排放符合标准",
            url="https://n2.example.com/response",
            published_at=day3,
        ),
        DiscoveredSource(
            provider="manual",
            title="监管部门公布某化工企业处罚结果",
            url="https://n3.example.com/result",
            published_at=day5,
        ),
    ]
    responses = [
        _extraction(
            organizations=["某化工企业"],
            core_action="被举报违规排放",
            event_time="2026-07-01T08:00:00",
            published_at="2026-07-01T09:00:00",
            summary="企业被举报违规排放",
            evidence_snippets=["举报材料显示排放超标"],
        ),
        _extraction(
            organizations=["某化工企业"],
            core_action="回应称排放符合标准",
            event_time="2026-07-03T09:30:00",
            published_at="2026-07-03T10:00:00",
            summary="企业回应称排放符合标准",
            evidence_snippets=["企业声明：各项排放指标符合国家标准"],
        ),
        _extraction(
            organizations=["监管部门", "某化工企业"],
            core_action="公布处罚结果",
            event_time="2026-07-05T14:00:00",
            published_at="2026-07-05T15:00:00",
            summary="监管部门公布处罚结果",
            evidence_snippets=["处罚决定书：责令整改并罚款"],
        ),
        _relations(
            [
                {
                    "pair_index": 0,
                    "relation_type": "response",
                    "confidence": 0.8,
                    "link_type": "same_story_arc",
                    "evidence_indices": [1],
                    "temporal_order": "precedes",
                },
                {
                    "pair_index": 1,
                    "relation_type": "development",
                    "confidence": 0.7,
                    "link_type": "same_story_arc",
                    "evidence_indices": [1],
                    "temporal_order": "precedes",
                },
                {
                    "pair_index": 2,
                    "relation_type": "response",
                    "confidence": 0.75,
                    "link_type": "same_story_arc",
                    "evidence_indices": [1],
                    "temporal_order": "precedes",
                },
            ]
        ),
    ]

    from .fakes import make_llm

    job, summary = _run(db, make_llm(responses), sources)

    assert summary["clusters"] == 3  # 不同时间的事件不合并
    assert summary["arc_kind"] == "story_arc"
    assert summary["timeline_nodes"] == 3

    events = db.execute(select(Event).order_by(Event.position)).scalars().all()
    titles = [e.title for e in events]
    assert titles == [
        "某化工企业被举报违规排放",
        "某化工企业回应：排放符合标准",
        "监管部门公布某化工企业处罚结果",
    ]
    # event_time 与 published_at 严格区分：节点时间取事件发生时间
    assert events[0].occurred_at == datetime(2026, 7, 1, 8, 0)
    assert events[1].occurred_at == datetime(2026, 7, 3, 9, 30)
    # 每个节点都有可打开的原文链接
    assert all(e.source_url for e in events)
    phases = {e.phase for e in events}
    assert "response" in phases


# ---------- 场景 3：错误合并被阻止 ----------


def test_wrong_merge_blocked_by_similarity_gate(db):
    """LLM 误判 same_event，但标题差异过大 → 不允许合并，降级为 related_only。"""
    t0 = datetime(2026, 8, 1, 10, 0)
    sources = [
        DiscoveredSource(
            provider="manual",
            title="某明星宣布演唱会巡回计划",
            url="https://x1.example.com/a",
            published_at=t0,
        ),
        DiscoveredSource(
            provider="manual",
            title="国际机场新航站楼今日正式启用",
            url="https://x2.example.com/b",
            published_at=t0,
        ),
    ]
    responses = [
        _extraction(event_time="2026-08-01T09:00:00", summary="演唱会计划"),
        _extraction(event_time="2026-08-01T09:00:00", summary="航站楼启用"),
        _relations(
            [
                {
                    "pair_index": 0,
                    "relation_type": "development",
                    "confidence": 0.9,
                    "link_type": "same_event",
                }
            ]
        ),
    ]

    from .fakes import make_llm

    job, summary = _run(db, make_llm(responses), sources)

    assert summary["clusters"] == 2  # 没有错误合并
    relation = _relations_of(db, job)[0]
    assert relation.link_type == "related_only"
    assert relation.merged is False
    assert relation.downgrade_reason == "low_similarity"


def test_low_confidence_same_event_not_merged(db):
    """低置信度的 same_event 候选不能直接合并。"""
    t0 = datetime(2026, 8, 1, 10, 0)
    sources = [
        DiscoveredSource(
            provider="manual",
            title="某品牌手机新品发布会定档",
            url="https://y1.example.com/a",
            published_at=t0,
        ),
        DiscoveredSource(
            provider="manual",
            title="某品牌手机新品发布会疑似定档传闻",
            url="https://y2.example.com/b",
            published_at=t0,
        ),
    ]
    responses = [
        _extraction(event_time="2026-08-01T09:00:00"),
        _extraction(event_time="2026-08-01T09:30:00"),
        _relations(
            [
                {
                    "pair_index": 0,
                    "relation_type": "development",
                    "confidence": 0.3,
                    "link_type": "same_event",
                }
            ]
        ),
    ]

    from .fakes import make_llm

    job, summary = _run(db, make_llm(responses), sources)

    assert summary["clusters"] == 2
    relation = _relations_of(db, job)[0]
    assert relation.link_type == "related_only"
    assert relation.downgrade_reason == "low_confidence"


# ---------- 场景 4：因果降级 ----------


def test_trigger_without_evidence_downgraded_to_related(db):
    """trigger 无来源证据 → 自动降级为 related，并记录降级原因。"""
    day1 = datetime(2026, 7, 1, 9, 0)
    day2 = datetime(2026, 7, 2, 9, 0)
    sources = [
        DiscoveredSource(
            provider="manual",
            title="某地发生小规模抗议活动",
            url="https://z1.example.com/a",
            published_at=day1,
        ),
        DiscoveredSource(
            provider="manual",
            title="某地出台新管理办法",
            url="https://z2.example.com/b",
            published_at=day2,
        ),
    ]
    responses = [
        # 抽取结果刻意不带证据片段 → 因果判定不成立
        _extraction(event_time="2026-07-01T08:00:00", published_at="2026-07-01T09:00:00"),
        _extraction(event_time="2026-07-02T08:00:00", published_at="2026-07-02T09:00:00"),
        _relations(
            [
                {
                    "pair_index": 0,
                    "relation_type": "trigger",
                    "confidence": 0.9,
                    "link_type": "same_story_arc",
                    "temporal_order": "precedes",
                }
            ]
        ),
    ]

    from .fakes import make_llm

    job, summary = _run(db, make_llm(responses), sources)

    relation = _relations_of(db, job)[0]
    assert relation.original_relation_type == "trigger"
    assert relation.relation_type == "related"
    assert relation.downgrade_reason == "no_evidence"
    # 时间先后仍然被记录为 precedes，但 precedes ≠ 因果
    assert relation.temporal_order == "precedes"
    assert summary["downgraded_relations"] >= 1


def test_trigger_with_evidence_is_kept(db):
    """有证据片段的 trigger 允许保留。"""
    day1 = datetime(2026, 7, 1, 9, 0)
    day2 = datetime(2026, 7, 2, 9, 0)
    sources = [
        DiscoveredSource(
            provider="manual",
            title="某地发生小规模抗议活动",
            url="https://w1.example.com/a",
            published_at=day1,
        ),
        DiscoveredSource(
            provider="manual",
            title="某地出台新管理办法",
            url="https://w2.example.com/b",
            published_at=day2,
        ),
    ]
    responses = [
        _extraction(
            event_time="2026-07-01T08:00:00",
            evidence_snippets=["管理办法起草说明提到：鉴于近期抗议活动暴露的问题"],
        ),
        _extraction(event_time="2026-07-02T08:00:00"),
        _relations(
            [
                {
                    "pair_index": 0,
                    "relation_type": "trigger",
                    "confidence": 0.9,
                    "link_type": "same_story_arc",
                    "evidence_indices": [0],
                    "temporal_order": "precedes",
                }
            ]
        ),
    ]

    from .fakes import make_llm

    job, summary = _run(db, make_llm(responses), sources)

    relation = _relations_of(db, job)[0]
    assert relation.relation_type == "trigger"
    assert relation.downgrade_reason is None


# ---------- 场景 5：转载不能冒充多源 ----------


def test_duplicate_sources_cannot_merge_as_independent(db):
    """两个来源 url_key 相同（同一链接的转载）→ 不构成独立双源，禁止合并。"""
    t0 = datetime(2026, 8, 1, 10, 0)
    same_url = "https://dup.example.com/post"
    sources = [
        DiscoveredSource(
            provider="manual", title="热点事件最新通报", url=same_url, published_at=t0
        ),
        DiscoveredSource(
            provider="manual",
            title="热点事件最新通报（转载至他站）",
            url=f"{same_url}?utm_source=share",  # 标准化后与上一条相同
            published_at=t0 + timedelta(hours=2),
        ),
    ]
    responses = [
        _extraction(event_time="2026-08-01T09:00:00", evidence_snippets=["通报原文片段"]),
        _extraction(event_time="2026-08-01T09:00:00"),
        _relations(
            [
                {
                    "pair_index": 0,
                    "relation_type": "development",
                    "confidence": 0.95,
                    "link_type": "same_event",
                    "evidence_indices": [0],
                }
            ]
        ),
    ]

    from .fakes import make_llm

    job, summary = _run(db, make_llm(responses), sources)

    stored = _sources_of(db, job)
    assert stored[0].is_duplicate is False
    assert stored[1].is_duplicate is True  # 转载被识别

    relation = _relations_of(db, job)[0]
    assert relation.merged is False
    assert relation.link_type == "related_only"
    assert relation.downgrade_reason == "duplicate_source"

    # 时间线节点只由非转载来源贡献链接
    events = db.execute(select(Event)).scalars().all()
    assert len(events) == 1
    assert events[0].source_url == same_url
