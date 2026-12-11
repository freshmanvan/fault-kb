"""审计封装测试（I1-5）。

两类用例：
1. 纯单元（不需要数据库）：动作登记表、快照瘦身、上下文自动采集、动作名扫描；
2. 数据库用例：append-only 触发器真的拦住 UPDATE/DELETE（`KB_TEST_WITH_DB=1` 才跑）。

动作名扫描的意义：埋点写错名字是审计最常见的失效方式——代码照跑、审计里查不到。
这里直接扫 `app/` 下所有 `audit(...)` / `audit_isolated(...)` / `build_audit_row(...)`
的第一个字符串参数，要求全部登记在 `AUDIT_ACTIONS` 里。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from app.core.audit import (
    AUDIT_ACTIONS,
    ISOLATED_ACTIONS,
    build_audit_row,
    diff_snapshot,
)
from app.core.context import RequestContext, reset_context, set_context

APP_DIR = Path(__file__).resolve().parents[1] / "app"
CALL_RE = re.compile(
    r'(?:audit|audit_isolated|build_audit_row)\(\s*(?:db\s*,\s*)?["\']([a-z_.]+)["\']'
)


def test_every_action_in_code_is_registered() -> None:
    used: set[str] = set()
    for path in APP_DIR.rglob("*.py"):
        used.update(CALL_RE.findall(path.read_text(encoding="utf-8")))
    unknown = sorted(used - set(AUDIT_ACTIONS))
    assert not unknown, f"这些动作没在 AUDIT_ACTIONS 登记：{unknown}"
    assert used, "没扫到任何审计调用，正则或代码结构变了？"


def test_isolated_actions_are_failure_paths() -> None:
    # 失败路径必须独立事务，否则回滚会把审计一起带走
    for action in ("auth.login_failed", "auth.login_blocked", "auth.denied", "doc.parse_failed"):
        assert action in ISOLATED_ACTIONS, f"{action} 应使用 isolated 事务"


def test_unregistered_action_raises() -> None:
    with pytest.raises(KeyError, match="未登记的审计动作"):
        build_audit_row("case.publsh")


def test_diff_snapshot_keeps_only_changed_fields() -> None:
    before = {"title": "旧标题", "status": "DRAFT", "body": "x" * 500}
    after = {"title": "新标题", "status": "DRAFT", "body": "y" * 500}
    b, a = diff_snapshot(before, after)
    assert set(b) == {"title", "body"}
    assert set(a) == {"title", "body"}
    assert a["title"] == "新标题"
    assert len(a["body"]) <= 201, "超长正文必须截断，否则审计被正文塞满"


def test_diff_snapshot_no_change_returns_none() -> None:
    assert diff_snapshot({"a": 1}, {"a": 1}) == (None, None)
    assert diff_snapshot(None, None) == (None, None)


def test_build_row_collects_request_context() -> None:
    token = set_context(
        RequestContext(
            trace_id="trace-123",
            client_ip="10.0.0.8",
            user_agent="pytest",
            method="POST",
            path="/api/v1/cases",
        )
    )
    try:
        row = build_audit_row(
            "case.create",
            actor_id=7,
            actor_role="manager",
            target_type="case",
            target_id=9,
            after={"case_no": "C-001"},
        )
    finally:
        reset_context(token)

    assert row.action == "case.create"
    assert row.actor_id == 7 and row.actor_role == "manager"
    assert row.ip == "10.0.0.8"
    assert row.ua == "pytest"
    assert row.trace_id == "trace-123"
    assert row.after == {"case_no": "C-001"}


@pytest.mark.skipif(os.environ.get("KB_TEST_WITH_DB") != "1", reason="需要 KB_TEST_WITH_DB=1")
def test_audit_log_is_append_only_in_database() -> None:
    """数据库层保证：UPDATE / DELETE 直接被触发器拒绝。"""
    from app.db import session_scope
    from sqlalchemy import text

    with session_scope() as db:
        rid = db.execute(
            text(
                "insert into audit_log(action, target_type) "
                "values ('case.publish', 'case') returning id"
            )
        ).scalar_one()

    for sql in (
        "update audit_log set action = 'case.archive' where id = :i",
        "delete from audit_log where id = :i",
    ):
        with pytest.raises(Exception, match="append-only"), session_scope() as db:
            db.execute(text(sql), {"i": rid})
