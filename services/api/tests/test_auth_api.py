"""认证接口用例（I1-3 / I1-4）：需要真实数据库与种子数据。

默认跳过；显式开跑：
    $env:KB_TEST_WITH_DB='1'; python -m pytest tests/test_auth_api.py -q

会先执行幂等 seed（worker01 / manager01），密码取 KB_SEED_PASSWORD。
用例对库的写入（last_login_at / audit_log）是预期的，属于开发库的正常副作用。
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

if os.environ.get("KB_TEST_WITH_DB") != "1":
    pytest.skip(
        "需要真实数据库：设置 KB_TEST_WITH_DB=1 后运行",
        allow_module_level=True,
    )

try:
    from app.db import get_engine
    from app.db.seed import seed

    with get_engine().connect() as conn:
        conn.execute(__import__("sqlalchemy").text("select 1"))
except Exception as exc:
    pytest.skip(f"数据库不可用：{exc}", allow_module_level=True)

from app.core.config import settings
from app.main import create_app

SEED_PASSWORD = os.environ.get("KB_SEED_PASSWORD") or settings.seed_password


@pytest.fixture(scope="module")
def client() -> TestClient:
    seed(password=SEED_PASSWORD, reset_password=True)
    return TestClient(create_app())


def _login(client: TestClient, username: str) -> dict:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": SEED_PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_login_success_contract(client: TestClient) -> None:
    body = _login(client, "worker01")
    assert set(body) == {"access_token", "token_type", "user"}
    assert body["token_type"] == "bearer"
    assert body["access_token"].count(".") == 2
    user = body["user"]
    assert set(user) == {"id", "username", "display_name", "role"}
    assert user["username"] == "worker01"
    assert user["role"] == "employee"


def test_login_wrong_password(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/login", json={"username": "worker01", "password": "definitely-wrong"}
    )
    assert resp.status_code == 401
    assert "用户名或密码错误" in resp.json()["message"]


def test_login_unknown_user(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/login", json={"username": "nobody-here", "password": "whatever"}
    )
    assert resp.status_code == 401


def test_me_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_with_token(client: TestClient) -> None:
    token = _login(client, "manager01")["access_token"]
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "manager"


def test_me_rejects_bad_token(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer abc.def.ghi"})
    assert resp.status_code == 401


def test_rbac_employee_forbidden(client: TestClient) -> None:
    token = _login(client, "worker01")["access_token"]
    resp = client.get("/api/v1/admin/whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


def test_rbac_manager_allowed(client: TestClient) -> None:
    token = _login(client, "manager01")["access_token"]
    resp = client.get("/api/v1/admin/whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "manager"
