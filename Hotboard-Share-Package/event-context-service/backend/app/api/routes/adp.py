"""腾讯 ADP HTTP 工具接口。

本接口只做来源发现与最小化清洗，不让模型凭空生成网页链接。ADP 工作流把
``context.sources`` 交给结构化大模型节点做阶段归类，再由 Timeline Widget 展示。
"""
from __future__ import annotations

import hmac
import re
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from ...analysis.schemas import DiscoveredSource, SearchSeed
from ...config import Settings, get_settings
from ...database import utcnow
from ...schemas import AdpSearchContextOut, AdpSearchOut, AdpSearchSourceOut
from ...services.providers import build_registry
from ...services.url_normalize import normalize_url, url_key
from ..deps import get_db_session

router = APIRouter(prefix="/adp", tags=["adp"])

_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")


def _authorize(authorization: Optional[str], settings: Settings) -> None:
    expected = settings.adp_api_bearer_token.strip()
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="缺少 ADP Bearer Token")
    supplied = authorization[7:].strip()
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="ADP Bearer Token 无效")


def _infer_date_range(
    query: str, start_date: Optional[date], end_date: Optional[date]
) -> tuple[Optional[date], Optional[date], Optional[str]]:
    """显式日期优先；否则从“2019 年某事件”这类查询中推断整年。"""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date 不能晚于 end_date")
    if start_date or end_date:
        label = f"{start_date.isoformat() if start_date else '不限'} 至 {end_date.isoformat() if end_date else '不限'}"
        return start_date, end_date, label

    match = _YEAR_RE.search(query)
    if match:
        year = int(match.group(1))
        return date(year, 1, 1), date(year, 12, 31), f"{year} 年"
    return None, None, None


def _valid_snapshot(value: Optional[str]) -> Optional[str]:
    if value and url_key(value):
        return value
    return None


@router.get("/search", response_model=AdpSearchOut)
def search_for_adp(
    query: str = Query(min_length=1, max_length=500, description="事件标题、关键词或历史年份"),
    url: Optional[str] = Query(default=None, max_length=2048, description="当前热点原文，可选"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    limit: Optional[int] = Query(default=None, ge=1, le=20),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db_session),
) -> AdpSearchOut:
    """检索本地热榜历史、GDELT 与人工来源，返回 ADP 可直接消费的对象。"""
    settings = get_settings()
    _authorize(authorization, settings)

    clean_query = query.strip()
    if not clean_query:
        raise HTTPException(status_code=422, detail="query 不能为空")

    clean_url = url.strip() if url else None
    if clean_url is None and normalize_url(clean_query):
        clean_url = clean_query
    if clean_url and normalize_url(clean_url) is None:
        raise HTTPException(status_code=422, detail="url 不是合法的 http/https 链接")

    start_date, end_date, date_range = _infer_date_range(
        clean_query, start_date, end_date
    )
    max_results = min(limit or settings.adp_max_results, 20)
    provider_settings = settings.model_copy(
        update={"provider_max_results": max_results}
    )
    # 年份已转成显式时间范围，不再让数字和“年”干扰中文标题相似度。
    provider_query = _YEAR_RE.sub("", clean_query).replace("年", "").strip() or clean_query
    seed = SearchSeed(
        title=provider_query,
        url=clean_url,
        start_date=start_date,
        end_date=end_date,
    )
    registry = build_registry(provider_settings, db)
    discovered, report = registry.discover(seed, limit=max_results)

    # 热点入口携带原文时，把当前报道作为可核验的最后节点候选。
    if clean_url:
        discovered.append(
            DiscoveredSource(
                provider="seed",
                title=clean_query if clean_query != clean_url else "用户提供的报道",
                url=clean_url,
            )
        )
        report["seed"] = {"status": "ok", "count": 1}

    unique = []
    seen = set()
    for item in discovered:
        if not item.url:
            continue
        key = url_key(item.url)
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(item)

    # 时间线按旧到新排序；未知日期放在末尾。最多保留配置数量。
    unique.sort(
        key=lambda item: (
            item.published_at is None,
            item.published_at.isoformat() if item.published_at else "",
        )
    )
    unique = unique[:max_results]

    sources = [
        AdpSearchSourceOut(
            index=index,
            provider=item.provider,
            title=item.title[:500],
            url=item.url or "",
            published_at=item.published_at,
            date_label=(
                item.published_at.strftime("%Y-%m-%d")
                if item.published_at
                else "时间待核验"
            ),
            summary=(item.summary or "")[:500] or None,
            snapshot_url=_valid_snapshot(item.snapshot_url),
        )
        for index, item in enumerate(unique, start=1)
    ]
    status = "ok" if sources else "empty"
    status_message = (
        f"找到 {len(sources)} 条可跳转来源"
        if sources
        else "暂未找到可核验来源，请缩短关键词或补充年份"
    )
    return AdpSearchOut(
        context=AdpSearchContextOut(
            query=clean_query,
            searched_at=utcnow(),
            count=len(sources),
            status=status,
            status_message=status_message,
            date_range=date_range,
            providers=report,
            sources=sources,
        )
    )
