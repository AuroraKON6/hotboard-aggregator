"""Canonical source names and user-facing labels."""


SOURCE_NAMES = (
    "weibo",
    "baidu",
    "toutiao",
    "douyin",
    "bilibili",
    "thepaper",
    "netease",
    "tencent",
)

SOURCE_LABELS = {
    "weibo": "微博",
    "baidu": "百度",
    "toutiao": "头条",
    "douyin": "抖音",
    "bilibili": "B站",
    "thepaper": "澎湃",
    "netease": "网易",
    "tencent": "腾讯新闻",
}

VIEW_LABELS = {
    "combined": "综合榜",
    "weibo": "微博热搜",
    "baidu": "百度热搜",
    "toutiao": "头条热榜",
    "douyin": "抖音热榜",
    "bilibili": "B站热门榜",
    "thepaper": "澎湃热榜",
    "netease": "网易热榜",
    "tencent": "腾讯新闻热榜",
}

# Internal source keys intentionally remain stable even where DailyHotApi uses
# a hyphenated route name.
DAILYHOT_ENDPOINTS = {
    "weibo": "weibo",
    "baidu": "baidu",
    "toutiao": "toutiao",
    "douyin": "douyin",
    "bilibili": "bilibili",
    "thepaper": "thepaper",
    "netease": "netease-news",
    "tencent": "qq-news",
}

PLATFORM_ALIASES = {
    "all": "combined",
    "综合": "combined",
    "微博": "weibo",
    "百度": "baidu",
    "头条": "toutiao",
    "抖音": "douyin",
    "b站": "bilibili",
    "哔哩哔哩": "bilibili",
    "澎湃": "thepaper",
    "网易": "netease",
    "网易新闻": "netease",
    "netease-news": "netease",
    "腾讯": "tencent",
    "腾讯新闻": "tencent",
    "qq-news": "tencent",
}

QUERY_KEYWORDS = (
    ("腾讯新闻", "tencent"),
    ("网易新闻", "netease"),
    ("哔哩哔哩", "bilibili"),
    ("b站", "bilibili"),
    ("澎湃", "thepaper"),
    ("抖音", "douyin"),
    ("微博", "weibo"),
    ("百度", "baidu"),
    ("头条", "toutiao"),
    ("网易", "netease"),
    ("腾讯", "tencent"),
)

