"""存储后端冒烟测试（I0-2 验收脚本）。

流程：写对象 -> 读回比对 -> 生成预签名 URL -> 用该 URL 直接 HTTP 下载比对 -> 删除。
预签名 URL 能下载成功，说明「浏览器直连对象存储」这条链路是通的（I0-2 验收点）。

用法：
    python scripts/storage-smoke.py                 # 读 .env 的 KB_STORAGE_MODE
    python scripts/storage-smoke.py --mode MINIO
    python scripts/storage-smoke.py --mode LOCAL
"""

from __future__ import annotations

import argparse
import sys
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.storage import StorageError, build_key, build_storage  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="存储后端冒烟测试")
    parser.add_argument("--mode", default=None, help="LOCAL / MINIO，默认取 KB_STORAGE_MODE")
    parser.add_argument("--bucket", default="raw")
    args = parser.parse_args()

    try:
        backend = build_storage(args.mode)
    except StorageError as exc:
        print(f"[FAIL] build_storage: {exc}")
        return 1

    payload = f"fault-kb storage smoke {time.time()}".encode("utf-8")
    key = build_key("smoke", "probe.txt", salt=str(time.time()))
    print(f"mode    = {backend.mode}")
    print(f"key     = {key}")

    created = False
    try:
        uri = backend.put_object(args.bucket, key, payload, "text/plain")
        created = True
        print(f"put     = ok  uri={uri}")

        if backend.exists(args.bucket, key) is False:
            print("[FAIL] exists() returned False right after put")
            return 1
        print("exists  = ok")

        got = backend.get_object(args.bucket, key)
        if got != payload:
            print("[FAIL] get_object content mismatch")
            return 1
        print("get     = ok")

        url = backend.presigned_url(args.bucket, key, expires_seconds=120)
        if backend.mode == "LOCAL":
            # LOCAL 的签名 URL 由 API 的 /api/v1/files 校验，脚本只检查形状
            print(f"presign = {url[:80]}... (verified by API route, download skipped)")
        else:
            print(f"presign = {url[:100]}...")
            with urllib.request.urlopen(url, timeout=15) as resp:
                downloaded = resp.read()
            if downloaded != payload:
                print("[FAIL] presigned URL content mismatch")
                return 1
            print("presign = ok (direct HTTP download bytes match)")
    except StorageError as exc:
        print(f"[FAIL] {exc}")
        if backend.mode == "MINIO":
            print("       check: MinIO running? buckets created (scripts/minio-buckets.py)? credentials right?")
        return 1
    finally:
        if created:
            try:
                backend.delete_object(args.bucket, key)
                print("delete  = ok")
            except StorageError as exc:  # pragma: no cover
                print(f"warn: cleanup failed {exc}")

    print(f"[OK] storage backend '{backend.mode}' passed smoke test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
