"""Deterministic text, time and identifier helpers."""

from datetime import datetime, timedelta, timezone
import hashlib
import re
import unicodedata
from typing import Any, Optional


CHINA_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")
_NON_WORD_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+", re.IGNORECASE)


def now_china() -> datetime:
    return datetime.now(CHINA_TZ)


def isoformat_seconds(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=CHINA_TZ)
    return value.astimezone(CHINA_TZ).isoformat(timespec="seconds")


def parse_iso_datetime(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=CHINA_TZ)
    return parsed.astimezone(CHINA_TZ)


def normalize_title(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").lower()
    return _NON_WORD_RE.sub("", normalized)


def stable_id(namespace: str, value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:20]
    return "{}_{}".format(namespace, digest)


def coerce_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = re.sub(r"[^0-9-]", "", str(value))
    if not text or text == "-":
        return None
    try:
        return int(text)
    except ValueError:
        return None


def safe_error(exc: BaseException, max_length: int = 240) -> str:
    text = "{}: {}".format(type(exc).__name__, str(exc)).replace("\r", " ").replace(
        "\n", " "
    )
    return text[:max_length]

