"""健康检查用例（P0-1 的最小可验证闭环）。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_healthz_ok(client: TestClient) -> None:
    resp = client.get("/api/v1/healthz")
    assert resp.status_code == 200

    body = resp.json()
    assert body["status"] == "ok"
    assert body["env"] == "dev"
    assert body["version"] == "0.1.0"
    # 视觉兜底开关默认关闭（设计 3.4(2)：开发期 API 稳定可得，省显存）
    assert body["vision_fallback_mode"] == "off"


def test_openapi_available_in_dev(client: TestClient) -> None:
    assert client.get("/openapi.json").status_code == 200
