"""Authenticated read-only board API shared by SCF and the local server."""

from copy import deepcopy
from datetime import datetime, timedelta
import hmac
import json
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import parse_qs

from hotboard.config import ConfigurationError, Settings
from hotboard.sources import (
    PLATFORM_ALIASES,
    QUERY_KEYWORDS,
    SOURCE_LABELS,
    SOURCE_NAMES,
    VIEW_LABELS,
)
from hotboard.storage import JsonStorage, StorageError
from hotboard.utils import now_china, parse_iso_datetime


STATE_LABELS = {"ok": "正常", "stale": "延迟", "unavailable": "不可用"}
STATE_COLORS = {"ok": "success", "stale": "warning", "unavailable": "danger"}


def select_platform(query: str = "", platform: str = "") -> str:
    requested = (platform or "").strip().lower()
    if requested in VIEW_LABELS:
        return requested
    if requested in PLATFORM_ALIASES:
        return PLATFORM_ALIASES[requested]
    text = (query or "").lower()
    for keyword, value in QUERY_KEYWORDS:
        if keyword in text:
            return value
    return "combined"


def _format_heat(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        return "热度 {:,}".format(int(value))
    except (TypeError, ValueError):
        return "热度 {}".format(value)


def _rank_change_text(value: Any) -> str:
    if value is None:
        return "新上榜"
    try:
        change = int(value)
    except (TypeError, ValueError):
        return ""
    if change > 0:
        return "↑{}".format(change)
    if change < 0:
        return "↓{}".format(abs(change))
    return "持平"


def _decorate_item(item: Mapping[str, Any], view: str) -> Dict[str, Any]:
    result = dict(item)
    if view == "combined":
        ranks = item.get("platform_ranks") or {}
        platform_parts = [
            "{} #{}".format(SOURCE_LABELS.get(source, source), rank)
            for source, rank in sorted(
                ranks.items(), key=lambda value: int(value[1])
            )
        ]
        result["meta"] = " · ".join(platform_parts)
        result["heat_display"] = "综合 {:.1f}".format(
            float(item.get("composite_score") or 0.0)
        )
    else:
        result["meta"] = SOURCE_LABELS.get(view, view)
        result["heat_display"] = _format_heat(item.get("heat_value"))
    result["rank_change_display"] = _rank_change_text(item.get("rank_change"))
    result["tag"] = str(item.get("tag") or "")
    result["tag_color"] = "danger" if result["tag"] in {"热", "沸", "爆"} else "info"
    return result


def build_widget_board(
    board: Mapping[str, Any], query: str = "", platform: str = "", stale_after_minutes: int = 15
) -> Dict[str, Any]:
    result = deepcopy(dict(board))
    view = select_platform(query=query, platform=platform)
    values = result.get(view)
    items = values if isinstance(values, list) else []

    generated_at = parse_iso_datetime(result.get("generated_at"))
    age_stale = (
        generated_at is None
        or now_china() - generated_at > timedelta(minutes=stale_after_minutes)
    )
    result["stale"] = bool(result.get("stale")) or age_stale

    source_status = result.get("source_status")
    if not isinstance(source_status, dict):
        source_status = {}
    widget_status: Dict[str, Dict[str, str]] = {}
    for source in SOURCE_NAMES:
        raw = source_status.get(source) if isinstance(source_status.get(source), dict) else {}
        state = str(raw.get("state") or "unavailable")
        widget_status[source] = {
            "state": state,
            "label": STATE_LABELS.get(state, "异常"),
            "color": STATE_COLORS.get(state, "danger"),
        }

    result["widget_status"] = widget_status
    result["status_message"] = "数据更新延迟" if result["stale"] else "每 5 分钟更新"
    result["view"] = {
        "key": view,
        "title": VIEW_LABELS[view],
        "items": [_decorate_item(item, view) for item in items[:50]],
        "count": min(len(items), 50),
    }
    return result


class BoardApi:
    def __init__(self, settings: Settings, storage: JsonStorage):
        self.settings = settings
        self.storage = storage

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        query: Mapping[str, str],
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        response_headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "private, max-age=60",
            "X-Content-Type-Options": "nosniff",
        }
        try:
            token = self.settings.require_api_token()
        except ConfigurationError:
            return 503, response_headers, {"error": "service_not_configured"}

        supplied = _bearer_token(headers)
        if not supplied or not hmac.compare_digest(supplied, token):
            response_headers["WWW-Authenticate"] = "Bearer"
            return 401, response_headers, {"error": "unauthorized"}
        if method.upper() != "GET":
            response_headers["Allow"] = "GET"
            return 405, response_headers, {"error": "method_not_allowed"}
        normalized_path = "/" + (path or "/").strip("/")
        if normalized_path not in {"/", "/v1/board/latest"}:
            return 404, response_headers, {"error": "not_found"}

        try:
            board = self.storage.read_json("latest/board.json")
        except StorageError:
            return 503, response_headers, {"error": "storage_unavailable"}
        if not isinstance(board, dict):
            return 503, response_headers, {"error": "board_not_ready"}

        decorated = build_widget_board(
            board,
            query=str(query.get("query") or ""),
            platform=str(query.get("platform") or ""),
            stale_after_minutes=self.settings.stale_after_minutes,
        )
        return 200, response_headers, {"board": decorated}


def _bearer_token(headers: Mapping[str, str]) -> str:
    lowered = {str(key).lower(): str(value) for key, value in headers.items()}
    authorization = lowered.get("authorization", "")
    prefix = "bearer "
    if authorization.lower().startswith(prefix):
        return authorization[len(prefix) :].strip()
    return ""


def parse_scf_event(
    event: Mapping[str, Any]
) -> Tuple[str, str, Dict[str, str], Dict[str, str]]:
    request_context = event.get("requestContext")
    request_context = request_context if isinstance(request_context, dict) else {}
    http_context = request_context.get("http")
    http_context = http_context if isinstance(http_context, dict) else {}
    method = str(
        event.get("httpMethod")
        or http_context.get("method")
        or request_context.get("httpMethod")
        or "GET"
    )
    path = str(
        event.get("rawPath")
        or event.get("path")
        or http_context.get("path")
        or "/"
    )
    headers_raw = event.get("headers")
    headers = (
        {str(key): str(value) for key, value in headers_raw.items()}
        if isinstance(headers_raw, dict)
        else {}
    )
    query_raw = event.get("queryStringParameters")
    query = (
        {str(key): str(value) for key, value in query_raw.items() if value is not None}
        if isinstance(query_raw, dict)
        else {}
    )
    raw_query = event.get("rawQueryString")
    if isinstance(raw_query, str):
        for key, values in parse_qs(raw_query, keep_blank_values=True).items():
            if values and key not in query:
                query[key] = values[-1]
    return method, path, headers, query


def scf_response(status: int, headers: Dict[str, str], body: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "isBase64Encoded": False,
        "statusCode": status,
        "headers": headers,
        "body": json.dumps(body, ensure_ascii=False, separators=(",", ":")),
    }
