"""S3 兼容对象存储后端（MinIO / AWS S3 / 其他兼容实现）。

仅用标准库 urllib + 自研 SigV4，不引 boto3，便于离线安装。
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .base import StorageError
from .sigv4 import EMPTY_SHA256, SigV4Credentials, authorization_header, canonical_uri, presign_url


@dataclass
class S3Storage:
    endpoint: str
    access_key: str
    secret_key: str
    region: str = "us-east-1"
    mode: str = "MINIO"
    timeout_seconds: int = 15

    @property
    def creds(self) -> SigV4Credentials:
        return SigV4Credentials(self.access_key, self.secret_key, self.region)

    # -- 底层请求 ---------------------------------------------------------
    def _request(
        self,
        method: str,
        bucket: str,
        key: str = "",
        body: bytes = b"",
        content_type: str | None = None,
    ) -> tuple[int, bytes]:
        parsed = urllib.parse.urlparse(self.endpoint)
        host = parsed.netloc
        path = f"/{bucket}" + (f"/{key}" if key else "")
        payload_hash = hashlib.sha256(body).hexdigest() if body else EMPTY_SHA256
        extra: dict[str, str] = {}
        if content_type:
            extra["content-type"] = content_type

        # 关键：签名与请求头必须用同一个时间戳
        now = dt.datetime.now(dt.UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        authorization = authorization_header(
            self.creds, path, method, None, host, payload_hash, extra or None, now=now
        )
        url = f"{parsed.scheme}://{host}{canonical_uri(path)}"
        headers = {
            "Host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
            "Content-Length": str(len(body)),
            "Authorization": authorization,
        }
        headers.update(extra)
        request = urllib.request.Request(
            url, data=body if body else None, headers=headers, method=method.upper()
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:500]
            raise StorageError(
                f"S3 {method} {bucket}/{key} status={exc.code} body={detail!r}"
            ) from exc
        except urllib.error.URLError as exc:
            raise StorageError(f"unreachable object storage {self.endpoint}: {exc.reason}") from exc

    # -- Storage 协议 -----------------------------------------------------
    def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        self._request("PUT", bucket, key, data, content_type)
        return f"s3://{bucket}/{key}"

    def get_object(self, bucket: str, key: str) -> bytes:
        _, body = self._request("GET", bucket, key)
        return body

    def exists(self, bucket: str, key: str) -> bool:
        try:
            status, _ = self._request("HEAD", bucket, key)
            return status == 200
        except StorageError:
            return False

    def delete_object(self, bucket: str, key: str) -> None:
        # 幂等删除：对象不存在也算成功，避免上层判断状态码
        with contextlib.suppress(StorageError):
            self._request("DELETE", bucket, key)

    def presigned_url(self, bucket: str, key: str, expires_seconds: int = 600) -> str:
        return presign_url(self.creds, self.endpoint, f"/{bucket}/{key}", expires_seconds)

    # -- 自检 -------------------------------------------------------------
    def healthz(self) -> tuple[bool, str]:
        try:
            self._request("HEAD", "raw")
            return True, "ok"
        except StorageError as exc:
            return False, str(exc)[:200]
