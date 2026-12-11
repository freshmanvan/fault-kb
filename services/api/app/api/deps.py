"""API 依赖：数据库会话、当前用户、角色校验（I1-3 / I1-4）。"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit_denied
from app.core.security import TokenError, decode_token
from app.db import session_scope
from app.db.models import SysUser


def get_db() -> Iterator[Session]:
    """事务边界由依赖管理：正常提交、异常回滚。"""
    with session_scope() as db:
        yield db


DbSession = Annotated[Session, Depends(get_db)]


def _bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少登录凭证")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录凭证格式不正确")
    return token.strip()


def get_current_user(
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
) -> SysUser:
    """解析 Bearer token 并加载用户；任何异常统一 401。"""
    token = _bearer_token(authorization)
    try:
        payload = decode_token(token)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=f"登录已失效：{exc}"
        ) from exc

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录凭证缺少用户标识")

    user = db.scalar(
        select(SysUser).where(SysUser.id == int(user_id), SysUser.deleted_at.is_(None))
    )
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已删除")
    if user.status != "active" or not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被禁用")
    return user


CurrentUser = Annotated[SysUser, Depends(get_current_user)]


def require_role(*roles: str):
    """角色校验依赖工厂：`Depends(require_role("manager"))`。

    越权时**独立事务**写审计：这条路径必然抛异常回滚，同事务写入会一起消失。
    """

    def _checker(user: CurrentUser) -> SysUser:
        if user.role not in roles:
            audit_denied(None, user, f"需要角色 {roles}，实际 {user.role}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"当前账号（{user.role}）无权执行该操作",
            )
        return user

    return _checker


#: 常用角色依赖：路由签名里直接写 `user: ManagerUser`
ManagerUser = Annotated[SysUser, Depends(require_role("manager"))]
