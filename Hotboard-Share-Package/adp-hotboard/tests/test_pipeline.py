from datetime import datetime

from hotboard.config import Settings
from hotboard.models import CollectionResult, HotItem
from hotboard.pipeline import CollectionPipeline
from hotboard.sources import SOURCE_NAMES
from hotboard.storage import LocalStorage
from hotboard.utils import CHINA_TZ


class StubCollector:
    def __init__(self, source, titles=None, error=None):
        self.source = source
        self.titles = titles or []
        self.error = error

    def collect(self, client, collected_at, limit):
        if self.error:
            raise self.error
        items = [
            HotItem(
                source=self.source,
                source_item_id="{}_{}".format(self.source, index),
                rank=index,
                title=title,
                heat_value=1000 - index,
                tag="",
                url="https://example.com/{}/{}".format(self.source, index),
                collected_at=collected_at,
            )
            for index, title in enumerate(self.titles, start=1)
        ]
        return CollectionResult(self.source, items, {"fixture": self.source}, collected_at)


def config(tmp_path):
    return Settings.from_env(
        {
            "STORAGE_BACKEND": "local",
            "LOCAL_DATA_DIR": str(tmp_path),
            "HOTBOARD_LIMIT": "5",
            "MIN_SOURCE_ITEMS": "1",
        }
    )


def collectors(failing_source=None):
    values = []
    for source in SOURCE_NAMES:
        error = RuntimeError("blocked") if source == failing_source else None
        values.append(StubCollector(source, [source + " 热点"], error=error))
    return values


def test_pipeline_writes_latest_status_and_snapshot(tmp_path):
    storage = LocalStorage(tmp_path)
    pipeline = CollectionPipeline(config(tmp_path), storage, collectors=collectors())
    now = datetime(2026, 8, 17, 12, 0, tzinfo=CHINA_TZ)

    result = pipeline.run(now)

    assert result["board"]["stale"] is False
    assert storage.read_json("latest/board.json")["weibo"][0]["rank"] == 1
    assert storage.read_json("latest/status.json")["source_status"]["baidu"]["state"] == "ok"
    assert storage.read_json(result["snapshot_key"])["raw_payloads"]["tencent"] == {"fixture": "tencent"}
    assert set(result["board"]["source_status"]) == set(SOURCE_NAMES)


def test_pipeline_carries_previous_source_when_one_collector_fails(tmp_path):
    storage = LocalStorage(tmp_path)
    first = CollectionPipeline(config(tmp_path), storage, collectors=collectors())
    first.run(datetime(2026, 8, 17, 12, 0, tzinfo=CHINA_TZ))

    second = CollectionPipeline(
        config(tmp_path), storage, collectors=collectors(failing_source="weibo")
    )
    result = second.run(datetime(2026, 8, 17, 12, 5, tzinfo=CHINA_TZ))

    assert result["board"]["source_status"]["weibo"]["state"] == "stale"
    assert result["board"]["weibo"][0]["title"] == "weibo 热点"
    assert result["board"]["stale"] is True
