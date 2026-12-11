"""种子数据（I1-2）：演示账号、配置阈值、预警规则、字典。

设计要点：
- **幂等**：按唯一键判断是否已存在，重复执行不产生重复数据；
- **不改已有密码**：除非显式 `--reset-password`，否则不覆盖已存在的账号密码；
- **字典放 sys_config**：故障类型/风险等级这类"少量、低频变更"的字典用 JSON 存，
  不额外建表（方案 4.2 的分类字典即此实现）。

用法（在 services/api 目录下）：
    python -m app.db.seed
    python -m app.db.seed --reset-password          # 把演示账号密码重设为 KB_SEED_PASSWORD
    python -m app.db.seed --password 'NewPass123'   # 指定密码（同时写入 .env 之外，仅本次使用）
"""

from __future__ import annotations

import argparse
from typing import Any

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db import session_scope
from app.db.models import (
    AlertRule,
    Device,
    SysConfig,
    SysUser,
)

DEMO_USERS: list[dict[str, Any]] = [
    {
        "username": "worker01",
        "display_name": "李工（一线）",
        "role": "employee",
        "org_id": "east-area",
        "phone": "13800000001",
    },
    {
        "username": "manager01",
        "display_name": "张主管（管理）",
        "role": "manager",
        "org_id": "east-area",
        "phone": "13800000002",
    },
]

FAULT_TYPES: list[dict[str, str]] = [
    {"code": "COMM", "name": "通信类", "desc": "上位机/网络/协议/串口通信异常"},
    {"code": "HARDWARE", "name": "硬件类", "desc": "板卡、接线、传感器、执行机构损坏"},
    {"code": "SOFTWARE", "name": "软件类", "desc": "程序异常、版本不匹配、参数错误"},
    {"code": "MATERIAL", "name": "材料类", "desc": "物料错料、缺料、来料不良"},
    {"code": "PROCESS", "name": "工艺类", "desc": "工装夹具、工序参数、操作手法"},
    {"code": "ENV", "name": "环境类", "desc": "供电、气源、温湿度、电磁干扰"},
]

RISK_LEVELS: list[dict[str, str]] = [
    {"code": "S1", "name": "只读检查", "desc": "看指示灯/读日志，不动机器，可直接执行"},
    {"code": "S2", "name": "需要停机", "desc": "断电/停机/拆装，需班组长确认"},
    {"code": "S3", "name": "高风险操作", "desc": "高压/高温/校准/参数写入，需技术人员确认"},
]

CONFIG_DEFAULTS: dict[str, Any] = {
    # 检索参数（方案 6.3）
    "retrieval.recall_top_k": 50,
    "retrieval.rerank_top_k": 100,
    "retrieval.selected_top_k": 6,
    # 门控双阈值（方案 6.4；每月用标注集重标定）
    "gate.tau_high": 0.55,
    "gate.tau_low": 0.32,
    # 三方案（方案 6.5）
    "candidate.max": 3,
    "candidate.allow_two_when_insufficient": True,
    # 反馈与闭环（方案 7）
    "feedback.require_problem_detail_on_unresolved": True,
    "review.assist_sla_hours": 2,
    # 字典
    "dict.fault_types": FAULT_TYPES,
    "dict.risk_levels": RISK_LEVELS,
    "dict.library_types": [
        {"code": "TEST_CASE", "name": "测试故障案例库"},
        {"code": "PRODUCT", "name": "产品知识库"},
        {"code": "QUALITY", "name": "质量历史库"},
    ],
    # 对外形态（与 /capabilities 一致，可被环境变量覆盖）
    "policy.search_mode": settings.search_mode,
    "policy.storage_mode": settings.storage_mode,
    "policy.queue_mode": settings.queue_mode,
    "policy.internet_enabled": settings.internet_enabled,
}

ALERT_RULES: list[dict[str, Any]] = [
    {
        "name": "重复故障（7 天内同设备同故障 ≥3 次）",
        "rule_type": "REPEAT_FAULT",
        "window_hours": 168,
        "threshold": 3,
        "rule_json": {"group_by": ["device_code", "fault_type"], "window_hours": 168},
    },
    {
        "name": "久修未决（未解决超过 7 天）",
        "rule_type": "LONG_UNRESOLVED",
        "window_hours": 168,
        "threshold": 1,
        "rule_json": {"status": "OPEN", "older_than_hours": 168},
    },
    {
        "name": "故障量异动（月环比 >50%）",
        "rule_type": "MOM_SPIKE",
        "window_hours": 720,
        "threshold": 50,
        "rule_json": {"compare": "month_over_month", "percent": 50},
    },
]

