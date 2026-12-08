from hotboard.models import HotItem
from hotboard.ranking import apply_rank_changes, build_combined


STAMP = "2026-08-17T12:00:00+08:00"


def item(source, identifier, rank, title):
    return HotItem(
        source=source,
        source_item_id=identifier,
        rank=rank,
        title=title,
        heat_value=1000,
        tag="",
        url="https://example.com/{}".format(identifier),
        collected_at=STAMP,
    )


def test_rank_change_is_positive_when_item_moves_up():
    current = [item("weibo", "same", 2, "热点")]
    previous = [{"source_item_id": "same", "rank": 7, "title": "热点"}]

    apply_rank_changes(current, previous)

    assert current[0].rank_change == 5


def test_combined_board_merges_similar_cross_platform_robot_headlines():
    source_items = {
        "weibo": [item("weibo", "w1", 1, "宇树发布超人机器人")],
        "baidu": [item("baidu", "b1", 1, "宇树超人机器人原地跳高约2米")],
        "toutiao": [item("toutiao", "t1", 1, "另一条完全不同的新闻")],
    }

    combined = build_combined(source_items, 50)

    merged = next(value for value in combined if len(value["platforms"]) == 2)
    assert set(merged["platforms"]) == {"weibo", "baidu"}
    assert merged["rank"] == 1
    assert merged["composite_score"] == 100.0


def test_combined_board_never_merges_two_items_from_one_source():
    source_items = {
        "weibo": [
            item("weibo", "w1", 1, "某地暴雨红色预警"),
            item("weibo", "w2", 2, "某地暴雨最新消息"),
        ],
        "baidu": [item("baidu", "b1", 1, "某地发布暴雨红色预警")],
        "toutiao": [],
    }

    combined = build_combined(source_items, 50)

    assert len(combined) == 2
    assert max(len(value["platforms"]) for value in combined) == 2


def test_combined_board_supports_all_extended_sources():
    source_items = {
        "douyin": [item("douyin", "d1", 1, "同一新闻事件最新消息")],
        "bilibili": [item("bilibili", "v1", 2, "同一新闻事件最新消息")],
        "thepaper": [item("thepaper", "p1", 3, "同一新闻事件最新消息")],
        "netease": [item("netease", "n1", 4, "同一新闻事件最新消息")],
        "tencent": [item("tencent", "q1", 5, "同一新闻事件最新消息")],
    }

    combined = build_combined(source_items, 50)

    assert combined[0]["platforms"] == [
        "douyin",
        "bilibili",
        "thepaper",
        "netease",
        "tencent",
    ]
    assert combined[0]["composite_score"] == 100.0
