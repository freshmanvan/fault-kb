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


def test_login_failure_counter_persists_and_locks(client: TestClient) -> None:
    """连续失败必须真的累加并锁定账号（I1-5 修掉的 bug：原实现写在会回滚的事务里）。"""
    from app.core.security import hash_password
    from app.db import session_scope
    from app.db.models import AuditLog, SysUser
    from sqlalchemy import select, text

    username = "lockprobe01"
    with session_scope() as db:
        # 不能删用户：audit_log.actor_id 有外键（审计不可删是设计），所以复用+复位
        user = db.scalar(select(SysUser).where(SysUser.username == username))
        if user is None:
            user = SysUser(
                username=username,
                display_name="锁定探针",
                role="employee",
                password_hash=hash_password(SEED_PASSWORD),
                status="active",
            )
            db.add(user)
            db.flush()
        else:
            user.failed_count = 0
            user.status = "active"
            user.is_active = True
            user.password_hash = hash_password(SEED_PASSWORD)
        probe_id = user.id
        baseline = db.execute(text("select coalesce(max(id), 0) from audit_log")).scalar_one()

    for attempt in range(1, 6):
        resp = client.post("/api/v1/auth/login", json={"username": username, "password": "wrong"})
        assert resp.status_code == 401, f"第 {attempt} 次应为 401"

    with session_scope() as db:
        user = db.scalar(select(SysUser).where(SysUser.username == username))
        assert user is not None
        assert user.failed_count == 5, f"失败计数应持久化为 5，实际 {user.failed_count}"
        assert user.status == "locked", "达到阈值应锁定"

        audits = db.execute(
            text(
                "select after from audit_log "
                "where target_id = :i and action = 'auth.login_failed' and id > :b order by id"
            ),
            {"i": probe_id, "b": baseline},
        ).all()
        assert len(audits) == 5, "每次失败都要有一条独立事务的审计"
        assert audits[-1][0]["locked"] is True

        denied = db.scalars(
            select(AuditLog).where(AuditLog.action == "auth.denied").order_by(AuditLog.id.desc())
        ).first()
        assert denied is not None and denied.trace_id, "越权审计应带 trace_id"

    # 锁定后即使用正确密码也进不去
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": SEED_PASSWORD})
    assert resp.status_code == 403
