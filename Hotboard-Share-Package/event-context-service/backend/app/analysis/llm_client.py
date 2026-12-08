"""OpenAI 兼容 LLM 客户端。

硬性约束：
- 模型只允许返回 JSON，且必须通过调用方指定的 Pydantic 模型校验；
- 校验失败自动重试，仍失败则抛错（由上层记录诊断，绝不把原始返回写库）；
- 未配置（缺 base_url / api_key / model）时抛 LLMConfigError，上层降级为无 LLM 模式。
"""
from __future__ import annotations

import json
import logging
import re
from typing import Optional, Type, TypeVar

import jsonschema
from openai import OpenAI
from pydantic import BaseModel, ValidationError

from ..config import Settings

logger = logging.getLogger("ect.llm")

TModel = TypeVar("TModel", bound=BaseModel)

_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


class LLMConfigError(RuntimeError):
    """LLM 未配置。"""


class LLMRequestError(RuntimeError):
    """LLM 调用或输出校验失败（含可诊断信息）。"""


def extract_json_object(text: str) -> dict:
    """从模型返回中提取第一个 JSON 对象；失败抛 LLMRequestError。"""
    text = (text or "").strip()
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass
    match = _JSON_OBJECT_RE.search(text)
    if match:
        try:
            value = json.loads(match.group(0))
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
    raise LLMRequestError("模型返回不是合法 JSON 对象")


class LLMClient:
    """OpenAI 兼容 chat.completions 封装（同步）。"""

    def __init__(self, settings: Settings, client: Optional[OpenAI] = None) -> None:
        self._settings = settings
        self._client = client

    @property
    def configured(self) -> bool:
        s = self._settings
        return bool(s.llm_base_url and s.llm_api_key and s.llm_model)

    @property
    def model_name(self) -> str:
        return self._settings.llm_model

    def _ensure_client(self) -> OpenAI:
        if not self.configured:
            raise LLMConfigError("LLM 未配置（需要 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL）")
        if self._client is None:
            self._client = OpenAI(
                base_url=self._settings.llm_base_url,
                api_key=self._settings.llm_api_key,
                timeout=self._settings.llm_timeout_seconds,
                max_retries=0,  # 重试由本类按“校验失败也重试”的语义统一控制
            )
        return self._client

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Type[TModel],
    ) -> TModel:
        """生成并校验结构化输出。返回校验后的 Pydantic 实例。"""
        client = self._ensure_client()
        attempts = self._settings.llm_max_retries + 1
        last_error: Optional[str] = None

        for attempt in range(1, attempts + 1):
            suffix = ""
            if last_error:
                suffix = (
                    f"\n\n上一次输出未通过 Schema 校验：{last_error}。"
                    "请只输出一个符合 Schema 的 JSON 对象，不要输出任何解释。"
                )
            try:
                completion = client.chat.completions.create(
                    model=self._settings.llm_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt + suffix},
                    ],
                    temperature=0,
                    response_format={"type": "json_object"},
                )
            except Exception as exc:  # noqa: BLE001 —— 统一转换为可诊断错误
                raise LLMRequestError(f"LLM 请求失败: {exc}") from exc

            content = completion.choices[0].message.content or ""
            try:
                data = extract_json_object(content)
                # 双重校验：先按 JSON Schema 校验结构，再按 Pydantic 模型校验语义
                jsonschema.validate(data, schema.model_json_schema())
                return schema.model_validate(data)
            except (LLMRequestError, ValidationError, jsonschema.ValidationError) as exc:
                last_error = str(exc)[:300]
                logger.warning(
                    "LLM 输出校验失败（第 %d/%d 次）: %s", attempt, attempts, last_error
                )

        raise LLMRequestError(f"LLM 输出连续 {attempts} 次未通过 Schema 校验: {last_error}")
