"""Tencent SCF entrypoint implementations."""

import json
import logging
from typing import Any, Dict, Mapping

from hotboard.api import BoardApi, parse_scf_event, scf_response
from hotboard.config import ConfigurationError, Settings
from hotboard.pipeline import CollectionPipeline
from hotboard.sources import SOURCE_NAMES
from hotboard.storage import StorageError, build_storage
from hotboard.utils import safe_error


LOGGER = logging.getLogger("hotboard")


def collector_handler(event: Mapping[str, Any], context: Any) -> Dict[str, Any]:
    del event, context
    try:
        settings = Settings.from_env()
        storage = build_storage(settings)
        result = CollectionPipeline(settings, storage).run()
        board = result["board"]
        summary = {
            "ok": True,
            "generated_at": board.get("generated_at"),
            "stale": board.get("stale"),
            "counts": {
                source: len(board.get(source) or [])
                for source in ("combined",) + SOURCE_NAMES
            },
            "snapshot_key": result["snapshot_key"],
        }
        LOGGER.info(json.dumps(summary, ensure_ascii=False))
        return summary
    except (ConfigurationError, StorageError, RuntimeError) as exc:
        LOGGER.exception("hot-board collection failed")
        return {"ok": False, "error": safe_error(exc)}


def api_handler(event: Mapping[str, Any], context: Any) -> Dict[str, Any]:
    del context
    try:
        settings = Settings.from_env()
        storage = build_storage(settings)
        method, path, headers, query = parse_scf_event(event)
        status, response_headers, body = BoardApi(settings, storage).handle(
            method, path, headers, query
        )
        return scf_response(status, response_headers, body)
    except (ConfigurationError, StorageError) as exc:
        LOGGER.exception("hot-board API initialization failed")
        return scf_response(
            503,
            {
                "Content-Type": "application/json; charset=utf-8",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
            {"error": "service_unavailable"},
        )
