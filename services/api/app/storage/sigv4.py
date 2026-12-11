"""AWS Signature V4 签名（仅标准库）。

只覆盖本项目需要的两类操作：
1. 请求签名（PUT/GET/HEAD/DELETE 对象与桶）；
2. 预签名 URL（浏览器直连 MinIO 下载，服务端不转发字节）。

刻意不引 boto3：目标机器离线安装、依赖越少越好；本项目对象键为
ASCII 安全字符（UUID + 清洗后的文件名），不需要分段上传等高级特性。
如需 multipart 或复杂特性，可在此基础上换 boto3。
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import urllib.parse
from dataclasses import dataclass

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
DEFAULT_REGION = "us-east-1"
ALGORITHM = "AWS4-HMAC-SHA256"


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def signing_key(secret: str, datestamp: str, region: str, service: str = "s3") -> bytes:
    k_date = _hmac(f"AWS4{secret}".encode(), datestamp)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    return _hmac(k_service, "aws4_request")


def quote(value: str, safe: str = "-_.~") -> str:
    return urllib.parse.quote(value, safe=safe)


@dataclass(frozen=True)
class SigV4Credentials:
    access_key: str
    secret_key: str
    region: str = DEFAULT_REGION


def canonical_query(params: dict[str, str] | None) -> str:
    if not params:
        return ""
    items = sorted((quote(k), quote(v)) for k, v in params.items())
    return "&".join(f"{k}={v}" for k, v in items)


def canonical_uri(path: str) -> str:
    """路径分片各自编码，保留 '/'。"""
    if not path:
        return "/"
    if not path.startswith("/"):
        path = "/" + path
    return urllib.parse.quote(path, safe="/-_.~") or "/"


def signed_headers_block(
    method: str,
    path: str,
    params: dict[str, str] | None,
    host: str,
    payload_hash: str,
    amz_date: str,
    extra_headers: dict[str, str] | None = None,
) -> tuple[str, str, str]:
    """返回 (canonical_request, signed_headers, authorization 用签名材料)。"""
    headers: dict[str, str] = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if extra_headers:
        for key, value in extra_headers.items():
            headers[key.lower()] = value
    names = sorted(headers)
    canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in names)
    signed_headers = ";".join(names)
    canonical_request = "\n".join(
        [
            method.upper(),
            canonical_uri(path),
            canonical_query(params),
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )
    return canonical_request, signed_headers, canonical_headers


def string_to_sign(canonical_request: str, amz_date: str, scope: str) -> str:
    return "\n".join(
        [
            ALGORITHM,
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )


def authorization_header(
    creds: SigV4Credentials,
    path: str,
    method: str,
    params: dict[str, str] | None,
    host: str,
    payload_hash: str,
    extra_headers: dict[str, str] | None = None,
    now: dt.datetime | None = None,
) -> str:
    now = now or dt.datetime.now(dt.UTC)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    datestamp = now.strftime("%Y%m%d")
    canonical_request, signed_headers, _ = signed_headers_block(
        method, path, params, host, payload_hash, amz_date, extra_headers
    )
    scope = f"{datestamp}/{creds.region}/s3/aws4_request"
    signature = hmac.new(
        signing_key(creds.secret_key, datestamp, creds.region),
        string_to_sign(canonical_request, amz_date, scope).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return (
        f"{ALGORITHM} Credential={creds.access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )


def presign_url(
    creds: SigV4Credentials,
    endpoint: str,
    path: str,
    expires_seconds: int = 3600,
    method: str = "GET",
    now: dt.datetime | None = None,
) -> str:
    """生成预签名 URL（query 签名，浏览器可直接 GET）。

    注意：预签名只签 `host` 头，payload 用 `UNSIGNED-PAYLOAD`，
    因此 canonical request 里**不能**再带 x-amz-date/x-amz-content-sha256 头
    （它们走 query 参数），否则与 SignedHeaders 声明不一致 → 403。
    """
    parsed = urllib.parse.urlparse(endpoint)
    host = parsed.netloc
    now = now or dt.datetime.now(dt.UTC)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    datestamp = now.strftime("%Y%m%d")
    scope = f"{datestamp}/{creds.region}/s3/aws4_request"

    params = {
        "X-Amz-Algorithm": ALGORITHM,
        "X-Amz-Credential": f"{creds.access_key}/{scope}",
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(max(1, int(expires_seconds))),
        "X-Amz-SignedHeaders": "host",
    }
    canonical_request = "\n".join(
        [
            method.upper(),
            canonical_uri(path),
            canonical_query(params),
            f"host:{host}\n",
            "host",
            "UNSIGNED-PAYLOAD",
        ]
    )
    signature = hmac.new(
        signing_key(creds.secret_key, datestamp, creds.region),
        string_to_sign(canonical_request, amz_date, scope).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    query = canonical_query({**params, "X-Amz-Signature": signature})
    base = f"{parsed.scheme}://{host}{canonical_uri(path)}"
    return f"{base}?{query}"
