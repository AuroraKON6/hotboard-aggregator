"""热榜入库：指纹幂等 + 文章去重测试（使用固定 fixture，不发真实请求）。"""
from __future__ import annotations

from sqlalchemy import func, select

from app.models import Article, HotboardSnapshot, HotboardSnapshotItem
from app.services.hotboard_client import HotboardClient
from app.services.ingest import HotboardIngestor, compute_fingerprint


def _items(payload: dict) -> list:
    return HotboardClient.extract_items(payload)


def test_extract_items_from_stable_path(fixture_payload):
    items = _items(fixture_payload)
    assert len(items) == 3
    assert items[0]["title"].startswith("示例热点A")


def test_extract_items_missing_path_returns_empty():
    assert HotboardClient.extract_items({}) == []
    assert HotboardClient.extract_items({"board": {"view": {}}}) == []
    assert HotboardClient.extract_items({"board": None}) == []


def test_fingerprint_order_insensitive():
    a = [{"title": "x", "rank": 1}, {"title": "y", "rank": 2}]
    b = list(reversed(a))
    assert compute_fingerprint(a) == compute_fingerprint(b)


def test_ingest_creates_snapshot_and_dedups_articles(db, fixture_payload):
    ingestor = HotboardIngestor(db)
    snapshot, stats = ingestor.ingest(_items(fixture_payload), raw=fixture_payload)

    assert snapshot is not None
    assert stats["items"] == 3
    # 第三个条目 url 为空 → 不建文章，但快照仍保留该条目数
    assert stats["created_articles"] == 2
    assert db.scalar(select(func.count()).select_from(Article)) == 2

    links = db.execute(select(HotboardSnapshotItem)).scalars().all()
    assert len(links) == 2  # 无 URL 条目不产生关联


def test_ingest_same_payload_is_skipped(db, fixture_payload):
    ingestor = HotboardIngestor(db)
    first, _ = ingestor.ingest(_items(fixture_payload), raw=fixture_payload)
    second, stats = ingestor.ingest(_items(fixture_payload), raw=fixture_payload)

    assert first is not None
    assert second is None  # 指纹相同，幂等跳过
    assert db.scalar(select(func.count()).select_from(HotboardSnapshot)) == 1
    assert db.scalar(select(func.count()).select_from(Article)) == 2


def test_ingest_changed_payload_updates_last_seen(db, fixture_payload, fixture_payload_changed):
    ingestor = HotboardIngestor(db)
    ingestor.ingest(_items(fixture_payload), raw=fixture_payload)

    before = db.execute(select(Article).where(Article.source == "weibo")).scalar_one()
    first_seen = before.first_seen_at

    snapshot2, stats = ingestor.ingest(_items(fixture_payload_changed), raw=fixture_payload_changed)
    assert snapshot2 is not None
    assert stats["created_articles"] == 1  # 仅新增 douyin 条目
    assert stats["updated_articles"] == 1  # weibo 条目已存在，仅更新

    after = db.execute(select(Article).where(Article.source == "weibo")).scalar_one()
    assert after.first_seen_at == first_seen
    assert after.last_seen_at >= first_seen

    # 原始链接保留（未被标准化覆盖），可直接打开原文
    assert "utm_source" in after.url or after.url.startswith("https://s.weibo.com")


def test_existing_data_survives_failed_ingest(db, fixture_payload):
    """入库阶段抛异常时，已有数据不丢失（事务回滚）。"""
    ingestor = HotboardIngestor(db)
    ingestor.ingest(_items(fixture_payload), raw=fixture_payload)
    assert db.scalar(select(func.count()).select_from(HotboardSnapshot)) == 1

    # rank 是非法类型（dict），数据库绑定阶段必然抛错，模拟“坏数据”入库失败
    bad_items = [{"title": "x", "url": "https://example.com/z", "rank": {"broken": True}}]
    try:
        ingestor.ingest(bad_items)
    except Exception:
        db.rollback()

    assert db.scalar(select(func.count()).select_from(HotboardSnapshot)) == 1
    assert db.scalar(select(func.count()).select_from(Article)) == 2
