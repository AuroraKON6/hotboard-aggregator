"""测试替身：模拟 OpenAI 兼容客户端与 provider，全程离线。"""
from __future__ import annotations

from types import SimpleNamespace
from typing import List

from app.analysis.llm_client import LLMClient
from app.config import Settings


class FakeChatCompletions:
    """按顺序返回预置的模型输出（字符串），并记录调用。"""

    def __init__(self, responses: List[str]) -> None:
        self._responses = list(responses)
        self.calls: list = []

    def create(self, model=None, messages=None, **kwargs):
        self.calls.append(messages)
        content = self._responses.pop(0) if self._responses else "{}"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class FakeOpenAI:
    def __init__(self, responses: List[str]) -> None:
        self.chat = SimpleNamespace(completions=FakeChatCompletions(responses))


def configured_settings(**overrides) -> Settings:
    """带 LLM 配置的测试 Settings（值不指向真实服务）。"""
    values = dict(
        llm_base_url="http://llm.test/v1",
        llm_api_key="test-key",
        llm_model="test-model",
        gdelt_base_url="http://gdelt.test/api/doc",
    )
    values.update(overrides)
    return Settings(**values)


def make_llm(responses: List[str]) -> LLMClient:
    return LLMClient(configured_settings(), client=FakeOpenAI(responses))
