from datetime import datetime, timedelta
import json

from hotboard.api import BoardApi, build_widget_board, parse_scf_event, scf_response, select_platform
from hotboard.config import Settings
from hotboard.sources import SOURCE_NAMES
from hotboard.storage import LocalStorage
from hotboard.utils import CHINA_TZ


TOKEN = "this-is-a-test-token-value"


def settings(tmp_path):
    return Settings.from_env(
        {
            "STORAGE_BACKEND": "local",
            "LOCAL_DATA_DIR": str(tmp_path),
            "API_BEARER_TOKEN": TOKEN,
            "STALE_AFTER_MINUTES": "15",
        }
    )


def sample_board(timestamp=None):
    stamp = timestamp or datetime.now(CHINA_TZ).isoformat(timespec="seconds")
    item = {
        "source": "weibo",
        "source_item_id": "w1",
        "rank": 1,
        "title": "测试热点",
        "heat_value": 123456,
        "tag": "新",
        "url": "https://example.com/hot",
        "collected_at": stamp,
        "rank_change": 2,
    }
    combined = dict(item)
    combined.update(
        {
            "source": "combined",
            "source_item_id": "topic1",
            "composite_score": 100.0,
            "platforms": ["weibo"],
            "platform_ranks": {"weibo": 1},
        }
    )
    return {
        "generated_at": stamp,
        "checked_at": stamp,
        "stale": False,
        "source_status": {
            source: {"state": "ok", "last_success_at": stamp}
            for source in SOURCE_NAMES
        },
        "combined": [combined],
        "weibo": [item],
        "baidu": [],
        "toutiao": [],
        "douyin": [],
        "bilibili": [],
        "thepaper": [],
        "netease": [],
        "tencent": [],
    }


def test_platform_selection_is_deterministic():
    assert select_platform("查看微博热搜") == "weibo"
    assert select_platform("任何其他输入") == "combined"
    assert select_platform("", "toutiao") == "toutiao"
    assert select_platform("查看抖音热榜") == "douyin"
    assert select_platform("看看B站热门") == "bilibili"
    assert select_platform("查看腾讯新闻") == "tencent"
    assert select_platform("", "netease-news") == "netease"


def test_api_requires_bearer_token(tmp_path):
    config = settings(tmp_path)
    storage = LocalStorage(tmp_path)
    storage.write_json("latest/board.json", sample_board())
    api = BoardApi(config, storage)

    status, _, body = api.handle("GET", "/v1/board/latest", {}, {})

    assert status == 401
    assert body == {"error": "unauthorized"}


def test_api_returns_widget_ready_selected_board(tmp_path):
    config = settings(tmp_path)
    storage = LocalStorage(tmp_path)
    storage.write_json("latest/board.json", sample_board())
    api = BoardApi(config, storage)

    status, _, body = api.handle(
        "GET",
        "/v1/board/latest",
        {"Authorization": "Bearer " + TOKEN},
        {"query": "查看微博热搜"},
    )

    assert status == 200
    assert body["board"]["view"]["key"] == "weibo"
    assert body["board"]["view"]["items"][0]["heat_display"] == "热度 123,456"
    assert body["board"]["view"]["items"][0]["rank_change_display"] == "↑2"


def test_api_marks_board_delayed_after_fifteen_minutes(tmp_path):
    config = settings(tmp_path)
    storage = LocalStorage(tmp_path)
    old_timestamp = (datetime.now(CHINA_TZ) - timedelta(minutes=16)).isoformat(
        timespec="seconds"
    )
    storage.write_json("latest/board.json", sample_board(old_timestamp))
    api = BoardApi(config, storage)

    status, _, body = api.handle(
        "GET",
        "/v1/board/latest",
        {"Authorization": "Bearer " + TOKEN},
        {},
    )

    assert status == 200
    assert body["board"]["stale"] is True
    assert body["board"]["status_message"] == "数据更新延迟"


def test_scf_event_and_response_adapters():
    event = {
        "requestContext": {"http": {"method": "GET"}},
        "rawPath": "/v1/board/latest",
        "headers": {"authorization": "Bearer token"},
        "rawQueryString": "query=%E6%9F%A5%E7%9C%8B%E7%99%BE%E5%BA%A6",
    }

    method, path, headers, query = parse_scf_event(event)
    response = scf_response(200, {"X-Test": "1"}, {"中文": True})

    assert (method, path) == ("GET", "/v1/board/latest")
    assert query["query"] == "查看百度"
    assert json.loads(response["body"]) == {"中文": True}
