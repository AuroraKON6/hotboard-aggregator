import json
from pathlib import Path

from hotboard.collectors import (
    BaiduCollector,
    DailyHotApiCollector,
    FallbackCollector,
    ToutiaoCollector,
    WeiboCollector,
    build_collectors,
)
from hotboard.config import Settings
from hotboard.models import CollectionResult, HotItem
from hotboard.sources import SOURCE_NAMES


FIXTURES = Path(__file__).parent / "fixtures"


class FakeClient:
    def __init__(self, text):
        self.text = text

    def fetch_text(self, url, headers=None):
        return self.text

    def fetch_json(self, url, headers=None):
        self.last_url = url
        return json.loads(self.text)


def test_weibo_parser_filters_ads_and_preserves_heat():
    text = (FIXTURES / "weibo.json").read_text(encoding="utf-8")
    result = WeiboCollector().collect(FakeClient(text), "2026-08-17T12:00:00+08:00", 50)

    assert [item.rank for item in result.items] == [1, 2]
    assert result.items[0].title == "宇树发布超人机器人"
    assert result.items[0].heat_value == 1160809
    assert result.items[1].tag == "新"
    assert result.items[0].url.startswith("https://s.weibo.com/weibo?q=")


def test_baidu_parser_excludes_unnumbered_pin_and_maps_tags():
    text = (FIXTURES / "baidu.html").read_text(encoding="utf-8")
    result = BaiduCollector().collect(FakeClient(text), "2026-08-17T12:00:00+08:00", 50)

    assert [item.rank for item in result.items] == [1, 2]
    assert result.items[0].title == "宇树超人机器人原地跳高约2米"
    assert result.items[0].tag == "新"
    assert result.items[1].tag == "热议"


def test_toutiao_parser_translates_common_labels():
    text = (FIXTURES / "toutiao.json").read_text(encoding="utf-8")
    result = ToutiaoCollector().collect(FakeClient(text), "2026-08-17T12:00:00+08:00", 50)

    assert len(result.items) == 2
    assert result.items[0].tag == "热"
    assert result.items[1].tag == "新"
    assert result.items[0].heat_value == 9161558


def test_dailyhot_baidu_adapter_removes_pinned_item_and_keeps_fifty_shape():
    payload = {
        "code": 200,
        "name": "baidu",
        "data": [
            {"id": 0, "title": "置顶内容", "hot": 999, "url": "https://example.com/pin"},
            {"id": 0, "title": "榜单第一", "hot": 800, "url": "https://example.com/1"},
            {"id": 1, "title": "榜单第二", "hot": 700, "url": "https://example.com/2"},
        ],
    }
    client = FakeClient(json.dumps(payload, ensure_ascii=False))

    result = DailyHotApiCollector("baidu", "http://127.0.0.1:6688").collect(
        client, "2026-08-17T12:00:00+08:00", 2
    )

    assert "limit=3" in client.last_url
    assert [item.title for item in result.items] == ["榜单第一", "榜单第二"]
    assert [item.rank for item in result.items] == [1, 2]
    assert result.items[0].heat_value == 800
    assert result.provider == "dailyhotapi"


def test_dailyhot_adapter_allows_missing_weibo_heat():
    payload = {
        "code": 200,
        "name": "weibo",
        "data": [
            {"id": "w1", "title": "微博热点", "url": "https://example.com/w1"}
        ],
    }
    result = DailyHotApiCollector("weibo", "http://127.0.0.1:6688").collect(
        FakeClient(json.dumps(payload, ensure_ascii=False)),
        "2026-08-17T12:00:00+08:00",
        50,
    )

    assert result.items[0].heat_value is None


def test_dailyhot_adapter_maps_internal_news_source_to_upstream_route():
    payload = {
        "code": 200,
        "name": "netease-news",
        "data": [
            {
                "id": "n1",
                "title": "网易新闻热点",
                "url": "https://www.163.com/news/article/n1.html",
            }
        ],
    }
    client = FakeClient(json.dumps(payload, ensure_ascii=False))

    result = DailyHotApiCollector("netease", "http://127.0.0.1:6688").collect(
        client, "2026-08-17T12:00:00+08:00", 50
    )

    assert "/netease-news?" in client.last_url
    assert result.source == "netease"
    assert result.items[0].source == "netease"
    assert result.items[0].heat_value is None


def test_dailyhot_adapter_falls_back_to_direct_collector():
    class BrokenCollector:
        source = "weibo"

        def collect(self, client, collected_at, limit):
            raise RuntimeError("not running")

    class WorkingCollector:
        source = "weibo"

        def collect(self, client, collected_at, limit):
            item = HotItem(
                source="weibo",
                source_item_id="w1",
                rank=1,
                title="回退热点",
                heat_value=1,
                tag="",
                url="https://example.com/w1",
                collected_at=collected_at,
            )
            return CollectionResult("weibo", [item], {}, collected_at)

    collector = FallbackCollector(BrokenCollector(), WorkingCollector(), 1)
    result = collector.collect(FakeClient("{}"), "2026-08-17T12:00:00+08:00", 50)

    assert result.items[0].title == "回退热点"
    assert result.provider == "direct-fallback"


def test_dailyhot_configuration_builds_all_eight_collectors():
    settings = Settings.from_env(
        {"DAILYHOT_API_BASE_URL": "http://127.0.0.1:6688"}
    )

    assert tuple(collector.source for collector in build_collectors(settings)) == SOURCE_NAMES
