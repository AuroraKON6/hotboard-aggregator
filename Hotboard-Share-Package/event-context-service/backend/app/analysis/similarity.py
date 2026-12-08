"""确定性相似度与启发式信号（不依赖 LLM）。"""
from __future__ import annotations

from datetime import timedelta
from difflib import SequenceMatcher
from typing import Iterable, List, Optional

_STOP_CHARS = set("的了吗呢啊吧是与和及在对于从到把被将向等也都很不没无一二三四五六七八九十")


def _char_tokens(text: str) -> List[str]:
    return [c for c in (text or "") if c.strip() and c not in _STOP_CHARS]


def title_similarity(a: str, b: str) -> float:
    """标题相似度：序列相似度与字符集合 Jaccard 的较大值（对中文友好）。"""
    if not a or not b:
        return 0.0
    seq = SequenceMatcher(None, a, b).ratio()
    set_a, set_b = set(_char_tokens(a)), set(_char_tokens(b))
    if not set_a or not set_b:
        return seq
    jaccard = len(set_a & set_b) / len(set_a | set_b)
    return max(seq, jaccard)


def entity_overlap(a: Iterable[str], b: Iterable[str]) -> float:
    """实体重叠度（Jaccard，忽略大小写）。"""
    set_a = {x.strip().lower() for x in a if x and x.strip()}
    set_b = {x.strip().lower() for x in b if x and x.strip()}
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def temporal_span(times: Iterable) -> Optional[timedelta]:
    """一组时间的跨度；不足两个有效时间返回 None。"""
    valid = [t for t in times if t is not None]
    if len(valid) < 2:
        return None
    return max(valid) - min(valid)
