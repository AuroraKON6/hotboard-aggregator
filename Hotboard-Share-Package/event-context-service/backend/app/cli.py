"""命令行入口。

热榜抓取（在 backend/ 目录下）：
    python -m app.cli fetch-hotboard [--platform combined] [--json]

后续阶段可接入系统计划任务 / APScheduler 实现定时抓取，
命令本身保持幂等，重复调用安全。
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from typing import Any, Dict

from .config import get_settings
from .database import SessionLocal
from .services.hotboard_client import HotboardClient, HotboardError
from .services.ingest import HotboardIngestor

logger = logging.getLogger("ect.cli")


def fetch_hotboard(platform: str = "combined") -> Dict[str, Any]:
    """抓取一次热榜并入库，返回摘要（供命令行与测试复用）。"""
    settings = get_settings()
    client = HotboardClient(settings)
    payload = client.fetch_latest(platform=platform)
    items = client.extract_items(payload)

    db = SessionLocal()
    try:
        ingestor = HotboardIngestor(db)
        snapshot, stats = ingestor.ingest(items, platform=platform, raw=payload)
        return {
            "skipped": snapshot is None,
            "snapshot_id": snapshot.id if snapshot else None,
            "platform": platform,
            **stats,
        }
    finally:
        db.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ect", description="事件脉络命令行工具")
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch-hotboard", help="抓取热榜并入库（幂等）")
    fetch.add_argument("--platform", default="combined", help="榜单平台，默认 combined")
    fetch.add_argument("--json", action="store_true", help="以 JSON 输出结果")

    seed = sub.add_parser("seed-demo", help="写入中文演示故事线（幂等，离线）")
    seed.add_argument("--json", action="store_true", help="以 JSON 输出结果")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.command == "fetch-hotboard":
        try:
            summary = fetch_hotboard(platform=args.platform)
        except HotboardError as exc:
            # 外部失败：输出可诊断错误，退出码非 0；已有数据不受影响
            logger.error("热榜抓取失败：%s", exc)
            if args.json:
                print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
            return 1
        if args.json:
            print(json.dumps({"ok": True, **summary}, ensure_ascii=False))
        elif summary["skipped"]:
            print("热榜内容无变化，跳过快照写入。")
        else:
            print(
                f"快照 #{summary['snapshot_id']} 已写入：{summary['items']} 条目，"
                f"新增文章 {summary['created_articles']}，更新 {summary['updated_articles']}。"
            )
        return 0

    if args.command == "seed-demo":
        from .services.demo_seed import seed_demo

        db = SessionLocal()
        try:
            summary = seed_demo(db)
        finally:
            db.close()
        if args.json:
            print(json.dumps({"ok": True, **summary}, ensure_ascii=False))
        else:
            state = "已写入" if summary["created"] else "已存在，跳过"
            print(f"演示故事线 {state}：{summary['slug']}（story_id={summary['story_id']}）")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
