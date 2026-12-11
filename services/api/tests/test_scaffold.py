"""骨架占位接口用例：路由已注册、形状正确、生产档位不暴露。

占位接口依赖真实用户（`CurrentUser`），所以：
- 有数据库时断言 200 + 空数据 + `X-KB-Scaffold` 头；
- 无数据库时断言非 404（证明路由已注册），不因环境差异红一片。
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

SCAFFOLD_PATHS = (
    "/api/v1/cases",
    "/api/v1/knowledge/documents?library_type=TEST_CASE",
    "/api/v1/knowledge/search?query=x",
    "/api/v1/alerts",
    "/api/v1/review-tasks",
    "/api/v1/job-standards",
    "/api/v1/knowledge-tasks?status=PENDING",
    "/api/v1/inspection/sessions",
)

HAS_DB = os.environ.get("KB_TEST_WITH_DB") == "1"


def _login_token(client: TestClient) -> str | None:
    from app.core.config import settings

    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "worker01", "password": settings.seed_password},
    )
    if resp.status_code != 200:
        return None
    return resp.json()["access_token"]


def test_scaffold_paths_are_registered() -> None:
    """占位接口必须已注册（不是 404）；无库环境下 401 也算通过。"""
    from app.main import create_app

    client = TestClient(create_app())
    for path in (*SCAFFOLD_PATHS, "/api/v1/analytics/faults"):
        assert client.get(path).status_code != 404, f"{path} 未注册"


@pytest.mark.skipif(not HAS_DB, reason="需要数据库：设置 KB_TEST_WITH_DB=1")
def test_scaffold_returns_empty_with_marker() -> None:
    """登录后占位接口应返回空数据，并带 X-KB-Scaffold 头。"""
    from app.main import create_app

    client = TestClient(create_app())
    token = _login_token(client)
    assert token, "登录失败：先执行 scripts\\seed.ps1"

    headers = {"Authorization": f"Bearer {token}"}
    for path in SCAFFOLD_PATHS:
        resp = client.get(path, headers=headers)
        assert resp.status_code == 200, f"{path} -> {resp.status_code}"
        assert resp.json() == [], f"{path} 应返回空数组"
        assert resp.headers.get("X-KB-Scaffold") == "empty"

    analytics = client.get("/api/v1/analytics/faults", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["total_events"] == 0


def test_scaffold_absent_in_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    """生产档位不应挂载占位接口。"""
    from app.core.config import settings
    from app.main import create_app

    monkeypatch.setattr(settings, "app_env", "prod")
    client = TestClient(create_app())
    assert client.get("/api/v1/cases").status_code == 404
