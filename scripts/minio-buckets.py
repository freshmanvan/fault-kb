"""MinIO / S3 桶初始化与自检工具（零第三方依赖，只用标准库）。

为什么自己实现 SigV4：
- 目标机器没有 `mc.exe`（MinIO 只提供了 server 二进制）；
- 这样可以不引入 boto3/minio-sdk 就把 I0-2 做完，也顺带验证 S3 连通性；
- 签名逻辑局限在"桶级操作"（PUT/HEAD/GET），足够初始化与冒烟。

用法：
    python scripts/minio-buckets.py                        # 建桶 + 自检（读 .env 的 KB_S3_*）
    python scripts/minio-buckets.py --list                 # 只列出已有桶
    python scripts/minio-buckets.py --endpoint http://127.0.0.1:9000 --access-key admin --secret-key admin123456

退出码：0 成功 / 1 失败（便于脚本化）
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_BUCKETS = ("raw", "thumb", "export")
REGION = "us-east-1"  # MinIO 接受任意 region
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()


# --------------------------------------------------------------------------- .env 读取


def load_env(repo_root: Path) -> dict[str, str]:
    """.env 优先，其次环境变量（与 app.core.config 的优先级近似）。"""
    values: dict[str, str] = {}
    env_file = repo_root / "services" / "api" / ".env"
    if env_file.exists():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    for key in ("KB_S3_ENDPOINT", "KB_S3_ACCESS_KEY", "KB_S3_SECRET_KEY"):
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


# --------------------------------------------------------------------------- SigV4


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signature_key(secret: str, datestamp: str, region: str, service: str) -> bytes:
    k_date = _sign(f"AWS4{secret}".encode("utf-8"), datestamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    return _sign(k_service, "aws4_request")


def _canonical_query(params: dict[str, str]) -> str:
    items = sorted((urllib.parse.quote(k, safe="-_.~"), urllib.parse.quote(v, safe="-_.~"))
                   for k, v in params.items())
    return "&".join(f"{k}={v}" for k, v in items)


def signed_request(
    method: str,
    endpoint: str,
    path: str,
    access_key: str,
    secret_key: str,
    params: dict[str, str] | None = None,
    body: bytes = b"",
) -> urllib.request.Request:
    """构造带 AWS SigV4 签名的请求。"""
    parsed = urllib.parse.urlparse(endpoint)
    host = parsed.netloc
    params = params or {}
    now = dt.datetime.now(dt.UTC)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    datestamp = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(body).hexdigest() if body else EMPTY_SHA256

    canonical_uri = urllib.parse.quote(path, safe="/-_.~")
    canonical_headers = (
        f"host:{host}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n"
    )
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canonical_request = "\n".join(
        [
            method,
            canonical_uri,
            _canonical_query(params),
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )

    scope = f"{datestamp}/{REGION}/s3/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    signature = hmac.new(
        _signature_key(secret_key, datestamp, REGION, "s3"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    url = f"{parsed.scheme}://{host}{canonical_uri}"
    if params:
        url = f"{url}?{_canonical_query(params)}"

    headers = {
        "Host": host,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Authorization": (
            f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        ),
    }
    return urllib.request.Request(url, data=body if body else None, headers=headers, method=method)


def call(
    method: str,
    endpoint: str,
    path: str,
    access_key: str,
    secret_key: str,
    params: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    req = signed_request(method, endpoint, path, access_key, secret_key, params)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


# --------------------------------------------------------------------------- 动作


def list_buckets(endpoint: str, access: str, secret: str) -> list[str]:
    status, body = call("GET", endpoint, "/", access, secret)
    if status != 200:
        raise RuntimeError(f"列桶失败 status={status}: {body[:200]!r}")
    # 极简 XML 解析：抓 <Name>xxx</Name>（MinIO 返回 <Contents><Name>）
    text = body.decode("utf-8", "ignore")
    names: list[str] = []
    start = 0
    while True:
        begin = text.find("<Name>", start)
        if begin < 0:
            break
        end = text.find("</Name>", begin)
        if end < 0:
            break
        names.append(text[begin + 6 : end])
        start = end + 7
    return names


def ensure_bucket(endpoint: str, access: str, secret: str, bucket: str) -> str:
    status, _ = call("HEAD", endpoint, f"/{bucket}", access, secret)
    if status == 200:
        return "exists"
    if status not in (404, 403):
        raise RuntimeError(f"探测桶 {bucket} 异常 status={status}")
    status, body = call("PUT", endpoint, f"/{bucket}", access, secret)
    if status != 200:
        raise RuntimeError(f"创建桶 {bucket} 失败 status={status}: {body[:200]!r}")
    return "created"


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    env = load_env(repo_root)

    parser = argparse.ArgumentParser(description="MinIO 桶初始化（零依赖 SigV4）")
    parser.add_argument("--endpoint", default=env.get("KB_S3_ENDPOINT", "http://127.0.0.1:9000"))
    parser.add_argument("--access-key", default=env.get("KB_S3_ACCESS_KEY", ""))
    parser.add_argument("--secret-key", default=env.get("KB_S3_SECRET_KEY", ""))
    parser.add_argument("--buckets", default=",".join(DEFAULT_BUCKETS))
    parser.add_argument("--list", action="store_true", help="只列出已有桶，不创建")
    args = parser.parse_args()

    if not args.access_key or not args.secret_key:
        print("[FAIL] missing S3 credentials: set KB_S3_ACCESS_KEY / KB_S3_SECRET_KEY in .env")
        print("       or pass --access-key / --secret-key explicitly")
        return 1

    print(f"endpoint = {args.endpoint}")
    try:
        before = list_buckets(args.endpoint, args.access_key, args.secret_key)
        print("existing buckets =", before or "<none>")
        if args.list:
            return 0

        for bucket in [b.strip() for b in args.buckets.split(",") if b.strip()]:
            action = ensure_bucket(args.endpoint, args.access_key, args.secret_key, bucket)
            print(f"  {bucket:10s} {action}")

        after = list_buckets(args.endpoint, args.access_key, args.secret_key)
        print("buckets now =", after)
        missing = [b for b in DEFAULT_BUCKETS if b not in after]
        if missing:
            print("[FAIL] still missing buckets:", missing)
            return 1
        print("[OK] MinIO buckets ready (raw / thumb / export)")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {exc}")
        print("       check: is MinIO running (minio.exe server ...), endpoint/credentials correct?")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
