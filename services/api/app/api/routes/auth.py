"""认证接口（I1-3）：登录与当前用户。

契约必须与前端 `apps/src/api/index.ts` 一致：
    POST /auth/login  {username, password} → {access_token, token_type, user}
    GET  /auth/me                          → {id, username, display_name, role}

审计（I1-5）：
- 登录成功 → 同事务（业务提交才算数）；
- 登录失败 / 被拒 → **独立事务**，因为这条路径一定会抛 HTTPException 回滚。
  这里同时修掉一个早期 bug：失败计数原先写在会被回滚的事务里，
  「连续 5 次锁定」永远不会生效。
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, ManagerUser
from app.core.audit import audit, build_audit_row
from app.core.security import encode_token, verify_password
from app.db import session_scope
from app.db.models import SysUser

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


def _record_login_failure(user_id: int) -> int:
    """失败计数 +1 并留痕，独立事务提交（不随登录请求回滚）。返回累计失败次数。"""
    with session_scope() as db:
        user = db.scalar(select(SysUser).where(SysUser.id == user_id))
        if user is None:
            return 0
        user.failed_count = (user.failed_count or 0) + 1
        locked = False
        if user.failed_count >= MAX_FAILED_COUNT and user.status == "active":
            user.status = "locked"
            locked = True
        db.add(
            build_audit_row(
                "auth.login_failed",
                actor_id=user.id,
                actor_role=user.role,
                target_type="sys_user",
                target_id=user.id,
                after={"failed_count": user.failed_count, "locked": locked},
            )
        )
        return user.failed_count


@router.post("/auth/login", summary="登录", response_model=LoginResponse)
def login(payload: LoginRequest, db: DbSession) -> LoginResponse:
    user = db.scalar(
        select(SysUser).where(SysUser.username == payload.username, SysUser.deleted_at.is_(None))
    )

    # 统一话术：不区分"用户不存在"与"密码错误"，避免账号枚举
    if user is None or not verify_password(payload.password, user.password_hash):
        if user is not None:
            _record_login_failure(user.id)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")

    if user.status != "active" or not user.is_active:
        with session_scope() as audit_db:
            audit_db.add(
                build_audit_row(
                    "auth.login_blocked",
                    actor_id=user.id,
                    actor_role=user.role,
                    target_type="sys_user",
                    target_id=user.id,
                    after={"status": user.status},
                )
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用或锁定，请联系管理员",
        )

    user.failed_count = 0
    user.last_login_at = datetime.now(UTC)
    audit(db, "auth.login", actor=user, target_type="sys_user", target_id=user.id)

    token = encode_token(
        subject=user.id,
        extra_claims={"username": user.username, "role": user.role},
    )
    return LoginResponse(access_token=token, user=_to_user_out(user))


@router.get("/auth/me", summary="当前登录用户", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return _to_user_out(user)


@router.get("/admin/whoami", summary="权限自检（manager 专用，I1-4 验收入口）")
def admin_whoami(user: ManagerUser) -> dict:
    """employee 调用应返回 403（并留下一条 auth.denied 审计）—— 验证 RBAC 真的生效。"""
    return {"id": user.id, "username": user.username, "role": user.role}
