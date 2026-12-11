"""存储后端装配：按配置选择 LOCAL / MINIO，并支持优雅降级。

`KB_STORAGE_MODE`：
- `LOCAL`：本地磁盘（默认，无需外部依赖）；
- `MINIO`：S3 兼容对象存储；若连不上，构造时不会抛错，`healthz()` 会给出原因，
  由 `/api/v1/capabilities` 反映为降级，业务侧决定是否回退 LOCAL。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from ..core.config import SERVICE_DIR, settings
from .base import LocalStorage, Storage, StorageError
from .s3 import S3Storage

__all__ = ["Storage", "StorageError", "build_storage", "get_storage", "reset_storage"]


def build_storage(mode: str | None = None) -> Storage:
    effective = (mode or settings.storage_mode or "LOCAL").upper()
    if effective == "MINIO":
        if not settings.s3_endpoint or not settings.s3_access_key or not settings.s3_secret_key:
            raise StorageError(
                "KB_STORAGE_MODE=MINIO 但 KB_S3_ENDPOINT/ACCESS_KEY/SECRET_KEY 未配置"
            )
        return S3Storage(
            endpoint=settings.s3_endpoint,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            region=settings.s3_region or "us-east-1",
        )
    root = Path(settings.local_storage_dir)
    if not root.is_absolute():
        root = SERVICE_DIR / root
    return LocalStorage(root=root, secret=settings.jwt_secret)


@lru_cache(maxsize=1)
def get_storage() -> Storage:
    return build_storage()


def reset_storage() -> None:
    get_storage.cache_clear()
