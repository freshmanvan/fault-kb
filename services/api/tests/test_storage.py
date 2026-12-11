"""存储层单元测试（不需要网络；真实 MinIO 连通性用 scripts/storage-smoke.py 验证）。"""

from __future__ import annotations

import datetime as dt
import shutil
import time
import urllib.parse
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.storage import LocalStorage, StorageError, build_key
from app.storage.sigv4 import SigV4Credentials, authorization_header, presign_url


def test_build_key_is_ascii_safe_and_stable() -> None:
    key1 = build_key("kb", "故障说明 第1版.docx")
    key2 = build_key("kb", "故障说明 第1版.docx")
    assert key1 == key2, "同输入应产生稳定键（便于去重）"
    assert key1.startswith("kb/")
    assert all(ord(ch) < 128 for ch in key1), "键必须是 ASCII，避免 URL 编码问题"
    assert build_key("kb", "故障说明.docx", salt="v2") != key1


def test_build_key_keeps_extension() -> None:
    key = build_key("raw", "manual.pdf")
    assert key.endswith(".pdf")


@pytest.fixture()
def local() -> Iterator[LocalStorage]:
    # 不用 pytest 的 tmp_path：受限环境下 %TEMP% 可能不可写，这里落在测试目录内
    root = Path(__file__).parent / "_storage_tmp"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    yield LocalStorage(root=root, secret="test-secret")
    shutil.rmtree(root, ignore_errors=True)


def test_local_roundtrip(local: LocalStorage) -> None:
    key = build_key("raw", "a.txt")
    uri = local.put_object("raw", key, b"hello", "text/plain")
    assert uri == f"local://raw/{key}"
    assert local.exists("raw", key)
    assert local.get_object("raw", key) == b"hello"
    local.delete_object("raw", key)
    assert not local.exists("raw", key)


def test_local_rejects_path_traversal(local: LocalStorage) -> None:
    with pytest.raises(StorageError):
        local.put_object("raw", "../../evil.txt", b"x")


def test_local_presigned_url_roundtrip(local: LocalStorage) -> None:
    key = build_key("raw", "b.txt")
    local.put_object("raw", key, b"data")
    url = local.presigned_url("raw", key, expires_seconds=60)
    assert url.startswith("/api/v1/files/raw/")

    query = dict(part.split("=", 1) for part in url.split("?", 1)[1].split("&") if "=" in part)
    expires_at = int(query["expires"])
    signature = query["signature"]
    assert local.verify("raw", key, expires_at, signature)
    assert not local.verify("raw", key, expires_at, signature + "0"), "签名被篡改应失败"
    assert not local.verify("raw", key, 1, signature), "过期 URL 应失败"


def test_presign_url_is_deterministic_for_fixed_time() -> None:
    creds = SigV4Credentials("AK", "SK")
    now = dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=dt.UTC)
    url = presign_url(creds, "http://127.0.0.1:9000", "/raw/a/b.txt", 600, now=now)
    assert url == presign_url(creds, "http://127.0.0.1:9000", "/raw/a/b.txt", 600, now=now)
    assert "X-Amz-Signature=" in url
    assert "X-Amz-Expires=600" in url
    assert "X-Amz-Date=20260102T030405Z" in url
    signature = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["X-Amz-Signature"][0]
    assert len(signature) == 64


def test_authorization_header_shape() -> None:
    creds = SigV4Credentials("AK", "SK")
    header = authorization_header(
        creds, "/raw/a.txt", "PUT", None, "127.0.0.1:9000", payload_hash="a" * 64
    )
    assert header.startswith("AWS4-HMAC-SHA256 Credential=AK/")
    assert "/us-east-1/s3/aws4_request" in header
    assert "SignedHeaders=host;x-amz-content-sha256;x-amz-date" in header
    assert header.rsplit("Signature=", 1)[1]


def test_local_presign_expiry_boundary(local: LocalStorage) -> None:
    key = build_key("raw", "c.txt")
    local.put_object("raw", key, b"x")
    future = int(time.time()) + 30
    signature = local.sign("raw", key, future)
    assert local.verify("raw", key, future, signature)
    assert not local.verify("raw", key, int(time.time()) - 5, signature)
