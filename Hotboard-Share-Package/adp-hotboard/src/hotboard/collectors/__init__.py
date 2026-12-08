"""Public-page adapters for supported hot-board sources."""

from hotboard.collectors.baidu import BaiduCollector
from hotboard.collectors.dailyhot import DailyHotApiCollector, FallbackCollector
from hotboard.collectors.toutiao import ToutiaoCollector
from hotboard.collectors.weibo import WeiboCollector
from hotboard.config import Settings
from hotboard.sources import SOURCE_NAMES


def build_collectors(settings: Settings):
    direct = {
        "weibo": WeiboCollector(),
        "baidu": BaiduCollector(),
        "toutiao": ToutiaoCollector(),
    }
    if not settings.dailyhot_api_base_url:
        return list(direct.values())

    result = []
    for source in SOURCE_NAMES:
        preferred = DailyHotApiCollector(source, settings.dailyhot_api_base_url)
        if settings.dailyhot_api_fallback_direct and source in direct:
            preferred = FallbackCollector(
                preferred, direct[source], settings.min_source_items
            )
        result.append(preferred)
    return result


__all__ = [
    "BaiduCollector",
    "DailyHotApiCollector",
    "FallbackCollector",
    "ToutiaoCollector",
    "WeiboCollector",
    "build_collectors",
]
