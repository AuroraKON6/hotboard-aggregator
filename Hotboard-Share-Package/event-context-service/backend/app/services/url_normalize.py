"""URL 标准化与幂等去重键生成。规则详见 docs/DATA_MODEL.md 第 3 节。"""
from __future__ import annotations

import hashlib
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# 常见追踪/分享参数，标准化时剔除
_TRACKING_PREFIXES = ("utm_", "share_", "sharer_")
_TRACKING_KEYS = {
    "spm",
    "from",
    "ref",
    "source",
    "refer",
    "referrer",
    "track",
    "tracking",
    "fbclid",
    "gclid",
    "wxfid",
    "wxfrom",
    "isappinstalled",
    "scene",
    "clicktime",
    "enterid",
    "ascend",
    "fr",
    "sf",
    "ttid",
}

_DEFAULT_PORTS = {"http": "80", "https": "443"}


def normalize_url(url: Optional[str]) -> Optional[str]:
    """标准化 URL。

    空值、非法值或非 http(s) 链接返回 None。
    """
    if not url or not isinstance(url, str):
        return None
    url = url.strip()
    if not url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None

    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return None

    netloc = parts.netloc.lower().strip()
    if not netloc:
        return None
    # 去掉默认端口
    if ":" in netloc:
        host, _, port = netloc.rpartition(":")
        if port == _DEFAULT_PORTS.get(scheme):
            netloc = host

    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    # 过滤追踪参数；全部过滤掉则丢弃整个查询串
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not (k.lower().startswith(_TRACKING_PREFIXES) or k.lower() in _TRACKING_KEYS)
    ]
    query = urlencode(kept)

    # fragment 一律丢弃
    return urlunsplit((scheme, netloc, path, query, ""))


def url_key(url: Optional[str]) -> Optional[str]:
    """幂等去重键：标准化 URL 的 SHA-256（十六进制）。"""
    normalized = normalize_url(url)
    if normalized is None:
        return None
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
