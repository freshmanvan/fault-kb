"""打印当前能力矩阵（不需要启动 uvicorn，直接用 TestClient 打 /api/v1/capabilities）。

用途：装完 MinIO / 推理服务后，一眼确认系统识别到的运行形态是否如预期。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def main() -> int:
    with TestClient(app) as client:
        response = client.get("/api/v1/capabilities")
    if response.status_code != 200:
        print(f"[FAIL] status={response.status_code} body={response.text[:300]}")
        return 1
    data = response.json()
    print(json.dumps(data, ensure_ascii=False, indent=2))

    messages = data.get("messages") or []
    if messages:
        print("\ndegradation messages:")
        for message in messages:
            print(f"  - {message}")
    print(f"\nstorage_mode = {data.get('storage_mode')}")
    print(f"search_mode  = {data.get('search_mode')}")
    print(f"queue_mode   = {data.get('queue_mode')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
