"""LLM 客户端：输出必须通过 Schema 校验，原始返回不允许直接采用。"""
from __future__ import annotations

import json

import pytest

from app.analysis.llm_client import LLMClient, LLMConfigError, LLMRequestError
from app.analysis.schemas import ArticleExtraction
from app.config import Settings

from .fakes import FakeOpenAI, configured_settings, make_llm


def test_unconfigured_raises():
    client = LLMClient(Settings(llm_base_url="", llm_api_key="", llm_model=""))
    assert client.configured is False
    with pytest.raises(LLMConfigError):
        client.generate_json("s", "u", ArticleExtraction)


def test_valid_json_passes_validation():
    payload = {
        "people": ["张三"],
        "organizations": ["某市政府"],
        "locations": ["某市"],
        "core_action": "发布新规",
        "event_time": "2026-08-01T09:00:00",
        "published_at": "2026-08-01T10:00:00",
        "summary": "某市发布新规",
        "evidence_snippets": ["官方通报原文片段"],
    }
    llm = make_llm([json.dumps(payload, ensure_ascii=False)])
    result = llm.generate_json("system", "user", ArticleExtraction)

    assert result.people == ["张三"]
    assert result.event_time is not None and result.published_at is not None
    assert result.event_time < result.published_at  # 两个时间字段严格区分
    assert result.evidence_snippets == ["官方通报原文片段"]


def test_json_embedded_in_prose_is_extracted():
    llm = make_llm(['这是解释文字 {"people": ["李四"]} 结尾'])
    result = llm.generate_json("s", "u", ArticleExtraction)
    assert result.people == ["李四"]


def test_invalid_shape_retries_then_fails():
    # 连续输出缺字段类型错误的 JSON（confidence 超出 [0,1]）→ 重试耗尽后抛错
    bad = '{"pairs": [{"pair_index": 0, "confidence": 5}]}'
    llm = LLMClient(configured_settings(llm_max_retries=1), client=FakeOpenAI([bad, bad]))

    from app.analysis.schemas import PairRelations

    with pytest.raises(LLMRequestError, match="Schema"):
        llm.generate_json("s", "u", PairRelations)
    assert len(llm._client.chat.completions.calls) == 2  # noqa: SLF001 —— 校验重试一次


def test_garbage_output_never_reaches_caller():
    # 默认最多重试 2 次 → 共 3 次尝试，全部返回垃圾文本才会最终失败
    llm = make_llm(["完全不是 JSON 的回答"] * 3)
    with pytest.raises(LLMRequestError):
        llm.generate_json("s", "u", ArticleExtraction)
