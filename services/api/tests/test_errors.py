"""统一错误响应与 trace_id 用例（I0-4）。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_404_uses_unified_error_shape(client: TestClient) -> None:
    resp = client.get("/api/v1/not-exist")
    assert resp.status_code == 404

    body = resp.json()
    assert body["code"] == 404
    assert isinstance(body["message"], str) and body["message"]
    assert "detail" in body
    assert body["trace_id"]


def test_trace_id_generated_and_echoed(client: TestClient) -> None:
    resp = client.get("/api/v1/healthz")
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID")


def test_trace_id_from_client_header_is_reused(client: TestClient) -> None:
    resp = client.get("/api/v1/healthz", headers={"X-Request-ID": "trace-abc-123"})
    assert resp.headers.get("X-Request-ID") == "trace-abc-123"


def test_validation_error_shape(client: TestClient) -> None:
    """能力接口的 refresh 参数传非法值 → 422 且 detail 是结构化数组。"""
    resp = client.get("/api/v1/capabilities?refresh=maybe")
    assert resp.status_code == 422

    body = resp.json()
    assert body["code"] == 422
    assert body["message"] == "参数校验失败"
    assert isinstance(body["detail"], list)
    assert body["detail"]
