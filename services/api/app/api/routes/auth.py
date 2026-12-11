"""认证接口（I1-3）：登录与当前用户。

契约必须与前端 `apps/src/api/index.ts` 一致：
    POST /auth/login  {username, password} → {access_token, token_type, user}
    GET  /auth/me                          → {id, username, display_name, role}
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.security import encode_token, verify_password
from app.db.models import AuditLog, SysUser

router = APIRouter(tags=["auth"])

MAX_FAILED_COUNT = 5


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


def _to_user_out(user: SysUser) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
    )


def _audit(db: DbSession, action: str, user_id: int | None, detail: dict | None = None) -> None:
    db.add(
        AuditLog(
            actor_id=user_id,
            actor_role=None,
            action=action,
            target_type="sys_user",
            target_id=user_id,
            after=detail,
        )
    )


@router.post("/auth/login", summary="登录", response_model=LoginResponse)
def login(payload: LoginRequest, db: DbSession) -> LoginResponse:
    user = db.scalar(
        select(SysUser).where(SysUser.username == payload.username, SysUser.deleted_at.is_(None))
    )

    # 统一话术：不区分"用户不存在"与"密码错误"，避免账号枚举
    if user is None or not verify_password(payload.password, user.password_hash):
        if user is not None:
            user.failed_count = (user.failed_count or 0) + 1
            if user.failed_count >= MAX_FAILED_COUNT and user.status == "active":
                user.status = "locked"
            _audit(db, "auth.login_failed", user.id, {"failed_count": user.failed_count})
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")

    if user.status != "active" or not user.is_active:
        _audit(db, "auth.login_blocked", user.id, {"status": user.status})
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用或锁定，请联系管理员",
        )

    user.failed_count = 0
    user.last_login_at = datetime.now(UTC)
    _audit(db, "auth.login", user.id)

    token = encode_token(
        subject=user.id,
        extra_claims={"username": user.username, "role": user.role},
    )
    return LoginResponse(access_token=token, user=_to_user_out(user))


@router.get("/auth/me", summary="当前登录用户", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return _to_user_out(user)


@router.get("/admin/whoami", summary="权限自检（manager 专用，I1-4 验收入口）")
def admin_whoami(user: CurrentUser) -> dict:
    """employee 调用应返回 403 —— 用于验证 RBAC 真的生效。"""
    if user.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"当前账号（{user.role}）无权执行该操作",
        )
    return {"id": user.id, "username": user.username, "role": user.role}
