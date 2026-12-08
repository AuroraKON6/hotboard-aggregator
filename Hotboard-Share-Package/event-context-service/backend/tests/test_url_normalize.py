"""URL 标准化与幂等去重键测试。"""
from __future__ import annotations

from app.services.url_normalize import normalize_url, url_key


def test_strips_utm_and_tracking_params():
    assert (
        normalize_url("https://example.com/a?utm_source=x&id=1&utm_medium=y")
        == "https://example.com/a?id=1"
    )


def test_strips_share_and_spm_params():
    assert (
        normalize_url("https://example.com/a?spm=abc&share_token=xyz&from=timeline")
        == "https://example.com/a"
    )


def test_drops_query_when_only_tracking_params():
    assert normalize_url("https://example.com/a?utm_source=x") == "https://example.com/a"


def test_lowercases_scheme_and_host():
    assert normalize_url("HTTPS://Example.COM/Path") == "https://example.com/Path"


def test_removes_default_port():
    assert normalize_url("https://example.com:443/a") == "https://example.com/a"
    assert normalize_url("http://example.com:80/a") == "http://example.com/a"
    assert normalize_url("https://example.com:8443/a") == "https://example.com:8443/a"


def test_removes_trailing_slash_and_fragment():
    assert normalize_url("https://example.com/a/#section") == "https://example.com/a"
    assert normalize_url("https://example.com/") == "https://example.com/"


def test_invalid_inputs_return_none():
    assert normalize_url(None) is None
    assert normalize_url("") is None
    assert normalize_url("   ") is None
    assert normalize_url("ftp://example.com/a") is None
    assert normalize_url("not a url") is None
    assert url_key(None) is None
    assert url_key("javascript:alert(1)") is None


def test_same_logical_url_same_key():
    a = "https://s.weibo.com/weibo?q=example&utm_source=hotboard&spm=abc"
    b = "HTTPS://S.WEIBO.COM/weibo?q=example&utm_medium=share"
    assert url_key(a) == url_key(b)


def test_different_url_different_key():
    assert url_key("https://example.com/a") != url_key("https://example.com/b")
