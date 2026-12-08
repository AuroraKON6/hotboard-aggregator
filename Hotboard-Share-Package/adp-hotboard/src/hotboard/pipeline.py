"""Five-minute collection pipeline with per-source stale-data fallback."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from hotboard.collectors import build_collectors
from hotboard.collectors.base import Collector
from hotboard.config import Settings
from hotboard.http_client import HttpClient
from hotboard.models import CollectionResult, HotItem
from hotboard.ranking import apply_rank_changes, build_combined
from hotboard.sources import SOURCE_NAMES
from hotboard.storage import JsonStorage
from hotboard.utils import isoformat_seconds, now_china, safe_error


class CollectionPipeline:
    def __init__(
        self,
        settings: Settings,
        storage: JsonStorage,
        collectors: Optional[Sequence[Collector]] = None,
        client: Optional[HttpClient] = None,
    ):
        self.settings = settings
        self.storage = storage
        self.collectors = list(
            collectors or build_collectors(settings)
        )
        self.client = client or HttpClient(
            timeout_seconds=settings.request_timeout_seconds
        )

    def run(self, current_time: Optional[datetime] = None) -> Dict[str, Any]:
        now = current_time or now_china()
        timestamp = isoformat_seconds(now)
        previous = self.storage.read_json("latest/board.json") or {}
        if not isinstance(previous, dict):
            previous = {}

        outcomes: Dict[str, CollectionResult] = {}
        errors: Dict[str, BaseException] = {}
        workers = max(1, min(len(SOURCE_NAMES), len(self.collectors)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(
                    collector.collect,
                    self.client,
                    timestamp,
                    self.settings.hotboard_limit,
                ): collector.source
                for collector in self.collectors
            }
            for future in as_completed(futures):
                source = futures[future]
                try:
                    result = future.result()
                    if len(result.items) < self.settings.min_source_items:
                        raise ValueError(
                            "{} returned {} items; minimum is {}".format(
                                source,
                                len(result.items),
                                self.settings.min_source_items,
                            )
                        )
                    outcomes[source] = result
                except Exception as exc:  # each source must fail independently
                    errors[source] = exc

        source_items: Dict[str, List[HotItem]] = {}
        statuses: Dict[str, Dict[str, Any]] = {}
        raw_payloads: Dict[str, Any] = {}
        any_success = False

        for source in SOURCE_NAMES:
            old_values = previous.get(source)
            old_items = old_values if isinstance(old_values, list) else []
            old_status_values = previous.get("source_status")
            old_status_values = (
                old_status_values if isinstance(old_status_values, dict) else {}
            )
            old_status = old_status_values.get(source, {})
            old_status = old_status if isinstance(old_status, dict) else {}
            if source in outcomes:
                any_success = True
                result = outcomes[source]
                items = apply_rank_changes(result.items, old_items)
                source_items[source] = items
                raw_payloads[source] = result.raw_payload
                statuses[source] = {
                    "state": "ok",
                    "provider": result.provider,
                    "item_count": len(items),
                    "checked_at": timestamp,
                    "last_success_at": timestamp,
                    "error": "",
                }
            else:
                carried = [HotItem.from_dict(value) for value in old_items]
                source_items[source] = carried
                state = "stale" if carried else "unavailable"
                statuses[source] = {
                    "state": state,
                    "provider": old_status.get("provider", "cached"),
                    "item_count": len(carried),
                    "checked_at": timestamp,
                    "last_success_at": old_status.get("last_success_at"),
                    "error": safe_error(errors.get(source, RuntimeError("not collected"))),
                }

        if not any_success and not any(source_items.values()):
            details = "; ".join(
                "{}={}".format(source, safe_error(error))
                for source, error in sorted(errors.items())
            )
            raise RuntimeError("all collectors failed and no cached board exists: " + details)

        previous_combined = previous.get("combined")
        combined = build_combined(
            source_items,
            self.settings.hotboard_limit,
            previous_combined if isinstance(previous_combined, list) else [],
        )

        board: Dict[str, Any] = {
            "schema_version": 2,
            "generated_at": timestamp if any_success else previous.get("generated_at"),
            "checked_at": timestamp,
            "update_interval_minutes": 5,
            "stale": any(value["state"] != "ok" for value in statuses.values()),
            "source_status": statuses,
            "combined": combined,
        }
        for source in SOURCE_NAMES:
            board[source] = [item.to_dict() for item in source_items[source]]
        run_record = {
            "board": board,
            "raw_payloads": raw_payloads,
        }
        snapshot_key = "snapshots/{}/{}.json".format(
            now.strftime("%Y/%m/%d"), now.strftime("%H%M%S")
        )

        # Write immutable evidence first, then publish the latest pointers.
        self.storage.write_json(snapshot_key, run_record)
        self.storage.write_json("latest/board.json", board)
        self.storage.write_json(
            "latest/status.json",
            {
                "checked_at": timestamp,
                "generated_at": board.get("generated_at"),
                "stale": board["stale"],
                "source_status": statuses,
            },
        )
        return {"board": board, "snapshot_key": snapshot_key}
