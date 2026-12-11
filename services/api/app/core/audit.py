"""审计写入封装（I1-5）：`audit_log` 是 append-only 的，写错了没法改，所以入口只留一个。

三条纪律（对应方案 11）：

1. **动作名集中登记**：`AUDIT_ACTIONS` 是唯一清单，拼错会直接抛错，
   避免出现 `case.publsh` 这种查不出来的幽灵审计。
2. **两种事务语义**：
   - `audit(db, ...)`：与业务**同事务**。业务成功才留痕，适合"成功即记录"。
   - `audit_isolated(...)`：**独立事务立即提交**。业务回滚也留痕，
     必须用于登录失败、越权访问、敏感操作失败等"你越要留痕，业务越可能失败"的场景。
3. **快照要瘦**：`before/after` 只保留**变化的字段**，单值超长截断，
   否则一条审计能塞进整篇 Word 正文。

用法：

    from app.core.audit import audit, audit_isolated

    audit(db, "case.publish", actor=user, target_type="case", target_id=case.id,
          before=before, after=after)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final, Literal

from sqlalchemy.orm import Session

from app.core.context import get_context
from app.db.models import AuditLog

TxKind = Literal["same", "isolated"]


@dataclass(frozen=True, slots=True)
class AuditAction:
    """一条埋点登记：动作名 → 中文说明 + 事务语义 + 是否要求快照。"""

    label: str
    tx: TxKind = "same"
    need_snapshot: bool = False


#: **唯一动作清单**。新增埋点先在这里登记，再用 `audit()` 写入。
AUDIT_ACTIONS: Final[dict[str, AuditAction]] = {
    # --- 认证与越权（必须独立事务：业务一定会抛异常回滚） ---
    "auth.login": AuditAction("登录成功"),
    "auth.login_failed": AuditAction("登录失败（密码错）", tx="isolated"),
    "auth.login_blocked": AuditAction("登录被拒（禁用/锁定）", tx="isolated"),
    "auth.denied": AuditAction("权限不足被拒", tx="isolated"),
    "auth.logout": AuditAction("退出登录"),
    # --- 用户与权限（管理员操作，改前改后都要留快照） ---
    "user.create": AuditAction("创建账号", need_snapshot=True),
    "user.update": AuditAction("修改账号", need_snapshot=True),
    "user.disable": AuditAction("禁用账号", need_snapshot=True),
    "user.reset_password": AuditAction("重置密码"),
    "user.change_role": AuditAction("变更角色", need_snapshot=True),
    # --- 知识库（I2 起使用） ---
    "doc.upload": AuditAction("上传文档"),
    "doc.parse": AuditAction("解析文档"),
    "doc.parse_failed": AuditAction("解析失败", tx="isolated"),
    "doc.delete": AuditAction("删除文档", need_snapshot=True),
    "doc.reindex": AuditAction("重建索引", need_snapshot=True),
    # --- 案例与知识闭环（I3/I5 起使用） ---
    "case.create": AuditAction("新建案例"),
    "case.update": AuditAction("修改案例", need_snapshot=True),
    "case.submit": AuditAction("提交审核"),
    "case.publish": AuditAction("发布案例", need_snapshot=True),
    "case.reject": AuditAction("驳回案例", need_snapshot=True),
    "case.archive": AuditAction("归档案例", need_snapshot=True),
    "feedback.submit": AuditAction("提交诊断反馈"),
    "knowledge_task.close": AuditAction("知识任务办结", need_snapshot=True),
    "job_standard.update": AuditAction("修改岗位标准", need_snapshot=True),
    # --- 系统配置 ---
    "config.update": AuditAction("修改系统配置", need_snapshot=True),
    "threshold.update": AuditAction("修改预警阈值", need_snapshot=True),
    # --- 点检（I7） ---
    "inspection.submit": AuditAction("提交点检记录"),
}

#: 需要"失败也留痕"的动作（tx=isolated），供文档与测试核对
ISOLATED_ACTIONS: Final[frozenset[str]] = frozenset(
    name for name, spec in AUDIT_ACTIONS.items() if spec.tx == "isolated"
)

_MAX_VALUE_LEN = 200
_MAX_FIELDS = 40


def _slim(value: Any) -> Any:
    """单值瘦身：超长字符串截断，容器转成可 JSON 序列化的轻量形式。"""
    if isinstance(value, str):
        return value if len(value) <= _MAX_VALUE_LEN else value[:_MAX_VALUE_LEN] + "…"
    if isinstance(value, int | float | bool) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _slim(v) for k, v in list(value.items())[:_MAX_FIELDS]}
    if isinstance(value, list | tuple | set):
        return [_slim(v) for v in list(value)[:_MAX_FIELDS]]
    return _slim(str(value))


def _snapshot(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if not data:
        return None
    return {str(k): _slim(v) for k, v in list(data.items())[:_MAX_FIELDS]}


def diff_snapshot(
    before: dict[str, Any] | None, after: dict[str, Any] | None
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """只保留发生变化的字段；两边都为空返回 (None, None)。"""
    if before is None and after is None:
        return None, None
    if before is None or after is None:
        return _snapshot(before), _snapshot(after)

    changed = [k for k in after if before.get(k) != after.get(k)]
    removed = [k for k in before if k not in after]
    keys = changed + removed
    if not keys:
        return None, None
    return (
        _snapshot({k: before.get(k) for k in keys}),
        _snapshot({k: after.get(k) for k in keys}),
    )


def build_audit_row(
    action: str,
    *,
    actor_id: int | None = None,
    actor_role: str | None = None,
    target_type: str | None = None,
    target_id: int | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditLog:
    """构造一条审计记录（不落库）。`reason` 会并入 `after` 便于检索。"""
    if action not in AUDIT_ACTIONS:
        raise KeyError(f"未登记的审计动作：{action}（请先加入 AUDIT_ACTIONS）")

    ctx = get_context()
    payload = dict(after) if after else {}
    if reason:
        payload["reason"] = reason

    return AuditLog(
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=_snapshot(before),
        after=_snapshot(payload) if payload else None,
        ip=ctx.client_ip or None,
        ua=ctx.user_agent or None,
        trace_id=ctx.trace_id or None,
    )


def audit(
    db: Session,
    action: str,
    *,
    actor: Any | None = None,
    target_type: str | None = None,
    target_id: int | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditLog:
    """同事务写入：业务提交则审计一起生效，业务回滚则一起消失。

    `actor` 可以是 `SysUser` 对象，也可以是 `(id, role)` 元组或 None。
    """
    actor_id, actor_role = _actor_fields(actor)
    row = build_audit_row(
        action,
        actor_id=actor_id,
        actor_role=actor_role,
        target_type=target_type,
        target_id=target_id,
        before=before,
        after=after,
        reason=reason,
    )
    db.add(row)
    return row


def audit_isolated(
    action: str,
    *,
    actor: Any | None = None,
    target_type: str | None = None,
    target_id: int | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> None:
    """独立事务立即提交：业务抛异常回滚也不影响这条审计。

    失败本身不能掩盖审计失败：审计写不进去只记日志，绝不改变业务返回。
    """
    import logging

    from app.db import session_scope

    actor_id, actor_role = _actor_fields(actor)
    try:
        row = build_audit_row(
            action,
            actor_id=actor_id,
            actor_role=actor_role,
            target_type=target_type,
            target_id=target_id,
            before=before,
            after=after,
            reason=reason,
        )
        with session_scope() as db:
            db.add(row)
    except Exception:
        logging.getLogger(__name__).exception("审计写入失败 action=%s", action)


def audit_denied(db: Session | None, actor: Any | None, reason: str) -> None:
    """越权留痕：自动带上当前请求的 path/method，方便管理员看"谁在试什么"。"""
    ctx = get_context()
    payload = {
        "reason": reason,
        "method": ctx.method,
        "path": ctx.path,
    }
    if db is not None:
        audit(db, "auth.denied", actor=actor, target_type="endpoint", after=payload)
    else:
        audit_isolated("auth.denied", actor=actor, target_type="endpoint", after=payload)


def _actor_fields(actor: Any | None) -> tuple[int | None, str | None]:
    if actor is None:
        return None, None
    if isinstance(actor, tuple) and len(actor) == 2:
        actor_id, actor_role = actor
        return (int(actor_id) if actor_id is not None else None), actor_role
    actor_id = getattr(actor, "id", None)
    actor_role = getattr(actor, "role", None)
    return (int(actor_id) if actor_id is not None else None), actor_role
