"""文章结构化抽取服务。

流程：为每个来源构造最小输入（标题 + 短摘要，不含正文）→ LLM →
Pydantic 校验 → 校验通过的字段才允许写库。

无 LLM 时降级为启发式抽取（仅时间解析），管线仍可闭环。
"""
from __future__ import annotations

import json
import logging
from typing import List

from sqlalchemy.orm import Session

from ..models import ArticleExtraction, Source, SourceEvidence
from .llm_client import LLMClient, LLMConfigError, LLMRequestError
from .schemas import ArticleExtraction as ExtractionSchema

logger = logging.getLogger("ect.extraction")

_SYSTEM_PROMPT = (
    "你是新闻事实抽取器。只根据提供的内容输出 JSON，严格符合给定 Schema。"
    "严格区分 event_time（事件实际发生时间）与 published_at（报道发布时间）；"
    "无法确定时输出 null，禁止虚构。"
    "evidence_snippets 必须是可核验的原文短片段（每条不超过 500 字），不要复制全文。"
    "只输出 JSON 对象，不要任何解释。"
)

_USER_TEMPLATE = """请抽取以下文章的结构化信息。

标题：{title}
发布时间（已知，可为空）：{published_at}
摘要（可为空）：{summary}

输出 JSON Schema：
{schema}
"""


class ExtractionService:
    def __init__(self, db: Session, llm: LLMClient) -> None:
        self.db = db
        self.llm = llm

    def extract_source(self, job_id: int, source: Source) -> ArticleExtraction:
        """抽取单个来源并落库（仅校验通过的字段）。"""
        schema = self._llm_extract(source)
        extraction = ArticleExtraction(
            job_id=job_id,
            source_id=source.id,
            people=schema.people,
            organizations=schema.organizations,
            locations=schema.locations,
            core_action=schema.core_action,
            event_time=schema.event_time,
            event_time_text=schema.event_time_text,
            published_at=schema.published_at or source.published_at,
            summary=schema.summary or source.summary,
            model=self.llm.model_name if self.llm.configured else None,
        )
        self.db.add(extraction)

        for snippet in schema.evidence_snippets:
            self.db.add(
                SourceEvidence(
                    job_id=job_id,
                    source_id=source.id,
                    kind="general",
                    snippet=snippet,
                )
            )
        self.db.flush()
        return extraction

    def _llm_extract(self, source: Source) -> ExtractionSchema:
        if not self.llm.configured:
            return self._fallback(source)
        user_prompt = _USER_TEMPLATE.format(
            title=source.title,
            published_at=source.published_at.isoformat() if source.published_at else "",
            summary=source.summary or "",
            schema=json.dumps(
                ExtractionSchema.model_json_schema(), ensure_ascii=False, indent=2
            ),
        )
        try:
            return self.llm.generate_json(_SYSTEM_PROMPT, user_prompt, ExtractionSchema)
        except (LLMConfigError, LLMRequestError) as exc:
            logger.warning("来源 %s 抽取失败，使用降级结果：%s", source.id, exc)
            return self._fallback(source)

    @staticmethod
    def _fallback(source: Source) -> ExtractionSchema:
        """无 LLM / LLM 失败时的最小可用结果：不虚构实体与摘要。"""
        return ExtractionSchema(
            published_at=source.published_at,
            summary=source.summary,
        )


def extract_all(db: Session, llm: LLMClient, job_id: int, sources: List[Source]) -> None:
    service = ExtractionService(db, llm)
    for source in sources:
        service.extract_source(job_id, source)
    db.commit()
