"""存储抽象：本地文件系统与 S3 兼容对象存储（MinIO 等）双后端。

设计要点：
- 上层只依赖 `Storage` 协议，切换 KB_STORAGE_MODE=LOCAL|MINIO 不改业务代码；
- 下载统一走**预签名 URL**（S3）或**限时签名路径**（LOCAL），服务端不转发字节，
  避免大文件占用 API 进程与带宽；
- 对象键统一由 `build_key()` 生成：ASCII 安全、按业务前缀分层、天然去重。
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import quote


class StorageError(RuntimeError):
    """存储层错误（对外暴露为 500 STORAGE_ERROR）。"""


class Storage(Protocol):
    mode: str

    def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        """写入对象，返回可持久化的 uri（如 `s3://raw/kb/...` 或 `local://raw/...`）。"""

    def get_object(self, bucket: str, key: str) -> bytes: ...

    def exists(self, bucket: str, key: str) -> bool: ...

    def delete_object(self, bucket: str, key: str) -> None: ...

    def presigned_url(self, bucket: str, key: str, expires_seconds: int = 600) -> str: ...


def build_key(prefix: str, filename: str, *, salt: str = "") -> str:
    """生成 ASCII 安全且唯一的对象键：`<prefix>/<sha1[:2]>/<sha1>_<safe_name>`。

    salt 用于同一文件多次导入时避免互相覆盖（如带时间戳）。
    """
    digest = hashlib.sha1(f"{filename}:{salt}".encode()).hexdigest()
    # 只保留 ASCII 安全字符：中文名（isalnum() 为真）必须挡掉，否则键会被百分号编码
    safe = (
        "".join(ch if (ch.isascii() and (ch.isalnum() or ch in "-_.")) else "_" for ch in filename)[
            -60:
        ]
        or "file"
    )
    return f"{prefix.strip('/')}/{digest[:2]}/{digest}_{safe}"


# --------------------------------------------------------------------------- LOCAL


@dataclass
class LocalStorage:
    """本地磁盘存储（无 MinIO 时的降级方案，开发/单机小规模可用）。"""

    root: Path
    secret: str = "kb-local-storage"
    mode: str = "LOCAL"

    def _path(self, bucket: str, key: str) -> Path:
        target = (self.root / bucket / key).resolve()
        base = (self.root / bucket).resolve()
        if not str(target).startswith(str(base)):
            raise StorageError(f"非法的对象路径: {bucket}/{key}")
        return target

    def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        path = self._path(bucket, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        sidecar = path.with_suffix(path.suffix + ".meta")
        sidecar.write_text(f"content_type={content_type}\n", encoding="utf-8")
        return f"local://{bucket}/{key}"

    def get_object(self, bucket: str, key: str) -> bytes:
        path = self._path(bucket, key)
        if not path.exists():
            raise StorageError(f"对象不存在: {bucket}/{key}")
        return path.read_bytes()

    def exists(self, bucket: str, key: str) -> bool:
        try:
            return self._path(bucket, key).exists()
        except StorageError:
            return False

    def delete_object(self, bucket: str, key: str) -> None:
        path = self._path(bucket, key)
        for candidate in (path, path.with_suffix(path.suffix + ".meta")):
            if candidate.exists():
                candidate.unlink()

    # -- 限时签名：与 S3 预签名同构，供 /api/v1/files 校验 -------------------
    def sign(self, bucket: str, key: str, expires_at: int) -> str:
        msg = f"{bucket}/{key}:{expires_at}".encode()
        return hmac.new(self.secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    def verify(self, bucket: str, key: str, expires_at: int, signature: str) -> bool:
        if expires_at < int(time.time()):
            return False
        return hmac.compare_digest(self.sign(bucket, key, expires_at), signature)

    def presigned_url(self, bucket: str, key: str, expires_seconds: int = 600) -> str:
        expires_at = int(time.time()) + max(1, int(expires_seconds))
        signature = self.sign(bucket, key, expires_at)
        return (
            f"/api/v1/files/{quote(bucket)}/{quote(key)}?expires={expires_at}&signature={signature}"
        )
