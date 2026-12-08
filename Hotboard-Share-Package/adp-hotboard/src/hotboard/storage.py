"""JSON storage implementations for local development and Tencent COS."""

from abc import ABC, abstractmethod
import json
import os
from pathlib import Path, PurePosixPath
from typing import Any, Optional
from uuid import uuid4

from hotboard.config import Settings


class StorageError(RuntimeError):
    pass


class JsonStorage(ABC):
    @abstractmethod
    def read_json(self, key: str) -> Optional[Any]:
        raise NotImplementedError

    @abstractmethod
    def write_json(self, key: str, value: Any) -> None:
        raise NotImplementedError


def _safe_key(key: str) -> str:
    path = PurePosixPath(key)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise StorageError("invalid storage key")
    return str(path)


class LocalStorage(JsonStorage):
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        safe = _safe_key(key)
        candidate = (self.root / Path(*PurePosixPath(safe).parts)).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise StorageError("storage key escaped local root") from exc
        return candidate

    def read_json(self, key: str) -> Optional[Any]:
        path = self._path(key)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError("failed to read {}".format(key)) from exc

    def write_json(self, key: str, value: Any) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(".{}.{}.tmp".format(path.name, uuid4().hex))
        try:
            temporary.write_text(
                json.dumps(value, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
            os.replace(str(temporary), str(path))
        except OSError as exc:
            try:
                temporary.unlink(missing_ok=True)  # type: ignore[call-arg]
            except (OSError, TypeError):
                if temporary.exists():
                    temporary.unlink()
            raise StorageError("failed to write {}".format(key)) from exc


class CosStorage(JsonStorage):
    def __init__(self, settings: Settings):
        try:
            from qcloud_cos import CosConfig, CosS3Client
        except ImportError as exc:
            raise StorageError(
                "cos-python-sdk-v5 is required for STORAGE_BACKEND=cos"
            ) from exc

        secret_id = os.environ.get("TENCENTCLOUD_SECRETID", "")
        secret_key = os.environ.get("TENCENTCLOUD_SECRETKEY", "")
        token = os.environ.get("TENCENTCLOUD_SESSIONTOKEN")
        if not secret_id or not secret_key:
            raise StorageError(
                "SCF runtime-role credentials are unavailable; configure a function role"
            )
        config = CosConfig(
            Region=settings.cos_region,
            SecretId=secret_id,
            SecretKey=secret_key,
            Token=token,
            Scheme="https",
        )
        self.client = CosS3Client(config)
        self.bucket = str(settings.cos_bucket)
        self.prefix = settings.cos_prefix

    def _key(self, key: str) -> str:
        safe = _safe_key(key)
        return "{}/{}".format(self.prefix, safe) if self.prefix else safe

    def read_json(self, key: str) -> Optional[Any]:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self._key(key))
            body = response["Body"].get_raw_stream().read()
            return json.loads(body.decode("utf-8"))
        except Exception as exc:
            status_code = getattr(exc, "get_status_code", lambda: None)()
            if status_code == 404:
                return None
            raise StorageError("failed to read COS object {}".format(key)) from exc

    def write_json(self, key: str, value: Any) -> None:
        body = json.dumps(
            value, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=self._key(key),
                Body=body,
                ContentType="application/json; charset=utf-8",
                CacheControl="no-store",
            )
        except Exception as exc:
            raise StorageError("failed to write COS object {}".format(key)) from exc


def build_storage(settings: Settings) -> JsonStorage:
    if settings.storage_backend == "local":
        return LocalStorage(settings.local_data_dir)
    return CosStorage(settings)