DEMO_DEVICES: list[dict[str, Any]] = [
    {"device_code": "AC-9000-01", "model": "AC-9000", "category": "测试台", "hw_version": "R2"},
    {"device_code": "AC-9000-02", "model": "AC-9000", "category": "测试台", "hw_version": "R2"},
    {"device_code": "AC-7000-01", "model": "AC-7000", "category": "老化台", "hw_version": "R1"},
]


def _sync_user(demo: dict[str, Any], password: str, reset_password: bool) -> str:
    """返回 created / updated / unchanged。"""
    with session_scope() as db:
        user = db.scalar(
            select(SysUser).where(
                SysUser.username == demo["username"], SysUser.deleted_at.is_(None)
            )
        )
        if user is None:
            db.add(
                SysUser(
                    username=demo["username"],
                    display_name=demo["display_name"],
                    password_hash=hash_password(password),
                    role=demo["role"],
                    org_id=demo.get("org_id"),
                    phone=demo.get("phone"),
                    status="active",
                    is_active=True,
                )
            )
            return "created"
        if reset_password:
            user.password_hash = hash_password(password)
            user.display_name = demo["display_name"]
            user.role = demo["role"]
            return "updated"
        return "unchanged"


def _sync_config(key: str, value: Any) -> str:
    with session_scope() as db:
        row = db.scalar(select(SysConfig).where(SysConfig.key == key))
        if row is None:
            db.add(SysConfig(key=key, value={"value": value}, description="seed 默认值"))
            return "created"
        # 已存在则尊重人工修改，不覆盖
        return "unchanged"


def _sync_alert_rule(rule: dict[str, Any]) -> str:
    with session_scope() as db:
        row = db.scalar(select(AlertRule).where(AlertRule.name == rule["name"]))
        if row is None:
            db.add(
                AlertRule(
                    name=rule["name"],
                    rule_type=rule["rule_type"],
                    window_hours=rule["window_hours"],
                    threshold=rule["threshold"],
                    rule_json=rule["rule_json"],
                    status="ACTIVE",
                )
            )
            return "created"
        return "unchanged"


def _sync_device(device: dict[str, Any]) -> str:
    with session_scope() as db:
        row = db.scalar(
            select(Device).where(
                Device.device_code == device["device_code"], Device.deleted_at.is_(None)
            )
        )
        if row is None:
            db.add(Device(**device, is_active=True))
            return "created"
        return "unchanged"


def seed(password: str | None = None, reset_password: bool = False) -> dict[str, Any]:
    """执行幂等种子；返回各类计数，便于脚本打印。"""
    pwd = password or settings.seed_password
    summary: dict[str, Any] = {"users": {}, "config": {}, "alert_rules": {}, "devices": {}}

    for demo in DEMO_USERS:
        summary["users"][demo["username"]] = _sync_user(demo, pwd, reset_password)

    for key, value in CONFIG_DEFAULTS.items():
        summary["config"][key] = _sync_config(key, value)

    for rule in ALERT_RULES:
        summary["alert_rules"][rule["name"]] = _sync_alert_rule(rule)

    for device in DEMO_DEVICES:
        summary["devices"][device["device_code"]] = _sync_device(device)

    return summary


def _print_summary(summary: dict[str, Any]) -> None:
    print("[seed] users:")
    for name, action in summary["users"].items():
        print(f"    {name:12s} {action}")
    print("[seed] config:")
    for key, action in summary["config"].items():
        if action != "unchanged":
            print(f"    {key:40s} {action}")
    print(
        f"[seed] config unchanged: {sum(1 for a in summary['config'].values() if a == 'unchanged')}"
    )
    print("[seed] alert_rules:")
    for name, action in summary["alert_rules"].items():
        print(f"    {name} -> {action}")
    print("[seed] devices:")
    for code, action in summary["devices"].items():
        print(f"    {code:14s} {action}")


def main() -> int:
    parser = argparse.ArgumentParser(description="种子数据（幂等）")
    parser.add_argument("--password", default=None, help="演示账号密码（默认取 KB_SEED_PASSWORD）")
    parser.add_argument(
        "--reset-password", action="store_true", help="把已存在演示账号的密码重设为指定值"
    )
    args = parser.parse_args()

    summary = seed(password=args.password, reset_password=args.reset_password)
    _print_summary(summary)
    print("[seed] done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
