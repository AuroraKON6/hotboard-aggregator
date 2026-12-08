"""Environment based configuration for local development and Tencent SCF."""

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Mapping, Optional
from urllib.parse import urlsplit


class ConfigurationError(ValueError):
    """Raised when required runtime configuration is missing or invalid."""


def _positive_int(env: Mapping[str, str], key: str, default: int) -> int:
    raw = env.get(key, str(default))
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ConfigurationError("{} must be an integer".format(key)) from exc
    if value <= 0:
        raise ConfigurationError("{} must be greater than zero".format(key))
    return value


def _positive_float(env: Mapping[str, str], key: str, default: float) -> float:
    raw = env.get(key, str(default))
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ConfigurationError("{} must be a number".format(key)) from exc
    if value <= 0:
        raise ConfigurationError("{} must be greater than zero".format(key))
    return value


def _boolean(env: Mapping[str, str], key: str, default: bool) -> bool:
    raw = env.get(key)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError("{} must be true or false".format(key))


def _dailyhot_base_url(env: Mapping[str, str]) -> Optional[str]:
    value = env.get("DAILYHOT_API_BASE_URL", "").strip().rstrip("/")
    if not value:
        return None
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ConfigurationError("DAILYHOT_API_BASE_URL must be an HTTP(S) URL")
    hostname = parsed.hostname.lower()
    local_names = {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and hostname not in local_names:
        raise ConfigurationError(
            "a non-local DAILYHOT_API_BASE_URL must use HTTPS"
        )
    if env.get("TENCENTCLOUD_RUNENV") and hostname in local_names:
        raise ConfigurationError(
            "SCF cannot reach a localhost DAILYHOT_API_BASE_URL; use a public HTTPS URL"
        )
    return value


@dataclass(frozen=True)
class Settings:
    storage_backend: str
    local_data_dir: Path
    api_bearer_token: str
    hotboard_limit: int
    min_source_items: int
    request_timeout_seconds: float
    stale_after_minutes: int
    cos_region: Optional[str]
    cos_bucket: Optional[str]
    cos_prefix: str
    dailyhot_api_base_url: Optional[str]
    dailyhot_api_fallback_direct: bool

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "Settings":
        values = os.environ if env is None else env
        backend = values.get("STORAGE_BACKEND", "local").strip().lower()
        if backend not in {"local", "cos"}:
            raise ConfigurationError("STORAGE_BACKEND must be local or cos")

        limit = _positive_int(values, "HOTBOARD_LIMIT", 50)
        if limit > 100:
            raise ConfigurationError("HOTBOARD_LIMIT cannot exceed 100")
        minimum = _positive_int(values, "MIN_SOURCE_ITEMS", 20)
        if minimum > limit:
            raise ConfigurationError("MIN_SOURCE_ITEMS cannot exceed HOTBOARD_LIMIT")

        cos_region = values.get("COS_REGION") or None
        cos_bucket = values.get("COS_BUCKET") or None
        if backend == "cos" and (not cos_region or not cos_bucket):
            raise ConfigurationError(
                "COS_REGION and COS_BUCKET are required when STORAGE_BACKEND=cos"
            )

        return cls(
            storage_backend=backend,
            local_data_dir=Path(values.get("LOCAL_DATA_DIR", ".data")),
            api_bearer_token=values.get("API_BEARER_TOKEN", "").strip(),
            hotboard_limit=limit,
            min_source_items=minimum,
            request_timeout_seconds=_positive_float(
                values, "REQUEST_TIMEOUT_SECONDS", 10.0
            ),
            stale_after_minutes=_positive_int(values, "STALE_AFTER_MINUTES", 15),
            cos_region=cos_region,
            cos_bucket=cos_bucket,
            cos_prefix=values.get("COS_PREFIX", "hotboard").strip("/ "),
            dailyhot_api_base_url=_dailyhot_base_url(values),
            dailyhot_api_fallback_direct=_boolean(
                values, "DAILYHOT_API_FALLBACK_DIRECT", True
            ),
        )

    def require_api_token(self) -> str:
        if not self.api_bearer_token:
            raise ConfigurationError("API_BEARER_TOKEN is required for the API function")
        if len(self.api_bearer_token) < 16:
            raise ConfigurationError("API_BEARER_TOKEN must contain at least 16 characters")
        return self.api_bearer_token
