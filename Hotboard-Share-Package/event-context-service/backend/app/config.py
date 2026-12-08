"""应用配置。

所有环境变量统一使用 ``ECT_`` 前缀，与宿主环境中其他服务隔离。
``.env`` 查找顺序：当前工作目录 → backend/ 目录 → 项目根目录。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_PROJECT_ROOT = _BACKEND_DIR.parent


def _find_env_file() -> Optional[Path]:
    for candidate in (
        Path.cwd() / ".env",
        _BACKEND_DIR / ".env",
        _PROJECT_ROOT / ".env",
    ):
        if candidate.is_file():
            return candidate
    return None


class Settings(BaseSettings):
    """运行时配置，全部来自环境变量（可经 .env 提供）。"""

    model_config = SettingsConfigDict(
        env_prefix="ECT_",
        env_file=_find_env_file(),
        extra="ignore",
    )

    # 数据库：默认 SQLite；切换 PostgreSQL 仅需修改本值并执行 alembic upgrade head
    database_url: str = f"sqlite:///{(_BACKEND_DIR / 'data.db').as_posix()}"

    # 热榜服务（仅服务端使用，绝不进入前端）
    hotboard_base_url: str = "http://localhost:8000"
    hotboard_bearer_token: str = ""
    hotboard_timeout_seconds: float = 15.0

    # ADP HTTP 工具鉴权。生产环境必须配置为至少 32 位随机字符串；
    # 本地未配置时允许无鉴权访问，便于开发与离线测试。
    adp_api_bearer_token: str = ""

    # Worker
    worker_poll_interval: float = 2.0
    worker_batch_size: int = 1

    # LLM（OpenAI 兼容）。凭证仅服务端使用，不进入浏览器。
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 2

    # SourceProviders：任一 provider 可单独关闭；关闭或失败不影响其他 provider
    providers: str = "local,gdelt,manual"
    gdelt_base_url: str = "https://api.gdeltproject.org/api/v2/doc/doc"
    gdelt_timeout_seconds: float = 15.0
    provider_max_results: int = 10
    adp_max_results: int = 12

    # 聚类与安全规则阈值
    merge_similarity_threshold: float = 0.62
    merge_confidence_threshold: float = 0.55
    max_sources_per_job: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
